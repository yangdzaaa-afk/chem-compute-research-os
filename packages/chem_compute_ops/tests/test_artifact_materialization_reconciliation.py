"""Original staged identity, never content equality alone, permits explicit recovery."""

import json
from pathlib import Path

import pytest

from .test_artifact_local_materialization import _case, _read


def _files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _lost_reply(case, tmp_path, monkeypatch):
    from chem_compute_ops.artifact_local_materialization import (
        ArtifactMaterializationError,
        ArtifactMaterializationPreparation,
        materialize_archived_artifact,
    )

    from chem_compute_core import file_output

    request, _, runner, store = case
    saved = tmp_path / "prepared-publication.json"

    def persist(preparation):
        with saved.open("x") as stream:
            stream.write(preparation.model_dump_json())

    original = file_output.os.link

    def interrupted(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("publication reply lost")

    with monkeypatch.context() as interrupted_link:
        interrupted_link.setattr(file_output.os, "link", interrupted)
        with pytest.raises(ArtifactMaterializationError) as stopped:
            materialize_archived_artifact(
                request, runner=runner, artifact_store=store, on_prepared=persist
            )
    assert stopped.value.publication_may_have_occurred
    return ArtifactMaterializationPreparation.model_validate_json(saved.read_bytes())


@pytest.mark.parametrize("content", [b"", b"\0\xffbinary"], ids=["empty", "binary"])
def test_lost_reply_recovers_original_file_from_saved_preparation(tmp_path, monkeypatch, content):
    from chem_compute_ops.artifact_local_materialization import (
        read_materialization_reconciliation,
        reconcile_materialized_artifact,
    )

    case = _case(tmp_path, content)
    request, executor, runner, store = case
    preparation = _lost_reply(case, tmp_path, monkeypatch)
    target = Path(request.destination_directory) / request.checkpoint.request.filename
    assert target.read_bytes() == content
    assert not list(target.parent.glob(".chem-publish-*"))
    assert not (target.parent / preparation.staging_filename).exists()
    before, count = _files(tmp_path), len(executor.calls)
    recovered = reconcile_materialized_artifact(
        preparation,
        runner=runner,
        artifact_store=store,
        collection_request=request.collection_request,
    )
    assert recovered.preparation == preparation
    assert recovered.receipt.path == target
    assert recovered.receipt.directory_identity == preparation.directory_identity
    assert recovered.receipt.file_identity[:5] == preparation.staged_file_identity[:5]
    assert recovered.receipt.original_artifact == preparation.original_artifact
    assert _read(recovered.receipt, case) == recovered.receipt
    assert (
        read_materialization_reconciliation(
            recovered,
            runner=runner,
            artifact_store=store,
            collection_request=request.collection_request,
        )
        == recovered
    )
    assert _files(tmp_path) == before and len(executor.calls) == count


def _reconcile(preparation, case):
    from chem_compute_ops.artifact_local_materialization import reconcile_materialized_artifact

    return reconcile_materialized_artifact(
        preparation,
        runner=case[2],
        artifact_store=case[3],
        collection_request=case[0].collection_request,
    )


@pytest.mark.parametrize(
    "fault",
    [
        "same_bytes_new_inode",
        "hash",
        "size",
        "mtime",
        "mode",
        "symlink",
        "alias",
        "directory",
        "missing",
        "root",
    ],
)
def test_prepared_recovery_rejects_changed_identity_or_content_without_writes(
    tmp_path, monkeypatch, fault
):
    import os

    case = _case(tmp_path)
    preparation = _lost_reply(case, tmp_path, monkeypatch)
    path = Path(case[0].destination_directory) / case[0].checkpoint.request.filename
    if fault == "root":
        path.parent.rename(tmp_path / "old-root")
        path.parent.mkdir()
        path.write_bytes(b"original")
    elif fault == "hash":
        path.write_bytes(b"XXXXXXXX")
    elif fault == "size":
        path.write_bytes(b"longer than the original")
    elif fault == "mtime":
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1000000))
    elif fault == "mode":
        path.chmod(0o400)
    elif fault == "alias":
        os.link(path, tmp_path / "alias")
    else:
        path.rename(tmp_path / "original-output")
        if fault == "same_bytes_new_inode":
            path.write_bytes(b"original")
            os.utime(path, ns=(path.stat().st_atime_ns, preparation.staged_file_identity[4]))
        elif fault == "symlink":
            path.symlink_to(tmp_path / "original-output")
        elif fault == "directory":
            path.mkdir()
    before, count = _files(tmp_path), len(case[1].calls)
    with pytest.raises((ValueError, OSError)):
        _reconcile(preparation, case)
    assert _files(tmp_path) == before and len(case[1].calls) == count


@pytest.mark.parametrize("fault", ["save", "return", "source", "expiry", "directory"])
def test_preparation_persistence_and_fresh_guard_must_succeed_before_publication(
    tmp_path, monkeypatch, fault
):
    from datetime import UTC, datetime, timedelta

    from chem_compute_ops.artifact_local_materialization import (
        ArtifactMaterializationError,
        materialize_archived_artifact,
    )

    from chem_compute_core import authorization

    case = _case(tmp_path)
    observed = []
    changed = False

    def persist(preparation):
        nonlocal changed
        observed.append(preparation)
        if fault == "save":
            raise OSError("preparation journal save failed")
        if fault == "return":
            return False
        if fault == "source":
            changed = True
        elif fault == "expiry":
            future = datetime.now(UTC) + timedelta(days=1000)
            monkeypatch.setattr(
                authorization,
                "_normalized_utc_timestamp",
                lambda now: now if now is not None else future,
            )
        else:
            (tmp_path / "collected").rename(tmp_path / "moved-output")
            (tmp_path / "collected").mkdir()

    def guard():
        if changed:
            raise ValueError("original source changed")

    count = len(case[1].calls)
    with pytest.raises(ArtifactMaterializationError):
        materialize_archived_artifact(
            case[0], runner=case[2], artifact_store=case[3], on_prepared=persist, revalidate=guard
        )
    assert len(observed) == 1
    assert not list(tmp_path.rglob(case[0].checkpoint.request.filename))
    assert not list(tmp_path.rglob(".chem-publish-*.tmp"))
    assert len(case[1].calls) == count
    before = _files(tmp_path)
    with pytest.raises((ValueError, OSError)):
        _reconcile(observed[0], case)
    assert _files(tmp_path) == before


def test_prepared_callback_receives_a_detached_request_and_admission(tmp_path):
    from chem_compute_ops.artifact_local_materialization import materialize_archived_artifact

    case = _case(tmp_path)

    def mutate(preparation):
        preparation.request.authorization_ticket.allowed_actions[:] = ["unrelated"]
        preparation.authorization_receipt.authoritative_refs[:] = ["unrelated"]

    receipt = materialize_archived_artifact(
        case[0], runner=case[2], artifact_store=case[3], on_prepared=mutate
    )
    assert receipt.request.authorization_ticket.allowed_actions == ["artifact.materialize"]
    assert receipt.authorization_receipt.authoritative_refs != ["unrelated"]
    assert _read(receipt, case) == receipt


@pytest.mark.parametrize(
    "fault",
    [
        "archive_checkpoint_sha256",
        "collection_result_sha256",
        "original_artifact",
        "archived_artifact",
        "directory_identity",
        "staged_file_identity",
        "staging_filename",
        "authorization_receipt",
        "operator",
        "ticket",
        "budget",
        "version",
        "preparation_id",
    ],
)
def test_rehashed_preparation_cannot_replace_original_bindings(tmp_path, monkeypatch, fault):
    from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
    from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationPreparation

    case = _case(tmp_path)
    preparation = _lost_reply(case, tmp_path, monkeypatch)
    raw = preparation.model_dump(mode="json")
    if fault in {"archive_checkpoint_sha256", "collection_result_sha256"}:
        raw[fault] = "0" * 64
    elif fault in {"original_artifact", "archived_artifact"}:
        raw[fault]["artifact_id"] = "artifact.spoofed"
    elif fault in {"directory_identity", "staged_file_identity"}:
        raw[fault][0] += 1
    elif fault == "authorization_receipt":
        raw[fault]["authoritative_refs"] = ["unrelated"]
    elif fault == "operator":
        raw["request"]["operator"] = "different operator"
    elif fault == "ticket":
        raw["request"]["authorization_ticket"]["allowed_actions"] = ["read"]
    elif fault == "budget":
        raw["request"]["max_bytes"] = 0
    elif fault == "staging_filename":
        raw["staging_filename"] = "../unrelated-file"
    elif fault == "version":
        raw["contract_version"] = "future"
    raw["preparation_id"] = "artifact.materialization.preparation." + sha(
        {k: v for k, v in raw.items() if k != "preparation_id"}
    )
    if fault == "preparation_id":
        raw["preparation_id"] = "artifact.materialization.preparation." + "0" * 64
    before, count = _files(tmp_path), len(case[1].calls)
    with pytest.raises(ValueError):
        _reconcile(ArtifactMaterializationPreparation.model_validate_json(json.dumps(raw)), case)
    assert _files(tmp_path) == before and len(case[1].calls) == count


def test_absent_preparation_never_admits_a_matching_unreceipted_file(tmp_path):
    case = _case(tmp_path)
    target = Path(case[0].destination_directory) / case[0].checkpoint.request.filename
    target.write_bytes(b"original")
    before = _files(tmp_path)
    with pytest.raises(TypeError, match="explicit materialization preparation"):
        _reconcile(None, case)
    assert _files(tmp_path) == before


def test_retained_staging_alias_is_never_cleaned_or_adopted_by_readonly_reconciliation(
    tmp_path, monkeypatch
):
    from chem_compute_core import file_output

    case = _case(tmp_path)

    def failed_cleanup(*args, **kwargs):
        raise OSError("cleanup interrupted")

    with monkeypatch.context() as interrupted:
        interrupted.setattr(file_output.os, "unlink", failed_cleanup)
        preparation = _lost_reply(case, tmp_path, monkeypatch)
    directory = Path(case[0].destination_directory)
    staging = directory / preparation.staging_filename
    target = directory / case[0].checkpoint.request.filename
    assert staging.stat().st_ino == target.stat().st_ino and target.stat().st_nlink == 2
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="without aliases"):
        _reconcile(preparation, case)
    assert _files(tmp_path) == before and staging.is_file() and target.is_file()


@pytest.mark.parametrize(
    "fault", ["receipt_identity", "reconciliation_id", "version", "collection"]
)
def test_retained_reconciliation_rechecks_composite_and_current_original_source(
    tmp_path, monkeypatch, fault
):
    from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
    from chem_compute_ops.artifact_local_materialization import (
        ArtifactMaterializationReconciliation,
        read_materialization_reconciliation,
    )

    case = _case(tmp_path)
    recovered = _reconcile(_lost_reply(case, tmp_path, monkeypatch), case)
    raw = recovered.model_dump(mode="json")
    if fault == "receipt_identity":
        raw["receipt"]["file_identity"][5] += 1
        raw["receipt"]["receipt_id"] = "artifact.materialization." + sha(
            {k: v for k, v in raw["receipt"].items() if k != "receipt_id"}
        )
    elif fault == "version":
        raw["contract_version"] = "future"
    raw["reconciliation_id"] = "artifact.materialization.reconciliation." + sha(
        {k: v for k, v in raw.items() if k != "reconciliation_id"}
    )
    if fault == "reconciliation_id":
        raw["reconciliation_id"] = "artifact.materialization.reconciliation." + "0" * 64
    collection = case[0].collection_request
    if fault == "collection":
        collection = collection.model_copy(update={"request_id": "foreign.collection"})
    before, count = _files(tmp_path), len(case[1].calls)
    with pytest.raises(ValueError):
        read_materialization_reconciliation(
            ArtifactMaterializationReconciliation.model_validate_json(json.dumps(raw)),
            runner=case[2],
            artifact_store=case[3],
            collection_request=collection,
        )
    assert _files(tmp_path) == before and len(case[1].calls) == count


def test_preexisting_matching_file_never_becomes_the_prepared_file(tmp_path, monkeypatch):
    case = _case(tmp_path)
    target = Path(case[0].destination_directory) / case[0].checkpoint.request.filename
    target.write_bytes(b"original")
    preparation = _lost_reply(case, tmp_path, monkeypatch)
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="original staged identity"):
        _reconcile(preparation, case)
    assert _files(tmp_path) == before


def test_retained_reconciliation_does_not_refresh_identity_after_later_changes(
    tmp_path, monkeypatch
):
    import os

    from chem_compute_ops.artifact_local_materialization import read_materialization_reconciliation

    case = _case(tmp_path)
    recovered = _reconcile(_lost_reply(case, tmp_path, monkeypatch), case)
    path = recovered.receipt.path
    old = path.stat()
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert path.stat().st_ctime_ns != recovered.receipt.file_identity[5]
    before = _files(tmp_path)
    with pytest.raises(ValueError, match="changed after original observation"):
        read_materialization_reconciliation(
            recovered,
            runner=case[2],
            artifact_store=case[3],
            collection_request=case[0].collection_request,
        )
    assert _files(tmp_path) == before


def test_saved_preparation_and_reconciliation_restore_in_new_source_process(tmp_path, monkeypatch):
    import json
    import os
    import subprocess
    import sys

    case = _case(tmp_path)
    recovered = _reconcile(_lost_reply(case, tmp_path, monkeypatch), case)
    (tmp_path / "reconciliation.json").write_text(recovered.model_dump_json())
    (tmp_path / "transport.json").write_text(case[2].transport_profile.model_dump_json())
    script = tmp_path / "recover.py"
    script.write_text("""import sys
from pathlib import Path
from datetime import UTC, datetime, timedelta
from chem_compute_core import authorization
from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationReconciliation, reconcile_materialized_artifact, read_materialization_reconciliation
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
root = Path(sys.argv[1])
saved = ArtifactMaterializationReconciliation.model_validate_json((root/'reconciliation.json').read_text())
profile = SshSlurmTransportProfile.model_validate_json((root/'transport.json').read_text())
class Forbidden:
    transport_profile = profile
    def run(self, **kwargs):
        raise AssertionError('reconciliation must not invoke transport')
class ReadOnlyStore(LocalArtifactStoreAdapter):
    def write(self, request):
        raise AssertionError('reconciliation must not write artifacts')
future = datetime.now(UTC) + timedelta(days=1000)
authorization._normalized_utc_timestamp = lambda now: now if now is not None else future
runner = SshSlurmRunner(transport_profile=profile, executor=Forbidden(), state_store=SqliteDurableStateStore(database_path=root/'state.sqlite3'), state_namespace='test.restart')
store = ReadOnlyStore(saved.preparation.request.checkpoint.request.destination.profile)
request = saved.preparation.request.collection_request
fresh = reconcile_materialized_artifact(saved.preparation, runner=runner, artifact_store=store, collection_request=request)
assert fresh == saved
assert read_materialization_reconciliation(saved, runner=runner, artifact_store=store, collection_request=request) == saved
print(fresh.model_dump_json())
""")
    before, count = _files(tmp_path), len(case[1].calls)
    completed = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        capture_output=True,
        text=True,
        env={
            **{k: v for k, v in os.environ.items() if k != "CHEM_COMPUTE_EVIDENCE_ROOT"},
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == recovered.model_dump(mode="json")
    assert _files(tmp_path) == before and len(case[1].calls) == count
