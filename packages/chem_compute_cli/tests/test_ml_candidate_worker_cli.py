"""Candidate worker entrypoint exercised with synthetic archives and fake trees."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_cli.main import app
from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.contracts import ArtifactBundle
from chem_compute_core.engine_worker import WorkerExecutionRequest, worker_command_descriptor
from typer.testing import CliRunner

HELPERS = runpy.run_path(
    str(
        Path(__file__).parents[2]
        / "chem_compute_ml/tests/test_random_forest_candidate_inference.py"
    )
)


@pytest.fixture
def candidate_worker_case(tmp_path, monkeypatch, request):
    restoration = HELPERS["restoration_case"].__wrapped__(
        tmp_path, monkeypatch, SimpleNamespace(param=getattr(request, "param", None))
    )
    inference, case, fake = HELPERS["inference_case"].__wrapped__(
        restoration, tmp_path, monkeypatch
    )
    resources = {
        "cpu_cores": 1,
        "memory_gb": 1.0,
        "max_walltime_minutes": 1,
        "max_output_bytes": 2_000_000,
    }
    task_id, profile_id = "task.synthetic.candidate-worker", "profile.synthetic.candidate-worker"
    worker = WorkerExecutionRequest.model_validate_json(
        json.dumps(
            {
                "contract_version": "chem_compute_core.engine_worker.v1",
                "engine_id": "ml.default",
                "workload_kind": "random_forest_candidate_inference.v1",
                "task_id": task_id,
                "run_id": inference.inference_run_id,
                "runner_profile_id": profile_id,
                "project_root": str(tmp_path),
                "resources": resources,
                "payload": {
                    "contract_version": "chem_compute_ml.candidate_inference_workload.v1",
                    "producer_ref": task_id,
                    "runner_profile_id": profile_id,
                    "resources": resources,
                    "inference_request": inference.model_dump(mode="json"),
                },
            }
        )
    )
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="TEST-AUTH-0409",
        approval_decision_ref="synthetic.approval",
        side_effect_level=SideEffectLevel.P4,
        allowed_actions=["run.execute"],
        runner_profile_refs=[profile_id],
        allowed_commands=[worker_command_descriptor(worker)],
        resource_limits={
            "max_cpus": 1,
            "max_memory_gb": 1.0,
            "max_walltime_minutes": 1,
            "max_storage_gb": 1.0,
        },
        stop_conditions=["stop on failure"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    root = tmp_path / "worker-evidence"
    root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(root))
    return SimpleNamespace(
        worker=worker, ticket=ticket, root=root, inference=inference, case=case, fake=fake
    )


def _invoke(case, *, worker=None, ticket=None):
    worker_path, ticket_path = case.root.parent / "request.json", case.root.parent / "ticket.json"
    worker_path.write_text((worker or case.worker).model_dump_json())
    ticket_path.write_text((ticket or case.ticket).model_dump_json())
    return CliRunner().invoke(
        app,
        [
            "worker",
            "execute",
            "--request-file",
            str(worker_path),
            "--authorization-file",
            str(ticket_path),
        ],
    )


def _run_dir(case):
    return case.root / "worker-runs" / sha256(case.worker.run_id.encode()).hexdigest()


@pytest.mark.parametrize("candidate_worker_case", [None, "electrochemical"], indirect=True)
def test_command_generates_original_importable_predictions(candidate_worker_case, monkeypatch):
    from chem_compute_core.local_engine_files import local_reference_path

    import chem_compute_ml as ml

    case = candidate_worker_case
    import chem_compute_ml.random_forest_candidate_inference as inference_module

    restore = inference_module._restore_verified_context

    def check_started(*args, **kwargs):
        record = json.loads((_run_dir(case) / "started.json").read_text())
        assert record["request_sha256"] == worker_command_descriptor(case.worker).split()[-1]
        assert record["authorization"]["action"] == "run.execute"
        return restore(*args, **kwargs)

    monkeypatch.setattr(inference_module, "_restore_verified_context", check_started)
    training_calls = list(case.case[4])
    result = _invoke(case)
    assert result.exit_code == 0, result.stdout
    execution = json.loads(result.stdout)["worker_execution_status"]
    assert execution["resource_limits_source"] == "caller_declaration"
    assert execution["resource_isolation_status"] == "unverified"
    assert execution["resource_limits_enforced"] is False
    assert execution["enforcement_receipt_present"] is False
    assert execution["workload_started"] is True
    assert execution["task_exit_status"] == "returned"
    assert execution["output_capacity_check"] == "post_generation_pass"
    assert set(execution["artifact_roles"]) == {
        "ml_candidate_inference_receipt",
        "raw_output",
    }
    assert execution["artifact_sha256s"] == [
        artifact["sha256"] for artifact in json.loads(result.stdout)["artifacts"]
    ]
    assert execution["artifact_bundle_written"] is True
    assert execution["model_recovery_status"] == "not_assessed"
    assert execution["independent_evaluation_status"] == "not_verified"
    assert execution["scientifically_qualified"] is False
    assert execution["production_eligible"] is False
    assert execution["production_claim_eligible"] is False
    assert execution["cleanup_status"] == "retained_for_reconciliation"
    bundle = ArtifactBundle.model_validate_json(result.stdout)
    assert len(bundle.artifacts) == 2
    by_role = {artifact.role: artifact for artifact in bundle.artifacts}
    receipt = ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(
        local_reference_path(by_role["ml_candidate_inference_receipt"].uri).read_bytes()
    )
    imported = ml.import_ml_random_forest_candidate_inference(
        receipt, by_role["raw_output"], artifact_store=case.case[3]
    )
    bridge = ml.build_ml_active_learning_bridge(
        HELPERS["HANDOFF"]["_ranking"](case.inference.restoration_request.handoff_receipt, imported)
    )
    assert bridge.campaign_task_proposals
    assert receipt.receipt_sha256 in imported.source_refs
    assert len(case.fake.predict_calls) == receipt.restoration_receipt.tree_count
    assert case.case[4] == training_calls
    assert receipt.model_execution_verified is receipt.uncertainty_calibrated is False
    assert imported.request.evaluation_receipt.request.dataset_snapshot.group_columns
    assert len({a.artifact_id for a in bundle.artifacts}) == 2
    assert (
        json.loads((_run_dir(case) / "started.json").read_text())["resource_limits_enforced"]
        is False
    )


def _modified_worker(case, modify):
    data = case.worker.model_dump(mode="json")
    modify(data)
    worker = WorkerExecutionRequest.model_validate_json(json.dumps(data))
    ticket = case.ticket.model_copy(
        update={"allowed_commands": [worker_command_descriptor(worker)]}
    )
    return worker, ticket


@pytest.mark.parametrize(
    "kind", ["action", "command", "profile", "cpu", "memory", "walltime", "storage", "expired"]
)
def test_missing_authority_never_reads_model_or_predicts(candidate_worker_case, monkeypatch, kind):
    case = candidate_worker_case
    import chem_compute_ops.worker_artifact_reader as reader

    factories = []

    def forbidden(*args, **kwargs):
        factories.append((args, kwargs))
        raise AssertionError("artifact port constructed before authorization")

    monkeypatch.setattr(reader, "LocalWorkerArtifactReader", forbidden)
    updates = {
        "action": {"allowed_actions": ["queue.enqueue"]},
        "command": {"allowed_commands": ["different command"]},
        "profile": {"runner_profile_refs": ["other.profile"]},
        "expired": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)},
    }
    if kind not in updates:
        key = {
            "cpu": "max_cpus",
            "memory": "max_memory_gb",
            "walltime": "max_walltime_minutes",
            "storage": "max_storage_gb",
        }[kind]
        updates[kind] = {"resource_limits": {**case.ticket.resource_limits, key: 0}}
    ticket = case.ticket.model_copy(update=updates[kind])
    result = _invoke(case, ticket=ticket)
    assert result.exit_code == 1
    assert json.loads(result.stdout)["automatic_retry"] is False
    assert case.fake.calls == case.fake.predict_calls == []
    assert factories == []
    assert not list(case.root.iterdir())


def test_missing_runtime_read_port_cannot_load_model(candidate_worker_case):
    from chem_compute_core.engine_worker import execute_engine_workload

    from chem_compute_campaign import build_builtin_plugin_registry

    case = candidate_worker_case
    with pytest.raises(ValueError, match="ml_worker_artifact_reader_required"):
        execute_engine_workload(
            case.worker, ticket=case.ticket, registry=build_builtin_plugin_registry()
        )
    assert case.fake.calls == case.fake.predict_calls == []
    assert not list(case.root.iterdir())


@pytest.mark.parametrize(
    "kind",
    [
        "task",
        "run",
        "profile",
        "budget",
        "output-budget",
        "feature-budget",
        "tree-budget",
        "pool-hash",
        "profile-root",
    ],
)
def test_preflight_rejects_mismatched_input_before_model_load(candidate_worker_case, kind):
    case = candidate_worker_case

    def modify(data):
        payload = data["payload"]
        inference = payload["inference_request"]
        if kind == "task":
            payload["producer_ref"] = "different.task"
        elif kind == "run":
            inference["inference_run_id"] = "different.run"
        elif kind == "profile":
            payload["runner_profile_id"] = "different.profile"
        elif kind == "budget":
            payload["resources"]["cpu_cores"] = 2
        elif kind == "output-budget":
            inference["max_prediction_bytes"] = data["resources"]["max_output_bytes"]
        elif kind in {"feature-budget", "tree-budget"}:
            inference[
                "max_feature_values" if kind == "feature-budget" else "max_tree_prediction_values"
            ] = 1
        elif kind == "pool-hash":
            inference["pool_artifact"]["sha256"] = "0" * 64
        else:
            profile = inference["restoration_request"]["handoff_receipt"]["request"][
                "validation_receipt"
            ]["request"]["archive_request"]["profile"]
            profile["base_uri"] = "file://" + str(case.root.parent.parent)

    worker, ticket = _modified_worker(case, modify)
    result = _invoke(case, worker=worker, ticket=ticket)
    assert result.exit_code == 1
    assert case.fake.calls == case.fake.predict_calls == []
    assert not list(case.root.iterdir())


@pytest.mark.parametrize(
    "kind", ["narrow-project", "pool-symlink", "pool-changed", "missing-evidence"]
)
def test_scope_and_source_fail_before_execution(candidate_worker_case, monkeypatch, kind):
    from chem_compute_core.local_engine_files import local_reference_path

    case = candidate_worker_case
    worker, ticket = case.worker, case.ticket
    path = local_reference_path(case.inference.pool_artifact.uri)
    if kind == "narrow-project":
        subdir = case.root.parent / "narrow-project"
        subdir.mkdir()
        worker, ticket = _modified_worker(case, lambda data: data.update(project_root=str(subdir)))
    elif kind == "pool-symlink":
        other = path.with_name("copied-pool.csv")
        other.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(other)
    elif kind == "pool-changed":
        path.write_bytes(path.read_bytes() + b"extra,wrong,row\n")
    else:
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    result = _invoke(case, worker=worker, ticket=ticket)
    assert result.exit_code == 1
    assert case.fake.calls == case.fake.predict_calls == []
    assert not list(case.root.iterdir())


@pytest.mark.parametrize("stage", ["predict", "publish"])
def test_failed_attempt_retains_evidence_and_cannot_execute_again(
    candidate_worker_case, monkeypatch, stage
):
    case = candidate_worker_case
    if stage == "predict":

        def fail(*_):
            raise RuntimeError("synthetic failure; diagnostic must stay private")

        case.fake.outputs = fail
    else:
        import chem_compute_core.engine_worker as worker

        publish = worker.publish_new_bytes

        def fail(path, content):
            if path.name == "candidate-predictions.json":
                raise OSError("synthetic second output publication failure")
            return publish(path, content)

        monkeypatch.setattr(worker, "publish_new_bytes", fail)
    result = _invoke(case)
    assert result.exit_code == 1
    failure_response = json.loads(result.stdout)
    assert failure_response["resource_isolation_status"] == "unverified"
    assert failure_response["resource_limits_enforced"] is False
    assert failure_response["enforcement_receipt_present"] is False
    assert failure_response["production_eligible"] is False
    assert failure_response["attempt_state"] == "failed_recorded"
    assert "synthetic failure" not in result.stdout
    assert (_run_dir(case) / "started.json").is_file()
    assert (_run_dir(case) / "failed.json").is_file()
    status = json.loads((_run_dir(case) / "failed.json").read_bytes())[
        "worker_execution_status"
    ]
    assert status["resource_isolation_status"] == "unverified"
    assert status["enforcement_receipt_present"] is False
    assert status["task_exit_status"] == ("raised" if stage == "predict" else "returned")
    assert status["cleanup_status"] == "retained_for_reconciliation"
    assert not (_run_dir(case) / "artifact_bundle.json").exists()
    if stage == "publish":
        assert (_run_dir(case) / "candidate-inference.json").is_file()
    before = {p.name: p.read_bytes() for p in _run_dir(case).iterdir()}
    calls, predicts = list(case.fake.calls), list(case.fake.predict_calls)
    assert _invoke(case).exit_code == 1
    assert before == {p.name: p.read_bytes() for p in _run_dir(case).iterdir()}
    assert case.fake.calls == calls and case.fake.predict_calls == predicts


@pytest.mark.parametrize("candidate_worker_case", [None, "electrochemical"], indirect=True)
def test_saved_bundle_reopens_in_new_source_process_without_models(candidate_worker_case):
    from chem_compute_core.local_engine_files import local_reference_path

    import chem_compute_ml as ml

    case = candidate_worker_case
    result = _invoke(case)
    assert result.exit_code == 0, result.stdout
    bundle = ArtifactBundle.model_validate_json(result.stdout)
    by_role = {a.role: a for a in bundle.artifacts}
    receipt = ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(
        local_reference_path(by_role["ml_candidate_inference_receipt"].uri).read_bytes()
    )
    imported = ml.import_ml_random_forest_candidate_inference(
        receipt, by_role["raw_output"], artifact_store=case.case[3]
    )
    ranking = HELPERS["HANDOFF"]["_ranking"](
        case.inference.restoration_request.handoff_receipt, imported
    )
    expected = ml.build_ml_active_learning_bridge(ranking).model_dump(mode="json")
    state = case.root.parent / "replay-state.json"
    state.write_text(
        json.dumps(
            {
                "profile": case.case[3].profile.model_dump(mode="json"),
                "ranking": ranking.model_dump(mode="json"),
            }
        )
    )
    script = case.root.parent / "replay.py"
    script.write_text("""import importlib.abc, json, sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"sklearn", "skops"}:
            raise AssertionError("model import during recovery")
sys.meta_path.insert(0, NoModels())
import chem_compute_ml as ml
from chem_compute_core import ObjectStoreProfile
from chem_compute_core.contracts import ArtifactBundle
from chem_compute_core.local_engine_files import verify_artifact_file
from chem_compute_ops import LocalArtifactStoreAdapter
state=json.loads(Path(sys.argv[1]).read_text())
bundle=ArtifactBundle.model_validate_json(Path(sys.argv[2]).read_text())
artifacts={a.role:a for a in bundle.artifacts}
receipt=ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(verify_artifact_file(artifacts["ml_candidate_inference_receipt"]).read_bytes())
store=LocalArtifactStoreAdapter(ObjectStoreProfile.model_validate_json(json.dumps(state["profile"])))
imported=ml.import_ml_random_forest_candidate_inference(receipt,artifacts["raw_output"],artifact_store=store)
ranking=ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(state["ranking"]))
assert ranking.candidate_predictions==imported
print(ml.build_ml_active_learning_bridge(ranking).model_dump_json())
""")
    before = {
        p: (p.read_bytes(), p.stat().st_mtime_ns)
        for p in case.root.parent.rglob("*")
        if p.is_file()
    }
    calls, predicts = list(case.fake.calls), list(case.fake.predict_calls)
    completed = subprocess.run(
        [sys.executable, str(script), str(state), str(_run_dir(case) / "artifact_bundle.json")],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=case.root.parent,
        text=True,
        capture_output=True,
        timeout=45,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == expected
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns)
        for p in case.root.parent.rglob("*")
        if p.is_file()
    }
    assert case.fake.calls == calls and case.fake.predict_calls == predicts
    assert _invoke(case).exit_code == 1
    assert case.fake.calls == calls and case.fake.predict_calls == predicts
