from __future__ import annotations

from chem_compute_core.contracts import EvidenceLevel
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.backend_select import (
    MdBackendPreview,
    MdBackendPreviewRequest,
    preview_md_backend,
)
from chem_compute_md.system_prepare import MdSystemPreparationPreview
from chem_compute_md.task_families import (
    FORBIDDEN_OUTPUTS,
    FORBIDDEN_SIDE_EFFECTS,
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    require_non_empty,
    require_non_empty_list,
)


class MdProtocolPreviewRequest(BaseModel):
    request_id: str
    system_preparation_preview: MdSystemPreparationPreview
    backend_preview: MdBackendPreview
    force_field_ref: str
    ensemble: str
    temperature_k: float
    timestep_fs: float
    duration_ps: float
    analysis_targets: list[str] = Field(default_factory=list)
    pressure_bar: float | None = None
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MdProtocolPreviewRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.force_field_ref, "force_field_ref")
        require_non_empty(self.ensemble, "ensemble")
        if self.analysis_targets:
            require_non_empty_list(self.analysis_targets, "analysis_targets")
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
                "MD protocol preview requires system and backend previews from the "
                "same task graph"
            )
        if self.system_preparation_preview.side_effect_level != "P0":
            raise MdForbiddenSideEffectError(
                "MD protocol preview requires a P0 system preview"
            )
        if self.backend_preview.side_effect_level != "P0":
            raise MdForbiddenSideEffectError(
                "MD protocol preview requires a P0 backend preview"
            )
        if self.temperature_k <= 0:
            raise ValueError("temperature_k must be positive")
        if self.timestep_fs <= 0:
            raise ValueError("timestep_fs must be positive")
        if self.duration_ps <= 0:
            raise ValueError("duration_ps must be positive")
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
    force_field_ref: str
    ensemble: str
    temperature_k: float
    pressure_bar: float | None = None
    timestep_fs: float
    duration_ps: float
    analysis_targets: list[str] = Field(default_factory=list)
    command_manifest: list[str] = Field(default_factory=list)
    input_manifest: list[str] = Field(default_factory=list)
    attempt_summary_preview: dict[str, object] = Field(default_factory=dict)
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
            raise MdForbiddenSideEffectError(
                "MD protocol preview must not create a run directory"
            )
        if self.final_protocol_approved:
            raise MdQualificationBoundaryError(
                "MD protocol preview cannot approve final protocols"
            )
        if self.rejected_remote_execution is not True:
            raise MdForbiddenSideEffectError(
                "MD protocol preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise MdQualificationBoundaryError(
                "MD protocol preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD protocol preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MdQualificationBoundaryError(
                "MD protocol preview evidence must remain dry_run"
            )
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MdForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MdForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if self.blockers and self.materialization_preview_ready:
            raise MdQualificationBoundaryError(
                "blocked MD protocols cannot be marked materialization preview ready"
            )
        return self


def compile_md_protocol_preview(
    request: MdProtocolPreviewRequest,
) -> MdProtocolPreviewPackage:
    blockers = _protocol_blockers(request)
    selected_backend = request.backend_preview.selected_backend
    return MdProtocolPreviewPackage(
        protocol_preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        system_preview_ref=request.system_preparation_preview.preview_id,
        backend_preview_ref=request.backend_preview.preview_id,
        research_decision_package_ref=request.backend_preview.research_decision_package_ref,
        task_graph_ref=request.backend_preview.task_graph_ref,
        task_family=request.system_preparation_preview.task_family,
        selected_backend=selected_backend,
        force_field_ref=request.force_field_ref,
        ensemble=request.ensemble,
        temperature_k=request.temperature_k,
        pressure_bar=request.pressure_bar,
        timestep_fs=request.timestep_fs,
        duration_ps=request.duration_ps,
        analysis_targets=list(request.analysis_targets),
        command_manifest=[
            f"blocked: MD protocol preview for {request.request_id}",
            "blocked: no materialization without final protocol approval",
            "blocked: no runner dispatch without real compute authorization",
        ],
        input_manifest=[
            "system.topology_ref",
            "protocol.force_field_ref",
            "protocol.ensemble_temperature_timestep_duration",
            "analysis.metric_targets",
        ],
        attempt_summary_preview={
            "backend": selected_backend,
            "duration_ps": request.duration_ps,
            "timestep_fs": request.timestep_fs,
            "analysis_targets": list(request.analysis_targets),
            "execution_state": "blocked",
        },
        backend_decision_reasons=_backend_decision_reasons(request.backend_preview),
        blockers=blockers,
        warnings=list(request.system_preparation_preview.warnings),
        next_actions=_next_actions(blockers),
        materialization_preview_ready=not blockers,
        source_refs=list(request.source_refs),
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

__all__ = [
    "MdBackendPreview",
    "MdBackendPreviewRequest",
    "MdProtocolPreviewPackage",
    "MdProtocolPreviewRequest",
    "compile_md_protocol_preview",
    "preview_md_backend",
]
