from __future__ import annotations

import numpy as np
from pydantic import Field, model_validator

from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class ElasticStrainRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    strain_matrices: tuple[tuple[tuple[float, float, float], ...], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_strains(self) -> ElasticStrainRequest:
        for matrix in self.strain_matrices:
            if len(matrix) != 3 or any(len(row) != 3 for row in matrix):
                raise ValueError("strain_matrices must contain 3x3 matrices")
            if np.linalg.det(np.asarray(matrix, dtype=float)) <= 0:
                raise ValueError("deformed lattice must have a positive determinant")
        return self


def build_elastic_strain_candidates(
    request: ElasticStrainRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Generate strain structures; stress fitting requires downstream force calculations."""
    request.validate_decisions()
    base = np.asarray(request.source_structure.lattice_angstrom, dtype=float)
    candidates: list[LocalModelCandidate] = []
    for index, strain in enumerate(request.strain_matrices):
        deformation = np.asarray(strain, dtype=float)
        lattice = (deformation @ base).tolist()
        snapshot = LocalStructureSnapshot.from_payload(
            structure_id=f"{request.request_id}.strain-{index:04d}",
            species=request.source_structure.species,
            lattice_angstrom=lattice,
            fractional_coordinates=request.source_structure.fractional_coordinates,
            pbc=request.source_structure.pbc,
        )
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{snapshot.structure_id}.candidate",
                operation="elastic_strain_generation",
                source_structure_ref=request.source_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="numpy.linalg.elastic_deformation",
                algorithm_version=dependency_version("numpy"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=("elastic_tensor_requires_authorized_stress_calculations_and_strain_fit",),
                metadata={"strain_index": index, "strain_matrix": deformation.tolist()},
            )
        )
    return tuple(candidates)
