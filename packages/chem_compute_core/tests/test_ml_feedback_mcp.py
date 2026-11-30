"""Daily feedback reads actual queue observations and validated project-local labels."""

from __future__ import annotations

import copy
import json
import runpy
import sqlite3
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256

from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
from chem_compute_core import DomainRef, RunnerQueueState, SqliteQueueConsumer
from chem_compute_ml import append_electrochemical_labels, freeze_dataset_snapshot


def _call(project, arguments, *, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": "ml_train_plan_next_round",
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


@pytest.fixture
def feedback_arguments(tmp_path):
    # Reuse the established synthetic electrochemical export fixture, never
    # production test imports or a second label implementation.
    helpers = runpy.run_path(
        str(Path(__file__).parents[2] / "chem_compute_ml/tests/test_electrochemical_dataset.py")
    )
    row, request = helpers["_row"], helpers["_request"]
    base = freeze_dataset_snapshot(request(tmp_path, [row()]))
    update = append_electrochemical_labels(
        base,
        new_rows=(row("edge.2"),),
        dataset_id="dataset.next.fixture",
        destination=tmp_path / "next.csv",
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    lineage = {
        "contract_version": "chem_compute_ml.prediction_provenance.v1",
        "dataset_ref": base.dataset_id,
        "dataset_content_hash": base.content_hash,
        "feature_recipe_ref": base.feature_recipe.recipe_id,
        "dataset_validation_sha256": durable_state_payload_sha256(base.model_dump(mode="json")),
        "split_strategy_ref": base.split_strategy.strategy_id,
        "group_columns": list(base.group_columns),
        "model_artifact_ref": "artifact.fixture.model-preview",
        "model_family": "fixture-model",
        "model_output_contract_ref": "model.output.fixture",
        "training_profile_ref": "training.profile.fixture",
        "training_preview_ref": "training.preview",
        "training_determinism_key": "a" * 64,
        "training_evidence_ref": "evidence.training.fixture",
        "benchmark_id": "benchmark.fixture",
        "benchmark_payload_sha256": "b" * 64,
        "candidate_pool_ref": "pool.fixture",
        "source_refs": ["source.fixture"],
    }
    proposal = {
        "proposal_id": "proposal.feedback.fixture",
        "campaign_task_ref": "task.feedback.fixture",
        "candidate_ref": "edge.2",
        "rank": 1,
        "selection_score": 0.9,
        "uncertainty": 0.2,
        "selection_criterion_ref": "criterion.fixture",
        "selection_rationale": "synthetic fixture",
        "evidence_refs": ["evidence.prediction"],
        "prediction_provenance": lineage,
        "prediction_provenance_sha256": durable_state_payload_sha256(lineage),
    }
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    task = bind_ml_campaign_proposal_to_queue(
        proposal=proposal,
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=queue,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture",
    )
    queue.mark_dispatched(
        task_id=task.spec.task_id, run_id="run.fixture", runner_profile_ref="runner.fixture"
    )
    queue.update_runner_state(task_id=task.spec.task_id, runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(
        task_id=task.spec.task_id,
        evidence_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    return {
        "queue_database_path": str(database),
        "round_id": "round.next.fixture",
        "campaign_id": "campaign.fixture",
        "graph_id": "graph.fixture",
        "dataset_update": update.model_dump(mode="json"),
        "label_task_bindings": {task.spec.task_id: update.added_label_input_sha256[0]},
    }


def _files(project):
    return {
        str(p.relative_to(project)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in project.rglob("*")
        if p.is_file()
    }


def test_discovery_exposes_full_receipt_and_explicit_queue_without_completion_input():
    tool = load_chem_mcp_server().build_tools("ml-train")["ml_train_plan_next_round"]
    schema = tool.input_schema
    assert set(schema["required"]) == {
        "project_root",
        "queue_database_path",
        "round_id",
        "campaign_id",
        "graph_id",
        "dataset_update",
        "label_task_bindings",
    }
    assert "DatasetSnapshot" in schema["$defs"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["label_task_bindings"]["maxProperties"] == 1000
    assert tool.annotations["readOnlyHint"] is True


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_feedback_uses_existing_queue_without_writes_or_research_gate(
    tmp_path, feedback_arguments, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    monkeypatch.setattr(
        SqliteQueueConsumer, "_initialize_schema", lambda *a: pytest.fail("writer initialized")
    )
    before = _files(tmp_path)
    original = copy.deepcopy(feedback_arguments)
    response = _call(tmp_path, feedback_arguments, mode=mode)
    assert response["result_status"] == "ok", json.dumps(response, ensure_ascii=False)
    result = response["result"]
    assert result["schema_version"] == "chem.compute.ml.feedback-operation.v1"
    assert result["execution_mode"] == mode
    assert result["plan_sha256"] == durable_state_payload_sha256(result["plan"])
    assert result["plan"]["dataset_ref"] == "dataset.next.fixture"
    assert result["plan"]["result_bindings"][0]["run_id"] == "run.fixture"
    assert result["queue_origin"] == "existing_local_sqlite_observation"
    assert (
        result["queue_observation"]["record_sha256"].keys()
        == feedback_arguments["label_task_bindings"].keys()
    )
    assert result["dataset_revalidated"] is True
    assert result["side_effects_executed"] is False
    assert result["training_executed"] is False
    assert result["qualification_ceiling"] == "fixture_validated_only"
    assert result["plan"]["runner_dispatch_permitted"] is False
    assert _call(tmp_path, feedback_arguments, mode=mode)["result"] == result
    assert feedback_arguments == original
    assert _files(tmp_path) == before


@pytest.mark.parametrize("target", ["base_snapshot", "updated_snapshot", "queue"])
@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_all_paths_are_checked_before_dataset_or_queue_read(
    tmp_path, feedback_arguments, monkeypatch, target, kind
):
    load_chem_mcp_server()
    from servers import ml_feedback

    source = (
        Path(feedback_arguments["queue_database_path"])
        if target == "queue"
        else Path(feedback_arguments["dataset_update"][target]["source_hashes"][0]["source_path"])
    )
    bad = {
        "outside": tmp_path.parent / "outside.file",
        "relative": Path(source.name),
        "parent": tmp_path / ".." / tmp_path.name / source.name,
        "symlink": tmp_path / "alias.file",
        "missing": tmp_path / "missing.file",
    }[kind]
    if kind == "symlink":
        bad.symlink_to(source)
    if target == "queue":
        feedback_arguments["queue_database_path"] = str(bad)
    else:
        feedback_arguments["dataset_update"][target]["source_hashes"][0]["source_path"] = str(bad)
    monkeypatch.setattr(
        ml_feedback,
        "validate_ml_dataset_update_receipt",
        lambda *a: pytest.fail("CSV read before all paths admitted"),
    )
    monkeypatch.setattr(
        ml_feedback,
        "read_sqlite_queue_tasks",
        lambda **kw: pytest.fail("queue read before all paths admitted"),
    )
    result = _call(tmp_path, feedback_arguments)
    assert result["result_status"] == "blocked", result
    assert not (tmp_path / "missing.file").exists()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_queue_sidecar_symlinks_are_rejected_before_reads(
    tmp_path, feedback_arguments, monkeypatch, suffix
):
    load_chem_mcp_server()
    from servers import ml_feedback

    Path(feedback_arguments["queue_database_path"] + suffix).symlink_to(tmp_path / "outside.target")
    monkeypatch.setattr(
        ml_feedback,
        "validate_ml_dataset_update_receipt",
        lambda *a: pytest.fail("CSV read before sidecar check"),
    )
    result = _call(tmp_path, feedback_arguments)
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_feedback_queue_path_invalid"]


@pytest.mark.parametrize(
    "field",
    [
        "queue_records",
        "completed",
        "dataset_update_validator",
        "decision_context",
        "execution_mode",
    ],
)
def test_caller_cannot_supply_completion_validator_or_mode(tmp_path, feedback_arguments, field):
    # Top-level execution/context keys belong to the common router. Embedded
    # overrides in the receipt must be rejected by this tool's nested schema.
    if field in {"execution_mode", "decision_context"}:
        feedback_arguments["dataset_update"][field] = "caller supplied"
    else:
        feedback_arguments[field] = "caller supplied"
    result = _call(tmp_path, feedback_arguments)
    assert result["call_status"] == "error", json.dumps(result, ensure_ascii=False)
    assert result["error"]["code"] == "schema_validation_failed"


def _mutate_record(database, mutation):
    with sqlite3.connect(database) as conn:
        payload = json.loads(conn.execute("SELECT record_json FROM queue_tasks").fetchone()[0])
        mutation(payload)
        serialized = json.dumps(payload)
        import hashlib

        conn.execute(
            "UPDATE queue_tasks SET record_json=?, record_sha256=?",
            (serialized, hashlib.sha256(serialized.encode()).hexdigest()),
        )


@pytest.mark.parametrize(
    "failure",
    [
        "incomplete",
        "evidence",
        "candidate",
        "lineage",
        "campaign",
        "graph",
        "missing_task",
        "corrupt_queue",
        "receipt_hash",
        "metadata",
        "base_file",
        "updated_file",
        "coverage",
    ],
)
def test_feedback_rejects_invalid_actual_queue_or_labels_without_writes(
    tmp_path, feedback_arguments, failure
):
    args = feedback_arguments
    database = args["queue_database_path"]
    if failure == "incomplete":
        _mutate_record(database, lambda p: p.update(state="ready", completed_at=None))
    elif failure == "evidence":
        _mutate_record(database, lambda p: p.update(produced_evidence_refs=["wrong.artifact"]))
    elif failure == "candidate":
        _mutate_record(
            database, lambda p: p["spec"]["task_payload"].update(candidate_ref="wrong.candidate")
        )
    elif failure == "lineage":

        def drift(p):
            lineage = p["spec"]["task_payload"]["prediction_provenance"]
            lineage["dataset_ref"] = "wrong.dataset"
            p["spec"]["task_payload"]["prediction_provenance_sha256"] = (
                durable_state_payload_sha256(lineage)
            )

        _mutate_record(database, drift)
    elif failure in {"campaign", "graph"}:
        args[f"{failure}_id"] = "wrong.identity"
    elif failure == "missing_task":
        args["label_task_bindings"] = {
            "absent.task": next(iter(args["label_task_bindings"].values()))
        }
    elif failure == "corrupt_queue":
        Path(database).write_bytes(b"not sqlite")
    elif failure == "receipt_hash":
        args["dataset_update"]["update_sha256"] = "0" * 64
    elif failure == "metadata":
        receipt = args["dataset_update"]
        receipt["updated_snapshot"]["label_provenance"][1]["reaction_edge_ref"] = "forged.edge"
        receipt["update_sha256"] = durable_state_payload_sha256(
            {k: v for k, v in receipt.items() if k != "update_sha256"}
        )
    elif failure in {"base_file", "updated_file"}:
        key = "base_snapshot" if failure == "base_file" else "updated_snapshot"
        Path(args["dataset_update"][key]["source_hashes"][0]["source_path"]).write_text(
            "corrupt CSV"
        )
    elif failure == "coverage":
        args["label_task_bindings"] = {next(iter(args["label_task_bindings"])): "0" * 64}
    before = _files(tmp_path)
    response = _call(tmp_path, args)
    assert response["result_status"] == "blocked", response
    assert response["result"]["side_effects_executed"] is False
    assert "plan" not in response["result"]
    assert _files(tmp_path) == before


def test_direct_controlled_mode_stops_before_project_or_file_handling(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_feedback

    monkeypatch.setattr(
        ml_feedback, "resolve_project_root", lambda *a: pytest.fail("request handled")
    )
    with execution_mode_scope("controlled"):
        result = ml_feedback.ml_train_plan_next_round({})
    assert result["blockers"] == ["ml_feedback_daily_mode_required"]


@pytest.mark.parametrize("failure", ["hash", "file", "coverage"])
def test_domain_validation_finishes_before_database_connection(
    tmp_path, feedback_arguments, monkeypatch, failure
):
    load_chem_mcp_server()
    from servers import ml_feedback

    if failure == "hash":
        feedback_arguments["dataset_update"]["update_sha256"] = "0" * 64
    elif failure == "file":
        (tmp_path / "next.csv").write_text("changed CSV")
    else:
        key = next(iter(feedback_arguments["label_task_bindings"]))
        feedback_arguments["label_task_bindings"][key] = "0" * 64
    monkeypatch.setattr(
        ml_feedback, "read_sqlite_queue_tasks", lambda **kw: pytest.fail("queue read too early")
    )
    response = _call(tmp_path, feedback_arguments)
    assert response["result_status"] == "blocked", response


def test_observation_adapter_exposes_only_the_narrow_read_protocol(tmp_path, feedback_arguments):
    from chem_compute_core import QueueConsumerPort, QueueTaskReaderPort

    load_chem_mcp_server()
    from servers import ml_feedback

    observed = ml_feedback._ObservedTasks(
        Path(feedback_arguments["queue_database_path"]),
        tuple(feedback_arguments["label_task_bindings"]),
    )
    assert isinstance(observed, QueueTaskReaderPort)
    assert not isinstance(observed, QueueConsumerPort)
    assert isinstance(
        SqliteQueueConsumer(database_path=observed.database_path), QueueTaskReaderPort
    )
    assert observed.get_task(observed.task_ids[0]).run_id == "run.fixture"
    assert observed.get_task("not.observed") is None


def test_new_source_process_reconstructs_same_plan_from_existing_files(
    tmp_path, feedback_arguments
):
    expected = _call(tmp_path, feedback_arguments)
    assert expected["result_status"] == "ok", expected
    before = _files(tmp_path)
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
        assert "ml_train_plan_next_round" in {t["name"] for t in listing["tools"]}
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_plan_next_round",
                "arguments": {"project_root": str(tmp_path), **feedback_arguments},
            },
            3,
        )
        assert response["result_status"] == "ok", response
        assert response["result"] == expected["result"]
        assert _files(tmp_path) == before
    finally:
        process.terminate()
        process.wait(timeout=15)
