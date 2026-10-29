"""External synthetic rankings retain the original advisory history checks."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.local_engine_files import local_reference_path
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _admit, _files
from test_ml_external_queue_mcp import admission_case as make_admission_case
from test_ml_queued_candidate_check_mcp import _another_ranking
from test_ml_state_inspection_mcp import _progress
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import read_sqlite_queue_tasks


def test_history_scope_is_opt_in_without_expanding_other_contracts():
    load_chem_mcp_server()
    from servers import ml_train

    tools = {tool.name: tool for tool in ml_train.tools()}
    tool = tools["ml_train_check_queued_candidates"]
    assert "artifact_read_root" in tool.input_schema["properties"]
    assert "artifact_read_root" not in tool.input_schema["required"]
    assert tool.annotations["readOnlyHint"] is True
    assert "artifact_read_root" not in ml_train._ranking_schema(restore=True)["properties"]
    assert (
        "artifact_read_root"
        not in tools["ml_train_prepare_vasp_candidate"].input_schema["properties"]
    )


@pytest.fixture
def history_case(tmp_path, monkeypatch, request):
    case = make_admission_case.__wrapped__(
        tmp_path,
        monkeypatch,
        SimpleNamespace(param=getattr(request, "param", ("assist", "plain"))),
    )
    admitted = _admit(case)
    assert admitted["result_status"] == "ok", admitted
    case.task = admitted["result"]["task"]
    next_ranking = copy.deepcopy(case.admission["ranking_request"])
    next_ranking["request"]["request_id"] += ".next"
    current = _call(case.worker.project_root, "ml_train_rank_candidates", next_ranking, case.mode)
    assert current["result_status"] == "ok", current
    case.check = {
        "snapshot": current["result"]["snapshot"],
        "snapshot_sha256": current["result"]["snapshot_sha256"],
        "queue_database_path": case.admission["queue_database_path"],
        "campaign_id": case.admission["campaign_id"],
        "graph_id": case.admission["graph_id"],
        "engine_family": case.admission["engine_family"],
        "queued_rankings": [
            {
                "task_id": case.task["spec"]["task_id"],
                "spec_sha256": sha(case.task["spec"]),
                "snapshot": case.ranked["snapshot"],
                "snapshot_sha256": case.ranked["snapshot_sha256"],
            }
        ],
        "match_policy": {
            "method_profile_ref": "method.ml.queued-identity-check.v1",
            "identity_columns": current["result"]["snapshot"]["request"]["candidate_predictions"][
                "request"
            ]["identity_columns"],
            "excluded_states": ["pending", "ready", "blocked", "dispatched", "running"],
            "source_refs": ["source.synthetic.external.policy"],
        },
    }
    return case


def _arguments(case, scope=True, request=None):
    request = case.check if request is None else request
    arguments = {"request": request, "request_sha256": sha(request)}
    if scope:
        arguments["artifact_read_root"] = str(case.root)
    return arguments


def _invoke(case, arguments):
    return _call(case.worker.project_root, "ml_train_check_queued_candidates", arguments, case.mode)


def _check(case, scope=True, request=None):
    return _invoke(case, _arguments(case, scope, request))


@pytest.mark.parametrize(
    "history_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_rankings_reach_original_history_check_readonly(history_case, monkeypatch):
    case = history_case
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    before = _files(case.root.parent)
    monkeypatch.setattr(type(case.store), "write", lambda *a: pytest.fail("artifact write"))
    response = _check(case)
    assert response["result_status"] == "ok", response
    result = response["result"]
    proposals = case.check["snapshot"]["bridge"]["campaign_task_proposals"]
    assert result["excluded_proposal_ids"] == [proposals[0]["proposal_id"]]
    assert result["retained_proposals"] == proposals[1:]
    assert result["observation"]["queued_observations"][0]["record"] == case.task
    assert result["artifact_read_root"] == str(case.root)
    assert result["observation"]["artifact_read_root"] == str(case.root)
    assert result["observation_sha256"] == sha(result["observation"])
    assert result["replay_request"]["artifact_read_root"] == str(case.root)
    assert result["queue_records_verified"] is True
    assert result["queue_mutation_performed"] is False
    assert result["enqueue_permitted"] is False
    assert result["execution_permitted"] is False
    assert calls == (case.fake.calls, case.fake.predict_calls)
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind",
    ["missing", "null", "relative", "parent", "symlink", "outside", "other", "file", "source-tree"],
)
def test_invalid_scope_blocks_before_ranking_restore_or_queue_read(history_case, monkeypatch, kind):
    case = history_case
    from servers import ml_queued_candidate_check as module

    arguments = _arguments(case)
    if kind == "missing":
        arguments.pop("artifact_read_root")
    elif kind == "null":
        arguments["artifact_read_root"] = None
    elif kind == "relative":
        arguments["artifact_read_root"] = "relative"
    elif kind == "parent":
        arguments["artifact_read_root"] += "/../" + case.root.name
    elif kind == "source-tree":
        arguments["artifact_read_root"] = str(Path(__file__).resolve().parents[3])
    else:
        target = case.root.parent / "outside" if kind == "outside" else case.root / "other"
        if kind == "file":
            target.write_text("fixture")
        elif kind == "symlink":
            target.symlink_to(case.root, target_is_directory=True)
        else:
            target.mkdir()
        arguments["artifact_read_root"] = str(target)

    def forbidden(*args, **kwargs):
        pytest.fail("read before complete scope admission")

    monkeypatch.setattr(module, "_restore", forbidden)
    monkeypatch.setattr(module, "read_sqlite_queue_tasks", forbidden)
    before = _files(case.root.parent)
    response = _invoke(case, arguments)
    assert response["result_status"] == "blocked", response
    assert response["result"]["queue_read_attempted"] is False
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("item", ["current", "history"])
@pytest.mark.parametrize("kind", ["source", "pool", "artifact"])
def test_every_ranking_path_is_admitted_before_any_content_restore(
    history_case, monkeypatch, item, kind
):
    case = history_case
    from servers import ml_queued_candidate_check as module

    arguments = copy.deepcopy(_arguments(case))
    request = arguments["request"]
    entry = request if item == "current" else request["queued_rankings"][0]
    raw = entry["snapshot"]["request"]["candidate_predictions"]["request"]
    if kind == "source":
        source = raw["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0]
        source["source_path"] = str(case.root / "outside-source.csv")
    else:
        raw["pool_artifact" if kind == "pool" else "prediction_artifact"]["uri"] = str(
            case.root / "outside-pool.csv" if kind == "pool" else case.root.parent / "outside.json"
        )
    entry["snapshot_sha256"] = sha(entry["snapshot"])
    arguments["request_sha256"] = sha(request)

    def forbidden(*args, **kwargs):
        pytest.fail("restored content before all path admission")

    monkeypatch.setattr(module, "_restore", forbidden)
    monkeypatch.setattr(module, "read_sqlite_queue_tasks", forbidden)
    before = _files(case.root.parent)
    response = _invoke(case, arguments)
    assert response["result_status"] == "blocked", response
    assert response["result"]["queue_read_attempted"] is False
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("kind", ["model", "validation", "candidate", "pool", "scope-drift"])
def test_restoration_rechecks_content_and_scope_before_queue_read(history_case, monkeypatch, kind):
    case = history_case
    from servers import ml_queued_candidate_check as module

    if kind == "scope-drift":
        original = module._restore

        def restore(*args, **kwargs):
            monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
            return original(*args, **kwargs)

        monkeypatch.setattr(module, "_restore", restore)
    else:
        raw = case.check["snapshot"]["request"]["candidate_predictions"]["request"]
        artifact = (
            raw["pool_artifact" if kind == "pool" else "prediction_artifact"]
            if kind in {"candidate", "pool"}
            else raw["evaluation_receipt"]["request"][
                "model_artifact" if kind == "model" else "prediction_artifact"
            ]
        )
        local_reference_path(artifact["uri"]).write_bytes(b"synthetic content drift")
    monkeypatch.setattr(
        module, "read_sqlite_queue_tasks", lambda **kw: pytest.fail("queue read before validation")
    )
    before = _files(case.root.parent)
    response = _check(case)
    assert response["result_status"] == "blocked", response
    assert response["result"]["queue_read_attempted"] is False
    assert before == _files(case.root.parent)


def test_normalized_scope_binds_observation_and_replay_without_changing_request_hash(
    history_case, monkeypatch
):
    case = history_case
    first = _check(case)
    assert first["result_status"] == "ok", first
    arguments = _arguments(case)
    arguments["artifact_read_root"] += "/."
    equivalent = _invoke(case, arguments)
    assert equivalent["result"] == first["result"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    arguments["artifact_read_root"] = str(case.root.parent)
    wider = _invoke(case, arguments)
    assert wider["result_status"] == "ok", wider
    assert wider["result"]["observation"]["request_sha256"] == sha(case.check)
    assert wider["result"]["observation_sha256"] != first["result"]["observation_sha256"]
    assert wider["result"]["retained_proposals"] == first["result"]["retained_proposals"]
    assert wider["result"]["replay_request"]["artifact_read_root"] == str(case.root.parent)


def test_explicit_replay_observes_original_task_progress_without_mutating_queue(history_case):
    case = history_case
    first = _check(case)
    assert first["result_status"] == "ok", first
    _mutate_task(
        case.check["queue_database_path"],
        case.task["spec"]["task_id"],
        lambda record: _progress(record, "completed", produced_evidence_refs=["fixture.output"]),
    )
    before = _files(case.root.parent)
    response = _invoke(case, first["result"]["replay_request"])
    assert response["result_status"] == "ok", response
    assert response["result"]["excluded_proposal_ids"] == []
    assert (
        response["result"]["retained_proposals"]
        == case.check["snapshot"]["bridge"]["campaign_task_proposals"]
    )
    assert response["result"]["observation_sha256"] != first["result"]["observation_sha256"]
    assert before == _files(case.root.parent)


def test_mixed_project_current_ranking_and_external_history_share_original_check(history_case):
    case = history_case
    local = _another_ranking(case.worker.project_root / "project-only")
    request = copy.deepcopy(case.check)
    request.update(snapshot=local["snapshot"], snapshot_sha256=local["snapshot_sha256"])
    before = _files(case.root.parent)
    response = _check(case, request=request)
    assert response["result_status"] == "ok", response
    assert response["result"]["queue_records_verified"] is True
    assert response["result"]["observation"]["queued_observations"][0]["record"] == case.task
    assert before == _files(case.root.parent)


def test_rehashed_historical_task_drift_is_rejected_with_external_scope(history_case):
    case = history_case
    task_id = case.task["spec"]["task_id"]
    _mutate_task(
        case.check["queue_database_path"],
        task_id,
        lambda record: record["spec"]["task_payload"].update(selection_score=999),
    )
    record = read_sqlite_queue_tasks(
        database_path=case.check["queue_database_path"], task_ids=[task_id]
    )[0]
    case.check["queued_rankings"][0]["spec_sha256"] = sha(record.spec.model_dump(mode="json"))
    before = _files(case.root.parent)
    response = _check(case)
    assert response["result_status"] == "blocked", response
    assert response["result"]["queue_read_attempted"] is True
    assert "differs from revalidated original ranking" in response["result"]["message"]
    assert before == _files(case.root.parent)


def test_new_source_process_replays_external_history_without_models_or_writes(history_case):
    case = history_case
    first = _check(case)
    assert first["result_status"] == "ok", first
    saved = case.worker.project_root / "history-replay.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.worker.project_root / "history-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}:
            raise AssertionError("model import on history replay")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact write"))
from chem_compute_core import SqliteQueueConsumer
SqliteQueueConsumer.__init__=lambda *a,**kw: (_ for _ in ()).throw(AssertionError("mutable queue"))
from test_project_mcp_router import load_chem_mcp_server
old=json.loads(Path(sys.argv[1]).read_bytes())
arguments=old["replay_request"]
server=load_chem_mcp_server()
def call(payload):
    return server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_check_queued_candidates","execution_mode":"assist","arguments":payload})
missing=dict(arguments)
missing.pop("artifact_read_root")
assert call(missing)["result_status"]=="blocked"
new=call(arguments)
assert new["result_status"]=="ok",new
assert new["result"]==old
print(json.dumps(new["result"]))
""")
    before = _files(case.root.parent)
    result = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == first["result"]
    assert before == _files(case.root.parent)
