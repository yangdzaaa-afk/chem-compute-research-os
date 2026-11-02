"""Explicit baseline reservoirs enter v3 without reinterpreting v1/v2."""

import copy
import runpy
from pathlib import Path

import pytest
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionLabel,
    ElectrochemicalReactionRequest,
    derive_electrochemical_reaction_label,
)

_old = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_labels.py")))


def _request(**updates):
    request = _old["_request"](protons_consumed=0, electrons_consumed=2, potential_v=0.2, ph=1.0)
    spec = {
        "method_profile_ref": "method.reaction.bookkeeping.v1",
        "balance_tolerance": 1e-12,
        "baseline_energy_mode": "explicit_reservoirs_excluded_from_state_and_edge_energies",
        "baseline_conditions": dict(
            temperature_k=298.15,
            potential_v=0.2,
            potential_scale="RHE",
            potential_reference_ref=request.potential_reference_ref,
            ph=1.0,
            ph_reference_ref=request.ph_reference_ref,
        ),
        "state_species": [
            dict(
                species_ref=state.state_ref,
                element_counts={"Cu": 1},
                charge_e=charge,
                identity_ref=state.structure_identity_ref,
                composition_source_ref=state.structure_identity_gate_ref,
            )
            for state, charge in zip(request.states, (2, 0), strict=True)
        ],
        "reservoirs": [
            dict(
                species=dict(
                    species_ref="electron",
                    element_counts={},
                    charge_e=-1,
                    identity_ref="particle.electron",
                    composition_source_ref="review.electron",
                ),
                coefficient=-2.0,
                chemical_potential_ev=-0.4,
                chemical_potential_source_ref="energy.electron",
                reference_state_ref="ref.che.1",
                role="electron",
            )
        ],
    }
    payload = request.model_dump(mode="python")
    payload["reaction_bookkeeping"] = spec
    payload.update(updates)
    return ElectrochemicalReactionRequest.model_validate(payload)


def test_v3_reduction_adds_baseline_energy_separately_and_round_trips():
    request = _request()
    label = derive_electrochemical_reaction_label(request)
    assert label.contract_version.endswith(".v3")
    assert label.baseline_reservoir_energy_ev == pytest.approx(0.8)
    assert label.reaction_free_energy_ev == pytest.approx(3.2)
    assert label.edge_correction_ev == 0.3
    assert label.reaction_bookkeeping_result.gate.status == "pass"
    assert "energy.electron" in label.evidence_refs
    assert ElectrochemicalReactionLabel.model_validate_json(label.model_dump_json()) == label
    assert (
        derive_electrochemical_reaction_label(
            ElectrochemicalReactionRequest.model_validate_json(request.model_dump_json())
        )
        == label
    )
    assert label.as_dataset_row()["baseline_reservoir_energy_ev"] == pytest.approx(0.8)


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("temperature_k", 300, "baseline conditions"),
        ("potential_v", 0, "baseline conditions"),
        ("potential_scale", "SHE", "baseline conditions"),
        ("ph", 0, "baseline conditions"),
        ("potential_reference_ref", "other", "baseline conditions"),
        ("ph_reference_ref", "other", "baseline conditions"),
    ],
)
def test_baseline_energy_requires_exact_reference_conditions(field, value, message):
    spec = _request().reaction_bookkeeping.model_dump(mode="json")
    spec["baseline_conditions"][field] = value
    with pytest.raises(ValueError, match=message):
        derive_electrochemical_reaction_label(_request(reaction_bookkeeping=spec))


@pytest.mark.parametrize(
    "change,message",
    [
        ("element", "reaction_element_imbalance"),
        ("charge", "reaction_charge_imbalance"),
        ("identity", "binding mismatch"),
        ("review", "binding mismatch"),
        ("count", "consumed count"),
        ("reference", "cover reservoirs"),
        ("missing", "consumed count"),
    ],
)
def test_inconsistent_reaction_declarations_fail_closed(change, message):
    spec = _request().reaction_bookkeeping.model_dump(mode="json")
    if change == "element":
        spec["state_species"][1]["element_counts"] = {"Zn": 1}
    if change == "charge":
        spec["state_species"][1]["charge_e"] = 1
    if change == "identity":
        spec["state_species"][0]["identity_ref"] = "other"
    if change == "review":
        spec["state_species"][0]["composition_source_ref"] = "other"
    if change == "count":
        spec["reservoirs"][0]["coefficient"] = -1
    if change == "reference":
        spec["reservoirs"][0]["reference_state_ref"] = "other"
    if change == "missing":
        spec["reservoirs"] = []
    with pytest.raises(ValueError, match=message):
        derive_electrochemical_reaction_label(_request(reaction_bookkeeping=spec))


def test_proton_electron_surface_reaction_and_condition_shifts():
    spec = _request().reaction_bookkeeping.model_dump(mode="json")
    spec["state_species"][0].update(element_counts={"Pt": 1}, charge_e=0)
    spec["state_species"][1].update(element_counts={"Pt": 1, "H": 1}, charge_e=0)
    spec["reservoirs"][0]["coefficient"] = -1
    proton = copy.deepcopy(spec["reservoirs"][0])
    proton.update(
        species=dict(
            species_ref="proton",
            element_counts={"H": 1},
            charge_e=1,
            identity_ref="particle.proton",
            composition_source_ref="review.proton",
        ),
        chemical_potential_ev=-0.6,
        chemical_potential_source_ref="energy.proton",
        role="proton",
    )
    spec["reservoirs"].append(proton)
    label = derive_electrochemical_reaction_label(
        _request(
            reaction_bookkeeping=spec,
            protons_consumed=1,
            electrons_consumed=1,
            potential_v=0.5,
            ph=7,
        )
    )
    assert label.baseline_reservoir_energy_ev == 1.0
    assert label.potential_correction_ev + label.ph_correction_ev == pytest.approx(0.3)
    assert label.reaction_free_energy_ev == pytest.approx(3.7)


def test_bookkeeping_cannot_be_attached_to_legacy_formula():
    with pytest.raises(ValueError, match="requires an explicit"):
        derive_electrochemical_reaction_label(
            _request(reservoir_convention=None), allow_legacy_v1_replay=True
        )


@pytest.mark.parametrize(
    "species,coefficients,energies,expected",
    [
        ([{"H": 2}, {"O": 2}, {"H": 2, "O": 1}], [-2, -1, 2], [-1, -2, -4], -3.7),
        ([{"C": 1}, {"C": 1}], [-1, 1], [-10, -11], -0.7),
    ],
)
def test_neutral_chemistry_and_same_composition_states_keep_explicit_energies(
    species, coefficients, energies, expected
):
    request = _request(protons_consumed=0, electrons_consumed=0)
    states = [_old["_state"](f"state.{index}", energy) for index, energy in enumerate(energies)]
    spec = request.reaction_bookkeeping.model_dump(mode="json")
    spec["reservoirs"] = []
    spec["state_species"] = [
        dict(
            species_ref=state.state_ref,
            element_counts=composition,
            charge_e=0,
            identity_ref=state.structure_identity_ref,
            composition_source_ref=state.structure_identity_gate_ref,
        )
        for state, composition in zip(states, species, strict=True)
    ]
    request = _request(
        states=states,
        stoichiometry={
            state.state_ref: coefficient
            for state, coefficient in zip(states, coefficients, strict=True)
        },
        reaction_bookkeeping=spec,
        protons_consumed=0,
        electrons_consumed=0,
    )
    label = derive_electrochemical_reaction_label(request)
    assert label.reaction_free_energy_ev == pytest.approx(expected)
    assert label.baseline_reservoir_energy_ev == 0
    assert len(label.state_refs) == len(states)


def test_v2_serialization_omits_new_optional_fields():
    request = _old["_request"]()
    label = derive_electrochemical_reaction_label(request)
    assert "reaction_bookkeeping" not in label.derivation_inputs
    assert "reaction_bookkeeping_result" not in label.model_dump(mode="json")
    assert "baseline_reservoir_energy_ev" not in label.as_dataset_row()
    # Pinned by an independent read-only execution of a139146's producer.
    assert label.input_sha256 == "027a42e191bc3830d2d5bc054a91551256a9b10041d59cb483d2032abfaf5aaa"
    assert (
        label.as_dataset_row()["label_sha256"]
        == "96c81a40c6422a72f1fd98df2c4a577cb68d67cdc28bdb6157b6b408e010c799"
    )
