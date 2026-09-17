"""MD protocol materialization for production execution.

This module materializes approved MD topology, parameter, protocol, backend,
and resource packages from research decisions and structure evidence after
final input approval gates pass.
"""

from __future__ import annotations

from chem_compute_core.contracts import EvidenceLevel
from chem_compute_core.final_input_approval import FinalInputApprovalDecision
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.protocol_compile import (
    MdProtocolPreviewPackage,
    MdResourceEnvelope,
    MdTrajectoryExpectation,
)
from chem_compute_md.system_prepare import MdSystemPreparationPreview
from chem_compute_md.task_families import (
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    require_non_empty,
    require_non_empty_list,
)


class MaterializedMdProtocolPackage(BaseModel):
    """Materialized MD protocol package ready for authorized execution.

    This package represents an approved MD protocol that has passed final input
    approval gates and is ready for authorized materialization and execution.
    Unlike preview packages, this contains approved topology refs, protocol refs,
    and sampling defaults that have been validated through research decision gates.
    """

    materialized_protocol_id: str
    protocol_preview_ref: str
    system_preview_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    final_input_approval_ref: str

    # Approved topology and parameter refs
    topology_ref: str
    parameter_ref: str
    coordinate_ref: str
    force_field_ref: str

    # Approved protocol settings
    ensemble: str
    temperature_k: float
    pressure_bar: float | None = None
    timestep_fs: float
    duration_ps: float

    # Approved sampling defaults (must be explicitly approved)
    sampling_strategy_ref: str
    equilibration_steps: int = Field(ge=0)
    production_steps: int = Field(ge=1)
    output_interval_steps: int = Field(ge=1)

    # Backend and resource configuration
    selected_backend: str
    runner_profile_ref: str
    resource_envelope: MdResourceEnvelope
    trajectory_expectations: tuple[MdTrajectoryExpectation, ...] = Field(min_length=1)

    # Analysis targets
    analysis_targets: tuple[str, ...] = Field(default_factory=tuple)

    # Execution control
    materialization_approved: bool = True
    execution_gated: bool = True
    requires_compute_authorization: bool = True
    runner_bypass_blocked: bool = True

    # Evidence and qualification
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    qualification_ceiling: str = "engineering_validation"

    # Source traceability
    source_refs: tuple[str, ...] = Field(default_factory=tuple)
    approval_gate_refs: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_materialized_protocol(self) -> MaterializedMdProtocolPackage:
        require_non_empty(self.materialized_protocol_id, "materialized_protocol_id")
        require_non_empty(self.protocol_preview_ref, "protocol_preview_ref")
        require_non_empty(self.system_preview_ref, "system_preview_ref")
        require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        require_non_empty(self.task_graph_ref, "task_graph_ref")
        require_non_empty(self.final_input_approval_ref, "final_input_approval_ref")

        # Validate required refs
        require_non_empty(self.topology_ref, "topology_ref")
        require_non_empty(self.parameter_ref, "parameter_ref")
        require_non_empty(self.coordinate_ref, "coordinate_ref")
        require_non_empty(self.force_field_ref, "force_field_ref")
        require_non_empty(self.sampling_strategy_ref, "sampling_strategy_ref")
        require_non_empty(self.selected_backend, "selected_backend")
        require_non_empty(self.runner_profile_ref, "runner_profile_ref")

        # Validate execution control boundaries
        if not self.materialization_approved:
            raise MdQualificationBoundaryError(
                "Materialized MD protocol must have materialization_approved=True"
            )
        if not self.execution_gated:
            raise MdForbiddenSideEffectError(
                "Materialized MD protocol must keep execution_gated=True"
            )
        if not self.requires_compute_authorization:
            raise MdForbiddenSideEffectError(
                "Materialized MD protocol must require compute authorization"
            )
        if not self.runner_bypass_blocked:
            raise MdForbiddenSideEffectError(
                "Materialized MD protocol must block direct runner bypass"
            )

        # Validate sampling parameters
        if self.production_steps <= 0:
            raise ValueError("production_steps must be positive")
        if self.output_interval_steps <= 0:
            raise ValueError("output_interval_steps must be positive")
        if self.output_interval_steps > self.production_steps:
            raise ValueError("output_interval_steps cannot exceed production_steps")

        # Validate temperature and timestep
        if self.temperature_k <= 0:
            raise ValueError("temperature_k must be positive")
        if self.timestep_fs <= 0:
            raise ValueError("timestep_fs must be positive")
        if self.duration_ps <= 0:
            raise ValueError("duration_ps must be positive")

        # Validate approval gate refs
        require_non_empty_list(list(self.approval_gate_refs), "approval_gate_refs")

        return self


class MaterializeMdProtocolRequest(BaseModel):
    """Request to materialize an approved MD protocol package."""

    request_id: str
    protocol_preview: MdProtocolPreviewPackage
    system_preview: MdSystemPreparationPreview
    final_input_approval_decision: FinalInputApprovalDecision

    # Approved sampling defaults (must be explicitly provided)
    sampling_strategy_ref: str
    equilibration_steps: int = Field(ge=0)
    production_steps: int = Field(ge=1)
    output_interval_steps: int = Field(ge=1)

    # Analysis targets
    analysis_targets: list[str] = Field(default_factory=list)

    # Source traceability
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MaterializeMdProtocolRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.sampling_strategy_ref, "sampling_strategy_ref")

        # Validate preview readiness
        if not self.protocol_preview.materialization_preview_ready:
            raise MdQualificationBoundaryError(
                "Protocol preview must be materialization_preview_ready"
            )
        if self.protocol_preview.blockers:
            raise MdQualificationBoundaryError(
                f"Cannot materialize blocked protocol: {self.protocol_preview.blockers}"
            )

        # Validate approval decision
        if not self.final_input_approval_decision.approved:
            raise MdQualificationBoundaryError("Cannot materialize without approved decision")
        if self.final_input_approval_decision.blockers:
            raise MdQualificationBoundaryError(
                f"Cannot materialize with approval blockers: "
                f"{self.final_input_approval_decision.blockers}"
            )

        # Validate consistency
        if (
            self.protocol_preview.research_decision_package_ref
            != self.system_preview.research_decision_package_ref
        ):
            raise MdQualificationBoundaryError(
                "Protocol and system must share research_decision_package_ref"
            )
        if self.protocol_preview.task_graph_ref != self.system_preview.task_graph_ref:
            raise MdQualificationBoundaryError("Protocol and system must share task_graph_ref")

        # Validate sampling parameters
        if self.production_steps <= 0:
            raise ValueError("production_steps must be positive")
        if self.output_interval_steps <= 0:
            raise ValueError("output_interval_steps must be positive")
        if self.output_interval_steps > self.production_steps:
            raise ValueError("output_interval_steps cannot exceed production_steps")

        return self


def materialize_md_protocol(
    request: MaterializeMdProtocolRequest,
) -> MaterializedMdProtocolPackage:
    """Materialize an approved MD protocol package for production execution.

    This function creates a production-ready MD protocol package that has passed
    final input approval gates. The materialized package contains approved
    topology refs, protocol refs, and sampling defaults.

    Args:
        request: Materialization request with approved protocol preview,
                system preview, final input approval decision, and sampling defaults.

    Returns:
        Materialized MD protocol package ready for authorized execution.

    Raises:
        MdQualificationBoundaryError: If approval is missing, blockers exist,
                                     or required refs are missing.
        MdForbiddenSideEffectError: If execution control boundaries are violated.
        ValueError: If sampling parameters are invalid.
    """
    protocol_preview = request.protocol_preview
    system_preview = request.system_preview
    approval_decision = request.final_input_approval_decision

    # Extract topology and parameter refs from system preview
    topology_ref = _extract_topology_ref(system_preview)
    parameter_ref = _extract_parameter_ref(system_preview)
    coordinate_ref = system_preview.coordinate_set_ref

    # Extract approval gate refs
    approval_gate_refs = _extract_approval_gate_refs(approval_decision)

    # Build materialized protocol package
    return MaterializedMdProtocolPackage(
        materialized_protocol_id=f"{request.request_id}.materialized",
        protocol_preview_ref=protocol_preview.protocol_preview_id,
        system_preview_ref=system_preview.preview_id,
        research_decision_package_ref=protocol_preview.research_decision_package_ref,
        task_graph_ref=protocol_preview.task_graph_ref,
        final_input_approval_ref=approval_decision.approval_id,
        topology_ref=topology_ref,
        parameter_ref=parameter_ref,
        coordinate_ref=coordinate_ref,
        force_field_ref=protocol_preview.force_field_ref,
        ensemble=protocol_preview.ensemble,
        temperature_k=protocol_preview.temperature_k,
        pressure_bar=protocol_preview.pressure_bar,
        timestep_fs=protocol_preview.timestep_fs,
        duration_ps=protocol_preview.duration_ps,
        sampling_strategy_ref=request.sampling_strategy_ref,
        equilibration_steps=request.equilibration_steps,
        production_steps=request.production_steps,
        output_interval_steps=request.output_interval_steps,
        selected_backend=protocol_preview.selected_backend or "unknown",
        runner_profile_ref=protocol_preview.resource_envelope.runner_profile_ref,
        resource_envelope=protocol_preview.resource_envelope,
        trajectory_expectations=tuple(protocol_preview.trajectory_expectations),
        analysis_targets=tuple(request.analysis_targets),
        source_refs=tuple(request.source_refs),
        approval_gate_refs=tuple(approval_gate_refs),
    )


def _extract_topology_ref(system_preview: MdSystemPreparationPreview) -> str:
    """Extract topology ref from system preview."""
    if not system_preview.topology_asset_refs:
        raise MdQualificationBoundaryError("System preview must have topology_asset_refs")
    # Use first topology asset ref as primary topology ref
    return system_preview.topology_asset_refs[0]


def _extract_parameter_ref(system_preview: MdSystemPreparationPreview) -> str:
    """Extract parameter ref from system preview."""
    # Use force field ref as parameter ref
    return system_preview.force_field_ref


def _extract_approval_gate_refs(
    approval_decision: FinalInputApprovalDecision,
) -> list[str]:
    """Extract approval gate refs from approval decision."""
    gate_refs = []

    # Add final input approval gate ref
    gate_refs.append(f"final_input_approval.{approval_decision.approval_id}")

    # Add any additional gate refs from approval request
    if hasattr(approval_decision.request, "validation_receipt_refs"):
        gate_refs.extend(approval_decision.request.validation_receipt_refs)

    return gate_refs


__all__ = [
    "MaterializeMdProtocolRequest",
    "MaterializedMdProtocolPackage",
    "materialize_md_protocol",
]
