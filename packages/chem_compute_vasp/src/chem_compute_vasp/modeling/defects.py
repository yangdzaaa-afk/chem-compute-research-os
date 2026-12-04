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
    charge_states: tuple[int, ...] = (0,)

    @model_validator(mode="after")
    def validate_substitution(self) -> DefectModelingRequest:
        if self.defect_kind == "substitution" and not self.substitute_species:
            raise ValueError("substitute_species is required for substitution")
        if self.defect_kind == "vacancy" and self.substitute_species is not None:
            raise ValueError("substitute_species is not used for vacancy")
        if not self.charge_states:
            raise ValueError("charge_states must contain at least one state")
        if len(set(self.charge_states)) != len(self.charge_states):
            raise ValueError("charge_states must not contain duplicates")
        if any(abs(state) > 10 for state in self.charge_states):
            raise ValueError("charge_states must be bounded between -10 and 10")
        return self


def enumerate_defect_candidates(
    request: DefectModelingRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Generate geometry candidates; formation energies remain outside this adapter."""
    request.validate_decisions()
    from pymatgen.core.structure import Structure

    structure = snapshot_to_pymatgen(request.source_structure)
    generator_name = "pymatgen.StructureEditor"
    generated_structures: list[tuple[Structure, int | None, str]] = []
    try:
        from pymatgen.analysis.defects.generators import (
            SubstitutionGenerator,
            VacancyGenerator,
        )

        if request.defect_kind == "vacancy":
            defects = VacancyGenerator().generate(structure, [request.target_species])
            generator_name = "pymatgen-analysis-defects.VacancyGenerator"
        else:
            defects = SubstitutionGenerator().generate(
                structure,
                {request.target_species: request.substitute_species},
            )
            generator_name = "pymatgen-analysis-defects.SubstitutionGenerator"
        for defect in defects:
            generated_structures.append(
                (
                    defect.defect_structure,
                    getattr(defect, "defect_site_index", None),
                    str(getattr(defect, "name", request.defect_kind)),
                )
            )
            if len(generated_structures) >= request.max_candidates:
                break
    except ImportError:
        matching_indices = [
            index
            for index, site in enumerate(structure.sites)
            if str(site.specie) == request.target_species
        ][: request.max_candidates]
        for index in matching_indices:
            candidate_structure = structure.copy()
            if request.defect_kind == "vacancy":
                candidate_structure.remove_sites([index])
            else:
                candidate_structure.replace(index, request.substitute_species)
            generated_structures.append((candidate_structure, index, request.defect_kind))
    candidates: list[LocalModelCandidate] = []
    for index, (candidate_structure, site_index, defect_name) in enumerate(generated_structures):
        # Defect generators may decorate neutral atoms as Species("Si", 0).
        # VASP candidates require elemental symbols, while charge remains the
        # explicit candidate metadata rather than an oxidation-state string.
        candidate_structure = candidate_structure.copy()
        candidate_structure.remove_oxidation_states()
        for charge_state in request.charge_states:
            charge_suffix = "" if charge_state == 0 else f".q{charge_state:+d}"
            snapshot = snapshot_from_pymatgen(
                candidate_structure,
                structure_id=f"{request.request_id}.{request.defect_kind}-{index}{charge_suffix}",
            )
            candidates.append(
                LocalModelCandidate.issue(
                    candidate_id=f"{snapshot.structure_id}.candidate",
                    operation=f"{request.defect_kind}_enumeration",
                    source_structure_ref=request.source_structure.structure_id,
                    structure=snapshot,
                    decision_context=request.decision_context,
                    algorithm_id=generator_name,
                    algorithm_version=dependency_version(
                        "pymatgen-analysis-defects"
                        if generator_name.startswith("pymatgen-analysis-defects")
                        else "pymatgen"
                    ),
                    input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                    warnings=(
                        "defect_formation_energy_requires_chemical_potentials_charge_corrections_and_reference_states",
                    ),
                    metadata={
                        "site_index": None if site_index is None else int(site_index),
                        "defect_name": defect_name,
                        "target_species": request.target_species,
                        "charge_state": charge_state,
                        "charge_state_policy": "explicit_enumeration_only",
                    },
                )
            )
            if len(candidates) >= request.max_candidates:
                return tuple(candidates)
    return tuple(candidates)
