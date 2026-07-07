from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from chem_compute_core.contracts import (
    ComputeAuthorization,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    Severity,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_vasp.task_families import (
    ForbiddenSideEffectError,
    QualificationBoundaryError,
    VaspTaskFamily,
    VaspTaskFamilyDecision,
)

_FORBIDDEN_OUTPUTS = {
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}
_FORBIDDEN_SIDE_EFFECTS = {
    "network_call",
    "remote_scheduler_submit",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "claim_release",
    "capability_registry_promotion",
}
_REQUIRED_TASK_FAMILY_INPUTS = {
    "task_family",
    "periodic_structure",
    "method_profile",
}
_PREVIEW_LIMITATION = (
    "Preview only: no final VASP input approval, file write, or execution approval "
    "is implied."
)
_MATERIALIZATION_BLOCKERS = [
    "final_input_approval_required_before_materialization",
    "potcar_policy_selection_required_before_materialization",
    "filesystem_materialization_requires_explicit_authorization",
]
_MATERIALIZATION_NEXT_ACTIONS = [
    "resolve_potcar_policy_and_license_boundary",
    "route_to_authorized_final_input_compiler_after_approval",
    "materialize_inputs_only_inside_authorized_workdir",
]
_MATERIALIZATION_AUTHORIZATION_COMMAND = "vasp.input.materialize"
_AUTHORIZATION_NEXT_ACTIONS = [
    "resolve_final_input_approval_before_materialization",
    "resolve_potcar_policy_and_license_boundary",
    "keep_filesystem_materialization_disabled_until_all_gates_pass",
]
_PREFLIGHT_NEXT_ACTIONS = [
    "keep_final_input_compiler_disabled_until_preflight_gates_pass",
    "resolve_potcar_policy_and_license_boundary",
    "materialize_inputs_only_inside_authorized_workdir_after_final_input_approval",
]


class VaspInputPreviewRequest(BaseModel):
    request_id: str
    research_decision_package_ref: str
    campaign_spec_ref: str | None = None
    task_graph_ref: str
    task_node_ref: str | None = None
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str] = Field(min_length=1)
    authorization_ticket_ref: str
    periodic_structure_ref: str
    method_profile_ref: str
    task_family_decision: VaspTaskFamilyDecision
    source_refs: list[str] = Field(default_factory=list)
    operator_ref: str | None = None

    @model_validator(mode="after")
    def validate_preview_request(self) -> VaspInputPreviewRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(
            self.research_decision_package_ref, "research_decision_package_ref"
        )
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty(
            self.authorization_ticket_ref, "authorization_ticket_ref"
        )
        _require_non_empty(self.periodic_structure_ref, "periodic_structure_ref")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty_list(
            self.parameter_decision_set_refs, "parameter_decision_set_refs"
        )
        _enforce_task_family_boundary(self.task_family_decision)
        return self


class VaspInputTextPreview(BaseModel):
    relative_path: str
    role: str
    preview_text: str | None = None
    write_mode: str
    would_write: bool = False
    evidence_level: str = "dry_run"
    qualification_ceiling: str = "fixture_validated_only"
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_text_preview_boundary(self) -> VaspInputTextPreview:
        _require_non_empty(self.relative_path, "relative_path")
        _require_non_empty(self.role, "role")
        _require_non_empty(self.write_mode, "write_mode")
        if self.would_write:
            raise ForbiddenSideEffectError("VASP text previews must not write")
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError("VASP text previews must remain dry_run")
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP text previews cannot exceed fixture_validated_only"
            )
        if self.relative_path == "POTCAR":
            if self.write_mode != "selection_required":
                raise QualificationBoundaryError(
                    "POTCAR preview must require selection before final input"
                )
            if self.preview_text is not None:
                raise QualificationBoundaryError(
                    "POTCAR content must not be rendered by input preview"
                )
        else:
            if self.write_mode != "dry_run_preview":
                raise ForbiddenSideEffectError(
                    "VASP text previews must stay in dry_run_preview mode"
                )
            _require_non_empty(self.preview_text, "preview_text")
        return self


class VaspInputMaterializationReadiness(BaseModel):
    readiness_id: str
    task_id: str
    workdir: Path
    required_inputs: list[str]
    file_manifest: list[MaterializedInputFile]
    blockers: list[str] = Field(default_factory=lambda: list(_MATERIALIZATION_BLOCKERS))
    next_actions: list[str] = Field(
        default_factory=lambda: list(_MATERIALIZATION_NEXT_ACTIONS)
    )
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_materialization_readiness_boundary(
        self,
    ) -> VaspInputMaterializationReadiness:
        _require_non_empty(self.readiness_id, "readiness_id")
        _require_non_empty(self.task_id, "task_id")
        if self.required_inputs != ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            raise QualificationBoundaryError(
                "VASP materialization readiness must cover INCAR/KPOINTS/POSCAR/POTCAR"
            )
        if [item.relative_path for item in self.file_manifest] != self.required_inputs:
            raise QualificationBoundaryError(
                "VASP materialization readiness manifest must match required inputs"
            )
        if any(item.would_write for item in self.file_manifest):
            raise ForbiddenSideEffectError(
                "VASP materialization readiness manifest must not write"
            )
        potcar = next(item for item in self.file_manifest if item.relative_path == "POTCAR")
        if potcar.write_mode != "selection_required":
            raise QualificationBoundaryError(
                "POTCAR must remain selection_required before materialization"
            )
        if set(self.blockers) != set(_MATERIALIZATION_BLOCKERS):
            raise QualificationBoundaryError(
                "VASP materialization readiness blockers boundary changed"
            )
        if set(self.next_actions) != set(_MATERIALIZATION_NEXT_ACTIONS):
            raise QualificationBoundaryError(
                "VASP materialization readiness next actions boundary changed"
            )
        if self.materialization_permitted:
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot permit materialization"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness must not materialize files"
            )
        if self.writes_files:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness must not write files"
            )
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot approve final inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot render POTCAR content"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness cannot permit runner dispatch"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError(
                "VASP materialization readiness must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError(
                "VASP materialization readiness must remain dry_run"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


class VaspInputMaterializationAuthorizationPreview(BaseModel):
    authorization_preview_id: str
    task_id: str
    readiness_id: str
    authorization_id: str
    workdir: Path
    required_inputs: list[str]
    required_authorization_command: str = _MATERIALIZATION_AUTHORIZATION_COMMAND
    file_manifest: list[MaterializedInputFile]
    final_input_gate: GateResult
    potcar_policy_gate: GateResult
    filesystem_authorization_gate: GateResult
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    filesystem_authorized: bool = False
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_materialization_authorization_preview_boundary(
        self,
    ) -> VaspInputMaterializationAuthorizationPreview:
        _require_non_empty(self.authorization_preview_id, "authorization_preview_id")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.readiness_id, "readiness_id")
        _require_non_empty(self.authorization_id, "authorization_id")
        if self.required_authorization_command != _MATERIALIZATION_AUTHORIZATION_COMMAND:
            raise QualificationBoundaryError(
                "VASP materialization authorization command boundary changed"
            )
        if self.required_inputs != ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            raise QualificationBoundaryError(
                "VASP materialization authorization must cover INCAR/KPOINTS/POSCAR/POTCAR"
            )
        if [item.relative_path for item in self.file_manifest] != self.required_inputs:
            raise QualificationBoundaryError(
                "VASP materialization authorization manifest must match required inputs"
            )
        if any(item.would_write for item in self.file_manifest):
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not write"
            )
        if self.final_input_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP final input gate must remain blocked before materialization"
            )
        if self.potcar_policy_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP POTCAR policy gate must remain blocked before materialization"
            )
        expected_filesystem_authorized = (
            self.filesystem_authorization_gate.status == GateStatus.PASS
        )
        if self.filesystem_authorized != expected_filesystem_authorized:
            raise QualificationBoundaryError(
                "VASP filesystem authorization flag must mirror the gate result"
            )
        if self.materialization_permitted:
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot permit materialization"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not materialize files"
            )
        if self.writes_files:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not write files"
            )
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot approve final inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot render POTCAR content"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview cannot permit runner dispatch"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError(
                "VASP materialization authorization preview must remain dry_run"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


class VaspFinalInputMaterializationPreflight(BaseModel):
    preflight_id: str
    task_id: str
    preview_receipt_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    authorization_ticket_ref: str
    workdir: Path
    required_inputs: list[str]
    input_bundle_preview: MaterializedInputBundle
    materialization_readiness: VaspInputMaterializationReadiness
    materialization_authorization_preview: VaspInputMaterializationAuthorizationPreview
    final_input_gate: GateResult
    potcar_policy_gate: GateResult
    filesystem_authorization_gate: GateResult
    file_manifest: list[MaterializedInputFile]
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    filesystem_authorized: bool = False
    final_input_compiler_permitted: bool = False
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_final_input_preflight_boundary(
        self,
    ) -> VaspFinalInputMaterializationPreflight:
        _require_non_empty(self.preflight_id, "preflight_id")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.preview_receipt_id, "preview_receipt_id")
        _require_non_empty(
            self.research_decision_package_ref, "research_decision_package_ref"
        )
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty_list(
            self.parameter_decision_set_refs, "parameter_decision_set_refs"
        )
        _require_non_empty(self.authorization_ticket_ref, "authorization_ticket_ref")
        if self.required_inputs != ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            raise QualificationBoundaryError(
                "VASP final input preflight must cover INCAR/KPOINTS/POSCAR/POTCAR"
            )
        if self.input_bundle_preview.task_id != self.task_id:
            raise QualificationBoundaryError(
                "VASP preflight bundle task_id must match the preview task"
            )
        if Path(self.input_bundle_preview.workdir) != Path(self.workdir):
            raise QualificationBoundaryError(
                "VASP preflight bundle workdir must match the preflight workdir"
            )
        if self.materialization_readiness.task_id != self.task_id:
            raise QualificationBoundaryError(
                "VASP preflight readiness task_id must match the preview task"
            )
        if Path(self.materialization_readiness.workdir) != Path(self.workdir):
            raise QualificationBoundaryError(
                "VASP preflight readiness workdir must match the preflight workdir"
            )
        if self.materialization_authorization_preview.task_id != self.task_id:
            raise QualificationBoundaryError(
                "VASP preflight authorization task_id must match the preview task"
            )
        if Path(self.materialization_authorization_preview.workdir) != Path(self.workdir):
            raise QualificationBoundaryError(
                "VASP preflight authorization workdir must match the preflight workdir"
            )
        if [item.relative_path for item in self.file_manifest] != self.required_inputs:
            raise QualificationBoundaryError(
                "VASP final input preflight manifest must match required inputs"
            )
        if any(item.would_write for item in self.file_manifest):
            raise ForbiddenSideEffectError(
                "VASP final input preflight manifest must not write"
            )
        if self.file_manifest[3].write_mode != "selection_required":
            raise QualificationBoundaryError(
                "POTCAR must remain selection_required in final input preflight"
            )
        if self.final_input_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP final input preflight must keep final input gate blocked"
            )
        if self.potcar_policy_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP final input preflight must keep POTCAR gate blocked"
            )
        expected_filesystem_authorized = (
            self.filesystem_authorization_gate.status == GateStatus.PASS
        )
        if self.filesystem_authorized != expected_filesystem_authorized:
            raise QualificationBoundaryError(
                "VASP preflight filesystem flag must mirror the gate result"
            )
        if not set(_PREFLIGHT_NEXT_ACTIONS).issubset(set(self.next_actions)):
            raise QualificationBoundaryError(
                "VASP final input preflight next actions boundary changed"
            )
        if self.final_input_compiler_permitted:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot permit final input compilation"
            )
        if self.materialization_permitted:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot permit materialization"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError(
                "VASP final input preflight must not materialize files"
            )
        if self.writes_files:
            raise ForbiddenSideEffectError(
                "VASP final input preflight must not write files"
            )
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP final input preflight must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot approve final inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot render POTCAR content"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP final input preflight cannot permit runner dispatch"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP final input preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP final input preflight must stay at P0")
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError(
                "VASP final input preflight must remain dry_run"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


class VaspInputPreviewReceipt(BaseModel):
    preview_receipt_id: str
    request_id: str
    task_family: VaspTaskFamily
    task_family_decision_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    authorization_ticket_ref: str
    periodic_structure_ref: str
    method_profile_ref: str
    input_role_previews: list[MaterializedInputFile]
    compiled_input_previews: list[VaspInputTextPreview]
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    source_refs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_preview_boundary(self) -> VaspInputPreviewReceipt:
        _require_non_empty(self.preview_receipt_id, "preview_receipt_id")
        _require_non_empty(self.request_id, "request_id")
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP input preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP input preview must stay at P0")
        if self.writes_files:
            raise ForbiddenSideEffectError("VASP input preview must not write files")
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP input preview must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP input preview cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError(
                "VASP input preview must reject remote execution"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if {item.relative_path for item in self.input_role_previews} != {
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
        }:
            raise QualificationBoundaryError(
                "VASP input preview must include INCAR/KPOINTS/POSCAR/POTCAR roles"
            )
        if any(item.would_write for item in self.input_role_previews):
            raise ForbiddenSideEffectError("VASP input preview roles must not write")
        if {item.relative_path for item in self.compiled_input_previews} != {
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
        }:
            raise QualificationBoundaryError(
                "VASP input preview must include compiled INCAR/KPOINTS/POSCAR/POTCAR previews"
            )
        if any(item.would_write for item in self.compiled_input_previews):
            raise ForbiddenSideEffectError("VASP input text previews must not write")
        return self


def compile_vasp_input_preview(
    request: VaspInputPreviewRequest,
) -> VaspInputPreviewReceipt:
    _enforce_task_family_boundary(request.task_family_decision)
    return VaspInputPreviewReceipt(
        preview_receipt_id=f"{request.request_id}.receipt",
        request_id=request.request_id,
        task_family=request.task_family_decision.task_family,
        task_family_decision_ref=request.task_family_decision.decision_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        method_decision_ref=request.method_decision_ref,
        modeling_decision_ref=request.modeling_decision_ref,
        parameter_decision_set_refs=list(request.parameter_decision_set_refs),
        authorization_ticket_ref=request.authorization_ticket_ref,
        periodic_structure_ref=request.periodic_structure_ref,
        method_profile_ref=request.method_profile_ref,
        input_role_previews=_build_preview_roles(),
        compiled_input_previews=_build_compiled_input_previews(request),
        blockers=[
            "potcar_selection_required_before_final_input",
            "final_input_compilation_not_approved_by_preview",
        ],
        next_actions=[
            "review_preview_against_method_modeling_parameter_decisions",
            "route_to_final_input_compile_only_after_authorized_method_gate",
        ],
        source_refs=list(request.source_refs),
    )


def build_vasp_preview_materialized_input_bundle(
    receipt: VaspInputPreviewReceipt,
    workdir: Path,
) -> MaterializedInputBundle:
    if receipt.writes_files:
        raise ForbiddenSideEffectError("VASP preview bundle must not write files")
    if receipt.creates_run_directory:
        raise ForbiddenSideEffectError(
            "VASP preview bundle must not create a run directory"
        )
    if receipt.final_input_approved:
        raise QualificationBoundaryError(
            "VASP preview bundle cannot approve final inputs"
        )
    return MaterializedInputBundle(
        task_id=receipt.request_id,
        workdir=Path(workdir),
        command_preview=[
            "preview-only: build VASP MaterializedInputBundle from receipt "
            f"{receipt.preview_receipt_id}",
            f"request: {receipt.request_id}",
            f"research-decision-package: {receipt.research_decision_package_ref}",
            f"task-graph: {receipt.task_graph_ref}",
            f"authorization-ticket: {receipt.authorization_ticket_ref}",
            "no-write: manifest mirrors VaspInputPreviewReceipt.input_role_previews",
            "blocked: final_input_approved=false; POTCAR selection_required; "
            "runner dispatch not allowed",
        ],
        file_manifest=[
            input_role.model_copy(deep=True)
            for input_role in receipt.input_role_previews
        ],
    )


def evaluate_vasp_input_materialization_readiness(
    bundle: MaterializedInputBundle,
) -> VaspInputMaterializationReadiness:
    return VaspInputMaterializationReadiness(
        readiness_id=f"vasp-input-materialization-readiness.{bundle.task_id}",
        task_id=bundle.task_id,
        workdir=Path(bundle.workdir),
        required_inputs=["INCAR", "KPOINTS", "POSCAR", "POTCAR"],
        file_manifest=[file.model_copy(deep=True) for file in bundle.file_manifest],
    )


def preview_vasp_input_materialization_authorization(
    readiness: VaspInputMaterializationReadiness,
    authorization: ComputeAuthorization,
) -> VaspInputMaterializationAuthorizationPreview:
    if readiness.materialization_permitted:
        raise QualificationBoundaryError(
            "VASP materialization authorization cannot start from permitted readiness"
        )
    if readiness.filesystem_materialized:
        raise ForbiddenSideEffectError(
            "VASP materialization authorization cannot start from materialized readiness"
        )
    if readiness.writes_files:
        raise ForbiddenSideEffectError(
            "VASP materialization authorization cannot start from write-capable readiness"
        )
    if readiness.final_input_approved:
        raise QualificationBoundaryError(
            "VASP materialization authorization cannot start from approved final inputs"
        )
    if readiness.potcar_content_rendered:
        raise QualificationBoundaryError(
            "VASP materialization authorization cannot start from rendered POTCAR content"
        )

    filesystem_blockers = _filesystem_authorization_blockers(authorization)
    blockers = list(
        dict.fromkeys(
            [
                "final_input_approval_required_before_materialization",
                "potcar_policy_selection_required_before_materialization",
                *filesystem_blockers,
            ]
        )
    )
    next_actions = list(_AUTHORIZATION_NEXT_ACTIONS)
    if filesystem_blockers:
        next_actions.append("refresh_materialization_compute_authorization")

    return VaspInputMaterializationAuthorizationPreview(
        authorization_preview_id=(
            f"vasp-input-materialization-authorization.{readiness.task_id}"
        ),
        task_id=readiness.task_id,
        readiness_id=readiness.readiness_id,
        authorization_id=authorization.authorization_id,
        workdir=Path(readiness.workdir),
        required_inputs=list(readiness.required_inputs),
        file_manifest=[file.model_copy(deep=True) for file in readiness.file_manifest],
        final_input_gate=_blocked_gate(
            gate_id="vasp.input_materialization.final_input_approval",
            blocker="final_input_approval_required_before_materialization",
            message="Final VASP input approval is required before materialization.",
            evidence_ref=readiness.readiness_id,
        ),
        potcar_policy_gate=_blocked_gate(
            gate_id="vasp.input_materialization.potcar_policy",
            blocker="potcar_policy_selection_required_before_materialization",
            message="POTCAR policy and license boundary must be resolved before materialization.",
            evidence_ref=readiness.readiness_id,
        ),
        filesystem_authorization_gate=_filesystem_authorization_gate(
            authorization,
            filesystem_blockers,
        ),
        blockers=blockers,
        next_actions=next_actions,
        filesystem_authorized=not filesystem_blockers,
    )


def build_vasp_final_input_materialization_preflight(
    receipt: VaspInputPreviewReceipt,
    workdir: Path,
    authorization: ComputeAuthorization,
) -> VaspFinalInputMaterializationPreflight:
    bundle = build_vasp_preview_materialized_input_bundle(receipt, workdir)
    readiness = evaluate_vasp_input_materialization_readiness(bundle)
    authorization_preview = preview_vasp_input_materialization_authorization(
        readiness,
        authorization,
    )
    blockers = list(
        dict.fromkeys([*readiness.blockers, *authorization_preview.blockers])
    )
    next_actions = list(
        dict.fromkeys(
            [
                *authorization_preview.next_actions,
                *readiness.next_actions,
                *_PREFLIGHT_NEXT_ACTIONS,
            ]
        )
    )

    return VaspFinalInputMaterializationPreflight(
        preflight_id=f"vasp-final-input-materialization-preflight.{receipt.request_id}",
        task_id=receipt.request_id,
        preview_receipt_id=receipt.preview_receipt_id,
        research_decision_package_ref=receipt.research_decision_package_ref,
        task_graph_ref=receipt.task_graph_ref,
        method_decision_ref=receipt.method_decision_ref,
        modeling_decision_ref=receipt.modeling_decision_ref,
        parameter_decision_set_refs=list(receipt.parameter_decision_set_refs),
        authorization_ticket_ref=receipt.authorization_ticket_ref,
        workdir=Path(workdir),
        required_inputs=list(readiness.required_inputs),
        input_bundle_preview=bundle,
        materialization_readiness=readiness,
        materialization_authorization_preview=authorization_preview,
        final_input_gate=authorization_preview.final_input_gate,
        potcar_policy_gate=authorization_preview.potcar_policy_gate,
        filesystem_authorization_gate=authorization_preview.filesystem_authorization_gate,
        file_manifest=[file.model_copy(deep=True) for file in readiness.file_manifest],
        blockers=blockers,
        next_actions=next_actions,
        filesystem_authorized=authorization_preview.filesystem_authorized,
    )


def _blocked_gate(
    *,
    gate_id: str,
    blocker: str,
    message: str,
    evidence_ref: str,
) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=message,
        evidence_refs=[evidence_ref],
        blockers=[blocker],
        recommendations=[message],
    )


def _filesystem_authorization_blockers(
    authorization: ComputeAuthorization,
) -> list[str]:
    blockers: list[str] = []
    if authorization.expires_at <= datetime.now(UTC):
        blockers.append("compute_authorization_expired")
    if _MATERIALIZATION_AUTHORIZATION_COMMAND not in authorization.allowed_commands:
        blockers.append("materialization_command_not_authorized")
    return blockers


def _filesystem_authorization_gate(
    authorization: ComputeAuthorization,
    blockers: list[str],
) -> GateResult:
    recommendations: list[str] = []
    if "compute_authorization_expired" in blockers:
        recommendations.append("Create a fresh ComputeAuthorization.")
    if "materialization_command_not_authorized" in blockers:
        recommendations.append(
            f"Add {_MATERIALIZATION_AUTHORIZATION_COMMAND} to allowed_commands."
        )
    return GateResult(
        gate_id="vasp.input_materialization.filesystem_authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "VASP materialization command scope is authorized for preview only."
            if not blockers
            else "VASP materialization command scope is not authorized."
        ),
        evidence_refs=[authorization.authorization_id],
        blockers=list(blockers),
        recommendations=recommendations,
    )


def _build_preview_roles() -> list[MaterializedInputFile]:
    return [
        MaterializedInputFile(
            relative_path="INCAR",
            role="parameter_input",
            description=(
                "Planned VASP parameter input role from MethodDecision and "
                "ParameterDecisionSet refs; no INCAR tags are rendered."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_PREVIEW_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="KPOINTS",
            role="kpoint_input",
            description=(
                "Planned VASP k-point input role from MethodDecision refs; no mesh "
                "or path is rendered."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_PREVIEW_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="POSCAR",
            role="structure_input",
            description=(
                "Planned VASP periodic-structure input role from the structure ref; "
                "no coordinates are rendered."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_PREVIEW_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="POTCAR",
            role="pseudopotential_input",
            description=(
                "Planned VASP pseudopotential input role; no POTCAR is selected or "
                "rendered in this preview."
            ),
            write_mode="selection_required",
            would_write=False,
            limitations=[
                "POTCAR role is required before final input compilation, but "
                "pseudopotential selection is outside this preview slice."
            ],
        ),
    ]


def _build_compiled_input_previews(
    request: VaspInputPreviewRequest,
) -> list[VaspInputTextPreview]:
    parameter_refs = ", ".join(request.parameter_decision_set_refs)
    return [
        VaspInputTextPreview(
            relative_path="INCAR",
            role="parameter_input",
            preview_text="\n".join(
                [
                    "# Chem Compute VASP INCAR preview",
                    "# preview_only = true",
                    f"SYSTEM = {request.periodic_structure_ref}",
                    f"# method_decision_ref = {request.method_decision_ref}",
                    f"# modeling_decision_ref = {request.modeling_decision_ref}",
                    f"# parameter_decision_set_refs = {parameter_refs}",
                    f"# method_profile_ref = {request.method_profile_ref}",
                    "# final_input_approved = false",
                ]
            ),
            write_mode="dry_run_preview",
            limitations=[_PREVIEW_LIMITATION],
        ),
        VaspInputTextPreview(
            relative_path="KPOINTS",
            role="kpoint_input",
            preview_text="\n".join(
                [
                    "Chem Compute VASP KPOINTS preview",
                    "0",
                    "Gamma",
                    "1 1 1",
                    "0 0 0",
                    "# preview_only = true",
                    f"# method_profile_ref = {request.method_profile_ref}",
                ]
            ),
            write_mode="dry_run_preview",
            limitations=[
                _PREVIEW_LIMITATION,
                "Gamma 1x1x1 is a deterministic fixture preview, not a k-point policy approval.",
            ],
        ),
        VaspInputTextPreview(
            relative_path="POSCAR",
            role="structure_input",
            preview_text="\n".join(
                [
                    "Chem Compute VASP POSCAR preview",
                    f"# structure_ref = {request.periodic_structure_ref}",
                    "# coordinates_not_rendered = true",
                    "# preview_only = true",
                ]
            ),
            write_mode="dry_run_preview",
            limitations=[
                _PREVIEW_LIMITATION,
                "Structure coordinates and lattice vectors are not rendered by this preview slice.",
            ],
        ),
        VaspInputTextPreview(
            relative_path="POTCAR",
            role="pseudopotential_input",
            preview_text=None,
            write_mode="selection_required",
            limitations=[
                "POTCAR selection and content rendering require a later authorized pseudopotential policy gate."
            ],
        ),
    ]


def _enforce_task_family_boundary(decision: VaspTaskFamilyDecision) -> None:
    if decision.review_required:
        raise QualificationBoundaryError(
            "VASP input preview requires a resolved task-family decision"
        )
    if decision.task_family in {
        VaspTaskFamily.REVIEW_REQUIRED,
        VaspTaskFamily.UNSUPPORTED,
    }:
        raise QualificationBoundaryError(
            "VASP input preview requires a supported task family"
        )
    if not _REQUIRED_TASK_FAMILY_INPUTS.issubset(set(decision.required_inputs)):
        raise QualificationBoundaryError(
            "VASP input preview requires task_family, periodic_structure, and "
            "method_profile inputs"
        )
    if decision.rejected_remote_execution is not True:
        raise ForbiddenSideEffectError(
            "VASP input preview requires task-family intake to reject remote execution"
        )
    if decision.side_effect_level != "P0":
        raise ForbiddenSideEffectError("VASP input preview must stay at P0")
    if decision.qualification_ceiling != "fixture_validated_only":
        raise QualificationBoundaryError(
            "VASP input preview cannot exceed fixture_validated_only"
        )


def _require_non_empty(value: str | None, field_name: str) -> None:
    if value is None or not value.strip():
        raise ValueError(f"{field_name} is required")


def _require_non_empty_list(values: list[str], field_name: str) -> None:
    if not values or any(not value.strip() for value in values):
        raise ValueError(f"{field_name} must contain at least one non-empty ref")
