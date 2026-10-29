"""External state plans enter the existing resumable local queue only."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.local_engine_files import local_reference_path
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _files
from test_ml_external_vasp_preparation_mcp import _plan, _plan_request, _prepare
from test_ml_external_vasp_preparation_mcp import (
    external_preparation_case as external_preparation_case,
)
from test_ml_state_admission_mcp import _database, _present, _state_ids
from test_ml_state_admission_mcp import state_admission as state_admission
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import SqliteQueueConsumer, read_sqlite_queue_tasks


@pytest.fixture
def external_state_case(external_preparation_case):
    case = external_preparation_case
    prepared = _prepare(case)
    assert prepared["result_status"] == "ok", prepared
    planned = _plan(case, _plan_request(case, prepared["result"]))
    assert planned["result_status"] == "ok", planned
    case.state_admission = {
        "plan_request": {
            k: v for k, v in planned["result"]["replay_request"].items() if k != "project_root"
        }
    }
    return case


def _enqueue(case, arguments=None):
    return _call(
        case.worker.project_root,
        "ml_train_enqueue_vasp_states",
        case.state_admission if arguments is None else arguments,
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
def test_external_state_plan_enters_original_queue(external_state_case, monkeypatch):
    case = external_state_case
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    protected = {**_files(case.scope), **_files(case.root / "worker-runs")}
    monkeypatch.setattr(type(case.store), "write", lambda *a: pytest.fail("artifact write"))
    monkeypatch.setattr(
        sys.modules["chem_mcp_shared"], "run_process", lambda **kw: pytest.fail("runner")
    )
    response = _enqueue(case)
    assert response["result_status"] == "ok", response
    value = response["result"]
    assert value["admission_complete"] and not value["runner_dispatch_permitted"]
    payload = {"project_root": str(case.worker.project_root), **case.state_admission}
    assert value["operation_id"] == "state-queue.operation." + sha(payload)
    assert value["replay_request"] == payload
    intent = json.loads(Path(value["intent_path"]).read_bytes())
    auth = json.loads(Path(value["authorization_record_path"]).read_bytes())
    assert intent["replay_request"]["plan_request"]["preparation_request"][
        "artifact_read_root"
    ] == str(case.root)
    assert auth["intent_sha256"] == sha(intent)
    assert sha(intent) in auth["evaluation"]["receipt"]["authoritative_refs"]
    ticket = AuthorizationTicketModel.model_validate(auth["ticket"])
    assert ticket.allowed_actions == ["queue.enqueue"]
    assert ticket.resource_limits == case.state_admission["plan_request"]["resource_budget"]
    tasks = value["tasks"]
    assert len(tasks) == len(case.preparation["structure_requests"]) == 2
    expected = case.state_admission["plan_request"]["expected_plan"]["task_specs"]
    for task, spec in zip(tasks, expected, strict=True):
        assert task["spec"]["task_payload"] == spec["task_payload"]
        assert task["run_id"] is None and task["dispatch_claim_id"] is None
    assert _present(case.state_admission) == set(_state_ids(case.state_admission))
    replay = _enqueue(case, value["replay_request"])
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["tasks"] == tasks
    assert replay["result"]["operation_id"] == value["operation_id"]
    queue = SqliteQueueConsumer(
        database_path=_database(case.state_admission),
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
        target_environment="local",
    )
    for task in tasks:
        with pytest.raises(ValueError, match="action_not_authorized"):
            queue.claim_ready_task(task_id=task["spec"]["task_id"], claim_id="forbidden")
    assert calls == (case.fake.calls, case.fake.predict_calls)
    assert protected == {**_files(case.scope), **_files(case.root / "worker-runs")}


def test_only_state_enqueue_registration_opts_in():
    load_chem_mcp_server()
    from servers import (
        ml_state_admission,
        ml_state_collection,
        ml_state_inspection,
        ml_state_publication,
        ml_train,
    )

    def supports(schema):
        return (
            "artifact_read_root"
            in schema["properties"]["plan_request"]["properties"]["preparation_request"][
                "properties"
            ]
        )

    assert not supports(ml_state_admission._schema())
    for module in (ml_state_publication, ml_state_inspection, ml_state_collection):
        assert not supports(module.admission_schema())
    tools = {t.name: t for t in ml_train.tools()}
    assert supports(tools["ml_train_enqueue_vasp_states"].input_schema)
    assert tools["ml_train_enqueue_vasp_states"].annotations["readOnlyHint"] is False


def test_null_scope_preserves_original_operation(tmp_path, state_admission):
    first = _call(tmp_path, "ml_train_enqueue_vasp_states", state_admission)
    assert first["result_status"] == "ok", first
    original = first["result"]
    request = copy.deepcopy(state_admission)
    request["plan_request"]["preparation_request"]["artifact_read_root"] = None
    second = _call(tmp_path, "ml_train_enqueue_vasp_states", request)
    assert second["result_status"] == "ok", second
    assert second["result"]["operation_id"] == original["operation_id"]
    assert second["result"]["replay_request"] == original["replay_request"]
    assert second["result"]["tasks"] == original["tasks"]


def test_normalized_scope_keeps_operation_and_changed_scope_cannot_adopt_group(
    external_state_case, monkeypatch
):
    case = external_state_case
    raw = copy.deepcopy(case.state_admission)
    raw["plan_request"]["preparation_request"]["artifact_read_root"] += "/."
    first = _enqueue(case, raw)
    assert first["result_status"] == "ok", first
    second = _enqueue(case)
    assert second["result_status"] == "ok", second
    assert first["result"]["operation_id"] == second["result"]["operation_id"]
    assert first["result"]["replay_request"] == second["result"]["replay_request"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    raw = copy.deepcopy(case.preparation)
    raw["artifact_read_root"] = str(case.root.parent)
    prepared = _prepare(case, raw)
    assert prepared["result_status"] == "ok", prepared
    planned = _plan(case, _plan_request(case, prepared["result"]))
    assert planned["result_status"] == "ok", planned
    changed = {
        "plan_request": {
            k: v for k, v in planned["result"]["replay_request"].items() if k != "project_root"
        }
    }
    before = _files(case.root.parent)
    refused = _enqueue(case, changed)
    assert refused["result_status"] == "blocked", refused
    assert not refused["result"]["persistence_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["missing", "null", "relative", "parent", "symlink", "other", "source-tree"]
)
def test_bad_scope_precedes_domain_and_queue_writes(external_state_case, monkeypatch, kind):
    case = external_state_case
    from servers import ml_state_admission as module
    from servers import ml_train, ml_vasp_preparation

    raw = copy.deepcopy(case.state_admission)
    request = raw["plan_request"]["preparation_request"]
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
        else:
            other.mkdir()
        request["artifact_read_root"] = str(other)

    def forbidden(*a, **kw):
        pytest.fail("content/queue/write before scope validation")

    monkeypatch.setattr(ml_train.MlRankingSnapshot, "model_validate_json", forbidden)
    monkeypatch.setattr(ml_vasp_preparation, "read_sqlite_queue_tasks", forbidden)
    monkeypatch.setattr(module, "_publish", forbidden)
    before = _files(case.root.parent)
    response = _enqueue(case, raw)
    assert response["result_status"] == "blocked", response
    assert not response["result"]["persistence_attempted"]
    assert before == _files(case.root.parent)


def _source_path(case, kind):
    raw = case.preparation["snapshot"]["request"]["candidate_predictions"]["request"]
    if kind == "source":
        return Path(
            raw["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
                "source_path"
            ]
        )
    if kind == "pool":
        return local_reference_path(raw["pool_artifact"]["uri"])
    if kind == "candidate":
        return local_reference_path(raw["prediction_artifact"]["uri"])
    return local_reference_path(
        raw["evaluation_receipt"]["request"][
            "model_artifact" if kind == "model" else "prediction_artifact"
        ]["uri"]
    )


@pytest.mark.parametrize("kind", ["source", "pool", "queue", "sidecar"])
def test_external_scope_does_not_expand_project_inputs_or_queue(
    external_state_case, monkeypatch, kind
):
    case = external_state_case
    from servers import ml_state_admission as module
    from servers import ml_train, ml_vasp_preparation

    arguments = copy.deepcopy(case.state_admission)
    request = arguments["plan_request"]["preparation_request"]
    if kind == "queue":
        request["queue_database_path"] = str(case.root / "outside.sqlite")
    elif kind == "sidecar":
        Path(request["queue_database_path"] + "-wal").symlink_to(case.root / "outside-wal")
    else:
        raw = request["snapshot"]["request"]["candidate_predictions"]["request"]
        if kind == "pool":
            raw["pool_artifact"]["uri"] = str(case.root / "outside.csv")
        else:
            raw["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
                "source_path"
            ] = str(case.root / "outside.csv")
        request["snapshot_sha256"] = sha(request["snapshot"])

    def forbidden(*a, **kw):
        pytest.fail("domain/queue/write after inadmissible project path")

    monkeypatch.setattr(ml_train.MlRankingSnapshot, "model_validate_json", forbidden)
    monkeypatch.setattr(ml_vasp_preparation, "read_sqlite_queue_tasks", forbidden)
    monkeypatch.setattr(module, "_publish", forbidden)
    before = _files(case.root.parent)
    response = _enqueue(case, arguments)
    assert response["result_status"] == "blocked", response
    assert not response["result"]["persistence_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["model", "validation", "candidate", "pool", "source", "environment"]
)
def test_drift_after_authority_record_stops_before_queue_writer(
    external_state_case, monkeypatch, kind
):
    case = external_state_case
    from servers import ml_state_admission as module

    publish = module._publish
    path = None if kind == "environment" else _source_path(case, kind)
    original = None if path is None else path.read_bytes()
    recorded = []

    def drift(root, target, payload):
        publish(root, target, payload)
        if target.name.endswith(".authorized.json"):
            recorded.append(target)
            if path is None:
                monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
            else:
                path.write_bytes(b"synthetic source drift after authority")

    with monkeypatch.context() as context:
        context.setattr(module, "_publish", drift)
        context.setattr(
            SqliteQueueConsumer, "enqueue_task", lambda *a: pytest.fail("write after drift")
        )
        failed = _enqueue(case)
    assert failed["result_status"] == "blocked", failed
    assert failed["result"]["persistence_attempted"] is True
    assert not failed["result"]["queue_write_attempted"]
    assert not failed["result"]["admission_complete"]
    assert len(recorded) == 1 and recorded[0].is_file()
    assert not _present(case.state_admission)
    if path is None:
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root))
    else:
        path.write_bytes(original)
    evidence = {str(p): p.read_bytes() for p in recorded}
    restored = _enqueue(case, failed["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["operation_id"] == failed["result"]["operation_id"]
    assert all(Path(p).read_bytes() == data for p, data in evidence.items())


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("timing", ["before", "after"])
def test_external_partial_insertions_resume_exact_prefix(
    external_state_case, monkeypatch, index, timing
):
    case = external_state_case
    enqueue = SqliteQueueConsumer.enqueue_task
    count = 0

    def interrupt(queue, spec):
        nonlocal count
        position = count
        count += 1
        if position == index and timing == "before":
            raise OSError("synthetic before commit")
        task = enqueue(queue, spec)
        if position == index and timing == "after":
            raise OSError("synthetic lost reply after commit")
        return task

    with monkeypatch.context() as context:
        context.setattr(SqliteQueueConsumer, "enqueue_task", interrupt)
        failed = _enqueue(case)
    assert failed["result_status"] == "blocked", failed
    ids = sorted(_present(case.state_admission))
    assert len(ids) == index + (timing == "after")
    before = (
        read_sqlite_queue_tasks(database_path=_database(case.state_admission), task_ids=ids)
        if ids
        else ()
    )
    restored = _enqueue(case, failed["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    if ids:
        assert (
            read_sqlite_queue_tasks(database_path=_database(case.state_admission), task_ids=ids)
            == before
        )
    assert _present(case.state_admission) == set(_state_ids(case.state_admission))


def test_source_drift_between_states_preserves_prefix_and_requires_repair(
    external_state_case, monkeypatch
):
    case = external_state_case
    enqueue = SqliteQueueConsumer.enqueue_task
    path = _source_path(case, "model")
    original = path.read_bytes()

    def drift(queue, spec):
        task = enqueue(queue, spec)
        path.write_bytes(b"synthetic model drift after first state")
        return task

    with monkeypatch.context() as context:
        context.setattr(SqliteQueueConsumer, "enqueue_task", drift)
        failed = _enqueue(case)
    assert failed["result_status"] == "blocked", failed
    assert len(_present(case.state_admission)) == 1
    before = read_sqlite_queue_tasks(
        database_path=_database(case.state_admission),
        task_ids=sorted(_present(case.state_admission)),
    )
    refused = _enqueue(case, failed["result"]["replay_request"])
    assert refused["result_status"] == "blocked", refused
    assert not refused["result"]["persistence_attempted"]
    path.write_bytes(original)
    restored = _enqueue(case, failed["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert (
        read_sqlite_queue_tasks(
            database_path=_database(case.state_admission), task_ids=[r.spec.task_id for r in before]
        )
        == before
    )


def test_external_concurrent_replays_and_progress_keep_original_group(external_state_case):
    case = external_state_case
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: _enqueue(case), range(3)))
    assert all(r["result_status"] == "ok" for r in results), results
    assert len({r["result"]["operation_id"] for r in results}) == 1
    assert all(r["result"]["tasks"] == results[0]["result"]["tasks"] for r in results)
    task_id = _state_ids(case.state_admission)[0]
    _mutate_task(
        _database(case.state_admission),
        task_id,
        lambda r: r.update(state="blocked", failure_message="synthetic progress"),
    )
    before = read_sqlite_queue_tasks(
        database_path=_database(case.state_admission), task_ids=[task_id]
    )
    restored = _enqueue(case)
    assert restored["result_status"] == "ok", restored
    assert (
        read_sqlite_queue_tasks(database_path=_database(case.state_admission), task_ids=[task_id])
        == before
    )


@pytest.mark.parametrize("initial", ["complete", "partial"])
def test_external_group_recovers_in_new_source_process(external_state_case, monkeypatch, initial):
    case = external_state_case
    if initial == "complete":
        first = _enqueue(case)
        assert first["result_status"] == "ok", first
    else:
        enqueue = SqliteQueueConsumer.enqueue_task
        count = 0

        def interrupt(queue, spec):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError("synthetic new-process recovery point")
            return enqueue(queue, spec)

        with monkeypatch.context() as context:
            context.setattr(SqliteQueueConsumer, "enqueue_task", interrupt)
            first = _enqueue(case)
        assert first["result_status"] == "blocked", first
    ids = sorted(_present(case.state_admission))
    before = read_sqlite_queue_tasks(database_path=_database(case.state_admission), task_ids=ids)
    request = case.worker.project_root / "state-enqueue-replay.json"
    request.write_text(json.dumps(first["result"]["replay_request"]))
    script = case.worker.project_root / "state-enqueue-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact write"))
from test_project_mcp_router import load_chem_mcp_server
server=load_chem_mcp_server()
import chem_mcp_shared
chem_mcp_shared.run_process=lambda **kw: (_ for _ in ()).throw(AssertionError("runner"))
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_enqueue_vasp_states","execution_mode":"assist","arguments":json.loads(Path(sys.argv[1]).read_bytes())})
assert response["result_status"]=="ok",response
print(json.dumps(response["result"]))
""")
    protected = {**_files(case.scope), **_files(case.root / "worker-runs")}
    p = subprocess.run(
        [sys.executable, str(script), str(request), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert p.returncode == 0, p.stderr
    restored = json.loads(p.stdout)
    assert restored["admission_complete"]
    assert restored["operation_id"] == first["result"]["operation_id"]
    assert (
        read_sqlite_queue_tasks(database_path=_database(case.state_admission), task_ids=ids)
        == before
    )
    assert _present(case.state_admission) == set(_state_ids(case.state_admission))
    assert protected == {**_files(case.scope), **_files(case.root / "worker-runs")}
