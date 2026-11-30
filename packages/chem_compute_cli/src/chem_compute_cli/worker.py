"""CLI commands for inspecting and executing explicit engine-worker workloads."""

from __future__ import annotations

import json
import os
from hashlib import sha256
from pathlib import Path
from typing import Annotated

import typer
from chem_compute_core.authorization import AuthorizationTicketModel

from chem_compute_campaign import build_builtin_plugin_registry

worker_app = typer.Typer(
    help="Explicit in-process engine workloads; declared resource limits are not enforced."
)


def _read_worker_payload(path: Path, limit: int) -> bytes:
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("worker_request_or_authorization_size_limit")
    with path.open("rb") as handle:
        content = handle.read(limit + 1)
    if len(content) > limit:
        raise ValueError("worker_request_or_authorization_size_limit")
    return content


def _worker_attempt_observation(request: object | None) -> dict[str, object]:
    from chem_compute_core.engine_worker import WorkerExecutionRequest

    result: dict[str, object] = {
        "attempt_state": "unknown",
        "workload_started": False,
        "task_exit_status": "unknown",
        "output_capacity_check": "not_reached",
        "artifact_bundle_written": False,
        "cleanup_status": "unknown",
    }
    if not isinstance(request, WorkerExecutionRequest):
        return result
    configured = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not configured:
        return result
    try:
        configured_root = Path(configured)
        if (
            not configured_root.is_absolute()
            or ".." in configured_root.parts
            or any(path.is_symlink() for path in (configured_root, *configured_root.parents))
        ):
            return result
        root = configured_root.resolve(strict=True)
        if not root.is_dir():
            return result
        run_root = root / "worker-runs"
        if run_root.is_symlink():
            return result
        run_dir = run_root / sha256(request.run_id.encode()).hexdigest()
        if run_dir.is_symlink():
            return result
        if not run_dir.exists():
            result["attempt_state"] = "not_started"
            result["cleanup_status"] = "not_applicable_no_attempt"
            return result
        if not run_dir.is_dir():
            return result
    except OSError:
        return result

    start_path = run_dir / "started.json"
    execution_path = run_dir / "execution_started.json"
    failure_path = run_dir / "failed.json"
    bundle_path = run_dir / "artifact_bundle.json"
    has_start = start_path.is_file() and not start_path.is_symlink()
    has_execution = execution_path.is_file() and not execution_path.is_symlink()
    has_failure = failure_path.is_file() and not failure_path.is_symlink()
    has_bundle = bundle_path.is_file() and not bundle_path.is_symlink()
    if any((has_start, has_execution, has_failure, has_bundle)):
        result["cleanup_status"] = "retained_for_reconciliation"
    if has_bundle:
        result["attempt_state"] = "existing_artifact_bundle_requires_reconciliation"
        result["artifact_bundle_written"] = True
        status_document = bundle_path
    elif has_failure:
        result["attempt_state"] = "failed_recorded"
        result["workload_started"] = has_execution
        status_document = failure_path
    elif has_execution:
        result["attempt_state"] = "execution_started_outcome_unknown"
        result["workload_started"] = True
        status_document = execution_path
    elif has_start:
        result["attempt_state"] = "attempt_claimed_before_workload"
        status_document = start_path
    else:
        return result

    try:
        if status_document.is_symlink():
            return result
        payload = json.loads(status_document.read_bytes())
        status = payload.get("worker_execution_status", payload)
        if isinstance(status, dict):
            for key in (
                "workload_started",
                "task_exit_status",
                "output_capacity_check",
                "artifact_bundle_written",
                "cleanup_status",
            ):
                if key in status:
                    result[key] = status[key]
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    return result


@worker_app.command("inspect")
def worker_inspect(request_file: Annotated[Path, typer.Option("--request-file")]) -> None:
    """Show the exact logical authorization scope without loading sources or models."""
    from chem_compute_core.engine_worker import (
        WorkerExecutionRequest,
        worker_command_descriptor,
        worker_request_sha256,
        worker_requested_resources,
    )

    try:
        request = WorkerExecutionRequest.model_validate_json(
            _read_worker_payload(request_file, 2_000_000)
        )
    except (ValueError, OSError):
        typer.echo(json.dumps({"status": "invalid_worker_request"}))
        raise typer.Exit(1) from None
    typer.echo(
        json.dumps(
            {
                "request_sha256": worker_request_sha256(request),
                "command_descriptor": worker_command_descriptor(request),
                "action": "run.execute",
                "target_environment": "local",
                "runner_profile_id": request.runner_profile_id,
                "artifact_read_root": str(request.artifact_read_root)
                if request.artifact_read_root is not None
                else None,
                "requested_resources": worker_requested_resources(request),
                "execution_preflight_performed": False,
                "model_executed": False,
                "resource_isolation_required": True,
                "resource_limits_source": "caller_declaration",
                "resource_isolation_status": "unverified",
                "resource_limits_enforced": False,
                "enforcement_receipt_present": False,
                "cpu_limit_enforced": False,
                "memory_limit_enforced": False,
                "walltime_limit_enforced": False,
                "storage_limit_enforced": False,
                "timeout_enforced": False,
                "oom_enforced": False,
                "subprocess_exit_code_observed": False,
                "output_capacity_enforcement": "post_generation_application_check",
                "output_capacity_scope": "generated_artifact_bytes_only",
                "model_recovery_status": "not_assessed",
                "independent_evaluation_status": "not_verified",
                "scientifically_qualified": False,
                "production_eligible": False,
                "production_claim_eligible": False,
            }
        )
    )


@worker_app.command("execute")
def worker_execute(
    request_file: Annotated[Path, typer.Option("--request-file")],
    authorization_file: Annotated[Path, typer.Option("--authorization-file")],
) -> None:
    """Execute one explicitly authorized workload; never retry an existing attempt."""
    from chem_compute_core.engine_worker import (
        EngineWorkerServices,
        WorkerExecutionRequest,
        execute_engine_workload,
        worker_requested_resources,
    )
    from chem_compute_ops.worker_artifact_reader import LocalWorkerArtifactReader

    request = None
    try:
        request = WorkerExecutionRequest.model_validate_json(
            _read_worker_payload(request_file, 2_000_000)
        )
        ticket = AuthorizationTicketModel.model_validate_json(
            _read_worker_payload(authorization_file, 1_000_000)
        )
        bundle = execute_engine_workload(
            request,
            ticket=ticket,
            registry=build_builtin_plugin_registry(),
            services=EngineWorkerServices(
                artifact_store_factory=lambda profile: LocalWorkerArtifactReader(
                    profile,
                    project_root=request.project_root,
                    artifact_read_root=request.artifact_read_root,
                )
            ),
        )
    except Exception as exc:
        # Source paths and backend diagnostics belong in preserved local
        # records; stdout remains a stable machine-readable failure signal.
        reason = str(exc).split(":", 1)[0]
        blocker = (
            reason
            if reason.startswith(("worker_", "ml_worker_"))
            and all(c.islower() or c == "_" for c in reason)
            else "worker_execution_incomplete"
        )
        typer.echo(
            json.dumps(
                {
                    "status": "incomplete",
                    "automatic_retry": False,
                    "error_type": type(exc).__name__,
                    "blocker": blocker,
                    "resource_limits_source": "caller_declaration",
                    "resource_isolation_status": "unverified",
                    "resource_limits_enforced": False,
                    "enforcement_receipt_present": False,
                    "requested_resources": (
                        worker_requested_resources(request)
                        if isinstance(request, WorkerExecutionRequest)
                        else None
                    ),
                    "cpu_limit_enforced": False,
                    "memory_limit_enforced": False,
                    "walltime_limit_enforced": False,
                    "storage_limit_enforced": False,
                    "timeout_enforced": False,
                    "oom_enforced": False,
                    "subprocess_exit_code_observed": False,
                    "output_capacity_enforcement": "post_generation_application_check",
                    "output_capacity_scope": "generated_artifact_bytes_only",
                    "production_eligible": False,
                    "production_claim_eligible": False,
                    "scientifically_qualified": False,
                    "independent_evaluation_status": "not_verified",
                    "model_recovery_status": "not_assessed",
                    **_worker_attempt_observation(request),
                }
            )
        )
        raise typer.Exit(1) from None
    typer.echo(bundle.model_dump_json())
