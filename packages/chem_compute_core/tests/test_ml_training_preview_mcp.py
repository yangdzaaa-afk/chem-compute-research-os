"""Daily ML previews through the current-source router, without training or writes."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256


def _call(project, tool, request, *, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": tool,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), "request": request},
        }
    )


@pytest.fixture
def input_request(tmp_path):
    source = tmp_path / "labels.csv"
    source.write_text(
        "structure_group,reaction_group,feature,target,split\n"
        "s1,r1,1,2,train\ns2,r2,2,3,train\n"
        "s3,r3,3,4,validation\ns4,r4,4,5,test\n",
        encoding="utf-8",
    )
    frozen = load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-data",
            "tool": "ml_data_freeze_dataset",
            "execution_mode": "assist",
            "arguments": {
                "project_root": str(tmp_path),
                "request": {
                    "dataset_id": "dataset.preview.fixture",
                    "source_path": str(source),
                    "source_refs": ["source.synthetic"],
                    "split_strategy": {
                        "strategy_id": "split.fixture",
                        "strategy": "fixed_column",
                        "split_column": "split",
                        "group_columns": ["structure_group", "reaction_group"],
                        "method_profile_ref": "method.split.fixture",
                        "source_refs": ["source.split"],
                    },
                    "feature_recipe": {
                        "recipe_id": "recipe.fixture",
                        "feature_columns": ["feature"],
                        "target_column": "target",
                        "method_profile_ref": "method.feature.fixture",
                        "source_refs": ["source.feature"],
                    },
                },
            },
        }
    )
    assert frozen["result_status"] == "ok"
    snapshot = frozen["result"]["snapshot"]
    return {
        "request_id": "prepare.fixture",
        "task_family_decision": "active_learning",
        "method_profile_ref": "method.ml.fixture",
        "method_profile_sha256": "a" * 64,
        "dataset_snapshot": snapshot,
        "target_spec": {"column": "target"},
        "feature_spec": {"columns": ["feature"]},
        "split_spec": frozen["result"]["split_spec"],
        "benchmark_suite_ref": "benchmark.fixture",
        "source_refs": ["source.synthetic"],
    }


def _evaluation_request(preview):
    return {
        "request_id": "evaluation.fixture",
        "input_preview": preview,
        "model_family": "random_forest",
        "training_profile_ref": "training.fixture",
        "metrics": ["mae_ev"],
        "metric_results": {"mae_ev": 0.2},
        "metric_directions": {"mae_ev": "lower_is_better"},
        "benchmark_metric_targets": {"mae_ev": 0.25},
        "resource_profile": {
            "profile_id": "budget.fixture",
            "runner_kind": "local_small_run",
            "cpu_cores": 1,
            "memory_gb": 1.0,
            "max_walltime_minutes": 5,
            "max_train_rows": 2,
            "max_validation_rows": 1,
            "random_seed": 17,
        },
        "stop_conditions": [
            {
                "condition_id": "stop.fixture",
                "kind": "walltime_limit",
                "max_walltime_minutes": 5,
                "reason": "synthetic preview budget",
            }
        ],
        "model_output_contract": {
            "contract_id": "output.fixture",
            "model_artifact_ref": "model.preview.fixture",
            "prediction_schema": {"prediction": "float", "uncertainty": "float"},
            "target_column": "target",
            "feature_columns": ["feature"],
            "serialization_format": "json",
        },
        "source_refs": ["metrics.synthetic"],
    }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_json_chain_without_authority_process_or_writes(
    tmp_path, input_request, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    from servers import ml_train

    monkeypatch.setattr(ml_train, "run_process", lambda **kw: pytest.fail("process launched"))
    source = tmp_path / "labels.csv"
    before = source.read_bytes()
    prepared = _call(tmp_path, "ml_train_prepare_inputs", input_request, mode=mode)
    assert prepared["result_status"] == "ok", prepared
    result = prepared["result"]
    assert result["schema_version"] == "chem.compute.ml.preview-operation.v1"
    assert result["execution_mode"] == mode
    preview = json.loads(json.dumps(result["preview"]))
    assert preview["execution_mode"] == mode
    assert preview["input_object_ready"]
    assert preview["decision_bound_input_manifest"] is None
    assert preview["research_decision_package_ref"] is None
    assert result["preview_sha256"] == durable_state_payload_sha256(preview)
    request = _evaluation_request(preview)
    evaluated = _call(tmp_path, "ml_train_evaluation_preview", request, mode=mode)
    assert evaluated["result_status"] == "ok", evaluated
    evaluation = evaluated["result"]
    assert evaluation["metric_origin"] == "caller_supplied_preview"
    assert evaluation["preview"]["group_columns"] == ["structure_group", "reaction_group"]
    assert evaluation["preview"]["metric_results"] == {"mae_ev": 0.2}
    assert evaluation["preview"]["dataset_validation_sha256"] == (
        durable_state_payload_sha256(input_request["dataset_snapshot"])
    )
    assert evaluation["preview"]["training_run_permitted"] is False
    assert evaluation["preview"]["benchmark_completed"] is False
    for value in (result, evaluation):
        assert value["side_effects_executed"] is False
        assert value["training_executed"] is False
        assert value["runner_dispatch_permitted"] is False
        assert value["training_backend_available"] is False
        assert value["evaluation_executed"] is False
        assert value["qualification_ceiling"] == "fixture_validated_only"
        assert value["preview_sha256"] == durable_state_payload_sha256(value["preview"])
    repeated = _call(tmp_path, "ml_train_evaluation_preview", request, mode=mode)
    assert repeated["result"] == evaluation
    assert "execution_mode" not in input_request  # no mutation of caller request
    assert source.read_bytes() == before
    assert list(tmp_path.iterdir()) == [source]


def test_discovery_publishes_full_schema_and_daily_boundary():
    server = load_chem_mcp_server()
    listing = server.chem_compute_list_tools({"server": "ml-train", "execution_mode": "assist"})
    tools = {row["name"]: row for row in listing["tools"]}
    for name in ("ml_train_prepare_inputs", "ml_train_evaluation_preview"):
        tool = tools[name]
        schema = tool["inputSchema"]
        assert set(schema["required"]) == {"project_root", "request"}
        assert schema["properties"]["request"]["type"] == "object"
        assert "DatasetSnapshot" in schema["$defs"]
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["openWorldHint"] is False
    request_schema = tools["ml_train_prepare_inputs"]["inputSchema"]["properties"]["request"]
    assert "decision_context" not in request_schema["properties"]
    assert "default" not in request_schema["properties"]["execution_mode"]


@pytest.mark.parametrize("operation", ["prepare", "evaluation"])
@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_paths_rejected_before_any_csv_read(tmp_path, input_request, monkeypatch, operation, kind):
    if operation == "evaluation":
        prepared = _call(tmp_path, "ml_train_prepare_inputs", input_request)
        assert prepared["result_status"] == "ok", prepared
        request = _evaluation_request(prepared["result"]["preview"])
        snapshot = request["input_preview"]["dataset_snapshot"]
        tool = "ml_train_evaluation_preview"
    else:
        request = input_request
        snapshot = request["dataset_snapshot"]
        tool = "ml_train_prepare_inputs"
    source = tmp_path / "labels.csv"
    bad_path = {
        "outside": tmp_path.parent / "outside.csv",
        "relative": Path("labels.csv"),
        "parent": tmp_path / ".." / tmp_path.name / "labels.csv",
        "symlink": tmp_path / "alias.csv",
        "missing": tmp_path / "missing.csv",
    }[kind]
    if kind == "symlink":
        bad_path.symlink_to(source)
    snapshot["source_hashes"][0]["source_path"] = str(bad_path)
    original = Path.read_bytes

    def guard(path):
        if path.suffix == ".csv":
            pytest.fail(f"CSV read before scope check: {path}")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guard)
    result = _call(tmp_path, tool, request)
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


@pytest.mark.parametrize("operation", ["prepare", "evaluation"])
def test_request_mode_must_match_active_route(tmp_path, input_request, operation):
    if operation == "prepare":
        input_request["execution_mode"] = "reproducible"
        request = input_request
        tool = "ml_train_prepare_inputs"
    else:
        prepared = _call(tmp_path, "ml_train_prepare_inputs", input_request, mode="reproducible")
        assert prepared["result_status"] == "ok", prepared
        request = _evaluation_request(prepared["result"]["preview"])
        tool = "ml_train_evaluation_preview"
    result = _call(tmp_path, tool, request, mode="assist")
    assert result["result_status"] == "blocked", result
    assert "mode" in result["result"]["message"]


def test_legacy_preview_missing_mode_is_not_silently_downgraded(tmp_path, input_request):
    prepared = _call(tmp_path, "ml_train_prepare_inputs", input_request)
    assert prepared["result_status"] == "ok", prepared
    preview = prepared["result"]["preview"]
    preview.pop("execution_mode")
    result = _call(tmp_path, "ml_train_evaluation_preview", _evaluation_request(preview))
    assert result["result_status"] == "blocked", result


@pytest.mark.parametrize("mutation", ["unknown", "context", "snapshot_unknown"])
def test_unknown_fields_and_nested_context_rejected_by_schema(tmp_path, input_request, mutation):
    if mutation == "unknown":
        input_request["train_now"] = True
    elif mutation == "context":
        input_request["decision_context"] = {}
    else:
        input_request["dataset_snapshot"]["unexpected"] = "value"
    result = _call(tmp_path, "ml_train_prepare_inputs", input_request)
    assert result["call_status"] == "error", result
    assert result["error"]["code"] == "schema_validation_failed"
    assert result["handler_executed"] is False


@pytest.mark.parametrize("drift", ["content", "group", "features", "budget", "metric"])
def test_evaluation_rejects_drift_budget_and_invalid_metrics(tmp_path, input_request, drift):
    prepared = _call(tmp_path, "ml_train_prepare_inputs", input_request)
    assert prepared["result_status"] == "ok", prepared
    request = _evaluation_request(copy.deepcopy(prepared["result"]["preview"]))
    if drift == "content":
        source = tmp_path / "labels.csv"
        source.write_text(source.read_text().replace(",1,2,train", ",1,8,train"))
    elif drift == "group":
        request["input_preview"]["dataset_snapshot"]["group_columns"] = []
    elif drift == "features":
        request["input_preview"]["feature_spec"]["columns"] = ["target"]
    elif drift == "budget":
        request["resource_profile"]["max_train_rows"] = 1
    else:
        request["metric_results"]["mae_ev"] = True
    result = _call(tmp_path, "ml_train_evaluation_preview", request)
    assert result["result_status"] in {"blocked", "failed"}, result
    assert list(tmp_path.iterdir()) == [tmp_path / "labels.csv"]


def test_controlled_route_cannot_be_downgraded_by_nested_mode(tmp_path, input_request):
    input_request["execution_mode"] = "assist"
    result = _call(tmp_path, "ml_train_prepare_inputs", input_request, mode="controlled")
    assert result["handler_executed"] is False
    assert result["call_status"] == "error"


@pytest.mark.parametrize("evaluation", [False, True])
def test_direct_controlled_handler_stops_before_parsing_or_reading(monkeypatch, evaluation):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train, "_scoped_preview_request", lambda *a, **kw: pytest.fail("parsed request")
    )
    handler = (
        ml_train.ml_train_evaluation_preview if evaluation else ml_train.ml_train_prepare_inputs
    )
    with execution_mode_scope("controlled"):
        result = handler({"request": {"execution_mode": "assist"}})
    assert result["blockers"] == ["ml_preview_daily_mode_required"]
    assert result["execution_mode"] == "controlled"
    assert result["side_effects_executed"] is False


def test_scoped_read_failure_returns_structured_rejection(tmp_path, input_request, monkeypatch):
    original = Path.read_bytes

    def reject(path):
        if path == tmp_path / "labels.csv":
            raise PermissionError("synthetic denied file read")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", reject)
    result = _call(tmp_path, "ml_train_prepare_inputs", input_request)
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_preview_source_read_failed"]
    assert result["result"]["exception_type"] == "PermissionError"


def test_source_stdio_prepares_and_evaluates_from_snapshot(tmp_path, input_request):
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
        assert "ml_train_prepare_inputs" in {tool["name"] for tool in listing["tools"]}
        prepared = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_prepare_inputs",
                "arguments": {"project_root": str(tmp_path), "request": input_request},
            },
            3,
        )
        assert prepared["result_status"] == "ok", prepared
        evaluated = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_evaluation_preview",
                "arguments": {
                    "project_root": str(tmp_path),
                    "request": _evaluation_request(prepared["result"]["preview"]),
                },
            },
            4,
        )
        assert evaluated["result_status"] == "ok", evaluated
        assert evaluated["result"]["metric_origin"] == "caller_supplied_preview"
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert list(tmp_path.iterdir()) == [tmp_path / "labels.csv"]
