from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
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
from chem_compute_vasp.modeling.adapters import (
    snapshot_from_ase,
    snapshot_to_ase,
    snapshot_to_vasp_structure_inputs,
)
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    require_dependency,
)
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
    decision_context: ScientificDecisionContext | None = None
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
    metadata: dict[str, Any] = Field(default_factory=dict)


class RemoteMLIPRelaxationSummary(BaseModel):
    """Strict summary emitted by the cluster-side MLIP relaxation dispatcher."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "yzw_mlip_relax.v1"
    status: str = "executed"
    model: str = Field(min_length=1)
    model_ref: str = Field(min_length=1)
    input: str = Field(min_length=1)
    output: str = Field(min_length=1)
    atom_count: int = Field(gt=0)
    energy_ev: float
    force_max_ev_per_ang: float = Field(ge=0)
    converged: bool
    steps: int = Field(ge=0)
    cpu_only: bool
    evidence_boundary: str = Field(min_length=1)


def parse_remote_mlip_relaxation_summary(
    payload: Mapping[str, Any] | str,
) -> RemoteMLIPRelaxationSummary:
    """Parse only the versioned, non-promoting cluster relaxation summary."""

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError("remote MLIP relaxation summary is not valid JSON") from exc
    summary = RemoteMLIPRelaxationSummary.model_validate(payload)
    if summary.schema_version != "yzw_mlip_relax.v1":
        raise ValueError("unsupported remote MLIP relaxation summary schema")
    if summary.status != "executed":
        raise ValueError("remote MLIP relaxation did not execute")
    if not summary.cpu_only:
        raise ValueError("remote MLIP relaxation must be CPU-only")
    return summary


def _read_ase_snapshot(
    path: Path,
    *,
    structure_id: str,
    constraints: tuple[tuple[int, ...], ...] = (),
) -> LocalStructureSnapshot:
    require_dependency("ase", "ase")
    from ase.io import read

    try:
        atoms = read(str(path), index=0)
    except (OSError, ValueError, IndexError) as exc:
        raise ValueError(f"unable to read structure file: {path}") from exc
    return snapshot_from_ase(atoms, structure_id=structure_id, constraints=constraints)


def _validate_atom_identity(
    expected: LocalStructureSnapshot,
    actual: LocalStructureSnapshot,
    *,
    label: str,
) -> None:
    if actual.species != expected.species or len(actual.species) != len(expected.species):
        raise ValueError(f"remote MLIP {label} atom identity mismatch")
    if actual.pbc != expected.pbc:
        raise ValueError(f"remote MLIP {label} periodic-boundary mismatch")
    for expected_row, actual_row in zip(
        expected.lattice_angstrom, actual.lattice_angstrom, strict=True
    ):
        if any(
            abs(float(left) - float(right)) > 1e-7
            for left, right in zip(expected_row, actual_row, strict=True)
        ):
            raise ValueError(f"remote MLIP {label} cell mismatch")


def _validate_input_coordinates(
    expected: LocalStructureSnapshot,
    actual: LocalStructureSnapshot,
) -> None:
    if len(actual.fractional_coordinates) != len(expected.fractional_coordinates):
        raise ValueError("remote MLIP input coordinate count mismatch")
    for expected_row, actual_row in zip(
        expected.fractional_coordinates,
        actual.fractional_coordinates,
        strict=True,
    ):
        # Periodic coordinates may be wrapped by ASE while preserving the
        # same physical input structure.
        if any(
            abs((float(left) - float(right)) - round(float(left) - float(right))) > 1e-7
            for left, right in zip(expected_row, actual_row, strict=True)
        ):
            raise ValueError("remote MLIP input coordinate hash mismatch")


def build_remote_mlip_preoptimization_record(
    *,
    summary: Mapping[str, Any] | str | RemoteMLIPRelaxationSummary,
    candidate_id: str,
    source_structure: LocalStructureSnapshot,
    input_path: str | Path,
    output_path: str | Path,
    model: str,
    model_ref: str,
    model_version: str,
    model_weights_sha256: str,
    decision_context: ScientificDecisionContext | None = None,
    calculator_ref: str = "remote.mlip",
    calculator_version: str = "yzw_mlip_relax.v1",
) -> PreoptimizationRecord:
    """Bind a transferred cluster MLIP output to a local VASP candidate record.

    The transfer itself is owned by the shared remote-transfer boundary. This
    adapter only parses the dispatcher receipt, re-reads both structure files,
    checks atom/cell identity, and keeps the result at the engineering ceiling.
    """

    parsed = (
        summary
        if isinstance(summary, RemoteMLIPRelaxationSummary)
        else parse_remote_mlip_relaxation_summary(summary)
    )
    if parsed.model != model or parsed.model_ref != model_ref:
        raise ValueError("remote MLIP model identity mismatch")
    if not model_version:
        raise ValueError("remote MLIP model_version is required")
    if len(model_weights_sha256) != 64 or any(
        character not in "0123456789abcdef" for character in model_weights_sha256
    ):
        raise ValueError("remote MLIP model_weights_sha256 must be a lowercase SHA-256")
    if parsed.atom_count != len(source_structure.species):
        raise ValueError("remote MLIP summary atom count does not match input structure")

    input_file = Path(input_path).expanduser().resolve(strict=True)
    output_file = Path(output_path).expanduser().resolve(strict=True)
    if input_file == output_file:
        raise ValueError("remote MLIP output must not overwrite the input structure")
    input_snapshot = _read_ase_snapshot(
        input_file,
        structure_id=source_structure.structure_id,
        constraints=source_structure.constraints,
    )
    _validate_atom_identity(source_structure, input_snapshot, label="input")
    _validate_input_coordinates(source_structure, input_snapshot)
    output_snapshot = _read_ase_snapshot(
        output_file,
        structure_id=f"{candidate_id}.mlip-output",
        constraints=source_structure.constraints,
    )
    _validate_atom_identity(source_structure, output_snapshot, label="output")

    warnings = [
        "preoptimization_is_candidate_screening_and_not_vasp_evidence",
        "remote_mlip_output_re_read_and_structure_identity_checked",
    ]
    if decision_context is None:
        warnings.append("exploratory_structure_result_not_bound_to_scientific_decision_context")
    if not parsed.converged:
        warnings.append("remote_mlip_relaxation_not_converged")
    metadata = {
        "remote_summary_schema_version": parsed.schema_version,
        "remote_input": parsed.input,
        "remote_output": parsed.output,
        "input_readback_sha256": input_snapshot.content_sha256,
        "output_readback_sha256": output_snapshot.content_sha256,
        "model": parsed.model,
        "model_ref": parsed.model_ref,
        "model_weights_sha256": model_weights_sha256,
        "cpu_only": parsed.cpu_only,
        "evidence_boundary": parsed.evidence_boundary,
    }
    return PreoptimizationRecord(
        candidate_id=candidate_id,
        decision_context=decision_context,
        source_structure_sha256=source_structure.content_sha256,
        optimized_structure=output_snapshot,
        optimized_structure_sha256=output_snapshot.content_sha256,
        calculator_ref=calculator_ref,
        calculator_version=calculator_version,
        model_ref=model_ref,
        model_version=model_version,
        model_weights_sha256=model_weights_sha256,
        energy_ev=parsed.energy_ev,
        max_force_ev_per_angstrom=parsed.force_max_ev_per_ang,
        converged=parsed.converged,
        steps=parsed.steps,
        warnings=tuple(dict.fromkeys(warnings)),
        metadata=metadata,
    )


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
            warnings=tuple(
                dict.fromkeys(
                    [
                        *result.warnings,
                        "preoptimization_is_candidate_screening_and_not_vasp_evidence",
                        *(
                            [
                                "exploratory_structure_result_not_bound_to_scientific_decision_context"
                            ]
                            if request.decision_context is None
                            else []
                        ),
                    ]
                )
            ),
        )


def preoptimize_candidates(
    request: PreoptimizationRequest,
    *,
    backend: PreoptimizationBackend,
) -> tuple[PreoptimizationRecord, ...]:
    request.validate_decisions()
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
    parameter_reasons: dict[str, str] | None = None,
    task_family: str | None = None,
    vasp_version: str | None = None,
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
        lattice_vectors_angstrom=list(structure.lattice_vectors_angstrom),
        coordinate_mode=structure.coordinate_mode,
        selective_dynamics_flags=list(structure.selective_dynamics_flags),
        method_profile=method_profile,
        incar_tags=dict(incar_tags),
        parameter_reasons=parameter_reasons,
        task_family=task_family,
        vasp_version=vasp_version,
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
        parameter_decision_set_refs=tuple(parameter_decision_set_refs),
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
