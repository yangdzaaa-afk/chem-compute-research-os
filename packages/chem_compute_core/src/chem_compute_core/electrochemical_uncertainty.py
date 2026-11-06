"""Jacobian of the existing electrochemical label with fixed supplied energies."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from chem_compute_core.electrochemical_bookkeeping import ElectrochemicalBookkeepingSpec
from chem_compute_core.electrochemistry import (
    ElectrochemicalReservoirConvention,
    electrochemical_reservoir_corrections,
)
from chem_compute_core.linear_uncertainty import (
    LinearUncertaintyInput,
    LinearUncertaintyResult,
    LinearUncertaintySpec,
    UncertaintyQuantityKey,
    evaluate_linear_uncertainty,
)


def electrochemical_uncertainty_inputs(
    inputs: Mapping[str, Any],
) -> tuple[LinearUncertaintyInput, ...]:
    """Enumerate every quantity, including zero-sensitivity conditions.

    Stoichiometry/counts are exact model coefficients. Supplied electronic and
    correction energies are fixed; this does not differentiate a new calculation.
    Temperature is bound to the method's declared condition source.
    """
    convention = ElectrochemicalReservoirConvention.model_validate(inputs["reservoir_convention"])
    bookkeeping = ElectrochemicalBookkeepingSpec.model_validate(inputs["reaction_bookkeeping"])
    condition_refs = (
        "potential_evidence_ref",
        "potential_reference_evidence_ref",
        "ph_evidence_ref",
        "ph_reference_evidence_ref",
        "temperature_evidence_ref",
    )
    if any(
        not isinstance(inputs.get(ref), str) or not inputs[ref].strip() for ref in condition_refs
    ):
        raise ValueError("uncertainty requires source evidence for all reaction conditions")
    electrochemical_reservoir_corrections(
        convention=convention,
        **{
            name: inputs[name]
            for name in (
                "electrons_consumed",
                "protons_consumed",
                "potential_v",
                "potential_reference_v",
                "ph",
                "ph_reference",
                "temperature_k",
            )
        },
    )
    quantities: list[LinearUncertaintyInput] = []

    def add(
        kind: str,
        subject: str,
        evidence: str,
        sensitivity: float,
        unit: str = "eV",
        index: int | None = None,
    ) -> None:
        quantities.append(
            LinearUncertaintyInput(
                key=UncertaintyQuantityKey(
                    quantity_kind=kind, subject_ref=subject, term_index=index
                ),
                unit=unit,
                evidence_ref=evidence,
                sensitivity=sensitivity,
            )
        )

    for state in inputs["states"]:
        ref = state["state_ref"]
        coefficient = inputs["stoichiometry"][ref]
        add("state_energy", ref, state["energy_source_ref"], coefficient)
        for index, term in enumerate(state.get("correction_terms", [])):
            add("state_correction", ref, term["evidence_ref"], coefficient, index=index)
    edge = inputs["edge_ref"]
    for index, term in enumerate(inputs.get("correction_terms", [])):
        add("edge_correction", edge, term["evidence_ref"], 1.0, index=index)
    for term in bookkeeping.reservoirs:
        add(
            "reservoir_energy",
            term.species.species_ref,
            term.chemical_potential_source_ref,
            term.coefficient,
        )
    ne, nh = inputs["electrons_consumed"], inputs["protons_consumed"]
    target_ph = nh - ne * (convention.potential_scale == "RHE")
    reference_ph = -nh + ne * (convention.potential_reference_scale == "RHE")
    nernst_per_k = 8.617333262145e-5 * math.log(10.0)
    add("potential_v", edge, inputs["potential_evidence_ref"], ne, "V")
    add("potential_reference_v", edge, inputs["potential_reference_evidence_ref"], -ne, "V")
    add(
        "ph",
        edge,
        inputs["ph_evidence_ref"],
        nernst_per_k * inputs["temperature_k"] * target_ph,
        "1",
    )
    add(
        "ph_reference",
        edge,
        inputs["ph_reference_evidence_ref"],
        nernst_per_k * inputs["temperature_k"] * reference_ph,
        "1",
    )
    add(
        "temperature_k",
        edge,
        inputs["temperature_evidence_ref"],
        nernst_per_k * (target_ph * inputs["ph"] + reference_ph * inputs["ph_reference"]),
        "K",
    )
    return tuple(quantities)


def evaluate_electrochemical_uncertainty(
    spec: LinearUncertaintySpec, *, derivation_inputs: Mapping[str, Any]
) -> LinearUncertaintyResult:
    """Call after reaction/coverage checks; allow unknown for inspection only."""
    return evaluate_linear_uncertainty(
        spec, inputs=electrochemical_uncertainty_inputs(derivation_inputs), output_unit="eV"
    )
