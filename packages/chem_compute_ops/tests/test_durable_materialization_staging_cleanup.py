"""A retained cleanup intent permits one exact unlink, never an uncertain retry."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier

import pytest
from chem_compute_core.durable_state import (
    DurableStateRecord,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationPreparation
from chem_compute_ops.durable_artifact_materialization import (
    DurableArtifactMaterializationError,
    DurableArtifactMaterializer,
)
from chem_compute_ops.durable_materialization_staging_cleanup import (
    DurableMaterializationStagingCleaner,
    DurableMaterializationStagingCleanupError,
)
from chem_compute_ops.materialization_staging_cleanup import plan_materialization_staging_cleanup
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import file_output

from .test_artifact_local_materialization import _case
from .test_durable_artifact_materialization import SOURCE, _confirmation_arguments, _FaultStore
from .test_materialization_staging_cleanup import _request


@pytest.fixture
def case(tmp_path, monkeypatch):
    original, executor, runner, artifact_store = _case(tmp_path)
    journal = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
    materializer = DurableArtifactMaterializer(store=journal)
    unlink = file_output.os.unlink

    def interrupted(name, *args, **kwargs):
        if str(name).startswith(".chem-publish-"):
            raise OSError("interrupted before original staging unlink")
        return unlink(name, *args, **kwargs)

    with monkeypatch.context() as failure:
        failure.setattr(file_output.os, "unlink", interrupted)
        with pytest.raises(DurableArtifactMaterializationError) as stopped:
            materializer.execute(
                original,
                runner=runner,
                artifact_store=artifact_store,
                source_sha256=SOURCE,
                expected_collection_sha256=digest(
                    original.checkpoint.source.collection_result.model_dump(mode="json")
                ),
                guard=lambda: None,
            )
    pending = stopped.value.latest_record
    preparation = ArtifactMaterializationPreparation.model_validate_json(
        json.dumps(pending.payload["preparation"])
    )
    plan = plan_materialization_staging_cleanup(
        preparation,
        runner=runner,
        artifact_store=artifact_store,
        collection_request=original.collection_request,
        max_bytes=original.max_bytes,
    )
    return original, executor, runner, artifact_store, journal, pending, _request(plan)


def _execute(case, *, cleaner=None, **changes):
    arguments = {
        "expected_record_sha256": digest(case[5].model_dump(mode="json")),
        "request": case[6],
        "max_record_bytes": 128000000,
        "runner": case[2],
        "artifact_store": case[3],
        "guard": lambda: None,
    }
    arguments.update(changes)
    return (cleaner or DurableMaterializationStagingCleaner(store=case[4])).execute(
        case[5].key.entity_id, **arguments
    )


def _verify(case, record, *, cleaner=None, **changes):
    arguments = {
        "expected_record_sha256": digest(case[4].read(case[5].key).model_dump(mode="json")),
        "expected_cleanup_record_sha256": digest(record.model_dump(mode="json")),
        "max_bytes": case[0].max_bytes,
        "max_record_bytes": 128000000,
        "runner": case[2],
        "artifact_store": case[3],
    }
    arguments.update(changes)
    return (cleaner or DurableMaterializationStagingCleaner(store=case[4])).verify_completed(
        case[5].key.entity_id, **arguments
    )


def _paths(case):
    preparation = case[6].plan.preparation
    directory = Path(preparation.request.destination_directory)
    return (
        directory / preparation.staging_filename,
        directory / preparation.request.checkpoint.request.filename,
    )


def test_durable_cleanup_retains_original_main_then_existing_confirmation_continues(case):
    from chem_compute_ops.durable_materialization_staging_cleanup import (
        DurableMaterializationStagingCleaner,
    )

    original, _, runner, artifact_store, journal, pending, request = case
    cleaner = DurableMaterializationStagingCleaner(store=journal)
    outcome = cleaner.execute(
        pending.key.entity_id,
        expected_record_sha256=digest(pending.model_dump(mode="json")),
        request=request,
        max_record_bytes=128000000,
        runner=runner,
        artifact_store=artifact_store,
        guard=lambda: None,
    )
    assert outcome.record.revision == 2
    assert outcome.record.payload["receipt"] == outcome.receipt.model_dump(mode="json")
    assert journal.read(pending.key) == pending
    assert outcome.materialization_record == pending
    materializer = DurableArtifactMaterializer(store=journal)
    completed = materializer.confirm_publication(
        pending.key.entity_id, **_confirmation_arguments(case[:5], pending)
    )
    assert (
        cleaner.verify_completed(
            pending.key.entity_id,
            expected_record_sha256=digest(completed.record.model_dump(mode="json")),
            expected_cleanup_record_sha256=digest(outcome.record.model_dump(mode="json")),
            max_bytes=original.max_bytes,
            max_record_bytes=128000000,
            runner=runner,
            artifact_store=artifact_store,
        ).receipt
        == outcome.receipt
    )


@pytest.mark.parametrize("fail_at", [1, 2])
@pytest.mark.parametrize("after_commit", [False, True])
def test_unknown_intent_or_completion_commit_never_retries_unlink(
    case, monkeypatch, fail_at, after_commit
):
    stage, final = _paths(case)
    inode = final.stat().st_ino
    journal = _FaultStore(case[4], fail_at=fail_at, after_commit=after_commit)
    cleaner = DurableMaterializationStagingCleaner(store=journal)
    unlink = file_output.os.unlink
    calls = []

    def observed(name, **kwargs):
        calls.append(name)
        return unlink(name, **kwargs)

    monkeypatch.setattr(file_output.os, "unlink", observed)
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=cleaner)
    error = stopped.value
    latest = cleaner.read(case[5].key.entity_id)
    assert error.latest_record == latest
    assert error.materialization_record == case[5]
    assert len(calls) == int(fail_at == 2)
    assert final.stat().st_ino == inode
    assert stage.exists() is (fail_at == 1)
    assert case[4].read(case[5].key) == case[5]
    assert error.unlink_attempted is (fail_at == 2)
    assert (error.observed_receipt is not None) is (fail_at == 2)
    if fail_at == 1 and not after_commit:
        assert latest is None
    else:
        assert (latest.payload["receipt"] is not None) is (fail_at == 2 and after_commit)
        with pytest.raises(DurableMaterializationStagingCleanupError):
            _execute(case, cleaner=cleaner)
        assert len(calls) == int(fail_at == 2)
        assert journal.calls == fail_at


def test_idempotent_intent_receipt_never_grants_unlink_ownership(case):
    journal = _FaultStore(case[4], fail_at=1, after_commit=True, idempotent=True)
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=DurableMaterializationStagingCleaner(store=journal))
    assert stopped.value.latest_record.payload["receipt"] is None
    assert stopped.value.unlink_attempted is False
    assert all(path.exists() for path in _paths(case))


def test_existing_unknown_intent_key_does_not_change_with_new_ticket_or_operator(case):
    journal = _FaultStore(case[4], fail_at=1, after_commit=True)
    cleaner = DurableMaterializationStagingCleaner(store=journal)
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=cleaner)
    intent = stopped.value.latest_record
    changed = case[6].model_copy(
        update={"operator": "another operator", "purpose": "new attempt"}, deep=True
    )
    changed.authorization_ticket.authorization_ticket_id = "another-cleanup-ticket"
    with pytest.raises(DurableMaterializationStagingCleanupError) as repeated:
        _execute(case, request=changed)
    assert repeated.value.latest_record == intent
    assert repeated.value.unlink_attempted is None
    assert repeated.value.unlink_may_have_occurred is None
    assert all(path.exists() for path in _paths(case))


@pytest.mark.parametrize("phase", ["before", "reply", "postcheck"])
def test_unlink_failure_retains_intent_and_actual_facts_without_manufacturing_receipt(
    case, monkeypatch, phase
):
    from chem_compute_ops import materialization_staging_cleanup as primitive

    stage, final = _paths(case)
    unlink = file_output.os.unlink
    calls = 0

    def interrupted(name, **kwargs):
        nonlocal calls
        calls += 1
        if phase == "before":
            raise OSError("unlink not performed")
        unlink(name, **kwargs)
        if phase == "reply":
            raise OSError("unlink reply lost")

    with monkeypatch.context() as failure:
        failure.setattr(file_output.os, "unlink", interrupted)
        if phase == "postcheck":
            failure.setattr(
                primitive,
                "reconcile_materialized_artifact",
                lambda *a, **k: (_ for _ in ()).throw(ValueError("postcheck failed")),
            )
        with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
            _execute(case)
    error = stopped.value
    assert calls == 1
    assert error.latest_record.revision == 1
    assert error.latest_record.payload["receipt"] is None
    assert error.unlink_attempted is True
    assert error.unlink_returned is (phase == "postcheck")
    assert error.observed_receipt is None
    assert stage.exists() is (phase == "before")
    assert final.read_bytes() == b"original"
    assert case[4].read(case[5].key) == case[5]
    with pytest.raises(DurableMaterializationStagingCleanupError) as repeated:
        _execute(case)
    assert repeated.value.latest_record == error.latest_record
    if phase != "before":
        completed = DurableArtifactMaterializer(store=case[4]).confirm_publication(
            case[5].key.entity_id, **_confirmation_arguments(case[:5], case[5])
        )
        cleaner = DurableMaterializationStagingCleaner(store=case[4])
        assert cleaner.read(case[5].key.entity_id) == error.latest_record
        with pytest.raises(DurableMaterializationStagingCleanupError) as refused:
            _verify(case, error.latest_record)
        assert refused.value.latest_record.payload["receipt"] is None
        assert refused.value.materialization_record == completed.record


@pytest.mark.parametrize("budget", [True, -1, 1.0, float("inf"), 0])
def test_strict_or_insufficient_initial_record_budget_never_writes_intent_or_unlinks(case, budget):
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, max_record_bytes=budget)
    assert stopped.value.latest_record is None
    assert stopped.value.unlink_attempted is False
    assert all(path.exists() for path in _paths(case))


def test_final_record_budget_failure_preserves_intent_and_observed_success(case):
    intent = {
        "materialization_record": case[5].model_dump(mode="json"),
        "request": case[6].model_dump(mode="json"),
        "receipt": None,
    }
    size = len(
        json.dumps(
            intent, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    )
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, max_record_bytes=size)
    error = stopped.value
    assert error.latest_record.payload == intent
    assert error.unlink_returned is True
    assert error.observed_receipt is not None
    assert not _paths(case)[0].exists()
    assert _paths(case)[1].read_bytes() == b"original"


@pytest.mark.parametrize(
    "fault",
    [
        "record_pin",
        "plan_ctime",
        "extra_alias",
        "missing_stage",
        "missing_final",
        "authority",
        "guard",
    ],
)
def test_original_plan_pin_authority_and_source_refusals_do_not_claim_or_unlink(case, fault):
    stage, final = _paths(case)
    changes = {}
    if fault == "record_pin":
        changes["expected_record_sha256"] = "b" * 64
    elif fault == "plan_ctime":
        extra = final.with_name("transient-alias")
        os.link(final, extra)
        extra.unlink()
    elif fault == "extra_alias":
        os.link(final, final.with_name("third-alias"))
    elif fault == "missing_stage":
        stage.unlink()
    elif fault == "missing_final":
        final.unlink()
    elif fault == "authority":
        changes["request"] = case[6].model_copy(update={"authorization_ticket": None})
    else:
        changes["guard"] = lambda: False
    before = sorted(final.parent.iterdir())
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, **changes)
    assert stopped.value.latest_record is None
    assert stopped.value.unlink_attempted is False
    assert sorted(final.parent.iterdir()) == before
    assert case[4].read(case[5].key) == case[5]


def test_completed_replay_is_readonly_and_keeps_current_and_cleanup_pins(case, monkeypatch):
    completed = _execute(case)

    class ReadOnlyStore:
        def read(self, key):
            return case[4].read(key)

        def compare_and_set(self, write):
            pytest.fail("completed cleanup replay wrote state")

    monkeypatch.setattr(
        file_output.os, "unlink", lambda *a, **kw: pytest.fail("completed cleanup replay unlinked")
    )
    readonly = DurableMaterializationStagingCleaner(store=ReadOnlyStore())
    assert readonly.read(case[5].key.entity_id) == completed.record
    assert _verify(case, completed.record, cleaner=readonly) == completed
    for change in (
        {"expected_record_sha256": "b" * 64},
        {"expected_cleanup_record_sha256": "b" * 64},
        {"max_bytes": 0},
        {"max_record_bytes": 0},
    ):
        with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
            _verify(case, completed.record, cleaner=readonly, **change)
        assert stopped.value.latest_record == completed.record


@pytest.mark.parametrize("fault", ["alias_reappears", "file_ctime", "owner", "source"])
def test_completed_read_rejects_changed_source_or_saved_file_observation(case, fault):
    completed = _execute(case)
    stage, final = _paths(case)
    if fault == "alias_reappears":
        stage.write_bytes(b"unrelated file must remain")
    elif fault == "file_ctime":
        os.chmod(final, final.stat().st_mode)
    else:
        payload = dict(case[5].payload)
        payload["owner_id" if fault == "owner" else "source_sha256"] = "b" * (
            32 if fault == "owner" else 64
        )
        changed = (
            case[4]
            .compare_and_set(
                DurableStateWriteRequest(
                    key=case[5].key,
                    schema_ref=case[5].schema_ref,
                    expected_revision=case[5].revision,
                    payload=payload,
                    recorded_at=datetime.now(UTC),
                )
            )
            .record
        )
        with pytest.raises(ValueError):
            DurableMaterializationStagingCleaner(store=case[4]).read(case[5].key.entity_id)
        assert changed.payload == payload
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _verify(case, completed.record)
    assert stopped.value.latest_record == completed.record
    assert stopped.value.materialization_record == case[4].read(case[5].key)


def test_concurrent_cleaners_share_one_key_and_only_one_unlink(case, monkeypatch):
    barrier = Barrier(2)
    statuses = []
    unlinks = []
    unlink = file_output.os.unlink

    def observed(name, **kwargs):
        unlinks.append(name)
        return unlink(name, **kwargs)

    class RacingStore:
        def read(self, key):
            return case[4].read(key)

        def compare_and_set(self, write):
            if write.expected_revision == 0:
                barrier.wait(timeout=10)
            result = case[4].compare_and_set(write)
            statuses.append(result.status)
            return result

    def cleanup():
        try:
            return _execute(case, cleaner=DurableMaterializationStagingCleaner(store=RacingStore()))
        except DurableMaterializationStagingCleanupError as error:
            return error

    monkeypatch.setattr(file_output.os, "unlink", observed)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: cleanup(), range(2)))
    assert (
        sum(not isinstance(value, DurableMaterializationStagingCleanupError) for value in outcomes)
        == 1
    )
    assert statuses.count(DurableStateWriteStatus.CREATED) == 1
    assert statuses.count(DurableStateWriteStatus.UPDATED) == 1
    assert len(unlinks) == 1
    assert case[4].read(case[5].key) == case[5]


def test_original_main_confirmation_during_cleanup_returns_actual_both_states(case):
    completed_main = None

    def guard():
        nonlocal completed_main
        if not _paths(case)[0].exists() and completed_main is None:
            completed_main = DurableArtifactMaterializer(store=case[4]).confirm_publication(
                case[5].key.entity_id, **_confirmation_arguments(case[:5], case[5])
            )

    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, guard=guard)
    error = stopped.value
    assert completed_main is not None
    assert error.materialization_record == completed_main.record
    assert error.latest_record.payload["receipt"] is None
    assert error.unlink_returned is True
    assert error.observed_reconciliation is not None
    assert case[4].read(case[5].key) == completed_main.record
    assert (
        DurableMaterializationStagingCleaner(store=case[4]).read(case[5].key.entity_id)
        == error.latest_record
    )


def test_post_intent_guard_failure_does_not_release_claim_or_call_unlink(case, monkeypatch):
    from chem_compute_ops import durable_materialization_staging_cleanup as module

    cleaner = DurableMaterializationStagingCleaner(store=case[4])

    def guard():
        if cleaner.read_latest_record(case[5].key.entity_id) is not None:
            raise ValueError("source revoked after durable intent")

    monkeypatch.setattr(
        module,
        "cleanup_materialization_staging_alias",
        lambda *a, **kw: pytest.fail("revoked intent called cleanup"),
    )
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=cleaner, guard=guard)
    intent = stopped.value.latest_record
    assert intent.revision == 1 and intent.payload["receipt"] is None
    assert stopped.value.unlink_attempted is False
    assert all(path.exists() for path in _paths(case))
    with pytest.raises(DurableMaterializationStagingCleanupError) as repeated:
        _execute(case, cleaner=cleaner)
    assert repeated.value.latest_record == intent
    assert repeated.value.unlink_attempted is None


def test_completion_conflict_keeps_other_intent_and_actual_unlink_receipt(case):
    replaced = None
    calls = 0

    class ConflictingStore:
        def read(self, key):
            return case[4].read(key)

        def compare_and_set(self, write):
            nonlocal replaced, calls
            calls += 1
            if write.expected_revision == 1:
                payload = json.loads(json.dumps(write.payload))
                payload["receipt"] = None
                payload["request"]["purpose"] = "a different reserved intent"
                replaced = (
                    case[4].compare_and_set(write.model_copy(update={"payload": payload})).record
                )
            return case[4].compare_and_set(write)

    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=DurableMaterializationStagingCleaner(store=ConflictingStore()))
    assert calls == 2
    assert stopped.value.latest_record == replaced
    assert stopped.value.observed_receipt is not None
    assert stopped.value.unlink_returned is True
    assert replaced.payload["receipt"] is None
    assert case[4].read(case[5].key) == case[5]
    assert _paths(case)[1].read_bytes() == b"original"


@pytest.mark.parametrize("unreadable", ["cleanup", "main"])
def test_failed_actual_latest_read_never_returns_cached_intent_or_main(case, unreadable):
    committed = False

    class UnreadableStore:
        def read(self, key):
            if committed and (
                (
                    unreadable == "cleanup"
                    and key.scope.startswith("ops.materialization_staging_cleanups.")
                )
                or (unreadable == "main" and key == case[5].key)
            ):
                raise OSError("latest read unavailable after actual completion")
            return case[4].read(key)

        def compare_and_set(self, write):
            nonlocal committed
            result = case[4].compare_and_set(write)
            if write.expected_revision == 1:
                committed = True
            return result

    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=DurableMaterializationStagingCleaner(store=UnreadableStore()))
    error = stopped.value
    actual = DurableMaterializationStagingCleaner(store=case[4]).read(case[5].key.entity_id)
    assert actual.revision == 2 and actual.payload["receipt"] is not None
    if unreadable == "cleanup":
        assert error.latest_record is None
        assert error.materialization_record == case[5]
    else:
        assert error.latest_record == actual
        assert error.materialization_record is None
    assert error.observed_receipt is not None
    assert error.unlink_returned is True


def test_unknown_intent_readback_never_calls_the_cleanup_primitive(case, monkeypatch):
    from chem_compute_ops import durable_materialization_staging_cleanup as module

    fail_next_read = False

    class LostReadbackStore:
        def read(self, key):
            nonlocal fail_next_read
            if fail_next_read and key.scope.startswith("ops.materialization_staging_cleanups."):
                fail_next_read = False
                raise OSError("intent readback unavailable")
            return case[4].read(key)

        def compare_and_set(self, write):
            nonlocal fail_next_read
            result = case[4].compare_and_set(write)
            fail_next_read = True
            return result

    monkeypatch.setattr(
        module,
        "cleanup_materialization_staging_alias",
        lambda *a, **kw: pytest.fail("unknown intent readback allowed unlink"),
    )
    with pytest.raises(DurableMaterializationStagingCleanupError) as stopped:
        _execute(case, cleaner=DurableMaterializationStagingCleaner(store=LostReadbackStore()))
    assert stopped.value.latest_record.revision == 1
    assert stopped.value.latest_record.payload["receipt"] is None
    assert stopped.value.unlink_attempted is False
    assert all(path.exists() for path in _paths(case))


@pytest.mark.parametrize(
    "fault", ["schema", "hash", "extra", "snapshot_scope", "preparation", "receipt"]
)
def test_read_rejects_corrupt_cleanup_snapshot_request_and_receipt(case, fault):
    completed = _execute(case)
    record = completed.record
    payload = json.loads(json.dumps(record.payload))
    if fault == "schema":
        record = record.model_copy(update={"schema_ref": "unknown"})
    elif fault == "hash":
        record = record.model_copy(update={"payload_sha256": "0" * 64})
    else:
        if fault == "extra":
            payload["untrusted_field"] = True
        elif fault == "snapshot_scope":
            payload["materialization_record"]["key"]["scope"] = "untrusted.scope"
        elif fault == "preparation":
            payload["request"]["plan"]["preparation"]["staging_filename"] = (
                ".chem-publish-" + "f" * 32 + ".tmp"
            )
        else:
            payload["receipt"]["receipt_id"] = "untrusted-receipt"
        record = DurableStateRecord.issue(
            key=record.key,
            schema_ref=record.schema_ref,
            revision=record.revision,
            payload=payload,
            recorded_at=record.recorded_at,
        )

    class CorruptStore:
        def read(self, key):
            return record if key == record.key else case[4].read(key)

        def compare_and_set(self, write):
            pytest.fail("corrupt cleanup record caused a state write")

    cleaner = DurableMaterializationStagingCleaner(store=CorruptStore())
    with pytest.raises(ValueError):
        cleaner.read_latest_record(case[5].key.entity_id)
    with pytest.raises(ValueError):
        cleaner.read(case[5].key.entity_id)
