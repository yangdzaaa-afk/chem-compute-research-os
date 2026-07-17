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

from chem_compute_vasp.final_input_approval import validate_vasp_final_input_approval
from chem_compute_vasp.input_compile import (
    VaspFinalInputMaterializationPreflight,
    VaspInputRenderingReceipt,
)
from chem_compute_vasp.structure_ops import VaspStructurePreview
from chem_compute_vasp.task_families import ForbiddenSideEffectError

_REQUIRED_VASP_INPUT_FILES = {"POSCAR", "INCAR", "KPOINTS", "POTCAR"}
_REQUIRED_RENDERED_FILES = {"POSCAR", "INCAR", "KPOINTS", "POTCAR.manifest.json"}


class VaspResourceEnvelope(BaseModel):
    runner_profile_ref: str
    node_count: int = Field(ge=1)
    cpu_count: int = Field(ge=1)
    walltime_minutes: int = Field(ge=1)
    stop_conditions: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_resource_envelope(self) -> VaspResourceEnvelope:
        if not self.runner_profile_ref.strip():
            raise ValueError("runner_profile_ref is required")
        if any(not condition.strip() for condition in self.stop_conditions):
            raise ValueError("stop_conditions must contain non-empty values")
        return self


class VaspRunnerSubmitPreflightRequest(BaseModel):
    request_id: str
    mission_ref: DomainRef
    task_graph_ref: DomainRef
    node_ref: DomainRef
    capability_ref: DomainRef
    rendered_input_receipt: VaspInputRenderingReceipt
    materialized_input_bundle: MaterializedInputBundle
    final_input_approval: FinalInputApprovalDecision | None = None
    potcar_policy_gate: GateResult
    authorization: ComputeAuthorization
    resource_envelope: VaspResourceEnvelope
    expected_artifact_roles: list[str] = Field(min_length=1)
    submission_command: str

    @model_validator(mode="after")
    def validate_request(self) -> VaspRunnerSubmitPreflightRequest:
        if not self.request_id.strip():
            raise ValueError("request_id is required")
        if not self.submission_command.strip():
            raise ValueError("submission_command is required")
        if any(not role.strip() for role in self.expected_artifact_roles):
            raise ValueError("expected_artifact_roles must contain non-empty values")
        return self


class VaspRunnerSubmitPackage(BaseModel):
    preflight_id: str
    request_id: str
    rendered_input_ref: str
    final_input_approval_ref: DomainRef | None = None
    resource_envelope: VaspResourceEnvelope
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
    def validate_package(self) -> VaspRunnerSubmitPackage:
        if not self.preflight_id.strip() or not self.request_id.strip():
            raise ValueError("preflight_id and request_id are required")
        if self.runner_dispatch_permitted or self.remote_mutation_permitted:
            raise ForbiddenSideEffectError(
                "VASP runner submit preflight cannot dispatch or mutate remote state"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP runner submit preflight must stay at P0")
        if self.qualification_ceiling != "engineering_validation":
            raise ForbiddenSideEffectError(
                "VASP runner submit preflight must remain engineering validation"
            )
        if self.preflight_passed:
            if self.blockers:
                raise ForbiddenSideEffectError("passing VASP preflight cannot retain blockers")
            if self.execution_package is None or self.runner_submit_request is None:
                raise ValueError("passing VASP preflight requires core runner package data")
            if self.final_input_approval_ref is None:
                raise ValueError("passing VASP preflight requires final input approval")
            if self.execution_package.expected_artifact_roles != self.expected_artifact_roles:
                raise ValueError(
                    "execution_package expected_artifact_roles must match the VASP package"
                )
            if self.runner_submit_request.execution_package != self.execution_package:
                raise ValueError(
                    "runner_submit_request execution_package must match the VASP package"
                )
        elif self.execution_package is not None or self.runner_submit_request is not None:
            raise ForbiddenSideEffectError(
                "blocked VASP preflight must not create a runner submit request"
            )
        return self


def build_vasp_runner_submit_package(
    request: VaspRunnerSubmitPreflightRequest,
) -> VaspRunnerSubmitPackage:
    final_input_approval_gate = validate_vasp_final_input_approval(
        request.rendered_input_receipt,
        request.final_input_approval,
    )
    gates = [
        _rendered_input_gate(request.rendered_input_receipt),
        _materialized_input_gate(request.materialized_input_bundle),
        final_input_approval_gate,
        _potcar_policy_gate(request.potcar_policy_gate),
        _authorization_gate(request),
    ]
    blockers = [blocker for gate in gates for blocker in gate.blockers]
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
    return VaspRunnerSubmitPackage(
        preflight_id=f"vasp-runner-submit-preflight.{request.request_id}",
        request_id=request.request_id,
        rendered_input_ref=request.rendered_input_receipt.render_id,
        final_input_approval_ref=final_input_approval_ref,
        resource_envelope=request.resource_envelope,
        expected_artifact_roles=list(request.expected_artifact_roles),
        gates=gates,
        blockers=list(dict.fromkeys(blockers)),
        next_actions=_preflight_next_actions(gates),
        preflight_passed=preflight_passed,
        execution_package=execution_package,
        runner_submit_request=runner_submit_request,
    )


def _rendered_input_gate(receipt: VaspInputRenderingReceipt) -> GateResult:
    rendered_files = {item.relative_path for item in receipt.rendered_files}
    blockers = []
    if rendered_files != _REQUIRED_RENDERED_FILES:
        blockers.append("rendered_input_files_incomplete")
    if receipt.potcar_content_rendered:
        blockers.append("potcar_content_rendering_forbidden")
    return _gate(
        gate_id="vasp.runner_submit.rendered_input",
        blockers=blockers,
        evidence_ref=receipt.render_id,
        passed_message="VASP rendered-input receipt contains all safe input roles.",
        blocked_message="VASP rendered-input receipt is incomplete or unsafe.",
    )


def _materialized_input_gate(bundle: MaterializedInputBundle) -> GateResult:
    files = {item.relative_path for item in bundle.file_manifest}
    blockers = []
    if files != _REQUIRED_VASP_INPUT_FILES:
        blockers.append("materialized_input_files_incomplete")
    return _gate(
        gate_id="vasp.runner_submit.materialized_input",
        blockers=blockers,
        evidence_ref=bundle.task_id,
        passed_message="VASP materialized-input manifest contains all required files.",
        blocked_message="VASP materialized-input manifest is incomplete.",
    )


def _potcar_policy_gate(gate: GateResult) -> GateResult:
    blockers = [] if gate.status == GateStatus.PASS else ["potcar_policy_gate_not_passed"]
    return _gate(
        gate_id="vasp.runner_submit.potcar_policy",
        blockers=blockers,
        evidence_ref=gate.gate_id,
        passed_message="VASP POTCAR policy gate passed without exposing content.",
        blocked_message="VASP POTCAR policy gate must pass before runner handoff.",
    )


def _authorization_gate(request: VaspRunnerSubmitPreflightRequest) -> GateResult:
    authorization = request.authorization
    resource = request.resource_envelope
    blockers: list[str] = []
    if authorization.expires_at <= datetime.now(UTC):
        blockers.append("compute_authorization_expired")
    if "vasp.default" not in authorization.allowed_plugins:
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
    if any(condition not in authorization.stop_conditions for condition in resource.stop_conditions):
        blockers.append("authorization_stop_conditions_incomplete")
    return _gate(
        gate_id="vasp.runner_submit.authorization_resource",
        blockers=blockers,
        evidence_ref=authorization.authorization_id,
        passed_message="VASP runner handoff authorization and resource budget are explicit.",
        blocked_message="VASP runner handoff authorization or resource budget is incomplete.",
    )


def _build_execution_package(
    request: VaspRunnerSubmitPreflightRequest,
) -> ExecutionPackage:
    bundle = request.materialized_input_bundle
    return ExecutionPackage(
        execution_package_id=f"vasp-execution-package.{request.request_id}",
        mission_ref=request.mission_ref,
        task_graph_ref=request.task_graph_ref,
        node_ref=request.node_ref,
        capability_ref=request.capability_ref,
        engine_or_provider_ref=DomainRef(ref_id="vasp.default", ref_type="engine_plugin"),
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
        collect_policy="collect_vasp_required_outputs",
        failure_policy="route_vasp_failures_to_recovery_policy",
    )


def _preflight_next_actions(gates: list[GateResult]) -> list[str]:
    if all(gate.status == GateStatus.PASS for gate in gates):
        return [
            "pass_runner_submit_request_to_shared_runner_port",
            "do_not_dispatch_from_vasp_preflight",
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


class VaspLocalPreflightPackage(BaseModel):
    preflight_id: str
    task_id: str
    structure_preview_ref: str
    input_preflight_ref: str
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
    def enforce_preflight_boundary(self) -> VaspLocalPreflightPackage:
        if self.preflight_passed and self.blockers:
            raise ForbiddenSideEffectError("blocked VASP preflight cannot pass")
        if self.ready_for_authorization:
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot grant authorization readiness"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot permit runner dispatch"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError("VASP local preflight must not materialize")
        if self.final_input_approved:
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError(
                "VASP local preflight must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP local preflight must stay at P0")
        if self.evidence_level != "dry_run":
            raise ForbiddenSideEffectError("VASP local preflight evidence must be dry_run")
        return self


def evaluate_vasp_local_preflight(
    *,
    structure_preview: VaspStructurePreview,
    input_preflight: VaspFinalInputMaterializationPreflight,
) -> VaspLocalPreflightPackage:
    structure_gate = _structure_gate(structure_preview)
    gates = [
        structure_gate,
        input_preflight.final_input_gate,
        input_preflight.potcar_policy_gate,
        input_preflight.filesystem_authorization_gate,
    ]
    blockers = list(
        dict.fromkeys(
            [
                *structure_preview.blockers,
                *input_preflight.blockers,
            ]
        )
    )
    next_actions = list(
        dict.fromkeys(
            [
                *structure_preview.next_actions,
                *input_preflight.next_actions,
                "do_not_submit_until_real_compute_authorization_is_logged",
            ]
        )
    )
    return VaspLocalPreflightPackage(
        preflight_id=f"vasp-local-preflight.{input_preflight.task_id}",
        task_id=input_preflight.task_id,
        structure_preview_ref=structure_preview.preview_id,
        input_preflight_ref=input_preflight.preflight_id,
        gates=gates,
        blockers=blockers,
        next_actions=next_actions,
        preflight_passed=all(gate.status == GateStatus.PASS for gate in gates)
        and not blockers,
        ready_for_authorization=False,
        runner_dispatch_permitted=False,
        filesystem_materialized=False,
        final_input_approved=False,
    )


def _structure_gate(preview: VaspStructurePreview) -> GateResult:
    if preview.structure_preview_ready:
        return GateResult(
            gate_id="vasp.structure_preview.periodic_structure",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="VASP periodic structure preview has required local refs.",
            evidence_refs=[preview.preview_id],
        )
    return GateResult(
        gate_id="vasp.structure_preview.periodic_structure",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="VASP structure preview is blocked before input preflight.",
        evidence_refs=[preview.preview_id],
        blockers=list(preview.blockers),
        recommendations=["return to structure review before VASP preflight"],
    )
