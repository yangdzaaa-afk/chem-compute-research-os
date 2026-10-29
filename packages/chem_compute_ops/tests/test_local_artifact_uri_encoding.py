"""Original local store URIs remain usable and hash-pinned after recovery."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.local_engine_files import local_reference_path, verify_artifact_file

from chem_compute_core import ArtifactStoreIntegrityError, ObjectStoreReadRequest
from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_local_artifact_store.py")))
_profile = HELPERS["_profile"]
_write_request = HELPERS["_write_request"]


NAMES = [
    pytest.param("space name", id="space"),
    pytest.param("literal%23%25", id="percent"),
    pytest.param("hash#name", id="hash"),
    pytest.param(
        "query?name",
        id="question",
        marks=pytest.mark.skipif(os.name == "nt", reason="Windows filename restriction"),
    ),
    pytest.param("合金模型", id="unicode"),
    pytest.param("合金 space %23 #", id="combination"),
]


def _request(tmp_path, name="ordinary", placement="root"):
    profile = _profile(tmp_path / name if placement in {"root", "both"} else tmp_path)
    request = _write_request(profile, content=b"synthetic model bytes; never deserialize")
    if placement in {"key", "both"}:
        request = request.model_copy(update={"object_key": f"raw/{name}.bin"})
    return request


def _read_request(request, stored, *, manifest_sha256=None):
    return ObjectStoreReadRequest(
        profile=request.profile,
        namespace_policy=request.namespace_policy,
        object_key=request.object_key,
        expected_sha256=stored.content_sha256,
        expected_manifest_sha256=manifest_sha256 or stored.manifest_sha256,
    )


def _files(root):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("placement", ["root", "key", "both"])
def test_new_write_has_decodable_object_and_manifest_uris(tmp_path, name, placement):
    request = _request(tmp_path, name, placement)
    adapter = LocalArtifactStoreAdapter(request.profile)
    stored = adapter.write(request)
    artifact = stored.artifact_receipt
    object_path = verify_artifact_file(artifact)
    assert artifact.uri == object_path.as_uri() == stored.object_uri
    assert object_path.read_bytes() == request.content
    manifest_path = local_reference_path(stored.manifest_uri)
    assert stored.manifest_uri == manifest_path.as_uri()
    metadata = json.loads(manifest_path.read_bytes())
    assert metadata["object_uri"] == artifact.uri
    before = _files(tmp_path)
    # A fresh adapter rechecks the persisted pair and original identities.
    recovered = LocalArtifactStoreAdapter(request.profile).read(_read_request(request, stored))
    assert recovered.artifact_receipt == artifact
    assert recovered.content == request.content
    assert recovered.manifest_sha256 == stored.manifest_sha256
    repeated = adapter.write(
        request.model_copy(update={"expected_existing_manifest_sha256": stored.manifest_sha256})
    )
    assert repeated.artifact_receipt == artifact
    assert repeated.manifest_uri == stored.manifest_uri
    assert repeated.manifest_sha256 == stored.manifest_sha256
    assert repeated.authorization_receipt_ref == stored.authorization_receipt_ref
    assert _files(tmp_path) == before


def test_ordinary_ascii_path_keeps_original_uri_spelling(tmp_path):
    request = _request(tmp_path)
    stored = LocalArtifactStoreAdapter(request.profile).write(request)
    path = verify_artifact_file(stored.artifact_receipt)
    if os.name != "nt" and str(path).isascii() and not any(c in str(path) for c in " %#?"):
        assert stored.object_uri == "file://" + str(path)


def _replace_manifest_uri(stored, uri):
    path = local_reference_path(stored.manifest_uri)
    metadata = json.loads(path.read_bytes())
    metadata["object_uri"] = uri
    content = (
        json.dumps(metadata, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n"
    ).encode()
    path.write_bytes(content)
    return sha256(content).hexdigest()


@pytest.mark.parametrize("name", NAMES)
def test_exact_historical_uri_retains_manifest_bytes_and_identity_on_read_and_retry(tmp_path, name):
    request = _request(tmp_path, name, "both")
    adapter = LocalArtifactStoreAdapter(request.profile)
    stored = adapter.write(request)
    path = local_reference_path(stored.object_uri)
    historical_uri = "file://" + str(path)
    digest = _replace_manifest_uri(stored, historical_uri)
    before = _files(tmp_path)
    recovered = LocalArtifactStoreAdapter(request.profile).read(
        _read_request(request, stored, manifest_sha256=digest)
    )
    assert recovered.object_uri == historical_uri == recovered.artifact_receipt.uri
    assert recovered.manifest_sha256 == digest
    assert recovered.content == request.content
    repeated = adapter.write(
        request.model_copy(update={"expected_existing_manifest_sha256": digest})
    )
    assert repeated.object_uri == historical_uri
    assert repeated.artifact_receipt == recovered.artifact_receipt
    assert repeated.manifest_sha256 == digest
    assert repeated.authorization_receipt_ref == stored.authorization_receipt_ref
    assert _files(tmp_path) == before


@pytest.mark.parametrize("operation", ["read", "retry"])
@pytest.mark.parametrize(
    "change", ["other", "localhost", "query", "fragment", "double_encoding", "parent"]
)
def test_rehashed_wrong_uri_cannot_replace_the_exact_persisted_object(tmp_path, operation, change):
    request = _request(tmp_path, "合金 %23 #", "both")
    adapter = LocalArtifactStoreAdapter(request.profile)
    stored = adapter.write(request)
    path = local_reference_path(stored.object_uri)
    changed = {
        "other": (path.parent / "another.bin").as_uri(),
        "localhost": stored.object_uri.replace("file:///", "file://localhost/", 1),
        "query": stored.object_uri + "?ignored=1",
        "fragment": stored.object_uri + "#ignored",
        "double_encoding": stored.object_uri.replace("%", "%25"),
        "parent": path.parent.as_uri() + "/../" + path.parent.name + "/" + path.name,
    }[change]
    digest = _replace_manifest_uri(stored, changed)
    before = _files(tmp_path)
    with pytest.raises(ArtifactStoreIntegrityError, match=r"metadata|manifest"):
        if operation == "read":
            adapter.read(_read_request(request, stored, manifest_sha256=digest))
        else:
            adapter.write(request.model_copy(update={"expected_existing_manifest_sha256": digest}))
    assert _files(tmp_path) == before


def test_historical_uri_does_not_bypass_the_original_manifest_hash(tmp_path):
    request = _request(tmp_path, "space %23 #", "both")
    adapter = LocalArtifactStoreAdapter(request.profile)
    stored = adapter.write(request)
    path = local_reference_path(stored.object_uri)
    _replace_manifest_uri(stored, "file://" + str(path))
    before = _files(tmp_path)
    with pytest.raises(ArtifactStoreIntegrityError, match="manifest hash"):
        adapter.read(_read_request(request, stored))
    with pytest.raises(ArtifactStoreIntegrityError, match="manifest hash"):
        adapter.write(
            request.model_copy(update={"expected_existing_manifest_sha256": stored.manifest_sha256})
        )
    assert _files(tmp_path) == before


@pytest.mark.parametrize("historical", [False, True])
def test_new_source_process_reopens_hash_pinned_pair_without_writing(tmp_path, historical):
    request = _request(tmp_path, "合金 space %23 #", "both")
    stored = LocalArtifactStoreAdapter(request.profile).write(request)
    expected_uri = stored.object_uri
    digest = stored.manifest_sha256
    if historical:
        expected_uri = "file://" + str(local_reference_path(stored.object_uri))
        digest = _replace_manifest_uri(stored, expected_uri)
    saved_request = tmp_path / "read-request.json"
    saved_request.write_text(
        _read_request(request, stored, manifest_sha256=digest).model_dump_json()
    )
    script = tmp_path / "recover.py"
    script.write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "from chem_compute_core import ObjectStoreReadRequest\n"
        "from chem_compute_ops import LocalArtifactStoreAdapter\n"
        "request = ObjectStoreReadRequest.model_validate_json(Path(sys.argv[1]).read_text())\n"
        "result = LocalArtifactStoreAdapter(request.profile).read(request)\n"
        "print(json.dumps({'uri': result.artifact_receipt.uri, 'manifest': result.manifest_sha256, "
        "'content': result.content.decode(), 'verified': result.integrity_verified}))\n"
    )
    before = _files(tmp_path)
    completed = subprocess.run(
        [sys.executable, str(script), str(saved_request)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "uri": expected_uri,
        "manifest": digest,
        "content": request.content.decode(),
        "verified": True,
    }
    assert _files(tmp_path) == before
