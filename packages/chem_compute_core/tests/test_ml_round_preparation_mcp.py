"""A recovered collected-feedback plan constrains the next preparation."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_collected_feedback_mcp import (
    _call as feedback_call,
)
from test_ml_collected_feedback_mcp import (
    _mutate_task,
)
from test_ml_collected_feedback_mcp import (
    collected_feedback_case as _collected_fixture,
)
from test_ml_feedback_mcp import _files
from test_ml_training_preview_mcp import _evaluation_request
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_ml import DatasetSnapshot


@pytest.fixture
def round_preparation_case(tmp_path):
    feedback, _ = _collected_fixture.__wrapped__(tmp_path)
    response = feedback_call(tmp_path, feedback)
    assert response["result_status"] == "ok", response
    snapshot = feedback["dataset_update"]["updated_snapshot"]
    recipe = snapshot["feature_recipe"]
    training = _evaluation_request({})
    for key in ("input_preview", "metric_results"):
        training.pop(key)
    training["resource_profile"]["max_train_rows"] = 3
    training["model_output_contract"].update(
        target_column=recipe["target_column"], feature_columns=recipe["feature_columns"]
    )
    return {
        "feedback_request": feedback,
        "plan": response["result"]["plan"],
        "plan_sha256": response["result"]["plan_sha256"],
        "input_request": {
            "request_id": "inputs.next.round",
            "task_family_decision": "active_learning",
            "method_profile_ref": "method.ml.fixture",
            "method_profile_sha256": "a" * 64,
            "target_spec": {"column": recipe["target_column"]},
            "feature_spec": {"columns": recipe["feature_columns"]},
            "split_spec": DatasetSnapshot.model_validate_json(json.dumps(snapshot)).split_spec,
            "benchmark_suite_ref": "benchmark.fixture",
            "source_refs": ["source.synthetic"],
        },
        "training_spec": training,
    }


def _call(project, arguments, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": "ml_train_prepare_collected_next_round",
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_updated_dataset_and_budget_feed_next_round_without_metrics(
    tmp_path, round_preparation_case, mode
):
    before = _files(tmp_path)
    request = copy.deepcopy(round_preparation_case)
    response = _call(tmp_path, request, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    prepared = result["training_preparation"]
    expected = request["feedback_request"]["dataset_update"]["updated_snapshot"]
    assert prepared["input_preview"]["dataset_snapshot"] == expected
    assert prepared["input_preview"]["execution_mode"] == mode
    assert prepared["resource_profile"]["max_train_rows"] == 3
    assert "metric_results" not in prepared
    assert "metric_evidence" not in prepared
    assert result["plan_sha256"] == request["plan_sha256"]
    assert result["plan"]["plan_id"] in prepared["source_refs"]
    assert result["plan"]["plan_id"] in prepared["input_preview"]["source_refs"]
    assert result["training_executed"] is False
    assert result["runner_dispatch_permitted"] is False
    assert _call(tmp_path, json.loads(json.dumps(request)), mode)["result"] == result
    assert request == round_preparation_case
    assert _files(tmp_path) == before


@pytest.mark.parametrize("change", ["hash", "dataset", "round", "actions", "bindings", "source"])
def test_saved_plan_requires_fresh_derivation_even_after_rehash(
    tmp_path, round_preparation_case, change
):
    p = round_preparation_case
    if change == "hash":
        p["plan_sha256"] = "0" * 64
    else:
        if change == "dataset":
            p["plan"]["dataset_snapshot_sha256"] = "0" * 64
        elif change == "round":
            p["plan"]["round_id"] = "different.round"
        elif change == "actions":
            p["plan"]["required_next_actions"] = []
        elif change == "bindings":
            p["plan"]["result_bindings"][0]["run_id"] = "different.run"
        else:
            p["plan"]["result_bindings"][0]["collected_label_evidence"]["sources"][0][
                "receipt_sha256"
            ] = "0" * 64
        p["plan_sha256"] = sha(p["plan"])
    before = _files(tmp_path)
    response = _call(tmp_path, p)
    assert response["result_status"] == "blocked", response
    assert "training_preparation" not in response["result"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize("failure", ["old_budget", "walltime", "groups", "features", "mode"])
def test_updated_inputs_and_budget_are_actually_validated(
    tmp_path, round_preparation_case, failure
):
    p = round_preparation_case
    if failure == "old_budget":
        # The old dataset had only 2 train rows. The new one has 3.
        p["training_spec"]["resource_profile"]["max_train_rows"] = 2
    elif failure == "walltime":
        p["training_spec"]["stop_conditions"][0]["max_walltime_minutes"] = 6
    elif failure == "groups":
        p["input_request"]["split_spec"]["group_columns"] = []
    elif failure == "features":
        p["training_spec"]["model_output_contract"]["feature_columns"] = ["wrong"]
    else:
        p["input_request"]["execution_mode"] = "reproducible"
    before = _files(tmp_path)
    response = _call(tmp_path, p)
    assert response["result_status"] == "blocked", response
    assert "training_preparation" not in response["result"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "override", ["snapshot", "input_preview", "metrics", "project_root", "validator", "permission"]
)
def test_preparation_cannot_override_derived_data_or_supply_fake_observations(
    tmp_path, round_preparation_case, override
):
    p = round_preparation_case
    if override == "snapshot":
        p["input_request"]["dataset_snapshot"] = p["feedback_request"]["dataset_update"][
            "base_snapshot"
        ]
    elif override == "input_preview":
        p["training_spec"]["input_preview"] = {}
    elif override == "metrics":
        p["training_spec"]["metric_results"] = {"mae_ev": 0.0}
    elif override == "project_root":
        p["feedback_request"]["project_root"] = str(tmp_path.parent)
    elif override == "validator":
        p["feedback_request"]["collected_reaction_validator"] = True
    else:
        p["training_spec"]["resource_profile"]["remote_execution_permitted"] = True
    response = _call(tmp_path, p)
    assert response["result_status"] in {"blocked", "failed"}, response
    assert "training_preparation" not in (response.get("result") or {})
    if override != "permission":
        assert response["error"]["code"] == "schema_validation_failed"


@pytest.mark.parametrize("failure", ["queue", "collected_bytes", "dataset_bytes"])
def test_preparation_rechecks_current_sources_and_completed_queue(
    tmp_path, round_preparation_case, failure
):
    p = round_preparation_case
    feedback = p["feedback_request"]
    if failure == "queue":
        _mutate_task(
            feedback["queue_database_path"],
            next(iter(feedback["label_task_bindings"])),
            lambda r: r.update(produced_evidence_refs=[]),
        )
    elif failure == "collected_bytes":
        source = feedback["collected_reactions"][0]["energy_receipts"][1]["request"]
        path = Path(source["output_directory"]) / "OUTCAR"
        path.write_bytes(path.read_bytes() + b"changed")
    else:
        path = feedback["dataset_update"]["updated_snapshot"]["source_hashes"][0]["source_path"]
        Path(path).write_text("changed")
    before = _files(tmp_path)
    response = _call(tmp_path, p)
    assert response["result_status"] == "blocked", response
    assert response["result"]["readback_attempted"] is True
    assert response["result"]["readback_performed"] is None
    assert _files(tmp_path) == before


@pytest.mark.parametrize("target", ["base", "updated", "state", "queue", "sidecar"])
def test_all_paths_are_admitted_before_any_domain_read(
    tmp_path, round_preparation_case, monkeypatch, target
):
    p = round_preparation_case
    feedback = p["feedback_request"]
    outside = tmp_path.parent / "outside"
    if target in {"base", "updated"}:
        feedback["dataset_update"][target + "_snapshot"]["source_hashes"][0]["source_path"] = str(
            outside
        )
    elif target == "state":
        feedback["collected_reactions"][0]["energy_receipts"][1]["request"]["output_directory"] = (
            str(outside)
        )
    elif target == "queue":
        feedback["queue_database_path"] = str(outside)
    else:
        Path(feedback["queue_database_path"] + "-wal").symlink_to(outside)
    load_chem_mcp_server()
    from servers import ml_collected_feedback, ml_feedback, ml_round_preparation

    def fail(*a, **kw):
        pytest.fail("reader invoked before all paths admitted")

    monkeypatch.setattr(ml_collected_feedback, "validate_ml_dataset_update_receipt", fail)
    monkeypatch.setattr(ml_collected_feedback, "_validate_collected_reactions", fail)
    monkeypatch.setattr(ml_feedback, "read_sqlite_queue_tasks", fail)
    monkeypatch.setattr(ml_round_preparation, "prepare_ml_input_object_preview", fail)
    response = _call(tmp_path, p)
    assert response["result_status"] == "blocked", response
    assert response["result"]["readback_attempted"] is False


def test_replay_binds_budget_configuration_and_observation(tmp_path, round_preparation_case):
    response = _call(tmp_path, round_preparation_case)
    replay = response["result"]["replay_request"]
    assert _call(tmp_path, replay)["result"] == response["result"]
    replay["training_spec"]["resource_profile"]["cpu_cores"] = 2
    result = _call(tmp_path, replay)
    assert result["result_status"] == "blocked", result
    assert "content hash mismatch" in result["result"]["message"]


def test_source_process_recovers_preparation_and_lists_schema(tmp_path, round_preparation_case):
    expected = _call(tmp_path, round_preparation_case)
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
        schema = next(
            t["inputSchema"]
            for t in listing["tools"]
            if t["name"] == "ml_train_prepare_collected_next_round"
        )
        assert "dataset_snapshot" not in schema["properties"]["input_request"]["properties"]
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_prepare_collected_next_round",
                "arguments": expected["result"]["replay_request"],
            },
            3,
        )
        assert response["result_status"] == "ok", response
        assert response["result"] == expected["result"]
        assert _files(tmp_path) == before
    finally:
        process.terminate()
        process.wait(timeout=15)


def test_controlled_preparation_stops_before_request_handling(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_round_preparation

    monkeypatch.setattr(ml_round_preparation, "_schema", lambda: pytest.fail("request handled"))
    with execution_mode_scope("controlled"):
        result = ml_round_preparation.ml_train_prepare_collected_next_round({})
    assert result["blockers"] == ["ml_round_preparation_daily_mode_required"]
