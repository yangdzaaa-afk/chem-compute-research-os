"""Read-only current-source progress checks; synthetic local queues only."""

import copy
import os
import sqlite3
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_predictions_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_state_admission_mcp import state_admission as state_admission
from test_ml_state_plan_mcp import state_plan_request
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import QueueTaskSpec, SqliteQueueConsumer, read_sqlite_queue_tasks

TOOL = "ml_train_inspect_vasp_states"


@pytest.fixture
def inspection_case(tmp_path, state_admission):
    mode = state_admission["plan_request"]["preparation_request"]["snapshot"]["request"][
        "training_preview"
    ]["execution_mode"]
    response = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission, mode)
    assert response["result_status"] == "ok", response
    return {
        "admission_request": copy.deepcopy(state_admission),
        "admission_request_sha256": sha(state_admission),
    }, response["result"]


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_inspect_existing_group_without_mutation(tmp_path, inspection_case):
    arguments, admitted = inspection_case
    mode = arguments["admission_request"]["plan_request"]["preparation_request"]["snapshot"][
        "request"
    ]["training_preview"]["execution_mode"]
    before = _facts(tmp_path)
    evidence = _facts(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]))
    response = _call(tmp_path, TOOL, arguments, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    assert result["queue_records_verified"] is True
    assert result["candidate_inputs_revalidated"] is True
    assert result["operation_id"] == admitted["operation_id"]
    assert [t["record"] for t in result["task_observations"]] == admitted["tasks"]
    assert result["state_counts"]["ready"] == 2
    assert result["all_states_completed"] is False
    assert result["runner_dispatch_permitted"] is False
    assert result["queue_mutation_performed"] is False
    assert result["side_effects_executed"] is False
    assert _call(tmp_path, TOOL, result["replay_request"], mode)["result"] == result
    assert _facts(tmp_path) == before
    assert _facts(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"])) == evidence


def _facts(root):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


def _database(arguments):
    return arguments["admission_request"]["plan_request"]["preparation_request"][
        "queue_database_path"
    ]


def _progress(record, state, **details):
    """Build synthetic observations that obey the existing core record shape."""
    record.update(state=state, **details)
    if state in {"completed", "failed", "cancelled"}:
        record["completed_at"] = record["spec"]["enqueued_at"]
    if state in {"dispatched", "running"}:
        record["dispatched_at"] = record["spec"]["enqueued_at"]
        record.setdefault("run_id", "synthetic.run")
    if record.get("dispatch_claim_id"):
        record["dispatch_claimed_at"] = record["spec"]["enqueued_at"]
        record["dispatch_claim_contract_version"] = "chem_compute_core.queue_dispatch_claim.v1"


@pytest.mark.parametrize(
    "state,details,action,retryable",
    [
        ("pending", {}, "verify_inputs_and_execution_authority", False),
        ("ready", {}, "verify_inputs_and_execution_authority", False),
        ("blocked", {}, "inspect_queue_block", False),
        ("dispatched", {"run_id": "synthetic.run"}, "monitor_declared_run", False),
        ("running", {"run_id": "synthetic.run"}, "monitor_declared_run", False),
        ("completed", {}, "inspect_incomplete_completion", False),
        (
            "completed",
            {"run_id": "synthetic.run", "produced_evidence_refs": ["synthetic.output"]},
            "collect_and_review_outputs",
            False,
        ),
        (
            "failed",
            {"failure_message": "synthetic failure"},
            "review_failure_before_authorized_retry",
            True,
        ),
        ("failed", {}, "review_nonretryable_failure", False),
        (
            "failed",
            {"failure_message": "Authorization_Denied"},
            "review_nonretryable_failure",
            False,
        ),
        (
            "failed",
            {"failure_message": "failure", "retry_count": 3},
            "review_nonretryable_failure",
            False,
        ),
        ("cancelled", {"failure_message": "user stopped"}, "review_cancelled_task", False),
        (
            "ready",
            {"dispatch_claim_id": "existing.claim"},
            "inspect_existing_dispatch_claim",
            False,
        ),
    ],
)
def test_progress_and_failure_are_observed_without_replanning(
    tmp_path, inspection_case, monkeypatch, state, details, action, retryable
):
    arguments, admitted = inspection_case
    task_id = admitted["tasks"][0]["spec"]["task_id"]
    _mutate_task(_database(arguments), task_id, lambda r: _progress(r, state, **details))
    parent = arguments["admission_request"]["plan_request"]["preparation_request"]["task_id"]
    _mutate_task(_database(arguments), parent, lambda r: _progress(r, "completed"))
    from servers import ml_state_admission, ml_train, ml_vasp_preparation

    def forbidden(*args, **kwargs):
        pytest.fail("mutation, execution or plan re-admission attempted")

    monkeypatch.setattr(SqliteQueueConsumer, "__init__", forbidden)
    monkeypatch.setattr(ml_state_admission, "ml_train_enqueue_vasp_states", forbidden)
    monkeypatch.setattr(ml_vasp_preparation, "ml_train_plan_vasp_states", forbidden)
    monkeypatch.setattr(ml_train, "run_process", forbidden)
    before = _facts(tmp_path)
    returned = _call(tmp_path, TOOL, arguments)
    assert returned["result_status"] == "ok", returned
    result = returned["result"]
    observed = result["task_observations"][0]
    assert observed["record"]["state"] == state
    assert observed["record"]["failure_message"] == details.get("failure_message")
    assert observed["next_action"] == action
    assert observed["retryable_by_queue_policy"] is retryable
    assert observed["retry_permitted"] is False
    assert result["all_states_completed"] is False
    assert result["scientific_qualification_verified"] is False
    assert _facts(tmp_path) == before


def test_all_completed_requires_collection_and_does_not_qualify_science(tmp_path, inspection_case):
    arguments, admitted = inspection_case
    first = _call(tmp_path, TOOL, arguments)["result"]
    for record in admitted["tasks"]:
        _mutate_task(
            _database(arguments),
            record["spec"]["task_id"],
            lambda r: _progress(
                r, "completed", run_id="fixture.run", produced_evidence_refs=["fixture.output"]
            ),
        )
    result = _call(tmp_path, TOOL, first["replay_request"])
    assert result["result_status"] == "ok", result
    content = result["result"]
    assert content["all_states_completed"] and content["all_states_terminal"]
    assert all(
        t["next_action"] == "collect_and_review_outputs" for t in content["task_observations"]
    )
    assert not content["scientific_qualification_verified"] and not content["execution_permitted"]
    assert first["inspection_id"] != content["inspection_id"]
    assert first["queue_observation_sha256"] != content["queue_observation_sha256"]
    assert first["operation_id"] == content["operation_id"]


@pytest.mark.parametrize(
    "dependency_state", ["ready", "running", "failed", "cancelled", "completed", "missing"]
)
def test_direct_dependencies_share_one_queue_read_snapshot(
    tmp_path, preparation_case, monkeypatch, dependency_state
):
    database = preparation_case["queue_database_path"]
    parent_id = preparation_case["task_id"]
    parent = read_sqlite_queue_tasks(database_path=database, task_ids=[parent_id])[0]
    raw = parent.spec.model_dump(mode="json")
    raw.update(task_id="dependency.synthetic", node_id="node.dependency.synthetic")
    SqliteQueueConsumer(database_path=database).enqueue_task(QueueTaskSpec.model_validate(raw))
    _mutate_task(
        database,
        "dependency.synthetic",
        lambda r: _progress(
            r,
            "ready" if dependency_state == "missing" else dependency_state,
            run_id="dependency.run",
        ),
    )
    _mutate_task(
        database,
        parent_id,
        lambda r: r["spec"].update(depends_on_task_ids=["dependency.synthetic"]),
    )
    parent = read_sqlite_queue_tasks(database_path=database, task_ids=[parent_id])[0]
    preparation_case["task_sha256"] = sha(parent.model_dump(mode="json"))
    planned = _call(
        tmp_path, "ml_train_plan_vasp_states", state_plan_request(tmp_path, preparation_case)
    )
    assert planned["result_status"] == "ok", planned
    admission = {
        "plan_request": {
            k: v for k, v in planned["result"]["replay_request"].items() if k != "project_root"
        }
    }
    admitted = _call(tmp_path, "ml_train_enqueue_vasp_states", admission)
    assert admitted["result_status"] == "ok", admitted
    if dependency_state == "missing":
        with sqlite3.connect(database) as conn:
            conn.execute("DELETE FROM queue_tasks WHERE task_id=?", ("dependency.synthetic",))
    from servers import ml_state_inspection

    original = ml_state_inspection.read_sqlite_queue_tasks
    calls = []

    def observed(**kw):
        calls.append(kw["task_ids"])
        return original(**kw)

    monkeypatch.setattr(ml_state_inspection, "read_sqlite_queue_tasks", observed)
    result = _call(
        tmp_path, TOOL, {"admission_request": admission, "admission_request_sha256": sha(admission)}
    )
    assert calls == [
        [*[t["spec"]["task_id"] for t in admitted["result"]["tasks"]], "dependency.synthetic"]
    ]
    if dependency_state == "missing":
        assert result["result_status"] == "blocked", result
        assert not result["result"]["queue_records_verified"]
        return
    assert result["result_status"] == "ok", result
    for item in result["result"]["task_observations"]:
        assert item["dependency_states"] == {"dependency.synthetic": dependency_state}
        assert item["dependencies_satisfied"] is (dependency_state == "completed")
        if dependency_state in {"failed", "cancelled"}:
            assert item["next_action"] == "resolve_failed_dependencies"
        elif dependency_state != "completed":
            assert item["next_action"] == "wait_for_dependencies"


@pytest.mark.parametrize(
    "change",
    [
        "admission_hash",
        "plan_hash",
        "plan",
        "source",
        "model",
        "spec",
        "authority",
        "missing",
        "corrupt",
        "injected",
        "mode",
        "missing_run",
    ],
)
def test_invalid_sources_or_commitments_fail_without_write(tmp_path, inspection_case, change):
    arguments, admitted = copy.deepcopy(inspection_case)
    preparation = arguments["admission_request"]["plan_request"]["preparation_request"]
    if change == "admission_hash":
        arguments["admission_request_sha256"] = "0" * 64
    elif change == "plan_hash":
        arguments["admission_request"]["plan_request"]["expected_plan_sha256"] = "0" * 64
    elif change == "plan":
        plan = arguments["admission_request"]["plan_request"]
        plan["expected_plan"]["task_specs"][0]["task_payload"]["state_ref"] = "forged"
        plan["expected_plan_sha256"] = sha(plan["expected_plan"])
    elif change in {"source", "model"}:
        evaluated = preparation["snapshot"]["request"]["training_preview"]["prediction_evaluation"][
            "request"
        ]
        path = Path(
            evaluated["dataset_snapshot"]["source_hashes"][0]["source_path"]
            if change == "source"
            else evaluated["model_artifact"]["uri"]
        )
        assert path.is_file()
        path.write_bytes(path.read_bytes() + b"changed")
    elif change in {"spec", "authority"}:

        def mutate(r):
            if change == "spec":
                r["spec"]["resource_hints"]["max_cpus"] += 1
            else:
                r["spec"]["authorization_ref"]["ref_id"] = "forged"

        _mutate_task(_database(arguments), admitted["tasks"][1]["spec"]["task_id"], mutate)
    elif change == "missing":
        with sqlite3.connect(_database(arguments)) as conn:
            conn.execute(
                "DELETE FROM queue_tasks WHERE task_id=?",
                (admitted["tasks"][1]["spec"]["task_id"],),
            )
    elif change == "corrupt":
        with sqlite3.connect(_database(arguments)) as conn:
            conn.execute(
                "UPDATE queue_tasks SET record_sha256=? WHERE task_id=?",
                ("0" * 64, admitted["tasks"][1]["spec"]["task_id"]),
            )
    elif change == "missing_run":
        _mutate_task(
            _database(arguments),
            admitted["tasks"][0]["spec"]["task_id"],
            lambda r: _progress(r, "running", run_id=None),
        )
    elif change == "injected":
        arguments["skip_validation"] = True
    else:
        preparation["snapshot"]["request"]["training_preview"]["execution_mode"] = "reproducible"
    if change != "admission_hash":
        arguments["admission_request_sha256"] = sha(arguments["admission_request"])
    before = _facts(tmp_path)
    evidence = _facts(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]))
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] in {"blocked", "failed"}, result
    assert _facts(tmp_path) == before
    assert _facts(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"])) == evidence


@pytest.mark.parametrize("field", ["queue", "sidecar", "dataset", "model", "prediction", "pool"])
def test_all_paths_admitted_before_source_or_queue_read(
    tmp_path, inspection_case, monkeypatch, field
):
    arguments, _ = copy.deepcopy(inspection_case)
    preparation = arguments["admission_request"]["plan_request"]["preparation_request"]
    snapshot = preparation["snapshot"]
    prediction = snapshot["request"]["candidate_predictions"]["request"]
    if field == "queue":
        preparation["queue_database_path"] = str(tmp_path.parent / "outside.sqlite")
    elif field == "sidecar":
        Path(_database(arguments) + "-wal").symlink_to(tmp_path / "labels.csv")
    elif field == "dataset":
        snapshot["request"]["training_preview"]["prediction_evaluation"]["request"][
            "dataset_snapshot"
        ]["source_hashes"][0]["source_path"] = str(tmp_path.parent / "outside.csv")
    elif field == "model":
        prediction["evaluation_receipt"]["request"]["model_artifact"]["uri"] = str(
            tmp_path.parent / "outside.bin"
        )
    elif field == "prediction":
        prediction["prediction_artifact"]["uri"] = str(tmp_path.parent / "outside.json")
    else:
        prediction["pool_artifact"]["uri"] = str(tmp_path.parent / "outside.csv")
    preparation["snapshot_sha256"] = sha(snapshot)
    arguments["admission_request_sha256"] = sha(arguments["admission_request"])
    from servers import ml_state_inspection, ml_train

    monkeypatch.setattr(
        ml_state_inspection,
        "read_sqlite_queue_tasks",
        lambda **kw: pytest.fail("queue read before paths"),
    )
    monkeypatch.setattr(
        ml_train.MlRankingSnapshot,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("domain read before paths"),
    )
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "blocked", result


def test_controlled_mode_stops_before_handling_arguments(monkeypatch):
    load_chem_mcp_server()
    from chem_compute_core.execution_mode import ExecutionMode
    from servers import ml_state_inspection

    monkeypatch.setattr(
        ml_state_inspection, "active_execution_mode", lambda: ExecutionMode.CONTROLLED
    )
    monkeypatch.setattr(
        ml_state_inspection, "resolve_project_root", lambda *a: pytest.fail("request handled")
    )
    result = ml_state_inspection.ml_train_inspect_vasp_states({})
    assert result["status"] == "BLOCK" and not result["queue_read_attempted"]


def test_new_source_stdio_discovers_and_recovers_progress(tmp_path, inspection_case):
    arguments, admitted = inspection_case
    _mutate_task(
        _database(arguments),
        admitted["tasks"][0]["spec"]["task_id"],
        lambda r: _progress(r, "running", run_id="synthetic.run"),
    )
    expected = _call(tmp_path, TOOL, arguments)
    assert expected["result_status"] == "ok", expected
    before = _facts(tmp_path)
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        listing = call_mcp_tool(process, "chem_compute_list_tools", {"server": "ml-train"}, 2)
        tool = next(t for t in listing["tools"] if t["name"] == TOOL)
        assert tool["annotations"]["readOnlyHint"] is True
        assert set(tool["inputSchema"]["required"]) == {
            "project_root",
            "admission_request",
            "admission_request_sha256",
        }
        result = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": TOOL,
                "arguments": {
                    "project_root": str(tmp_path),
                    **expected["result"]["replay_request"],
                },
            },
            3,
        )
        assert result["result_status"] == "ok", result
        assert result["result"] == expected["result"]
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert _facts(tmp_path) == before
