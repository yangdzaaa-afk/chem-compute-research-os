from __future__ import annotations

import json

from chem_compute_core.contracts import (
    DecisionBoundInputManifest,
    EngineFamily,
    EvidenceLevel,
    ScientificDecisionContext,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.backend_select import (
    MdBackendPreview,
    MdBackendPreviewRequest,
    preview_md_backend,
)
from chem_compute_md.system_prepare import (
    MdSystemPreparationPreview,
    validate_md_decision_inputs,
)
from chem_compute_md.task_families import (
    FORBIDDEN_OUTPUTS,
    FORBIDDEN_SIDE_EFFECTS,
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    require_non_empty,
    require_non_empty_list,
)


class MdResourceEnvelope(BaseModel):
    runner_profile_ref: str
    node_count: int = Field(ge=1)
    task_count: int = Field(ge=1)
    cpu_cores: int = Field(ge=1)
    gpu_count: int = Field(ge=0)
    walltime_minutes: int = Field(ge=1)
    stop_conditions: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_resource_envelope(self) -> MdResourceEnvelope:
        require_non_empty(self.runner_profile_ref, "runner_profile_ref")
        require_non_empty_list(self.stop_conditions, "stop_conditions")
        return self


class MdTrajectoryExpectation(BaseModel):
    artifact_role: str
    format_ref: str
    sampling_ref: str

    @model_validator(mode="after")
    def validate_trajectory_expectation(self) -> MdTrajectoryExpectation:
        require_non_empty(self.artifact_role, "artifact_role")
        require_non_empty(self.format_ref, "format_ref")
        require_non_empty(self.sampling_ref, "sampling_ref")
        return self


class MdBackendRunnerPackage(BaseModel):
    package_id: str
    protocol_preview_ref: str
    selected_backend: str
    runner_profile_ref: str
    resource_envelope: MdResourceEnvelope
    trajectory_expectations: list[MdTrajectoryExpectation] = Field(min_length=1)
    expected_artifact_roles: list[str] = Field(min_length=1)
    stop_conditions: list[str] = Field(min_length=1)
    command_preview: list[str] = Field(min_length=1)
    collect_policy: str = "collect_md_required_outputs"
    failure_policy: str = "route_md_failures_to_recovery_policy"
    dispatch_state: str = "blocked"
    runner_dispatch_permitted: bool = False
    scheduler_submit_permitted: bool = False
    remote_mutation_permitted: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN

    @model_validator(mode="after")
    def validate_runner_package(self) -> MdBackendRunnerPackage:
        require_non_empty(self.package_id, "package_id")
        require_non_empty(self.protocol_preview_ref, "protocol_preview_ref")
        require_non_empty(self.selected_backend, "selected_backend")
        require_non_empty(self.runner_profile_ref, "runner_profile_ref")
        require_non_empty_list(self.expected_artifact_roles, "expected_artifact_roles")
        require_non_empty_list(self.stop_conditions, "stop_conditions")
        require_non_empty_list(self.command_preview, "command_preview")
        if self.runner_profile_ref != self.resource_envelope.runner_profile_ref:
            raise MdQualificationBoundaryError(
                "MD runner package runner_profile_ref must match the resource envelope"
            )
        if self.stop_conditions != self.resource_envelope.stop_conditions:
            raise MdQualificationBoundaryError(
                "MD runner package stop_conditions must match the resource envelope"
            )
        if self.dispatch_state != "blocked":
            raise MdForbiddenSideEffectError("MD runner package must stay blocked")
        if self.runner_dispatch_permitted:
            raise MdForbiddenSideEffectError("MD runner package cannot permit runner dispatch")
        if self.scheduler_submit_permitted:
            raise MdForbiddenSideEffectError("MD runner package cannot permit scheduler submission")
        if self.remote_mutation_permitted:
            raise MdForbiddenSideEffectError("MD runner package cannot permit remote mutation")
        if self.writes_files:
            raise MdForbiddenSideEffectError("MD runner package must not write files")
        if self.creates_run_directory:
            raise MdForbiddenSideEffectError("MD runner package must not create a run directory")
        if self.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD runner package must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MdQualificationBoundaryError("MD runner package evidence must remain dry_run")
        return self


class MdProtocolPreviewRequest(BaseModel):
    request_id: str
    system_preparation_preview: MdSystemPreparationPreview
    backend_preview: MdBackendPreview
    force_field_ref: str
    ensemble: str
    temperature_k: float
    timestep_fs: float
    duration_ps: float
    thermostat_profile_ref: str | None = None
    barostat_profile_ref: str | None = None
    equilibration_duration_ps: float | None = None
    trajectory_stride_steps: int | None = Field(default=None, ge=1, strict=True)
    resource_envelope: MdResourceEnvelope
    trajectory_expectations: list[MdTrajectoryExpectation] = Field(min_length=1)
    analysis_targets: list[str] = Field(default_factory=list)
    pressure_bar: float | None = None
    source_refs: list[str] = Field(default_factory=list)
    decision_context: ScientificDecisionContext | None = None

    @model_validator(mode="after")
    def validate_request(self) -> MdProtocolPreviewRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.force_field_ref, "force_field_ref")
        require_non_empty(self.ensemble, "ensemble")
        if self.analysis_targets:
            require_non_empty_list(self.analysis_targets, "analysis_targets")
        require_non_empty_list(
            [expectation.artifact_role for expectation in self.trajectory_expectations],
            "trajectory_expectations",
        )
        if (
            self.system_preparation_preview.research_decision_package_ref
            != self.backend_preview.research_decision_package_ref
        ):
            raise MdQualificationBoundaryError(
                "MD protocol preview requires system and backend previews from the "
                "same research decision package"
            )
        if self.system_preparation_preview.task_graph_ref != self.backend_preview.task_graph_ref:
            raise MdQualificationBoundaryError(
                "MD protocol preview requires system and backend previews from the same task graph"
            )
        if self.system_preparation_preview.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD protocol preview requires a P0 system preview")
        if self.backend_preview.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD protocol preview requires a P0 backend preview")
        if self.temperature_k <= 0:
            raise ValueError("temperature_k must be positive")
        if self.timestep_fs <= 0:
            raise ValueError("timestep_fs must be positive")
        if self.duration_ps <= 0:
            raise ValueError("duration_ps must be positive")
        if self.decision_context is not None:
            if (
                self.decision_context.research_decision_package_ref
                != self.system_preparation_preview.research_decision_package_ref
            ):
                raise MdQualificationBoundaryError(
                    "MD protocol decision context package ref does not match previews"
                )
            if (
                self.decision_context.task_graph_ref
                != self.system_preparation_preview.task_graph_ref
            ):
                raise MdQualificationBoundaryError(
                    "MD protocol decision context task graph ref does not match previews"
                )
            consumption = self.decision_context.require_decision_consumption(EngineFamily.MD)
            if self.equilibration_duration_ps is None:
                raise MdQualificationBoundaryError(
                    "decision-bound MD protocol requires an equilibration duration"
                )
            if self.trajectory_stride_steps is None:
                raise MdQualificationBoundaryError(
                    "decision-bound MD protocol requires a trajectory stride"
                )
            if self.thermostat_profile_ref is None:
                raise MdQualificationBoundaryError(
                    "decision-bound MD protocol requires a thermostat profile"
                )
            require_non_empty(self.thermostat_profile_ref, "thermostat_profile_ref")
            if self.backend_preview.backend_profile_ref is None:
                raise MdQualificationBoundaryError(
                    "decision-bound MD protocol requires a backend profile"
                )
            require_non_empty(
                self.backend_preview.backend_profile_ref,
                "backend_profile_ref",
            )
            if self.ensemble == "NPT" and (
                self.pressure_bar is None or self.barostat_profile_ref is None
            ):
                raise MdQualificationBoundaryError(
                    "decision-bound NPT protocol requires pressure and barostat decisions"
                )
            if self.barostat_profile_ref is not None:
                require_non_empty(self.barostat_profile_ref, "barostat_profile_ref")
            if self.ensemble != "NPT" and (
                self.pressure_bar is not None or self.barostat_profile_ref is not None
            ):
                raise MdQualificationBoundaryError(
                    "decision-bound pressure and barostat require an NPT ensemble"
                )
            validate_md_decision_inputs(
                consumption,
                method_profile_ref=self.system_preparation_preview.method_profile_ref,
                force_field_ref=self.force_field_ref,
                topology_asset_refs=self.system_preparation_preview.topology_asset_refs,
                ensemble=self.ensemble,
                backend_profile_ref=self.backend_preview.backend_profile_ref,
                temperature_k=self.temperature_k,
                pressure_bar=self.pressure_bar,
                timestep_fs=self.timestep_fs,
                thermostat_profile_ref=self.thermostat_profile_ref,
                barostat_profile_ref=self.barostat_profile_ref,
                equilibration_duration_ps=self.equilibration_duration_ps,
                duration_ps=self.duration_ps,
                trajectory_stride_steps=self.trajectory_stride_steps,
            )
        return self


class MdProtocolPreviewPackage(BaseModel):
    protocol_preview_id: str
    request_id: str
    system_preview_ref: str
    backend_preview_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    task_family: str
    selected_backend: str | None
    backend_profile_ref: str | None
    force_field_ref: str
    ensemble: str
    temperature_k: float
    pressure_bar: float | None = None
    timestep_fs: float
    duration_ps: float
    thermostat_profile_ref: str | None = None
    barostat_profile_ref: str | None = None
    equilibration_duration_ps: float | None = None
    trajectory_stride_steps: int | None = None
    analysis_targets: list[str] = Field(default_factory=list)
    command_manifest: list[str] = Field(default_factory=list)
    input_manifest: list[str] = Field(default_factory=list)
    attempt_summary_preview: dict[str, object] = Field(default_factory=dict)
    resource_envelope: MdResourceEnvelope
    trajectory_expectations: list[MdTrajectoryExpectation] = Field(min_length=1)
    decision_bound_input_manifest: DecisionBoundInputManifest | None = None
    runner_package: MdBackendRunnerPackage | None = None
    backend_decision_reasons: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    materialization_preview_ready: bool = True
    authorized_materialization_ready: bool = False
    execution_blocked: bool = True
    writes_files: bool = False
    creates_run_directory: bool = False
    final_protocol_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    source_refs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_protocol_boundary(self) -> MdProtocolPreviewPackage:
        require_non_empty(self.protocol_preview_id, "protocol_preview_id")
        require_non_empty(self.request_id, "request_id")
        if self.authorized_materialization_ready:
            raise MdQualificationBoundaryError(
                "MD protocol preview cannot authorize materialization"
            )
        if not self.execution_blocked:
            raise MdForbiddenSideEffectError("MD protocol preview must block execution")
        if self.writes_files:
            raise MdForbiddenSideEffectError("MD protocol preview must not write files")
        if self.creates_run_directory:
            raise MdForbiddenSideEffectError("MD protocol preview must not create a run directory")
        if self.final_protocol_approved:
            raise MdQualificationBoundaryError("MD protocol preview cannot approve final protocols")
        if self.rejected_remote_execution is not True:
            raise MdForbiddenSideEffectError("MD protocol preview must reject remote execution")
        if self.qualification_ceiling != "fixture_validated_only":
            raise MdQualificationBoundaryError(
                "MD protocol preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD protocol preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MdQualificationBoundaryError("MD protocol preview evidence must remain dry_run")
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MdForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MdForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if self.blockers and self.materialization_preview_ready:
            raise MdQualificationBoundaryError(
                "blocked MD protocols cannot be marked materialization preview ready"
            )
        if not self.blockers and self.runner_package is None:
            raise MdQualificationBoundaryError(
                "unblocked MD protocols require a runner package preview"
            )
        if self.blockers and self.runner_package is not None:
            raise MdQualificationBoundaryError(
                "blocked MD protocols cannot emit a runner package preview"
            )
        if self.decision_bound_input_manifest is not None:
            if self.decision_bound_input_manifest.engine_family != EngineFamily.MD:
                raise MdQualificationBoundaryError(
                    "MD protocol input manifest must use the MD engine family"
                )
            if self.decision_bound_input_manifest.candidate_ref != self.protocol_preview_id:
                raise MdQualificationBoundaryError(
                    "MD protocol input manifest candidate ref does not match preview"
                )
        return self


def compile_md_protocol_preview(
    request: MdProtocolPreviewRequest,
) -> MdProtocolPreviewPackage:
    blockers = _protocol_blockers(request)
    selected_backend = request.backend_preview.selected_backend
    runner_package = _build_runner_package(request, blockers)
    protocol_preview_id = f"{request.request_id}.preview"
    decision_bound_input_manifest = None
    if request.decision_context is not None:
        compiled_payload = _compiled_input_bytes(request)
        decision_bound_input_manifest = issue_decision_bound_input_manifest(
            engine_family=EngineFamily.MD,
            candidate_ref=protocol_preview_id,
            decision_context=request.decision_context,
            files=(
                compiled_input_file_binding(
                    relative_path="md-protocol-preview.json",
                    role="md_compiled_protocol",
                    content=compiled_payload,
                ),
            ),
        )
    return MdProtocolPreviewPackage(
        protocol_preview_id=protocol_preview_id,
        request_id=request.request_id,
        system_preview_ref=request.system_preparation_preview.preview_id,
        backend_preview_ref=request.backend_preview.preview_id,
        research_decision_package_ref=request.backend_preview.research_decision_package_ref,
        task_graph_ref=request.backend_preview.task_graph_ref,
        task_family=request.system_preparation_preview.task_family,
        selected_backend=selected_backend,
        backend_profile_ref=request.backend_preview.backend_profile_ref,
        force_field_ref=request.force_field_ref,
        ensemble=request.ensemble,
        temperature_k=request.temperature_k,
        pressure_bar=request.pressure_bar,
        timestep_fs=request.timestep_fs,
        duration_ps=request.duration_ps,
        thermostat_profile_ref=request.thermostat_profile_ref,
        barostat_profile_ref=request.barostat_profile_ref,
        equilibration_duration_ps=request.equilibration_duration_ps,
        trajectory_stride_steps=request.trajectory_stride_steps,
        analysis_targets=list(request.analysis_targets),
        resource_envelope=request.resource_envelope,
        trajectory_expectations=list(request.trajectory_expectations),
        decision_bound_input_manifest=decision_bound_input_manifest,
        runner_package=runner_package,
        command_manifest=[
            f"blocked: MD protocol preview for {request.request_id}",
            "blocked: no materialization without final protocol approval",
            "blocked: no runner dispatch without real compute authorization",
        ],
        input_manifest=[
            "system.topology_ref",
            "system.coordinate_ref",
            "protocol.force_field_ref",
            "protocol.ensemble_backend_force_field_temperature_pressure_timestep",
            "protocol.thermostat_barostat_equilibration_production",
            "protocol.trajectory_stride_steps",
            "protocol.resource_envelope",
            "protocol.stop_conditions",
            "protocol.trajectory_expectations",
            "analysis.metric_targets",
        ],
        attempt_summary_preview={
            "backend": selected_backend,
            "duration_ps": request.duration_ps,
            "timestep_fs": request.timestep_fs,
            "analysis_targets": list(request.analysis_targets),
            "runner_package_id": runner_package.package_id if runner_package else None,
            "execution_state": "blocked",
        },
        backend_decision_reasons=_backend_decision_reasons(request.backend_preview),
        blockers=blockers,
        warnings=list(request.system_preparation_preview.warnings),
        next_actions=_next_actions(blockers),
        materialization_preview_ready=not blockers,
        source_refs=list(request.source_refs),
    )


def _compiled_input_bytes(
    request: MdProtocolPreviewRequest,
    *,
    system_preview: MdSystemPreparationPreview | None = None,
    backend_profile_ref: str | None = None,
    selected_backend: str | None = None,
) -> bytes:
    backend_preview = request.backend_preview
    return json.dumps(
        {
            "system_preview": (system_preview or request.system_preparation_preview).model_dump(
                mode="json"
            ),
            "protocol": {
                "backend_profile_ref": (
                    backend_profile_ref
                    if backend_profile_ref is not None
                    else backend_preview.backend_profile_ref
                    if backend_preview is not None
                    else None
                ),
                "selected_backend": (
                    selected_backend
                    if selected_backend is not None
                    else backend_preview.selected_backend
                    if backend_preview is not None
                    else None
                ),
                "force_field_ref": request.force_field_ref,
                "ensemble": request.ensemble,
                "temperature_k": request.temperature_k,
                "pressure_bar": request.pressure_bar,
                "timestep_fs": request.timestep_fs,
                "duration_ps": request.duration_ps,
                "thermostat_profile_ref": request.thermostat_profile_ref,
                "barostat_profile_ref": request.barostat_profile_ref,
                "equilibration_duration_ps": request.equilibration_duration_ps,
                "trajectory_stride_steps": request.trajectory_stride_steps,
                "analysis_targets": list(request.analysis_targets),
                "trajectory_expectations": [
                    item.model_dump(mode="json") for item in request.trajectory_expectations
                ],
                "resource_envelope": request.resource_envelope.model_dump(mode="json"),
            },
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def decision_bound_manifest_for_protocol(
    system_preview: MdSystemPreparationPreview,
    protocol_preview: MdProtocolPreviewPackage,
) -> DecisionBoundInputManifest:
    manifest = protocol_preview.decision_bound_input_manifest
    if manifest is None:
        raise MdQualificationBoundaryError("MD decision-bound input manifest is required")
    return issue_decision_bound_input_manifest(
        engine_family=EngineFamily.MD,
        candidate_ref=protocol_preview.protocol_preview_id,
        decision_context=manifest.decision_context,
        files=(
            compiled_input_file_binding(
                relative_path="md-protocol-preview.json",
                role="md_compiled_protocol",
                content=compiled_md_protocol_bytes(system_preview, protocol_preview),
            ),
        ),
    )


def compiled_md_protocol_bytes(
    system_preview: MdSystemPreparationPreview,
    protocol_preview: MdProtocolPreviewPackage,
) -> bytes:
    """Return the exact decision-bound protocol bytes approved for materialization."""

    manifest = protocol_preview.decision_bound_input_manifest
    if manifest is None:
        raise MdQualificationBoundaryError("MD decision-bound input manifest is required")
    request = MdProtocolPreviewRequest.model_construct(
        request_id=protocol_preview.request_id,
        system_preparation_preview=None,
        backend_preview=None,
        force_field_ref=protocol_preview.force_field_ref,
        ensemble=protocol_preview.ensemble,
        temperature_k=protocol_preview.temperature_k,
        pressure_bar=protocol_preview.pressure_bar,
        timestep_fs=protocol_preview.timestep_fs,
        duration_ps=protocol_preview.duration_ps,
        thermostat_profile_ref=protocol_preview.thermostat_profile_ref,
        barostat_profile_ref=protocol_preview.barostat_profile_ref,
        equilibration_duration_ps=protocol_preview.equilibration_duration_ps,
        trajectory_stride_steps=protocol_preview.trajectory_stride_steps,
        resource_envelope=protocol_preview.resource_envelope,
        trajectory_expectations=protocol_preview.trajectory_expectations,
        analysis_targets=protocol_preview.analysis_targets,
    )
    return _compiled_input_bytes(
        request,
        system_preview=system_preview,
        backend_profile_ref=protocol_preview.backend_profile_ref,
        selected_backend=protocol_preview.selected_backend,
    )


def _protocol_blockers(request: MdProtocolPreviewRequest) -> list[str]:
    blockers = [
        *request.system_preparation_preview.blockers,
        *request.backend_preview.unsupported_reasons,
    ]
    if not request.system_preparation_preview.system_asset_ready:
        blockers.append("system_asset_not_ready")
    if request.backend_preview.selected_backend is None:
        blockers.append("supported_backend_required")
    if _runner_profile_mismatch(request):
        blockers.append("runner_profile_mismatch")
    if _unsupported_ensemble(request):
        blockers.append("unsupported_backend_ensemble")
    if _unsupported_trajectory_formats(request):
        blockers.append("unsupported_backend_trajectory_format")
    return list(dict.fromkeys(blockers))


def _backend_decision_reasons(preview: MdBackendPreview) -> list[str]:
    if preview.selected_backend is None:
        return ["no supported backend selected from candidate_backends"]
    return [f"selected {preview.selected_backend} from candidate_backends"]


def _next_actions(blockers: list[str]) -> list[str]:
    if blockers:
        return ["return_to_md_system_or_backend_preview"]
    return [
        "review_protocol_before_materialization",
        "record_compute_authorization_before_submit",
    ]


def _build_runner_package(
    request: MdProtocolPreviewRequest,
    blockers: list[str],
) -> MdBackendRunnerPackage | None:
    selected_backend = request.backend_preview.selected_backend
    if blockers or selected_backend is None:
        return None
    expected_artifact_roles = _expected_artifact_roles(request.trajectory_expectations)
    return MdBackendRunnerPackage(
        package_id=f"md-runner-package.{request.request_id}",
        protocol_preview_ref=f"{request.request_id}.preview",
        selected_backend=selected_backend,
        runner_profile_ref=request.resource_envelope.runner_profile_ref,
        resource_envelope=request.resource_envelope,
        trajectory_expectations=list(request.trajectory_expectations),
        expected_artifact_roles=expected_artifact_roles,
        stop_conditions=list(request.resource_envelope.stop_conditions),
        command_preview=[
            f"blocked: {selected_backend} runner package for {request.request_id}",
            f"runner_profile_ref={request.resource_envelope.runner_profile_ref}",
            "blocked: no dispatch without final protocol approval and compute authorization",
        ],
    )


def _expected_artifact_roles(
    trajectory_expectations: list[MdTrajectoryExpectation],
) -> list[str]:
    roles = ["topology", "coordinates", "protocol_manifest"]
    for expectation in trajectory_expectations:
        if expectation.artifact_role not in roles:
            roles.append(expectation.artifact_role)
    for role in ("checkpoint", "metrics_summary"):
        if role not in roles:
            roles.append(role)
    return roles


def _runner_profile_mismatch(request: MdProtocolPreviewRequest) -> bool:
    runner_profile_ref = request.backend_preview.runner_profile_ref
    return bool(
        runner_profile_ref and runner_profile_ref != request.resource_envelope.runner_profile_ref
    )


def _unsupported_ensemble(request: MdProtocolPreviewRequest) -> bool:
    if request.backend_preview.selected_backend is None:
        return False
    return request.ensemble.upper() not in {
        ensemble.upper() for ensemble in request.backend_preview.supported_ensembles
    }


def _unsupported_trajectory_formats(request: MdProtocolPreviewRequest) -> bool:
    if request.backend_preview.selected_backend is None:
        return False
    supported_formats = {
        format_ref.casefold() for format_ref in request.backend_preview.trajectory_formats
    }
    return any(
        expectation.artifact_role == "trajectory"
        and expectation.format_ref.casefold() not in supported_formats
        for expectation in request.trajectory_expectations
    )


__all__ = [
    "MdBackendPreview",
    "MdBackendPreviewRequest",
    "MdBackendRunnerPackage",
    "MdProtocolPreviewPackage",
    "MdProtocolPreviewRequest",
    "MdResourceEnvelope",
    "MdTrajectoryExpectation",
    "compile_md_protocol_preview",
    "compiled_md_protocol_bytes",
    "decision_bound_manifest_for_protocol",
    "preview_md_backend",
]
