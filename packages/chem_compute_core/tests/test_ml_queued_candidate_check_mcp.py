"""Explicit-history overlap checks on synthetic rankings and local queues only."""

import copy
import json
import sqlite3

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_predictions_mcp import FIXTURE, _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_known_label_exclusion_mcp import _enqueue_arguments
from test_ml_state_inspection_mcp import _progress
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import read_sqlite_queue_tasks


@pytest.fixture
def queued_case(tmp_path, monkeypatch, request):
    mode = getattr(request, "param", "assist")
    request, _, daily = FIXTURE["candidate_case"](tmp_path)
    daily["execution_mode"] = mode
    ranking, evaluation = FIXTURE["ranking_request"](request, daily)
    ranking.pop("training_preview")
    ranking_request = {"request": ranking, "evaluation_request": evaluation}
    old = _call(tmp_path, "ml_train_rank_candidates", ranking_request, mode)
    assert old["result_status"] == "ok", old
    evidence = tmp_path.parent / (tmp_path.name + "-evidence")
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    admitted = _call(
        tmp_path,
        "ml_train_enqueue_candidate",
        _enqueue_arguments(tmp_path, ranking_request, old["result"]),
        mode,
    )
    assert admitted["result_status"] == "ok", admitted
    task = admitted["result"]["task"]
    ranking_request = copy.deepcopy(ranking_request)
    ranking_request["request"]["request_id"] += ".next"
    current = _call(tmp_path, "ml_train_rank_candidates", ranking_request, mode)
    assert current["result_status"] == "ok", current
    request = {
        "snapshot": current["result"]["snapshot"],
        "snapshot_sha256": current["result"]["snapshot_sha256"],
        "queue_database_path": str(tmp_path / "queue.sqlite3"),
        "campaign_id": "campaign.synthetic",
        "graph_id": "graph.synthetic",
        "engine_family": "vasp",
        "queued_rankings": [
            {
                "task_id": task["spec"]["task_id"],
                "spec_sha256": sha(task["spec"]),
                "snapshot": old["result"]["snapshot"],
                "snapshot_sha256": old["result"]["snapshot_sha256"],
            }
        ],
        "match_policy": {
            "method_profile_ref": "method.ml.queued-identity-check.v1",
            "identity_columns": ["structure_ref", "reaction_ref"],
            "excluded_states": ["pending", "ready", "blocked", "dispatched", "running"],
            "source_refs": ["source.synthetic.policy"],
        },
    }
    return request, ranking_request


def check(project, request, mode="assist"):
    return _call(
        project,
        "ml_train_check_queued_candidates",
        {"request": request, "request_sha256": sha(request)},
        mode,
    )


def _facts(root):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


def test_null_scope_preserves_original_project_only_observation(tmp_path, queued_case):
    request, _ = queued_case
    original = check(tmp_path, request)
    assert original["result_status"] == "ok", original
    null_scope = _call(
        tmp_path,
        "ml_train_check_queued_candidates",
        {"request": request, "request_sha256": sha(request), "artifact_read_root": None},
    )
    assert null_scope["result_status"] == "ok", null_scope
    assert null_scope["result"] == original["result"]
    assert "artifact_read_root" not in original["result"]["observation"]
    assert "artifact_read_root" not in original["result"]["replay_request"]


def test_reproducer_different_round_ids_can_queue_the_same_candidate(tmp_path, queued_case):
    request, ranking = queued_case
    current = {"snapshot": request["snapshot"], "snapshot_sha256": request["snapshot_sha256"]}
    second = _call(
        tmp_path,
        "ml_train_enqueue_candidate",
        _enqueue_arguments(tmp_path, ranking, current),
    )
    assert second["result_status"] == "ok", second
    old_id = request["queued_rankings"][0]["task_id"]
    new_id = second["result"]["task"]["spec"]["task_id"]
    assert old_id != new_id
    records = read_sqlite_queue_tasks(
        database_path=request["queue_database_path"], task_ids=[old_id, new_id]
    )
    assert [r.state.value for r in records] == ["ready", "ready"]
    assert [r.spec.task_payload["candidate_ref"] for r in records] == ["candidate.A"] * 2
    request["queued_rankings"].append(
        {
            "task_id": new_id,
            "spec_sha256": sha(second["result"]["task"]["spec"]),
            **current,
        }
    )
    checked = check(tmp_path, request)
    assert checked["result_status"] == "ok", checked
    assert checked["result"]["observation"]["proposal_matches"][0]["excluding_task_ids"] == [
        old_id,
        new_id,
    ]


@pytest.mark.parametrize("queued_case", ["assist", "reproducible"], indirect=True)
def test_overlap_check_retains_original_unmatched_proposal_without_mutation(tmp_path, queued_case):
    request, _ = queued_case
    mode = request["snapshot"]["request"]["training_preview"]["execution_mode"]
    before = _facts(tmp_path)
    response = check(tmp_path, request, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    assert result["retained_candidate_refs"] == ["candidate.B"]
    assert result["excluded_proposal_ids"] == [
        request["snapshot"]["bridge"]["campaign_task_proposals"][0]["proposal_id"]
    ]
    assert (
        result["retained_proposals"] == request["snapshot"]["bridge"]["campaign_task_proposals"][1:]
    )
    assert result["queue_scope_complete"] is False
    assert result["enqueue_permitted"] is False
    assert result["execution_permitted"] is False
    assert result["queue_mutation_performed"] is False
    observation = result["observation"]
    assert sha(observation) == result["observation_sha256"]
    assert observation["proposal_matches"][0]["identity_values"] == {
        "structure_ref": "structure.A",
        "reaction_ref": "reaction.A",
    }
    assert observation["proposal_matches"][0]["matching_task_ids"] == [
        request["queued_rankings"][0]["task_id"]
    ]
    replayed = _call(tmp_path, "ml_train_check_queued_candidates", result["replay_request"], mode)
    assert replayed["result"]["observation"] == observation
    assert before == _facts(tmp_path)


@pytest.mark.parametrize(
    "state",
    ["pending", "ready", "blocked", "dispatched", "running", "completed", "failed", "cancelled"],
)
def test_normal_progress_and_explicit_state_policy(tmp_path, queued_case, state):
    request, _ = queued_case
    first = check(tmp_path, request)["result"]
    task_id = request["queued_rankings"][0]["task_id"]
    details = {"run_id": "synthetic.run"} if state in {"dispatched", "running"} else {}
    _mutate_task(request["queue_database_path"], task_id, lambda r: _progress(r, state, **details))
    before = _facts(tmp_path)
    returned = _call(tmp_path, "ml_train_check_queued_candidates", first["replay_request"])
    assert returned["result_status"] == "ok", returned
    result = returned["result"]
    excluded = state in request["match_policy"]["excluded_states"]
    assert result["retained_candidate_refs"] == (
        ["candidate.B"] if excluded else ["candidate.A", "candidate.B"]
    )
    assert result["observation"]["proposal_matches"][0]["matching_task_ids"] == [task_id]
    assert result["observation"]["queued_observations"][0]["record"]["state"] == state
    assert result["replay_request"] == first["replay_request"]
    request["match_policy"]["excluded_states"] = [state]
    assert check(tmp_path, request)["result"]["retained_candidate_refs"] == ["candidate.B"]
    assert before == _facts(tmp_path)


def test_multiple_explicit_tasks_read_once_and_all_filtered(tmp_path, queued_case, monkeypatch):
    request, ranking = queued_case
    current = {"snapshot": request["snapshot"], "snapshot_sha256": request["snapshot_sha256"]}
    args = _enqueue_arguments(tmp_path, ranking, current)
    args["proposal_id"] = current["snapshot"]["bridge"]["campaign_task_proposals"][1]["proposal_id"]
    second = _call(tmp_path, "ml_train_enqueue_candidate", args)
    assert second["result_status"] == "ok", second
    task = second["result"]["task"]
    request["queued_rankings"].insert(
        0, {"task_id": task["spec"]["task_id"], "spec_sha256": sha(task["spec"]), **current}
    )
    from servers import ml_queued_candidate_check as module

    calls = []

    def observed(**kw):
        calls.append(kw["task_ids"])
        return read_sqlite_queue_tasks(**kw)

    monkeypatch.setattr(module, "read_sqlite_queue_tasks", observed)
    before = _facts(tmp_path)
    returned = check(tmp_path, request)
    assert returned["result_status"] == "ok", returned
    assert calls == [[h["task_id"] for h in request["queued_rankings"]]]
    assert returned["result"]["retained_proposals"] == []
    assert len(returned["result"]["excluded_proposal_ids"]) == 2
    assert before == _facts(tmp_path)


def _another_ranking(project, *, rename=False, other_structure=False):
    project.mkdir()
    request, predictions, daily = FIXTURE["candidate_case"](project)
    pool = project / "pool.csv"
    text = pool.read_text()
    if rename:
        text = text.replace("candidate.A", "candidate.renamed")
        predictions["predictions"][0]["candidate_ref"] = "candidate.renamed"
    if other_structure:
        text = text.replace("structure.A", "structure.different")
    pool.write_text(text)
    request["candidate_pool_ref"] = predictions["candidate_pool_ref"] = "pool.another"
    request["pool_artifact"] = FIXTURE["HELPERS"]["_artifact"](
        pool, "pool.another.csv", "input", "run.pool.another"
    )
    predictions["pool_artifact_ref"] = request["pool_artifact"]["artifact_id"]
    predictions["pool_sha256"] = request["pool_artifact"]["sha256"]
    import csv

    for row, predicted in zip(
        csv.DictReader(text.splitlines()), predictions["predictions"], strict=True
    ):
        predicted["candidate_row_sha256"] = sha(row)
    FIXTURE["rewrite_candidates"](request, predictions, project)
    ranking, evaluation = FIXTURE["ranking_request"](request, daily)
    ranking.pop("training_preview")
    ranking["candidate_pool_ref"] = "pool.another"
    result = _call(
        project, "ml_train_rank_candidates", {"request": ranking, "evaluation_request": evaluation}
    )
    assert result["result_status"] == "ok", result
    return result["result"]


@pytest.mark.parametrize("rename,other_structure", [(True, False), (False, True)])
def test_match_uses_complete_identity_not_candidate_or_pool_reference(
    tmp_path, queued_case, rename, other_structure
):
    request, _ = queued_case
    current = _another_ranking(tmp_path / "next", rename=rename, other_structure=other_structure)
    request["snapshot"] = current["snapshot"]
    request["snapshot_sha256"] = current["snapshot_sha256"]
    returned = check(tmp_path, request)
    assert returned["result_status"] == "ok", returned
    assert returned["result"]["retained_candidate_refs"] == (
        ["candidate.B"] if rename else ["candidate.A", "candidate.B"]
    )


@pytest.mark.parametrize(
    "change",
    [
        "request_hash",
        "snapshot_hash",
        "history_hash",
        "spec_hash",
        "scope",
        "engine",
        "missing_task",
        "duplicate_task",
        "partial_columns",
        "duplicate_columns",
        "empty_states",
        "unknown_state",
        "extra_policy",
        "empty_history",
        "oversize_history",
        "untrimmed",
        "caller_preview",
        "source",
    ],
)
def test_invalid_commitments_sources_and_policy_fail_without_mutation(
    tmp_path, queued_case, change
):
    request, _ = queued_case
    if change == "request_hash":
        arguments = {"request": request, "request_sha256": "0" * 64}
    elif change == "snapshot_hash":
        request["snapshot_sha256"] = "0" * 64
    elif change == "history_hash":
        request["queued_rankings"][0]["snapshot_sha256"] = "0" * 64
    elif change == "spec_hash":
        request["queued_rankings"][0]["spec_sha256"] = "0" * 64
    elif change in {"scope", "engine"}:
        request["graph_id" if change == "scope" else "engine_family"] = (
            "other" if change == "scope" else "gaussian"
        )
    elif change == "missing_task":
        request["queued_rankings"][0]["task_id"] = "missing"
    elif change in {"duplicate_task", "oversize_history"}:
        request["queued_rankings"] *= 2 if change == "duplicate_task" else 65
    elif change == "partial_columns":
        request["match_policy"]["identity_columns"] = ["reaction_ref"]
    elif change == "duplicate_columns":
        request["match_policy"]["identity_columns"] *= 2
    elif change == "empty_states":
        request["match_policy"]["excluded_states"] = []
    elif change == "unknown_state":
        request["match_policy"]["excluded_states"] = ["succeeded"]
    elif change == "extra_policy":
        request["match_policy"]["skip_validation"] = True
    elif change == "empty_history":
        request["queued_rankings"] = []
    elif change == "untrimmed":
        request["match_policy"]["source_refs"] = [" bad "]
    elif change == "caller_preview":
        request["snapshot"]["request"]["candidate_predictions"] = None
        request["snapshot_sha256"] = sha(request["snapshot"])
    elif change == "source":
        pool = tmp_path / "pool.csv"
        pool.write_text(pool.read_text().replace("structure.A", "tampered.A"))
    before = _facts(tmp_path)
    if change == "request_hash":
        returned = _call(tmp_path, "ml_train_check_queued_candidates", arguments)
    else:
        returned = check(tmp_path, request)
    assert returned["result_status"] in {"blocked", "failed"}, returned
    assert before == _facts(tmp_path)


@pytest.mark.parametrize(
    "kind", ["missing_database", "bad_database", "bad_record_hash", "rehashed_spec"]
)
def test_missing_corrupt_or_rehashed_queue_never_repaired(tmp_path, queued_case, kind):
    request, _ = queued_case
    database = request["queue_database_path"]
    if kind == "missing_database":
        request["queue_database_path"] = str(tmp_path / "absent.db")
    elif kind == "bad_database":
        path = tmp_path / "foreign.db"
        path.write_text("preserve")
        request["queue_database_path"] = str(path)
    elif kind == "bad_record_hash":
        with sqlite3.connect(database) as conn:
            conn.execute("UPDATE queue_tasks SET record_sha256=?", ("0" * 64,))
    else:
        task_id = request["queued_rankings"][0]["task_id"]
        _mutate_task(
            database, task_id, lambda r: r["spec"]["task_payload"].update(selection_score=999)
        )
        record = read_sqlite_queue_tasks(database_path=database, task_ids=[task_id])[0]
        request["queued_rankings"][0]["spec_sha256"] = sha(record.spec.model_dump(mode="json"))
    before = _facts(tmp_path)
    returned = check(tmp_path, request)
    assert returned["result_status"] == "blocked", returned
    assert before == _facts(tmp_path)


@pytest.mark.parametrize(
    "which", ["current_pool", "history_pool", "history_training", "queue", "wal", "project"]
)
def test_all_paths_admitted_before_any_restore_or_queue_read(
    tmp_path, queued_case, monkeypatch, which
):
    request, _ = queued_case
    load_chem_mcp_server()
    from servers import ml_queued_candidate_check as module

    def forbidden(*args, **kwargs):
        pytest.fail("read before all path admission")

    monkeypatch.setattr(module, "_restore", forbidden)
    monkeypatch.setattr(module, "read_sqlite_queue_tasks", forbidden)
    if which in {"current_pool", "history_pool", "history_training"}:
        item = request if which == "current_pool" else request["queued_rankings"][0]
        raw = item["snapshot"]["request"]
        if which == "history_training":
            raw["training_preview"]["prediction_evaluation"]["request"]["model_artifact"]["uri"] = (
                str(tmp_path.parent / "outside.bin")
            )
        else:
            raw["candidate_predictions"]["request"]["pool_artifact"]["uri"] = str(
                tmp_path.parent / "outside.csv"
            )
        item["snapshot_sha256"] = sha(item["snapshot"])
    elif which == "queue":
        request["queue_database_path"] = str(tmp_path.parent / "outside.db")
    elif which == "wal":
        from pathlib import Path

        Path(request["queue_database_path"] + "-wal").symlink_to(tmp_path / "pool.csv")
    else:
        linked = tmp_path.parent / (tmp_path.name + "-linked")
        linked.symlink_to(tmp_path, target_is_directory=True)
        returned = check(linked, request)
        assert returned["result_status"] == "blocked", returned
        return
    before = _facts(tmp_path)
    returned = check(tmp_path, request)
    assert returned["result_status"] == "blocked", returned
    assert before == _facts(tmp_path)


def test_controlled_mode_stops_before_schema_or_reads(monkeypatch):
    load_chem_mcp_server()
    from chem_compute_core.execution_mode import ExecutionMode, execution_mode_scope
    from servers import ml_queued_candidate_check as module

    monkeypatch.setattr(module, "_schema", lambda: pytest.fail("controlled schema"))
    with execution_mode_scope(ExecutionMode.CONTROLLED):
        result = module.ml_train_check_queued_candidates({})
    assert result["status"] == "BLOCK"
    assert result["queue_read_attempted"] is False


def test_new_source_stdio_discovers_and_restores_the_pinned_check(tmp_path, queued_case):
    request, _ = queued_case
    expected = check(tmp_path, request)
    assert expected["result_status"] == "ok", expected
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
        tool = next(t for t in listing["tools"] if t["name"] == "ml_train_check_queued_candidates")
        assert tool["annotations"]["readOnlyHint"] is True
        replay = json.loads(json.dumps(expected["result"]["replay_request"]))
        result = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": tool["name"],
                "execution_mode": "assist",
                "arguments": replay,
            },
            3,
        )
        assert result["result_status"] == "ok", result
        assert result["result"] == expected["result"]
    finally:
        process.terminate()
        process.wait(timeout=10)
