"""Committed state admission survives queue progress without new planning."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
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
from test_ml_state_admission_mcp import _database, _present, _state_ids
from test_ml_state_admission_mcp import state_admission as state_admission
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import SqliteQueueConsumer, read_sqlite_queue_tasks


def _progress(arguments, target="parent", state="running"):
    request = arguments["plan_request"]
    task_id = (
        request["preparation_request"]["task_id"]
        if target == "parent"
        else request["expected_plan"]["task_specs"][0]["task_id"]
    )

    def mutate(row):
        timestamp = row["spec"]["enqueued_at"]
        row.update(
            state=state,
            run_id="synthetic.progress." + target,
            dispatched_at=timestamp,
            started_at=timestamp,
            state_updated_at=timestamp,
            runner_state=state,
        )
        if state == "completed":
            row.update(completed_at=timestamp, produced_evidence_refs=["synthetic.progress"])

    _mutate_task(_database(arguments), task_id, mutate)


def _records(arguments):
    ids = sorted(_present(arguments))
    return read_sqlite_queue_tasks(database_path=_database(arguments), task_ids=ids) if ids else ()


def _forbid_planning(monkeypatch):
    from servers import ml_state_admission

    def fail(*a, **kw):
        pytest.fail("committed recovery replayed initial planning or ran a model/runner")

    monkeypatch.setattr(ml_state_admission, "ml_train_plan_vasp_states", fail)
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
def test_original_intent_recovers_after_parent_progress(external_state_case, monkeypatch):
    case = external_state_case
    first = _enqueue(case)
    assert first["result_status"] == "ok", first
    _progress(case.state_admission)
    protected = {**_files(case.scope), **_files(case.root / "worker-runs")}
    restored = _enqueue(case, first["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["tasks"] == first["result"]["tasks"]
    assert restored["result"]["operation_id"] == first["result"]["operation_id"]
    _forbid_planning(monkeypatch)
    _progress(case.state_admission, state="completed")
    _progress(case.state_admission, "state", "completed")
    before = _records(case.state_admission)
    again = _enqueue(case, restored["result"]["replay_request"])
    assert again["result_status"] == "ok", again
    assert _records(case.state_admission) == before
    assert protected == {**_files(case.scope), **_files(case.root / "worker-runs")}
    assert again["result"]["operation_id"] == first["result"]["operation_id"]


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_project_group_recovers_without_replacing_progress(tmp_path, state_admission, monkeypatch):
    mode = state_admission["plan_request"]["preparation_request"]["snapshot"]["request"][
        "training_preview"
    ]["execution_mode"]
    first = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission, mode)
    assert first["result_status"] == "ok", first
    _progress(state_admission, state="completed")
    _progress(state_admission, "state")
    before = _records(state_admission)
    _forbid_planning(monkeypatch)
    restored = _call(
        tmp_path, "ml_train_enqueue_vasp_states", first["result"]["replay_request"], mode
    )
    assert restored["result_status"] == "ok", restored
    assert _records(state_admission) == before
    assert restored["result"]["operation_id"] == first["result"]["operation_id"]
    assert restored["result"]["replay_request"] == first["result"]["replay_request"]


@pytest.mark.parametrize("state", ["running", "completed"])
def test_no_original_intent_cannot_skip_first_admission(external_state_case, state):
    case = external_state_case
    _progress(case.state_admission, state=state)
    before = _files(case.root.parent)
    rejected = _enqueue(case)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["persistence_attempted"]
    assert not _present(case.state_admission)
    assert _files(case.root.parent) == before


@pytest.mark.parametrize("kind", ["base", "scoped", "explicit-ticket"])
def test_read_only_authorization_context_never_creates_directories(tmp_path, monkeypatch, kind):
    load_chem_mcp_server()
    from servers.authorization import configured_authorization_context

    project = tmp_path / "project"
    project.mkdir()
    root = tmp_path / "evidence"
    root.mkdir()
    request = {"project_root": str(project)}
    if kind == "scoped":
        root = (
            root
            / "projects"
            / hashlib.sha256(os.path.normcase(str(project)).encode()).hexdigest()[:16]
        )
        root.mkdir(parents=True)
    elif kind == "explicit-ticket":
        request["ticket_root"] = str(root / "tickets")
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(root))
    before = sorted(tmp_path.rglob("*"))
    context = configured_authorization_context(request, create_directories=False)
    assert sorted(tmp_path.rglob("*")) == before
    assert not context["ticket_root"].exists()
    created = configured_authorization_context(request)
    assert created == context
    assert created["ticket_root"].is_dir()


@pytest.mark.parametrize(
    "kind", ["missing", "relative", "source-tree", "scope-link", "ticket-link"]
)
def test_read_only_context_keeps_original_root_boundaries(tmp_path, monkeypatch, kind):
    load_chem_mcp_server()
    from servers.authorization import (
        AuthorizationTicketRootPolicyError,
        configured_authorization_context,
    )

    root = tmp_path / "evidence"
    root.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    request = {"project_root": str(project)}
    if kind == "missing":
        root = root / "missing"
    elif kind == "relative":
        root = Path("relative")
    elif kind == "source-tree":
        root = Path(__file__).resolve().parents[3]
    elif kind == "scope-link":
        scope = root / "projects" / hashlib.sha256(str(project).encode()).hexdigest()[:16]
        scope.parent.mkdir()
        scope.symlink_to(project, target_is_directory=True)
    else:
        target = root / "actual-tickets"
        target.mkdir()
        link = root / "tickets"
        link.symlink_to(target, target_is_directory=True)
        request["ticket_root"] = str(link)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(root))
    before = sorted(tmp_path.rglob("*"))
    with pytest.raises(AuthorizationTicketRootPolicyError):
        configured_authorization_context(request, create_directories=False)
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.parametrize(
    "point",
    [
        "intent-after",
        "authority-before",
        "authority-after",
        "first-before",
        "first-after",
        "second-before",
        "second-after",
        "outcome-before",
        "outcome-after",
    ],
)
def test_all_persisted_intent_interruptions_resume_after_progress(
    external_state_case, monkeypatch, point
):
    case = external_state_case
    from servers import ml_state_admission as module

    publish = module._publish
    enqueue = SqliteQueueConsumer.enqueue_task
    count = 0

    def interrupted_publish(root, path, payload):
        name = (
            "intent"
            if path.name == "intent.json"
            else "authority"
            if path.name.endswith(".authorized.json")
            else "outcome"
        )
        if point == name + "-before":
            raise OSError("synthetic before evidence publication")
        publish(root, path, payload)
        if point == name + "-after":
            raise OSError("synthetic lost evidence reply")

    def interrupted_enqueue(queue, spec):
        nonlocal count
        count += 1
        name = "first" if count == 1 else "second"
        if point == name + "-before":
            raise OSError("synthetic before queue insertion")
        value = enqueue(queue, spec)
        if point == name + "-after":
            raise OSError("synthetic lost queue reply")
        return value

    with monkeypatch.context() as context:
        context.setattr(module, "_publish", interrupted_publish)
        context.setattr(SqliteQueueConsumer, "enqueue_task", interrupted_enqueue)
        first = _enqueue(case)
    assert first["result_status"] == "blocked", first
    _progress(case.state_admission, state="completed")
    if _present(case.state_admission):
        _progress(case.state_admission, "state", "completed")
    records = _records(case.state_admission)
    evidence = _files(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]))
    _forbid_planning(monkeypatch)
    restored = _enqueue(case, first["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["operation_id"] == first["result"]["operation_id"]
    assert _present(case.state_admission) == set(_state_ids(case.state_admission))
    if records:
        assert (
            read_sqlite_queue_tasks(
                database_path=_database(case.state_admission),
                task_ids=[r.spec.task_id for r in records],
            )
            == records
        )
    assert all(
        _files(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]))[p] == v for p, v in evidence.items()
    )


@pytest.mark.parametrize("kind", ["missing", "bytes", "content", "symlink", "directory"])
def test_saved_intent_is_required_and_cannot_be_replaced(external_state_case, monkeypatch, kind):
    case = external_state_case
    first = _enqueue(case)
    assert first["result_status"] == "ok", first
    path = Path(first["result"]["intent_path"])
    raw = path.read_bytes()
    if kind == "missing":
        path.unlink()
    elif kind == "bytes":
        path.write_bytes(raw[:-2] + b" \n")
    elif kind == "content":
        changed = json.loads(raw)
        changed["admitted_task_specs"][0]["resource_hints"]["max_cpus"] += 1
        path.write_text(json.dumps(changed))
    elif kind == "symlink":
        other = path.with_name("copied-intent.json")
        other.write_bytes(raw)
        path.unlink()
        path.symlink_to(other)
    else:
        path.unlink()
        path.mkdir()
    _progress(case.state_admission, state="completed")
    before = _files(case.root.parent)
    records = _records(case.state_admission)
    rejected = _enqueue(case)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["persistence_attempted"]
    assert before == _files(case.root.parent)
    assert _records(case.state_admission) == records


def _boundary(monkeypatch, stage, change):
    from servers import ml_state_admission as module

    if stage == "before-queue":
        original = module._publish

        def changed(root, path, payload):
            original(root, path, payload)
            if path.name.endswith(".authorized.json"):
                change()

        monkeypatch.setattr(module, "_publish", changed)
    else:
        original = SqliteQueueConsumer.enqueue_task
        count = 0

        def changed(queue, spec):
            nonlocal count
            count += 1
            value = original(queue, spec)
            if count == (1 if stage == "between-states" else 2):
                change()
            return value

        monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", changed)


@pytest.mark.parametrize("stage", ["before-queue", "between-states", "before-success"])
def test_parent_progress_during_initial_admission_does_not_block_committed_plan(
    external_state_case, monkeypatch, stage
):
    case = external_state_case
    _boundary(monkeypatch, stage, lambda: _progress(case.state_admission, state="completed"))
    result = _enqueue(case)
    assert result["result_status"] == "ok", result
    assert len(_records(case.state_admission)) == 2


@pytest.mark.parametrize("kind", ["model", "prediction"])
@pytest.mark.parametrize(
    "stage,count", [("before-queue", 0), ("between-states", 1), ("before-success", 2)]
)
def test_project_sources_are_rechecked_at_all_queue_boundaries(
    tmp_path, state_admission, monkeypatch, kind, stage, count
):
    request = state_admission["plan_request"]["preparation_request"]["snapshot"]["request"][
        "training_preview"
    ]["prediction_evaluation"]["request"]
    path = Path(request[kind + "_artifact"]["uri"])
    raw = path.read_bytes()
    with monkeypatch.context() as context:
        _boundary(context, stage, lambda: path.write_bytes(b"synthetic source drift"))
        rejected = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert rejected["result_status"] == "blocked", rejected
    assert len(_records(state_admission)) == count
    before = _records(state_admission)
    _progress(state_admission, state="completed")
    path.write_bytes(raw)
    _forbid_planning(monkeypatch)
    restored = _call(tmp_path, "ml_train_enqueue_vasp_states", rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    if before:
        assert (
            read_sqlite_queue_tasks(
                database_path=_database(state_admission), task_ids=[r.spec.task_id for r in before]
            )
            == before
        )


@pytest.mark.parametrize(
    "stage,count", [("before-queue", 0), ("between-states", 1), ("before-success", 2)]
)
def test_intent_drift_at_write_boundaries_preserves_prefix(
    external_state_case, monkeypatch, stage, count
):
    case = external_state_case
    operation = "state-queue.operation." + sha(
        {"project_root": str(case.worker.project_root), **case.state_admission}
    )
    from servers.authorization import configured_authorization_context

    context = configured_authorization_context({"project_root": str(case.worker.project_root)})
    path = context["evidence_root"] / "state-queue-operations" / operation / "intent.json"
    saved = []

    def change():
        saved.append(path.read_bytes())
        path.write_bytes(b"synthetic intent drift")

    with monkeypatch.context() as patch:
        _boundary(patch, stage, change)
        rejected = _enqueue(case)
    assert rejected["result_status"] == "blocked", rejected
    assert len(_records(case.state_admission)) == count
    before = _records(case.state_admission)
    path.write_bytes(saved[0])
    _progress(case.state_admission, state="completed")
    _forbid_planning(monkeypatch)
    restored = _enqueue(case, rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    if before:
        assert (
            read_sqlite_queue_tasks(
                database_path=_database(case.state_admission),
                task_ids=[r.spec.task_id for r in before],
            )
            == before
        )


@pytest.mark.parametrize("kind", ["budget", "assignment", "plan", "source"])
def test_changed_request_cannot_adopt_old_intent(external_state_case, kind):
    case = external_state_case
    assert _enqueue(case)["result_status"] == "ok"
    _progress(case.state_admission, state="completed")
    raw = copy.deepcopy(case.state_admission)
    if kind == "budget":
        raw["plan_request"]["resource_budget"]["max_cpus"] += 1
    elif kind == "assignment":
        next(iter(raw["plan_request"]["state_assignments"].values()))["resource_hints"][
            "max_cpus"
        ] += 1
    elif kind == "plan":
        raw["plan_request"]["expected_plan"]["resource_totals"]["max_cpus"] += 1
        raw["plan_request"]["expected_plan_sha256"] = sha(raw["plan_request"]["expected_plan"])
    else:
        _source_path(case, "model").write_bytes(b"synthetic changed model")
    before = _files(case.root.parent)
    rejected = _enqueue(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["persistence_attempted"]
    assert _files(case.root.parent) == before


@pytest.mark.parametrize("initial", ["zero", "partial", "complete"])
def test_new_source_process_recovers_committed_group_after_progress(
    external_state_case, monkeypatch, initial
):
    case = external_state_case
    enqueue = SqliteQueueConsumer.enqueue_task
    count = 0

    def interrupted(queue, spec):
        nonlocal count
        count += 1
        if count == (1 if initial == "zero" else 2):
            raise OSError("synthetic process recovery point")
        return enqueue(queue, spec)

    with monkeypatch.context() as context:
        if initial != "complete":
            context.setattr(SqliteQueueConsumer, "enqueue_task", interrupted)
        first = _enqueue(case)
    assert first["result_status"] == ("ok" if initial == "complete" else "blocked"), first
    _progress(case.state_admission, state="completed")
    before = _records(case.state_admission)
    request = case.worker.project_root / "enqueue-progress.json"
    request.write_text(json.dumps(first["result"]["replay_request"]))
    script = case.worker.project_root / "enqueue-progress.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from test_project_mcp_router import load_chem_mcp_server
server=load_chem_mcp_server()
def fail(*a,**kw): raise AssertionError("planning/model/runner")
from servers import ml_state_admission
ml_state_admission.ml_train_plan_vasp_states=fail
import chem_mcp_shared
chem_mcp_shared.run_process=fail
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_enqueue_vasp_states","execution_mode":"assist","arguments":json.loads(Path(sys.argv[1]).read_bytes())})
assert response["result_status"]=="ok",response
print(json.dumps(response["result"]))
""")
    process = subprocess.run(
        [sys.executable, str(script), str(request), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    restored = json.loads(process.stdout)
    assert restored["operation_id"] == first["result"]["operation_id"]
    assert restored["admission_complete"]
    if before:
        assert (
            read_sqlite_queue_tasks(
                database_path=_database(case.state_admission),
                task_ids=[r.spec.task_id for r in before],
            )
            == before
        )


def test_concurrent_recovery_after_parent_progress_keeps_exact_group(external_state_case):
    case = external_state_case
    first = _enqueue(case)
    assert first["result_status"] == "ok", first
    _progress(case.state_admission, state="completed")
    before = _records(case.state_admission)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: _enqueue(case), range(3)))
    assert all(r["result_status"] == "ok" for r in results), results
    assert all(r["result"]["operation_id"] == first["result"]["operation_id"] for r in results)
    assert _records(case.state_admission) == before


@pytest.mark.parametrize("kind", ["source", "intent"])
def test_drift_after_outcome_record_cannot_report_complete(external_state_case, monkeypatch, kind):
    case = external_state_case
    from servers import ml_state_admission as module

    original = module._publish
    saved = []

    def changed(root, path, payload):
        original(root, path, payload)
        if path.name.endswith(".outcome.json"):
            target = (
                _source_path(case, "model") if kind == "source" else path.parent / "intent.json"
            )
            saved.append((target, target.read_bytes()))
            target.write_bytes(b"synthetic post-outcome drift")

    with monkeypatch.context() as context:
        context.setattr(module, "_publish", changed)
        rejected = _enqueue(case)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["admission_complete"]
    assert len(_records(case.state_admission)) == 2
    before = _records(case.state_admission)
    saved[0][0].write_bytes(saved[0][1])
    _progress(case.state_admission, state="completed")
    restored = _enqueue(case, rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert _records(case.state_admission) == before


def test_current_evidence_context_is_rechecked_before_queue_write(external_state_case, monkeypatch):
    case = external_state_case
    original_root = os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]
    with monkeypatch.context() as context:
        _boundary(
            context,
            "before-queue",
            lambda: context.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent)),
        )
        rejected = _enqueue(case)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_write_attempted"]
    assert not _present(case.state_admission)
    assert os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"] == original_root
    _progress(case.state_admission, state="completed")
    restored = _enqueue(case, rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored


@pytest.mark.parametrize("stage,count", [("between-states", 1), ("before-success", 2)])
def test_group_spec_drift_stops_missing_insertions_or_completion(
    external_state_case, monkeypatch, stage, count
):
    case = external_state_case
    saved = []

    def change():
        task = _records(case.state_admission)[0]
        saved.append(task.spec.model_dump(mode="json"))
        _mutate_task(
            _database(case.state_admission),
            task.spec.task_id,
            lambda row: row["spec"]["resource_hints"].update(max_cpus=9),
        )

    with monkeypatch.context() as context:
        _boundary(context, stage, change)
        rejected = _enqueue(case)
    assert rejected["result_status"] == "blocked", rejected
    assert len(_records(case.state_admission)) == count
    _mutate_task(
        _database(case.state_admission), saved[0]["task_id"], lambda row: row.update(spec=saved[0])
    )
    _progress(case.state_admission, state="completed")
    restored = _enqueue(case, rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
