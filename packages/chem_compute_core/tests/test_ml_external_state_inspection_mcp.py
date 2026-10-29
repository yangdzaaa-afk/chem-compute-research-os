"""Observe externally sourced state groups with original read-only recovery."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _files
from test_ml_external_state_admission_mcp import _enqueue, _source_path
from test_ml_external_state_admission_mcp import external_state_case as external_state_case
from test_ml_external_vasp_preparation_mcp import (
    external_preparation_case as external_preparation_case,
)
from test_ml_state_admission_mcp import state_admission as state_admission
from test_ml_state_inspection_mcp import TOOL, _progress
from test_ml_state_inspection_mcp import inspection_case as inspection_case
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case


@pytest.fixture
def external_inspection_case(external_state_case):
    case = external_state_case
    admitted = _enqueue(case)
    assert admitted["result_status"] == "ok", admitted
    case.admitted = admitted["result"]
    case.inspection = _inspection_request(case.admitted["replay_request"])
    return case


def _inspection_request(replay):
    admission = {k: v for k, v in replay.items() if k != "project_root"}
    return {"admission_request": admission, "admission_request_sha256": sha(admission)}


def _inspect(case, arguments=None):
    return _call(
        case.worker.project_root,
        TOOL,
        case.inspection if arguments is None else arguments,
        case.mode,
    )


@pytest.mark.parametrize(
    "external_preparation_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_group_inspection_recovers_current_progress(external_inspection_case, monkeypatch):
    case = external_inspection_case
    from servers import ml_state_admission, ml_state_inspection, ml_vasp_preparation

    def forbidden(*a, **kw):
        pytest.fail("write, model, re-admission or execution during inspection")

    monkeypatch.setattr("chem_compute_core.SqliteQueueConsumer.__init__", forbidden)
    monkeypatch.setattr(type(case.store), "write", forbidden)
    monkeypatch.setattr(ml_state_admission, "ml_train_enqueue_vasp_states", forbidden)
    monkeypatch.setattr(ml_vasp_preparation, "ml_train_plan_vasp_states", forbidden)
    monkeypatch.setattr(sys.modules["chem_mcp_shared"], "run_process", forbidden)
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    read = ml_state_inspection.read_sqlite_queue_tasks
    reads = []

    def observed(**kw):
        reads.append(kw["task_ids"])
        return read(**kw)

    monkeypatch.setattr(ml_state_inspection, "read_sqlite_queue_tasks", observed)
    before = _files(case.root.parent)
    first = _inspect(case)
    assert first["result_status"] == "ok", first
    content = first["result"]
    assert content["artifact_read_root"] == str(case.root)
    assert content["operation_id"] == case.admitted["operation_id"]
    assert content["queue_records_verified"] and content["candidate_inputs_revalidated"]
    assert [o["record"] for o in content["task_observations"]] == case.admitted["tasks"]
    assert reads == [[t["spec"]["task_id"] for t in case.admitted["tasks"]]]
    assert _inspect(case, content["replay_request"])["result"] == content
    assert before == _files(case.root.parent)
    database = case.preparation["queue_database_path"]
    _mutate_task(database, case.preparation["task_id"], lambda r: _progress(r, "completed"))
    _mutate_task(
        database,
        case.admitted["tasks"][0]["spec"]["task_id"],
        lambda r: _progress(r, "running", run_id="synthetic.external.run"),
    )
    _mutate_task(
        database,
        case.admitted["tasks"][1]["spec"]["task_id"],
        lambda r: _progress(
            r, "completed", run_id="synthetic.done", produced_evidence_refs=["synthetic.output"]
        ),
    )
    before = _files(case.root.parent)
    progress = _inspect(case, content["replay_request"])
    assert progress["result_status"] == "ok", progress
    value = progress["result"]
    assert value["operation_id"] == content["operation_id"]
    assert value["inspection_id"] != content["inspection_id"]
    assert value["queue_observation_sha256"] != content["queue_observation_sha256"]
    assert [o["next_action"] for o in value["task_observations"]] == [
        "monitor_declared_run",
        "collect_and_review_outputs",
    ]
    assert not value["runner_dispatch_permitted"] and not value["execution_permitted"]
    assert not value["scientific_qualification_verified"]
    assert calls == (case.fake.calls, case.fake.predict_calls)
    assert before == _files(case.root.parent)


def test_shared_recovery_and_later_callers_do_not_opt_in(external_inspection_case, monkeypatch):
    case = external_inspection_case
    from servers import (
        ml_state_admission,
        ml_state_collection,
        ml_state_inspection,
        ml_state_publication,
    )

    def supports(schema):
        return (
            "artifact_read_root"
            in schema["properties"]["plan_request"]["properties"]["preparation_request"][
                "properties"
            ]
        )

    assert not supports(ml_state_admission._schema())
    assert not supports(ml_state_publication.admission_schema())
    assert not supports(ml_state_collection.admission_schema())
    assert supports(ml_state_inspection._schema()["properties"]["admission_request"])
    request = {"project_root": str(case.worker.project_root), **case.preparation}
    plan = case.state_admission["plan_request"]["expected_plan"]
    monkeypatch.setattr(
        ml_state_collection,
        "render_daily_vasp_input_bundle",
        lambda *a: pytest.fail("default recovery admitted external scope"),
    )
    with pytest.raises(ValueError, match="explicit caller opt-in"):
        ml_state_collection._revalidate_inputs(case.worker.project_root, request, plan, None)


def test_project_null_scope_preserves_original_inspection(tmp_path, inspection_case):
    request, _ = inspection_case
    first = _call(tmp_path, TOOL, request)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(request)
    raw["admission_request"]["plan_request"]["preparation_request"]["artifact_read_root"] = None
    raw["admission_request_sha256"] = sha(raw["admission_request"])
    replay = _call(tmp_path, TOOL, raw)
    assert replay["result_status"] == "ok", replay
    assert replay["result"] == first["result"]


def test_normalized_scope_and_changed_scope_keep_original_commitment(
    external_inspection_case, monkeypatch
):
    case = external_inspection_case
    first = _inspect(case)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(case.inspection)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    request["artifact_read_root"] += "/."
    raw["admission_request_sha256"] = sha(raw["admission_request"])
    assert _inspect(case, raw)["result"] == first["result"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    request["artifact_read_root"] = str(case.root.parent)
    raw["admission_request_sha256"] = sha(raw["admission_request"])
    from servers import ml_state_inspection

    monkeypatch.setattr(
        ml_state_inspection,
        "read_sqlite_queue_tasks",
        lambda **kw: pytest.fail("queue read with changed preparation binding"),
    )
    before = _files(case.root.parent)
    rejected = _inspect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_read_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["missing", "null", "relative", "parent", "symlink", "other", "file", "source-tree"]
)
def test_invalid_scope_precedes_domain_and_queue_reads(external_inspection_case, monkeypatch, kind):
    case = external_inspection_case
    raw = copy.deepcopy(case.inspection)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    if kind == "missing":
        request.pop("artifact_read_root")
    elif kind == "null":
        request["artifact_read_root"] = None
    elif kind == "relative":
        request["artifact_read_root"] = "relative"
    elif kind == "parent":
        request["artifact_read_root"] += "/../" + case.root.name
    elif kind == "source-tree":
        request["artifact_read_root"] = str(Path(__file__).resolve().parents[3])
    else:
        other = case.root / "other"
        if kind == "symlink":
            other.symlink_to(case.root, target_is_directory=True)
        elif kind == "file":
            other.write_bytes(b"fixture")
        else:
            other.mkdir()
        request["artifact_read_root"] = str(other)
    raw["admission_request_sha256"] = sha(raw["admission_request"])
    _forbid_domain_queue(monkeypatch)
    before = _files(case.root.parent)
    rejected = _inspect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_read_attempted"]
    assert before == _files(case.root.parent)


def _forbid_domain_queue(monkeypatch):
    from servers import ml_state_inspection, ml_train

    def fail(*a, **kw):
        pytest.fail("domain/queue read before path admission")

    monkeypatch.setattr(ml_state_inspection.MlCandidateStatePlan, "model_validate_json", fail)
    monkeypatch.setattr(ml_train.MlRankingSnapshot, "model_validate_json", fail)
    monkeypatch.setattr(ml_state_inspection, "read_sqlite_queue_tasks", fail)


@pytest.mark.parametrize("kind", ["source", "pool", "queue", "sidecar", "model", "prediction"])
def test_scope_does_not_expand_project_sources_or_artifact_paths(
    external_inspection_case, monkeypatch, kind
):
    case = external_inspection_case
    raw = copy.deepcopy(case.inspection)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    candidate = request["snapshot"]["request"]["candidate_predictions"]["request"]
    if kind == "queue":
        request["queue_database_path"] = str(case.root / "outside.sqlite")
    elif kind == "sidecar":
        Path(request["queue_database_path"] + "-wal").symlink_to(case.root / "outside-wal")
    elif kind == "source":
        request["snapshot"]["request"]["training_preview"]["prediction_evaluation"]["request"][
            "dataset_snapshot"
        ]["source_hashes"][0]["source_path"] = str(case.root / "outside.csv")
    elif kind == "pool":
        candidate["pool_artifact"]["uri"] = str(case.root / "outside.csv")
    elif kind == "model":
        candidate["evaluation_receipt"]["request"]["model_artifact"]["uri"] = str(
            case.root.parent / "outside.bin"
        )
    else:
        candidate["prediction_artifact"]["uri"] = str(case.root.parent / "outside.json")
    request["snapshot_sha256"] = sha(request["snapshot"])
    raw["admission_request_sha256"] = sha(raw["admission_request"])
    _forbid_domain_queue(monkeypatch)
    before = _files(case.root.parent)
    rejected = _inspect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_read_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["model", "validation", "candidate", "source", "pool", "environment"]
)
def test_replay_rechecks_external_content_and_environment(
    external_inspection_case, monkeypatch, kind
):
    case = external_inspection_case
    first = _inspect(case)
    assert first["result_status"] == "ok", first
    if kind == "environment":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
    else:
        _source_path(case, kind).write_bytes(b"synthetic replay drift")
    from servers import ml_state_inspection

    monkeypatch.setattr(
        ml_state_inspection,
        "read_sqlite_queue_tasks",
        lambda **kw: pytest.fail("queue read after source drift"),
    )
    before = _files(case.root.parent)
    rejected = _inspect(case, first["result"]["replay_request"])
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_read_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("kind", ["geometry", "role", "queue-spec"])
def test_external_scope_preserves_original_structure_and_task_binding(
    external_inspection_case, kind
):
    case = external_inspection_case
    raw = copy.deepcopy(case.inspection)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    render = next(iter(request["structure_requests"].values()))
    if kind == "geometry":
        render["coordinate_set"]["coordinates"][0][0] = 0.2
    elif kind == "role":
        render["canonical_structure"]["canonical_object_id"] = "wrong.identity"
    else:
        _mutate_task(
            case.preparation["queue_database_path"],
            case.admitted["tasks"][0]["spec"]["task_id"],
            lambda r: r["spec"]["task_payload"].update(candidate_ref="forged.candidate"),
        )
    raw["admission_request_sha256"] = sha(raw["admission_request"])
    before = _files(case.root.parent)
    rejected = _inspect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert before == _files(case.root.parent)


def test_new_source_process_restores_external_inspection_without_models_or_writes(
    external_inspection_case,
):
    case = external_inspection_case
    _mutate_task(
        case.preparation["queue_database_path"],
        case.admitted["tasks"][0]["spec"]["task_id"],
        lambda r: _progress(r, "running", run_id="synthetic.process.run"),
    )
    first = _inspect(case)
    assert first["result_status"] == "ok", first
    saved = case.worker.project_root / "external-inspection-replay.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.worker.project_root / "external-inspection-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_core import SqliteQueueConsumer
SqliteQueueConsumer.__init__=lambda *a,**kw: (_ for _ in ()).throw(AssertionError("mutable queue"))
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact write"))
from test_project_mcp_router import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_admission,ml_vasp_preparation
def fail(*a,**kw): raise AssertionError("re-admission/plan/runner")
ml_state_admission.ml_train_enqueue_vasp_states=fail
ml_vasp_preparation.ml_train_plan_vasp_states=fail
import chem_mcp_shared
chem_mcp_shared.run_process=fail
old=json.loads(Path(sys.argv[1]).read_bytes())
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_inspect_vasp_states","execution_mode":"assist","arguments":old["replay_request"]})
assert response["result_status"]=="ok",response
assert response["result"]==old
print(json.dumps(response["result"]))
""")
    before = _files(case.root.parent)
    p = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout) == first["result"]
    assert before == _files(case.root.parent)
