"""Current-source ranking and JSON replay use the established ML lineage contracts."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256
from test_ml_training_preview_mcp import _evaluation_request, input_request  # noqa: F401


def _call(project, tool, arguments, *, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": tool,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


@pytest.fixture
def ranking_arguments(tmp_path, input_request):  # noqa: F811 - imported pytest fixture
    prepared = _call(tmp_path, "ml_train_prepare_inputs", {"request": input_request})
    assert prepared["result_status"] == "ok", prepared
    return {
        "evaluation_request": _evaluation_request(prepared["result"]["preview"]),
        "request": {
            "request_id": "ranking.synthetic",
            "candidate_pool_ref": "pool.synthetic",
            "benchmark_payload": {
                "benchmark_id": "benchmark.synthetic",
                "metrics": {"mae_ev": 0.2},
                "candidate_scores": [
                    {"candidate_ref": "candidate.a", "acquisition": 0.7, "uncertainty": 0.1},
                    {"candidate_ref": "candidate.b", "acquisition": 0.9, "uncertainty": 0.3},
                    {"candidate_ref": "candidate.c", "acquisition": 0.9, "uncertainty": 0.2},
                ],
                "limitations": ["caller supplied synthetic predictions"],
            },
            "acquisition_function": "expected_improvement",
            "selection_criteria": [
                {
                    "criterion_id": "criterion.synthetic",
                    "acquisition_function": "expected_improvement",
                    "score_field": "acquisition",
                    "uncertainty_field": "uncertainty",
                    "direction": "descending",
                    "evidence_refs": ["predictions.synthetic"],
                    "rationale": "synthetic candidate selection",
                }
            ],
            "top_k": 2,
            "source_refs": ["predictions.synthetic"],
        },
    }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_ranking_and_snapshot_replay_preserve_lineage_without_writes(
    tmp_path, ranking_arguments, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    from servers import ml_train

    monkeypatch.setattr(ml_train, "run_process", lambda **kw: pytest.fail("process launched"))
    ranking_arguments["evaluation_request"]["input_preview"]["execution_mode"] = mode
    before = (tmp_path / "labels.csv").read_bytes()
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments, mode=mode)
    assert ranked["result_status"] == "ok", ranked
    result = ranked["result"]
    snapshot = result["snapshot"]
    assert result["schema_version"] == "chem.compute.ml.ranking-operation.v1"
    assert result["snapshot_sha256"] == durable_state_payload_sha256(snapshot)
    assert result["prediction_origin"] == "caller_supplied_preview"
    assert result["dataset_revalidated"] is True
    assert result["side_effects_executed"] is False
    bridge = snapshot["bridge"]
    assert bridge["ranked_candidate_refs"] == ["candidate.b", "candidate.c"]
    for proposal in bridge["campaign_task_proposals"]:
        lineage = proposal["prediction_provenance"]
        training = snapshot["request"]["training_preview"]
        assert lineage["dataset_ref"] == training["dataset_ref"]
        assert lineage["dataset_validation_sha256"] == training["dataset_validation_sha256"]
        assert lineage["training_determinism_key"] == training["determinism_key"]
        assert lineage["model_artifact_ref"] == "model.preview.fixture"
        assert lineage["group_columns"] == ["structure_group", "reaction_group"]
        assert "predictions.synthetic" in lineage["source_refs"]
        assert proposal["side_effect_performed"] is False
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {
            "snapshot": json.loads(json.dumps(snapshot)),
            "snapshot_sha256": result["snapshot_sha256"],
        },
        mode=mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["snapshot"] == snapshot
    assert restored["result"]["dataset_revalidated"] is False
    assert restored["result"]["snapshot_sha256"] == result["snapshot_sha256"]
    repeated = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments, mode=mode)
    assert repeated["result"] == result
    assert "training_preview" not in ranking_arguments["request"]
    assert (tmp_path / "labels.csv").read_bytes() == before
    assert list(tmp_path.iterdir()) == [tmp_path / "labels.csv"]


def test_discovery_requires_evaluation_request_and_cannot_inject_training_preview():
    tools = load_chem_mcp_server().build_tools("ml-train")
    ranking = tools["ml_train_rank_candidates"]
    schema = ranking.input_schema
    assert set(schema["required"]) == {"project_root", "request", "evaluation_request"}
    assert "training_preview" not in schema["properties"]["request"]["properties"]
    assert schema["properties"]["request"]["additionalProperties"] is False
    assert "MlInputObjectPreview" in schema["$defs"]
    assert ranking.annotations["readOnlyHint"] is True
    restored = tools["ml_train_validate_ranking"]
    assert set(restored.input_schema["required"]) == {"project_root", "snapshot", "snapshot_sha256"}


@pytest.mark.parametrize("corruption", ["hash", "rank", "lineage", "request"])
def test_recovery_rejects_hash_or_derived_drift_even_if_hash_recomputed(
    tmp_path, ranking_arguments, corruption
):
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert ranked["result_status"] == "ok", ranked
    snapshot = copy.deepcopy(ranked["result"]["snapshot"])
    if corruption == "rank":
        snapshot["bridge"]["ranked_candidate_refs"] = ["candidate.a"]
    elif corruption == "lineage":
        snapshot["bridge"]["campaign_task_proposals"][0]["prediction_provenance"]["dataset_ref"] = (
            "dataset.wrong"
        )
    elif corruption == "request":
        snapshot["request"]["training_preview"]["training_profile_ref"] = "training.wrong"
    digest = "0" * 64 if corruption == "hash" else durable_state_payload_sha256(snapshot)
    restored = _call(
        tmp_path, "ml_train_validate_ranking", {"snapshot": snapshot, "snapshot_sha256": digest}
    )
    assert restored["result_status"] == "blocked", restored


@pytest.mark.parametrize("change", ["content", "groups", "budget", "mode", "preview_injection"])
def test_ranking_revalidates_upstream_request_and_rejects_drift(
    tmp_path, ranking_arguments, change
):
    if change == "content":
        path = tmp_path / "labels.csv"
        path.write_text(path.read_text().replace(",1,2,train", ",1,8,train"))
    elif change == "groups":
        ranking_arguments["evaluation_request"]["input_preview"]["dataset_snapshot"][
            "group_columns"
        ] = []
    elif change == "budget":
        ranking_arguments["evaluation_request"]["resource_profile"]["max_train_rows"] = 1
    elif change == "mode":
        ranking_arguments["evaluation_request"]["input_preview"]["execution_mode"] = "reproducible"
    else:
        ranking_arguments["request"]["training_preview"] = {}
    result = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert result["result_status"] in {"blocked", "failed"}, result
    assert list(tmp_path.iterdir()) == [tmp_path / "labels.csv"]


def test_ranking_checks_path_before_any_csv_read(tmp_path, ranking_arguments, monkeypatch):
    snapshot = ranking_arguments["evaluation_request"]["input_preview"]["dataset_snapshot"]
    snapshot["source_hashes"][0]["source_path"] = str(tmp_path.parent / "outside.csv")
    original = Path.read_bytes

    def guard(path):
        if path.suffix == ".csv":
            pytest.fail("CSV read before project scope check")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guard)
    result = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


@pytest.mark.parametrize("value", [0.7, True])
def test_benchmark_metrics_must_match_derived_evaluation(tmp_path, ranking_arguments, value):
    if value is True:
        ranking_arguments["evaluation_request"]["metric_results"]["mae_ev"] = 1.0
    ranking_arguments["request"]["benchmark_payload"]["metrics"]["mae_ev"] = value
    result = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert result["result_status"] == "blocked", result
    assert "metrics must match" in result["result"]["message"]


@pytest.mark.parametrize(
    "field,value", [("acquisition", True), ("uncertainty", -0.1), ("candidate_ref", "candidate.b")]
)
def test_invalid_candidate_payload_is_rejected(tmp_path, ranking_arguments, field, value):
    ranking_arguments["request"]["benchmark_payload"]["candidate_scores"][0][field] = value
    result = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_ranking_validation_failed"]


def test_recovery_mode_must_match_active_route(tmp_path, ranking_arguments):
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert ranked["result_status"] == "ok", ranked
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {
            "snapshot": ranked["result"]["snapshot"],
            "snapshot_sha256": ranked["result"]["snapshot_sha256"],
        },
        mode="reproducible",
    )
    assert restored["result_status"] == "blocked", restored
    assert "execution_mode" in restored["result"]["message"]


@pytest.mark.parametrize("restore", [False, True])
def test_direct_controlled_ranking_stops_before_request_handling(monkeypatch, restore):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(ml_train, "resolve_project_root", lambda *a: pytest.fail("parsed request"))
    handler = ml_train.ml_train_validate_ranking if restore else ml_train.ml_train_rank_candidates
    with execution_mode_scope("controlled"):
        result = handler({"request": {"execution_mode": "assist"}})
    assert result["blockers"] == ["ml_preview_daily_mode_required"]
    assert result["side_effects_executed"] is False


def test_missing_uncertainty_blocks_proposals_but_snapshot_remains_replayable(
    tmp_path, ranking_arguments
):
    ranking_arguments["request"]["benchmark_payload"]["candidate_scores"][1].pop("uncertainty")
    result = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert result["result_status"] == "blocked", result
    snapshot = result["result"]["snapshot"]
    assert snapshot["bridge"]["campaign_task_proposals"] == []
    assert snapshot["bridge"]["blockers"] == ["candidate_uncertainty_required"]
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {"snapshot": snapshot, "snapshot_sha256": result["result"]["snapshot_sha256"]},
    )
    assert restored["result_status"] == "blocked", restored
    assert restored["result"]["snapshot"] == snapshot


def test_new_source_process_restores_without_reading_original_csv(tmp_path, ranking_arguments):
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert ranked["result_status"] == "ok", ranked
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
        assert "ml_train_rank_candidates" in {row["name"] for row in listing["tools"]}
        live_ranked = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_rank_candidates",
                "arguments": {"project_root": str(tmp_path), **ranking_arguments},
            },
            3,
        )
        assert live_ranked["result"]["snapshot_sha256"] == ranked["result"]["snapshot_sha256"]
        # Remove only this test's generated CSV to prove archival replay is independent.
        (tmp_path / "labels.csv").unlink()
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_validate_ranking",
                "arguments": {
                    "project_root": str(tmp_path),
                    "snapshot": ranked["result"]["snapshot"],
                    "snapshot_sha256": ranked["result"]["snapshot_sha256"],
                },
            },
            4,
        )
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["snapshot"] == ranked["result"]["snapshot"]
        assert restored["result"]["dataset_revalidated"] is False
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert list(tmp_path.iterdir()) == []
