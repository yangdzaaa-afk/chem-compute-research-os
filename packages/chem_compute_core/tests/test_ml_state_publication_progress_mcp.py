"""Committed input publication survives other tasks' progress without replanning."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _files
from test_ml_external_state_admission_mcp import _source_path
from test_ml_external_state_publication_mcp import TOOL, _publish
from test_ml_external_state_publication_mcp import (
    external_publication_case as external_publication_case,
)
from test_ml_external_vasp_preparation_mcp import (
    external_preparation_case as external_preparation_case,
)
from test_ml_state_collection_mcp import _completed_collection, _review
from test_ml_state_publication_mcp import _queue, _records
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

from chem_compute_vasp import modeling


def _progress(arguments, target="parent", state="running"):
    plan = arguments["admission_request"]["plan_request"]
    task_id = (
        plan["preparation_request"]["task_id"]
        if target == "parent"
        else arguments["task_id"]
        if target == "selected"
        else next(
            s["task_id"]
            for s in plan["expected_plan"]["task_specs"]
            if s["task_id"] != arguments["task_id"]
        )
    )

    def mutation(row):
        timestamp = row["spec"]["enqueued_at"]
        row.update(
            state=state,
            run_id="synthetic.progress." + target,
            dispatched_at=timestamp,
            started_at=timestamp,
            state_updated_at=timestamp,
            runner_state="completed" if state == "completed" else "running",
        )
        if state == "completed":
            row.update(completed_at=timestamp, produced_evidence_refs=["synthetic.progress"])

    _mutate_task(_queue(arguments), task_id, mutation)


def _forbid_replanning(monkeypatch):
    from servers import ml_state_admission, ml_state_publication, ml_vasp_preparation

    def fail(*a, **kw):
        pytest.fail("publication replayed planning, admission, mutable queue or runner")

    monkeypatch.setattr(ml_vasp_preparation, "ml_train_plan_vasp_states", fail)
    if hasattr(ml_state_publication, "ml_train_plan_vasp_states"):
        monkeypatch.setattr(ml_state_publication, "ml_train_plan_vasp_states", fail)
    monkeypatch.setattr(ml_state_admission, "ml_train_enqueue_vasp_states", fail)
    monkeypatch.setattr("chem_compute_core.SqliteQueueConsumer.__init__", fail)
    monkeypatch.setattr(sys.modules["chem_mcp_shared"], "run_process", fail)


@pytest.mark.parametrize(
    "external_preparation_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_parent_progress_publishes_and_preserves_collection_binding(
    external_publication_case, monkeypatch
):
    case = external_publication_case
    _progress(case.publication)
    records = _records(case.publication)
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    first = _publish(case)
    assert first["result_status"] == "ok", first
    _forbid_replanning(monkeypatch)
    value = first["result"]
    assert value["binding"]["operation_id"] == case.admitted["operation_id"]
    assert value["binding"]["task_spec"] == case.admitted["tasks"][0]["spec"]
    assert value["binding"]["plan_sha256"] == sha(
        case.publication["admission_request"]["plan_request"]["expected_plan"]
    )
    assert value["queue_binding_verified"] and not value["queue_mutation_performed"]
    assert not value["runner_dispatch_permitted"] and not value["execution_permitted"]
    before = _files(Path(case.publication["workdir"]))
    _progress(case.publication, state="completed")
    again = _publish(case, value["replay_request"])
    assert again["result_status"] == "ok", again
    assert again["result"]["binding"] == value["binding"]
    assert again["result"]["replay_request"] == value["replay_request"]
    assert not again["result"]["side_effects_executed"]
    assert records == _records(case.publication)
    assert before == _files(Path(case.publication["workdir"]))
    assert calls == (case.fake.calls, case.fake.predict_calls)
    raw, _ = _completed_collection(case.worker.project_root, case.publication, case.mode)
    collected = _call(
        case.worker.project_root,
        "ml_train_prepare_published_state_collection",
        {**raw, "artifact_read_root": str(case.root)},
        case.mode,
    )
    assert collected["result_status"] == "ok", collected
    receipt = modeling.bind_vasp_collected_energy_state(_review(collected["result"]["source"]))
    assert "ml.state-input-publication." + value["binding_sha256"] in receipt.evidence_refs


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_project_publication_keeps_same_binding_after_parent_progress(
    tmp_path, queued_publication, monkeypatch
):
    mode = queued_publication["admission_request"]["plan_request"]["preparation_request"][
        "snapshot"
    ]["request"]["training_preview"]["execution_mode"]
    first = _call(tmp_path, TOOL, queued_publication, mode)
    assert first["result_status"] == "ok", first
    _progress(queued_publication, state="completed")
    _forbid_replanning(monkeypatch)
    before = _files(tmp_path)
    restored = _call(tmp_path, TOOL, first["result"]["replay_request"], mode)
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["binding"] == first["result"]["binding"]
    assert restored["result"]["replay_request"] == first["result"]["replay_request"]
    assert not restored["result"]["side_effects_executed"] and before == _files(tmp_path)


def _at_boundary(monkeypatch, stage, change):
    from servers import ml_state_publication as module
    from servers import vasp_input_compiler as vasp

    if stage == "before-inputs":
        original = module._observe

        def changed(*args):
            value = original(*args)
            change()
            return value

        monkeypatch.setattr(module, "_observe", changed)
    elif stage == "before-binding":
        original = module.vasp_input_publish_daily

        def changed(*args):
            value = original(*args)
            assert value["status"] == "ok", value
            change()
            return value

        monkeypatch.setattr(module, "vasp_input_publish_daily", changed)
    else:
        original = vasp.publish_new_bytes

        def changed(path, raw):
            value = original(path, raw)
            if path.name == "candidate-state-inputs.json":
                change()
            return value

        monkeypatch.setattr(vasp, "publish_new_bytes", changed)


@pytest.mark.parametrize("target", ["parent", "sibling"])
@pytest.mark.parametrize("stage", ["before-inputs", "before-binding", "before-success"])
def test_other_task_progress_at_write_boundaries_does_not_replan(
    external_publication_case, monkeypatch, target, stage
):
    case = external_publication_case
    _forbid_replanning(monkeypatch)
    _at_boundary(monkeypatch, stage, lambda: _progress(case.publication, target, "completed"))
    result = _publish(case)
    assert result["result_status"] == "ok", result
    assert result["result"]["binding"]["operation_id"] == case.admitted["operation_id"]
    assert len(_files(Path(case.publication["workdir"]))) == 7


@pytest.mark.parametrize(
    "stage,count", [("before-inputs", 0), ("before-binding", 6), ("before-success", 7)]
)
def test_selected_state_progress_blocks_and_preserves_published_prefix(
    external_publication_case, monkeypatch, stage, count
):
    case = external_publication_case
    _progress(case.publication, state="completed")
    with monkeypatch.context() as context:
        _at_boundary(context, stage, lambda: _progress(case.publication, "selected"))
        rejected = _publish(case)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_binding_verified"]
    before = _files(Path(case.publication["workdir"]))
    assert len(before) == count
    again = _publish(case, rejected["result"].get("replay_request", case.publication))
    assert again["result_status"] == "blocked", again
    assert before == _files(Path(case.publication["workdir"]))


@pytest.mark.parametrize("kind", ["model", "prediction"])
@pytest.mark.parametrize(
    "stage,count", [("before-inputs", 0), ("before-binding", 6), ("before-success", 7)]
)
def test_project_sources_revalidated_at_all_write_boundaries(
    tmp_path, queued_publication, monkeypatch, kind, stage, count
):
    request = queued_publication["admission_request"]["plan_request"]["preparation_request"]
    evaluation = request["snapshot"]["request"]["training_preview"]["prediction_evaluation"][
        "request"
    ]
    path = Path(evaluation[kind + "_artifact"]["uri"])
    saved = path.read_bytes()
    _progress(queued_publication, state="completed")
    with monkeypatch.context() as context:
        _at_boundary(context, stage, lambda: path.write_bytes(b"synthetic source drift"))
        rejected = _call(tmp_path, TOOL, queued_publication)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["write_attempted"] == bool(count)
    before = _files(Path(queued_publication["workdir"]))
    assert len(before) == count
    path.write_bytes(saved)
    restored = _call(tmp_path, TOOL, rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert len(_files(Path(queued_publication["workdir"]))) == 7
    assert all(_files(Path(queued_publication["workdir"]))[p] == v for p, v in before.items())


@pytest.mark.parametrize("position", range(7))
@pytest.mark.parametrize("after", [False, True])
def test_partial_files_resume_after_parent_progress_without_rewriting(
    external_publication_case, monkeypatch, position, after
):
    from servers import vasp_input_compiler as vasp

    case = external_publication_case
    original = vasp.publish_new_bytes
    count = 0

    def interrupted(path, raw):
        nonlocal count
        chosen = count == position
        count += 1
        if chosen and not after:
            raise OSError("synthetic interruption before file")
        value = original(path, raw)
        if chosen:
            raise OSError("synthetic interruption after file")
        return value

    with monkeypatch.context() as context:
        context.setattr(vasp, "publish_new_bytes", interrupted)
        first = _publish(case)
    assert first["result_status"] == "blocked", first
    before = _files(Path(case.publication["workdir"]))
    assert len(before) == position + int(after)
    _progress(case.publication, state="completed")
    _forbid_replanning(monkeypatch)
    restored = _publish(case, first["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["binding_sha256"] == first["result"]["binding_sha256"]
    facts = _files(Path(case.publication["workdir"]))
    assert len(facts) == 7 and all(facts[p] == v for p, v in before.items())


@pytest.mark.parametrize(
    "change",
    ["plan", "preparation", "assignments", "budget", "group", "model", "pool", "environment"],
)
def test_historical_commitments_and_sources_still_reject_drift(
    external_publication_case, monkeypatch, change
):
    case = external_publication_case
    raw = copy.deepcopy(case.publication)
    _progress(raw, state="completed")
    plan = raw["admission_request"]["plan_request"]
    if change == "plan":
        plan["expected_plan"]["resource_totals"]["max_cpus"] += 1
        plan["expected_plan_sha256"] = sha(plan["expected_plan"])
    elif change == "preparation":
        plan["preparation_request"]["expected_preparation_sha256"] = "0" * 64
    elif change == "assignments":
        next(iter(plan["state_assignments"].values()))["resource_hints"]["max_cpus"] += 1
    elif change == "budget":
        plan["resource_budget"]["max_cpus"] += 1
    elif change == "group":
        _mutate_task(
            _queue(raw),
            _records(raw)[1]["spec"]["task_id"],
            lambda row: row["spec"]["resource_hints"].update(max_cpus=9),
        )
    elif change in {"model", "pool"}:
        _source_path(case, change).write_bytes(b"synthetic source drift")
    else:
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
    before = _files(case.root.parent)
    rejected = _publish(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("partial", [False, True])
def test_new_source_process_resumes_after_parent_progress_without_replanning(
    external_publication_case, monkeypatch, partial
):
    from servers import vasp_input_compiler as vasp

    case = external_publication_case
    with monkeypatch.context() as context:
        if partial:
            original = vasp.publish_new_bytes

            def interrupted(path, raw):
                if path.name == "KPOINTS":
                    raise OSError("synthetic partial publication")
                return original(path, raw)

            context.setattr(vasp, "publish_new_bytes", interrupted)
        first = _publish(case)
    assert first["result_status"] == ("blocked" if partial else "ok"), first
    _progress(case.publication, state="completed")
    before = _files(Path(case.publication["workdir"]))
    saved = case.worker.project_root / "progress-replay.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.worker.project_root / "progress-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_core import SqliteQueueConsumer
def fail(*a,**kw): raise AssertionError("plan/enqueue/write/runner")
SqliteQueueConsumer.__init__=fail
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=fail
from _mcp_router_helpers import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_admission,ml_state_publication,ml_vasp_preparation
ml_state_admission.ml_train_enqueue_vasp_states=fail
ml_vasp_preparation.ml_train_plan_vasp_states=fail
if hasattr(ml_state_publication,"ml_train_plan_vasp_states"):
    ml_state_publication.ml_train_plan_vasp_states=fail
import chem_mcp_shared
chem_mcp_shared.run_process=fail
old=json.loads(Path(sys.argv[1]).read_bytes())
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_publish_vasp_state","execution_mode":"assist","arguments":old["replay_request"]})
assert response["result_status"]=="ok",response
assert response["result"]["binding_sha256"]==old["binding_sha256"]
print(json.dumps(response["result"]))
""")
    process = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    restored = json.loads(process.stdout)
    assert restored["binding_sha256"] == first["result"]["binding_sha256"]
    if not partial:
        assert restored["binding"] == first["result"]["binding"]
    assert restored["binding"]["task_spec_sha256"] == case.publication["task_spec_sha256"]
    facts = _files(Path(case.publication["workdir"]))
    assert len(facts) == 7 and all(facts[p] == v for p, v in before.items())


def test_unchanged_initial_binding_and_replay_contract(external_publication_case):
    case = external_publication_case
    first = _publish(case)
    assert first["result_status"] == "ok", first
    assert first["result"]["binding"]["admission_request"] == {
        "project_root": str(case.worker.project_root),
        **case.publication["admission_request"],
    }
    _progress(case.publication, "sibling", "completed")
    replay = _publish(case, first["result"]["replay_request"])
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["binding"] == first["result"]["binding"]
    assert replay["result"]["replay_request"] == first["result"]["replay_request"]
