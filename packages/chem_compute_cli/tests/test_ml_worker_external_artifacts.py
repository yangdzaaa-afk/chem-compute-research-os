"""Published evidence artifacts reach the original worker through an explicit scope."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import ArtifactBundle
from chem_compute_core.engine_worker import WorkerExecutionRequest, worker_command_descriptor
from chem_compute_core.local_engine_files import local_reference_path

import chem_compute_ml as ml

BASE = runpy.run_path(str(Path(__file__).with_name("test_ml_candidate_worker_cli.py")))
PUBLICATION = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_ml/tests/test_random_forest_publication.py")
)


@pytest.fixture(params=["plain", "electrochemical"])
def external_case(tmp_path, monkeypatch, request):
    project = tmp_path / "project"
    project.mkdir()
    case = BASE["candidate_worker_case"].__wrapped__(
        project, monkeypatch, SimpleNamespace(param=request.param)
    )
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    archive, _, template, old_store, calls, spec = case.case
    publication_request, store, _, _ = PUBLICATION["_publication_case"](
        archive, template, old_store, calls, spec, evidence
    )
    publication = ml.publish_ml_random_forest_validation(publication_request, artifact_store=store)
    inference = case.inference.model_copy(
        update={
            "restoration_request": case.inference.restoration_request.model_copy(
                update={"handoff_receipt": publication.handoff}
            )
        }
    )
    payload = case.worker.model_dump(mode="json")
    payload["payload"]["inference_request"] = inference.model_dump(mode="json")
    case.worker = WorkerExecutionRequest.model_validate_json(json.dumps(payload))
    case.ticket = case.ticket.model_copy(
        update={"allowed_commands": [worker_command_descriptor(case.worker)]}
    )
    case.root, case.inference, case.store = evidence, inference, store
    case.scope = evidence / "publication-store"
    case.publication = publication
    return case


def _scoped(case):
    payload = case.worker.model_dump(mode="json")
    payload["artifact_read_root"] = str(case.scope)
    request = WorkerExecutionRequest.model_validate_json(json.dumps(payload))
    ticket = case.ticket.model_copy(
        update={"allowed_commands": [worker_command_descriptor(request)]}
    )
    return request, ticket


def _run_and_rank(case):
    worker, ticket = _scoped(case)
    result = BASE["_invoke"](case, worker=worker, ticket=ticket)
    assert result.exit_code == 0, result.stdout
    bundle = ArtifactBundle.model_validate_json(result.stdout)
    artifacts = {a.role: a for a in bundle.artifacts}
    receipt = ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(
        local_reference_path(artifacts["ml_candidate_inference_receipt"].uri).read_bytes()
    )
    imported = ml.import_ml_random_forest_candidate_inference(
        receipt, artifacts["raw_output"], artifact_store=case.store
    )
    ranking = BASE["HELPERS"]["HANDOFF"]["_ranking"](case.publication.handoff, imported)
    bridge = ml.build_ml_active_learning_bridge(ranking)
    assert bridge.campaign_task_proposals
    assert receipt.request.restoration_request.handoff_receipt == case.publication.handoff
    assert len(case.fake.predict_calls) == receipt.restoration_receipt.tree_count
    return bundle, receipt, ranking, bridge


def test_explicit_evidence_publication_reaches_original_candidate_ranking(external_case):
    _run_and_rank(external_case)


def test_inspect_reports_declared_scope_without_reading_sources(external_case, monkeypatch):
    from chem_compute_cli.main import app
    from typer.testing import CliRunner

    case = external_case
    worker, _ = _scoped(case)
    path = case.root / "inspect-request.json"
    path.write_text(worker.model_dump_json())
    import chem_compute_core.engine_worker as module

    monkeypatch.setattr(
        module, "worker_artifact_read_root", lambda *args: pytest.fail("inspect preflight")
    )
    result = CliRunner().invoke(app, ["worker", "inspect", "--request-file", str(path)])
    assert result.exit_code == 0, result.stdout
    data = json.loads(result.stdout)
    assert data["artifact_read_root"] == str(case.scope)
    assert data["execution_preflight_performed"] is False
    assert data["model_executed"] is False
    assert case.fake.calls == case.fake.predict_calls == []


@pytest.mark.parametrize("kind", ["undeclared", "old-ticket", "other-root", "pool", "source"])
def test_external_scope_cannot_expand_source_or_bypass_original_ticket(external_case, kind):
    case = external_case
    worker, ticket = _scoped(case)
    if kind == "undeclared":
        worker, ticket = case.worker, case.ticket
    elif kind == "old-ticket":
        ticket = case.ticket
    else:
        payload = worker.model_dump(mode="json")
        if kind == "other-root":
            other = case.root / "other"
            other.mkdir()
            payload["artifact_read_root"] = str(other)
        elif kind == "pool":
            original = payload["payload"]["inference_request"]["pool_artifact"]
            target = case.scope / "pool.json"
            target.write_bytes(local_reference_path(original["uri"]).read_bytes())
            original["uri"] = target.as_uri()
        else:

            def move_source(value):
                if isinstance(value, dict):
                    for key, item in value.items():
                        if key == "source_path":
                            target = case.scope / Path(item).name
                            target.write_bytes(Path(item).read_bytes())
                            value[key] = str(target)
                        else:
                            move_source(item)
                elif isinstance(value, list):
                    for item in value:
                        move_source(item)

            move_source(payload["payload"])
        worker = WorkerExecutionRequest.model_validate_json(json.dumps(payload))
        ticket = case.ticket.model_copy(
            update={"allowed_commands": [worker_command_descriptor(worker)]}
        )
    result = BASE["_invoke"](case, worker=worker, ticket=ticket)
    assert result.exit_code == 1, result.stdout
    assert json.loads(result.stdout)["automatic_retry"] is False
    assert case.fake.calls == case.fake.predict_calls == []
    assert not (case.root / "worker-runs").exists()


def test_scope_drift_after_started_is_preserved_without_loading_model(external_case, monkeypatch):
    import chem_compute_core.engine_worker as module

    case = external_case
    worker, ticket = _scoped(case)
    original = module.publish_new_bytes

    def publish(path, content):
        result = original(path, content)
        if path.name == "started.json":
            target = case.scope.with_name("preserved-store")
            case.scope.rename(target)
            case.scope.symlink_to(target, target_is_directory=True)
        return result

    monkeypatch.setattr(module, "publish_new_bytes", publish)
    result = BASE["_invoke"](case, worker=worker, ticket=ticket)
    assert result.exit_code == 1, result.stdout
    assert case.fake.calls == case.fake.predict_calls == []
    run_dir = BASE["_run_dir"](case)
    assert (run_dir / "started.json").is_file()
    assert (run_dir / "failed.json").is_file()
    assert not (run_dir / "artifact_bundle.json").exists()


def test_saved_external_predictions_reopen_without_model_import_or_writes(
    external_case, monkeypatch
):
    case = external_case
    monkeypatch.setattr(
        type(case.store), "write", lambda *args: pytest.fail("candidate/recovery wrote store")
    )
    _, _, ranking, bridge = _run_and_rank(case)
    state = case.worker.project_root / "replay-state.json"
    state.write_text(ranking.model_dump_json())
    script = case.worker.project_root / "replay.py"
    script.write_text("""import importlib.abc, json, sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"sklearn", "skops"}:
            raise AssertionError("model import during readonly recovery")
sys.meta_path.insert(0, NoModels())
import chem_compute_ml as ml
from chem_compute_core.contracts import ArtifactBundle
from chem_compute_core.engine_worker import WorkerExecutionRequest, worker_request_sha256
from chem_compute_core.local_engine_files import verify_artifact_file
from chem_compute_ops.worker_artifact_reader import LocalWorkerArtifactReader
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *args: (_ for _ in ()).throw(AssertionError("store write"))
run_dir=Path(sys.argv[1])
start=json.loads((run_dir/"started.json").read_bytes())
request=WorkerExecutionRequest.model_validate_json(json.dumps(start["request"]))
assert worker_request_sha256(request)==start["request_sha256"]
bundle=ArtifactBundle.model_validate_json((run_dir/"artifact_bundle.json").read_bytes())
artifacts={a.role:a for a in bundle.artifacts}
receipt=ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(verify_artifact_file(artifacts["ml_candidate_inference_receipt"]).read_bytes())
profile=receipt.request.restoration_request.handoff_receipt.request.validation_receipt.request.archive_request.profile
store=LocalWorkerArtifactReader(profile,project_root=request.project_root,artifact_read_root=request.artifact_read_root)
imported=ml.import_ml_random_forest_candidate_inference(receipt,artifacts["raw_output"],artifact_store=store)
ranking=ml.MlActiveLearningBridgeRequest.model_validate_json(Path(sys.argv[2]).read_bytes())
assert ranking.candidate_predictions==imported
print(ml.build_ml_active_learning_bridge(ranking).model_dump_json())
""")
    before = {
        str(p): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in case.root.parent.rglob("*")
        if p.is_file()
    }
    completed = subprocess.run(
        [sys.executable, str(script), str(BASE["_run_dir"](case)), str(state)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == bridge.model_dump(mode="json")
    assert before == {
        str(p): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in case.root.parent.rglob("*")
        if p.is_file()
    }
    worker, ticket = _scoped(case)
    calls, predictions = list(case.fake.calls), list(case.fake.predict_calls)
    assert BASE["_invoke"](case, worker=worker, ticket=ticket).exit_code == 1
    assert case.fake.calls == calls and case.fake.predict_calls == predictions
