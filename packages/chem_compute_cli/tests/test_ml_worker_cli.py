"""Explicit worker command exercised only with synthetic model backends."""

from __future__ import annotations

import importlib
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
from click import unstyle
from typer.testing import CliRunner

HELPERS = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_ml/tests/test_random_forest_archive.py")
)


@pytest.fixture
def worker_case(tmp_path, monkeypatch, request):
    if getattr(request, "param", None) == "electrochemical":
        validation_helpers = runpy.run_path(
            str(
                Path(__file__).parents[2] / "chem_compute_ml/tests/test_random_forest_validation.py"
            )
        )
        *_, calls, spec = validation_helpers["validation_case"].__wrapped__(
            tmp_path, monkeypatch, SimpleNamespace(param="electrochemical")
        )
        archive = importlib.import_module("chem_compute_ml.random_forest_archive")
    else:
        archive, _, spec, calls = HELPERS["archive_case"].__wrapped__(tmp_path, monkeypatch)
    import chem_compute_ml as ml

    manifest = spec.training_request.manifest
    preparation = manifest.request.training_preparation.model_copy(
        update={
            "metrics": ["mae", "rmse"],
            "metric_directions": {},
            "benchmark_metric_targets": {},
        }
    )
    manifest = ml.compile_ml_training_manifest(
        manifest.request.model_copy(update={"training_preparation": preparation})
    )
    spec = spec.model_copy(
        update={"training_request": spec.training_request.model_copy(update={"manifest": manifest})}
    )
    calls.clear()
    profile = spec.training_request.manifest.request.training_preparation.resource_profile
    request = WorkerExecutionRequest.model_validate_json(
        json.dumps(
            {
                "contract_version": "chem_compute_core.engine_worker.v1",
                "engine_id": "ml.default",
                "workload_kind": "random_forest_training_archive.v1",
                "task_id": spec.producer_ref,
                "run_id": spec.training_run_id,
                "runner_profile_id": profile.profile_id,
                "project_root": str(tmp_path),
                "resources": {
                    "cpu_cores": profile.cpu_cores,
                    "memory_gb": profile.memory_gb,
                    "max_walltime_minutes": profile.max_walltime_minutes,
                    "max_output_bytes": spec.max_archive_bytes,
                },
                "payload": spec.model_dump(mode="json"),
            }
        )
    )
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="TEST-AUTH-0408",
        approval_decision_ref="synthetic.approval",
        side_effect_level=SideEffectLevel.P4,
        allowed_actions=["run.execute"],
        runner_profile_refs=[profile.profile_id],
        allowed_commands=[worker_command_descriptor(request)],
        resource_limits={
            "max_cpus": profile.cpu_cores,
            "max_memory_gb": profile.memory_gb,
            "max_walltime_minutes": profile.max_walltime_minutes,
            "max_storage_gb": 1.0,
        },
        target_environment="local",
        stop_conditions=["stop on error or budget exhaustion"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    root = tmp_path / "evidence"
    root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(root))
    return request, ticket, root, calls, archive


def _invoke(case, *, request=None, ticket=None):
    original, original_ticket, root, _, _ = case
    request = request or original
    ticket = ticket or original_ticket
    request_path = root.parent / "worker-request.json"
    ticket_path = root.parent / "worker-ticket.json"
    request_path.write_text(request.model_dump_json())
    ticket_path.write_text(ticket.model_dump_json())
    return CliRunner().invoke(
        app,
        [
            "worker",
            "execute",
            "--request-file",
            str(request_path),
            "--authorization-file",
            str(ticket_path),
        ],
    )


def _run_dir(case):
    return case[2] / "worker-runs" / sha256(case[0].run_id.encode()).hexdigest()


def test_unified_cli_exposes_explicit_worker_command():
    result = CliRunner().invoke(app, ["worker", "execute", "--help"])
    assert result.exit_code == 0, result.output
    assert "--request-file" in unstyle(result.output)
    assert "--authorization-file" in unstyle(result.output)


def test_inspect_emits_exact_scope_without_source_reads_or_execution(worker_case, monkeypatch):
    request = worker_case[0]
    source = Path(
        request.payload["training_request"]["manifest"]["request"]["training_preparation"][
            "input_preview"
        ]["dataset_snapshot"]["source_hashes"][0]["source_path"]
    )
    source.unlink()
    request_path = worker_case[2].parent / "inspect-request.json"
    request_path.write_text(request.model_dump_json())
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    result = CliRunner().invoke(app, ["worker", "inspect", "--request-file", str(request_path)])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["command_descriptor"] == worker_command_descriptor(request)
    assert data["execution_preflight_performed"] is False
    assert data["model_executed"] is False
    assert data["resource_limits_source"] == "caller_declaration"
    assert data["resource_isolation_status"] == "unverified"
    assert data["resource_limits_enforced"] is False
    assert data["enforcement_receipt_present"] is False
    assert data["cpu_limit_enforced"] is False
    assert data["memory_limit_enforced"] is False
    assert data["walltime_limit_enforced"] is False
    assert data["storage_limit_enforced"] is False
    assert data["timeout_enforced"] is False
    assert data["oom_enforced"] is False
    assert data["subprocess_exit_code_observed"] is False
    assert data["output_capacity_enforcement"] == "post_generation_application_check"
    assert data["output_capacity_scope"] == "generated_artifact_bytes_only"
    assert data["production_eligible"] is False
    assert data["production_claim_eligible"] is False
    assert data["scientifically_qualified"] is False
    assert (
        data["requested_resources"]["max_storage_gb"]
        == (request.resources.max_output_bytes + 4_000_000) / 1_000_000_000
    )
    assert not worker_case[3]
    assert not list(worker_case[2].iterdir())


@pytest.mark.parametrize("worker_case", [None, "electrochemical"], indirect=True)
def test_command_runs_original_training_archives_and_parses_output(worker_case, monkeypatch):
    from chem_compute_ml.plugin import MlEngine

    worker = importlib.import_module("chem_compute_ml.training_worker")
    original = worker.fit_ml_random_forest

    def verify_started(request):
        start = json.loads((_run_dir(worker_case) / "started.json").read_bytes())
        assert start["authorization"]["action"] == "run.execute"
        assert start["authorization"]["command"] == worker_command_descriptor(worker_case[0])
        assert start["resource_limits_enforced"] is False
        return original(request)

    monkeypatch.setattr(worker, "fit_ml_random_forest", verify_started)
    result = _invoke(worker_case)
    assert result.exit_code == 0, (result.output, result.exception)
    response = json.loads(result.stdout)
    execution = response["worker_execution_status"]
    assert execution["resource_limits_source"] == "caller_declaration"
    assert execution["resource_isolation_status"] == "unverified"
    assert execution["resource_limits_enforced"] is False
    assert execution["enforcement_receipt_present"] is False
    assert execution["cpu_limit_enforced"] is False
    assert execution["memory_limit_enforced"] is False
    assert execution["walltime_limit_enforced"] is False
    assert execution["storage_limit_enforced"] is False
    assert execution["timeout_enforced"] is False
    assert execution["oom_enforced"] is False
    assert execution["subprocess_exit_code_observed"] is False
    assert execution["workload_started"] is True
    assert execution["task_exit_status"] == "returned"
    assert execution["output_capacity_check"] == "post_generation_pass"
    assert execution["artifact_roles"] == ["ml_training_archive"]
    assert execution["artifact_sha256s"] == [response["artifacts"][0]["sha256"]]
    assert execution["artifact_bundle_written"] is True
    assert execution["model_recovery_status"] == "not_assessed"
    assert execution["independent_evaluation_status"] == "not_verified"
    assert execution["scientifically_qualified"] is False
    assert execution["production_eligible"] is False
    assert execution["production_claim_eligible"] is False
    assert execution["cleanup_status"] == "retained_for_reconciliation"
    bundle = ArtifactBundle.model_validate_json(result.stdout)
    artifact = bundle.artifacts[0]
    assert artifact.producer_ref == worker_case[0].task_id
    assert artifact.producing_run_id == worker_case[0].run_id
    assert [call[0] for call in worker_case[3]] == ["fit", "predict", "serialize"]
    assert json.loads((_run_dir(worker_case) / "artifact_bundle.json").read_text()) == json.loads(
        result.stdout
    )
    engine = MlEngine()
    parsed = engine.parse(bundle)
    analysis = engine.analyze(parsed)
    assert parsed.parser_id == "ml.collected_training.v1"
    assert analysis.summary["scientifically_qualified"] is False
    assert analysis.summary["training_archives"]
    summary = analysis.summary["training_archives"][0]
    snapshot = worker_case[0].payload["training_request"]["manifest"]["request"][
        "training_preparation"
    ]["input_preview"]["dataset_snapshot"]
    assert summary["group_columns"] == snapshot["group_columns"]
    assert summary["metrics"]["mae"] == summary["metrics"]["rmse"]


@pytest.mark.parametrize("worker_case", [None, "electrochemical"], indirect=True)
def test_completed_bundle_is_readable_in_fresh_process_without_model_libraries(worker_case):
    result = _invoke(worker_case)
    assert result.exit_code == 0, result.output
    code = """
import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}:
            raise AssertionError("model library imported during read-only recovery")
sys.meta_path.insert(0,NoModels())
from chem_compute_core.contracts import ArtifactBundle
from chem_compute_ml.plugin import MlEngine
bundle=ArtifactBundle.model_validate_json(Path(sys.argv[1]).read_bytes())
engine=MlEngine()
parsed=engine.parse(bundle)
print(engine.analyze(parsed).model_dump_json())
"""
    completed = subprocess.run(
        [sys.executable, "-c", code, str(_run_dir(worker_case) / "artifact_bundle.json")],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=worker_case[2].parent,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    restored = json.loads(completed.stdout)
    assert restored["summary"]["analysis_scope"] == "collected_training_validation"
    assert restored["summary"]["scientifically_qualified"] is False


def test_second_invocation_does_not_retrain_or_overwrite(worker_case):
    assert _invoke(worker_case).exit_code == 0
    before = {p.name: p.read_bytes() for p in _run_dir(worker_case).iterdir()}
    count = len(worker_case[3])
    result = _invoke(worker_case)
    assert result.exit_code == 1
    failure = json.loads(result.stdout)
    assert failure["automatic_retry"] is False
    assert failure["attempt_state"] == "existing_artifact_bundle_requires_reconciliation"
    assert failure["artifact_bundle_written"] is True
    assert failure["resource_isolation_status"] == "unverified"
    assert failure["production_eligible"] is False
    assert len(worker_case[3]) == count
    assert before == {p.name: p.read_bytes() for p in _run_dir(worker_case).iterdir()}


def test_interrupted_attempt_is_reported_unknown_and_not_replayed(worker_case):
    run_dir = _run_dir(worker_case)
    run_dir.mkdir(parents=True)
    (run_dir / "started.json").write_text("{}")
    (run_dir / "execution_started.json").write_text(
        json.dumps(
            {
                "task_exit_status": "unknown",
                "output_capacity_check": "not_reached",
            }
        )
    )
    result = _invoke(worker_case)
    assert result.exit_code == 1
    failure = json.loads(result.stdout)
    assert failure["attempt_state"] == "execution_started_outcome_unknown"
    assert failure["workload_started"] is True
    assert failure["task_exit_status"] == "unknown"
    assert failure["artifact_bundle_written"] is False
    assert failure["resource_isolation_status"] == "unverified"
    assert failure["cleanup_status"] == "retained_for_reconciliation"
    assert worker_case[3] == []


def test_status_observation_does_not_follow_symlinked_worker_runs_root(worker_case):
    request = worker_case[0]
    evidence_root = worker_case[2]
    outside_root = evidence_root.parent / "outside-worker-runs"
    outside_run = outside_root / sha256(request.run_id.encode()).hexdigest()
    outside_run.mkdir(parents=True)
    (outside_run / "artifact_bundle.json").write_text(
        json.dumps(
            {
                "worker_execution_status": {
                    "workload_started": True,
                    "task_exit_status": "returned",
                    "artifact_bundle_written": True,
                    "cleanup_status": "outside_evidence_root",
                }
            }
        )
    )
    (evidence_root / "worker-runs").symlink_to(outside_root, target_is_directory=True)

    result = _invoke(worker_case)

    assert result.exit_code == 1
    failure = json.loads(result.stdout)
    assert failure["attempt_state"] == "unknown"
    assert failure["workload_started"] is False
    assert failure["task_exit_status"] == "unknown"
    assert failure["artifact_bundle_written"] is False
    assert failure["cleanup_status"] == "unknown"
    assert worker_case[3] == []


@pytest.mark.parametrize(
    "kind",
    [
        "action",
        "command",
        "profile",
        "environment",
        "expiry",
        "stop",
        "level",
        "cpu",
        "memory",
        "walltime",
        "storage",
        "nan",
    ],
)
def test_denied_ticket_never_constructs_model_or_creates_attempt(worker_case, kind):
    ticket = worker_case[1].model_dump()
    updates = {
        "action": {"allowed_actions": ["run.observe"]},
        "command": {"allowed_commands": ["unrelated command"]},
        "profile": {"runner_profile_refs": ["other.profile"]},
        "environment": {"target_environment": "other"},
        "expiry": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)},
        "stop": {"stop_conditions": []},
        "level": {"side_effect_level": SideEffectLevel.P0},
    }
    ticket.update(updates.get(kind, {}))
    if kind in {"cpu", "memory", "walltime", "storage", "nan"}:
        key = {
            "cpu": "max_cpus",
            "memory": "max_memory_gb",
            "walltime": "max_walltime_minutes",
            "storage": "max_storage_gb",
            "nan": "max_cpus",
        }[kind]
        ticket["resource_limits"][key] = 0 if kind != "nan" else float("nan")
    result = _invoke(worker_case, ticket=AuthorizationTicketModel.model_validate(ticket))
    assert result.exit_code == 1, result.output
    failure = json.loads(result.stdout)
    assert failure["attempt_state"] == "not_started"
    assert failure["cleanup_status"] == "not_applicable_no_attempt"
    assert not worker_case[3]
    assert not list(worker_case[2].iterdir())


@pytest.mark.parametrize(
    "kind", ["task", "run", "profile", "workload", "resources", "serialization", "metrics"]
)
def test_preparation_rejects_identity_or_contract_before_fit(worker_case, kind):
    payload = worker_case[0].model_dump(mode="json")
    if kind in {"task", "run"}:
        payload[kind + "_id"] = "other.identity"
    elif kind == "profile":
        payload["runner_profile_id"] = "other.profile"
    elif kind == "workload":
        payload["workload_kind"] = "other.kind"
    elif kind == "resources":
        payload["resources"]["cpu_cores"] += 1
    elif kind == "serialization":
        payload["payload"]["training_request"]["manifest"]["request"]["training_preparation"][
            "model_output_contract"
        ]["serialization_format"] = "joblib"
    else:
        preparation = payload["payload"]["training_request"]["manifest"]["request"][
            "training_preparation"
        ]
        preparation["metrics"] = ["unsupported_metric"]
    request = WorkerExecutionRequest.model_validate_json(json.dumps(payload))
    ticket = worker_case[1].model_copy(
        update={
            "allowed_commands": [worker_command_descriptor(request)],
            "runner_profile_refs": [request.runner_profile_id],
            "resource_limits": {
                **worker_case[1].resource_limits,
                "max_cpus": request.resources.cpu_cores,
            },
        }
    )
    result = _invoke(worker_case, request=request, ticket=ticket)
    assert result.exit_code == 1
    assert not worker_case[3]
    assert not list(worker_case[2].iterdir())


@pytest.mark.parametrize(
    "kind", ["missing-root", "symlink-root", "source-drift", "outside-project", "source-symlink"]
)
def test_invalid_scope_and_changed_sources_stop_before_training(
    worker_case, monkeypatch, tmp_path, kind
):
    request = worker_case[0]
    source = Path(
        request.payload["training_request"]["manifest"]["request"]["training_preparation"][
            "input_preview"
        ]["dataset_snapshot"]["source_hashes"][0]["source_path"]
    )
    if kind == "missing-root":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    elif kind == "symlink-root":
        link = tmp_path / "linked-evidence"
        link.symlink_to(worker_case[2], target_is_directory=True)
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(link))
    elif kind == "source-drift":
        source.write_text(source.read_text() + "\n")
    elif kind == "outside-project":
        limited = tmp_path / "other-project"
        limited.mkdir()
        request = request.model_copy(update={"project_root": limited})
    else:
        backup = source.with_suffix(".backup")
        backup.write_bytes(source.read_bytes())
        source.unlink()
        source.symlink_to(backup)
    ticket = worker_case[1].model_copy(
        update={"allowed_commands": [worker_command_descriptor(request)]}
    )
    result = _invoke(worker_case, request=request, ticket=ticket)
    assert result.exit_code == 1
    assert not worker_case[3]
    assert not list(worker_case[2].iterdir())


@pytest.mark.parametrize("stage", ["fit", "serialize"])
def test_partial_execution_is_preserved_and_never_replayed(worker_case, monkeypatch, stage):
    worker = importlib.import_module("chem_compute_ml.training_worker")

    def fail(*args):
        raise RuntimeError("private synthetic failure")

    monkeypatch.setattr(
        worker,
        "fit_ml_random_forest" if stage == "fit" else "compile_ml_random_forest_archive",
        fail,
    )
    result = _invoke(worker_case)
    assert result.exit_code == 1
    failure_response = json.loads(result.stdout)
    assert failure_response["resource_isolation_status"] == "unverified"
    assert failure_response["resource_limits_enforced"] is False
    assert failure_response["enforcement_receipt_present"] is False
    assert failure_response["production_eligible"] is False
    assert "private" not in result.stdout
    assert (_run_dir(worker_case) / "started.json").is_file()
    assert (_run_dir(worker_case) / "failed.json").is_file()
    failure = json.loads((_run_dir(worker_case) / "failed.json").read_bytes())
    status = failure["worker_execution_status"]
    assert status["resource_isolation_status"] == "unverified"
    assert status["enforcement_receipt_present"] is False
    assert status["task_exit_status"] == "raised"
    assert status["cleanup_status"] == "retained_for_reconciliation"
    assert not (_run_dir(worker_case) / "artifact_bundle.json").exists()
    before = len(worker_case[3])
    assert _invoke(worker_case).exit_code == 1
    assert len(worker_case[3]) == before
