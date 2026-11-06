"""Check explicit reaction coefficients without balancing or merging states.

Composition and charge are source-bound declarations, not inferred identities.
All energies are eV per declared species; coefficients refer to the reaction as
written, with products positive and reactants negative.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.contracts import GateResult, GateStatus


class _AccountingModel(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )

    @field_validator("*", mode="before")
    @classmethod
    def reject_boolean_numbers(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("reaction accounting does not accept boolean values")
        return value


class ReactionSpecies(_AccountingModel):
    species_ref: str = Field(min_length=1)
    element_counts: dict[str, float]
    charge_e: float
    identity_ref: str = Field(min_length=1)
    composition_source_ref: str = Field(min_length=1)

    @field_validator("element_counts", mode="before")
    @classmethod
    def validate_elements(cls, value: dict[str, float]) -> dict[str, float]:
        # Use the existing optional structure dependency, not a second periodic
        # table or formula parser. Empty composition is reserved for electrons.
        try:
            # Import name is a test seam for the missing-extra path; keep it.
            from pymatgen.core import Composition, Element  # type: ignore[attr-defined]
        except ImportError as exc:
            raise ValueError(
                "reaction bookkeeping requires the existing pymatgen structure extra"
            ) from exc

        if not isinstance(value, dict) or any(
            isinstance(count, bool)
            or not isinstance(count, (int, float))
            or not math.isfinite(count)
            or count <= 0
            for count in value.values()
        ):
            raise ValueError("element counts must be finite and positive")
        for symbol in value:
            if Element(symbol).symbol != symbol:
                raise ValueError("element counts require canonical element symbols")
        Composition(value, strict=True)
        return value


class ReactionReservoir(_AccountingModel):
    species: ReactionSpecies
    coefficient: float
    chemical_potential_ev: float
    chemical_potential_source_ref: str = Field(min_length=1)
    reference_state_ref: str = Field(min_length=1)
    role: Literal["electron", "proton", "fixed"]

    @model_validator(mode="after")
    def validate_role(self) -> ReactionReservoir:
        if self.coefficient == 0:
            raise ValueError("reservoir coefficient must be non-zero")
        composition, charge = self.species.element_counts, self.species.charge_e
        if self.role == "electron" and (composition or charge != -1):
            raise ValueError("electron reservoir requires no elements and charge -1")
        if self.role == "proton" and (composition != {"H": 1.0} or charge != 1):
            raise ValueError("proton reservoir requires one H and charge +1")
        if self.role == "fixed" and (
            not composition or (composition == {"H": 1.0} and charge == 1)
        ):
            raise ValueError("electron/proton reservoirs must declare their physical role")
        return self


class ReactionBookkeepingPolicy(_AccountingModel):
    contract_version: Literal["chem_compute.reaction_bookkeeping.v1"] = (
        "chem_compute.reaction_bookkeeping.v1"
    )
    method_profile_ref: str = Field(min_length=1)
    balance_tolerance: float = Field(gt=0, le=1e-8)


class ReactionBookkeepingSpec(ReactionBookkeepingPolicy):
    state_species: tuple[ReactionSpecies, ...] = Field(min_length=1)
    reservoirs: tuple[ReactionReservoir, ...] = ()

    @model_validator(mode="after")
    def validate_species_refs(self) -> ReactionBookkeepingSpec:
        refs = [species.species_ref for species in self.state_species]
        refs.extend(term.species.species_ref for term in self.reservoirs)
        if len(refs) != len(set(refs)):
            raise ValueError("state and reservoir species refs must be unique and disjoint")
        if any(not species.element_counts for species in self.state_species):
            raise ValueError("state species require a non-empty elemental composition")
        roles = [term.role for term in self.reservoirs if term.role != "fixed"]
        if len(roles) != len(set(roles)):
            raise ValueError("electron/proton roles must each have one explicit reservoir")
        return self


class ReactionBookkeepingResult(_AccountingModel):
    contract_version: Literal["chem_compute.reaction_bookkeeping_result.v1"] = (
        "chem_compute.reaction_bookkeeping_result.v1"
    )
    element_residuals: dict[str, float]
    charge_residual_e: float
    baseline_reservoir_energy_ev: float
    gate: GateResult


def evaluate_reaction_bookkeeping(
    spec: ReactionBookkeepingSpec, *, stoichiometry: Mapping[str, float]
) -> ReactionBookkeepingResult:
    """Return residuals and a gate; never repair the supplied stoichiometry."""
    spec = type(spec).model_validate(spec.model_dump(mode="python"))
    states = {species.species_ref: species for species in spec.state_species}
    if set(states) != set(stoichiometry):
        raise ValueError("reaction bookkeeping must bind exactly the supplied states")
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value == 0
        for value in stoichiometry.values()
    ):
        raise ValueError("reaction coefficients must be finite non-zero numbers")
    terms = [(stoichiometry[ref], species) for ref, species in states.items()]
    terms.extend((term.coefficient, term.species) for term in spec.reservoirs)
    if not any(coefficient > 0 for coefficient, _ in terms) or not any(
        coefficient < 0 for coefficient, _ in terms
    ):
        raise ValueError("reaction requires reactants and products")
    elements = sorted({element for _, species in terms for element in species.element_counts})
    try:
        residuals = {
            element: math.fsum(
                coefficient * species.element_counts.get(element, 0)
                for coefficient, species in terms
            )
            for element in elements
        }
        charge = math.fsum(coefficient * species.charge_e for coefficient, species in terms)
        energy = math.fsum(
            term.coefficient * term.chemical_potential_ev for term in spec.reservoirs
        )
    except (OverflowError, ValueError) as exc:
        raise ValueError("reaction bookkeeping sums must remain finite") from exc
    if not all(math.isfinite(value) for value in (*residuals.values(), charge, energy)):
        raise ValueError("reaction bookkeeping sums must remain finite")
    blockers = []
    if any(abs(value) > spec.balance_tolerance for value in residuals.values()):
        blockers.append("reaction_element_imbalance")
    if abs(charge) > spec.balance_tolerance:
        blockers.append("reaction_charge_imbalance")
    evidence = {spec.method_profile_ref}
    for _, species in terms:
        evidence.update((species.identity_ref, species.composition_source_ref))
    for term in spec.reservoirs:
        evidence.update((term.chemical_potential_source_ref, term.reference_state_ref))
    return ReactionBookkeepingResult(
        element_residuals=residuals,
        charge_residual_e=charge,
        baseline_reservoir_energy_ev=energy,
        gate=GateResult(
            gate_id="gate.reaction_bookkeeping.v1",
            status=GateStatus.FAIL if blockers else GateStatus.PASS,
            message="Explicit element and charge balance checked; sources remain declarations.",
            evidence_refs=sorted(evidence),
            blockers=blockers,
        ),
    )
