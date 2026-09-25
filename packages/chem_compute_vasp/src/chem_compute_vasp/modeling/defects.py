from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from chem_compute_vasp.modeling.adapters import snapshot_from_pymatgen, snapshot_to_pymatgen
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class DefectModelingRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    defect_kind: Literal["vacancy", "substitution"]
    target_species: str = Field(min_length=1)
    substitute_species: str | None = None
    max_candidates: int = Field(default=128, ge=1, le=10000)

    @model_validator(mode="after")
    def validate_substitution(self) -> DefectModelingRequest:
        if self.defect_kind == "substitution" and not self.substitute_species:
            raise ValueError("substitute_species is required for substitution")
        if self.defect_kind == "vacancy" and self.substitute_species is not None:
            raise ValueError("substitute_species is not used for vacancy")
        return self


def enumerate_defect_candidates(
    request: DefectModelingRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Generate geometry candidates; formation energies remain outside this adapter."""
    request.validate_decisions()
    structure = snapshot_to_pymatgen(request.source_structure)
    matching_indices = [
        index
        for index, site in enumerate(structure.sites)
        if str(site.specie) == request.target_species
    ][: request.max_candidates]
    candidates: list[LocalModelCandidate] = []
    for index in matching_indices:
        candidate_structure = structure.copy()
        if request.defect_kind == "vacancy":
            candidate_structure.remove_sites([index])
        else:
            candidate_structure.replace(index, request.substitute_species)
        snapshot = snapshot_from_pymatgen(
            candidate_structure,
            structure_id=f"{request.request_id}.{request.defect_kind}-{index}",
        )
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{snapshot.structure_id}.candidate",
                operation=f"{request.defect_kind}_enumeration",
                source_structure_ref=request.source_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="pymatgen.StructureEditor",
                algorithm_version=dependency_version("pymatgen"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=(
                    "defect_formation_energy_requires_chemical_potentials_charge_corrections_and_reference_states",
                ),
                metadata={"site_index": index, "target_species": request.target_species},
            )
        )
    return tuple(candidates)
