from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactRole

from chem_compute_core import (
    ARTIFACT_STORE_CONTRACT_VERSION,
    ArtifactStore,
    ArtifactStoreIntegrityError,
    ArtifactStoreNotFoundError,
    AuthorizationTicketModel,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadRequest,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    SideEffectLevel,
    build_local_object_store_profile,
)
from chem_compute_ops import LocalArtifactStoreAdapter


@pytest.mark.parametrize(
    "content", [b"Gaussian output\nNormal termination\n", b""], ids=["output", "empty"]
)
def test_local_artifact_store_round_trip_preserves_contract_metadata(
    tmp_path: Path,
    content: bytes,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    request = _write_request(profile, content=content)

    stored = adapter.write(request)

    assert isinstance(adapter, ArtifactStore)
    assert adapter.contract_version == ARTIFACT_STORE_CONTRACT_VERSION
    assert stored.status == ObjectStoreWriteStatus.STORED
    assert stored.content_sha256 == sha256(content).hexdigest()
    assert stored.producer_ref == "task_node.gaussian.collect"
    assert stored.artifact_receipt is not None
    assert stored.artifact_receipt.media_type == "text/plain"
    assert stored.artifact_receipt.role == ArtifactRole.RAW_OUTPUT
    assert stored.artifact_receipt.producing_run_id == "run.gaussian.prom-t0005"
    assert stored.artifact_receipt.producer_ref == "task_node.gaussian.collect"
    assert stored.authorization_receipt_ref is not None
    assert stored.authorization_receipt_ref.ref_type == "authorization_receipt"
    assert stored.object_uri is not None
    assert stored.manifest_uri is not None
    assert stored.manifest_sha256 is not None

    loaded = LocalArtifactStoreAdapter(profile).read(
        ObjectStoreReadRequest(
            profile=profile,
            namespace_policy=_policy(),
            object_key=request.object_key,
            expected_sha256=stored.content_sha256,
            expected_manifest_sha256=stored.manifest_sha256,
        )
    )

    assert loaded.content == content
    assert loaded.content_sha256 == stored.content_sha256
    assert loaded.manifest_sha256 == stored.manifest_sha256
    assert loaded.media_type == request.media_type
    assert loaded.role == request.role
    assert loaded.producer_ref == request.producer_ref
    assert loaded.producing_run_id == request.producing_run_id
    assert loaded.authorization_receipt_ref == stored.authorization_receipt_ref
    assert loaded.integrity_verified is True
    assert loaded.artifact_receipt == stored.artifact_receipt
    retry = LocalArtifactStoreAdapter(profile).write(
        request.model_copy(update={"expected_existing_manifest_sha256": stored.manifest_sha256})
    )
    assert retry.artifact_receipt == stored.artifact_receipt
    assert retry.manifest_sha256 == stored.manifest_sha256


@pytest.mark.parametrize("content", [b"not written", b""], ids=["output", "empty"])
def test_local_artifact_store_denies_unauthorized_write_without_creating_root(
    tmp_path: Path,
    content: bytes,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)

    denied = adapter.write(_write_request(profile, content=content, authorization_ticket=None))

    assert denied.status == ObjectStoreWriteStatus.DENIED
    assert denied.artifact_receipt is None
    assert denied.object_uri is None
    assert denied.manifest_uri is None
    assert denied.authorization_receipt_ref is not None
    assert "missing_authorization_ticket" in denied.blockers
    assert not _base_path(profile).exists()


def test_local_artifact_store_denies_spoofed_profile_settings(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    spoofed_profile = build_local_object_store_profile(
        profile_id=profile.profile_id,
        base_path=str(tmp_path / "spoofed-artifact-store"),
        authorization_ref="auth.spoofed-profile",
        max_storage_mb=100,
    )

    denied = adapter.write(
        _write_request(spoofed_profile, content=b"profile settings must be bound")
    )

    assert denied.status == ObjectStoreWriteStatus.DENIED
    assert "adapter_profile_mismatch" in denied.blockers
    assert not _base_path(profile).exists()
    assert not _base_path(spoofed_profile).exists()


def test_local_artifact_store_raises_typed_missing_artifact_error(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)

    with pytest.raises(ArtifactStoreNotFoundError, match="artifact object is missing"):
        adapter.read(
            ObjectStoreReadRequest(
                profile=profile,
                namespace_policy=_policy(),
                object_key="raw/missing.log",
                expected_sha256="0" * 64,
                expected_manifest_sha256="1" * 64,
            )
        )


@pytest.mark.parametrize("content", [b"trusted content", b""], ids=["output", "empty"])
def test_local_artifact_store_rejects_tampered_content(
    tmp_path: Path,
    content: bytes,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    request = _write_request(profile, content=content)
    stored = adapter.write(request)
    assert stored.object_uri is not None
    assert stored.manifest_sha256 is not None
    _path_from_uri(stored.object_uri).write_bytes(b"tampered content")

    with pytest.raises(ArtifactStoreIntegrityError, match="content hash mismatch"):
        adapter.read(
            ObjectStoreReadRequest(
                profile=profile,
                namespace_policy=_policy(),
                object_key=request.object_key,
                expected_sha256=stored.content_sha256,
                expected_manifest_sha256=stored.manifest_sha256,
            )
        )


def test_local_artifact_store_rejects_tampered_metadata_manifest(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    request = _write_request(profile, content=b"trusted content")
    stored = adapter.write(request)
    assert stored.manifest_uri is not None
    assert stored.manifest_sha256 is not None
    manifest_path = _path_from_uri(stored.manifest_uri)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["media_type"] = "application/octet-stream"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ArtifactStoreIntegrityError, match="manifest hash mismatch"):
        adapter.read(
            ObjectStoreReadRequest(
                profile=profile,
                namespace_policy=_policy(),
                object_key=request.object_key,
                expected_sha256=stored.content_sha256,
                expected_manifest_sha256=stored.manifest_sha256,
            )
        )


def test_local_artifact_store_does_not_overwrite_immutable_metadata(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    content = b"same object bytes"
    original = _write_request(profile, content=content)
    stored = adapter.write(original)
    assert stored.manifest_uri is not None
    assert stored.manifest_sha256 is not None
    original_manifest = _path_from_uri(stored.manifest_uri).read_bytes()
    retry = original.model_copy(
        update={"expected_existing_manifest_sha256": stored.manifest_sha256}
    )

    repeated = adapter.write(retry)

    assert repeated.object_uri == stored.object_uri
    assert repeated.manifest_uri == stored.manifest_uri
    assert repeated.manifest_sha256 == stored.manifest_sha256
    assert repeated.authorization_receipt_ref == stored.authorization_receipt_ref
    assert _path_from_uri(stored.manifest_uri).read_bytes() == original_manifest

    with pytest.raises(ArtifactStoreIntegrityError, match="immutable manifest mismatch"):
        adapter.write(retry.model_copy(update={"producer_ref": "task_node.other.producer"}))

    assert _path_from_uri(stored.manifest_uri).read_bytes() == original_manifest


def test_local_artifact_store_rejects_tampered_manifest_on_idempotent_retry(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    original = _write_request(profile, content=b"same object bytes")
    stored = adapter.write(original)
    assert stored.manifest_uri is not None
    assert stored.manifest_sha256 is not None
    manifest_path = _path_from_uri(stored.manifest_uri)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["unexpected"] = "tampered metadata"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ArtifactStoreIntegrityError, match="manifest"):
        adapter.write(
            original.model_copy(
                update={"expected_existing_manifest_sha256": stored.manifest_sha256}
            )
        )


@pytest.mark.parametrize("content", [b"same object bytes", b""], ids=["output", "empty"])
def test_local_artifact_store_requires_manifest_hash_for_existing_retry(
    tmp_path: Path,
    content: bytes,
) -> None:
    profile = _profile(tmp_path)
    adapter = LocalArtifactStoreAdapter(profile)
    original = _write_request(profile, content=content)
    adapter.write(original)

    with pytest.raises(
        ArtifactStoreIntegrityError,
        match="retry requires the prior manifest hash",
    ):
        adapter.write(original)


def _profile(tmp_path: Path) -> ObjectStoreProfile:
    return build_local_object_store_profile(
        profile_id="artifact.local.prom-t0005",
        base_path=str(tmp_path / "artifact-store"),
        authorization_ref="auth.prom-t0005-local-artifact-store-20260713",
        max_storage_mb=1,
    )


def _policy() -> ObjectStoreNamespacePolicy:
    return ObjectStoreNamespacePolicy(
        namespace_id="mission-alpha",
        allowed_prefixes=("raw/",),
        max_object_bytes=4096,
    )


def _write_request(
    profile: ObjectStoreProfile,
    *,
    content: bytes,
    authorization_ticket: AuthorizationTicketModel | None = ...,  # type: ignore[assignment]
) -> ObjectStoreWriteRequest:
    ticket = (
        _ticket(profile.profile_id, storage_bytes=4096)
        if authorization_ticket is ...
        else authorization_ticket
    )
    return ObjectStoreWriteRequest(
        profile=profile,
        namespace_policy=_policy(),
        object_key="raw/gaussian.log",
        content=content,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producer_ref="task_node.gaussian.collect",
        producing_run_id="run.gaussian.prom-t0005",
        authorization_ticket=ticket,
        operator="yangz / Codex",
        purpose="PROM-T0005 authorized local artifact-store validation",
        idempotency_key="mission-alpha:raw/gaussian.log",
    )


def _ticket(profile_id: str, *, storage_bytes: int) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0005.local-artifact-store",
        approval_decision_ref="approval.prom-t0005.local-artifact-store",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"storage_bytes": storage_bytes},
        target_environment="local",
        stop_conditions=["declared local artifact-store roots only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _base_path(profile: ObjectStoreProfile) -> Path:
    return Path(profile.base_uri.removeprefix("file://"))


def _path_from_uri(uri: str) -> Path:
    return Path(uri.removeprefix("file://"))
