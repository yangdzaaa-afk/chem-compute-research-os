from __future__ import annotations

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


def build_phonon_displacements(
    request: PhononDisplacementRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Generate displacement supercells; force collection and phonon analysis remain downstream."""
    request.validate_decisions()
    require_dependency("phonopy")
    import numpy as np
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
