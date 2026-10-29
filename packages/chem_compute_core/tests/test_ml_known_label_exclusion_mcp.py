"""Current-source selection and enqueue replay with synthetic local files only."""

import copy
import runpy
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_predictions_mcp import _call
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import read_sqlite_queue_tasks

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = runpy.run_path(str(ROOT / "packages/chem_compute_ml/tests/test_known_label_exclusion.py"))


def _arguments(project, mode="assist", *, all_known=False):
    request, predictions, daily = FIXTURE["case"](project)
    request["known_label_exclusion"] = FIXTURE["policy"]()
    if all_known:
        rows = FIXTURE["_rows"](request)
        rows[1].update(structure_ref="s1", reaction_ref="r1", feature="1")
        FIXTURE["_pool"](request, predictions, project, rows)
    daily["execution_mode"] = mode
    ranking, evaluation = FIXTURE["FIXTURE"]["ranking_request"](request, daily)
    ranking.pop("training_preview")
    return request, {"request": ranking, "evaluation_request": evaluation}


def _enqueue_arguments(project, ranking, result):
    return {
        "ranking_request": ranking,
        "snapshot_sha256": result["snapshot_sha256"],
        "proposal_id": result["snapshot"]["bridge"]["campaign_task_proposals"][0]["proposal_id"],
        "queue_database_path": str(project / "queue.sqlite3"),
        "campaign_id": "campaign.synthetic",
        "graph_id": "graph.synthetic",
        "engine_family": "vasp",
        "runner_profile_ref": "runner.synthetic",
        "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
    }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_filtered_import_ranking_restore_and_enqueue_only(tmp_path, monkeypatch, mode):
    request, ranking = _arguments(tmp_path, mode)
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(ml_train, "run_process", lambda **kw: pytest.fail("runner launched"))
    before = FIXTURE["_facts"](tmp_path)
    imported = _call(tmp_path, "ml_train_import_candidate_predictions", {"request": request}, mode)
    assert imported["result_status"] == "ok", imported
    receipt = imported["result"]["receipt"]
    assert receipt["exclusions"][0]["candidate_ref"] == "candidate.A"
    assert len(receipt["candidate_scores"]) == 2
    ranking["request"]["candidate_predictions"] = receipt
    ranking["request"]["benchmark_payload"] = imported["result"]["benchmark_payload"]
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking, mode)
    assert ranked["result_status"] == "ok", ranked
    result = ranked["result"]
    assert result["snapshot"]["bridge"]["ranked_candidate_refs"] == ["candidate.B"]
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {"snapshot": result["snapshot"], "snapshot_sha256": result["snapshot_sha256"]},
        mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["snapshot"] == result["snapshot"]
    assert FIXTURE["_facts"](tmp_path) == before

    evidence = tmp_path.parent / f"{tmp_path.name}-evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    arguments = _enqueue_arguments(tmp_path, ranking, result)
    enqueued = _call(tmp_path, "ml_train_enqueue_candidate", arguments, mode)
    assert enqueued["result_status"] == "ok", enqueued
    task = enqueued["result"]["task"]
    assert task["spec"]["task_payload"]["candidate_ref"] == "candidate.B"
    assert enqueued["result"]["runner_dispatch_permitted"] is False
    assert enqueued["result"]["training_executed"] is False
    records = read_sqlite_queue_tasks(
        database_path=arguments["queue_database_path"], task_ids=[task["spec"]["task_id"]]
    )
    assert len(records) == 1 and records[0].model_dump(mode="json") == task
    files = {**FIXTURE["_facts"](tmp_path), **FIXTURE["_facts"](evidence)}
    replayed = _call(
        tmp_path, "ml_train_enqueue_candidate", enqueued["result"]["replay_request"], mode
    )
    assert replayed["result_status"] == "ok", replayed
    assert replayed["result"]["task"] == task
    assert replayed["result"]["operation_id"] == enqueued["result"]["operation_id"]
    after = {**FIXTURE["_facts"](tmp_path), **FIXTURE["_facts"](evidence)}
    # The existing enqueue API records each authorized replay attempt outside the
    # project. Its previous evidence and the project/queue bytes remain intact.
    assert all(after[path] == fact for path, fact in files.items())
    assert all(path.is_relative_to(evidence) for path in after.keys() - files.keys())


@pytest.mark.parametrize("change", ["source", "receipt", "benchmark"])
@pytest.mark.parametrize("action", ["restore", "enqueue"])
def test_rehashed_exclusion_or_sources_cannot_reintroduce_known_candidate(
    tmp_path, monkeypatch, change, action
):
    _, ranking = _arguments(tmp_path)
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking)
    assert ranked["result_status"] == "ok", ranked
    result = copy.deepcopy(ranked["result"])
    snapshot = result["snapshot"]
    request = snapshot["request"] if action == "restore" else ranking["request"]
    if change == "source":
        pool = tmp_path / "pool.csv"
        pool.write_text(pool.read_text().replace("s1,r1,1", "changed,r1,1"))
    elif change == "receipt":
        receipt = request["candidate_predictions"]
        receipt["exclusions"] = []
        receipt["receipt_sha256"] = sha(
            {key: value for key, value in receipt.items() if key != "receipt_sha256"}
        )
    else:
        request["benchmark_payload"]["candidate_scores"].append(
            request["candidate_predictions"]["candidate_scores"][0]
        )
    evidence = tmp_path.parent / f"{tmp_path.name}-evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    before = FIXTURE["_facts"](tmp_path)
    if action == "restore":
        returned = _call(
            tmp_path,
            "ml_train_validate_ranking",
            {"snapshot": snapshot, "snapshot_sha256": sha(snapshot)},
        )
    else:
        returned = _call(
            tmp_path, "ml_train_enqueue_candidate", _enqueue_arguments(tmp_path, ranking, result)
        )
    assert returned["result_status"] in {"blocked", "failed"}, returned
    assert FIXTURE["_facts"](tmp_path) == before
    assert not list(evidence.iterdir())
    assert not (tmp_path / "queue.sqlite3").exists()


def test_all_known_blocks_proposals_and_queue_write(tmp_path, monkeypatch):
    _, ranking = _arguments(tmp_path, all_known=True)
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking)
    assert ranked["result_status"] == "blocked", ranked
    bridge = ranked["result"]["snapshot"]["bridge"]
    assert bridge["campaign_task_proposals"] == []
    assert "ranked_candidate_refs_required" in bridge["blockers"]
    evidence = tmp_path.parent / f"{tmp_path.name}-evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    result = ranked["result"]
    arguments = {
        "ranking_request": ranking,
        "snapshot_sha256": result["snapshot_sha256"],
        "proposal_id": "cannot-exist",
        "queue_database_path": str(tmp_path / "queue.sqlite3"),
        "campaign_id": "campaign.synthetic",
        "graph_id": "graph.synthetic",
        "engine_family": "vasp",
        "runner_profile_ref": "runner.synthetic",
        "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
    }
    denied = _call(tmp_path, "ml_train_enqueue_candidate", arguments)
    assert denied["result_status"] == "blocked", denied
    assert not (tmp_path / "queue.sqlite3").exists()
    assert not list(evidence.iterdir())


def test_new_source_stdio_schema_and_filtered_recovery(tmp_path):
    request, ranking = _arguments(tmp_path)
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking)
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
        tool = next(
            item
            for item in listing["tools"]
            if item["name"] == "ml_train_import_candidate_predictions"
        )
        assert "known_label_exclusion" in str(tool["inputSchema"])
        assert tool["annotations"]["readOnlyHint"] is True
        imported = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": tool["name"],
                "arguments": {"project_root": str(tmp_path), "request": request},
            },
            3,
        )
        assert imported["result_status"] == "ok", imported
        assert imported["result"]["receipt"] == ranking["request"]["candidate_predictions"]
        result = ranked["result"]
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_validate_ranking",
                "arguments": {
                    "project_root": str(tmp_path),
                    "snapshot": result["snapshot"],
                    "snapshot_sha256": result["snapshot_sha256"],
                },
            },
            4,
        )
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["snapshot"] == result["snapshot"]
    finally:
        process.terminate()
        process.wait(timeout=15)
