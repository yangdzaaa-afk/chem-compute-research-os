from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StructureFlowAuditStatus(StrEnum):
    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    MISSING = "missing"


@dataclass(frozen=True)
class StructureFlowAuditFinding:
    capability_id: str
    owner_package: str
    status: StructureFlowAuditStatus
    current_models: tuple[str, ...]
    implemented_fields: tuple[str, ...]
    missing_fields: tuple[str, ...] = ()
    next_task: str = ""
    source_anchors: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


STRUCTURE_PREP_ANCHOR = "04_共性子程序/02_结构准备与结构转换子程序.md:14"
REFERENCE_STATE_ANCHOR = "04_共性子程序/03_跨程序组合与参考态校准.md:13"
REFERENCE_STATE_FIELDS_ANCHOR = (
    "04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3"
)


STRUCTURE_DATA_FLOW_AUDIT: tuple[StructureFlowAuditFinding, ...] = (
    StructureFlowAuditFinding(
        capability_id="structure_source_resolution",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.MISSING,
        current_models=(),
        implemented_fields=(),
        missing_fields=(
            "source resolver",
            "format detector",
            "source metadata normalization",
        ),
        next_task="PROM-T0020",
        source_anchors=(STRUCTURE_PREP_ANCHOR,),
        notes=(
            "Current contracts can point at source artifacts, but no shared "
            "structure-source resolver exists yet.",
        ),
    ),
    StructureFlowAuditFinding(
        capability_id="canonical_structure_model",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.IMPLEMENTED,
        current_models=(
            "contracts.CoordinateSet",
            "contracts.AtomIdentityMap",
            "contracts.CanonicalStructure",
            "contracts.CanonicalMolecule",
            "contracts.TopologyDescriptor",
            "contracts.StructureConditionSet",
        ),
        implemented_fields=(
            "canonical_object_id",
            "source_artifact_ref",
            "representation_kind",
            "element_symbols",
            "coordinate_ref",
            "coordinate_units",
            "cell_ref",
            "charge",
            "spin_multiplicity",
            "provenance_refs",
            "atom_identity_map_ref",
            "topology_ref",
            "condition_set_ref",
            "periodic_boundary_flags",
            "source_metadata",
        ),
        missing_fields=(),
        next_task="PROM-T0020",
        source_anchors=(STRUCTURE_PREP_ANCHOR,),
    ),
    StructureFlowAuditFinding(
        capability_id="conversion_receipt",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.IMPLEMENTED,
        current_models=("contracts.ConversionReceipt", "contracts.StructureUnitConversion"),
        implemented_fields=(
            "conversion_receipt_id",
            "input_object_ref",
            "output_object_ref",
            "conversion_rule_ref",
            "unit_transformation_refs",
            "input_format",
            "output_format",
            "conversion_tool_ref",
            "conversion_profile_ref",
            "atom_identity_map_ref",
            "topology_changed",
            "topology_changes",
            "information_loss",
            "warnings",
            "provenance_refs",
        ),
        missing_fields=(),
        next_task="PROM-T0020",
        source_anchors=(STRUCTURE_PREP_ANCHOR,),
    ),
    StructureFlowAuditFinding(
        capability_id="topology_review",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.PARTIAL,
        current_models=("contracts.TopologyReviewPacket",),
        implemented_fields=(
            "topology_review_packet_id",
            "system_ref",
            "missing_atoms",
            "missing_bonds",
            "charge_balance_status",
            "parameterization_status",
            "human_review_required",
            "blockers",
            "warnings",
        ),
        missing_fields=(
            "protonation_state_refs",
            "conformer_branch_refs",
            "auto_repair_approval_ref",
        ),
        next_task="PROM-T0020",
        source_anchors=(STRUCTURE_PREP_ANCHOR,),
    ),
    StructureFlowAuditFinding(
        capability_id="reference_state",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.PARTIAL,
        current_models=("contracts.ReferenceState", "contracts.StructureConditionSet"),
        implemented_fields=(
            "reference_state_id",
            "rule_kernel_ref",
            "evidence_ledger_ref",
            "claim_release_policy_ref",
            "method_profile_refs",
            "reference_value",
            "unit_system",
            "condition_refs",
            "condition_summary",
            "consistency_policy_ref",
        ),
        missing_fields=(
            "temperature",
            "pressure",
            "standard_state",
            "solvent_model",
            "electrochemical_context",
        ),
        next_task="PROM-T0019",
        source_anchors=(REFERENCE_STATE_ANCHOR, REFERENCE_STATE_FIELDS_ANCHOR),
    ),
    StructureFlowAuditFinding(
        capability_id="unit_condition_consistency",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.IMPLEMENTED,
        current_models=("contracts.ConsistencyCheck",),
        implemented_fields=(
            "consistency_check_id",
            "input_refs",
            "reference_state_ref",
            "unit_conversion_refs",
            "input_unit",
            "reference_unit",
            "condition_signature",
            "reference_condition_signature",
            "status",
            "blockers",
            "warnings",
        ),
        missing_fields=(),
        next_task="PROM-T0019",
        source_anchors=(REFERENCE_STATE_ANCHOR, REFERENCE_STATE_FIELDS_ANCHOR),
    ),
    StructureFlowAuditFinding(
        capability_id="structure_scientific_validation_gates",
        owner_package="chem_compute_core",
        status=StructureFlowAuditStatus.IMPLEMENTED,
        current_models=(
            "structure_validation.validate_topology_consistency",
            "structure_validation.validate_coordinate_unit_consistency",
            "structure_validation.validate_reference_state_completeness",
            "structure_validation.validate_method_profile_integrity",
        ),
        implemented_fields=(
            "topology/coordinate/ref consistency",
            "missing topology and review blockers",
            "Pint-validated coordinate unit conversions",
            "reference value/unit/condition/source/policy bindings",
            "method profile explicit-default refusal",
            "same-version content-drift refusal",
            "canonical method-profile SHA-256 evidence",
        ),
        missing_fields=(),
        next_task="PROM-T0019",
        source_anchors=(STRUCTURE_PREP_ANCHOR, REFERENCE_STATE_FIELDS_ANCHOR),
        notes=(
            "The gates validate caller-supplied records only; they do not create or "
            "calibrate a reference state, repair topology, approve final inputs, or "
            "promote scientific readiness.",
        ),
    ),
    StructureFlowAuditFinding(
        capability_id="vasp_structure_preview",
        owner_package="chem_compute_vasp",
        status=StructureFlowAuditStatus.PARTIAL,
        current_models=(
            "chem_compute_vasp.structure_ops.VaspStructurePreview",
            "chem_compute_vasp.structure_ops.VaspStructurePreviewRequest",
        ),
        implemented_fields=(
            "canonical_structure_ref",
            "planned_structure_roles",
            "blockers",
            "warnings",
            "structure_preview_ready",
            "qualification_ceiling",
            "side_effect_level",
            "evidence_level",
        ),
        missing_fields=(
            "input-format conversion receipt",
            "topology review packet ref",
            "reference state ref",
            "final structure approval gate",
        ),
        next_task="PROM-T0020",
        source_anchors=(STRUCTURE_PREP_ANCHOR, REFERENCE_STATE_ANCHOR),
        notes=(
            "VASP owns engine-specific preview readiness only; shared structure "
            "contracts remain in chem_compute_core.",
        ),
    ),
)


def audit_structure_data_flow() -> tuple[StructureFlowAuditFinding, ...]:
    return STRUCTURE_DATA_FLOW_AUDIT
