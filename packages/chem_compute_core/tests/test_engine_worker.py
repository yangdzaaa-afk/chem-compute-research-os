"""Core worker gates and immutable evidence using an entirely synthetic plugin."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import chem_compute_core.engine_worker as worker
import pytest
from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.plugin import PluginRegistry


@pytest.fixture
def case(tmp_path, monkeypatch):
    project = tmp_path / "project"
    root = tmp_path / "evidence"
    project.mkdir()
    root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(root))
    request = worker.WorkerExecutionRequest(
        contract_version="chem_compute_core.engine_worker.v1",
        engine_id="synthetic",
        workload_kind="synthetic.v1",
        task_id="synthetic.task",
        run_id="synthetic.run",
        runner_profile_id="synthetic.profile",
        project_root=project,
        resources=worker.WorkerResourceBudget(
            cpu_cores=1, memory_gb=1.0, max_walltime_minutes=1, max_output_bytes=100
        ),
        payload={},
    )
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="TEST-AUTH-0408-core",
        approval_decision_ref="synthetic.approval",
        side_effect_level=SideEffectLevel.P4,
        allowed_actions=["run.execute"],
        runner_profile_refs=[request.runner_profile_id],
        allowed_commands=[worker.worker_command_descriptor(request)],
        resource_limits={
            "max_cpus": 1,
            "max_memory_gb": 1.0,
            "max_walltime_minutes": 1,
            "max_storage_gb": 1.0,
        },
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        stop_conditions=["stop on failure"],
    )
    events = []
    run_dir = root / "worker-runs" / sha256(request.run_id.encode()).hexdigest()

    def execute():
        events.append("execute")
        assert (run_dir / "started.json").is_file()
        return worker.EngineWorkerOutput(
            "output.json", b'{"metrics":{"mae":0.0}}', "application/json", "raw_output"
        )

    def prepare(req):
        events.append("prepare")
        assert not run_dir.exists()
        return worker.PreparedEngineWorkload(req.resources, execute)

    engine = SimpleNamespace(engine_id="synthetic", prepare_worker_workload=prepare)
    registry = PluginRegistry()
    registry.register(engine)
    return request, ticket, registry, engine, events, root, run_dir


def _execute(case, **kwargs):
    request, ticket, registry, *_ = case
    return worker.execute_engine_workload(
        kwargs.get("request", request), ticket=kwargs.get("ticket", ticket), registry=registry
    )


def test_core_uses_existing_authorization_and_publishes_complete_bundle(case):
    bundle = _execute(case)
    assert case[4] == ["prepare", "execute"]
    start = json.loads((case[6] / "started.json").read_bytes())
    status = bundle.worker_execution_status
    assert start["resource_limits_source"] == "caller_declaration"
    assert start["resource_isolation_status"] == "unverified"
    assert start["resource_limits_enforced"] is False
    assert start["enforcement_receipt_present"] is False
    assert start["production_eligible"] is False
    assert (case[6] / "execution_started.json").is_file()
    assert status.resource_isolation_status == "unverified"
    assert status.resource_limits_enforced is False
    assert status.enforcement_receipt_present is False
    assert status.cpu_limit_enforced is False
    assert status.memory_limit_enforced is False
    assert status.walltime_limit_enforced is False
    assert status.storage_limit_enforced is False
    assert status.timeout_enforced is False
    assert status.oom_enforced is False
    assert status.subprocess_exit_code_observed is False
    assert status.workload_started is True
    assert status.task_exit_status == "returned"
    assert status.output_capacity_check == "post_generation_pass"
    assert status.artifact_bundle_written is True
    assert status.artifact_roles == ("raw_output",)
    assert status.artifact_sha256s == (bundle.artifacts[0].sha256,)
    assert status.model_recovery_status == "not_assessed"
    assert status.independent_evaluation_status == "not_verified"
    assert status.scientifically_qualified is False
    assert status.production_eligible is False
    assert status.production_claim_eligible is False
    assert status.cleanup_status == "retained_for_reconciliation"
    assert (
        start["ticket_sha256"]
        == sha256(worker._canonical(case[1].model_dump(mode="json"))).hexdigest()
    )
    assert (
        start["authorization"]["requested_resources"]["max_storage_gb"] == 4_000_100 / 1_000_000_000
    )
    assert start["request_sha256"] == worker.worker_request_sha256(case[0])
    assert json.loads((case[6] / "artifact_bundle.json").read_bytes()) == bundle.model_dump(
        mode="json"
    )
    assert bundle.artifacts[0].sha256 == sha256((case[6] / "output.json").read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "kind", ["request-payload", "request-budget", "command", "future-expiry-after-prepare"]
)
def test_authority_is_checked_before_plugin_and_again_before_claim(case, kind):
    request, ticket, _, engine, events, root, _ = case
    if kind == "request-payload":
        request = request.model_copy(update={"payload": {"unrequested": True}})
    elif kind == "request-budget":
        request = request.model_copy(
            update={"resources": request.resources.model_copy(update={"cpu_cores": 2})}
        )
    elif kind == "command":
        ticket = ticket.model_copy(update={"allowed_commands": ["other"]})
    else:
        original = engine.prepare_worker_workload

        def prepare(req):
            prepared = original(req)
            # The core uses a new same-host time for its second admission.
            now = ticket.expires_at + timedelta(seconds=1)

            class LaterClock:
                @staticmethod
                def now(tz):
                    return now

            # Worker creates both authorization times itself.
            worker.datetime = LaterClock
            return prepared

        engine.prepare_worker_workload = prepare
    original_clock = worker.datetime
    try:
        with pytest.raises(ValueError, match="worker_authorization_denied"):
            _execute(case, request=request, ticket=ticket)
    finally:
        worker.datetime = original_clock
    assert "execute" not in events
    assert not list(root.iterdir())


@pytest.mark.parametrize(
    "kind", ["prepare-failure", "wrong-budget", "unknown-engine", "missing-provider"]
)
def test_preflight_failure_leaves_no_attempt(case, kind):
    request, ticket, _, engine, events, root, _ = case
    if kind == "prepare-failure":

        def fail(req):
            raise ValueError("synthetic preflight failure")

        engine.prepare_worker_workload = fail
    elif kind == "wrong-budget":
        engine.prepare_worker_workload = lambda req: worker.PreparedEngineWorkload(
            req.resources.model_copy(update={"memory_gb": 2.0}), lambda: pytest.fail("executed")
        )
    elif kind == "unknown-engine":
        request = request.model_copy(update={"engine_id": "other"})
        ticket = ticket.model_copy(
            update={"allowed_commands": [worker.worker_command_descriptor(request)]}
        )
    else:
        del engine.prepare_worker_workload
    with pytest.raises((ValueError, KeyError)):
        _execute(case, request=request, ticket=ticket)
    assert "execute" not in events
    assert not list(root.iterdir())


@pytest.mark.parametrize(
    "kind", ["escape", "reserved", "empty", "over-budget", "nonbytes", "not-output"]
)
def test_bad_plugin_output_cannot_publish_collection_receipt(case, kind):
    engine = case[3]
    kwargs = {
        "filename": "output.json",
        "content": b"{}",
        "media_type": "application/json",
        "role": "raw_output",
    }
    if kind == "escape":
        kwargs["filename"] = "../escaped.json"
    elif kind == "reserved":
        kwargs["filename"] = "started.json"
    elif kind == "empty":
        kwargs["content"] = b""
    elif kind == "over-budget":
        kwargs["content"] = b"x" * 101
    elif kind == "nonbytes":
        kwargs["content"] = "{}"
    output = None if kind == "not-output" else worker.EngineWorkerOutput(**kwargs)
    engine.prepare_worker_workload = lambda req: worker.PreparedEngineWorkload(
        req.resources, lambda: output
    )
    with pytest.raises(ValueError, match="worker_output_invalid"):
        _execute(case)
    assert (case[6] / "started.json").exists()
    assert (case[6] / "failed.json").exists()
    failure = json.loads((case[6] / "failed.json").read_bytes())
    status = failure["worker_execution_status"]
    assert status["resource_isolation_status"] == "unverified"
    assert status["enforcement_receipt_present"] is False
    assert status["memory_limit_enforced"] is False
    assert status["walltime_limit_enforced"] is False
    assert status["subprocess_exit_code_observed"] is False
    assert status["task_exit_status"] == "returned"
    assert status["output_capacity_check"] == "post_generation_rejected"
    assert status["artifact_bundle_written"] is False
    assert status["cleanup_status"] == "retained_for_reconciliation"
    assert not (case[6] / "artifact_bundle.json").exists()
    assert not (case[6].parent / "escaped.json").exists()


@pytest.mark.parametrize("stage", ["started.json", "output.json", "artifact_bundle.json"])
def test_publication_failure_cannot_trigger_replay(case, monkeypatch, stage):
    original = worker.publish_new_bytes

    def publish(path, data):
        if path.name == stage:
            raise OSError("synthetic publication failure")
        return original(path, data)

    monkeypatch.setattr(worker, "publish_new_bytes", publish)
    with pytest.raises(OSError):
        _execute(case)
    events = list(case[4])
    with pytest.raises(ValueError, match="attempt_exists"):
        _execute(case)
    assert case[4] == events
    assert case[6].is_dir()
    assert ("execute" in events) == (stage != "started.json")


@pytest.mark.parametrize("error", [TimeoutError("synthetic timeout"), MemoryError("synthetic memory")])
def test_python_worker_exception_is_failure_not_resource_enforcement(case, error):
    case[3].prepare_worker_workload = lambda req: worker.PreparedEngineWorkload(
        req.resources, lambda: (_ for _ in ()).throw(error)
    )
    with pytest.raises(type(error)):
        _execute(case)
    failure = json.loads((case[6] / "failed.json").read_bytes())
    status = failure["worker_execution_status"]
    assert failure["error_type"] == type(error).__name__
    assert status["task_exit_status"] == "raised"
    assert status["resource_isolation_status"] == "unverified"
    assert status["resource_limits_enforced"] is False
    assert status["enforcement_receipt_present"] is False
    assert status["cleanup_status"] == "retained_for_reconciliation"
    with pytest.raises(ValueError, match="attempt_exists"):
        _execute(case)


@pytest.mark.parametrize("target", ["project", "evidence"])
def test_development_directory_never_receives_worker_artifacts(case, monkeypatch, target):
    repository = Path(__file__).resolve().parents[3]
    request, ticket = case[:2]
    if target == "project":
        request = request.model_copy(update={"project_root": repository})
        ticket = ticket.model_copy(
            update={"allowed_commands": [worker.worker_command_descriptor(request)]}
        )
    else:
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(repository))
    with pytest.raises(ValueError, match="development_directory_forbidden"):
        _execute(case, request=request, ticket=ticket)
    assert not case[4]


@pytest.mark.parametrize(
    "kind", ["relative", "outside", "parent", "symlink-parent", "query", "encoded-control"]
)
def test_project_file_scope_rejects_ambiguous_or_unscoped_locations(case, tmp_path, kind):
    project = case[0].project_root
    source = project / "source.csv"
    source.write_text("x,y\n1,2\n")
    if kind == "relative":
        reference = "source.csv"
    elif kind == "outside":
        outside = tmp_path / "outside.csv"
        outside.write_bytes(source.read_bytes())
        reference = str(outside)
    elif kind == "parent":
        reference = str(project / ".." / "project" / "source.csv")
    elif kind == "symlink-parent":
        link = tmp_path / "link"
        link.symlink_to(project, target_is_directory=True)
        reference = str(link / "source.csv")
    elif kind == "query":
        reference = source.as_uri() + "?q=x"
    else:
        reference = source.as_uri() + "%00"
    with pytest.raises((ValueError, OSError)):
        worker.worker_local_input(reference, project_root=project)


def test_concurrent_claim_winner_prevents_second_execution(case, monkeypatch):
    engine = case[3]
    original = engine.prepare_worker_workload

    def race(req):
        prepared = original(req)
        case[6].mkdir(parents=True)
        (case[6] / "started.json").write_text("other worker won")
        return prepared

    engine.prepare_worker_workload = race
    with pytest.raises(FileExistsError):
        _execute(case)
    assert case[4] == ["prepare"]
    assert (case[6] / "started.json").read_text() == "other worker won"
