"""Explicit, synchronous plugin workload execution with original core gates.

This is an in-process worker, not a scheduler or a resource sandbox. The caller
must supply process isolation/hard limits. A durable started marker prevents
automatic replay after failure or loss of the completion receipt.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.authorization import (
    AuthorizationDecisionEvaluationModel,
    AuthorizationTicketModel,
    SideEffectLevel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt, GateStatus
from chem_compute_core.file_output import publish_new_bytes
from chem_compute_core.local_engine_files import local_reference_path
from chem_compute_core.object_store import ArtifactStore, ObjectStoreProfile
from chem_compute_core.plugin import PluginRegistry


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


class WorkerResourceBudget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    cpu_cores: int = Field(gt=0)
    memory_gb: float = Field(gt=0, allow_inf_nan=False)
    max_walltime_minutes: int = Field(gt=0)
    max_output_bytes: int = Field(gt=0, le=64_000_000)


class WorkerExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal["chem_compute_core.engine_worker.v1"]
    engine_id: str = Field(min_length=1)
    workload_kind: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    runner_profile_id: str = Field(min_length=1)
    project_root: Path
    artifact_read_root: Path | None = None
    resources: WorkerResourceBudget
    payload: dict[str, Any]

    @model_validator(mode="after")
    def check_identity(self) -> WorkerExecutionRequest:
        for name in ("engine_id", "workload_kind", "task_id", "run_id", "runner_profile_id"):
            value = getattr(self, name)
            if value != value.strip() or any(c in value for c in "\r\n\0"):
                raise ValueError("worker_identity_invalid")
        if len(_canonical(self.model_dump(mode="json"))) > 2_000_000:
            raise ValueError("worker_request_size_limit")
        return self


@dataclass(frozen=True)
class EngineWorkerOutput:
    filename: str
    content: bytes
    media_type: str
    role: str


@dataclass(frozen=True)
class PreparedEngineWorkload:
    resources: WorkerResourceBudget
    execute: Callable[[], EngineWorkerOutput | tuple[EngineWorkerOutput, ...]]


class WorkerExecutionStatus(BaseModel):
    """Observable worker stages; this is not evidence of resource enforcement."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal["chem_compute_core.engine_worker_status.v1"] = (
        "chem_compute_core.engine_worker_status.v1"
    )
    request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    requested_resources: dict[str, int | float]
    resource_limits_source: Literal["caller_declaration"] = "caller_declaration"
    resource_isolation_status: Literal["unverified"] = "unverified"
    resource_limits_enforced: Literal[False] = False
    enforcement_receipt_present: Literal[False] = False
    cpu_limit_enforced: Literal[False] = False
    memory_limit_enforced: Literal[False] = False
    walltime_limit_enforced: Literal[False] = False
    storage_limit_enforced: Literal[False] = False
    timeout_enforced: Literal[False] = False
    oom_enforced: Literal[False] = False
    subprocess_exit_code_observed: Literal[False] = False
    workload_started: bool
    task_exit_status: Literal["not_started", "returned", "raised", "unknown"]
    output_capacity_check: Literal[
        "not_reached", "post_generation_pass", "post_generation_rejected"
    ]
    artifact_count: int = Field(ge=0)
    artifact_roles: tuple[str, ...] = ()
    artifact_sha256s: tuple[str, ...] = ()
    output_capacity_scope: Literal["generated_artifact_bytes_only"] = "generated_artifact_bytes_only"
    artifact_bundle_written: bool
    model_recovery_status: Literal["not_assessed"] = "not_assessed"
    independent_evaluation_status: Literal["not_verified"] = "not_verified"
    scientifically_qualified: Literal[False] = False
    production_eligible: Literal[False] = False
    production_claim_eligible: Literal[False] = False
    cleanup_status: Literal["retained_for_reconciliation"] = "retained_for_reconciliation"


class WorkerArtifactBundle(ArtifactBundle):
    """Backward-compatible artifact bundle with an additive worker status field."""

    worker_execution_status: WorkerExecutionStatus


@dataclass(frozen=True)
class EngineWorkerServices:
    """Application-supplied ports; plugins never construct storage adapters."""

    artifact_store_factory: Callable[[ObjectStoreProfile], ArtifactStore]


def worker_request_sha256(request: WorkerExecutionRequest) -> str:
    payload = request.model_dump(mode="json")
    # Preserve the original v1 command commitment when no scope was declared.
    if request.artifact_read_root is None:
        payload.pop("artifact_read_root")
    return sha256(_canonical(payload)).hexdigest()


def worker_command_descriptor(request: WorkerExecutionRequest) -> str:
    """Exact logical command scope, binding every payload/path/budget field."""
    return "chem-compute worker execute --request-sha256 " + worker_request_sha256(request)


def worker_requested_resources(request: WorkerExecutionRequest) -> dict[str, int | float]:
    budget = request.resources
    return {
        "max_cpus": budget.cpu_cores,
        "max_memory_gb": budget.memory_gb,
        "max_walltime_minutes": budget.max_walltime_minutes,
        # Reserve bounded overhead for started, failure and bundle records.
        "max_storage_gb": (budget.max_output_bytes + 4_000_000) / 1_000_000_000,
    }


def _plain_absolute_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts or any(c in str(path) for c in "\r\n\0"):
        raise ValueError("worker_absolute_path_required")
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError("worker_symlink_path_forbidden")
    return path.resolve(strict=True)


def _development_roots() -> list[Path]:
    source_package = Path(__file__).resolve().parent
    return [source_package] + [
        parent
        for parent in source_package.parents
        if (parent / "pyproject.toml").is_file() and (parent / "AGENTS.md").is_file()
    ]


def worker_artifact_read_root(path: Path | None) -> Path | None:
    """Admit one explicit artifact directory, never an implicit environment grant."""
    if path is None:
        return None
    configured = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not configured:
        raise ValueError("worker_evidence_root_required")
    root = _plain_absolute_path(Path(configured))
    path = _plain_absolute_path(path)
    if not root.is_dir() or not path.is_dir() or not path.is_relative_to(root):
        raise ValueError("worker_artifact_scope_outside_evidence_or_missing")
    if any(path.is_relative_to(base) or base.is_relative_to(path) for base in _development_roots()):
        raise ValueError("worker_development_directory_forbidden")
    return path


def worker_local_input(
    reference: str, *, project_root: Path, artifact_read_root: Path | None = None
) -> Path:
    """Check project or explicit artifact scope before domain validators read bytes."""
    if not isinstance(reference, str) or any(c in reference for c in "\r\n\0"):
        raise ValueError("worker_input_path_invalid")
    if reference.startswith("file:"):
        parsed = urlsplit(reference)
        if parsed.query or parsed.fragment or "?" in reference or "#" in reference:
            raise ValueError("worker_input_path_invalid")
    path = local_reference_path(reference)
    path = _plain_absolute_path(path)
    scope = worker_artifact_read_root(artifact_read_root)
    if not path.is_relative_to(project_root) and not (scope and path.is_relative_to(scope)):
        raise ValueError("worker_input_outside_project")
    return path


def worker_local_directory(
    path: Path, *, project_root: Path, artifact_read_root: Path | None = None
) -> Path:
    """Check a raw configured directory path using the same project/symlink scope."""
    path = _plain_absolute_path(path)
    scope = worker_artifact_read_root(artifact_read_root)
    if not path.is_dir() or not (path.is_relative_to(project_root) or path == scope):
        raise ValueError("worker_directory_outside_project_or_missing")
    return path


def validate_worker_payload_paths(
    value: object, *, project_root: Path, artifact_read_root: Path | None = None
) -> None:
    """Check native source/artifact paths before domain model validators read them."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"source_path", "uri"}:
                worker_local_input(
                    item,
                    project_root=project_root,
                    artifact_read_root=artifact_read_root if key == "uri" else None,
                )
            validate_worker_payload_paths(
                item, project_root=project_root, artifact_read_root=artifact_read_root
            )
    elif isinstance(value, (list, tuple)):
        for item in value:
            validate_worker_payload_paths(
                item, project_root=project_root, artifact_read_root=artifact_read_root
            )


def _paths(request: WorkerExecutionRequest) -> tuple[Path, Path]:
    configured = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not configured:
        raise ValueError("worker_evidence_root_required")
    root = _plain_absolute_path(Path(configured))
    project = _plain_absolute_path(request.project_root)
    if not root.is_dir() or not project.is_dir():
        raise ValueError("worker_explicit_directories_required")
    # Source checkouts and installed package directories cannot be evidence or
    # user projects. Installed wheels need no repository discovery service.
    forbidden = _development_roots()
    if any(path.is_relative_to(base) for path in (root, project) for base in forbidden):
        raise ValueError("worker_development_directory_forbidden")
    worker_artifact_read_root(request.artifact_read_root)
    run_dir = root / "worker-runs" / sha256(request.run_id.encode()).hexdigest()
    if run_dir.exists() or run_dir.is_symlink():
        raise ValueError("worker_attempt_exists_reconcile_before_retry")
    if run_dir.parent.is_symlink():
        raise ValueError("worker_symlink_path_forbidden")
    return project, run_dir


def execute_engine_workload(
    request: WorkerExecutionRequest,
    *,
    ticket: AuthorizationTicketModel,
    registry: PluginRegistry,
    services: EngineWorkerServices | None = None,
) -> WorkerArtifactBundle:
    """Authorize, preflight, record once, execute once, publish collected output.

    No resume/retry/cleanup is automatic. A started attempt with missing result
    remains uncertain; inspect its immutable files before planning another run.
    """
    request = WorkerExecutionRequest.model_validate(request.model_dump(mode="python"))
    ticket = AuthorizationTicketModel.model_validate(ticket.model_dump(mode="python"))
    if len(_canonical(ticket.model_dump(mode="json"))) > 1_000_000:
        raise ValueError("worker_authorization_size_limit")
    project, run_dir = _paths(request)
    if ticket.side_effect_level not in {SideEffectLevel.P4, SideEffectLevel.P5, SideEffectLevel.P6}:
        raise ValueError("worker_compute_authorization_level_required")
    budget = request.resources
    resources = worker_requested_resources(request)
    for name in resources:
        limit = ticket.resource_limits.get(name)
        if (
            type(limit) not in {int, float}
            or not isinstance(limit, (int, float))
            or not math.isfinite(limit)
            or limit <= 0
        ):
            raise ValueError("worker_resource_limit_invalid")

    def authorize() -> AuthorizationDecisionEvaluationModel:
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action="run.execute",
            target_environment="local",
            operator="chem-compute-worker",
            purpose="Execute explicit engine workload within declared project and budget.",
            authoritative_refs=[
                str(project),
                request.task_id,
                request.run_id,
                worker_request_sha256(request),
            ],
            runner_profile_ref=request.runner_profile_id,
            command=worker_command_descriptor(request),
            requested_resources=resources,
            now=datetime.now(UTC),
        )
        if evaluation.gate.status != GateStatus.PASS:
            raise ValueError("worker_authorization_denied:" + ",".join(evaluation.gate.blockers))
        return evaluation

    authorize()
    engine = registry.get(request.engine_id)
    prepare = getattr(engine, "prepare_worker_workload", None)
    if not callable(prepare):
        raise ValueError("worker_engine_workload_unsupported")
    prepared = prepare(request, services=services) if services is not None else prepare(request)
    if not isinstance(prepared, PreparedEngineWorkload) or prepared.resources != budget:
        raise ValueError("worker_prepared_budget_mismatch")
    worker_artifact_read_root(request.artifact_read_root)
    evaluation = authorize()
    # Atomic mkdir is the attempt claim; even an interrupted marker publication
    # leaves the directory occupied and never automatically re-executes.
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(exist_ok=False)
    publish_new_bytes(
        run_dir / "started.json",
        _canonical(
            {
                "request": request.model_dump(mode="json"),
                "request_sha256": worker_request_sha256(request),
                "ticket_sha256": sha256(_canonical(ticket.model_dump(mode="json"))).hexdigest(),
                "authorization": evaluation.receipt.model_dump(mode="json"),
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
                "output_capacity_scope": "generated_artifact_bytes_only",
                "scientifically_qualified": False,
                "production_eligible": False,
                "production_claim_eligible": False,
                "cleanup_status": "retained_for_reconciliation",
            }
        ),
    )
    workload_started = False
    task_exit_status: Literal["not_started", "returned", "raised", "unknown"] = "not_started"
    output_capacity_check: Literal[
        "not_reached", "post_generation_pass", "post_generation_rejected"
    ] = "not_reached"
    artifacts: list[ArtifactReceipt] = []
    try:
        publish_new_bytes(
            run_dir / "execution_started.json",
            _canonical(
                {
                    "request_sha256": worker_request_sha256(request),
                    "resource_isolation_status": "unverified",
                    "resource_limits_enforced": False,
                    "cpu_limit_enforced": False,
                    "memory_limit_enforced": False,
                    "walltime_limit_enforced": False,
                    "storage_limit_enforced": False,
                    "timeout_enforced": False,
                    "oom_enforced": False,
                    "subprocess_exit_code_observed": False,
                    "task_exit_status": "unknown",
                    "output_capacity_check": "not_reached",
                }
            ),
        )
        workload_started = True
        task_exit_status = "unknown"
        try:
            result = prepared.execute()
        except Exception:
            task_exit_status = "raised"
            raise
        task_exit_status = "returned"
        outputs = (result,) if isinstance(result, EngineWorkerOutput) else result
        if type(outputs) is not tuple or not 1 <= len(outputs) <= 16:
            output_capacity_check = "post_generation_rejected"
            raise ValueError("worker_output_invalid_or_over_budget")
        filenames: set[str] = set()
        total_bytes = 0
        for output in outputs:
            if (
                not isinstance(output, EngineWorkerOutput)
                or type(output.content) is not bytes
                or not output.content
                or not output.filename
                or len(output.filename.encode("utf-8")) > 240
                or Path(output.filename).name != output.filename
                or any(c in output.filename for c in "/\\\r\n\0")
                or output.filename.casefold()
                in {
                    ".",
                    "..",
                    "started.json",
                    "execution_started.json",
                    "failed.json",
                    "artifact_bundle.json",
                    *filenames,
                }
            ):
                output_capacity_check = "post_generation_rejected"
                raise ValueError("worker_output_invalid_or_over_budget")
            filenames.add(output.filename.casefold())
            total_bytes += len(output.content)
        if total_bytes > budget.max_output_bytes:
            output_capacity_check = "post_generation_rejected"
            raise ValueError("worker_output_invalid_or_over_budget")
        output_capacity_check = "post_generation_pass"
        for output in outputs:
            destination = run_dir / output.filename
            publish_new_bytes(destination, output.content)
            suffix = "." + sha256(output.filename.encode()).hexdigest() if len(outputs) > 1 else ""
            artifacts.append(
                ArtifactReceipt(
                    artifact_id="artifact.worker." + worker_request_sha256(request) + suffix,
                    uri=destination.as_uri(),
                    sha256=sha256(output.content).hexdigest(),
                    byte_size=len(output.content),
                    media_type=output.media_type,
                    role=output.role,
                    producer_ref=request.task_id,
                    producing_run_id=request.run_id,
                )
            )
        status = WorkerExecutionStatus(
            request_sha256=worker_request_sha256(request),
            requested_resources=resources,
            workload_started=workload_started,
            task_exit_status=task_exit_status,
            output_capacity_check=output_capacity_check,
            artifact_count=len(artifacts),
            artifact_roles=tuple(str(artifact.role) for artifact in artifacts),
            artifact_sha256s=tuple(artifact.sha256 for artifact in artifacts),
            artifact_bundle_written=True,
        )
        bundle = WorkerArtifactBundle(
            run_id=request.run_id, artifacts=artifacts, worker_execution_status=status
        )
        publish_new_bytes(
            run_dir / "artifact_bundle.json", _canonical(bundle.model_dump(mode="json"))
        )
        return bundle
    except Exception as error:
        # Preserve original failure and any completed output. A failed marker is
        # diagnostic only; it is never proof that model execution did not start.
        with suppress(OSError):
            publish_new_bytes(
                run_dir / "failed.json",
                _canonical(
                    {
                        "request_sha256": worker_request_sha256(request),
                        "outcome": "incomplete_reconcile_before_retry",
                        "error_type": type(error).__name__,
                        "worker_execution_status": WorkerExecutionStatus(
                            request_sha256=worker_request_sha256(request),
                            requested_resources=resources,
                            workload_started=workload_started,
                            task_exit_status=task_exit_status,
                            output_capacity_check=output_capacity_check,
                            artifact_count=len(artifacts),
                            artifact_roles=tuple(str(artifact.role) for artifact in artifacts),
                            artifact_sha256s=tuple(artifact.sha256 for artifact in artifacts),
                            artifact_bundle_written=False,
                        ).model_dump(mode="json"),
                        "observed_at": datetime.now(UTC).isoformat(),
                    }
                ),
            )
        raise
