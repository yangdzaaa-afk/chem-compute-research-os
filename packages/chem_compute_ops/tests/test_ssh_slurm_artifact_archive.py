"""Original byte reads archive through ArtifactStore; all transport is fake."""

import json

import pytest

from .test_local_artifact_store import _policy, _profile, _ticket
from .test_ssh_slurm_artifact_bytes import _ready
from .test_ssh_slurm_runner import RemoteCommandResult


def _archive_case(tmp_path, content=b"\x00\xfforiginal bytes"):
    from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveRequest

    collection, result, executor, runner, payload = _ready(tmp_path, content=content)
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))]
    profile = _profile(tmp_path)
    request = SshSlurmArtifactArchiveRequest(
        collection_request=collection,
        filename=payload["filename"],
        max_bytes=4096,
        destination={
            "profile": profile,
            "namespace_policy": _policy().model_copy(update={"max_object_bytes": 64000}),
            "object_key": "raw/original-output",
            "authorization_ticket": _ticket(profile.profile_id, storage_bytes=64000),
            "operator": "fixture operator",
            "purpose": "synthetic archive acceptance",
            "idempotency_key": "archive.original",
        },
    )
    return request, result, executor, runner, LocalArtifactStoreAdapter(profile)


@pytest.mark.parametrize("content", [b"", b"\0\xfforiginal bytes"], ids=["empty", "binary"])
def test_original_bytes_and_source_descriptor_round_trip(tmp_path, content):
    from chem_compute_ops.ssh_slurm_artifact_archive import (
        archive_ssh_slurm_artifact,
        read_ssh_slurm_artifact_archive,
    )

    request, collected, executor, runner, store = _archive_case(tmp_path, content)
    saved = []
    checkpoint = archive_ssh_slurm_artifact(
        request, runner=runner, artifact_store=store, on_checkpoint=saved.append
    )
    assert checkpoint.complete
    assert [c.pending_write for c in saved] == ["raw", None, "descriptor", None]
    before = len(executor.calls)
    result = read_ssh_slurm_artifact_archive(
        checkpoint,
        runner=runner,
        artifact_store=store,
        collection_request=request.collection_request,
    )
    assert result.content == content
    assert result.original_artifact == collected.artifact_bundle.artifacts[0]
    assert result.archived_artifact.sha256 == result.original_artifact.sha256
    assert result.archived_artifact.artifact_id != result.original_artifact.artifact_id
    assert result.complete
    assert len(executor.calls) == before


class _StoreSpy:
    def __init__(self, delegate):
        self.delegate = delegate
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version
        self.writes = []
        self.reads = []
        self.write_fault = None
        self.read_fault = None

    def write(self, request):
        self.writes.append(request.model_copy(deep=True))
        if self.write_fault:
            return self.write_fault(request, self.delegate)
        return self.delegate.write(request)

    def read(self, request):
        self.reads.append(request.model_copy(deep=True))
        result = self.delegate.read(request)
        return self.read_fault(result) if self.read_fault else result


def _archive(request, runner, store, *, callback=None, resume=None):
    from chem_compute_ops.ssh_slurm_artifact_archive import archive_ssh_slurm_artifact

    return archive_ssh_slurm_artifact(
        request,
        runner=runner,
        artifact_store=store,
        on_checkpoint=callback or (lambda _cp: None),
        resume_from=resume,
    )


def _read(checkpoint, runner, store, collection_request=None):
    from chem_compute_ops.ssh_slurm_artifact_archive import read_ssh_slurm_artifact_archive

    return read_ssh_slurm_artifact_archive(
        checkpoint,
        runner=runner,
        artifact_store=store,
        collection_request=collection_request or checkpoint.request.collection_request,
    )


def test_completed_replay_uses_only_original_store_reads_under_expired_write_ticket(tmp_path):
    from datetime import UTC, datetime, timedelta

    from .test_ssh_slurm_restart import _durable
    from .test_ssh_slurm_runner import RecordingRemoteExecutor

    request, _, _, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    checkpoint = _archive(request, runner, store)
    expired = request.model_copy(deep=True)
    expired.destination.authorization_ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    executor = RecordingRemoteExecutor([])
    restarted = _durable(tmp_path, executor)
    before = (tmp_path / "state.sqlite3").read_bytes()
    assert _archive(expired, restarted, store, resume=checkpoint) == checkpoint
    assert _read(checkpoint, restarted, store).content == b"\0\xfforiginal bytes"
    assert len(store.writes) == 2
    assert executor.calls == []
    assert (tmp_path / "state.sqlite3").read_bytes() == before


def test_checkpoint_callback_receives_detached_json_snapshots(tmp_path):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveCheckpoint

    request, _, _, runner, store = _archive_case(tmp_path)
    saved = []

    def callback(value):
        saved.append(SshSlurmArtifactArchiveCheckpoint.model_validate_json(value.model_dump_json()))
        value.source.collection_result.artifact_bundle.artifacts[0].sha256 = "0" * 64
        value.request.collection_request.authorization.allowed_actions.clear()

    checkpoint = _archive(request, runner, store, callback=callback)
    assert checkpoint.complete
    assert _read(checkpoint, runner, store).content == b"\0\xfforiginal bytes"
    assert [c.pending_write for c in saved] == ["raw", None, "descriptor", None]
    assert request.collection_request.authorization.allowed_actions


@pytest.mark.parametrize(
    "fault", ["missing", "expired", "action", "command", "target", "profile", "budget", "namespace"]
)
def test_current_store_admission_rejects_without_object_writes(tmp_path, fault):
    from datetime import UTC, datetime, timedelta

    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, _, runner, delegate = _archive_case(tmp_path)
    destination = request.destination
    ticket = destination.authorization_ticket
    if fault == "missing":
        destination = destination.model_copy(update={"authorization_ticket": None})
    elif fault == "expired":
        ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    elif fault == "action":
        ticket.allowed_actions = ["object_store.read"]
    elif fault == "command":
        destination = destination.model_copy(update={"authorization_command": "not permitted"})
    elif fault == "target":
        ticket.target_environment = "other"
    elif fault == "profile":
        ticket.runner_profile_refs = ["unrelated"]
    elif fault == "budget":
        ticket.resource_limits = {"storage_bytes": 0}
    else:
        destination = destination.model_copy(
            update={
                "namespace_policy": destination.namespace_policy.model_copy(
                    update={"allowed_prefixes": ("private/",)}
                )
            }
        )
    request = request.model_copy(update={"destination": destination})
    store = _StoreSpy(delegate)
    with pytest.raises(SshSlurmArtifactArchiveError, match="raw_admission") as stopped:
        _archive(request, runner, store)
    assert stopped.value.admission_receipt.action == "object_store.write"
    if fault not in ("namespace",):
        assert stopped.value.admission_receipt.gate_status == "fail"
    assert store.writes == []
    assert not (tmp_path / "artifact-store").exists()


@pytest.mark.parametrize("stage", ["raw", "descriptor"])
def test_unknown_write_retains_intent_and_is_never_reissued(tmp_path, stage):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, executor, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    saved = []

    def write(request, delegate):
        result = delegate.write(request)
        if (stage == "descriptor") == request.object_key.endswith(".archive.json"):
            raise TimeoutError("unknown after actual write")
        return result

    store.write_fault = write
    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store, callback=saved.append)
    checkpoint = stopped.value.checkpoint
    assert checkpoint.pending_write == stage
    assert (checkpoint.raw_write_receipt is not None) == (stage == "descriptor")
    before = (len(store.writes), len(executor.calls))
    with pytest.raises(SshSlurmArtifactArchiveError, match="unknown_" + stage):
        _archive(request, runner, store, resume=checkpoint)
    assert (len(store.writes), len(executor.calls)) == before
    if stage == "descriptor":
        assert _read(checkpoint, runner, store).complete is False


def test_confirmed_raw_prefix_resumes_with_new_permission_without_remote_reread(tmp_path):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    from .test_ssh_slurm_restart import _durable
    from .test_ssh_slurm_runner import RecordingRemoteExecutor

    request, _, _, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)

    def stop_after_raw(value):
        if value.raw_write_receipt is not None and value.pending_write is None:
            raise RuntimeError("operator checkpoint interruption")

    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store, callback=stop_after_raw)
    prefix = stopped.value.checkpoint
    assert prefix.pending_write is None and not prefix.complete
    assert len(store.writes) == 1
    renewed = request.model_copy(deep=True)
    renewed.destination.authorization_ticket.authorization_ticket_id = "ticket.renewed"
    renewed.destination.authorization_ticket.approval_decision_ref = "decision.renewed"
    renewed = renewed.model_copy(
        update={
            "destination": renewed.destination.model_copy(
                update={"operator": "new operator", "purpose": "resume source descriptor"}
            )
        }
    )
    executor = RecordingRemoteExecutor([])
    restarted = _durable(tmp_path, executor)
    completed = _archive(renewed, restarted, store, resume=prefix)
    assert completed.complete and len(store.writes) == 2 and executor.calls == []
    assert completed.request == prefix.request
    assert completed.raw_write_receipt == prefix.raw_write_receipt
    assert (
        completed.descriptor_destination.authorization_ticket.authorization_ticket_id
        == "ticket.renewed"
    )
    assert _read(completed, restarted, store).content == b"\0\xfforiginal bytes"


@pytest.mark.parametrize(
    "field,value",
    [
        ("content_sha256", "0" * 64),
        ("byte_size", 0),
        ("byte_size", True),
        ("profile_id", "other"),
        ("namespace_id", "other"),
        ("object_key", "other"),
        ("producer_ref", "other"),
        ("manifest_sha256", None),
        ("object_uri", "file:///other"),
        ("persistent_write_scope", "other"),
        ("status", "denied"),
    ],
)
def test_spoofed_store_write_receipt_cannot_confirm_progress(tmp_path, field, value):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, _, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    store.write_fault = lambda request, delegate: delegate.write(request).model_copy(
        update={field: value}
    )
    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store)
    assert stopped.value.checkpoint.pending_write == "raw"
    assert stopped.value.checkpoint.raw_write_receipt is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("content", b"wrong"),
        ("profile_id", "wrong"),
        ("namespace_id", "wrong"),
        ("object_key", "wrong"),
        ("manifest_sha256", "0" * 64),
        ("object_uri", "file:///other"),
        ("media_type", "wrong"),
        ("role", "input"),
        ("producer_ref", "wrong"),
        ("producing_run_id", "wrong"),
        ("integrity_verified", False),
        ("integrity_verified", 1),
    ],
)
def test_spoofed_store_read_receipt_cannot_confirm_progress(tmp_path, field, value):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, _, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    store.read_fault = lambda read: read.model_copy(update={field: value})
    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store)
    assert stopped.value.checkpoint.pending_write == "raw"
    assert stopped.value.checkpoint.raw_write_receipt is None


@pytest.mark.parametrize(
    "fault", ["filename", "key", "namespace", "profile_root", "plan", "handle", "budget"]
)
def test_resume_request_drift_is_rejected_without_write_or_transport(tmp_path, fault):
    request, _, executor, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    checkpoint = _archive(request, runner, store)
    changed = request.model_copy(deep=True)
    if fault == "filename":
        changed = changed.model_copy(update={"filename": "OUTCAR"})
    elif fault == "key":
        changed = changed.model_copy(
            update={
                "destination": changed.destination.model_copy(update={"object_key": "raw/other"})
            }
        )
    elif fault == "namespace":
        policy = changed.destination.namespace_policy.model_copy(update={"namespace_id": "other"})
        changed = changed.model_copy(
            update={
                "destination": changed.destination.model_copy(update={"namespace_policy": policy})
            }
        )
    elif fault == "profile_root":
        profile = changed.destination.profile.model_copy(update={"base_uri": "file:///other"})
        changed = changed.model_copy(
            update={"destination": changed.destination.model_copy(update={"profile": profile})}
        )
    elif fault == "plan":
        changed.collection_request.collection_package.artifact_role_plan["slurm-123.out"] = "input"
    elif fault == "handle":
        changed.collection_request.run_handle.external_id = "999"
    else:
        changed = changed.model_copy(update={"max_bytes": 0})
    before = (len(store.writes), len(executor.calls))
    with pytest.raises(ValueError):
        _archive(changed, runner, store, resume=checkpoint)
    assert (len(store.writes), len(executor.calls)) == before


@pytest.mark.parametrize(
    "fault",
    [
        "source_filename",
        "source_hash",
        "source_role",
        "raw_role",
        "raw_authority",
        "descriptor_authority",
        "descriptor_content",
    ],
)
def test_checkpoint_or_object_drift_is_rejected_on_read(tmp_path, fault):
    from urllib.parse import unquote, urlsplit

    request, _, executor, runner, store = _archive_case(tmp_path)
    checkpoint = _archive(request, runner, store).model_copy(deep=True)
    if fault == "source_filename":
        checkpoint = checkpoint.model_copy(
            update={"source": checkpoint.source.model_copy(update={"filename": "other"})}
        )
    elif fault in ("source_hash", "source_role"):
        artifact = checkpoint.source.collection_result.artifact_bundle.artifacts[0]
        setattr(
            artifact,
            "sha256" if fault == "source_hash" else "role",
            "0" * 64 if fault == "source_hash" else "input",
        )
    elif fault == "raw_role":
        checkpoint.raw_write_receipt.artifact_receipt.role = "input"
    elif fault == "raw_authority":
        checkpoint = checkpoint.model_copy(
            update={"raw_admission_receipt": checkpoint.descriptor_admission_receipt}
        )
    elif fault == "descriptor_authority":
        checkpoint = checkpoint.model_copy(
            update={"descriptor_admission_receipt": checkpoint.raw_admission_receipt}
        )
    else:
        from pathlib import Path

        path = Path(unquote(urlsplit(checkpoint.descriptor_write_receipt.object_uri).path))
        path.write_bytes(b"wrong descriptor")
    before = len(executor.calls)
    with pytest.raises((ValueError, RuntimeError)):
        _read(checkpoint, runner, store)
    assert len(executor.calls) == before


def test_source_history_change_during_write_blocks_confirmation(tmp_path):
    from chem_compute_core.durable_state import DurableStateRecord
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, _, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    original_read = runner._state_store.read
    changed = False

    def read(key):
        record = original_read(key)
        if changed and record is not None and "collections" in key.scope:
            payload = record.model_copy(deep=True).payload
            payload["result"]["artifact_bundle"]["artifacts"][0]["sha256"] = "0" * 64
            return DurableStateRecord.issue(
                key=key,
                schema_ref=record.schema_ref,
                revision=record.revision,
                payload=payload,
                recorded_at=record.recorded_at,
            )
        return record

    runner._state_store.read = read

    def write(request, delegate):
        nonlocal changed
        stored = delegate.write(request)
        changed = True
        return stored

    store.write_fault = write
    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store)
    assert stopped.value.checkpoint.pending_write == "raw"
    assert stopped.value.checkpoint.raw_write_receipt is None
    assert len(store.writes) == 1


def test_checkpoint_saved_to_external_sqlite_recovers_in_new_source_process(tmp_path):
    import os
    import subprocess
    import sys
    from datetime import UTC, datetime

    from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    request, _, _, runner, store = _archive_case(tmp_path)
    checkpoint_store = SqliteDurableStateStore(
        database_path=tmp_path / "archive-checkpoints.sqlite3"
    )
    key = DurableStateKey(scope="test.archive", entity_id="original")
    revision = 0

    def save(value):
        nonlocal revision
        receipt = checkpoint_store.compare_and_set(
            DurableStateWriteRequest(
                key=key,
                schema_ref=value.contract_version,
                expected_revision=revision,
                payload=value.model_dump(mode="json"),
                recorded_at=datetime.now(UTC),
            )
        )
        revision = receipt.current_revision

    checkpoint = _archive(request, runner, store, callback=save)
    assert revision == 4
    script = tmp_path / "recover_archive.py"
    script.write_text("""import json
import sys
from pathlib import Path
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveCheckpoint, read_ssh_slurm_artifact_archive
root = Path(sys.argv[1])
state = SqliteDurableStateStore(database_path=root/'archive-checkpoints.sqlite3')
record = state.read(DurableStateKey(scope='test.archive', entity_id='original'))
checkpoint = SshSlurmArtifactArchiveCheckpoint.model_validate(record.payload)
profile = SshSlurmTransportProfile.model_validate_json((root/'transport.json').read_text())
class ForbiddenExecutor:
    transport_profile = profile
    def run(self, **kwargs):
        raise AssertionError('read-only recovery used remote transport')
runner = SshSlurmRunner(transport_profile=profile, executor=ForbiddenExecutor(), state_store=SqliteDurableStateStore(database_path=root/'state.sqlite3'), state_namespace='test.restart')
result = read_ssh_slurm_artifact_archive(checkpoint, runner=runner, artifact_store=LocalArtifactStoreAdapter(checkpoint.request.destination.profile), collection_request=checkpoint.request.collection_request)
print(json.dumps({'complete':result.complete,'hex':result.content.hex(),'original':result.original_artifact.model_dump(mode='json'),'archived':result.archived_artifact.model_dump(mode='json')}))
""")
    (tmp_path / "transport.json").write_text(runner.transport_profile.model_dump_json())
    snapshots = {
        path: path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file() and path.suffix != ".py"
    }
    completed = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["complete"] and bytes.fromhex(result["hex"]) == b"\0\xfforiginal bytes"
    assert result["original"] == checkpoint.source.collection_result.artifact_bundle.artifacts[
        0
    ].model_dump(mode="json")
    assert result["archived"] == checkpoint.raw_write_receipt.artifact_receipt.model_dump(
        mode="json"
    )
    assert all(path.read_bytes() == data for path, data in snapshots.items())


@pytest.mark.parametrize("fault", ["manifest_only", "expired", "no_collection", "wrong_bytes"])
def test_original_read_permission_or_bytes_cannot_be_bypassed(tmp_path, fault):
    from datetime import UTC, datetime, timedelta

    from chem_compute_ops.remote_artifact_manifest import artifact_manifest_command

    request, _, executor, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    if fault == "manifest_only":
        request.collection_request.authorization.allowed_commands = [
            " ".join(
                artifact_manifest_command(
                    request.collection_request.collection_package.expected_required_files,
                    request.collection_request.collection_package.max_transfer_bytes,
                )
            )
        ]
    elif fault == "expired":
        request.collection_request.authorization.expires_at = datetime.now(UTC) - timedelta(days=1)
    elif fault == "no_collection":
        runner.read_artifact_collection = lambda _request: None
    else:
        executor.responses = [RemoteCommandResult(0, "{}")]
    before = len(executor.calls)
    with pytest.raises((ValueError, RuntimeError)):
        _archive(request, runner, store)
    assert store.writes == []
    assert len(executor.calls) == before + (fault == "wrong_bytes")


def test_expired_ticket_cannot_finish_confirmed_prefix(tmp_path):
    from datetime import UTC, datetime, timedelta

    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, executor, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)

    def stop(value):
        if value.raw_write_receipt is not None and value.pending_write is None:
            raise RuntimeError("stop at confirmed prefix")

    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store, callback=stop)
    expired = request.model_copy(deep=True)
    expired.destination.authorization_ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    before = len(executor.calls)
    with pytest.raises(SshSlurmArtifactArchiveError, match="descriptor_admission") as refused:
        _archive(expired, runner, store, resume=stopped.value.checkpoint)
    assert refused.value.checkpoint.raw_write_receipt == stopped.value.checkpoint.raw_write_receipt
    assert refused.value.checkpoint.pending_write is None
    assert len(store.writes) == 1 and len(executor.calls) == before


def test_latest_saved_pending_intent_survives_callback_failure_without_write(tmp_path):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveError

    request, _, _, runner, delegate = _archive_case(tmp_path)
    store = _StoreSpy(delegate)
    saved = []

    def stop(value):
        saved.append(value)
        raise OSError("checkpoint confirmation lost")

    with pytest.raises(SshSlurmArtifactArchiveError) as stopped:
        _archive(request, runner, store, callback=stop)
    assert saved[-1].pending_write == "raw"
    assert store.writes == []
    with pytest.raises(SshSlurmArtifactArchiveError, match="unknown_raw"):
        _archive(request, runner, store, resume=stopped.value.checkpoint)
    assert store.writes == []


def test_descriptor_contents_bind_actual_original_read_and_raw_store_receipts(tmp_path):
    from pathlib import Path
    from urllib.parse import unquote, urlsplit

    from chem_compute_core.authorization import AuthorizationEvidenceReceiptModel

    request, original, _, runner, store = _archive_case(tmp_path)
    checkpoint = _archive(request, runner, store)
    receipt = checkpoint.descriptor_write_receipt
    content = Path(unquote(urlsplit(receipt.object_uri).path)).read_bytes()
    descriptor = json.loads(content)
    assert descriptor["source"]["collection_result"] == original.model_dump(mode="json")
    assert descriptor["source"]["collection_request"] == request.collection_request.model_dump(
        mode="json"
    )
    assert descriptor["raw_write_receipt"] == checkpoint.raw_write_receipt.model_dump(mode="json")
    read_authority = AuthorizationEvidenceReceiptModel.model_validate(
        descriptor["source"]["read_authorization_receipt"]
    )
    assert read_authority == runner.get_authorization_receipt(read_authority.ref())
    assert read_authority.action == "run.collect"
    assert descriptor["raw_admission_receipt"]["action"] == "object_store.write"
    assert "content" not in descriptor and "descriptor_write_receipt" not in descriptor
