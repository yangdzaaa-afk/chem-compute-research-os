"""Compile prepared candidates into existing core queue task specifications."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_predictions_mcp import _call
from test_ml_feedback_mcp import _mutate_record
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

from chem_compute_core import QueueTaskSpec, SqliteQueueConsumer, read_sqlite_queue_tasks


def state_plan_request(project, case, mode="assist"):
    prepared = _call(project, "ml_train_prepare_vasp_candidate", case, mode)
    assert prepared["result_status"] == "ok", prepared
    resources = {
        "max_cpus": 1,
        "max_nodes": 1,
        "max_gpus": 0,
        "max_walltime_minutes": 2,
        "max_storage_gb": 0.5,
    }
    return {
        "preparation_request": {
            k: v for k, v in prepared["result"]["replay_request"].items() if k != "project_root"
        },
        "state_assignments": {
            "state.initial": {"structure_identity_ref": "structure.A", "resource_hints": resources},
            "state.final": {
                "structure_identity_ref": "structure.A.final",
                "resource_hints": dict(resources),
            },
        },
        "resource_budget": {k: v * 2 for k, v in resources.items()},
    }


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_two_prepared_states_compile_into_recoverable_core_specs(tmp_path, preparation_case):
    mode = preparation_case["snapshot"]["request"]["training_preview"]["execution_mode"]
    request = state_plan_request(tmp_path, preparation_case, mode)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    result = _call(tmp_path, "ml_train_plan_vasp_states", request, mode)
    assert result["result_status"] == "ok", result
    content = result["result"]
    plan = content["plan"]
    assert len(plan["task_specs"]) == 2
    assert content["plan_sha256"] == sha(plan)
    assert not content["side_effects_executed"]
    assert not content["runner_dispatch_permitted"]
    restored = _call(
        tmp_path,
        "ml_train_plan_vasp_states",
        json.loads(json.dumps(content["replay_request"])),
        mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["plan"] == plan
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }
    assert plan["resource_totals"] == request["resource_budget"]
    assert {t["task_payload"]["state_ref"] for t in plan["task_specs"]} == set(
        request["state_assignments"]
    )
    parent = read_sqlite_queue_tasks(
        database_path=preparation_case["queue_database_path"],
        task_ids=[preparation_case["task_id"]],
    )[0]
    assert sha(parent.model_dump(mode="json")) == preparation_case["task_sha256"]
    for task in plan["task_specs"]:
        payload = task["task_payload"]
        assert payload["prediction_provenance"] == parent.spec.task_payload["prediction_provenance"]
        assert payload["prepared_input"]["receipt_sha256"] in task["evidence_refs"][-1]
        assert (
            payload["prepared_input"]["render_receipt"]["request"]["canonical_structure"][
                "canonical_object_id"
            ]
            == payload["structure_identity_ref"]
        )


def test_generated_specs_use_existing_sqlite_contract_without_a_runner(tmp_path, preparation_case):
    request = state_plan_request(tmp_path, preparation_case)
    result = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert result["result_status"] == "ok", result
    specs = [
        QueueTaskSpec.model_validate_json(json.dumps(s))
        for s in result["result"]["plan"]["task_specs"]
    ]
    # Isolated fixture queue, deliberately no product authority or dispatch.
    database = tmp_path / "synthetic-spec-replay.sqlite"
    queue = SqliteQueueConsumer(database_path=database, skip_authorization=True)
    for spec in specs:
        queue.enqueue_task(spec)
    recovered = read_sqlite_queue_tasks(database_path=database, task_ids=[s.task_id for s in specs])
    assert [r.spec for r in recovered] == specs
    assert all(r.run_id is None and r.dispatch_claim_id is None for r in recovered)


@pytest.mark.parametrize(
    "change",
    ["missing", "duplicate", "extra", "missing_resource", "budget", "blank", "bool", "unknown"],
)
def test_invalid_assignments_and_budgets_never_return_partial_specs(
    tmp_path, preparation_case, change
):
    request = state_plan_request(tmp_path, preparation_case)
    states = request["state_assignments"]
    if change == "missing":
        states.pop("state.final")
    elif change == "duplicate":
        states["state.final"]["structure_identity_ref"] = "structure.A"
    elif change == "extra":
        states["state.extra"] = copy.deepcopy(states["state.initial"])
    elif change == "missing_resource":
        states["state.initial"]["resource_hints"].pop("max_cpus")
    elif change == "budget":
        request["resource_budget"]["max_walltime_minutes"] = 2
    elif change == "blank":
        states[" "] = states.pop("state.initial")
    elif change == "bool":
        states["state.initial"]["resource_hints"]["max_cpus"] = True
    else:
        states["state.initial"]["default_method"] = True
    result = _call(tmp_path, "ml_train_plan_vasp_states", request)
    expected = "failed" if change in {"missing_resource", "bool", "unknown"} else "blocked"
    assert result["result_status"] == expected, result
    assert "plan" not in (result.get("result") or {})


@pytest.mark.parametrize(
    "change",
    [
        "geometry",
        "preparation_hash",
        "task_hash",
        "state",
        "budget",
        "input",
        "resources",
        "expected_hash",
        "rehashed",
        "unpaired",
    ],
)
def test_full_plan_replay_rederives_and_rejects_drift(tmp_path, preparation_case, change):
    request = state_plan_request(tmp_path, preparation_case)
    first = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert first["result_status"] == "ok", first
    replay = first["result"]["replay_request"]
    prep = replay["preparation_request"]
    if change == "geometry":
        prep["structure_requests"]["structure.A"]["coordinate_set"]["coordinates"][0][0] = 0.2
    elif change == "preparation_hash":
        prep["expected_preparation_sha256"] = "0" * 64
    elif change == "task_hash":
        prep["task_sha256"] = "0" * 64
    elif change == "state":
        replay["state_assignments"]["state.changed"] = replay["state_assignments"].pop(
            "state.initial"
        )
    elif change == "budget":
        replay["resource_budget"]["max_cpus"] += 1
    elif change == "input":
        replay["expected_plan"]["task_specs"][0]["task_payload"]["prepared_input"][
            "receipt_sha256"
        ] = "0" * 64
    elif change == "resources":
        replay["expected_plan"]["task_specs"][0]["resource_hints"]["max_cpus"] = 10
    elif change == "expected_hash":
        replay["expected_plan_sha256"] = "0" * 64
    elif change == "rehashed":
        replay["expected_plan"]["task_specs"][0]["task_payload"]["candidate_ref"] = "forged"
        replay["expected_plan_sha256"] = sha(replay["expected_plan"])
    else:
        replay.pop("expected_plan_sha256")
    result = _call(tmp_path, "ml_train_plan_vasp_states", replay)
    assert result["result_status"] == ("failed" if change == "unpaired" else "blocked"), result
    assert "plan" not in (result.get("result") or {})


@pytest.mark.parametrize(
    "source", ["pool_artifact", "prediction_artifact", "model_artifact", "csv"]
)
def test_plan_replay_reads_original_sources(tmp_path, preparation_case, source):
    first = _call(
        tmp_path, "ml_train_plan_vasp_states", state_plan_request(tmp_path, preparation_case)
    )
    assert first["result_status"] == "ok", first
    replay = first["result"]["replay_request"]
    request = replay["preparation_request"]["snapshot"]["request"]["candidate_predictions"][
        "request"
    ]
    if source in {"pool_artifact", "prediction_artifact"}:
        path = Path(request[source]["uri"])
    elif source == "model_artifact":
        path = Path(request["evaluation_receipt"]["request"][source]["uri"])
    else:
        path = Path(
            request["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
                "source_path"
            ]
        )
    path.write_bytes(path.read_bytes() + b"\nchanged fixture")
    result = _call(tmp_path, "ml_train_plan_vasp_states", replay)
    assert result["result_status"] == "blocked", result


def test_plan_rechecks_queue_after_input_validation(tmp_path, preparation_case, monkeypatch):
    request = state_plan_request(tmp_path, preparation_case)
    from servers import ml_vasp_preparation

    original = ml_vasp_preparation.ml_train_prepare_vasp_candidate

    def race(arguments):
        prepared = original(arguments)
        _mutate_record(
            preparation_case["queue_database_path"], lambda record: record.update(state="cancelled")
        )
        return prepared

    monkeypatch.setattr(ml_vasp_preparation, "ml_train_prepare_vasp_candidate", race)
    result = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert result["result_status"] == "blocked", result
    assert "plan" not in result["result"]


def test_controlled_plan_stops_before_any_path_or_source(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import ml_vasp_preparation

    monkeypatch.setattr(
        ml_vasp_preparation, "resolve_project_root", lambda *a: pytest.fail("path read")
    )
    with execution_mode_scope("controlled"):
        result = ml_vasp_preparation.ml_train_plan_vasp_states({})
    assert result["status"] == "BLOCK"
    assert not result["source_read_attempted"]


def test_plan_restores_in_new_source_process(tmp_path, preparation_case):
    request = state_plan_request(tmp_path, preparation_case)
    first = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert first["result_status"] == "ok", first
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
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_plan_vasp_states",
                "execution_mode": "assist",
                "arguments": first["result"]["replay_request"],
            },
            2,
        )
        assert response["result_status"] == "ok", response
        assert response["result"]["plan"] == first["result"]["plan"]
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.parametrize("source", ["queue", "pool", "model", "csv"])
@pytest.mark.parametrize("kind", ["outside", "link"])
def test_plan_reuses_source_path_admission_before_compilation(
    tmp_path, preparation_case, monkeypatch, source, kind
):
    request = state_plan_request(tmp_path, preparation_case)
    prep = request["preparation_request"]
    candidate = prep["snapshot"]["request"]["candidate_predictions"]["request"]
    external = tmp_path.parent / (tmp_path.name + "-unread")
    external.write_bytes(b"do not read this fixture")
    target = external
    if kind == "link":
        target = tmp_path / "linked-source"
        target.symlink_to(external)
    if source == "queue":
        prep["queue_database_path"] = str(target)
    elif source == "pool":
        candidate["pool_artifact"]["uri"] = str(target)
    elif source == "model":
        candidate["evaluation_receipt"]["request"]["model_artifact"]["uri"] = str(target)
    else:
        candidate["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
            "source_path"
        ] = str(target)
    prep["snapshot_sha256"] = sha(prep["snapshot"])
    from servers import ml_train, ml_vasp_preparation

    monkeypatch.setattr(
        ml_train.MlRankingSnapshot,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("domain read before source path admission"),
    )
    monkeypatch.setattr(
        ml_vasp_preparation,
        "read_sqlite_queue_tasks",
        lambda **kw: pytest.fail("queue read before source path admission"),
    )
    monkeypatch.setattr(
        ml_vasp_preparation,
        "compile_ml_candidate_state_plan",
        lambda **kw: pytest.fail("compilation before source path admission"),
    )
    result = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert result["result_status"] == "blocked", result
    assert "plan" not in result["result"]


def test_plan_does_not_launch_or_mutate_a_queue(tmp_path, preparation_case, monkeypatch):
    request = state_plan_request(tmp_path, preparation_case)
    from servers import ml_train

    def forbidden(*a, **kw):
        pytest.fail("execution or persistent queue mutation attempted")

    monkeypatch.setattr(ml_train, "run_process", forbidden)
    for name in ("enqueue_task", "claim_ready_task", "mark_dispatched", "mark_completed"):
        monkeypatch.setattr(SqliteQueueConsumer, name, forbidden)
    result = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert result["result_status"] == "ok", result
