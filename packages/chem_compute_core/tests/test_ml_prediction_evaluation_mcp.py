"""Current-source tools consume synthetic files; no model or runner executes."""

from __future__ import annotations

import copy
import json
import runpy
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = runpy.run_path(str(ROOT / "packages/chem_compute_ml/tests/test_prediction_evaluation.py"))
INTERVALS = runpy.run_path(
    str(ROOT / "packages/chem_compute_ml/tests/test_prediction_intervals.py")
)


def _call(project, name, arguments, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": name,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


def _training(request, daily):
    receipt = FIXTURE["_evaluate"](request)
    training = FIXTURE["HELPERS"]["training_payload"](FIXTURE["HELPERS"]["prepare_daily"](daily))
    training["resource_profile"]["max_validation_rows"] = 4
    training.update(
        metrics=["mae", "rmse"],
        metric_results=receipt.metric_results,
        metric_directions={},
        benchmark_metric_targets={},
        prediction_evaluation=receipt.model_dump(mode="json"),
    )
    return training


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("intervals", [False, True])
def test_daily_source_tool_evaluates_without_model_or_writes(
    tmp_path, monkeypatch, mode, intervals
):
    request, _, daily = (INTERVALS if intervals else FIXTURE)["_case"](tmp_path)
    # The test fixture makes a ready preview in the same active route mode.
    daily["execution_mode"] = mode
    from servers import ml_train

    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    monkeypatch.setattr(ml_train, "run_process", lambda **kw: pytest.fail("runner launched"))
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    result = _call(tmp_path, "ml_train_evaluate_predictions", {"request": request}, mode)
    assert result["result_status"] == "ok", result
    data = result["result"]
    assert data["receipt"]["metric_results"] == {"mae": 0.5, "rmse": 0.5}
    assert data["metric_origin"] == "recomputed_supplied_predictions"
    assert data["training_executed"] is False
    assert data["model_execution_verified"] is False
    if intervals:
        assert data["receipt"]["interval_coverage"]["covered_count"] == 3
        assert data["interval_calibration_evidence"]["covered_count"] == 3
        assert data["interval_calibration_evidence"]["sample_count"] == 4
        assert data["receipt"]["interval_coverage"]["uncertainty_calibrated"] is False
    else:
        assert "interval_calibration_evidence" not in data
    training = _training(request, daily)
    preview = _call(tmp_path, "ml_train_evaluation_preview", {"request": training}, mode)
    assert preview["result_status"] == "ok", preview
    assert preview["result"]["metric_origin"] == "recomputed_supplied_predictions"
    assert preview["result"]["preview"]["prediction_evaluation"] == data["receipt"]
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}


@pytest.mark.parametrize("field", ["csv", "model_artifact", "prediction_artifact"])
@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_all_sources_scoped_before_domain_evaluator(tmp_path, monkeypatch, field, kind):
    project = tmp_path / "project"
    project.mkdir()
    request, _, _ = FIXTURE["_case"](project)
    outside = tmp_path / "outside"
    outside.write_text("do not read")
    if kind == "outside":
        path = str(outside)
    elif kind == "relative":
        path = "relative.json"
    elif kind == "parent":
        path = str(project / ".." / "outside")
    elif kind == "missing":
        path = str(project / "missing")
    else:
        link = project / "link"
        link.symlink_to(outside)
        path = str(link)
    if field == "csv":
        request["dataset_snapshot"]["source_hashes"][0]["source_path"] = path
    else:
        request[field]["uri"] = path
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train, "evaluate_ml_prediction_artifact", lambda *a: pytest.fail("read before scope")
    )
    result = _call(project, "ml_train_evaluate_predictions", {"request": request})
    assert result["result_status"] == "blocked", result
    assert outside.read_text() == "do not read"


def test_embedded_receipt_paths_checked_before_preview_model(tmp_path, monkeypatch):
    request, _, daily = FIXTURE["_case"](tmp_path)
    training = _training(request, daily)
    training["prediction_evaluation"]["request"]["model_artifact"]["uri"] = str(
        tmp_path.parent / "outside.bin"
    )
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train.MlTrainingEvaluationPreviewRequest,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("read before scope"),
    )
    result = _call(tmp_path, "ml_train_evaluation_preview", {"request": training})
    assert result["result_status"] == "blocked", result


@pytest.mark.parametrize("intervals", [False, True])
def test_ranking_restore_checks_new_sources_before_model_and_preserves_origin(
    tmp_path, monkeypatch, intervals
):
    request, _, daily = (INTERVALS if intervals else FIXTURE)["_case"](tmp_path)
    training = _training(request, daily)
    benchmark = json.loads(
        (ROOT / "packages/chem_compute_ml/tests/fixtures/ml_screening_metrics.json").read_text()
    )
    benchmark["metrics"] = dict(training["metric_results"])
    ranking = {
        "request_id": "ranking.evaluated",
        "candidate_pool_ref": "pool.fixture",
        "benchmark_payload": benchmark,
        "acquisition_function": "expected_improvement",
        "top_k": 2,
        "selection_criteria": [
            {
                "criterion_id": "criterion.fixture",
                "acquisition_function": "expected_improvement",
                "score_field": "score",
                "uncertainty_field": "uncertainty",
                "direction": "descending",
                "evidence_refs": ["synthetic"],
                "rationale": "synthetic",
            }
        ],
    }
    result = _call(
        tmp_path, "ml_train_rank_candidates", {"request": ranking, "evaluation_request": training}
    )
    assert result["result_status"] == "ok", result
    snapshot = result["result"]["snapshot"]
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {
            "snapshot": snapshot,
            "snapshot_sha256": result["result"]["snapshot_sha256"],
        },
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["metric_origin"] == "recomputed_supplied_predictions"
    assert restored["result"]["dataset_revalidated"] is True
    evaluation = restored["result"]["snapshot"]["request"]["training_preview"][
        "prediction_evaluation"
    ]
    if intervals:
        assert evaluation["interval_coverage"]["covered_count"] == 3
    damaged = copy.deepcopy(snapshot)
    damaged["request"]["training_preview"]["prediction_evaluation"]["request"][
        "prediction_artifact"
    ]["uri"] = str(tmp_path.parent / "outside.json")
    from servers import ml_train

    monkeypatch.setattr(
        ml_train.MlRankingSnapshot,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("read before scope"),
    )
    refused = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {
            "snapshot": damaged,
            "snapshot_sha256": durable_state_payload_sha256(damaged),
        },
    )
    assert refused["result_status"] == "blocked", refused


@pytest.mark.parametrize("intervals", [False, True])
def test_source_stdio_discovery_and_evaluation(tmp_path, intervals):
    request, _, _ = (INTERVALS if intervals else FIXTURE)["_case"](tmp_path)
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
        tool = next(
            item for item in listing["tools"] if item["name"] == "ml_train_evaluate_predictions"
        )
        assert tool["annotations"]["readOnlyHint"] is True
        assert set(tool["inputSchema"]["required"]) == {"project_root", "request"}
        assert "DatasetSnapshot" in tool["inputSchema"]["$defs"]
        assert "MlPredictionIntervalSpec" in tool["inputSchema"]["$defs"]
        result = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_evaluate_predictions",
                "execution_mode": "assist",
                "arguments": {"project_root": str(tmp_path), "request": request},
            },
            3,
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert result["result_status"] == "ok", result
    assert result["result"]["receipt"]["metric_results"]["mae"] == 0.5
    if intervals:
        assert result["result"]["interval_calibration_evidence"]["covered_count"] == 3
