"""Bind explicit reaction accounting to electrochemical baseline conditions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from chem_compute_core.electrochemistry import ElectrochemicalReservoirConvention
from chem_compute_core.reaction_bookkeeping import (
    ReactionBookkeepingResult,
    ReactionBookkeepingSpec,
    evaluate_reaction_bookkeeping,
)


class ElectrochemicalBaselineConditions(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    temperature_k: float = Field(gt=0)
    potential_v: float
    potential_scale: Literal["SHE", "RHE"]
    potential_reference_ref: str = Field(min_length=1)
    ph: float
    ph_reference_ref: str = Field(min_length=1)

    @field_validator("temperature_k", "potential_v", "ph", mode="before")
    @classmethod
    def reject_boolean_conditions(cls, value):
        if isinstance(value, bool):
            raise ValueError("baseline conditions require finite numeric values")
        return value


class ElectrochemicalBookkeepingSpec(ReactionBookkeepingSpec):
    baseline_conditions: ElectrochemicalBaselineConditions
    baseline_energy_mode: Literal["explicit_reservoirs_excluded_from_state_and_edge_energies"]


def evaluate_electrochemical_bookkeeping(
    spec: ElectrochemicalBookkeepingSpec,
    *,
    stoichiometry: Mapping[str, float],
    state_bindings: Mapping[str, tuple[str, str]],
    reference_state_refs: tuple[str, ...],
    convention: ElectrochemicalReservoirConvention,
    temperature_k: float,
    potential_reference_v: float,
    potential_reference_ref: str,
    ph_reference: float,
    ph_reference_ref: str,
    electrons_consumed: float,
    protons_consumed: float,
) -> ReactionBookkeepingResult:
    """Reject inconsistent identities, reference conditions, counts or balance.

    State bindings are (structure identity ref, structure review gate ref).
    This verifies equality of declarations, not the authenticity of artifacts.
    Fixed reservoirs are held at their declared baseline chemical potentials.
    """
    spec = ElectrochemicalBookkeepingSpec.model_validate(spec.model_dump(mode="python"))
    convention = ElectrochemicalReservoirConvention.model_validate(convention.model_dump())
    expected = ElectrochemicalBaselineConditions(
        temperature_k=temperature_k,
        potential_v=potential_reference_v,
        potential_scale=convention.potential_reference_scale,
        potential_reference_ref=potential_reference_ref,
        ph=ph_reference,
        ph_reference_ref=ph_reference_ref,
    )
    if spec.baseline_conditions != expected:
        raise ValueError("reaction bookkeeping baseline conditions differ from reaction reference")
    declared = {
        species.species_ref: (species.identity_ref, species.composition_source_ref)
        for species in spec.state_species
    }
    if declared != dict(state_bindings):
        raise ValueError("reaction bookkeeping state identity/composition review binding mismatch")
    if not {term.reference_state_ref for term in spec.reservoirs}.issubset(reference_state_refs):
        raise ValueError("reaction reference_state_refs do not cover reservoirs")
    by_role = {term.role: term for term in spec.reservoirs if term.role != "fixed"}
    for role, count in (("electron", electrons_consumed), ("proton", protons_consumed)):
        coefficient = by_role[role].coefficient if role in by_role else 0.0
        if coefficient != -count:
            raise ValueError(f"reaction bookkeeping {role} coefficient differs from consumed count")
    result = evaluate_reaction_bookkeeping(spec, stoichiometry=stoichiometry)
    if result.gate.status != "pass":
        raise ValueError("reaction bookkeeping failed: " + ", ".join(result.gate.blockers))
    return result
