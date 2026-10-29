"""Pinned state plans enter the existing local queue without execution rights."""

from __future__ import annotations

import copy
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_predictions_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_feedback_mcp import _files
from test_ml_state_plan_mcp import state_plan_request
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

from chem_compute_core import QueueTaskSpec, SqliteQueueConsumer, read_sqlite_queue_tasks


@pytest.fixture
def state_admission(tmp_path, preparation_case):
    mode = preparation_case["snapshot"]["request"]["training_preview"]["execution_mode"]
    request = state_plan_request(tmp_path, preparation_case, mode)
    response = _call(tmp_path, "ml_train_plan_vasp_states", request, mode)
    assert response["result_status"] == "ok", response
    return {
        "plan_request": {
            k: v for k, v in response["result"]["replay_request"].items() if k != "project_root"
        }
    }


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_pinned_states_enter_the_existing_queue(tmp_path, state_admission):
    mode = state_admission["plan_request"]["preparation_request"]["snapshot"]["request"][
        "training_preview"
    ]["execution_mode"]
    result = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission, mode)
    assert result["result_status"] == "ok", result
    content = result["result"]
    assert content["admission_complete"] is True
    assert not content["runner_dispatch_permitted"]
    assert not content["training_executed"]
    tasks = content["tasks"]
    assert len(tasks) == 2
    database = state_admission["plan_request"]["preparation_request"]["queue_database_path"]
    assert [
        r.model_dump(mode="json")
        for r in read_sqlite_queue_tasks(
            database_path=database, task_ids=[t["spec"]["task_id"] for t in tasks]
        )
    ] == tasks
    assert Path(content["authorization_record_path"]).is_file()
    original = state_admission["plan_request"]["expected_plan"]["task_specs"]
    for actual, planned in zip(tasks, original, strict=True):
        spec = copy.deepcopy(actual["spec"])
        assert spec["authorization_ref"] != planned["authorization_ref"]
        spec["authorization_ref"] = planned["authorization_ref"]
        spec["evidence_refs"].remove(content["operation_id"])
        assert spec == planned
    authorization = json.loads(Path(content["authorization_record_path"]).read_text())
    assert authorization["ticket"]["allowed_actions"] == ["queue.enqueue"]
    assert (
        authorization["ticket"]["resource_limits"]
        == state_admission["plan_request"]["resource_budget"]
    )
    ticket = AuthorizationTicketModel.model_validate(authorization["ticket"])
    strict = SqliteQueueConsumer(
        database_path=database,
        skip_authorization=False,
        target_environment="local",
        authorization_ticket_resolver=lambda ref: ticket,
    )
    assert strict.get_ready_tasks() == ()
    for task in tasks:
        with pytest.raises(ValueError, match="action_not_authorized"):
            strict.claim_ready_task(task_id=task["spec"]["task_id"], claim_id="forbidden.claim")
    repeated = _call(tmp_path, "ml_train_enqueue_vasp_states", content["replay_request"], mode)
    assert repeated["result_status"] == "ok", repeated
    assert repeated["result"]["tasks"] == tasks
    assert repeated["result"]["operation_id"] == content["operation_id"]


def _evidence():
    return _files(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]))


def _database(arguments):
    return arguments["plan_request"]["preparation_request"]["queue_database_path"]


def _state_ids(arguments):
    return [s["task_id"] for s in arguments["plan_request"]["expected_plan"]["task_specs"]]


def _present(arguments):
    with sqlite3.connect(_database(arguments)) as connection:
        existing = {r[0] for r in connection.execute("SELECT task_id FROM queue_tasks")}
    return existing & set(_state_ids(arguments))


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("timing", ["before", "after"])
def test_interrupted_insertions_resume_without_replacing_a_prefix(
    tmp_path, state_admission, monkeypatch, index, timing
):
    original = SqliteQueueConsumer.enqueue_task
    count = 0

    def interrupted(queue, spec):
        nonlocal count
        position = count
        count += 1
        if position == index and timing == "before":
            raise OSError("synthetic interruption before commit")
        record = original(queue, spec)
        if position == index and timing == "after":
            raise OSError("synthetic interruption after commit")
        return record

    with monkeypatch.context() as context:
        context.setattr(SqliteQueueConsumer, "enqueue_task", interrupted)
        failed = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert failed["result_status"] == "blocked", failed
    assert failed["result"]["side_effects_may_have_occurred"] is True
    assert failed["result"]["admission_complete"] is False
    assert Path(failed["result"]["authorization_record_path"]).is_file()
    prefix_ids = _present(state_admission)
    assert len(prefix_ids) == index + (timing == "after")
    before = (
        read_sqlite_queue_tasks(
            database_path=_database(state_admission), task_ids=sorted(prefix_ids)
        )
        if prefix_ids
        else ()
    )
    restored = _call(tmp_path, "ml_train_enqueue_vasp_states", failed["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    if before:
        assert (
            read_sqlite_queue_tasks(
                database_path=_database(state_admission), task_ids=sorted(prefix_ids)
            )
            == before
        )
    assert _present(state_admission) == set(_state_ids(state_admission))


@pytest.mark.parametrize("point", ["intent", "authorization", "outcome"])
@pytest.mark.parametrize("timing", ["before", "after"])
def test_evidence_interruption_can_resume_the_same_operation(
    tmp_path, state_admission, monkeypatch, point, timing
):
    from servers import ml_state_admission as module

    original = module._publish

    def interrupted(root, path, payload):
        selected = (
            path.name == "intent.json"
            if point == "intent"
            else path.name.endswith(
                ".authorized.json" if point == "authorization" else ".outcome.json"
            )
        )
        if selected and timing == "before":
            raise OSError("synthetic evidence interruption")
        original(root, path, payload)
        if selected and timing == "after":
            raise OSError("synthetic evidence interruption")

    with monkeypatch.context() as context:
        context.setattr(module, "_publish", interrupted)
        failed = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert failed["result_status"] == "blocked", failed
    assert not failed["result"]["admission_complete"]
    assert failed["result"]["side_effects_executed"] is None
    assert len(_present(state_admission)) == (2 if point == "outcome" else 0)
    restored = _call(tmp_path, "ml_train_enqueue_vasp_states", failed["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["operation_id"] == failed["result"]["operation_id"]


@pytest.mark.parametrize("change", ["input", "resource", "timestamp", "authorization", "lineage"])
def test_conflict_on_later_state_stops_before_all_persistent_writes(
    tmp_path, state_admission, change
):
    raw = copy.deepcopy(state_admission["plan_request"]["expected_plan"]["task_specs"][1])
    operation = "state-queue.operation." + sha({"project_root": str(tmp_path), **state_admission})
    raw["authorization_ref"] = {"ref_type": "authorization", "ref_id": "auth.local." + operation}
    raw["evidence_refs"].append(operation)
    if change == "input":
        raw["task_payload"]["prepared_input"]["receipt_sha256"] = "0" * 64
    elif change == "resource":
        raw["resource_hints"]["max_cpus"] += 1
    elif change == "timestamp":
        raw["enqueued_at"] = "2026-10-28T00:00:00Z"
    elif change == "authorization":
        raw["authorization_ref"]["ref_id"] = "foreign.authority"
    else:
        raw["task_payload"]["candidate_ref"] = "foreign.candidate"
    SqliteQueueConsumer(database_path=_database(state_admission)).enqueue_task(
        QueueTaskSpec.model_validate_json(json.dumps(raw))
    )
    before, evidence = _files(tmp_path), _evidence()
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "blocked", response
    assert not response["result"]["persistence_attempted"]
    assert _files(tmp_path) == before and _evidence() == evidence
    assert _present(state_admission) == {raw["task_id"]}


@pytest.mark.parametrize(
    "change",
    ["missing_plan", "plan_hash", "rehash_input", "budget", "source", "parent", "skip", "ticket"],
)
def test_plan_and_source_validation_precedes_queue_and_evidence_writes(
    tmp_path, state_admission, change
):
    arguments = copy.deepcopy(state_admission)
    plan = arguments["plan_request"]
    if change == "missing_plan":
        plan.pop("expected_plan")
    elif change == "plan_hash":
        plan["expected_plan_sha256"] = "0" * 64
    elif change == "rehash_input":
        plan["expected_plan"]["task_specs"][0]["task_payload"]["prepared_input"][
            "receipt_sha256"
        ] = "0" * 64
        plan["expected_plan_sha256"] = sha(plan["expected_plan"])
    elif change == "budget":
        plan["resource_budget"]["max_cpus"] = 1
    elif change == "source":
        source = Path(
            plan["preparation_request"]["snapshot"]["request"]["candidate_predictions"]["request"][
                "pool_artifact"
            ]["uri"]
        )
        source.write_bytes(source.read_bytes() + b"changed")
    elif change == "parent":
        _mutate_task(
            _database(arguments),
            plan["preparation_request"]["task_id"],
            lambda r: r["spec"]["task_payload"].update(candidate_ref="changed"),
        )
    else:
        arguments["skip_authorization" if change == "skip" else "authorization_ticket"] = True
    before, evidence = _files(tmp_path), _evidence()
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", arguments)
    assert response["result_status"] in {"blocked", "failed"}, response
    assert _files(tmp_path) == before and _evidence() == evidence
    assert not _present(state_admission)


def test_concurrent_replays_recover_exactly_one_group(tmp_path, state_admission):
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(
            pool.map(
                lambda _: _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission), range(3)
            )
        )
    assert all(r["result_status"] == "ok" for r in responses), responses
    assert len({r["result"]["operation_id"] for r in responses}) == 1
    assert all(r["result"]["tasks"] == responses[0]["result"]["tasks"] for r in responses)
    assert _present(state_admission) == set(_state_ids(state_admission))


def test_replay_observes_progress_without_resetting_existing_states(tmp_path, state_admission):
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "ok", response
    task_id = _state_ids(state_admission)[0]
    _mutate_task(
        _database(state_admission),
        task_id,
        lambda r: r.update(state="blocked", failure_message="synthetic downstream observation"),
    )
    before = read_sqlite_queue_tasks(database_path=_database(state_admission), task_ids=[task_id])[
        0
    ]
    restored = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert restored["result_status"] == "ok", restored
    assert (
        read_sqlite_queue_tasks(database_path=_database(state_admission), task_ids=[task_id])[0]
        == before
    )


def test_queue_writes_start_after_immutable_authorization_record(
    tmp_path, state_admission, monkeypatch
):
    original = SqliteQueueConsumer.enqueue_task

    def observed(queue, spec):
        candidates = [
            p
            for p in Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]).rglob("*.authorized.json")
            if "state-queue-operations" in p.parts
        ]
        assert len(candidates) == 1
        auth = json.loads(candidates[0].read_text())
        assert auth["evaluation"]["gate"]["status"] == "pass"
        assert spec.authorization_ref.ref_id == auth["ticket"]["authorization_ticket_id"]
        return original(queue, spec)

    monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", observed)
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "ok", response


def test_no_evidence_configuration_cannot_write_queue(tmp_path, state_admission, monkeypatch):
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    before = _files(tmp_path)
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["evidence_root_not_configured"]
    assert not response["result"]["queue_write_attempted"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize("initial", ["complete", "partial"])
def test_new_source_process_replays_admitted_group(tmp_path, state_admission, monkeypatch, initial):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

    if initial == "complete":
        response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
        assert response["result_status"] == "ok", response
    else:
        original = SqliteQueueConsumer.enqueue_task
        count = 0

        def interrupted(queue, spec):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError("synthetic process interruption after first task")
            return original(queue, spec)

        with monkeypatch.context() as context:
            context.setattr(SqliteQueueConsumer, "enqueue_task", interrupted)
            response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
        assert response["result_status"] == "blocked", response
    existing_ids = sorted(_present(state_admission))
    before = read_sqlite_queue_tasks(
        database_path=_database(state_admission), task_ids=existing_ids
    )
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"],
            "TMPDIR": str(tmp_path),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    try:
        initialize_mcp(process)
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_enqueue_vasp_states",
                "arguments": response["result"]["replay_request"],
            },
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["admission_complete"]
    assert (
        read_sqlite_queue_tasks(database_path=_database(state_admission), task_ids=existing_ids)
        == before
    )
    if initial == "complete":
        assert restored["result"]["tasks"] == response["result"]["tasks"]
    assert restored["result"]["operation_id"] == response["result"]["operation_id"]


@pytest.mark.parametrize("target", ["database", "wal", "pool", "evidence", "source_evidence"])
def test_path_admission_blocks_before_domain_reads_or_queue_mutation(
    tmp_path, state_admission, monkeypatch, target
):
    from servers import ml_state_admission as module
    from servers import ml_vasp_preparation

    arguments = copy.deepcopy(state_admission)
    preparation = arguments["plan_request"]["preparation_request"]
    if target == "database":
        preparation["queue_database_path"] = str(tmp_path.parent / "outside.sqlite")
    elif target == "wal":
        Path(_database(arguments) + "-wal").symlink_to(tmp_path.parent / "outside-wal")
    elif target == "pool":
        preparation["snapshot"]["request"]["candidate_predictions"]["request"]["pool_artifact"][
            "uri"
        ] = str(tmp_path.parent / "outside.csv")
    elif target == "evidence":
        external = tmp_path.parent / (tmp_path.name + "-evidence-link")
        external.symlink_to(
            Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]), target_is_directory=True
        )
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(external))
    else:
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path.cwd() / ".chem-compute"))
    before = _files(tmp_path)

    def fail(*a, **kw):
        pytest.fail("queue writer invoked after invalid path")

    monkeypatch.setattr(module, "SqliteQueueConsumer", fail)
    # Invalid queue paths must stop before the pinned parent reader as well.
    if target in {"database", "wal"}:
        monkeypatch.setattr(ml_vasp_preparation, "read_sqlite_queue_tasks", fail)
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", arguments)
    assert response["result_status"] == "blocked", response
    assert not response["result"]["queue_write_attempted"]
    assert not _present(state_admission)
    assert _files(tmp_path) == before


def test_conflicting_intent_is_preserved_without_inserting_tasks(tmp_path, state_admission):
    project_id = __import__("hashlib").sha256(str(tmp_path).encode()).hexdigest()[:16]
    operation = "state-queue.operation." + sha({"project_root": str(tmp_path), **state_admission})
    destination = (
        Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"])
        / "projects"
        / project_id
        / "state-queue-operations"
        / operation
        / "intent.json"
    )
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"foreign existing intent\n")
    before = _evidence()
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "blocked", response
    assert _evidence() == before
    assert not _present(state_admission)
    assert not response["result"]["queue_write_attempted"]


def test_conflict_arriving_mid_group_leaves_explicit_partial_result(
    tmp_path, state_admission, monkeypatch
):
    original = SqliteQueueConsumer.enqueue_task
    first, second = _state_ids(state_admission)
    raw = copy.deepcopy(state_admission["plan_request"]["expected_plan"]["task_specs"][1])
    raw["task_payload"]["candidate_ref"] = "foreign.concurrent.candidate"

    # Simulate a separately authorized writer using the unguarded fixture-only
    # core adapter, not the product operation's enqueue-only resolver.
    def race(queue, spec):
        record = original(queue, spec)
        if spec.task_id == first:
            other = SqliteQueueConsumer(database_path=_database(state_admission))
            original(other, QueueTaskSpec.model_validate_json(json.dumps(raw)))
        return record

    with monkeypatch.context() as context:
        context.setattr(SqliteQueueConsumer, "enqueue_task", race)
        response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "blocked", response
    assert response["result"]["observed_task_ids"] == [first]
    assert response["result"]["side_effects_may_have_occurred"] is True
    assert not response["result"]["admission_complete"]
    assert _present(state_admission) == {first, second}
    preserved = read_sqlite_queue_tasks(
        database_path=_database(state_admission), task_ids=[second]
    )[0]
    assert preserved.spec.task_payload["candidate_ref"] == "foreign.concurrent.candidate"


def test_group_admission_cannot_execute_or_mutate_runner_state(
    tmp_path, state_admission, monkeypatch
):
    import subprocess

    def fail(*a, **kw):
        pytest.fail("admission attempted execution or runner/claim mutation")

    for method in ("claim_ready_task", "mark_dispatched", "mark_completed", "update_runner_state"):
        monkeypatch.setattr(SqliteQueueConsumer, method, fail)
    monkeypatch.setattr(subprocess, "run", fail)
    monkeypatch.setattr(subprocess, "Popen", fail)
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert response["result_status"] == "ok", response
    assert all(
        t["run_id"] is None and t["dispatch_claim_id"] is None for t in response["result"]["tasks"]
    )


def test_controlled_mode_stops_before_handling(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope
    from test_project_mcp_router import load_chem_mcp_server

    load_chem_mcp_server()
    from servers import ml_state_admission as module

    monkeypatch.setattr(module, "_schema", lambda: pytest.fail("controlled request handled"))
    with execution_mode_scope("controlled"):
        response = module.ml_train_enqueue_vasp_states({})
    assert response["blockers"] == ["ml_state_queue_daily_mode_required"]
    assert not response["persistence_attempted"]
