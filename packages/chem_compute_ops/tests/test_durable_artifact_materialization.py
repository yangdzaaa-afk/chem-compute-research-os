"""Latest durable ownership gates one exclusive original-file publication."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier, Event

import pytest
from chem_compute_core.durable_state import (
    DurableStateRecord,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_ops.artifact_local_materialization import (
    ArtifactMaterializationPreparation,
    reconcile_materialized_artifact,
)
from chem_compute_ops.durable_artifact_materialization import (
    DURABLE_ARTIFACT_MATERIALIZATION_VERSION,
    DurableArtifactMaterializationError,
    DurableArtifactMaterializer,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from .test_artifact_local_materialization import _case

SOURCE = "a" * 64


@pytest.fixture
def case(tmp_path):
    request, executor, runner, store = _case(tmp_path, b"\0\xfforiginal bytes")
    journal = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
    return request, executor, runner, store, journal


def _execute(case, *, materializer=None, request=None, guard=lambda: None, **kwargs):
    original, _, runner, store, journal = case
    return (materializer or DurableArtifactMaterializer(store=journal)).execute(
        request or original,
        runner=runner,
        artifact_store=store,
        source_sha256=SOURCE,
        expected_collection_sha256=digest(
            original.checkpoint.source.collection_result.model_dump(mode="json")
        ),
        guard=guard,
        **kwargs,
    )


def _target(request):
    return Path(request.destination_directory) / request.checkpoint.request.filename


def _lost_publication(case, monkeypatch):
    from chem_compute_core import file_output

    link = file_output.os.link

    def lose_reply(*args, **kwargs):
        link(*args, **kwargs)
        raise OSError("publication reply lost after actual link")

    with monkeypatch.context() as changed:
        changed.setattr(file_output.os, "link", lose_reply)
        with pytest.raises(DurableArtifactMaterializationError) as stopped:
            _execute(case)
    return stopped.value.latest_record


def _confirmation_arguments(case, record):
    request, _, runner, store, _ = case
    observed = reconcile_materialized_artifact(
        ArtifactMaterializationPreparation.model_validate(record.payload["preparation"]),
        runner=runner,
        artifact_store=store,
        collection_request=request.collection_request,
    )
    return {
        "expected_record_sha256": digest(record.model_dump(mode="json")),
        "source_sha256": SOURCE,
        "expected_collection_sha256": record.payload["collection_sha256"],
        "max_bytes": request.max_bytes,
        "max_record_bytes": 128000000,
        "expected_reconciliation_sha256": digest(observed.model_dump(mode="json")),
        "runner": runner,
        "artifact_store": store,
        "guard": lambda: None,
    }


def _confirm(case, record, *, materializer=None, **changes):
    arguments = _confirmation_arguments(case, record)
    arguments.update(changes)
    return (materializer or DurableArtifactMaterializer(store=case[4])).confirm_publication(
        record.key.entity_id, **arguments
    )


def test_confirm_lost_publication_preserves_original_state_without_republishing(case, monkeypatch):
    from chem_compute_ops import durable_artifact_materialization as module

    request, executor, _, _, journal = case
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    identity = _target(request).stat()
    files = sorted(Path(request.destination_directory).iterdir())
    calls = len(executor.calls)

    def forbidden(*args, **kwargs):
        pytest.fail("confirmation attempted publication")

    monkeypatch.setattr(module, "materialize_archived_artifact", forbidden)
    materializer = DurableArtifactMaterializer(store=journal)
    outcome = materializer.confirm_publication(pending.key.entity_id, **arguments)
    assert outcome.record.revision == pending.revision + 1
    assert outcome.record.payload == {
        **pending.payload,
        "receipt": outcome.receipt.model_dump(mode="json"),
        "active": False,
        "publication_pending": False,
    }
    assert _target(request).stat() == identity
    assert sorted(Path(request.destination_directory).iterdir()) == files
    assert len(executor.calls) == calls
    assert journal.read(pending.key) == outcome.record
    assert _execute(case).record == outcome.record


def test_confirm_completed_exact_latest_replay_is_readonly_and_old_pending_pin_stops(
    case, monkeypatch
):
    pending = _lost_publication(case, monkeypatch)
    completed = _confirm(case, pending)
    journal = case[4]

    class ReadOnlyStore:
        def read(self, key):
            return journal.read(key)

        def compare_and_set(self, _write):
            pytest.fail("completed confirmation attempted a database write")

    def forbidden():
        pytest.fail("completed confirmation requested current authority")

    materializer = DurableArtifactMaterializer(store=ReadOnlyStore())
    assert _confirm(case, completed.record, materializer=materializer, guard=forbidden) == completed
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _confirm(case, pending, materializer=materializer, guard=forbidden)
    assert stopped.value.latest_record == completed.record


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("expected_record_sha256", "b" * 64),
        ("expected_record_sha256", None),
        ("expected_record_sha256", "A" * 64),
        ("source_sha256", "b" * 64),
        ("source_sha256", 1),
        ("expected_collection_sha256", "b" * 64),
        ("expected_collection_sha256", "invalid"),
        ("expected_reconciliation_sha256", "b" * 64),
        ("expected_reconciliation_sha256", None),
        ("max_bytes", 0),
        ("max_bytes", True),
        ("max_bytes", -1),
        ("max_bytes", 1.0),
        ("max_record_bytes", 0),
        ("max_record_bytes", True),
        ("max_record_bytes", -1),
        ("max_record_bytes", float("inf")),
        ("guard", None),
    ],
)
def test_confirm_rejects_wrong_pins_sources_and_strict_budgets_without_writes(
    case, monkeypatch, field, value
):
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    content = _target(case[0]).read_bytes()
    identity = _target(case[0]).stat()
    calls = len(case[1].calls)

    def forbidden():
        pytest.fail("invalid confirmation attempted current authorization")

    arguments["guard"] = forbidden
    arguments[field] = value
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        DurableArtifactMaterializer(store=case[4]).confirm_publication(
            pending.key.entity_id, **arguments
        )
    assert stopped.value.latest_record == pending
    assert case[4].read(pending.key) == pending
    current = _target(case[0]).stat()
    identity_fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    assert tuple(getattr(current, field) for field in identity_fields) == tuple(
        getattr(identity, field) for field in identity_fields
    )
    assert _target(case[0]).read_bytes() == content
    assert len(case[1].calls) == calls


def test_confirm_record_budget_counts_exact_canonical_payload_bytes(case, monkeypatch):
    pending = _lost_publication(case, monkeypatch)
    observed = reconcile_materialized_artifact(
        ArtifactMaterializationPreparation.model_validate(pending.payload["preparation"]),
        runner=case[2],
        artifact_store=case[3],
        collection_request=case[0].collection_request,
    )
    payload = {
        **pending.payload,
        "receipt": observed.receipt.model_dump(mode="json"),
        "active": False,
        "publication_pending": False,
    }
    size = len(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    )
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _confirm(case, pending, max_record_bytes=size - 1)
    assert stopped.value.latest_record == pending
    completed = _confirm(case, pending, max_record_bytes=size)
    assert completed.record.payload == payload


@pytest.mark.parametrize(
    "fault", ["missing", "same_bytes_new_inode", "different_bytes", "hardlink", "symlink", "mtime"]
)
def test_confirm_never_adopts_changed_or_aliased_final_files(case, monkeypatch, fault):
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    target = _target(case[0])
    original = target.stat()
    if fault in {"missing", "same_bytes_new_inode", "symlink"}:
        # Keep the original inode alive so a replacement cannot reuse it.
        retained = target.with_name("retained-original")
        target.rename(retained)
        if fault == "same_bytes_new_inode":
            target.write_bytes(retained.read_bytes())
        elif fault == "symlink":
            target.symlink_to(retained)
    elif fault == "different_bytes":
        target.write_bytes(b"changed bytes")
    elif fault == "hardlink":
        os.link(target, target.with_name("additional-alias"))
    else:
        os.utime(target, ns=(original.st_atime_ns, original.st_mtime_ns + 1))
    files = sorted(target.parent.iterdir())
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        DurableArtifactMaterializer(store=case[4]).confirm_publication(
            pending.key.entity_id, **arguments
        )
    assert stopped.value.latest_record == pending
    assert case[4].read(pending.key) == pending
    assert sorted(target.parent.iterdir()) == files


@pytest.mark.parametrize("fault", ["missing_record", "unprepared", "unpublished"])
def test_confirm_requires_original_preparation_and_actual_publication(case, monkeypatch, fault):
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    materializer = DurableArtifactMaterializer(store=case[4])
    identity = pending.key.entity_id
    expected = pending
    if fault == "missing_record":
        identity = "artifact-materialization." + "f" * 64
        expected = None
    elif fault == "unpublished":
        _target(case[0]).unlink()
    else:
        expected = (
            case[4]
            .compare_and_set(
                DurableStateWriteRequest(
                    key=pending.key,
                    schema_ref=pending.schema_ref,
                    expected_revision=pending.revision,
                    payload={**pending.payload, "preparation": None, "publication_pending": False},
                    recorded_at=datetime.now(UTC),
                )
            )
            .record
        )
        arguments["expected_record_sha256"] = digest(expected.model_dump(mode="json"))
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        materializer.confirm_publication(identity, **arguments)
    assert stopped.value.latest_record == expected
    assert materializer.read(identity) == expected


@pytest.mark.parametrize("after_commit", [False, True])
def test_confirm_uncertain_commit_preserves_actual_latest_without_compensation(
    case, monkeypatch, after_commit
):
    pending = _lost_publication(case, monkeypatch)
    store = _FaultStore(case[4], fail_at=1, after_commit=after_commit)
    materializer = DurableArtifactMaterializer(store=store)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _confirm(case, pending, materializer=materializer)
    latest = case[4].read(pending.key)
    assert stopped.value.latest_record == latest
    assert store.calls == 1
    assert latest.revision == pending.revision + int(after_commit)
    assert (latest.payload["receipt"] is not None) is after_commit
    if after_commit:
        with pytest.raises(DurableArtifactMaterializationError) as retried:
            _confirm(case, pending, materializer=materializer)
        assert retried.value.latest_record == latest
        assert store.calls == 1


@pytest.mark.parametrize("when", ["before", "after", "non_none"])
def test_confirm_guard_failure_preserves_actual_latest(case, monkeypatch, when):
    pending = _lost_publication(case, monkeypatch)
    calls = 0

    def guard():
        nonlocal calls
        calls += 1
        if when == "non_none":
            return True
        if calls == (2 if when == "after" else 1):
            raise ValueError("current confirmation authority changed")

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _confirm(case, pending, guard=guard)
    latest = case[4].read(pending.key)
    assert stopped.value.latest_record == latest
    assert latest.revision == pending.revision + int(when == "after")
    assert (latest.payload["receipt"] is not None) is (when == "after")


def test_confirm_race_has_one_updated_winner_and_no_idempotent_ownership(case, monkeypatch):
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    barrier = Barrier(2)
    statuses = []

    class RacingStore:
        def read(self, key):
            return case[4].read(key)

        def compare_and_set(self, write):
            barrier.wait(timeout=10)
            result = case[4].compare_and_set(write)
            statuses.append(result.status)
            return result

    def confirm():
        try:
            return DurableArtifactMaterializer(store=RacingStore()).confirm_publication(
                pending.key.entity_id, **arguments
            )
        except DurableArtifactMaterializationError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: confirm(), range(2)))
    assert statuses.count(DurableStateWriteStatus.UPDATED) == 1
    assert statuses.count(DurableStateWriteStatus.IDEMPOTENT_REPLAY) == 1
    assert (
        sum(not isinstance(value, DurableArtifactMaterializationError) for value in outcomes) == 1
    )
    latest = case[4].read(pending.key)
    assert latest.revision == pending.revision + 1
    for outcome in outcomes:
        if isinstance(outcome, DurableArtifactMaterializationError):
            assert outcome.latest_record == latest
        else:
            assert outcome.record == latest


def test_confirm_cas_conflict_preserves_other_owner_record(case, monkeypatch):
    pending = _lost_publication(case, monkeypatch)
    stolen = None

    class ConflictingStore:
        def read(self, key):
            return case[4].read(key)

        def compare_and_set(self, write):
            nonlocal stolen
            stolen = (
                case[4]
                .compare_and_set(
                    write.model_copy(update={"payload": {**pending.payload, "owner_id": "b" * 32}})
                )
                .record
            )
            return case[4].compare_and_set(write)

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _confirm(case, pending, materializer=DurableArtifactMaterializer(store=ConflictingStore()))
    assert stopped.value.latest_record == stolen
    assert case[4].read(pending.key) == stolen
    assert stolen.payload["receipt"] is None


def test_confirm_does_not_refresh_first_full_file_observation(case, monkeypatch):
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    target = _target(case[0])
    before = target.stat()
    alias = target.with_name("temporary-observer-alias")
    os.link(target, alias)
    alias.unlink()
    after = target.stat()
    assert after.st_ino == before.st_ino
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_nlink == 1
    assert after.st_ctime_ns != before.st_ctime_ns
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        DurableArtifactMaterializer(store=case[4]).confirm_publication(
            pending.key.entity_id, **arguments
        )
    assert stopped.value.latest_record == pending
    assert case[4].read(pending.key) == pending
    assert target.stat() == after


def test_confirm_post_commit_file_drift_preserves_actual_completed_record(case, monkeypatch):
    pending = _lost_publication(case, monkeypatch)
    arguments = _confirmation_arguments(case, pending)
    calls = 0

    class DriftingStore:
        def read(self, key):
            return case[4].read(key)

        def compare_and_set(self, write):
            nonlocal calls
            calls += 1
            result = case[4].compare_and_set(write)
            _target(case[0]).write_bytes(b"changed after successful state commit")
            return result

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        DurableArtifactMaterializer(store=DriftingStore()).confirm_publication(
            pending.key.entity_id, **arguments
        )
    latest = case[4].read(pending.key)
    assert calls == 1
    assert stopped.value.latest_record == latest
    assert latest.revision == pending.revision + 1
    assert latest.payload["receipt"] is not None
    with pytest.raises(DurableArtifactMaterializationError) as replay:
        _execute(case)
    assert replay.value.latest_record == latest


def test_confirm_guard_file_drift_is_rejected_before_state_commit(case, monkeypatch):
    pending = _lost_publication(case, monkeypatch)

    def guard():
        _target(case[0]).write_bytes(b"file changed while checking current authority")

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _confirm(case, pending, guard=guard)
    assert stopped.value.latest_record == pending
    assert case[4].read(pending.key) == pending


@pytest.mark.parametrize("phase", ["before_link", "two_links"])
def test_confirm_never_completes_a_live_writer_before_single_final_link(case, monkeypatch, phase):
    from chem_compute_core import file_output

    reached = Event()
    release = Event()
    actual = file_output.os.link

    def pause_link(*args, **kwargs):
        if phase == "two_links":
            actual(*args, **kwargs)
        reached.set()
        assert release.wait(timeout=10)
        if phase == "before_link":
            actual(*args, **kwargs)

    monkeypatch.setattr(file_output.os, "link", pause_link)
    with ThreadPoolExecutor(max_workers=1) as pool:
        writer = pool.submit(_execute, case)
        try:
            assert reached.wait(timeout=10)
            materializer = DurableArtifactMaterializer(store=case[4])
            pending = materializer.read(materializer.materialization_id_for(case[0]))
            assert pending.payload["preparation"] is not None
            assert pending.payload["publication_pending"] is True
            if phase == "two_links":
                assert _target(case[0]).stat().st_nlink == 2
            else:
                assert not _target(case[0]).exists()

            def forbidden():
                pytest.fail("unpublished or aliased file requested confirmation authority")

            with pytest.raises(DurableArtifactMaterializationError) as stopped:
                materializer.confirm_publication(
                    pending.key.entity_id,
                    expected_record_sha256=digest(pending.model_dump(mode="json")),
                    source_sha256=SOURCE,
                    expected_collection_sha256=pending.payload["collection_sha256"],
                    expected_reconciliation_sha256="b" * 64,
                    max_bytes=case[0].max_bytes,
                    max_record_bytes=128000000,
                    runner=case[2],
                    artifact_store=case[3],
                    guard=forbidden,
                )
            assert stopped.value.latest_record == pending
            assert case[4].read(pending.key) == pending
            release.set()
            completed = writer.result(timeout=10)
            assert completed.record.revision == pending.revision + 1
            assert _target(case[0]).stat().st_nlink == 1
        finally:
            release.set()


@pytest.mark.parametrize("winner", ["writer", "confirmer"])
def test_confirm_and_live_original_writer_never_reset_the_completed_record(
    case, monkeypatch, winner
):
    from chem_compute_ops import durable_artifact_materialization as module

    published = Event()
    release = Event()
    actual = module.materialize_archived_artifact

    def pause_writer(*args, **kwargs):
        receipt = actual(*args, **kwargs)
        published.set()
        assert release.wait(timeout=10)
        return receipt

    def writer():
        try:
            return _execute(case)
        except DurableArtifactMaterializationError as error:
            return error

    monkeypatch.setattr(module, "materialize_archived_artifact", pause_writer)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(writer)
        try:
            assert published.wait(timeout=10)
            pending = DurableArtifactMaterializer(store=case[4]).read(
                DurableArtifactMaterializer.materialization_id_for(case[0])
            )
            arguments = _confirmation_arguments(case, pending)
            writer_outcome = None

            def guard():
                nonlocal writer_outcome
                if winner == "writer" and writer_outcome is None:
                    release.set()
                    writer_outcome = future.result(timeout=10)

            arguments["guard"] = guard
            materializer = DurableArtifactMaterializer(store=case[4])
            if winner == "writer":
                with pytest.raises(DurableArtifactMaterializationError) as stopped:
                    materializer.confirm_publication(pending.key.entity_id, **arguments)
                latest = stopped.value.latest_record
                assert writer_outcome.record == latest
            else:
                latest = materializer.confirm_publication(pending.key.entity_id, **arguments).record
                release.set()
                writer_outcome = future.result(timeout=10)
                assert isinstance(writer_outcome, DurableArtifactMaterializationError)
                assert writer_outcome.latest_record == latest
            assert latest.revision == pending.revision + 1
            assert latest.payload["receipt"] is not None
            assert latest.payload["active"] is False
            assert latest.payload["owner_id"] == pending.payload["owner_id"]
            assert case[4].read(pending.key) == latest
        finally:
            release.set()


@pytest.mark.parametrize("authority", ["expired", "missing"])
def test_completed_new_instance_recovery_is_readonly_and_preserves_original_receipt(
    case, authority
):
    request, executor, _, _, journal = case
    result = _execute(case)
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"
    assert result.record.schema_ref == DURABLE_ARTIFACT_MATERIALIZATION_VERSION
    assert result.record.payload["active"] is False
    assert result.record.payload["publication_pending"] is False
    assert result.record.payload["preparation"]
    assert result.record.payload["receipt"] == result.receipt.model_dump(mode="json")
    before = len(executor.calls), result.record
    expired = request.model_copy(deep=True)
    if authority == "expired":
        expired.authorization_ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    else:
        expired = expired.model_copy(update={"authorization_ticket": None})
    expired = expired.model_copy(update={"operator": "new observer", "purpose": "history"})

    def forbidden():
        pytest.fail("historical recovery requested current write authority")

    class ReadOnlyStore:
        def read(self, key):
            return journal.read(key)

        def compare_and_set(self, _request):
            pytest.fail("historical recovery attempted a journal write")

    materializer = DurableArtifactMaterializer(store=ReadOnlyStore())
    replay = _execute(case, materializer=materializer, request=expired, guard=forbidden)
    assert replay.receipt == result.receipt
    assert replay.record == result.record
    assert (len(executor.calls), materializer.read(result.record.key.entity_id)) == before


def test_completed_recovery_rechecks_lower_current_budget_without_writes(case):
    request, executor, _, _, journal = case
    result = _execute(case)
    limited = request.model_copy(
        update={"max_bytes": result.receipt.original_artifact.byte_size - 1}
    )

    def forbidden():
        pytest.fail("budget refusal tried current authority")

    class ReadOnlyStore:
        def read(self, key):
            return journal.read(key)

        def compare_and_set(self, _write):
            pytest.fail("budget refusal attempted a journal write")

    count = len(executor.calls)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(
            case,
            materializer=DurableArtifactMaterializer(store=ReadOnlyStore()),
            request=limited,
            guard=forbidden,
        )
    assert stopped.value.latest_record == result.record
    assert len(executor.calls) == count
    assert journal.read(result.record.key) == result.record


def test_identity_locks_physical_destination_independently_of_authority_and_archive(case):
    request, _, _, _, journal = case
    materializer = DurableArtifactMaterializer(store=journal)
    changed = request.model_copy(
        update={
            "authorization_ticket": None,
            "max_bytes": 1,
            "operator": "other",
            "purpose": "other",
        }
    )
    assert materializer.materialization_id_for(changed) == materializer.materialization_id_for(
        request
    )
    changed = changed.model_copy(
        update={
            "checkpoint": changed.checkpoint.model_copy(
                update={
                    "request": changed.checkpoint.request.model_copy(update={"max_bytes": 10000})
                }
            )
        }
    )
    assert materializer.materialization_id_for(changed) == materializer.materialization_id_for(
        request
    )
    changed = request.model_copy(
        update={"destination_directory": request.destination_directory + "-other"}
    )
    assert materializer.materialization_id_for(changed) != materializer.materialization_id_for(
        request
    )


class _FaultStore:
    def __init__(self, delegate, *, fail_at, after_commit=False, idempotent=False):
        self.delegate, self.fail_at = delegate, fail_at
        self.after_commit, self.idempotent = after_commit, idempotent
        self.calls = 0

    def read(self, key):
        return self.delegate.read(key)

    def compare_and_set(self, write):
        self.calls += 1
        if self.calls != self.fail_at:
            return self.delegate.compare_and_set(write)
        if not self.after_commit:
            raise OSError("journal not acknowledged")
        receipt = self.delegate.compare_and_set(write)
        if self.idempotent:
            return DurableStateWriteReceipt(
                status=DurableStateWriteStatus.IDEMPOTENT_REPLAY,
                current_revision=receipt.current_revision,
                record=receipt.record,
            )
        raise OSError("journal reply lost after actual commit")


@pytest.mark.parametrize("fail_at", [1, 2, 3])
@pytest.mark.parametrize("after_commit", [False, True])
def test_uncertain_journal_preserves_actual_latest_and_never_republishes(
    case, fail_at, after_commit
):
    request, executor, _, _, journal = case
    materializer = DurableArtifactMaterializer(
        store=_FaultStore(journal, fail_at=fail_at, after_commit=after_commit)
    )
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer)
    latest = DurableArtifactMaterializer(store=journal).read(
        materializer.materialization_id_for(request)
    )
    assert stopped.value.latest_record == latest
    assert _target(request).exists() == (fail_at == 3)
    if latest is not None:
        count = len(executor.calls)
        if latest.payload["receipt"] is None:
            assert latest.payload["active"] is True
            with pytest.raises(DurableArtifactMaterializationError):
                _execute(case)
        else:
            assert _execute(case).record == latest
        assert journal.read(latest.key) == latest
        assert len(executor.calls) == count


def test_idempotent_claim_receipt_never_grants_publication_ownership(case):
    request, _, _, _, journal = case
    materializer = DurableArtifactMaterializer(
        store=_FaultStore(journal, fail_at=1, after_commit=True, idempotent=True)
    )
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer)
    assert stopped.value.latest_record.payload["active"] is True
    assert not _target(request).exists()
    assert not list(Path(request.destination_directory).iterdir())


def test_lost_publication_reply_keeps_original_preparation_and_pending(case, monkeypatch):
    from chem_compute_core import file_output

    request, executor, _, _, journal = case
    link = file_output.os.link
    calls = 0

    def lose_reply(*args, **kwargs):
        nonlocal calls
        calls += 1
        link(*args, **kwargs)
        raise OSError("unverified publication reply lost")

    monkeypatch.setattr(file_output.os, "link", lose_reply)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case)
    latest = stopped.value.latest_record
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"
    assert latest.payload["preparation"]
    assert latest.payload["active"] is True
    assert latest.payload["publication_pending"] is True
    assert latest.payload["receipt"] is None
    assert "unverified" not in str(stopped.value)
    before = len(executor.calls), journal.read(latest.key)
    for changed in (
        request,
        request.model_copy(update={"max_bytes": 8192, "authorization_ticket": None}),
    ):
        with pytest.raises(DurableArtifactMaterializationError):
            _execute(case, request=changed)
    assert calls == 1
    assert (len(executor.calls), journal.read(latest.key)) == before


def test_known_error_before_preparation_releases_only_own_claim_and_can_retry(case):
    request, _, _, _, journal = case
    calls = 0

    def guard():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("current authority revoked")

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, guard=guard)
    latest = stopped.value.latest_record
    assert latest.payload["active"] is False
    assert latest.payload["preparation"] is None
    assert not _target(request).exists()
    assert journal.read(latest.key) == latest
    assert _execute(case).receipt.path == _target(request)


def test_two_instances_have_exactly_one_publisher(case):
    request, _, _, _, journal = case
    barrier = Barrier(2)

    class RacingStore:
        def __init__(self):
            self.first = True

        def read(self, key):
            result = journal.read(key)
            if self.first:
                self.first = False
                barrier.wait(timeout=10)
            return result

        def compare_and_set(self, write):
            return journal.compare_and_set(write)

    def execute():
        try:
            return _execute(case, materializer=DurableArtifactMaterializer(store=RacingStore()))
        except DurableArtifactMaterializationError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: execute(), range(2)))
    assert sum(not isinstance(value, DurableArtifactMaterializationError) for value in results) == 1
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"


@pytest.mark.parametrize("when", ["before_prepared", "after_prepared", "after_publication"])
def test_external_owner_change_stops_without_overwriting_latest(case, when):
    request, executor, _, _, journal = case
    materializer = DurableArtifactMaterializer(store=journal)
    materialization_id = materializer.materialization_id_for(request)
    stolen = None

    def guard():
        nonlocal stolen
        latest = materializer.read(materialization_id)
        if latest is None or stolen is not None:
            return
        is_prepared = latest.payload["preparation"] is not None
        is_published = _target(request).exists()
        if (
            (when == "before_prepared" and not is_prepared)
            or (when == "after_prepared" and is_prepared and not is_published)
            or (when == "after_publication" and is_published)
        ):
            stolen = journal.compare_and_set(
                DurableStateWriteRequest(
                    key=latest.key,
                    schema_ref=latest.schema_ref,
                    expected_revision=latest.revision,
                    payload=dict(latest.payload, owner_id="b" * 32),
                    recorded_at=datetime.now(UTC),
                )
            ).record

    before = len(executor.calls)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer, guard=guard)
    assert stolen is not None
    assert stopped.value.latest_record == stolen
    assert journal.read(stolen.key) == stolen
    assert _target(request).exists() == (when == "after_publication")
    assert len(executor.calls) == before


@pytest.mark.parametrize("after_publication", [False, True])
def test_revoked_guard_after_preparation_preserves_pending_without_retry(case, after_publication):
    request, _, _, _, journal = case
    materializer = DurableArtifactMaterializer(store=journal)

    def guard():
        latest = materializer.read(materializer.materialization_id_for(request))
        if (
            latest is not None
            and latest.payload["preparation"] is not None
            and _target(request).exists() == after_publication
        ):
            raise ValueError("current authority revoked")

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer, guard=guard)
    latest = stopped.value.latest_record
    assert latest.payload["preparation"]
    assert latest.payload["publication_pending"] is True
    assert latest.payload["active"] is True
    assert _target(request).exists() == after_publication

    def forbidden():
        pytest.fail("pending publication attempted to renew authority")

    with pytest.raises(DurableArtifactMaterializationError):
        _execute(case, guard=forbidden)
    assert journal.read(latest.key) == latest


def test_existing_same_bytes_never_becomes_a_successful_durable_receipt(case):
    request, _, _, _, journal = case
    _target(request).write_bytes(b"\0\xfforiginal bytes")
    original_identity = _target(request).stat().st_ino
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case)
    latest = stopped.value.latest_record
    assert latest.payload["preparation"]
    assert latest.payload["receipt"] is None
    assert latest.payload["publication_pending"] is True
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"
    assert _target(request).stat().st_ino == original_identity
    assert journal.read(latest.key) == latest


@pytest.mark.parametrize("fault", ["source", "collection", "checkpoint"])
def test_existing_latest_rejects_new_source_or_checkpoint(case, fault):
    request, executor, runner, store, journal = case
    result = _execute(case)
    source = SOURCE
    collection = digest(request.checkpoint.source.collection_result.model_dump(mode="json"))
    if fault == "source":
        source = "b" * 64
    elif fault == "collection":
        collection = "b" * 64
    else:
        request = request.model_copy(
            update={
                "checkpoint": request.checkpoint.model_copy(
                    update={
                        "request": request.checkpoint.request.model_copy(
                            update={"max_bytes": 10000}
                        )
                    }
                )
            }
        )
    count = len(executor.calls)
    with pytest.raises(DurableArtifactMaterializationError):
        DurableArtifactMaterializer(store=journal).execute(
            request,
            runner=runner,
            artifact_store=store,
            source_sha256=source,
            expected_collection_sha256=collection,
            guard=lambda: None,
        )
    assert journal.read(result.record.key) == result.record
    assert len(executor.calls) == count


@pytest.mark.parametrize(
    "fault",
    [
        "schema",
        "hash",
        "active",
        "source",
        "preparation",
        "receipt",
        "destination",
        "rehashed_preparation",
        "rehashed_receipt",
    ],
)
def test_read_rejects_corrupt_shape_identity_and_binding(case, fault):
    request, _, _, _, _ = case
    record = _execute(case).record
    payload = deepcopy(record.payload)
    if fault == "schema":
        record = record.model_copy(update={"schema_ref": "unknown"})
    elif fault == "hash":
        record = record.model_copy(update={"payload_sha256": "0" * 64})
    else:
        if fault == "active":
            payload["active"] = 1
        elif fault == "source":
            payload["source_sha256"] = "invalid"
        elif fault == "preparation":
            payload["preparation"] = None
        elif fault == "receipt":
            payload["publication_pending"] = True
        elif fault == "rehashed_preparation":
            preparation = payload["preparation"]
            preparation["collection_result_sha256"] = "b" * 64
            preparation["preparation_id"] = "artifact.materialization.preparation." + digest(
                {key: value for key, value in preparation.items() if key != "preparation_id"}
            )
        elif fault == "rehashed_receipt":
            receipt = payload["receipt"]
            receipt["file_identity"][1] += 1
            receipt["receipt_id"] = "artifact.materialization." + digest(
                {key: value for key, value in receipt.items() if key != "receipt_id"}
            )
        else:
            payload["request"] = request.model_copy(
                update={"destination_directory": request.destination_directory + "-other"}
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

        def compare_and_set(self, _write):
            pytest.fail("untrusted read attempted a journal write")

    with pytest.raises(ValueError):
        DurableArtifactMaterializer(store=CorruptStore()).read(record.key.entity_id)
