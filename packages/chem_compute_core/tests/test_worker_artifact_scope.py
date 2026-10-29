"""Explicit artifact scope is part of the original command and checked before work."""

import json
import runpy
from hashlib import sha256
from pathlib import Path

import chem_compute_core.engine_worker as worker
import pytest

BASE = runpy.run_path(str(Path(__file__).with_name("test_engine_worker.py")))


@pytest.fixture
def case(tmp_path, monkeypatch):
    return BASE["case"].__wrapped__(tmp_path, monkeypatch)


def test_original_absent_and_null_scope_keep_original_v1_hash(case):
    request = case[0]
    original = request.model_dump(mode="json")
    original.pop("artifact_read_root")
    expected = sha256(worker._canonical(original)).hexdigest()
    restored = worker.WorkerExecutionRequest.model_validate_json(json.dumps(original))
    assert worker.worker_request_sha256(restored) == expected
    assert worker.worker_request_sha256(request) == expected


def test_scope_changes_exact_command_and_requires_original_gate(case):
    request, ticket, registry, _, events, root, run_dir = case
    scope = root / "artifacts"
    scope.mkdir()
    declared = request.model_copy(update={"artifact_read_root": scope})
    assert worker.worker_command_descriptor(declared) != worker.worker_command_descriptor(request)
    with pytest.raises(ValueError, match="worker_authorization_denied"):
        worker.execute_engine_workload(declared, ticket=ticket, registry=registry)
    assert events == [] and not run_dir.exists()
    ticket = ticket.model_copy(
        update={"allowed_commands": [worker.worker_command_descriptor(declared)]}
    )
    worker.execute_engine_workload(declared, ticket=ticket, registry=registry)
    saved = json.loads((run_dir / "started.json").read_bytes())
    assert saved["request"]["artifact_read_root"] == str(scope)
    assert saved["request_sha256"] == worker.worker_request_sha256(declared)


def test_uri_scope_never_applies_to_native_dataset_source(case):
    request, _, _, _, _, root, _ = case
    scope = root / "artifacts"
    scope.mkdir()
    artifact = scope / "synthetic.json"
    artifact.write_bytes(b"{}")
    worker.validate_worker_payload_paths(
        {"nested": [{"uri": artifact.as_uri()}]},
        project_root=request.project_root,
        artifact_read_root=scope,
    )
    with pytest.raises(ValueError, match="worker_input_outside_project"):
        worker.validate_worker_payload_paths(
            {"nested": [{"source_path": str(artifact)}]},
            project_root=request.project_root,
            artifact_read_root=scope,
        )


@pytest.mark.parametrize(
    "kind", ["outside", "missing", "file", "relative", "parent", "symlink", "source", "broad"]
)
def test_invalid_scope_never_calls_plugin_or_claims_attempt(case, monkeypatch, kind):
    request, ticket, registry, _, events, root, run_dir = case
    scope = root / "artifacts"
    scope.mkdir()
    if kind == "outside":
        scope = request.project_root
    elif kind == "missing":
        scope = root / "missing"
    elif kind == "file":
        scope = root / "file"
        scope.write_bytes(b"not a directory")
    elif kind == "relative":
        scope = Path("artifacts")
    elif kind == "parent":
        scope = root / ".." / root.name / "artifacts"
    elif kind == "symlink":
        alias = root / "alias"
        alias.symlink_to(scope, target_is_directory=True)
        scope = alias
    else:
        scope = Path(worker.__file__).resolve().parent if kind == "source" else Path("/")
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(scope))
    request = request.model_copy(update={"artifact_read_root": scope})
    ticket = ticket.model_copy(
        update={"allowed_commands": [worker.worker_command_descriptor(request)]}
    )
    with pytest.raises((ValueError, OSError)):
        worker.execute_engine_workload(request, ticket=ticket, registry=registry)
    assert events == [] and not run_dir.exists()


@pytest.mark.parametrize("kind", ["symlink", "environment"])
def test_scope_is_rechecked_after_preflight_before_claim(case, monkeypatch, kind):
    request, ticket, registry, engine, events, root, run_dir = case
    scope = root / "artifacts"
    scope.mkdir()
    original = engine.prepare_worker_workload

    def prepare(req):
        result = original(req)
        if kind == "symlink":
            target = root / "original"
            scope.rename(target)
            scope.symlink_to(target, target_is_directory=True)
        else:
            monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(request.project_root))
        return result

    engine.prepare_worker_workload = prepare
    request = request.model_copy(update={"artifact_read_root": scope})
    ticket = ticket.model_copy(
        update={"allowed_commands": [worker.worker_command_descriptor(request)]}
    )
    with pytest.raises(ValueError):
        worker.execute_engine_workload(request, ticket=ticket, registry=registry)
    assert events == ["prepare"] and not run_dir.exists()
