"""Source-backed candidate import and ranking, only synthetic local files."""

from __future__ import annotations

import copy
import runpy
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256
from test_project_mcp_router import load_chem_mcp_server

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = runpy.run_path(str(ROOT / "packages/chem_compute_ml/tests/test_candidate_predictions.py"))


def _call(project, name, arguments, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": name,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_import_rank_and_restore(tmp_path, monkeypatch, mode):
    request, _, daily = FIXTURE["candidate_case"](tmp_path)
    daily["execution_mode"] = mode
    payload, training = FIXTURE["ranking_request"](request, daily)
    payload.pop("training_preview")
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(ml_train, "run_process", lambda **kw: pytest.fail("runner launched"))
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    imported = _call(tmp_path, "ml_train_import_candidate_predictions", {"request": request}, mode)
    assert imported["result_status"] == "ok", imported
    payload["candidate_predictions"] = imported["result"]["receipt"]
    payload["benchmark_payload"] = imported["result"]["benchmark_payload"]
    ranked = _call(
        tmp_path,
        "ml_train_rank_candidates",
        {"request": payload, "evaluation_request": training},
        mode,
    )
    assert ranked["result_status"] == "ok", ranked
    result = ranked["result"]
    assert result["prediction_origin"] == "imported_prediction_file"
    assert result["uncertainty_calibrated"] is False
    assert result["snapshot"]["bridge"]["ranked_candidate_refs"] == ["candidate.A", "candidate.B"]
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {"snapshot": result["snapshot"], "snapshot_sha256": result["snapshot_sha256"]},
        mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["snapshot"] == result["snapshot"]
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}


def _set_path(request, field, path):
    if field in {"pool_artifact", "prediction_artifact"}:
        request[field]["uri"] = path
    elif field == "csv":
        request["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
            "source_path"
        ] = path
    else:
        request["evaluation_receipt"]["request"][field]["uri"] = path


@pytest.mark.parametrize(
    "field",
    ["pool_artifact", "prediction_artifact", "csv", "model_artifact", "evaluation_predictions"],
)
@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_every_source_scoped_before_import_model(tmp_path, monkeypatch, field, kind):
    project = tmp_path / "project"
    project.mkdir()
    request, _, _ = FIXTURE["candidate_case"](project)
    outside = tmp_path / "outside"
    outside.write_text("do not read")
    if kind == "outside":
        path = str(outside)
    elif kind == "relative":
        path = "relative.csv"
    elif kind == "parent":
        path = str(project / ".." / "outside")
    elif kind == "missing":
        path = str(project / "missing")
    else:
        link = project / "link"
        link.symlink_to(outside)
        path = str(link)
    if field == "evaluation_predictions":
        request["evaluation_receipt"]["request"]["prediction_artifact"]["uri"] = path
    else:
        _set_path(request, field, path)
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train.MlCandidatePredictionRequest,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("domain read before scope"),
    )
    result = _call(project, "ml_train_import_candidate_predictions", {"request": request})
    assert result["result_status"] == "blocked", result


@pytest.mark.parametrize("restore", [False, True])
def test_embedded_import_paths_scoped_before_any_domain_read(tmp_path, monkeypatch, restore):
    request, _, daily = FIXTURE["candidate_case"](tmp_path)
    payload, training = FIXTURE["ranking_request"](request, daily)
    payload.pop("training_preview")
    ranked = _call(
        tmp_path, "ml_train_rank_candidates", {"request": payload, "evaluation_request": training}
    )
    assert ranked["result_status"] == "ok", ranked
    snapshot = copy.deepcopy(ranked["result"]["snapshot"])
    load_chem_mcp_server()
    from servers import ml_train

    if restore:
        snapshot["request"]["candidate_predictions"]["request"]["pool_artifact"]["uri"] = str(
            tmp_path.parent / "outside.csv"
        )
        monkeypatch.setattr(
            ml_train.MlRankingSnapshot,
            "model_validate_json",
            lambda *a, **kw: pytest.fail("snapshot read before scope"),
        )
        result = _call(
            tmp_path,
            "ml_train_validate_ranking",
            {"snapshot": snapshot, "snapshot_sha256": durable_state_payload_sha256(snapshot)},
        )
    else:
        payload["candidate_predictions"]["request"]["prediction_artifact"]["uri"] = str(
            tmp_path.parent / "outside.json"
        )
        monkeypatch.setattr(
            ml_train,
            "compile_ml_training_evaluation_preview",
            lambda *a: pytest.fail("training read before candidate scope"),
        )
        result = _call(
            tmp_path,
            "ml_train_rank_candidates",
            {"request": payload, "evaluation_request": training},
        )
    assert result["result_status"] == "blocked", result


def test_source_stdio_discovery_and_import(tmp_path):
    request, _, _ = FIXTURE["candidate_case"](tmp_path)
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
            item
            for item in listing["tools"]
            if item["name"] == "ml_train_import_candidate_predictions"
        )
        assert tool["annotations"]["readOnlyHint"] is True
        result = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": tool["name"],
                "arguments": {"project_root": str(tmp_path), "request": request},
            },
            3,
        )
        assert result["result_status"] == "ok", result
        assert result["result"]["model_execution_verified"] is False
    finally:
        process.terminate()
        process.wait(timeout=15)


def test_direct_controlled_import_stops_before_request_handling(monkeypatch):
    from chem_compute_core.execution_mode import ExecutionMode

    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(ml_train, "active_execution_mode", lambda: ExecutionMode.CONTROLLED)
    monkeypatch.setattr(ml_train, "resolve_project_root", lambda *a: pytest.fail("request handled"))
    result = ml_train.ml_train_import_candidate_predictions({})
    assert result["status"] == "BLOCK"
    assert result["side_effects_executed"] is False
