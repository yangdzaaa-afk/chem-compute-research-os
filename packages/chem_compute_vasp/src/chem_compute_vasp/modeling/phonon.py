from __future__ import annotations

import hashlib
import json
from typing import Literal

import numpy as np
from pydantic import Field, model_validator

from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
    require_dependency,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class PhononDisplacementRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    supercell_matrix: tuple[tuple[int, int, int], ...] = Field(min_length=3, max_length=3)
    displacement_distance_angstrom: float = Field(default=0.01, gt=0, le=0.2)

    @model_validator(mode="after")
    def validate_supercell(self) -> PhononDisplacementRequest:
        matrix = self.supercell_matrix
        if any(len(row) != 3 for row in matrix):
            raise ValueError("supercell_matrix must be 3x3")
        if round(_determinant(matrix)) <= 0:
            raise ValueError("supercell_matrix must have a positive determinant")
        return self


class PhononAnalysisRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    supercell_matrix: tuple[tuple[int, int, int], ...] = Field(min_length=3, max_length=3)
    displacement_distance_angstrom: float = Field(default=0.01, gt=0, le=0.2)
    forces: tuple[tuple[tuple[float, float, float], ...], ...] = Field(min_length=1)
    mesh: tuple[int, int, int] = (2, 2, 2)
    temperatures_k: tuple[float, ...] = Field(default=(300.0,), min_length=1)
    cutoff_frequency_cm1: float | None = Field(default=None, ge=0)
    pretend_real: bool = False
    force_constant_calculator: Literal["traditional", "symfc", "alm"] = "traditional"
    imaginary_frequency_tolerance_cm1: float = Field(default=1e-5, gt=0)

    @model_validator(mode="after")
    def validate_analysis_inputs(self) -> PhononAnalysisRequest:
        if any(len(row) != 3 for row in self.supercell_matrix):
            raise ValueError("supercell_matrix must be 3x3")
        if round(_determinant(self.supercell_matrix)) <= 0:
            raise ValueError("supercell_matrix must have a positive determinant")
        if any(value < 1 for value in self.mesh):
            raise ValueError("mesh values must be positive")
        if any(value < 0 for value in self.temperatures_k):
            raise ValueError("temperatures_k must be non-negative")
        return self


class PhononAnalysisResult(ModelingRequestBase):
    source_structure_ref: str = Field(min_length=1)
    qpoints: tuple[tuple[float, float, float], ...]
    weights: tuple[int, ...]
    frequencies_cm1: tuple[tuple[float, ...], ...]
    imaginary_frequency_count: int = Field(ge=0)
    thermal_temperatures_k: tuple[float, ...]
    free_energy_kj_per_mol: tuple[float, ...]
    entropy_j_per_k_mol: tuple[float, ...]
    heat_capacity_j_per_k_mol: tuple[float, ...]
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    algorithm_id: str = "phonopy.Phonopy.produce_force_constants"
    algorithm_version: str = Field(min_length=1)
    warnings: tuple[str, ...] = (
        "phonon_result_requires_force_set_convergence_and_independent_review",
        "imaginary_frequency_count_is_not_a_stability_or_claim_release_decision",
    )
    qualification_ceiling: str = "engineering_validation"


def analyze_phonon_force_set(request: PhononAnalysisRequest) -> PhononAnalysisResult:
    """Build phonon candidates from a supplied force set without executing VASP."""
    request.validate_decisions()
    phonon, displacement_count, atom_count = _prepare_phonopy(request)
    forces = np.asarray(request.forces, dtype=float)
    if forces.shape != (displacement_count, atom_count, 3):
        raise ValueError(
            "forces must match phonopy displacement/image and supercell atom counts "
            f"({displacement_count}, {atom_count}, 3)"
        )
    phonon.produce_force_constants(
        forces,
        fc_calculator=request.force_constant_calculator,
    )
    phonon.run_mesh(request.mesh)
    mesh = phonon.get_mesh_dict()
    frequencies = np.asarray(mesh["frequencies"], dtype=float)
    phonon.run_thermal_properties(
        temperatures=request.temperatures_k,
        cutoff_frequency=request.cutoff_frequency_cm1,
        pretend_real=request.pretend_real,
    )
    thermal = phonon.get_thermal_properties_dict()
    payload = request.model_dump(mode="json", exclude={"decision_context"})
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return PhononAnalysisResult(
        request_id=request.request_id,
        decision_context=request.decision_context,
        source_structure_ref=request.source_structure.structure_id,
        qpoints=tuple(tuple(float(value) for value in row) for row in mesh["qpoints"]),
        weights=tuple(int(value) for value in mesh["weights"]),
        frequencies_cm1=tuple(tuple(float(value) for value in row) for row in frequencies),
        imaginary_frequency_count=int(
            np.count_nonzero(frequencies < -request.imaginary_frequency_tolerance_cm1)
        ),
        thermal_temperatures_k=tuple(float(value) for value in thermal["temperatures"]),
        free_energy_kj_per_mol=tuple(float(value) for value in thermal["free_energy"]),
        entropy_j_per_k_mol=tuple(float(value) for value in thermal["entropy"]),
        heat_capacity_j_per_k_mol=tuple(float(value) for value in thermal["heat_capacity"]),
        input_sha256=hashlib.sha256(encoded).hexdigest(),
        algorithm_version=dependency_version("phonopy"),
    )


def build_phonon_displacements(
    request: PhononDisplacementRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Generate displacement supercells; force collection and phonon analysis remain downstream."""
    request.validate_decisions()
    require_dependency("phonopy")
    phonon, _, _ = _prepare_phonopy(request)
    images = phonon.supercells_with_displacements
    if images is None:
        raise RuntimeError("phonopy did not generate displacement supercells")
    candidates: list[LocalModelCandidate] = []
    for index, image in enumerate(images):
        if image is None:
            continue
        snapshot = LocalStructureSnapshot.from_payload(
            structure_id=f"{request.request_id}.displacement-{index:04d}",
            species=[str(symbol) for symbol in image.symbols],
            lattice_angstrom=image.cell.tolist(),
            fractional_coordinates=image.scaled_positions.tolist(),
        )
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{snapshot.structure_id}.candidate",
                operation="phonon_displacement_supercell",
                source_structure_ref=request.source_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="phonopy.Phonopy.generate_displacements",
                algorithm_version=dependency_version("phonopy"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=(
                    "displacement_geometry_requires_authorized_force_calculations_before_phonon_analysis",
                ),
                metadata={
                    "displacement_index": index,
                    "supercell_matrix": [list(row) for row in request.supercell_matrix],
                    "displacement_distance_angstrom": request.displacement_distance_angstrom,
                },
            )
        )
    return tuple(candidates)


def _determinant(matrix: tuple[tuple[int, int, int], ...]) -> float:
    a, b, c = matrix
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def _prepare_phonopy(
    request: PhononDisplacementRequest | PhononAnalysisRequest,
) -> tuple[object, int, int]:
    require_dependency("phonopy")
    from phonopy import Phonopy
    from phonopy.structure.atoms import PhonopyAtoms

    unitcell = PhonopyAtoms(
        symbols=list(request.source_structure.species),
        cell=np.asarray(request.source_structure.lattice_angstrom, dtype=float),
        scaled_positions=np.asarray(request.source_structure.fractional_coordinates, dtype=float),
    )
    phonon = Phonopy(unitcell, np.asarray(request.supercell_matrix, dtype=int))
    phonon.generate_displacements(distance=request.displacement_distance_angstrom)
    images = phonon.supercells_with_displacements
    if images is None:
        raise RuntimeError("phonopy did not generate displacement supercells")
    valid_images = [image for image in images if image is not None]
    if not valid_images:
        raise RuntimeError("phonopy generated no displacement supercells")
    return phonon, len(valid_images), len(valid_images[0].symbols)
