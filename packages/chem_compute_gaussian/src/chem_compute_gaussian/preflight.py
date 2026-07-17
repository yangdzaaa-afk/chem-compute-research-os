from __future__ import annotations

from datetime import UTC, datetime

from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    RunnerSubmitRequest,
    Severity,
)
from chem_compute_core.final_input_approval import FinalInputApprovalDecision
from pydantic import BaseModel, Field, model_validator

from chem_compute_gaussian.final_input_approval import (
    validate_gaussian_final_input_approval,
)
from chem_compute_gaussian.input_preview import GaussianInputPreviewPackage
from chem_compute_gaussian.molecule_ops import GaussianForbiddenSideEffectError

_REQUIRED_GAUSSIAN_ARTIFACT_ROLES = {
    "gjf_input",
    "gaussian_log",
    "checkpoint",
    "formatted_checkpoint",
    "stdout_log",
    "stderr_log",
}


class GaussianResourceEnvelope(BaseModel):
    runner_profile_ref: str
    node_count: int = Field(ge=1)
    cpu_count: int = Field(ge=1)
    walltime_minutes: int = Field(ge=1)
    stop_conditions: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_resource_envelope(self) -> GaussianResourceEnvelope:
        if not self.runner_profile_ref.strip():
            raise ValueError("runner_profile_ref is required")
        if any(not condition.strip() for condition in self.stop_conditions):
            raise ValueError("stop_conditions must contain non-empty values")
        return self


class GaussianRunnerSubmitPreflightRequest(BaseModel):
    request_id: str
    mission_ref: DomainRef
    task_graph_ref: DomainRef
    node_ref: DomainRef
    capability_ref: DomainRef
    input_preview: GaussianInputPreviewPackage
    materialized_input_bundle: MaterializedInputBundle
    final_input_approval: FinalInputApprovalDecision | None = None
    authorization: ComputeAuthorization
    resource_envelope: GaussianResourceEnvelope
    expected_artifact_roles: list[str] = Field(min_length=1)
    submission_command: str

    @model_validator(mode="after")
    def validate_request(self) -> GaussianRunnerSubmitPreflightRequest:
        if not self.request_id.strip():
            raise ValueError("request_id is required")
        if not self.submission_command.strip():
            raise ValueError("submission_command is required")
        if any(not role.strip() for role in self.expected_artifact_roles):
            raise ValueError("expected_artifact_roles must contain non-empty values")
        return self


class GaussianRunnerSubmitPackage(BaseModel):
    preflight_id: str
    request_id: str
    input_preview_ref: str
    final_input_approval_ref: DomainRef | None = None
    resource_envelope: GaussianResourceEnvelope
    expected_artifact_roles: list[str]
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    preflight_passed: bool = False
    execution_package: ExecutionPackage | None = None
    runner_submit_request: RunnerSubmitRequest | None = None
    runner_dispatch_permitted: bool = False
    remote_mutation_permitted: bool = False
    side_effect_level: str = "P0"
    qualification_ceiling: str = "engineering_validation"

    @model_validator(mode="after")
    def validate_package(self) -> GaussianRunnerSubmitPackage:
        if not self.preflight_id.strip() or not self.request_id.strip():
            raise ValueError("preflight_id and request_id are required")
        if self.runner_dispatch_permitted or self.remote_mutation_permitted:
            raise GaussianForbiddenSideEffectError("Gaussian preflight cannot dispatch")
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError("Gaussian preflight must stay at P0")
        if self.qualification_ceiling != "engineering_validation":
            raise GaussianForbiddenSideEffectError(
                "Gaussian preflight must remain engineering validation"
            )
        if self.preflight_passed:
            if self.blockers:
                raise GaussianForbiddenSideEffectError(
                    "passing Gaussian preflight cannot retain blockers"
                )
            if self.execution_package is None or self.runner_submit_request is None:
                raise ValueError("passing Gaussian preflight requires core request data")
            if self.final_input_approval_ref is None:
                raise ValueError("passing Gaussian preflight requires final input approval")
            if self.execution_package.expected_artifact_roles != self.expected_artifact_roles:
                raise ValueError(
                    "execution_package expected_artifact_roles must match the Gaussian package"
                )
            if self.runner_submit_request.execution_package != self.execution_package:
                raise ValueError(
                    "runner_submit_request execution_package must match the Gaussian package"
                )
        elif self.execution_package is not None or self.runner_submit_request is not None:
            raise GaussianForbiddenSideEffectError("blocked Gaussian preflight cannot create submit data")
        return self


def build_gaussian_runner_submit_package(
    request: GaussianRunnerSubmitPreflightRequest,
) -> GaussianRunnerSubmitPackage:
    final_input_approval_gate = validate_gaussian_final_input_approval(
        request.input_preview,
        request.final_input_approval,
    )
    gates = [
        _input_preview_gate(request.input_preview),
        _materialized_input_gate(request.materialized_input_bundle),
        final_input_approval_gate,
        _expected_artifacts_gate(request.expected_artifact_roles),
        _authorization_gate(request),
    ]
    blockers = list(dict.fromkeys(blocker for gate in gates for blocker in gate.blockers))
    preflight_passed = all(gate.status == GateStatus.PASS for gate in gates)
    execution_package = None
    runner_submit_request = None
    final_input_approval_ref = None
    if (
        final_input_approval_gate.status == GateStatus.PASS
        and request.final_input_approval is not None
    ):
        final_input_approval_ref = request.final_input_approval.ref()
    if preflight_passed:
        execution_package = _build_execution_package(request)
        runner_submit_request = RunnerSubmitRequest(
            request_id=f"{request.request_id}.runner-submit",
            execution_package=execution_package,
            input_bundle=request.materialized_input_bundle,
            authorization=request.authorization,
            runner_profile_id=request.resource_envelope.runner_profile_ref,
        )
    return GaussianRunnerSubmitPackage(
        preflight_id=f"gaussian-runner-submit-preflight.{request.request_id}",
        request_id=request.request_id,
        input_preview_ref=request.input_preview.input_preview_id,
        final_input_approval_ref=final_input_approval_ref,
        resource_envelope=request.resource_envelope,
        expected_artifact_roles=list(request.expected_artifact_roles),
        gates=gates,
        blockers=blockers,
        next_actions=_preflight_next_actions(gates),
        preflight_passed=preflight_passed,
        execution_package=execution_package,
        runner_submit_request=runner_submit_request,
    )


def _input_preview_gate(preview: GaussianInputPreviewPackage) -> GateResult:
    blockers = []
    if not preview.gjf_preview_ready:
        blockers.append("gaussian_input_preview_not_ready")
    if preview.writes_files or preview.creates_run_directory:
        blockers.append("gaussian_input_preview_side_effect_forbidden")
    if preview.final_input_approved:
        blockers.append("gaussian_input_preview_cannot_approve_final_input")
    return _gate(
        gate_id="gaussian.runner_submit.input_preview",
        blockers=blockers,
        evidence_ref=preview.input_preview_id,
        passed_message="Gaussian input preview is ready for runner handoff packaging.",
        blocked_message="Gaussian input preview is incomplete or unsafe.",
    )


def _materialized_input_gate(bundle: MaterializedInputBundle) -> GateResult:
    blockers = []
    if not any(item.relative_path.endswith(".gjf") for item in bundle.file_manifest):
        blockers.append("gaussian_gjf_materialized_input_required")
    return _gate(
        gate_id="gaussian.runner_submit.materialized_input",
        blockers=blockers,
        evidence_ref=bundle.task_id,
        passed_message="Gaussian materialized-input manifest contains a GJF input.",
        blocked_message="Gaussian materialized-input manifest is incomplete.",
    )


def _expected_artifacts_gate(expected_artifact_roles: list[str]) -> GateResult:
    missing_roles = sorted(
        _REQUIRED_GAUSSIAN_ARTIFACT_ROLES.difference(expected_artifact_roles)
    )
    blockers = []
    if missing_roles:
        blockers.append("gaussian_expected_artifact_roles_incomplete")
    return _gate(
        gate_id="gaussian.runner_submit.expected_artifacts",
        blockers=blockers,
        evidence_ref=",".join(expected_artifact_roles),
        passed_message="Gaussian expected logs and checkpoint artifacts are explicit.",
        blocked_message=(
            "Gaussian expected logs and checkpoint artifacts must be explicit before "
            f"runner handoff: missing {', '.join(missing_roles)}."
        ),
    )


def _authorization_gate(request: GaussianRunnerSubmitPreflightRequest) -> GateResult:
    authorization = request.authorization
    resource = request.resource_envelope
    blockers: list[str] = []
    if authorization.expires_at <= datetime.now(UTC):
        blockers.append("compute_authorization_expired")
    if "gaussian.default" not in authorization.allowed_plugins:
        blockers.append("authorization_plugin_not_allowed")
    if resource.runner_profile_ref not in authorization.allowed_runner_profiles:
        blockers.append("authorization_runner_profile_not_allowed")
    if request.submission_command not in authorization.allowed_commands:
        blockers.append("authorization_submission_command_not_allowed")
    if authorization.max_walltime_minutes < resource.walltime_minutes:
        blockers.append("authorization_walltime_budget_exceeded")
    if authorization.max_nodes < resource.node_count:
        blockers.append("authorization_node_budget_exceeded")
    if authorization.max_cpus < resource.cpu_count:
        blockers.append("authorization_cpu_budget_exceeded")
    if any(item not in authorization.stop_conditions for item in resource.stop_conditions):
        blockers.append("authorization_stop_conditions_incomplete")
    return _gate(
        gate_id="gaussian.runner_submit.authorization_resource",
        blockers=blockers,
        evidence_ref=authorization.authorization_id,
        passed_message="Gaussian runner handoff authorization and resource budget are explicit.",
        blocked_message="Gaussian runner handoff authorization or resource budget is incomplete.",
    )


def _build_execution_package(
    request: GaussianRunnerSubmitPreflightRequest,
) -> ExecutionPackage:
    bundle = request.materialized_input_bundle
    return ExecutionPackage(
        execution_package_id=f"gaussian-execution-package.{request.request_id}",
        mission_ref=request.mission_ref,
        task_graph_ref=request.task_graph_ref,
        node_ref=request.node_ref,
        capability_ref=request.capability_ref,
        engine_or_provider_ref=DomainRef(ref_id="gaussian.default", ref_type="engine_plugin"),
        authorization_ticket_ref=request.authorization.ref(),
        materialized_input_refs=[
            DomainRef(
                ref_id=f"materialized-input-bundle.{bundle.task_id}",
                ref_type="materialized_input_bundle",
            )
        ],
        runner_profile_ref=request.resource_envelope.runner_profile_ref,
        command_or_submission_descriptor=request.submission_command,
        expected_artifact_roles=list(request.expected_artifact_roles),
        collect_policy="collect_gaussian_required_outputs",
        failure_policy="route_gaussian_failures_to_recovery_policy",
    )


def _preflight_next_actions(gates: list[GateResult]) -> list[str]:
    if all(gate.status == GateStatus.PASS for gate in gates):
        return [
            "pass_runner_submit_request_to_shared_runner_port",
            "do_not_dispatch_from_gaussian_preflight",
        ]
    return [
        "resolve_preflight_blockers",
        "do_not_create_runner_submit_request_until_all_gates_pass",
    ]


def _gate(
    *,
    gate_id: str,
    blockers: list[str],
    evidence_ref: str,
    passed_message: str,
    blocked_message: str,
) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=passed_message if not blockers else blocked_message,
        evidence_refs=[evidence_ref],
        blockers=blockers,
        recommendations=[] if not blockers else ["resolve the listed preflight blockers"],
    )


class GaussianLocalPreflightPackage(BaseModel):
    preflight_id: str
    input_preview_ref: str
    route_preview_ref: str
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    preflight_passed: bool = False
    ready_for_authorization: bool = False
    runner_dispatch_permitted: bool = False
    filesystem_materialized: bool = False
    final_input_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"

    @model_validator(mode="after")
    def enforce_preflight_boundary(self) -> GaussianLocalPreflightPackage:
        if self.preflight_passed and self.blockers:
            raise GaussianForbiddenSideEffectError("blocked Gaussian preflight cannot pass")
        if self.ready_for_authorization:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot grant authorization readiness"
            )
        if self.runner_dispatch_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot permit runner dispatch"
            )
        if self.filesystem_materialized:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight must not materialize files"
            )
        if self.final_input_approved:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight evidence must be dry_run"
            )
        return self


def evaluate_gaussian_local_preflight(
    input_preview: GaussianInputPreviewPackage,
) -> GaussianLocalPreflightPackage:
    gates = [
        _molecule_gate(input_preview),
        _route_gate(input_preview),
        _final_input_gate(input_preview),
        _compute_authorization_gate(input_preview),
    ]
    blockers = list(
        dict.fromkeys(
            [
                *input_preview.blockers,
                "final_input_approval_required_before_materialization",
                "real_compute_authorization_required_before_submit",
            ]
        )
    )
    next_actions = list(
        dict.fromkeys(
            [
                *input_preview.next_actions,
                "record_real_compute_authorization_before_gaussian_submit",
                "keep_scheduler_submit_disabled_until_authorized",
            ]
        )
    )
    return GaussianLocalPreflightPackage(
        preflight_id=f"gaussian-local-preflight.{input_preview.input_preview_id}",
        input_preview_ref=input_preview.input_preview_id,
        route_preview_ref=input_preview.route_preview_ref,
        gates=gates,
        blockers=blockers,
        next_actions=next_actions,
        preflight_passed=all(gate.status == GateStatus.PASS for gate in gates)
        and not blockers,
    )


def _molecule_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    if input_preview.gjf_preview_ready:
        return GateResult(
            gate_id="gaussian.molecule_preview.charge_spin",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="Gaussian molecule preview has local charge and spin refs.",
            evidence_refs=[input_preview.molecule_preview_ref],
        )
    return GateResult(
        gate_id="gaussian.molecule_preview.charge_spin",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian molecule preview is blocked before input preview.",
        evidence_refs=[input_preview.molecule_preview_ref],
        blockers=list(input_preview.blockers),
    )


def _route_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    return GateResult(
        gate_id="gaussian.route_preview.local",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Gaussian route preview is local and non-submittable.",
        evidence_refs=[input_preview.route_preview_ref],
    )


def _final_input_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    return GateResult(
        gate_id="gaussian.input.final_approval",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian final input materialization is not approved in local preview.",
        evidence_refs=[input_preview.input_preview_id],
        blockers=["final_input_approval_required_before_materialization"],
        recommendations=["freeze GJF input only after method and authorization gates"],
    )


def _compute_authorization_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    return GateResult(
        gate_id="gaussian.compute_authorization.submit",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian submit is blocked until real compute authorization exists.",
        evidence_refs=[input_preview.input_preview_id],
        blockers=["real_compute_authorization_required_before_submit"],
        recommendations=["create compute authorization record before runner dispatch"],
    )
