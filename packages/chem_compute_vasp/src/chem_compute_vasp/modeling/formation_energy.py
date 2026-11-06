from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_vasp.modeling.common import ModelingRequestBase


class DefectFormationEnergyRequest(ModelingRequestBase):
    defect_candidate_ref: str = Field(min_length=1)
    defect_total_energy_ev: float
    pristine_total_energy_ev: float
    atom_count_deltas: dict[str, float] = Field(min_length=1)
    chemical_potentials_ev: dict[str, float] = Field(min_length=1)
    chemical_potential_set_ref: str = Field(min_length=1)
    reference_state_refs: tuple[str, ...] = Field(min_length=1)
    charge_state: int = 0
    fermi_level_ev: float | None = None
    valence_band_max_ev: float | None = None
    correction_terms_ev: tuple[float, ...] = ()
    correction_evidence_refs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_inputs(self) -> DefectFormationEnergyRequest:
        if set(self.atom_count_deltas) != set(self.chemical_potentials_ev):
            raise ValueError(
                "atom_count_deltas and chemical_potentials_ev must have matching species"
            )
        if self.charge_state and (
            self.fermi_level_ev is None
            or self.valence_band_max_ev is None
            or not self.correction_evidence_refs
        ):
            raise ValueError(
                "charged defect formation energy requires Fermi/VBM values and correction evidence"
            )
        if len(self.correction_terms_ev) != len(self.correction_evidence_refs):
            raise ValueError("correction terms and correction evidence refs must align")
        return self


class DefectFormationEnergyResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    defect_candidate_ref: str
    formation_energy_ev: float
    chemical_potential_set_ref: str
    reference_state_refs: tuple[str, ...]
    correction_evidence_refs: tuple[str, ...]
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    qualification_ceiling: str = "engineering_validation"
    warnings: tuple[str, ...] = (
        "formation_energy_requires_independent_reference_and_convergence_review",
    )


def calculate_defect_formation_energy(
    request: DefectFormationEnergyRequest,
) -> DefectFormationEnergyResult:
    request.validate_decisions()
    chemical_term = sum(
        request.atom_count_deltas[species] * request.chemical_potentials_ev[species]
        for species in request.atom_count_deltas
    )
    charge_term = 0.0
    if request.charge_state:
        if request.fermi_level_ev is None or request.valence_band_max_ev is None:
            raise ValueError("charged defect formation energy requires Fermi/VBM values")
        charge_term = request.charge_state * (request.fermi_level_ev + request.valence_band_max_ev)
    correction_term = sum(request.correction_terms_ev)
    formation_energy = (
        request.defect_total_energy_ev
        - request.pristine_total_energy_ev
        - chemical_term
        + charge_term
        + correction_term
    )
    payload = request.model_dump(mode="json", exclude={"decision_context"})
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return DefectFormationEnergyResult(
        defect_candidate_ref=request.defect_candidate_ref,
        formation_energy_ev=formation_energy,
        chemical_potential_set_ref=request.chemical_potential_set_ref,
        reference_state_refs=request.reference_state_refs,
        correction_evidence_refs=request.correction_evidence_refs,
        input_sha256=hashlib.sha256(encoded).hexdigest(),
    )
