"""Exact adapter recovery context with synthetic sources, runners and test SQLite."""

import copy
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_campaign._runner_adapter_state import AdapterRunEntry
from chem_compute_core.durable_state import DurableStateRecord
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError

from .test_dispatch_materialization import Materializer, _request
from .test_runner_adapter_restart import _durable
from .test_ssh_slurm_runner_adapter import RecordingRunner, _authorization, _payload

PAIRS = [(1, True), (0, False), (1, 1.0), (True, 1), (False, 0), (1.0, 1)]


def _case(tmp_path, value=1, *, materialized=False, field="task_payload"):
    auth = _authorization()
    runner = RecordingRunner()
    source = _request(auth)
    if not materialized:
        source = source.model_copy(update={"task_payload": _payload(tmp_path, auth)})
    source = source.model_copy(
        update={field: {**getattr(source, field), "probe": {"nested": [value]}}}
    )
    provider = Materializer(tmp_path, runner, auth) if materialized else None
    adapter = _durable(tmp_path, runner, auth, dispatch_materializer=provider)
    return auth, runner, source, adapter, provider


@pytest.mark.parametrize("old,new", PAIRS)
@pytest.mark.parametrize("field", ["task_payload", "resource_hints"])
@pytest.mark.parametrize("materialized", [False, True])
def test_recovery_rejects_changed_source_type_without_runner_or_authority_calls(
    tmp_path, old, new, field, materialized
):
    auth, runner, source, adapter, _ = _case(tmp_path, old, materialized=materialized, field=field)
    run_id = adapter.submit_dispatch(source)
    before = (tmp_path / "adapter.sqlite3").read_bytes()
    changed = source.model_copy(
        update={field: {**getattr(source, field), "probe": {"nested": [new]}}}
    )

    def forbidden(*args):
        pytest.fail("Accepted recovery must not resolve authority or call a runner")

    restored = _durable(tmp_path, runner, auth, resolver=forbidden)
    with pytest.raises(ValueError, match="accepted dispatch context conflict"):
        restored.recover_accepted_submission(changed)
    assert len(runner.submit_requests) == 1
    assert not runner.poll_requests and not runner.collection_requests
    assert (tmp_path / "adapter.sqlite3").read_bytes() == before
    assert restored.recover_accepted_submission(source).run_id == run_id


@pytest.mark.parametrize("old,new", PAIRS)
@pytest.mark.parametrize("field", ["task_payload", "resource_hints"])
def test_nonmaterialized_replay_rejects_type_change_without_resubmission(tmp_path, old, new, field):
    auth, runner, source, adapter, _ = _case(tmp_path, old, field=field)
    adapter.submit_dispatch(source)
    before = (tmp_path / "adapter.sqlite3").read_bytes()
    changed = source.model_copy(
        update={field: {**getattr(source, field), "probe": {"nested": [new]}}}
    )
    with pytest.raises(ValueError, match="context conflict"):
        _durable(tmp_path, runner, auth).submit_dispatch(changed)
    assert len(runner.submit_requests) == 1
    assert (tmp_path / "adapter.sqlite3").read_bytes() == before


@pytest.mark.parametrize("old,new", PAIRS)
@pytest.mark.parametrize("field", ["task_payload", "resource_hints"])
def test_explicit_dispatch_and_submit_arguments_must_have_same_json_types(
    tmp_path, old, new, field
):
    _, runner, source, adapter, _ = _case(tmp_path, old, field=field)
    arguments = source.model_dump(mode="json")
    arguments[field]["probe"]["nested"] = [new]
    before = (tmp_path / "adapter.sqlite3").read_bytes()
    with pytest.raises(RunnerSubmissionRejectedError, match="dispatch context"):
        adapter.submit_task(
            task_id=source.task_id,
            runner_profile_ref=source.runner_profile_ref,
            task_payload=arguments["task_payload"],
            resource_hints=arguments["resource_hints"],
            authorization_ref=source.authorization_ref,
            dispatch_request=source,
        )
    assert runner.submit_requests == []
    assert (tmp_path / "adapter.sqlite3").read_bytes() == before
    assert adapter._journal.store.read(adapter._journal.key) is None


def _edit(path, change):
    with closing(sqlite3.connect(path)) as db:
        payload = json.loads(
            db.execute("select payload_json from durable_state_records").fetchone()[0]
        )
        change(payload)
        for table in ("durable_state_records", "durable_state_record_history"):
            db.execute(
                f"update {table} set payload_json=?,payload_sha256=?",
                (json.dumps(payload), sha(payload)),
            )
        db.commit()


@pytest.mark.parametrize("operation", ["status", "logs", "cancel", "collect"])
def test_cached_source_type_drift_blocks_all_lifecycle_runner_calls(tmp_path, operation):
    _, runner, source, adapter, _ = _case(tmp_path)
    run_id = adapter.submit_dispatch(source)
    _edit(
        tmp_path / "adapter.sqlite3",
        lambda p: p["entries"][source.task_id]["dispatch_request"]["task_payload"]["probe"].update(
            nested=[True]
        ),
    )
    with pytest.raises(ValueError, match=r"prefix|cached context conflict"):
        {
            "status": adapter.get_status,
            "logs": adapter.stream_logs,
            "cancel": adapter.cancel,
            "collect": adapter.collect_artifacts,
        }[operation](run_id)
    assert len(runner.submit_requests) == 1
    assert not (
        runner.poll_requests
        or runner.log_requests
        or runner.cancel_requests
        or runner.collection_requests
    )


def _pending(tmp_path):
    _, runner, source, adapter, _ = _case(tmp_path)
    request, collection = adapter._submission_context(
        task_id=source.task_id,
        runner_profile_ref=source.runner_profile_ref,
        task_payload=source.task_payload,
        authorization_ref=source.authorization_ref,
    )
    entry = AdapterRunEntry(request=request, collection_package=collection, dispatch_request=source)
    journal = adapter._journal
    revision, snapshot = journal.read()
    assert journal.write(
        revision,
        snapshot.model_copy(update={"entries": {source.task_id: entry}}),
        task_id=source.task_id,
        exclusive=True,
    )
    return journal, source, entry, runner


@pytest.mark.parametrize("change", ["type", "removed"])
def test_observed_pending_context_cannot_be_changed_or_removed(tmp_path, change):
    journal, source, _, runner = _pending(tmp_path)

    def mutate(payload):
        if change == "removed":
            payload["entries"].clear()
        else:
            payload["entries"][source.task_id]["dispatch_request"]["task_payload"]["probe"][
                "nested"
            ] = [True]

    path = tmp_path / "adapter.sqlite3"
    _edit(path, mutate)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="prefix"):
        journal.read()
    assert path.read_bytes() == before
    assert runner.submit_requests == []


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("fault", ["receipt", "readback"])
def test_type_changed_storage_confirmation_cannot_report_success(tmp_path, phase, fault):
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    auth, runner, source, _, _ = _case(tmp_path)
    base = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3")

    def changed(record):
        payload = copy.deepcopy(record.payload)
        payload["entries"][source.task_id]["dispatch_request"]["task_payload"]["probe"][
            "nested"
        ] = [True]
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
            return changed(record) if self.drift and record else record

        def compare_and_set(self, request):
            result = base.compare_and_set(request)
            if request.expected_revision == (0 if phase == "intent" else 1):
                if fault == "receipt":
                    return result.model_copy(update={"record": changed(result.record)})
                self.drift = True
            return result

    adapter = _durable(tmp_path, runner, auth, store=Store())
    with pytest.raises((RuntimeError, ValueError), match=r"receipt|readback|prefix"):
        adapter.submit_dispatch(source)
    assert len(runner.submit_requests) == (0 if phase == "intent" else 1)
    stored = base.read(adapter._journal.key).payload["entries"][source.task_id]
    assert type(stored["dispatch_request"]["task_payload"]["probe"]["nested"][0]) is int
    assert (stored["result"] is not None) == (phase == "accepted")
    restored = _durable(tmp_path, runner, auth)
    if phase == "accepted":
        assert (
            restored.recover_accepted_submission(source).run_id
            == stored["result"]["run_handle"]["run_id"]
        )
    else:
        assert restored.recover_accepted_submission(source) is None
    assert len(runner.submit_requests) == (0 if phase == "intent" else 1)


def test_type_drift_during_lower_submit_preserves_unresolved_intent(tmp_path):
    _, runner, source, adapter, _ = _case(tmp_path)
    original = runner.submit

    def submit(request):
        result = original(request)
        _edit(
            tmp_path / "adapter.sqlite3",
            lambda p: p["entries"][source.task_id]["dispatch_request"]["task_payload"][
                "probe"
            ].update(nested=[True]),
        )
        return result

    runner.submit = submit
    with pytest.raises((RuntimeError, ValueError), match=r"prefix|original intent"):
        adapter.submit_dispatch(source)
    assert len(runner.submit_requests) == 1
    with closing(sqlite3.connect(tmp_path / "adapter.sqlite3")) as db:
        payload = json.loads(
            db.execute("select payload_json from durable_state_records").fetchone()[0]
        )
    assert payload["entries"][source.task_id]["result"] is None


def test_saved_acceptance_stays_immutable_after_live_observation(tmp_path):
    _, runner, source, adapter, _ = _case(tmp_path)
    run_id = adapter.submit_dispatch(source)
    assert adapter.get_status(run_id).state.value == "running"
    assert adapter.recover_accepted_submission(source).initial_state.value == "submitted"
    _edit(
        tmp_path / "adapter.sqlite3",
        lambda p: p["entries"][source.task_id]["result"]["queue_status"].update(state="queued"),
    )
    with pytest.raises(ValueError, match="prefix"):
        adapter.recover_accepted_submission(source)
    assert len(runner.poll_requests) == 1
    assert len(runner.submit_requests) == 1


@pytest.mark.parametrize("materialized", [False, True])
def test_exact_json_replay_preserves_time_exception_and_never_rematerializes(
    tmp_path, materialized
):
    auth, runner, source, adapter, provider = _case(tmp_path, materialized=materialized)
    run_id = adapter.submit_dispatch(source)
    before = (tmp_path / "adapter.sqlite3").read_bytes()
    replay = source.model_copy(
        update={
            "task_payload": dict(reversed(list(source.task_payload.items()))),
            "requested_at": datetime.now(UTC) + timedelta(seconds=2),
        }
    )
    restored = _durable(tmp_path, runner, auth, dispatch_materializer=provider)
    assert restored.submit_dispatch(replay) == run_id
    assert restored.recover_accepted_submission(replay).run_id == run_id
    assert len(runner.submit_requests) == 1
    assert provider is None or len(provider.calls) == 1
    assert (tmp_path / "adapter.sqlite3").read_bytes() == before


def test_observed_bound_context_protects_other_group_members(tmp_path):
    from chem_compute_core.authorization import (
        AuthorizationTicketModel,
        build_compute_authorization_from_ticket,
    )
    from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
    from chem_compute_core.runner_dispatcher import runner_dispatch_request_sha256

    from chem_compute_core import DomainRef, QueueTaskSpec

    ticket = AuthorizationTicketModel(
        authorization_ticket_id="ticket.bound.adapter",
        approval_decision_ref="fixture.approval",
        side_effect_level="P2",
        allowed_actions=["run.submit"],
        runner_profile_refs=["cluster.vasp"],
        allowed_commands=["sbatch *"],
        target_environment="cluster:test",
        stop_conditions=[],
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
        resource_limits={
            "plugins": ["ops.ssh_slurm"],
            "max_cpus": 1,
            "max_nodes": 1,
            "max_walltime_minutes": 10,
        },
    )
    auth = build_compute_authorization_from_ticket(
        ticket, operator="fixture", purpose="local context only"
    )
    source = _request(auth)
    spec = QueueTaskSpec(
        task_id=source.task_id,
        campaign_id=source.campaign_id,
        graph_id="graph",
        node_id="first",
        engine_family=source.engine_family,
        runner_profile_ref=source.runner_profile_ref,
        task_payload=source.task_payload,
        authorization_ref=source.authorization_ref,
        decision_package_ref=source.decision_package_ref,
        resource_hints=source.resource_hints,
    )
    other = spec.model_copy(
        update={"task_id": "other", "node_id": "second", "task_payload": {"probe": 1}}
    )
    source = source.model_copy(update={"queue_task_spec_sha256": sha(spec.model_dump(mode="json"))})
    binding = QueueTaskAuthorizationBinding(task_specs=(spec, other), ticket=ticket)
    runner = RecordingRunner()
    adapter = _durable(tmp_path, runner, auth)
    request, collection = adapter._submission_context(
        task_id=source.task_id,
        runner_profile_ref=source.runner_profile_ref,
        task_payload=_payload(tmp_path, auth),
        authorization_ref=DomainRef(ref_type="authorization", ref_id=auth.authorization_id),
    )
    entry = AdapterRunEntry(
        request=request,
        collection_package=collection,
        dispatch_request=source,
        materialized_dispatch_sha256=runner_dispatch_request_sha256(source),
        authorization_binding=binding,
    )
    journal = adapter._journal
    revision, snapshot = journal.read()
    assert journal.write(
        revision,
        snapshot.model_copy(update={"entries": {source.task_id: entry}}),
        task_id=source.task_id,
        exclusive=True,
    )
    path = tmp_path / "adapter.sqlite3"
    _edit(
        path,
        lambda p: p["entries"][source.task_id]["authorization_binding"]["task_specs"][1][
            "task_payload"
        ].update(probe=True),
    )
    before = path.read_bytes()
    with pytest.raises(ValueError, match="prefix"):
        journal.read()
    assert path.read_bytes() == before
    assert runner.submit_requests == []
