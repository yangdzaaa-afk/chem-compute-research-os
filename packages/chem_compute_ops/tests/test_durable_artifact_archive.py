"""Latest durable ownership gates actual immutable single-file archival."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from chem_compute_core.durable_state import (
    DurableStateRecord,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.durable_state import (
    durable_state_payload_sha256 as digest,
)
from chem_compute_ops.durable_artifact_archive import (
    DURABLE_ARTIFACT_ARCHIVE_VERSION,
    DurableArtifactArchiveError,
    DurableArtifactArchiver,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from .test_local_artifact_store import _ticket
from .test_ssh_slurm_artifact_archive import _archive_case, _StoreSpy

SOURCE = "a" * 64


@pytest.fixture
def case(tmp_path):
    request, collected, executor, runner, delegate = _archive_case(tmp_path)
    journal = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
    return (
        request,
        digest(collected.model_dump(mode="json")),
        executor,
        runner,
        _StoreSpy(delegate),
        journal,
    )


def _execute(case, *, archiver=None, request=None, guard=lambda: None, **kwargs):
    original, collection_sha, _, runner, store, journal = case
    return (archiver or DurableArtifactArchiver(store=journal)).execute(
        request or original,
        runner=runner,
        artifact_store=store,
        source_sha256=SOURCE,
        expected_collection_sha256=collection_sha,
        guard=guard,
        **kwargs,
    )


def test_archive_and_new_instance_completed_replay_use_exact_original_bytes(case):
    request, _, executor, _, store, journal = case
    archiver = DurableArtifactArchiver(store=journal)
    result = _execute(case, archiver=archiver)
    assert result.readback.content == b"\x00\xfforiginal bytes"
    assert result.readback.complete
    assert result.record.schema_ref == DURABLE_ARTIFACT_ARCHIVE_VERSION
    assert result.record.payload["active"] is False
    assert result.record.payload["checkpoint"]["pending_write"] is None
    assert result.record.payload["checkpoint"]["descriptor_write_receipt"]
    assert archiver.read(archiver.archive_id_for(request)) == result.record
    assert len(store.writes) == 2
    before = (len(executor.calls), len(store.writes), result.record.revision)
    expired = request.model_copy(deep=True)
    expired.destination.authorization_ticket.expires_at = datetime.now(UTC) - timedelta(days=1)

    def forbidden():
        pytest.fail("completed recovery requested current write authority")

    replay = _execute(case, request=expired, guard=forbidden)
    assert replay.record == result.record
    assert replay.readback.content == result.readback.content
    assert (len(executor.calls), len(store.writes), replay.record.revision) == before


def test_completed_recovery_rejects_lower_byte_budget_without_mutation(case):
    request, _, executor, _, store, journal = case
    result = _execute(case)
    before = (len(executor.calls), len(store.writes), result.record)
    limited = request.model_copy(
        update={"max_bytes": result.readback.original_artifact.byte_size - 1}
    )

    def forbidden():
        pytest.fail("completed recovery requested current write authority")

    class ReadOnlyStore:
        def read(self, key):
            return journal.read(key)

        def compare_and_set(self, _request):
            pytest.fail("completed recovery attempted a journal write")

    archiver = DurableArtifactArchiver(store=ReadOnlyStore())
    with pytest.raises(DurableArtifactArchiveError) as stopped:
        _execute(case, archiver=archiver, request=limited, guard=forbidden)
    assert stopped.value.latest_record == result.record
    assert (
        len(executor.calls),
        len(store.writes),
        archiver.read(archiver.archive_id_for(request)),
    ) == before


def test_archive_id_locks_physical_destination_across_metadata_changes(case):
    request, _, _, _, _, journal = case
    archiver = DurableArtifactArchiver(store=journal)
    changed = request.model_copy(deep=True)
    changed = changed.model_copy(
        update={
            "destination": changed.destination.model_copy(
                update={
                    "idempotency_key": "another.idempotency",
                    "operator": "another operator",
                    "authorization_ticket": None,
                }
            ),
            "max_bytes": changed.max_bytes + 1,
        }
    )
    assert archiver.archive_id_for(request) == archiver.archive_id_for(changed)
    changed = changed.model_copy(
        update={"destination": changed.destination.model_copy(update={"object_key": "raw/other"})}
    )
    assert archiver.archive_id_for(request) != archiver.archive_id_for(changed)


@pytest.mark.parametrize("kind", ["raw", "descriptor"])
def test_unknown_object_write_stays_pending_and_cannot_be_reissued(case, kind):
    request, _, executor, _, store, journal = case

    def uncertain(write, delegate):
        receipt = delegate.write(write)
        if write.object_key.endswith(".archive.json") == (kind == "descriptor"):
            raise TimeoutError("unverified store exception")
        return receipt

    store.write_fault = uncertain
    with pytest.raises(DurableArtifactArchiveError) as stopped:
        _execute(case)
    latest = stopped.value.latest_record
    assert latest.payload["checkpoint"]["pending_write"] == kind
    assert latest.payload["active"] is True
    assert "unverified" not in str(stopped.value)
    before = (len(executor.calls), len(store.writes), latest)
    for changed in (request, request.model_copy(update={"max_bytes": 8192})):
        with pytest.raises(DurableArtifactArchiveError):
            _execute(case, request=changed)
    assert (
        len(executor.calls),
        len(store.writes),
        DurableArtifactArchiver(store=journal).read(latest.key.entity_id),
    ) == before


class _FaultStore:
    def __init__(self, delegate, *, fail_at=1, after_commit=False, idempotent=False):
        self.delegate = delegate
        self.fail_at, self.after_commit, self.idempotent = fail_at, after_commit, idempotent
        self.calls = 0

    def read(self, key):
        return self.delegate.read(key)

    def compare_and_set(self, request):
        self.calls += 1
        if self.calls != self.fail_at:
            return self.delegate.compare_and_set(request)
        if not self.after_commit:
            raise OSError("checkpoint not acknowledged")
        receipt = self.delegate.compare_and_set(request)
        if self.idempotent:
            return DurableStateWriteReceipt(
                status=DurableStateWriteStatus.IDEMPOTENT_REPLAY,
                current_revision=receipt.current_revision,
                record=receipt.record,
            )
        raise OSError("checkpoint reply lost after actual commit")


@pytest.mark.parametrize("fail_at", [1, 2, 3])
@pytest.mark.parametrize("after_commit", [False, True])
def test_uncertain_checkpoint_never_advances_or_replaces_durable_latest(
    case, fail_at, after_commit
):
    request, _, executor, _, store, journal = case
    faulty = _FaultStore(journal, fail_at=fail_at, after_commit=after_commit)
    archiver = DurableArtifactArchiver(store=faulty)
    with pytest.raises(DurableArtifactArchiveError) as stopped:
        _execute(case, archiver=archiver)
    latest = DurableArtifactArchiver(store=journal).read(archiver.archive_id_for(request))
    assert stopped.value.latest_record == latest
    assert len(store.writes) == (1 if fail_at == 3 else 0)
    if latest is not None:
        assert latest.payload["active"] is True
        if fail_at == 3 and not after_commit:
            assert latest.payload["checkpoint"]["pending_write"] == "raw"
            assert latest.payload["checkpoint"]["raw_write_receipt"] is None
        before = (len(executor.calls), len(store.writes), latest)
        with pytest.raises(DurableArtifactArchiveError):
            _execute(case)
        assert (len(executor.calls), len(store.writes), journal.read(latest.key)) == before


def test_idempotent_compare_and_set_receipt_is_not_ownership(case):
    request, _, executor, _, store, journal = case
    count = len(executor.calls)
    archiver = DurableArtifactArchiver(
        store=_FaultStore(journal, after_commit=True, idempotent=True)
    )
    with pytest.raises(DurableArtifactArchiveError) as stopped:
        _execute(case, archiver=archiver)
    assert stopped.value.latest_record.payload["active"] is True
    assert len(executor.calls) == count
    assert not store.writes
    assert archiver.read(archiver.archive_id_for(request)) == stopped.value.latest_record


def test_confirmed_raw_prefix_resumes_descriptor_without_remote_reread(case):
    request, _, executor, _, store, _ = case
    restricted = request.model_copy(deep=True)
    restricted = restricted.model_copy(
        update={
            "destination": restricted.destination.model_copy(
                update={
                    "authorization_ticket": _ticket(
                        request.destination.profile.profile_id,
                        storage_bytes=len(b"\x00\xfforiginal bytes"),
                    )
                }
            )
        }
    )
    with pytest.raises(DurableArtifactArchiveError) as stopped:
        _execute(case, request=restricted)
    prefix = stopped.value.latest_record
    assert prefix.payload["active"] is False
    assert prefix.payload["checkpoint"]["pending_write"] is None
    assert prefix.payload["checkpoint"]["raw_write_receipt"]
    assert not prefix.payload["checkpoint"]["descriptor_write_receipt"]
    count = len(executor.calls)
    executor.responses = []
    resumed = _execute(case)
    assert resumed.readback.complete
    assert resumed.record.payload["active"] is False
    assert len(executor.calls) == count
    assert len(store.writes) == 2
    assert (
        resumed.record.payload["checkpoint"]["raw_write_receipt"]
        == prefix.payload["checkpoint"]["raw_write_receipt"]
    )


def test_two_archiver_instances_have_exactly_one_writer(case):
    request, _, executor, _, store, journal = case
    barrier = Barrier(2)

    class RacingStore:
        def __init__(self):
            self.waited = False

        def read(self, key):
            result = journal.read(key)
            if not self.waited:
                self.waited = True
                barrier.wait(timeout=10)
            return result

        def compare_and_set(self, write):
            return journal.compare_and_set(write)

    def run(_):
        try:
            return _execute(case, archiver=DurableArtifactArchiver(store=RacingStore()))
        except DurableArtifactArchiveError as error:
            return error

    count = len(executor.calls)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, range(2)))
    assert sum(not isinstance(value, Exception) for value in results) == 1
    assert len(store.writes) == 2
    assert len(executor.calls) == count + 1
    record = DurableArtifactArchiver(store=journal).read(
        DurableArtifactArchiver(store=journal).archive_id_for(request)
    )
    assert record.payload["active"] is False
    assert record.payload["checkpoint"]["descriptor_write_receipt"]


@pytest.mark.parametrize("when", ["before_write", "after_write"])
def test_owner_drift_next_to_actual_write_stops_without_overwriting_latest(case, monkeypatch, when):
    request, _, _, runner, store, journal = case
    archiver = DurableArtifactArchiver(store=journal)
    archive_id = archiver.archive_id_for(request)
    stolen = []

    def replace_owner():
        record = journal.read(archiver._key(archive_id))
        checkpoint = record.payload["checkpoint"] if record else None
        if not stolen and checkpoint and checkpoint["pending_write"] == "raw":
            receipt = journal.compare_and_set(
                DurableStateWriteRequest(
                    key=record.key,
                    schema_ref=record.schema_ref,
                    expected_revision=record.revision,
                    payload={**record.payload, "owner_id": "f" * 32},
                    recorded_at=datetime.now(UTC),
                )
            )
            stolen.append(receipt.record)

    if when == "before_write":
        read = runner.read_artifact_collection

        def source_read(current):
            result = read(current)
            replace_owner()
            return result

        monkeypatch.setattr(runner, "read_artifact_collection", source_read)
    else:

        def write(current, delegate):
            result = delegate.write(current)
            replace_owner()
            return result

        store.write_fault = write
    with pytest.raises(DurableArtifactArchiveError) as stopped:
        _execute(case, archiver=archiver)
    assert len(stolen) == 1
    assert stopped.value.latest_record == stolen[0] == archiver.read(archive_id)
    assert len(store.writes) == (0 if when == "before_write" else 1)
    assert stolen[0].payload["checkpoint"]["pending_write"] == "raw"
    assert not stolen[0].payload["checkpoint"]["raw_write_receipt"]


@pytest.mark.parametrize("fault", ["schema", "hash", "active", "source", "checkpoint", "key"])
def test_read_refuses_untrusted_record_shape_or_binding(case, fault):
    request, _, _, _, _, _ = case
    result = _execute(case)
    record = result.record
    payload = dict(record.payload)
    if fault == "schema":
        record = record.model_copy(update={"schema_ref": "foreign.schema"})
    elif fault == "hash":
        record = record.model_copy(update={"payload_sha256": "0" * 64})
    else:
        if fault == "active":
            payload["active"] = 1
        elif fault == "source":
            payload["source_sha256"] = "invalid"
        elif fault == "checkpoint":
            payload["checkpoint"] = dict(payload["checkpoint"], pending_write="raw")
        else:
            payload["request"] = request.model_copy(
                update={
                    "destination": request.destination.model_copy(update={"object_key": "other"})
                }
            ).model_dump(mode="json")
        record = DurableStateRecord.issue(
            key=record.key,
            schema_ref=record.schema_ref,
            revision=record.revision,
            payload=payload,
            recorded_at=record.recorded_at,
        )

    class CorruptStore:
        def read(self, _key):
            return record

        def compare_and_set(self, _request):
            pytest.fail("untrusted read tried to write")

    archiver = DurableArtifactArchiver(store=CorruptStore())
    with pytest.raises(ValueError):
        archiver.read(archiver.archive_id_for(request))


@pytest.mark.parametrize("fault", ["source", "collection", "destination_metadata"])
def test_existing_archive_rejects_new_binding_without_object_or_transport_calls(case, fault):
    request, collection_sha, executor, runner, store, journal = case
    _execute(case)
    changed = request.model_copy(deep=True)
    if fault == "destination_metadata":
        changed = changed.model_copy(
            update={
                "destination": changed.destination.model_copy(
                    update={"idempotency_key": "substitute"}
                )
            }
        )
    before = (len(executor.calls), len(store.writes))
    with pytest.raises(DurableArtifactArchiveError):
        DurableArtifactArchiver(store=journal).execute(
            changed,
            runner=runner,
            artifact_store=store,
            source_sha256="b" * 64 if fault == "source" else SOURCE,
            expected_collection_sha256="b" * 64 if fault == "collection" else collection_sha,
            guard=lambda: pytest.fail("binding mismatch requested write authority"),
        )
    assert (len(executor.calls), len(store.writes)) == before
