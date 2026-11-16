from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any

import numpy as np
from pydantic import Field

from chem_compute_vasp.modeling._generated_geometry import (
    _validate_generated_geometry,
    _validate_generation_source,
)
from chem_compute_vasp.modeling.adapters import snapshot_from_ase, snapshot_to_ase
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.optimization import CalculatorSpec
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class NebInterpolationRequest(ModelingRequestBase):
    initial_structure: LocalStructureSnapshot
    final_structure: LocalStructureSnapshot
    intermediate_image_count: int = Field(ge=1, le=99)
    mic: bool = False


class NebOptimizationRequest(NebInterpolationRequest):
    calculator_spec: CalculatorSpec
    fmax_ev_per_angstrom: float = Field(default=0.1, gt=0, le=1)
    max_steps: int = Field(default=100, ge=1, le=10000)
    neb_method: str = "improvedtangent"


def interpolate_neb_candidates(request: NebInterpolationRequest) -> tuple[LocalModelCandidate, ...]:
    request.validate_decisions()
    _, snapshots = _validated_interpolation(request)
    candidates: list[LocalModelCandidate] = []
    for index, snapshot in enumerate(snapshots, start=1):
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{request.request_id}.image-{index:02d}.candidate",
                operation="neb_initial_interpolation",
                source_structure_ref=request.initial_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="ase.mep.interpolate",
                algorithm_version=dependency_version("ase"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=("interpolation_is_not_path_optimization_or_transition_state_evidence",),
            )
        )
    return tuple(candidates)


def _validated_interpolation(
    request: NebInterpolationRequest,
) -> tuple[list[Any], list[LocalStructureSnapshot]]:
    """Validate every initial image before issuing candidates or running a calculator."""
    for label, source in (
        ("initial", request.initial_structure),
        ("final", request.final_structure),
    ):
        _validate_generation_source(source, label=f"NEB {label} endpoint")
    if request.initial_structure.species != request.final_structure.species:
        raise ValueError("NEB endpoints must have identical species ordering")
    if request.initial_structure.lattice_angstrom != request.final_structure.lattice_angstrom:
        raise ValueError("NEB endpoints must have identical cells")
    if request.initial_structure.pbc != request.final_structure.pbc:
        raise ValueError("NEB endpoints must have identical periodic-boundary flags")
    from ase.mep import interpolate

    images = [snapshot_to_ase(request.initial_structure)]
    images.extend(
        snapshot_to_ase(request.initial_structure) for _ in range(request.intermediate_image_count)
    )
    images.append(snapshot_to_ase(request.final_structure))
    interpolate(images, mic=request.mic, use_scaled_coord=True)  # type: ignore[no-untyped-call]
    if len(images) != request.intermediate_image_count + 2:
        raise ValueError("NEB interpolation changed image count")
    initial = request.initial_structure
    start = np.array(initial.fractional_coordinates, dtype=float)
    end = np.array(request.final_structure.fractional_coordinates, dtype=float)
    # ASE's existing scaled-coordinate algorithm wraps endpoints when mic=True;
    # it does not find the shortest Cartesian path in this mode.
    if request.mic:
        for axis, periodic in enumerate(initial.pbc):
            if periodic:
                start[:, axis] %= 1.0
                start[:, axis] %= 1.0
                end[:, axis] %= 1.0
                end[:, axis] %= 1.0
    snapshots = []
    for index, image in enumerate(images):
        snapshot = snapshot_from_ase(
            image,
            structure_id=f"{request.request_id}.image-{index:02d}",
            constraints=initial.constraints,
        ).model_copy(update={"atom_identity": initial.atom_identity})
        endpoint = index in (0, len(images) - 1)
        source = initial if index == 0 else request.final_structure
        reference = source.fractional_coordinates if endpoint else start
        displacement = (
            np.zeros_like(start)
            if endpoint
            else ((end - start) * (index / (len(images) - 1)))
            @ np.asarray(initial.lattice_angstrom)
        )
        _validate_generated_geometry(
            snapshot,
            reference_species=initial.species,
            reference_cell=initial.lattice_angstrom,
            reference_fractional=reference,
            expected_displacements_angstrom=displacement,
            expected_pbc=initial.pbc,
            label=f"NEB initial interpolation image {index}",
        )
        if not endpoint:
            snapshots.append(snapshot)
    return images, snapshots


def optimize_neb_path(
    request: NebOptimizationRequest,
    *,
    calculator: object,
    calculator_factory: Callable[[], object] | None = None,
) -> tuple[LocalModelCandidate, ...]:
    """Locally optimize an interpolated band with an explicit ASE calculator."""
    request.validate_decisions(require_context=True)
    if calculator is None:
        raise ValueError("an explicit calculator instance is required")
    from ase.mep import NEB
    from ase.optimize import BFGS

    images, _ = _validated_interpolation(request)
    if calculator_factory is not None:
        calculators = [calculator_factory() for _ in images]
    else:
        try:
            calculators = [deepcopy(calculator) for _ in images]
        except Exception as exc:
            raise ValueError(
                "calculator must be independently copyable; provide calculator_factory"
            ) from exc
    if any(item is calculator for item in calculators):
        raise ValueError("calculator_factory must return independent calculator instances")
    for image, image_calculator in zip(images, calculators, strict=True):
        image.calc = image_calculator
    band: Any = NEB(images, method=request.neb_method)  # type: ignore[no-untyped-call]
    optimizer: Any = BFGS(band, logfile=None)
    converged = bool(optimizer.run(fmax=request.fmax_ev_per_angstrom, steps=request.max_steps))
    candidates: list[LocalModelCandidate] = []
    for index, image in enumerate(images[1:-1], start=1):
        snapshot = snapshot_from_ase(
            image,
            structure_id=f"{request.request_id}.optimized-{index:02d}",
            constraints=request.initial_structure.constraints,
        ).model_copy(update={"atom_identity": request.initial_structure.atom_identity})
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{snapshot.structure_id}.candidate",
                operation="neb_local_optimization",
                source_structure_ref=request.initial_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="ase.mep.NEB+ase.optimize.BFGS",
                algorithm_version=dependency_version("ase"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=("local_band_optimization_is_not_transition_state_or_barrier_evidence",),
                metadata={
                    "calculator_ref": request.calculator_spec.calculator_ref,
                    "calculator_version": request.calculator_spec.version,
                    "converged": converged,
                    "steps": int(getattr(optimizer, "nsteps", 0)),
                    "neb_method": request.neb_method,
                    "image_index": index,
                },
            )
        )
    return tuple(candidates)
