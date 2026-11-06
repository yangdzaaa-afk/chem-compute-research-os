from __future__ import annotations

import math

from chem_compute_core.contracts import (
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    GateStatus,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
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
    method_profile_ref: str
    method_decision_ref: str | None = None
    modeling_decision_ref: str | None = None
    parameter_decision_set_refs: list[str] = Field(default_factory=list)
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    scientific_system: ScientificSystem
    coordinate_set_ref: DomainRef
    topology_review_packet: TopologyReviewPacket
    force_field_ref: str
    topology_asset_refs: list[str] = Field(min_length=1)
    coordinate_asset_refs: list[str] = Field(min_length=1)
    system_asset_refs: list[str] = Field(min_length=1)
    solvent_model_ref: str
    box_spec_ref: str
    constraint_profile_ref: str
    validation_receipt_refs: list[str] = Field(min_length=1)
    task_node_ref: str | None = None
    analysis_target: str | None = None
    source_refs: list[str] = Field(default_factory=list)
    decision_context: ScientificDecisionContext | None = None

    @model_validator(mode="after")
    def validate_request(self) -> MdSystemPreparationRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        require_non_empty(self.task_graph_ref, "task_graph_ref")
        require_non_empty(self.task_family_decision, "task_family_decision")
        require_non_empty(self.method_profile_ref, "method_profile_ref")
        if (
            self.scientific_system.structure_ref is None
            or self.scientific_system.structure_ref.ref_type != "canonical_structure"
        ):
            raise MdQualificationBoundaryError(
                "MD system preparation requires a canonical structure ref"
            )
        if self.coordinate_set_ref.ref_type != "coordinate_set":
            raise MdQualificationBoundaryError(
                "MD system preparation requires a coordinate-set ref"
            )
        require_non_empty(self.force_field_ref, "force_field_ref")
        require_non_empty_list(self.topology_asset_refs, "topology_asset_refs")
        require_non_empty_list(self.coordinate_asset_refs, "coordinate_asset_refs")
        require_non_empty_list(self.system_asset_refs, "system_asset_refs")
        _require_explicit_scientific_ref(self.solvent_model_ref, "solvent_model_ref")
        _require_explicit_scientific_ref(self.box_spec_ref, "box_spec_ref")
        _require_explicit_scientific_ref(
            self.constraint_profile_ref,
            "constraint_profile_ref",
        )
        require_non_empty_list(self.validation_receipt_refs, "validation_receipt_refs")
        if self.topology_review_packet.system_ref.ref_id != self.scientific_system.system_id:
            raise MdQualificationBoundaryError(
                "MD system preparation requires topology review for the same system"
            )
        _validate_force_field_compatibility(
            self.force_field_ref,
            self.topology_review_packet,
        )
        _validate_asset_refs_cover_explicit_roles(
            system_asset_refs=self.system_asset_refs,
            topology_asset_refs=self.topology_asset_refs,
            coordinate_asset_refs=self.coordinate_asset_refs,
        )
        if self.decision_context is not None:
            if self.method_decision_ref is None:
                raise ValueError("decision_context method decision does not match request")
            self.decision_context.validate_engine_bindings(
                research_decision_package_ref=self.research_decision_package_ref,
                task_graph_ref=self.task_graph_ref,
                method_decision_ref=self.method_decision_ref,
                modeling_decision_ref=self.modeling_decision_ref,
                parameter_decision_set_refs=self.parameter_decision_set_refs,
            )
            consumption = self.decision_context.require_decision_consumption(EngineFamily.MD)
            validate_md_decision_inputs(
                consumption,
                method_profile_ref=self.method_profile_ref,
                force_field_ref=self.force_field_ref,
                topology_asset_refs=self.topology_asset_refs,
            )
        return self


class MdSystemPreparationPreview(BaseModel):
    preview_id: str
    request_id: str
    system_ref: str
    canonical_object_ref: str
    coordinate_set_ref: str
    topology_review_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    method_profile_ref: str
    method_profile_engine_family: EngineFamily = EngineFamily.MD
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    task_family: str
    force_field_ref: str
    topology_asset_refs: list[str]
    coordinate_asset_refs: list[str]
    system_asset_refs: list[str]
    solvent_model_ref: str
    box_spec_ref: str
    constraint_profile_ref: str
    validation_receipt_refs: list[str]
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
        require_non_empty(self.canonical_object_ref, "canonical_object_ref")
        require_non_empty(self.coordinate_set_ref, "coordinate_set_ref")
        require_non_empty(self.method_profile_ref, "method_profile_ref")
        if self.method_profile_engine_family != EngineFamily.MD:
            raise MdQualificationBoundaryError(
                "MD system preview requires an MD method profile"
            )
        require_non_empty_list(self.topology_asset_refs, "topology_asset_refs")
        require_non_empty_list(self.coordinate_asset_refs, "coordinate_asset_refs")
        _require_explicit_scientific_ref(self.solvent_model_ref, "solvent_model_ref")
        _require_explicit_scientific_ref(self.box_spec_ref, "box_spec_ref")
        _require_explicit_scientific_ref(
            self.constraint_profile_ref,
            "constraint_profile_ref",
        )
        require_non_empty_list(self.validation_receipt_refs, "validation_receipt_refs")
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
    structure_ref = request.scientific_system.structure_ref
    if structure_ref is None:
        raise MdQualificationBoundaryError(
            "MD system preparation requires a canonical structure ref"
        )
    topology_complete = _topology_complete(request.topology_review_packet)
    blockers = _system_blockers(request.topology_review_packet, topology_complete)
    return MdSystemPreparationPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        system_ref=request.scientific_system.system_id,
        canonical_object_ref=structure_ref.ref_id,
        coordinate_set_ref=request.coordinate_set_ref.ref_id,
        topology_review_ref=request.topology_review_packet.topology_review_packet_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        method_profile_ref=request.method_profile_ref,
        method_profile_sha256=request.method_profile_sha256,
        task_family=normalize_md_task_family(request.task_family_decision).value,
        force_field_ref=request.force_field_ref,
        topology_asset_refs=list(request.topology_asset_refs),
        coordinate_asset_refs=list(request.coordinate_asset_refs),
        system_asset_refs=list(request.system_asset_refs),
        solvent_model_ref=request.solvent_model_ref,
        box_spec_ref=request.box_spec_ref,
        constraint_profile_ref=request.constraint_profile_ref,
        validation_receipt_refs=list(request.validation_receipt_refs),
        planned_system_roles=_planned_system_roles(request),
        blockers=blockers,
        warnings=list(request.topology_review_packet.warnings),
        next_actions=_next_actions(blockers),
        topology_complete=topology_complete,
        system_asset_ready=topology_complete and not blockers,
        source_refs=list(request.source_refs),
    )


def validate_md_decision_inputs(
    consumption: ScientificDecisionConsumption,
    *,
    method_profile_ref: str,
    force_field_ref: str,
    topology_asset_refs: list[str],
    ensemble: str | None = None,
    backend_profile_ref: str | None = None,
    temperature_k: float | None = None,
    pressure_bar: float | None = None,
    timestep_fs: float | None = None,
    thermostat_profile_ref: str | None = None,
    barostat_profile_ref: str | None = None,
    equilibration_duration_ps: float | None = None,
    duration_ps: float | None = None,
    trajectory_stride_steps: int | None = None,
) -> None:
    if consumption.method_decision.payload.get("method_profile_ref") != method_profile_ref:
        raise MdQualificationBoundaryError(
            "MD method_profile_ref does not match the authoritative method decision"
        )

    md_system_model = consumption.modeling_decision.payload.get("md_system_model")
    if (
        not isinstance(md_system_model, dict)
        or md_system_model.get("force_field_ref") != force_field_ref
    ):
        raise MdQualificationBoundaryError(
            "MD force_field_ref does not match the authoritative modeling decision"
        )
    if ensemble is not None and md_system_model.get("ensemble") != ensemble:
        raise MdQualificationBoundaryError(
            "MD ensemble does not match the authoritative modeling decision"
        )
    topology_ref = md_system_model.get("topology_ref")
    if not isinstance(topology_ref, str) or topology_ref not in topology_asset_refs:
        raise MdQualificationBoundaryError(
            "MD topology assets do not match the authoritative modeling decision"
        )

    parameter_values = consumption.parameter_values_for_engine(EngineFamily.MD)
    if ensemble is not None and ensemble != "NPT" and any(
        parameter_values.get(key) is not None
        for key in ("parameter.md.pressure", "parameter.md.barostat")
    ):
        raise MdQualificationBoundaryError(
            "MD pressure and barostat decisions require an NPT ensemble"
        )
    force_field_values = [
        parameter_values[key]
        for key in ("parameter.md.force_field", "md.force_field_ref")
        if key in parameter_values
    ]
    if not force_field_values or any(value != force_field_ref for value in force_field_values):
        raise MdQualificationBoundaryError(
            "MD force_field_ref does not match authoritative parameter decisions"
        )

    if (
        backend_profile_ref is not None
        and parameter_values.get("parameter.md.backend") != backend_profile_ref
    ):
        raise MdQualificationBoundaryError(
            "MD backend profile does not match authoritative parameter decisions"
        )
    if temperature_k is not None and _authoritative_quantity_value(
        parameter_values, "parameter.md.temperature", "K"
    ) != temperature_k:
        raise MdQualificationBoundaryError(
            "MD temperature does not match authoritative parameter decisions"
        )
    if pressure_bar is not None and _authoritative_quantity_value(
        parameter_values, "parameter.md.pressure", "bar"
    ) != pressure_bar:
        raise MdQualificationBoundaryError(
            "MD pressure does not match authoritative parameter decisions"
        )
    if timestep_fs is not None and _authoritative_quantity_value(
        parameter_values, "parameter.md.timestep", "fs"
    ) != timestep_fs:
        raise MdQualificationBoundaryError(
            "MD timestep does not match authoritative parameter decisions"
        )
    if thermostat_profile_ref is not None and parameter_values.get(
        "parameter.md.thermostat"
    ) != thermostat_profile_ref:
        raise MdQualificationBoundaryError(
            "MD thermostat does not match authoritative parameter decisions"
        )
    if barostat_profile_ref is not None and parameter_values.get(
        "parameter.md.barostat"
    ) != barostat_profile_ref:
        raise MdQualificationBoundaryError(
            "MD barostat does not match authoritative parameter decisions"
        )
    if equilibration_duration_ps is not None and _authoritative_quantity_value(
        parameter_values, "parameter.md.equilibration_length", "ps"
    ) != equilibration_duration_ps:
        raise MdQualificationBoundaryError(
            "MD equilibration duration does not match authoritative parameter decisions"
        )
    if duration_ps is not None and _authoritative_quantity_value(
        parameter_values, "parameter.md.production_length", "ps"
    ) != duration_ps:
        raise MdQualificationBoundaryError(
            "MD duration does not match authoritative parameter decisions"
        )
    if trajectory_stride_steps is not None:
        authoritative_stride = parameter_values.get(
            "parameter.md.trajectory_stride_steps"
        )
        if (
            not isinstance(authoritative_stride, int)
            or isinstance(authoritative_stride, bool)
            or authoritative_stride != trajectory_stride_steps
        ):
            raise MdQualificationBoundaryError(
                "MD trajectory stride does not match authoritative parameter decisions"
            )


def _authoritative_quantity_value(
    parameter_values: dict[str, object], parameter_ref: str, expected_unit: str
) -> float:
    value = parameter_values.get(parameter_ref)
    if not isinstance(value, dict):
        raise MdQualificationBoundaryError(
            f"{parameter_ref} must provide an explicit value and unit"
        )
    quantity_value = value.get("value")
    if (
        not isinstance(quantity_value, (int, float))
        or isinstance(quantity_value, bool)
        or not math.isfinite(float(quantity_value))
        or value.get("unit") != expected_unit
    ):
        raise MdQualificationBoundaryError(
            f"{parameter_ref} must use a finite numeric value in {expected_unit}"
        )
    return float(quantity_value)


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


_UNSAFE_DEFAULT_REF_VALUES = {
    "auto",
    "default",
    "implicit",
    "implicit_default",
    "infer",
    "inferred",
    "unspecified",
}


def _require_explicit_scientific_ref(value: str, field_name: str) -> None:
    require_non_empty(value, field_name)
    if value.strip().lower() in _UNSAFE_DEFAULT_REF_VALUES:
        raise MdQualificationBoundaryError(
            f"MD system preparation requires explicit {field_name}, not {value!r}"
        )


def _validate_force_field_compatibility(
    force_field_ref: str,
    topology: TopologyReviewPacket,
) -> None:
    compatible_refs = _compatible_force_field_refs(topology)
    if not compatible_refs:
        raise MdQualificationBoundaryError(
            "MD system preparation requires force field compatibility metadata"
        )
    if force_field_ref not in compatible_refs:
        raise MdQualificationBoundaryError(
            f"MD system preparation force field {force_field_ref!r} is not compatible "
            f"with topology review {topology.topology_review_packet_id!r}"
        )


def _compatible_force_field_refs(topology: TopologyReviewPacket) -> list[str]:
    refs = topology.metadata.get("compatible_force_field_refs")
    if isinstance(refs, list):
        return [str(ref) for ref in refs if str(ref).strip()]
    ref = topology.metadata.get("force_field_ref")
    return [str(ref)] if ref else []


def _validate_asset_refs_cover_explicit_roles(
    *,
    system_asset_refs: list[str],
    topology_asset_refs: list[str],
    coordinate_asset_refs: list[str],
) -> None:
    declared_assets = set(system_asset_refs)
    required_assets = [*topology_asset_refs, *coordinate_asset_refs]
    missing = [asset_ref for asset_ref in required_assets if asset_ref not in declared_assets]
    if missing:
        raise MdQualificationBoundaryError(
            "MD system preparation requires topology and coordinate assets to be "
            f"listed in system_asset_refs: {missing}"
        )
