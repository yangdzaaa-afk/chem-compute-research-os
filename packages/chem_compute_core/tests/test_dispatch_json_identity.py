"""Exact persisted dispatch identities using fake runners and external test SQLite."""

import copy
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal
from chem_compute_core.contracts import RunnerQueueState
from chem_compute_core.durable_state import DurableStateRecord, durable_state_payload_sha256
from chem_compute_core.runner_dispatcher import RunnerDispatchFailure, RunnerDispatchReceipt
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from test_local_runner_authorization import FakeRunner, _request, _ticket
from test_runner_dispatch_restart import _dispatcher

PAIRS = [(1, True), (0, False), (1, 1.0), (True, 1), (False, 0), (1.0, 1)]


def _source(field="task_payload", value=1):
    request = _request(dispatch_claim_id="fixture.claim", queue_task_spec_sha256="a" * 64)
    values = {**getattr(request, field), "probe": {"nested": [value]}}
    return request.model_copy(update={field: values})


def _receipt(request, value=1):
    return RunnerDispatchReceipt(
        task_id=request.task_id,
        run_id="run.fixture.accepted",
        engine_family=request.engine_family,
        runner_profile_ref=request.runner_profile_ref,
        initial_state=RunnerQueueState.SUBMITTED,
        dispatch_claim_id=request.dispatch_claim_id,
        queue_task_spec_sha256=request.queue_task_spec_sha256,
        runner_metadata={"probe": {"nested": [value]}},
    )


def _journal(tmp_path, store=None):
    return RunnerDispatchJournal(
        store=store or SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3"),
        namespace="fixture.dispatcher",
        target_environment="development",
    )


@pytest.mark.parametrize("old,new", PAIRS)
@pytest.mark.parametrize("field", ["task_payload", "resource_hints"])
@pytest.mark.parametrize("operation", ["dispatch", "recover", "reconcile"])
def test_type_changed_source_cannot_reuse_saved_acceptance(tmp_path, old, new, field, operation):
    runner = FakeRunner()
    request = _source(field, old)
    assert isinstance(_dispatcher(tmp_path, runner).dispatch_task(request), RunnerDispatchReceipt)
    before = (tmp_path / "routes.sqlite3").read_bytes()
    restored = _dispatcher(tmp_path, runner)
    changed = request.model_copy(
        update={field: {**getattr(request, field), "probe": {"nested": [new]}}}
    )
    if operation == "dispatch":
        result = restored.dispatch_task(changed)
        assert isinstance(result, RunnerDispatchFailure), result
        assert result.failure_kind == "submission_uncertain" and not result.retryable
    else:
        with pytest.raises(ValueError, match="conflicts with saved intent"):
            getattr(restored, operation + "_dispatch")(changed)
    assert len(runner.submissions) == 1
    assert (tmp_path / "routes.sqlite3").read_bytes() == before


@pytest.mark.parametrize("part", ["request", "outcome"])
@pytest.mark.parametrize("old,new", PAIRS)
def test_complete_requires_original_request_and_exact_existing_outcome(tmp_path, part, old, new):
    journal = _journal(tmp_path)
    request = _source(value=old)
    receipt = _receipt(request, old)
    assert journal.reserve(request)
    if part == "outcome":
        journal.complete(request, receipt)
        receipt = receipt.model_copy(update={"runner_metadata": {"probe": {"nested": [new]}}})
    else:
        request = request.model_copy(
            update={"task_payload": {**request.task_payload, "probe": {"nested": [new]}}}
        )
    before = (tmp_path / "routes.sqlite3").read_bytes()
    with pytest.raises(ValueError, match=r"original intent|outcome conflict"):
        journal.complete(request, receipt)
    assert (tmp_path / "routes.sqlite3").read_bytes() == before


def _edit_database(path, change):
    with closing(sqlite3.connect(path)) as db:
        raw = db.execute("select payload_json from durable_state_records").fetchone()[0]
        payload = json.loads(raw)
        change(payload)
        # Recompute valid record integrity, so only the dispatch identity detects drift.
        for table in ("durable_state_records", "durable_state_record_history"):
            db.execute(
                f"update {table} set payload_json=?,payload_sha256=?",
                (json.dumps(payload), durable_state_payload_sha256(payload)),
            )
        db.commit()


@pytest.mark.parametrize("part", ["request", "outcome"])
@pytest.mark.parametrize("old,new", PAIRS)
def test_observed_prefix_rejects_type_drift_even_with_valid_store_hash(tmp_path, part, old, new):
    request = _source(value=old)
    receipt = _receipt(request, old)
    journal = _journal(tmp_path)
    assert journal.reserve(request)
    journal.complete(request, receipt)

    def change(payload):
        row = payload["entries"][request.task_id][part]
        row["task_payload" if part == "request" else "runner_metadata"]["probe"]["nested"] = [new]

    path = tmp_path / "routes.sqlite3"
    _edit_database(path, change)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="saved prefix"):
        journal.route(receipt.run_id)
    assert path.read_bytes() == before


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("fault", ["receipt", "readback"])
def test_type_changed_storage_acknowledgment_or_readback_cannot_confirm_write(
    tmp_path, phase, fault
):
    base = SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3")
    request = _source()
    receipt = _receipt(request)

    def changed(record):
        payload = copy.deepcopy(record.payload)
        row = payload["entries"][request.task_id]
        source = (
            row["request"]["task_payload"]
            if phase == "intent"
            else row["outcome"]["runner_metadata"]
        )
        source["probe"]["nested"] = [True]
        return DurableStateRecord.issue(
            key=record.key,
            schema_ref=record.schema_ref,
            revision=record.revision,
            payload=payload,
            recorded_at=record.recorded_at,
        )

    class Store:
        drift = False

        def read(self, key):
            record = base.read(key)
            return changed(record) if self.drift and record is not None else record

        def compare_and_set(self, write):
            result = base.compare_and_set(write)
            if write.expected_revision == (0 if phase == "intent" else 1):
                if fault == "receipt":
                    return result.model_copy(update={"record": changed(result.record)})
                self.drift = True
            return result

    journal = _journal(tmp_path, Store())
    if phase == "accepted":
        assert journal.reserve(request)
    with pytest.raises(ValueError, match=r"receipt mismatch|readback mismatch|saved prefix"):
        if phase == "intent":
            journal.reserve(request)
        else:
            journal.complete(request, receipt)
    # A lost or false acknowledgment does not erase the real local write.
    stored = base.read(journal.key).payload["entries"][request.task_id]
    assert type(stored["request"]["task_payload"]["probe"]["nested"][0]) is int
    assert (stored["outcome"] is not None) == (phase == "accepted")


def test_same_json_with_reordered_keys_and_new_request_time_replays_unchanged(tmp_path):
    runner = FakeRunner()
    request = _source().model_copy(update={"task_payload": {"b": [True, 1, 1.0], "a": "value"}})
    first = _dispatcher(tmp_path, runner).dispatch_task(request)
    assert isinstance(first, RunnerDispatchReceipt)
    before = (tmp_path / "routes.sqlite3").read_bytes()
    reordered = request.model_copy(
        update={
            "task_payload": {"a": "value", "b": [True, 1, 1.0]},
            "requested_at": datetime.now(UTC) + timedelta(seconds=2),
        }
    )
    restored = _dispatcher(tmp_path, runner)
    assert restored.dispatch_task(reordered) == first
    assert restored.recover_dispatch(reordered) == first
    assert restored.reconcile_dispatch(reordered) == first
    assert len(runner.submissions) == 1
    assert (tmp_path / "routes.sqlite3").read_bytes() == before


def test_complete_still_requires_original_persisted_request_time(tmp_path):
    journal = _journal(tmp_path)
    request = _source()
    assert journal.reserve(request)
    later = request.model_copy(update={"requested_at": request.requested_at + timedelta(seconds=1)})
    assert journal.existing(later) is not None
    before = (tmp_path / "routes.sqlite3").read_bytes()
    with pytest.raises(ValueError, match="original intent"):
        journal.complete(later, _receipt(request))
    assert (tmp_path / "routes.sqlite3").read_bytes() == before


@pytest.mark.parametrize("old,new", PAIRS)
def test_second_acceptance_observation_cannot_change_metadata_type(tmp_path, old, new):
    request = _source()
    assert _journal(tmp_path).reserve(request)
    first = _receipt(request, old)
    second = first.model_copy(update={"runner_metadata": {"probe": {"nested": [new]}}})

    class Recoverable(FakeRunner):
        def __init__(self):
            super().__init__()
            self.observations = []

        def submit_dispatch(self, source):
            pytest.fail("Accepted-result reconciliation must never submit")

        def recover_accepted_submission(self, source):
            self.observations.append(source)
            return first if len(self.observations) == 1 else second

    runner = Recoverable()
    before = (tmp_path / "routes.sqlite3").read_bytes()
    with pytest.raises(ValueError, match="acceptance changed"):
        _dispatcher(tmp_path, runner).reconcile_dispatch(request)
    assert len(runner.observations) == 2
    assert runner.submissions == []
    assert (tmp_path / "routes.sqlite3").read_bytes() == before


def test_exact_second_acceptance_observation_repairs_once_without_submission(tmp_path):
    request = _source()
    assert _journal(tmp_path).reserve(request)
    accepted = _receipt(request)

    class Recoverable(FakeRunner):
        def submit_dispatch(self, source):
            pytest.fail("Accepted-result reconciliation must never submit")

        def recover_accepted_submission(self, source):
            return accepted.model_copy(deep=True)

    runner = Recoverable()
    dispatcher = _dispatcher(tmp_path, runner)
    assert dispatcher.reconcile_dispatch(request) == accepted
    before = (tmp_path / "routes.sqlite3").read_bytes()
    assert dispatcher.reconcile_dispatch(request) == accepted
    assert runner.submissions == []
    assert (tmp_path / "routes.sqlite3").read_bytes() == before


@pytest.mark.parametrize("operation", ["replay", "lifecycle"])
def test_type_drift_during_callback_prevents_stale_success_or_runner_action(tmp_path, operation):
    request = _source()
    runner = FakeRunner()
    accepted = _dispatcher(tmp_path, runner).dispatch_task(request)
    assert isinstance(accepted, RunnerDispatchReceipt)

    def change():
        _edit_database(
            tmp_path / "routes.sqlite3",
            lambda p: p["entries"][request.task_id]["request"]["task_payload"]["probe"].update(
                nested=[True]
            ),
        )

    if operation == "replay":
        calls = []

        def resolve(ref):
            calls.append(ref)
            if len(calls) == 2:
                change()
            return _ticket(allowed_actions=["runner.dispatch"])

        result = _dispatcher(tmp_path, runner, resolver=resolve).dispatch_task(request)
        assert len(calls) == 2
        assert isinstance(result, RunnerDispatchFailure)
        assert result.failure_kind == "submission_uncertain" and not result.retryable
    else:
        original = runner.get_capabilities

        def capabilities():
            change()
            return original()

        runner.get_capabilities = capabilities
        runner.get_status = lambda run_id: pytest.fail("Changed route must not reach runner status")
        with pytest.raises(ValueError, match=r"saved prefix|route changed"):
            _dispatcher(tmp_path, runner).get_runner_status(run_id=accepted.run_id)
    assert len(runner.submissions) == 1
