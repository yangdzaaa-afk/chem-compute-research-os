from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol

from chem_compute_core.contracts import (
    EngineFamily,
    MethodProfile,
    ScientificDecisionContext,
)
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_vasp.input_compile import (
    VaspInputRenderingRequest,
    VaspKpointsSpec,
    VaspPotcarPolicyManifest,
)
from chem_compute_vasp.modeling.adapters import snapshot_to_ase, snapshot_to_vasp_structure_inputs
from chem_compute_vasp.modeling.common import LocalModelCandidate, ModelingRequestBase
from chem_compute_vasp.modeling.optimization import (
    CalculatorSpec,
    GeometryOptimizationRequest,
    optimize_geometry_candidate,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class PreoptimizationRequest(ModelingRequestBase):
    candidates: tuple[LocalModelCandidate, ...] = Field(min_length=1, max_length=128)
    calculator_spec: CalculatorSpec
    model_ref: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    model_weights_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    fmax_ev_per_angstrom: float = Field(default=0.08, gt=0, le=1)
    max_steps: int = Field(default=50, ge=1, le=500)


class PreoptimizationRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(min_length=1)
    decision_context: ScientificDecisionContext
    source_structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    optimized_structure: LocalStructureSnapshot
    optimized_structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    calculator_ref: str = Field(min_length=1)
    calculator_version: str = Field(min_length=1)
    model_ref: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    model_weights_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    energy_ev: float | None = None
    max_force_ev_per_angstrom: float | None = None
    converged: bool
    steps: int = Field(ge=0)
    qualification_ceiling: str = "engineering_validation"
    warnings: tuple[str, ...] = ()


class PreoptimizationBackend(Protocol):
    def optimize(
        self,
        snapshot: LocalStructureSnapshot,
        request: PreoptimizationRequest,
    ) -> PreoptimizationRecord: ...


class LocalASEPreoptimizationBackend:
    """Run an injected local ASE calculator; model identity remains caller-supplied."""

    def __init__(self, calculator_factory: Callable[[], Any]) -> None:
        self._calculator_factory = calculator_factory

    def optimize(
        self,
        snapshot: LocalStructureSnapshot,
        request: PreoptimizationRequest,
    ) -> PreoptimizationRecord:
        result = optimize_geometry_candidate(
            GeometryOptimizationRequest(
                request_id=f"{request.request_id}.{snapshot.structure_id}",
                decision_context=request.decision_context,
                source_structure=snapshot,
                calculator_spec=request.calculator_spec,
                fmax_ev_per_angstrom=request.fmax_ev_per_angstrom,
                max_steps=request.max_steps,
            ),
            calculator=self._calculator_factory(),
        )
        atoms = snapshot_to_ase(result.structure)
        atoms.calc = self._calculator_factory()
        energy = float(atoms.get_potential_energy())
        forces = atoms.get_forces()
        return PreoptimizationRecord(
            candidate_id=next(
                item.candidate_id for item in request.candidates if item.structure == snapshot
            ),
            decision_context=request.decision_context,
            source_structure_sha256=snapshot.content_sha256,
            optimized_structure=result.structure,
            optimized_structure_sha256=result.structure.content_sha256,
            calculator_ref=request.calculator_spec.calculator_ref,
            calculator_version=request.calculator_spec.version,
            model_ref=request.model_ref,
            model_version=request.model_version,
            model_weights_sha256=request.model_weights_sha256,
            energy_ev=energy,
            max_force_ev_per_angstrom=float(abs(forces).max()) if len(forces) else 0.0,
            converged=bool(result.metadata.get("converged", False)),
            steps=int(result.metadata.get("steps", 0)),
            warnings=(
                *result.warnings,
                "preoptimization_is_candidate_screening_and_not_vasp_evidence",
            ),
        )


def preoptimize_candidates(
    request: PreoptimizationRequest,
    *,
    backend: PreoptimizationBackend,
) -> tuple[PreoptimizationRecord, ...]:
    request.validate_decisions(require_context=True)
    if backend is None:
        raise ValueError("an explicit preoptimization backend is required")
    records = tuple(
        backend.optimize(candidate.structure, request) for candidate in request.candidates
    )
    if any(record.model_weights_sha256 != request.model_weights_sha256 for record in records):
        raise ValueError("preoptimization backend returned mismatched model provenance")
    return tuple(
        sorted(
            records,
            key=lambda item: (item.energy_ev is None, item.energy_ev or 0.0, item.candidate_id),
        )
    )


class VaspReevaluationHandoff(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    handoff_id: str = Field(min_length=1)
    candidate_id: str = Field(min_length=1)
    optimized_structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    vasp_render_id: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    research_decision_package_ref: str = Field(min_length=1)
    method_decision_ref: str = Field(min_length=1)
    modeling_decision_ref: str = Field(min_length=1)
    parameter_decision_set_refs: tuple[str, ...] = Field(min_length=1)
    final_input_approval_ref: str | None = None
    submission_locator: str | None = None
    submission_ref: str | None = None
    admission_status: str = "blocked"
    blockers: tuple[str, ...] = ()
    qualification_ceiling: str = "engineering_validation"


def build_vasp_reevaluation_rendering_request(
    *,
    record: PreoptimizationRecord,
    render_id: str,
    method_profile: MethodProfile,
    potcar_policy: VaspPotcarPolicyManifest,
    potcar_content_sha256: str,
    potcar_byte_length: int,
    incar_tags: dict[str, str | int | float | bool],
    kpoints: VaspKpointsSpec,
    canonical_object_id: str | None = None,
) -> VaspInputRenderingRequest:
    """Create a decision-bound VASP rendering request from a preopt record."""

    if method_profile.engine_family != EngineFamily.VASP:
        raise ValueError("VASP reevaluation requires a VASP method profile")
    structure = snapshot_to_vasp_structure_inputs(
        record.optimized_structure,
        canonical_object_id=canonical_object_id,
    )
    context = record.decision_context
    if context is None:
        raise ValueError("VASP reevaluation requires a bound decision_context")
    context.require_decision_consumption(EngineFamily.VASP)
    return VaspInputRenderingRequest(
        render_id=render_id,
        research_decision_package_ref=context.research_decision_package_ref,
        method_decision_ref=context.method_decision_ref,
        modeling_decision_ref=context.modeling_decision_ref,
        parameter_decision_set_refs=list(context.parameter_decision_set_refs),
        canonical_structure=structure.canonical_structure,
        coordinate_set=structure.coordinate_set,
        lattice_vectors_angstrom=[tuple(row) for row in structure.lattice_vectors_angstrom],
        coordinate_mode=structure.coordinate_mode,
        selective_dynamics_flags=list(structure.selective_dynamics_flags),
        method_profile=method_profile,
        incar_tags=dict(incar_tags),
        kpoints=kpoints,
        potcar_policy=potcar_policy,
        potcar_content_sha256=potcar_content_sha256,
        potcar_byte_length=potcar_byte_length,
        decision_context=context,
    )


def build_vasp_reevaluation_handoff(
    *,
    record: PreoptimizationRecord,
    vasp_render_id: str,
    task_graph_ref: str,
    research_decision_package_ref: str,
    method_decision_ref: str,
    modeling_decision_ref: str,
    parameter_decision_set_refs: Sequence[str],
    final_input_approval_ref: str | None = None,
    submission_locator: str | None = None,
    submission_ref: str | None = None,
    preflight_passed: bool = False,
) -> VaspReevaluationHandoff:
    context = record.decision_context
    if context is None:
        raise ValueError("VASP reevaluation handoff requires a bound decision_context")
    context.require_decision_consumption(EngineFamily.VASP)
    context.validate_engine_bindings(
        research_decision_package_ref=research_decision_package_ref,
        method_decision_ref=method_decision_ref,
        modeling_decision_ref=modeling_decision_ref,
        parameter_decision_set_refs=parameter_decision_set_refs,
        task_graph_ref=task_graph_ref,
    )
    blockers: list[str] = []
    if not preflight_passed:
        blockers.append("vasp_final_input_preflight_required")
    if final_input_approval_ref is None:
        blockers.append("vasp_final_input_approval_required")
    if submission_locator is None or submission_ref is None:
        blockers.append("vasp_submission_service_locator_required")
    if not parameter_decision_set_refs:
        blockers.append("parameter_decision_set_required")
    return VaspReevaluationHandoff(
        handoff_id=f"vasp-reevaluation.{record.candidate_id}",
        candidate_id=record.candidate_id,
        optimized_structure_sha256=record.optimized_structure_sha256,
        vasp_render_id=vasp_render_id,
        task_graph_ref=task_graph_ref,
        research_decision_package_ref=research_decision_package_ref,
        method_decision_ref=method_decision_ref,
        modeling_decision_ref=modeling_decision_ref,
        parameter_decision_set_refs=tuple(parameter_decision_set_refs),
        final_input_approval_ref=final_input_approval_ref,
        submission_locator=submission_locator,
        submission_ref=submission_ref,
        admission_status="ready_for_submission_service" if not blockers else "blocked",
        blockers=tuple(blockers),
    )
