from __future__ import annotations

from chem_compute_core.contracts import (
    EvidenceLevel,
    GateStatus,
    ScientificSystem,
    TopologyReviewPacket,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.task_families import (
    FORBIDDEN_OUTPUTS,
    FORBIDDEN_SIDE_EFFECTS,
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    MdTaskFamily,
    normalize_md_task_family,
    require_non_empty,
    require_non_empty_list,
)


class MdSystemPreparationRequest(BaseModel):
    request_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    task_family_decision: str
    scientific_system: ScientificSystem
    topology_review_packet: TopologyReviewPacket
    force_field_ref: str
    system_asset_refs: list[str] = Field(min_length=1)
    task_node_ref: str | None = None
    analysis_target: str | None = None
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MdSystemPreparationRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        require_non_empty(self.task_graph_ref, "task_graph_ref")
        require_non_empty(self.task_family_decision, "task_family_decision")
        require_non_empty(self.force_field_ref, "force_field_ref")
        require_non_empty_list(self.system_asset_refs, "system_asset_refs")
        if self.topology_review_packet.system_ref.ref_id != self.scientific_system.system_id:
            raise MdQualificationBoundaryError(
                "MD system preparation requires topology review for the same system"
            )
        return self


class MdSystemPreparationPreview(BaseModel):
    preview_id: str
    request_id: str
    system_ref: str
    topology_review_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    task_family: str
    force_field_ref: str
    system_asset_refs: list[str]
    planned_system_roles: list[str]
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    topology_complete: bool = False
    system_asset_ready: bool = False
    simulation_ready: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_system_approved: bool = False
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
    def enforce_preview_boundary(self) -> MdSystemPreparationPreview:
        require_non_empty(self.preview_id, "preview_id")
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.system_ref, "system_ref")
        if self.writes_files:
            raise MdForbiddenSideEffectError("MD system preview must not write files")
        if self.creates_run_directory:
            raise MdForbiddenSideEffectError(
                "MD system preview must not create a run directory"
            )
        if self.final_system_approved:
            raise MdQualificationBoundaryError(
                "MD system preview cannot approve final systems"
            )
        if self.simulation_ready:
            raise MdQualificationBoundaryError(
                "MD system preview cannot mark systems simulation ready"
            )
        if self.rejected_remote_execution is not True:
            raise MdForbiddenSideEffectError(
                "MD system preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise MdQualificationBoundaryError(
                "MD system preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD system preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MdQualificationBoundaryError(
                "MD system preview evidence must remain dry_run"
            )
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MdForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MdForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if self.blockers and self.system_asset_ready:
            raise MdQualificationBoundaryError(
                "blocked MD system previews cannot be marked asset ready"
            )
        return self


def prepare_md_system_preview(
    request: MdSystemPreparationRequest,
) -> MdSystemPreparationPreview:
    topology_complete = _topology_complete(request.topology_review_packet)
    blockers = _system_blockers(request.topology_review_packet, topology_complete)
    return MdSystemPreparationPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        system_ref=request.scientific_system.system_id,
        topology_review_ref=request.topology_review_packet.topology_review_packet_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        task_family=normalize_md_task_family(request.task_family_decision).value,
        force_field_ref=request.force_field_ref,
        system_asset_refs=list(request.system_asset_refs),
        planned_system_roles=_planned_system_roles(request),
        blockers=blockers,
        warnings=list(request.topology_review_packet.warnings),
        next_actions=_next_actions(blockers),
        topology_complete=topology_complete,
        system_asset_ready=topology_complete and not blockers,
        source_refs=list(request.source_refs),
    )


def _topology_complete(topology: TopologyReviewPacket) -> bool:
    blocked_statuses = {GateStatus.FAIL, GateStatus.BLOCKED}
    return (
        not topology.missing_atoms
        and not topology.missing_bonds
        and topology.charge_balance_status not in blocked_statuses
        and topology.parameterization_status not in blocked_statuses
        and not topology.human_review_required
    )


def _system_blockers(
    topology: TopologyReviewPacket,
    topology_complete: bool,
) -> list[str]:
    blockers = list(topology.blockers)
    if topology.missing_atoms:
        blockers.append("topology_missing_atoms")
    if topology.missing_bonds:
        blockers.append("topology_missing_bonds")
    if topology.charge_balance_status in {GateStatus.FAIL, GateStatus.BLOCKED}:
        blockers.append("charge_balance_not_ready")
    if topology.parameterization_status in {GateStatus.FAIL, GateStatus.BLOCKED}:
        blockers.append("parameterization_not_ready")
    if topology.human_review_required:
        blockers.append("topology_human_review_required")
    if not topology_complete and not blockers:
        blockers.append("topology_completeness_not_proven")
    return list(dict.fromkeys(blockers))


def _planned_system_roles(request: MdSystemPreparationRequest) -> list[str]:
    task_family = normalize_md_task_family(request.task_family_decision)
    if task_family == MdTaskFamily.DIFFUSION:
        roles = ["solution_system", "force_field_bound"]
        if request.analysis_target:
            roles.append("diffusion_analysis_target")
        return roles
    if task_family == MdTaskFamily.FREE_ENERGY:
        return ["md_system", "force_field_bound", "free_energy_protocol_target"]
    if task_family == MdTaskFamily.INTERFACE_ELECTROLYTE:
        return ["interface_system", "force_field_bound", "density_or_rdf_target"]
    return ["md_system", "force_field_bound", f"{task_family.value}_target"]


def _next_actions(blockers: list[str]) -> list[str]:
    if blockers:
        return ["return_to_md_system_or_topology_review"]
    return [
        "continue_to_md_protocol_preview",
        "keep_simulation_readiness_blocked_until_protocol_and_authorization_gates",
    ]
