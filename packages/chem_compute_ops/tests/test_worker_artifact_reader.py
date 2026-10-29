"""Scoped worker reads reuse the original CAS and never gain write authority."""

import runpy
from pathlib import Path

import pytest
from chem_compute_core.local_engine_files import local_reference_path
from chem_compute_ops.worker_artifact_reader import LocalWorkerArtifactReader

from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_local_artifact_uri_encoding.py")))


@pytest.fixture
def case(tmp_path):
    write = HELPERS["_request"](tmp_path, "合金 space %23 #", "both")
    saved = LocalArtifactStoreAdapter(write.profile).write(write)
    read = HELPERS["_read_request"](write, saved)
    return write, saved, read, tmp_path


def test_reader_keeps_original_bytes_receipts_and_file_times(case):
    write, saved, read, root = case
    before = HELPERS["_files"](root)
    port = LocalWorkerArtifactReader(write.profile, project_root=root)
    loaded = port.read(read)
    assert loaded.content == write.content
    assert loaded.artifact_receipt == saved.artifact_receipt
    assert before == HELPERS["_files"](root)
    with pytest.raises(ValueError, match="worker_artifact_read_only"):
        port.write(write)
    assert before == HELPERS["_files"](root)


@pytest.mark.parametrize("kind", ["object", "manifest", "ancestor", "root"])
def test_each_symlink_is_rejected_before_delegate_read(case, monkeypatch, kind):
    write, saved, read, root = case
    port = LocalWorkerArtifactReader(write.profile, project_root=root)
    object_path = local_reference_path(saved.artifact_receipt.uri)
    manifest_path = local_reference_path(saved.manifest_uri)
    if kind == "root":
        path = Path(write.profile.base_uri.removeprefix("file://"))
    elif kind == "ancestor":
        path = object_path.parent
    else:
        path = object_path if kind == "object" else manifest_path
    other = path.with_name(path.name + ".fixture-original")
    path.rename(other)
    path.symlink_to(other, target_is_directory=other.is_dir())
    reads = []
    monkeypatch.setattr(port._delegate, "read", lambda request: reads.append(request))
    with pytest.raises(ValueError):
        port.read(read)
    assert reads == []


def test_out_of_project_root_is_rejected_without_reading(case):
    write, _, _, root = case
    project = root / "other-project"
    project.mkdir()
    with pytest.raises(ValueError, match="worker_directory_outside_project_or_missing"):
        LocalWorkerArtifactReader(write.profile, project_root=project)


@pytest.mark.parametrize("kind", ["profile", "object", "manifest"])
def test_original_profile_and_integrity_checks_are_preserved(case, kind):
    write, saved, read, root = case
    port = LocalWorkerArtifactReader(write.profile, project_root=root)
    if kind == "profile":
        read = read.model_copy(
            update={"profile": read.profile.model_copy(update={"profile_id": "other.profile"})}
        )
    else:
        path = local_reference_path(
            saved.artifact_receipt.uri if kind == "object" else saved.manifest_uri
        )
        path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises((ValueError, RuntimeError)):
        port.read(read)


@pytest.fixture
def external_case(case, monkeypatch):
    write, saved, read, root = case
    project = root / "project"
    project.mkdir()
    scope = Path(write.profile.base_uri.removeprefix("file://"))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(root))
    port = LocalWorkerArtifactReader(write.profile, project_root=project, artifact_read_root=scope)
    return write, saved, read, root, project, scope, port


def test_external_reader_only_delegates_original_reads(external_case, monkeypatch):
    write, saved, read, root, _, _, port = external_case
    before = HELPERS["_files"](root)
    monkeypatch.setattr(port._delegate, "write", lambda request: pytest.fail("write delegated"))
    loaded = port.read(read)
    assert loaded.content == write.content
    assert loaded.artifact_receipt == saved.artifact_receipt
    with pytest.raises(ValueError, match="worker_artifact_read_only"):
        port.write(write)
    assert before == HELPERS["_files"](root)


@pytest.mark.parametrize("kind", ["object", "manifest", "ancestor", "root", "environment"])
def test_external_scope_is_checked_again_before_every_read(external_case, monkeypatch, kind):
    _, saved, read, _, project, scope, port = external_case
    if kind == "environment":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(project))
    else:
        path = local_reference_path(
            saved.manifest_uri if kind == "manifest" else saved.artifact_receipt.uri
        )
        if kind == "root":
            path = scope
        elif kind == "ancestor":
            path = path.parent
        target = path.with_name(path.name + ".original")
        path.rename(target)
        path.symlink_to(target, target_is_directory=target.is_dir())
    reads = []
    monkeypatch.setattr(port._delegate, "read", lambda request: reads.append(request))
    with pytest.raises(ValueError):
        port.read(read)
    assert reads == []


def test_declared_directory_must_be_the_external_store_root(external_case):
    write, _, _, root, project, scope, _ = external_case
    for declared in [root, scope.parent / "other"]:
        declared.mkdir(exist_ok=True)
        with pytest.raises(ValueError, match="worker_directory_outside_project_or_missing"):
            LocalWorkerArtifactReader(
                write.profile, project_root=project, artifact_read_root=declared
            )
