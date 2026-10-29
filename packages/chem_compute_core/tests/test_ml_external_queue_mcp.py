"""Synthetic external worker rankings reach the original local queue only."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.local_engine_files import local_reference_path
from test_ml_artifact_uri_mcp import _call
from test_ml_external_artifacts_mcp import _forbid_domain_reads
from test_ml_external_artifacts_mcp import daily_case as make_daily_case
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import SqliteQueueConsumer, read_sqlite_queue_tasks


@pytest.fixture
def admission_case(tmp_path, monkeypatch, request):
    case = make_daily_case.__wrapped__(
        tmp_path,
        monkeypatch,
        SimpleNamespace(param=getattr(request, "param", ("assist", "plain"))),
    )
    ranking = {**case.arguments, "artifact_read_root": str(case.root)}
    response = _call(case.worker.project_root, "ml_train_rank_candidates", ranking, case.mode)
    assert response["result_status"] == "ok", response
    case.ranked = response["result"]
    case.admission = {
        "ranking_request": ranking,
        "snapshot_sha256": case.ranked["snapshot_sha256"],
        "proposal_id": case.ranked["snapshot"]["bridge"]["campaign_task_proposals"][0][
            "proposal_id"
        ],
        "queue_database_path": str(case.worker.project_root / "queue.sqlite3"),
        "campaign_id": "campaign.external.fixture",
        "graph_id": "graph.external.fixture",
        "engine_family": "vasp",
        "runner_profile_ref": "runner.external.fixture",
        "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
    }
    return case


def _admit(case, arguments=None):
    return _call(
        case.worker.project_root,
        "ml_train_enqueue_candidate",
        case.admission if arguments is None else arguments,
        case.mode,
    )


def _files(root):
    return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "admission_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_rankings_enter_original_queue_with_scope_bound_intent(
    admission_case, monkeypatch
):
    case = admission_case
    model_calls = (list(case.fake.calls), list(case.fake.predict_calls))
    protected = {**_files(case.scope), **_files(case.root / "worker-runs")}
    monkeypatch.setattr(type(case.store), "write", lambda *a: pytest.fail("artifact store write"))
    monkeypatch.setattr(
        sys.modules["chem_mcp_shared"], "run_process", lambda **kw: pytest.fail("runner")
    )
    response = _admit(case)
    assert response["result_status"] == "ok", response
    result = response["result"]
    payload = {"project_root": str(case.worker.project_root), **case.admission}
    assert result["operation_id"] == "queue.operation." + sha(payload)
    assert result["replay_request"] == payload
    intent = json.loads(Path(result["intent_path"]).read_bytes())
    assert intent["replay_request"]["ranking_request"]["artifact_read_root"] == str(case.root)
    auth = json.loads(Path(result["authorization_record_path"]).read_bytes())
    ticket = AuthorizationTicketModel.model_validate(auth["ticket"])
    assert ticket.allowed_actions == ["queue.enqueue"]
    assert auth["intent_sha256"] == sha(intent)
    assert sha(intent) in auth["evaluation"]["receipt"]["authoritative_refs"]
    task = result["task"]
    proposal = case.ranked["snapshot"]["bridge"]["campaign_task_proposals"][0]
    assert (
        task["spec"]["task_payload"]["prediction_provenance"] == proposal["prediction_provenance"]
    )
    loaded = read_sqlite_queue_tasks(
        database_path=case.admission["queue_database_path"], task_ids=[task["spec"]["task_id"]]
    )[0]
    assert loaded.model_dump(mode="json") == task
    replayed = _admit(case, result["replay_request"])
    assert replayed["result_status"] == "ok", replayed
    assert replayed["result"]["task"] == task
    assert replayed["result"]["operation_id"] == result["operation_id"]
    assert result["runner_dispatch_permitted"] is False
    assert result["model_execution_verified"] is False
    assert model_calls == (case.fake.calls, case.fake.predict_calls)
    assert protected == {**_files(case.scope), **_files(case.root / "worker-runs")}


@pytest.mark.parametrize(
    "kind", ["missing", "null", "other-root", "symlink", "source", "pool", "outside-queue"]
)
def test_invalid_external_admission_does_not_read_domain_or_write(
    admission_case, monkeypatch, kind
):
    case = admission_case
    args = copy.deepcopy(case.admission)
    ranking = args["ranking_request"]
    if kind == "missing":
        ranking.pop("artifact_read_root")
    elif kind == "null":
        ranking["artifact_read_root"] = None
    elif kind == "other-root":
        other = case.root / "other"
        other.mkdir()
        ranking["artifact_read_root"] = str(other)
    elif kind == "symlink":
        alias = case.root / "alias"
        alias.symlink_to(case.scope, target_is_directory=True)
        ranking["artifact_read_root"] = str(alias)
    elif kind == "outside-queue":
        args["queue_database_path"] = str(case.root / "forbidden.sqlite3")
    else:

        def move(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if kind == "source" and key == "source_path":
                        target = case.root / Path(item).name
                        target.write_bytes(Path(item).read_bytes())
                        value[key] = str(target)
                    elif kind == "pool" and key == "pool_artifact":
                        target = case.root / "pool.csv"
                        target.write_bytes(local_reference_path(item["uri"]).read_bytes())
                        item["uri"] = target.as_uri()
                    else:
                        move(item)
            elif isinstance(value, list):
                for item in value:
                    move(item)

        move(ranking)
    before = _files(case.root.parent)
    _forbid_domain_reads(monkeypatch)
    rejected = _admit(case, args)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["persistence_attempted"] is False
    assert rejected["result"]["queue_write_attempted"] is False
    assert before == _files(case.root.parent)
    assert not Path(args["queue_database_path"]).exists()


@pytest.mark.parametrize("kind", ["root", "model", "prediction", "environment"])
def test_drift_after_authorization_preserves_records_and_blocks_queue(
    admission_case, monkeypatch, kind
):
    case = admission_case
    from servers import ml_queue_admission as adapter

    original = adapter._publish
    changed = False
    restore = None

    def publish(root, path, payload):
        nonlocal changed, restore
        original(root, path, payload)
        if not changed and path.name.endswith(".authorized.json"):
            changed = True
            if kind == "root":
                old = case.scope.with_name("preserved-store")
                case.scope.rename(old)
                case.scope.symlink_to(old, target_is_directory=True)

                def undo():
                    case.scope.unlink()
                    old.rename(case.scope)

                restore = undo
            elif kind == "environment":
                prior = os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]
                monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))

                def restore():
                    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", prior)
            else:
                request = case.arguments["request"]["candidate_predictions"]["request"]
                artifact = (
                    request["prediction_artifact"]
                    if kind == "prediction"
                    else request["evaluation_receipt"]["request"]["model_artifact"]
                )
                target = local_reference_path(artifact["uri"])
                data = target.read_bytes()
                target.write_bytes(b"synthetic drift")

                def restore():
                    target.write_bytes(data)

    monkeypatch.setattr(adapter, "_publish", publish)
    rejected = _admit(case)
    assert changed
    assert rejected["result_status"] == "blocked", rejected
    result = rejected["result"]
    assert result["persistence_attempted"] is True
    assert result["queue_write_attempted"] is False
    assert Path(result["intent_path"]).is_file()
    assert Path(result["authorization_record_path"]).is_file()
    assert not Path(case.admission["queue_database_path"]).exists()
    assert not list(Path(result["intent_path"]).parent.glob("*.outcome.json"))
    restore()
    monkeypatch.setattr(adapter, "_publish", original)
    recovered = _admit(case, result["replay_request"])
    assert recovered["result_status"] == "ok", recovered
    assert recovered["result"]["operation_id"] == result["operation_id"]


@pytest.mark.parametrize("failure", ["authorized", "enqueue_after_commit", "outcome"])
def test_external_admission_resumes_original_task_after_interruption(
    admission_case, monkeypatch, failure
):
    case = admission_case
    from servers import ml_queue_admission as adapter

    original_publish, original_enqueue = adapter._publish, SqliteQueueConsumer.enqueue_task
    fired = False

    def publish(root, path, payload):
        nonlocal fired
        if not fired and (
            (failure == "authorized" and path.name.endswith(".authorized.json"))
            or (failure == "outcome" and path.name.endswith(".outcome.json"))
        ):
            fired = True
            original_publish(root, path, payload)
            raise OSError("synthetic interruption after evidence publication")
        return original_publish(root, path, payload)

    def enqueue(self, spec):
        nonlocal fired
        result = original_enqueue(self, spec)
        if not fired and failure == "enqueue_after_commit":
            fired = True
            raise OSError("synthetic interruption after queue commit")
        return result

    monkeypatch.setattr(adapter, "_publish", publish)
    monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", enqueue)
    interrupted = _admit(case)
    assert fired
    assert interrupted["result_status"] == "blocked", interrupted
    monkeypatch.setattr(adapter, "_publish", original_publish)
    monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", original_enqueue)
    restored = _admit(case, interrupted["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    repeated = _admit(case, restored["result"]["replay_request"])
    assert repeated["result"]["task"] == restored["result"]["task"]
    assert restored["result"]["operation_id"] == interrupted["result"]["operation_id"]


def test_changed_valid_scope_conflicts_with_saved_operation_without_new_records(
    admission_case, monkeypatch
):
    case = admission_case
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    first = _admit(case)
    assert first["result_status"] == "ok", first
    changed = copy.deepcopy(case.admission)
    changed["ranking_request"]["artifact_read_root"] = str(case.root.parent)
    before = _files(case.root.parent)
    rejected = _admit(case, changed)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["persistence_attempted"] is False
    assert "identity or payload drift" in rejected["result"]["message"]
    assert before == _files(case.root.parent)
    original = _admit(case, first["result"]["replay_request"])
    assert original["result"]["task"] == first["result"]["task"]


def test_external_enqueue_authority_cannot_claim_ready_task(admission_case):
    case = admission_case
    response = _admit(case)
    assert response["result_status"] == "ok", response
    result = response["result"]
    ticket = AuthorizationTicketModel.model_validate(
        json.loads(Path(result["authorization_record_path"]).read_bytes())["ticket"]
    )
    queue = SqliteQueueConsumer(
        database_path=case.admission["queue_database_path"],
        skip_authorization=False,
        target_environment="local",
        authorization_ticket_resolver=lambda ref: ticket,
    )
    assert queue.get_ready_tasks() == ()
    with pytest.raises(ValueError, match="action_not_authorized"):
        queue.claim_ready_task(task_id=result["task"]["spec"]["task_id"], claim_id="not-authorized")


def test_queue_scope_schema_is_optional_and_does_not_change_shared_default():
    load_chem_mcp_server()
    from servers import ml_queue_admission, ml_train

    ranking = ml_queue_admission._schema()["properties"]["ranking_request"]
    assert "artifact_read_root" in ranking["properties"]
    assert "artifact_read_root" not in ranking["required"]
    assert "artifact_read_root" not in ml_train._ranking_schema(restore=False)["properties"]


@pytest.mark.parametrize("kind", ["model", "validation", "candidate", "ranking-hash"])
def test_external_content_and_ranking_hash_drift_cannot_create_queue(admission_case, kind):
    case = admission_case
    args = copy.deepcopy(case.admission)
    request = args["ranking_request"]["request"]["candidate_predictions"]["request"]
    if kind == "ranking-hash":
        args["snapshot_sha256"] = "0" * 64
    else:
        artifact = (
            request["prediction_artifact"]
            if kind == "candidate"
            else request["evaluation_receipt"]["request"][
                "model_artifact" if kind == "model" else "prediction_artifact"
            ]
        )
        local_reference_path(artifact["uri"]).write_bytes(b"synthetic content drift")
    before = _files(case.root.parent)
    rejected = _admit(case, args)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["persistence_attempted"] is False
    assert rejected["result"]["queue_write_attempted"] is False
    assert before == _files(case.root.parent)
    assert not Path(args["queue_database_path"]).exists()


def test_normalized_scope_concurrent_replay_keeps_one_original_task(admission_case):
    case = admission_case
    raw = copy.deepcopy(case.admission)
    raw["ranking_request"]["artifact_read_root"] += "/."
    first = _admit(case, raw)
    assert first["result_status"] == "ok", first
    assert first["result"]["replay_request"]["ranking_request"]["artifact_read_root"] == str(
        case.root
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _admit(case, raw), range(2)))
    assert all(r["result_status"] == "ok" for r in results), results
    assert all(r["result"]["task"] == first["result"]["task"] for r in results)
    assert all(r["result"]["operation_id"] == first["result"]["operation_id"] for r in results)


def test_source_process_recovers_external_queue_request_without_model_libraries(admission_case):
    case = admission_case
    first = _admit(case)
    assert first["result_status"] == "ok", first
    saved = case.worker.project_root / "queue-replay.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.worker.project_root / "queue-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}:
            raise AssertionError("model import on enqueue replay")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact write"))
from test_project_mcp_router import load_chem_mcp_server
old=json.loads(Path(sys.argv[1]).read_bytes())
new=load_chem_mcp_server().chem_compute_call_tool({"server":"ml-train","tool":"ml_train_enqueue_candidate","execution_mode":"assist","arguments":old["replay_request"]})
assert new["result_status"]=="ok",new
assert new["result"]["task"]==old["task"]
assert new["result"]["operation_id"]==old["operation_id"]
print(json.dumps(new["result"]))
""")
    protected = {**_files(case.scope), **_files(case.root / "worker-runs")}
    p = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["task"] == first["result"]["task"]
    assert protected == {**_files(case.scope), **_files(case.root / "worker-runs")}
