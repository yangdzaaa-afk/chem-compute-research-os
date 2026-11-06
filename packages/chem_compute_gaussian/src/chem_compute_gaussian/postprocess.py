from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from fnmatch import fnmatchcase
from hashlib import sha256
from math import isfinite
from typing import NamedTuple

from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    ExecutionPackage,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    RemoteExecutionBindingV1,
    RunnerPort,
    RunnerSubmitRequest,
    RunnerSubmitResult,
    Severity,
)
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    validate_final_input_approval_for_candidate,
)
from chem_compute_core.models_state import (
    NodeExecutionState,
    TaskNodeCreateRequest,
    TaskNodeModel,
    build_task_node,
)
from chem_compute_core.submission_gate import SubmissionInputManifest, TrustedSubmissionReadback
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_gaussian.preflight import GaussianResourceEnvelope

GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION = "chem_compute_gaussian.checkpoint_postprocess.v1"
GAUSSIAN_CHECKPOINT_POSTPROCESS_CAPABILITY_ID = "capability.gaussian.checkpoint_postprocess"
_ENGINE_ID = "gaussian.default"
_RUNNER_PLUGIN_ID = "ops.ssh_slurm"
_ACTION_ID = "gaussian.checkpoint_postprocess"
_MODULE = "Gaussian/16.A03"
_SAFE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class GaussianPostprocessOperation(StrEnum):
    CHECKPOINT_VALIDATE = "checkpoint_validate"
    FORMATTED_CHECKPOINT = "formatted_checkpoint"
    GEOMETRY_EXTRACT = "geometry_extract"
    CUBE_GENERATE = "cube_generate"


class GaussianCubeProperty(StrEnum):
    DENSITY = "density"
    SPIN_DENSITY = "spin_density"
    ELECTROSTATIC_POTENTIAL = "electrostatic_potential"
    MOLECULAR_ORBITAL = "molecular_orbital"


class _OperationSpec(NamedTuple):
    utility: str
    input_role: str
    output_role: str


_OPERATION_SPECS = {
    GaussianPostprocessOperation.CHECKPOINT_VALIDATE: _OperationSpec(
        utility="chkchk",
        input_role="checkpoint",
        output_role="checkpoint_validation_receipt",
    ),
    GaussianPostprocessOperation.FORMATTED_CHECKPOINT: _OperationSpec(
        utility="formchk",
        input_role="checkpoint",
        output_role="formatted_checkpoint",
    ),
    GaussianPostprocessOperation.GEOMETRY_EXTRACT: _OperationSpec(
        utility="newzmat",
        input_role="checkpoint",
        output_role="extracted_geometry",
    ),
    GaussianPostprocessOperation.CUBE_GENERATE: _OperationSpec(
        utility="cubegen",
        input_role="formatted_checkpoint",
        output_role="gaussian_cube",
    ),
}


class GaussianPostprocessArtifactBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_ref: DomainRef
    role: str = Field(min_length=1)
    relative_path: str = Field(min_length=1)
    sha256: str = Field(min_length=64, max_length=64)
    byte_size: int = Field(ge=1)

    @field_validator("relative_path")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        if _SAFE_FILENAME.fullmatch(value) is None:
            raise ValueError("relative_path must be a safe relative file name")
        return value

    @field_validator("sha256")
    @classmethod
    def validate_sha256(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("sha256 must be a lowercase 64-character digest")
        return value


class GaussianPostprocessCommandManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    manifest_id: str
    content_sha256: str = Field(min_length=64, max_length=64)
    operation: GaussianPostprocessOperation
    module: str
    utility: str
    argv: tuple[str, ...] = Field(min_length=2)
    stdout_relative_path: str | None = None
    input_relative_path: str
    output_relative_path: str

    @classmethod
    def issue(
        cls,
        *,
        operation: GaussianPostprocessOperation,
        module: str,
        utility: str,
        argv: tuple[str, ...],
        stdout_relative_path: str | None,
        input_relative_path: str,
        output_relative_path: str,
    ) -> GaussianPostprocessCommandManifest:
        payload = {
            "operation": operation,
            "module": module,
            "utility": utility,
            "argv": argv,
            "stdout_relative_path": stdout_relative_path,
            "input_relative_path": input_relative_path,
            "output_relative_path": output_relative_path,
        }
        digest = _canonical_sha256(payload)
        return cls(
            manifest_id=f"gaussian-postprocess-command.{digest}",
            content_sha256=digest,
            operation=operation,
            module=module,
            utility=utility,
            argv=argv,
            stdout_relative_path=stdout_relative_path,
            input_relative_path=input_relative_path,
            output_relative_path=output_relative_path,
        )

    @model_validator(mode="after")
    def validate_manifest(self) -> GaussianPostprocessCommandManifest:
        payload = self.model_dump(mode="json", exclude={"manifest_id", "content_sha256"})
        digest = _canonical_sha256(payload)
        if self.content_sha256 != digest:
            raise ValueError("Gaussian postprocess command manifest digest mismatch")
        if self.manifest_id != f"gaussian-postprocess-command.{digest}":
            raise ValueError("Gaussian postprocess command manifest id mismatch")
        return self


class GaussianPostprocessCheckpointBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_id: str
    checkpoint_policy_ref: DomainRef
    source_calculation_node_ref: DomainRef
    input_artifact_ref: DomainRef
    input_artifact_sha256: str = Field(min_length=64, max_length=64)
    allowed_operations: tuple[GaussianPostprocessOperation, ...] = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        checkpoint_policy_ref: DomainRef,
        source_calculation_node_ref: DomainRef,
        input_artifact_ref: DomainRef,
        input_artifact_sha256: str,
        allowed_operations: tuple[GaussianPostprocessOperation, ...],
    ) -> GaussianPostprocessCheckpointBinding:
        payload = {
            "checkpoint_policy_ref": checkpoint_policy_ref,
            "source_calculation_node_ref": source_calculation_node_ref,
            "input_artifact_ref": input_artifact_ref,
            "input_artifact_sha256": input_artifact_sha256,
            "allowed_operations": allowed_operations,
        }
        digest = _canonical_sha256(
            {
                "checkpoint_policy_ref": checkpoint_policy_ref.model_dump(mode="json"),
                "source_calculation_node_ref": source_calculation_node_ref.model_dump(mode="json"),
                "input_artifact_ref": input_artifact_ref.model_dump(mode="json"),
                "input_artifact_sha256": input_artifact_sha256,
                "allowed_operations": [item.value for item in allowed_operations],
            }
        )
        return cls.model_validate(
            {"binding_id": f"gaussian-checkpoint-binding.{digest}", **payload}
        )

    @model_validator(mode="after")
    def validate_binding(self) -> GaussianPostprocessCheckpointBinding:
        if self.checkpoint_policy_ref.ref_type != "checkpoint_policy":
            raise ValueError("Gaussian checkpoint binding policy ref type mismatch")
        if self.source_calculation_node_ref.ref_type != "task_node":
            raise ValueError("Gaussian checkpoint binding source node ref type mismatch")
        if self.input_artifact_ref.ref_type != "artifact":
            raise ValueError("Gaussian checkpoint binding artifact ref type mismatch")
        if _SHA256.fullmatch(self.input_artifact_sha256) is None:
            raise ValueError("Gaussian checkpoint binding requires a lowercase SHA-256")
        if len(set(self.allowed_operations)) != len(self.allowed_operations):
            raise ValueError("Gaussian checkpoint binding operations must be unique")
        payload = self.model_dump(mode="json", exclude={"binding_id"})
        expected = f"gaussian-checkpoint-binding.{_canonical_sha256(payload)}"
        if self.binding_id != expected:
            raise ValueError("Gaussian checkpoint binding id mismatch")
        return self


class GaussianPostprocessResourceBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_id: str
    resource_envelope_ref: DomainRef
    resource_envelope_sha256: str = Field(min_length=64, max_length=64)
    max_output_storage_gb: float = Field(gt=0, allow_inf_nan=False)

    @classmethod
    def issue(
        cls,
        *,
        resource_envelope_ref: DomainRef,
        resource_envelope: GaussianResourceEnvelope,
        max_output_storage_gb: float,
    ) -> GaussianPostprocessResourceBinding:
        envelope_sha256 = _canonical_sha256(resource_envelope.model_dump(mode="json"))
        payload = {
            "resource_envelope_ref": resource_envelope_ref,
            "resource_envelope_sha256": envelope_sha256,
            "max_output_storage_gb": max_output_storage_gb,
        }
        digest = _canonical_sha256(
            {
                "resource_envelope_ref": resource_envelope_ref.model_dump(mode="json"),
                "resource_envelope_sha256": envelope_sha256,
                "max_output_storage_gb": max_output_storage_gb,
            }
        )
        return cls.model_validate({"binding_id": f"gaussian-resource-binding.{digest}", **payload})

    @model_validator(mode="after")
    def validate_binding(self) -> GaussianPostprocessResourceBinding:
        if self.resource_envelope_ref.ref_type != "resource_envelope":
            raise ValueError("Gaussian resource binding ref type mismatch")
        if _SHA256.fullmatch(self.resource_envelope_sha256) is None:
            raise ValueError("Gaussian resource binding requires a lowercase SHA-256")
        payload = self.model_dump(mode="json", exclude={"binding_id"})
        expected = f"gaussian-resource-binding.{_canonical_sha256(payload)}"
        if self.binding_id != expected:
            raise ValueError("Gaussian resource binding id mismatch")
        return self


class GaussianPostprocessNodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(min_length=1)
    mission_ref: DomainRef
    task_graph_ref: DomainRef
    source_calculation_node_ref: DomainRef
    final_input_approval: FinalInputApprovalDecision | None = None
    approved_route_ref: DomainRef | None = None
    checkpoint_policy_ref: DomainRef | None = None
    checkpoint_binding: GaussianPostprocessCheckpointBinding | None = None
    resource_envelope_ref: DomainRef | None = None
    resource_envelope: GaussianResourceEnvelope
    resource_binding: GaussianPostprocessResourceBinding | None = None
    authorization_ticket_ref: DomainRef | None = None
    operation: GaussianPostprocessOperation
    input_artifact: GaussianPostprocessArtifactBinding
    output_relative_path: str = Field(min_length=1)
    cube_property: GaussianCubeProperty | None = None
    molecular_orbital: int | None = Field(default=None, ge=1)
    grid: str = Field(default="0", pattern=r"^[A-Za-z0-9._-]+$")
    module: str = _MODULE

    @field_validator("request_id")
    @classmethod
    def validate_request_id(cls, value: str) -> str:
        if _SAFE_FILENAME.fullmatch(value) is None:
            raise ValueError("request_id must contain only safe identifier characters")
        return value

    @field_validator("output_relative_path")
    @classmethod
    def validate_output_relative_path(cls, value: str) -> str:
        if _SAFE_FILENAME.fullmatch(value) is None:
            raise ValueError("output_relative_path must be a safe relative file name")
        return value

    @model_validator(mode="after")
    def validate_operation_options(self) -> GaussianPostprocessNodeRequest:
        if self.mission_ref.ref_type != "mission":
            raise ValueError("mission_ref must use the mission ref type")
        if self.task_graph_ref.ref_type != "task_graph":
            raise ValueError("task_graph_ref must use the task_graph ref type")
        if self.module != _MODULE:
            raise ValueError("module must use the registered Gaussian/16.A03 profile")
        if self.operation == GaussianPostprocessOperation.CUBE_GENERATE:
            if self.cube_property is None:
                raise ValueError("cube_property is required for cube generation")
            if (
                self.cube_property == GaussianCubeProperty.MOLECULAR_ORBITAL
                and self.molecular_orbital is None
            ):
                raise ValueError("molecular_orbital is required for molecular-orbital cubes")
            if (
                self.cube_property != GaussianCubeProperty.MOLECULAR_ORBITAL
                and self.molecular_orbital is not None
            ):
                raise ValueError("molecular_orbital is valid only for molecular-orbital cubes")
        elif self.cube_property is not None or self.molecular_orbital is not None:
            raise ValueError("cube_property options are valid only for cube generation")
        return self


class GaussianPostprocessNodePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION
    plan_id: str
    source_request: GaussianPostprocessNodeRequest
    operation: GaussianPostprocessOperation
    utility: str
    module: str
    mission_ref: DomainRef
    task_graph_ref: DomainRef
    source_calculation_node_ref: DomainRef
    task_node: TaskNodeModel
    input_artifact: GaussianPostprocessArtifactBinding
    output_role: str
    output_relative_path: str
    command_manifest: GaussianPostprocessCommandManifest
    script_relative_path: str
    script_text: str
    script_sha256: str
    resource_envelope: GaussianResourceEnvelope
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    ready_for_materialization: bool
    side_effect_level: str = "P0"
    qualification_ceiling: str = "engineering_validation"
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False

    @model_validator(mode="after")
    def enforce_plan_integrity(self) -> GaussianPostprocessNodePlan:
        if self.contract_version != GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION:
            raise ValueError("Gaussian postprocess contract version mismatch")
        request = GaussianPostprocessNodeRequest.model_validate(
            self.source_request.model_dump(mode="python")
        )
        spec = _OPERATION_SPECS[request.operation]
        request_digest = _canonical_sha256(request.model_dump(mode="json"))
        expected_plan_id = f"gaussian-postprocess-plan.{request_digest}"
        expected_script_path = (
            f"gaussian-postprocess-{request.operation.value}-{request_digest[:12]}.sbatch"
        )
        expected_manifest = _build_command_manifest(request, spec)
        expected_script = _render_script(request, expected_manifest)
        expected_gates = [
            _decision_gate(request),
            _checkpoint_resource_gate(request),
            _input_artifact_gate(request, spec),
        ]
        expected_blockers = _gate_blockers(expected_gates)
        expected_node = _build_postprocess_task_node(
            request,
            spec,
            blockers=expected_blockers,
            node_id=f"gaussian-postprocess.{request.operation.value}.{request_digest[:16]}",
        )
        expected_fields = {
            "plan_id": expected_plan_id,
            "operation": request.operation,
            "utility": spec.utility,
            "module": request.module,
            "mission_ref": request.mission_ref,
            "task_graph_ref": request.task_graph_ref,
            "source_calculation_node_ref": request.source_calculation_node_ref,
            "task_node": expected_node,
            "input_artifact": request.input_artifact,
            "output_role": spec.output_role,
            "output_relative_path": request.output_relative_path,
            "command_manifest": expected_manifest,
            "script_relative_path": expected_script_path,
            "script_text": expected_script,
            "resource_envelope": request.resource_envelope,
            "gates": expected_gates,
            "blockers": expected_blockers,
        }
        for field_name, expected_value in expected_fields.items():
            if getattr(self, field_name) != expected_value:
                raise ValueError(f"Gaussian postprocess plan {field_name} mismatch")
        if self.script_sha256 != sha256(expected_script.encode("utf-8")).hexdigest():
            raise ValueError("Gaussian postprocess script digest mismatch")
        expected_ready = not expected_blockers
        if self.ready_for_materialization != expected_ready:
            raise ValueError("Gaussian postprocess readiness mismatch")
        if self.side_effect_level != "P0":
            raise ValueError("Gaussian postprocess planning must remain P0")
        if self.qualification_ceiling != "engineering_validation":
            raise ValueError("Gaussian postprocess plan exceeds its qualification ceiling")
        if (
            self.scientific_success
            or self.claim_release_performed
            or self.capability_promotion_performed
        ):
            raise ValueError("Gaussian postprocess planning cannot promote outcomes")
        return self


class GaussianPostprocessRunnerPackageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    plan: GaussianPostprocessNodePlan
    materialized_input_bundle: MaterializedInputBundle
    staged_readback: TrustedSubmissionReadback | None = None
    authorization: ComputeAuthorization
    remote_execution_binding: RemoteExecutionBindingV1 | None = None
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class GaussianPostprocessRunnerPackage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION
    package_id: str
    source_request: GaussianPostprocessRunnerPackageRequest
    plan: GaussianPostprocessNodePlan
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    ready_for_runner: bool
    execution_package: ExecutionPackage | None = None
    runner_submit_request: RunnerSubmitRequest | None = None
    side_effect_level: str = "P0"
    remote_mutation_performed: bool = False
    qualification_ceiling: str = "engineering_validation"
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False

    @model_validator(mode="after")
    def enforce_runner_package_integrity(self) -> GaussianPostprocessRunnerPackage:
        if self.contract_version != GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION:
            raise ValueError("Gaussian postprocess contract version mismatch")
        request = GaussianPostprocessRunnerPackageRequest.model_validate(
            self.source_request.model_dump(mode="python")
        )
        expected_package_id = (
            f"gaussian-postprocess-runner-package.{_runner_attempt_digest(request)}"
        )
        if self.package_id != expected_package_id:
            raise ValueError("Gaussian postprocess runner package id mismatch")
        if self.plan != request.plan:
            raise ValueError("Gaussian postprocess runner package plan mismatch")
        expected_gates = [
            _plan_gate(request.plan),
            _staged_bundle_gate(request),
            _authorization_gate(request),
            _remote_binding_gate(request),
        ]
        expected_blockers = _gate_blockers(expected_gates)
        if self.gates != expected_gates or self.blockers != expected_blockers:
            raise ValueError("Gaussian postprocess runner package gate mismatch")
        expected_ready = not expected_blockers
        if self.ready_for_runner != expected_ready:
            raise ValueError("Gaussian postprocess runner readiness mismatch")
        if expected_ready:
            expected_execution_package = _build_execution_package(request)
            expected_runner_request = _build_runner_submit_request(
                request,
                expected_execution_package,
            )
            if self.execution_package != expected_execution_package:
                raise ValueError("Gaussian postprocess execution package mismatch")
            if self.runner_submit_request != expected_runner_request:
                raise ValueError("Gaussian postprocess runner package binding mismatch")
        elif self.execution_package is not None or self.runner_submit_request is not None:
            raise ValueError("blocked Gaussian postprocess package cannot contain runner data")
        if self.side_effect_level != "P0" or self.remote_mutation_performed:
            raise ValueError("Gaussian postprocess package construction must remain P0")
        if self.qualification_ceiling != "engineering_validation":
            raise ValueError("Gaussian postprocess runner package exceeds its ceiling")
        if (
            self.scientific_success
            or self.claim_release_performed
            or self.capability_promotion_performed
        ):
            raise ValueError("Gaussian postprocess runner package cannot promote outcomes")
        return self


def build_gaussian_postprocess_node(
    request: GaussianPostprocessNodeRequest,
) -> GaussianPostprocessNodePlan:
    checked = GaussianPostprocessNodeRequest.model_validate(request.model_dump(mode="python"))
    spec = _OPERATION_SPECS[checked.operation]
    gates = [
        _decision_gate(checked),
        _checkpoint_resource_gate(checked),
        _input_artifact_gate(checked, spec),
    ]
    blockers = _gate_blockers(gates)
    digest = _canonical_sha256(checked.model_dump(mode="json"))
    node_id = f"gaussian-postprocess.{checked.operation.value}.{digest[:16]}"
    script_path = f"gaussian-postprocess-{checked.operation.value}-{digest[:12]}.sbatch"
    command_manifest = _build_command_manifest(checked, spec)
    script = _render_script(checked, command_manifest)
    node = _build_postprocess_task_node(
        checked,
        spec,
        blockers=blockers,
        node_id=node_id,
    )
    return GaussianPostprocessNodePlan(
        plan_id=f"gaussian-postprocess-plan.{digest}",
        source_request=checked,
        operation=checked.operation,
        utility=spec.utility,
        module=checked.module,
        mission_ref=checked.mission_ref,
        task_graph_ref=checked.task_graph_ref,
        source_calculation_node_ref=checked.source_calculation_node_ref,
        task_node=node,
        input_artifact=checked.input_artifact,
        output_role=spec.output_role,
        output_relative_path=checked.output_relative_path,
        command_manifest=command_manifest,
        script_relative_path=script_path,
        script_text=script,
        script_sha256=sha256(script.encode("utf-8")).hexdigest(),
        resource_envelope=checked.resource_envelope,
        gates=gates,
        blockers=blockers,
        ready_for_materialization=not blockers,
    )


def build_gaussian_postprocess_runner_package(
    request: GaussianPostprocessRunnerPackageRequest,
) -> GaussianPostprocessRunnerPackage:
    checked = GaussianPostprocessRunnerPackageRequest.model_validate(
        request.model_dump(mode="python")
    )
    gates = [
        _plan_gate(checked.plan),
        _staged_bundle_gate(checked),
        _authorization_gate(checked),
        _remote_binding_gate(checked),
    ]
    blockers = _gate_blockers(gates)
    execution_package = None
    runner_request = None
    if not blockers and checked.remote_execution_binding is not None:
        execution_package = _build_execution_package(checked)
        runner_request = _build_runner_submit_request(checked, execution_package)
    attempt_digest = _runner_attempt_digest(checked)
    return GaussianPostprocessRunnerPackage(
        package_id=f"gaussian-postprocess-runner-package.{attempt_digest}",
        source_request=checked,
        plan=checked.plan,
        gates=gates,
        blockers=blockers,
        ready_for_runner=not blockers,
        execution_package=execution_package,
        runner_submit_request=runner_request,
    )


def _build_execution_package(
    request: GaussianPostprocessRunnerPackageRequest,
) -> ExecutionPackage:
    if request.remote_execution_binding is None:
        raise ValueError("Gaussian postprocess execution package requires remote binding")
    plan = request.plan
    attempt_digest = _runner_attempt_digest(request)
    return ExecutionPackage(
        execution_package_id=f"gaussian-postprocess-execution.{attempt_digest}",
        mission_ref=plan.mission_ref,
        task_graph_ref=plan.task_graph_ref,
        node_ref=DomainRef(
            ref_id=plan.task_node.node_id,
            ref_type="task_node",
        ),
        capability_ref=DomainRef(
            ref_id=GAUSSIAN_CHECKPOINT_POSTPROCESS_CAPABILITY_ID,
            ref_type="capability",
        ),
        engine_or_provider_ref=DomainRef(
            ref_id=_ENGINE_ID,
            ref_type="engine_plugin",
        ),
        authorization_ticket_ref=request.authorization.ref(),
        materialized_input_refs=[request.remote_execution_binding.staged_ref],
        runner_profile_ref=plan.resource_envelope.runner_profile_ref,
        command_or_submission_descriptor=plan.script_relative_path,
        expected_artifact_roles=[plan.output_role],
        collect_policy="collect_exact_gaussian_postprocess_outputs",
        failure_policy="route_gaussian_postprocess_failure_to_recovery",
    )


def _build_runner_submit_request(
    request: GaussianPostprocessRunnerPackageRequest,
    execution_package: ExecutionPackage,
) -> RunnerSubmitRequest:
    attempt_digest = _runner_attempt_digest(request)
    return RunnerSubmitRequest(
        request_id=f"gaussian-postprocess-runner-submit.{attempt_digest}",
        execution_package=execution_package,
        input_bundle=request.materialized_input_bundle,
        authorization=request.authorization,
        runner_profile_id=request.plan.resource_envelope.runner_profile_ref,
        remote_execution_binding=request.remote_execution_binding,
        requested_at=request.requested_at,
    )


def dispatch_gaussian_postprocess_node(
    package: GaussianPostprocessRunnerPackage,
    runner: RunnerPort,
) -> RunnerSubmitResult:
    checked = GaussianPostprocessRunnerPackage.model_validate(package.model_dump(mode="python"))
    dispatch_at = _utc_datetime(_utc_now())
    refreshed_request = GaussianPostprocessRunnerPackageRequest.model_validate(
        checked.source_request.model_dump(mode="python") | {"requested_at": dispatch_at}
    )
    refreshed = build_gaussian_postprocess_runner_package(refreshed_request)
    if not refreshed.ready_for_runner or refreshed.runner_submit_request is None:
        raise ValueError("Gaussian postprocess package is not ready for runner dispatch")
    if runner.profile_id != refreshed.runner_submit_request.runner_profile_id:
        raise ValueError("Gaussian postprocess runner profile mismatch")
    return runner.submit(refreshed.runner_submit_request)


def _decision_gate(request: GaussianPostprocessNodeRequest) -> GateResult:
    blockers: list[str] = []
    approval = request.final_input_approval
    checked_approval = None
    if approval is None:
        blockers.append("gaussian_postprocess_final_input_approval_required")
    else:
        checked_approval = FinalInputApprovalDecision.model_validate(
            approval.model_dump(mode="python")
        )
        if not checked_approval.approved:
            blockers.append("gaussian_postprocess_final_input_approval_blocked")
    if request.approved_route_ref is None:
        blockers.append("gaussian_postprocess_approved_route_ref_required")
    elif (
        checked_approval is not None
        and checked_approval.request.input_candidate_ref != request.approved_route_ref
    ):
        blockers.append("gaussian_postprocess_route_approval_mismatch")
    if checked_approval is not None:
        approval_request = checked_approval.request
        if request.approved_route_ref is not None:
            consumer_gate = validate_final_input_approval_for_candidate(
                decision=checked_approval,
                engine_family=EngineFamily.GAUSSIAN,
                input_candidate_ref=request.approved_route_ref,
                input_candidate_sha256=approval_request.input_candidate_sha256 or "",
            )
            blockers.extend(consumer_gate.blockers)
        required_decisions = [
            approval_request.research_decision_package_ref,
            approval_request.method_decision_ref,
            approval_request.modeling_decision_ref,
            approval_request.method_profile_ref,
        ]
        if any(ref is None for ref in required_decisions) or not (
            approval_request.parameter_decision_set_refs
        ):
            blockers.append("gaussian_postprocess_decision_bindings_incomplete")
    return _gate(
        "gaussian.checkpoint_postprocess.decision",
        blockers,
        request.approved_route_ref.ref_id if request.approved_route_ref else "missing-route",
    )


def _checkpoint_resource_gate(request: GaussianPostprocessNodeRequest) -> GateResult:
    blockers = []
    if request.checkpoint_policy_ref is None:
        blockers.append("gaussian_postprocess_checkpoint_policy_ref_required")
    elif request.checkpoint_policy_ref.ref_type != "checkpoint_policy":
        blockers.append("gaussian_postprocess_checkpoint_policy_ref_type_mismatch")
    if request.checkpoint_binding is None:
        blockers.append("gaussian_postprocess_checkpoint_binding_required")
    else:
        binding = request.checkpoint_binding
        if binding.checkpoint_policy_ref != request.checkpoint_policy_ref:
            blockers.append("gaussian_postprocess_checkpoint_policy_binding_mismatch")
        if binding.source_calculation_node_ref != request.source_calculation_node_ref:
            blockers.append("gaussian_postprocess_checkpoint_source_binding_mismatch")
        if binding.input_artifact_ref != request.input_artifact.artifact_ref:
            blockers.append("gaussian_postprocess_checkpoint_artifact_binding_mismatch")
        if binding.input_artifact_sha256 != request.input_artifact.sha256:
            blockers.append("gaussian_postprocess_checkpoint_digest_binding_mismatch")
        if request.operation not in binding.allowed_operations:
            blockers.append("gaussian_postprocess_checkpoint_operation_not_allowed")
    if request.resource_envelope_ref is None:
        blockers.append("gaussian_postprocess_resource_envelope_ref_required")
    elif request.resource_envelope_ref.ref_type != "resource_envelope":
        blockers.append("gaussian_postprocess_resource_envelope_ref_type_mismatch")
    if request.resource_binding is None:
        blockers.append("gaussian_postprocess_resource_binding_required")
    else:
        resource_binding = request.resource_binding
        if resource_binding.resource_envelope_ref != request.resource_envelope_ref:
            blockers.append("gaussian_postprocess_resource_ref_binding_mismatch")
        expected_envelope_sha256 = _canonical_sha256(
            request.resource_envelope.model_dump(mode="json")
        )
        if resource_binding.resource_envelope_sha256 != expected_envelope_sha256:
            blockers.append("gaussian_postprocess_resource_digest_binding_mismatch")
    if request.authorization_ticket_ref is None:
        blockers.append("gaussian_postprocess_authorization_ticket_ref_required")
    elif request.authorization_ticket_ref.ref_type != "compute_authorization":
        blockers.append("gaussian_postprocess_authorization_ticket_ref_type_mismatch")
    if request.source_calculation_node_ref.ref_type != "task_node":
        blockers.append("gaussian_postprocess_source_node_ref_type_mismatch")
    if request.input_artifact.artifact_ref.ref_type != "artifact":
        blockers.append("gaussian_postprocess_input_artifact_ref_type_mismatch")
    return _gate(
        "gaussian.checkpoint_postprocess.policy_resource",
        blockers,
        request.resource_envelope_ref.ref_id
        if request.resource_envelope_ref
        else "missing-resource",
    )


def _input_artifact_gate(
    request: GaussianPostprocessNodeRequest,
    spec: _OperationSpec,
) -> GateResult:
    blockers = []
    if request.input_artifact.role != spec.input_role:
        blockers.append("gaussian_postprocess_input_role_mismatch")
    if request.input_artifact.relative_path == request.output_relative_path:
        blockers.append("gaussian_postprocess_output_overwrites_input")
    return _gate(
        "gaussian.checkpoint_postprocess.input_artifact",
        blockers,
        request.input_artifact.artifact_ref.ref_id,
    )


def _plan_gate(plan: GaussianPostprocessNodePlan) -> GateResult:
    blockers = [] if plan.ready_for_materialization else ["gaussian_postprocess_plan_not_ready"]
    blockers.extend(plan.blockers)
    return _gate(
        "gaussian.checkpoint_postprocess.plan",
        list(dict.fromkeys(blockers)),
        plan.plan_id,
    )


def _staged_bundle_gate(
    request: GaussianPostprocessRunnerPackageRequest,
) -> GateResult:
    plan = request.plan
    bundle = request.materialized_input_bundle
    blockers = []
    expected_command = ["sbatch", "--parsable", plan.script_relative_path]
    if bundle.task_id != plan.task_node.node_id:
        blockers.append("gaussian_postprocess_staged_task_mismatch")
    if bundle.command_preview != expected_command:
        blockers.append("gaussian_postprocess_staged_command_mismatch")
    manifest_paths = {item.relative_path for item in bundle.file_manifest}
    if plan.input_artifact.relative_path not in manifest_paths:
        blockers.append("gaussian_postprocess_staged_input_missing")
    if plan.script_relative_path not in manifest_paths:
        blockers.append("gaussian_postprocess_staged_script_missing")
    if plan.input_artifact.artifact_ref.ref_id not in bundle.artifact_refs:
        blockers.append("gaussian_postprocess_staged_artifact_ref_missing")
    readback = request.staged_readback
    binding = request.remote_execution_binding
    if readback is None:
        blockers.append("gaussian_postprocess_staged_readback_required")
    else:
        checked_readback = TrustedSubmissionReadback.model_validate(
            readback.model_dump(mode="python")
        )
        manifest = SubmissionInputManifest.model_validate(
            checked_readback.manifest.model_dump(mode="python")
        )
        file_hashes = {item.label: item.sha256 for item in manifest.files}
        if file_hashes.get(plan.input_artifact.relative_path) != plan.input_artifact.sha256:
            blockers.append("gaussian_postprocess_staged_input_digest_mismatch")
        if file_hashes.get(plan.script_relative_path) != plan.script_sha256:
            blockers.append("gaussian_postprocess_staged_script_digest_mismatch")
        if manifest.structure_sha256 != plan.input_artifact.sha256:
            blockers.append("gaussian_postprocess_staged_source_digest_mismatch")
        if manifest.script_sha256 != plan.script_sha256:
            blockers.append("gaussian_postprocess_staged_manifest_script_mismatch")
        if checked_readback.authorization_ref != request.authorization.authorization_id:
            blockers.append("gaussian_postprocess_staged_readback_authorization_mismatch")
        if checked_readback.runner_profile_ref != plan.resource_envelope.runner_profile_ref:
            blockers.append("gaussian_postprocess_staged_readback_runner_mismatch")
        if _utc_datetime(checked_readback.read_at) > _utc_datetime(request.requested_at):
            blockers.append("gaussian_postprocess_staged_readback_after_request")
        if (
            not (
                checked_readback.content_addressed
                and checked_readback.immutable
                and checked_readback.path_safety_verified
                and checked_readback.production_isolation_verified
            )
            or checked_readback.overwrite_allowed
        ):
            blockers.append("gaussian_postprocess_staged_readback_not_trusted")
        if binding is not None:
            if binding.staged_manifest_sha256 != manifest.content_sha256:
                blockers.append("gaussian_postprocess_staged_manifest_binding_mismatch")
            if binding.staged_readback_receipt_id != checked_readback.receipt_id:
                blockers.append("gaussian_postprocess_staged_receipt_binding_mismatch")
            if binding.namespace != manifest.namespace:
                blockers.append("gaussian_postprocess_staged_namespace_mismatch")
            if binding.service_identity != checked_readback.service_identity:
                blockers.append("gaussian_postprocess_staging_service_identity_mismatch")
            if binding.scheduler_identity != checked_readback.scheduler_identity:
                blockers.append("gaussian_postprocess_scheduler_identity_mismatch")
    return _gate(
        "gaussian.checkpoint_postprocess.staging",
        blockers,
        bundle.task_id,
    )


def _authorization_gate(
    request: GaussianPostprocessRunnerPackageRequest,
) -> GateResult:
    plan = request.plan
    authorization = request.authorization
    envelope = plan.resource_envelope
    blockers = []
    if plan.task_node.authorization_ticket_ref != authorization.authorization_id:
        blockers.append("gaussian_postprocess_authorization_ref_mismatch")
    if _ENGINE_ID not in authorization.allowed_plugins:
        blockers.append("gaussian_postprocess_authorization_plugin_not_allowed")
    if _RUNNER_PLUGIN_ID not in authorization.allowed_plugins:
        blockers.append("gaussian_postprocess_authorization_runner_plugin_not_allowed")
    if envelope.runner_profile_ref not in authorization.allowed_runner_profiles:
        blockers.append("gaussian_postprocess_authorization_runner_not_allowed")
    if plan.utility not in authorization.allowed_commands:
        blockers.append("gaussian_postprocess_authorization_command_not_allowed")
    submit_command = " ".join(request.materialized_input_bundle.command_preview)
    if not any(fnmatchcase(submit_command, pattern) for pattern in authorization.allowed_commands):
        blockers.append("gaussian_postprocess_authorization_submit_command_not_allowed")
    if "run.submit" not in authorization.allowed_actions or _ACTION_ID not in (
        authorization.allowed_actions
    ):
        blockers.append("gaussian_postprocess_authorization_action_not_allowed")
    if envelope.walltime_minutes > authorization.max_walltime_minutes:
        blockers.append("gaussian_postprocess_authorization_walltime_exceeded")
    if envelope.node_count > authorization.max_nodes:
        blockers.append("gaussian_postprocess_authorization_node_budget_exceeded")
    if envelope.cpu_count > authorization.max_cpus:
        blockers.append("gaussian_postprocess_authorization_cpu_budget_exceeded")
    resource_binding = plan.source_request.resource_binding
    if resource_binding is not None and (
        not isfinite(authorization.max_storage_gb)
        or resource_binding.max_output_storage_gb > authorization.max_storage_gb
    ):
        blockers.append("gaussian_postprocess_authorization_storage_budget_exceeded")
    if not set(envelope.stop_conditions).issubset(authorization.stop_conditions):
        blockers.append("gaussian_postprocess_authorization_stop_condition_mismatch")
    requested_at = _utc_datetime(request.requested_at)
    expires_at = _utc_datetime(authorization.expires_at)
    if requested_at >= expires_at:
        blockers.append("gaussian_postprocess_authorization_expired")
    if authorization.authorization_ticket_ref is None:
        blockers.append("gaussian_postprocess_authorization_ticket_source_required")
    if authorization.side_effect_level != "P5":
        blockers.append("gaussian_postprocess_authorization_side_effect_mismatch")
    return _gate(
        "gaussian.checkpoint_postprocess.authorization",
        blockers,
        authorization.authorization_id,
    )


def _remote_binding_gate(
    request: GaussianPostprocessRunnerPackageRequest,
) -> GateResult:
    plan = request.plan
    binding = request.remote_execution_binding
    blockers = []
    if binding is None:
        blockers.append("gaussian_postprocess_remote_binding_required")
        evidence_ref = "missing-remote-binding"
    else:
        evidence_ref = binding.binding_id
        if binding.runner_profile_ref != plan.resource_envelope.runner_profile_ref:
            blockers.append("gaussian_postprocess_remote_binding_runner_mismatch")
        if binding.authorization_ref != request.authorization.authorization_id:
            blockers.append("gaussian_postprocess_remote_binding_authorization_mismatch")
        if binding.staged_ref.ref_id not in request.materialized_input_bundle.artifact_refs:
            blockers.append("gaussian_postprocess_remote_binding_staging_mismatch")
        if request.authorization.target_environment != f"cluster:{binding.transport_target}":
            blockers.append("gaussian_postprocess_remote_binding_target_mismatch")
        readback = request.staged_readback
        if readback is not None:
            if binding.staged_manifest_sha256 != readback.manifest.content_sha256:
                blockers.append("gaussian_postprocess_remote_binding_manifest_mismatch")
            if binding.staged_readback_receipt_id != readback.receipt_id:
                blockers.append("gaussian_postprocess_remote_binding_readback_mismatch")
    return _gate(
        "gaussian.checkpoint_postprocess.remote_binding",
        blockers,
        evidence_ref,
    )


def _build_postprocess_task_node(
    request: GaussianPostprocessNodeRequest,
    spec: _OperationSpec,
    *,
    blockers: list[str],
    node_id: str,
) -> TaskNodeModel:
    return build_task_node(
        TaskNodeCreateRequest(
            node_id=node_id,
            task_graph_ref=request.task_graph_ref.ref_id,
            node_type=f"gaussian.postprocess.{request.operation.value}",
            owner_package="chem_compute_gaussian",
            capability_ref=GAUSSIAN_CHECKPOINT_POSTPROCESS_CAPABILITY_ID,
            node_state=(
                NodeExecutionState.VALIDATED if not blockers else NodeExecutionState.BLOCKED
            ),
            input_refs=_node_input_refs(request),
            output_role_plan={
                spec.output_role: {
                    "relative_path": request.output_relative_path,
                    "utility": spec.utility,
                    "source_artifact_sha256": request.input_artifact.sha256,
                }
            },
            authorization_ticket_ref=(
                request.authorization_ticket_ref.ref_id
                if request.authorization_ticket_ref is not None
                else None
            ),
            failure_policy_ref="gaussian.recovery.checkpoint_postprocess.v1",
            resource_limits={
                "runner_profile_ref": request.resource_envelope.runner_profile_ref,
                "node_count": request.resource_envelope.node_count,
                "cpu_count": request.resource_envelope.cpu_count,
                "walltime_minutes": request.resource_envelope.walltime_minutes,
                "stop_conditions": request.resource_envelope.stop_conditions,
            },
            expected_output_roles=[spec.output_role],
            qualification_ceiling="engineering_validation",
        )
    )


def _build_command_manifest(
    request: GaussianPostprocessNodeRequest,
    spec: _OperationSpec,
) -> GaussianPostprocessCommandManifest:
    source = request.input_artifact.relative_path
    output = request.output_relative_path
    stdout_relative_path = None
    argv: tuple[str, ...]
    if request.operation == GaussianPostprocessOperation.CHECKPOINT_VALIDATE:
        argv = (spec.utility, source)
        stdout_relative_path = output
    elif request.operation == GaussianPostprocessOperation.FORMATTED_CHECKPOINT:
        argv = (spec.utility, source, output)
    elif request.operation == GaussianPostprocessOperation.GEOMETRY_EXTRACT:
        argv = (spec.utility, "-ichk", source, "-oxyz", "-")
        stdout_relative_path = output
    else:
        if request.cube_property is None:
            raise ValueError("cube_property is required for cube generation")
        cube_argument = {
            GaussianCubeProperty.DENSITY: "density=scf",
            GaussianCubeProperty.SPIN_DENSITY: "spin=scf",
            GaussianCubeProperty.ELECTROSTATIC_POTENTIAL: "potential=scf",
            GaussianCubeProperty.MOLECULAR_ORBITAL: f"mo={request.molecular_orbital}",
        }[request.cube_property]
        argv = (spec.utility, "0", cube_argument, source, output, request.grid, "h")
    return GaussianPostprocessCommandManifest.issue(
        operation=request.operation,
        module=request.module,
        utility=spec.utility,
        argv=argv,
        stdout_relative_path=stdout_relative_path,
        input_relative_path=source,
        output_relative_path=output,
    )


def _render_script(
    request: GaussianPostprocessNodeRequest,
    command_manifest: GaussianPostprocessCommandManifest,
) -> str:
    envelope = request.resource_envelope
    command = " ".join(command_manifest.argv)
    if command_manifest.stdout_relative_path is not None:
        command = f"{command} > {command_manifest.stdout_relative_path}"
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#SBATCH --nodes={envelope.node_count}",
            "#SBATCH --ntasks=1",
            f"#SBATCH --cpus-per-task={envelope.cpu_count}",
            f"#SBATCH --time={_slurm_walltime(envelope.walltime_minutes)}",
            "#SBATCH --output=gaussian-postprocess.%j.out",
            "#SBATCH --error=gaussian-postprocess.%j.err",
            "set -euo pipefail",
            f"module load {request.module}",
            f"test -f {request.input_artifact.relative_path}",
            f"command -v {command_manifest.utility} >/dev/null",
            command,
            f"test -s {request.output_relative_path}",
            "",
        ]
    )


def _slurm_walltime(total_minutes: int) -> str:
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}:00"


def _node_input_refs(request: GaussianPostprocessNodeRequest) -> list[str]:
    refs = [
        request.source_calculation_node_ref.ref_id,
        request.input_artifact.artifact_ref.ref_id,
    ]
    optional_refs = [
        request.approved_route_ref,
        request.checkpoint_policy_ref,
        request.resource_envelope_ref,
        request.authorization_ticket_ref,
    ]
    refs.extend(ref.ref_id for ref in optional_refs if ref is not None)
    if request.checkpoint_binding is not None:
        refs.append(request.checkpoint_binding.binding_id)
    if request.resource_binding is not None:
        refs.append(request.resource_binding.binding_id)
    if request.final_input_approval is not None:
        refs.append(request.final_input_approval.approval_id)
        approval_request = request.final_input_approval.request
        refs.extend(
            ref.ref_id
            for ref in [
                approval_request.research_decision_package_ref,
                approval_request.method_decision_ref,
                approval_request.modeling_decision_ref,
                approval_request.method_profile_ref,
            ]
            if ref is not None
        )
        refs.extend(ref.ref_id for ref in approval_request.parameter_decision_set_refs)
    return list(dict.fromkeys(refs))


def _gate(
    gate_id: str,
    blockers: list[str],
    evidence_ref: str,
) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Gaussian checkpoint postprocess gate passed."
            if not blockers
            else "Gaussian checkpoint postprocess gate blocked."
        ),
        evidence_refs=[evidence_ref],
        blockers=blockers,
        recommendations=[] if not blockers else ["resolve the listed blockers"],
    )


def _gate_blockers(gates: list[GateResult]) -> list[str]:
    return list(dict.fromkeys(blocker for gate in gates for blocker in gate.blockers))


def _runner_attempt_digest(request: GaussianPostprocessRunnerPackageRequest) -> str:
    return _canonical_sha256(request.model_dump(mode="json"))


def _canonical_sha256(payload: object) -> str:
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


__all__ = [
    "GAUSSIAN_CHECKPOINT_POSTPROCESS_CAPABILITY_ID",
    "GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION",
    "GaussianCubeProperty",
    "GaussianPostprocessArtifactBinding",
    "GaussianPostprocessCheckpointBinding",
    "GaussianPostprocessCommandManifest",
    "GaussianPostprocessNodePlan",
    "GaussianPostprocessNodeRequest",
    "GaussianPostprocessOperation",
    "GaussianPostprocessResourceBinding",
    "GaussianPostprocessRunnerPackage",
    "GaussianPostprocessRunnerPackageRequest",
    "build_gaussian_postprocess_node",
    "build_gaussian_postprocess_runner_package",
    "dispatch_gaussian_postprocess_node",
]
