"""v4 rejects physical corrections covered by more than one contribution."""

import copy
import runpy
from pathlib import Path

import pytest
from chem_compute_core.electrochemical_bookkeeping import (
    BASELINE_RESERVOIR_COMPONENT,
    ELECTRON_CONDITION_COMPONENT,
    PROTON_CONDITION_COMPONENT,
)
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionLabel,
    ElectrochemicalReactionRequest,
    derive_electrochemical_reaction_label,
)

_v3 = runpy.run_path(str(Path(__file__).with_name("test_reaction_bookkeeping_labels.py")))


def _coverage(request):
    bindings = []
    components = {
        "solvation": "component.solvation.v1",
        "thermal": "component.thermal.v1",
        "solvent_interface": "component.interface.v1",
    }

    def binding(kind, subject, source, component, index=None):
        return dict(
            input_kind=kind,
            subject_ref=subject,
            term_index=index,
            evidence_ref=source,
            review_ref="review.energy.components.v1",
            component_keys=[dict(subject_ref=subject, component_ref=component)],
        )

    for state in request.states:
        bindings.append(
            binding(
                "state_energy", state.state_ref, state.energy_source_ref, "component.electronic.v1"
            )
        )
        bindings.extend(
            binding(
                "state_correction",
                state.state_ref,
                term.evidence_ref,
                components[term.correction_kind],
                index,
            )
            for index, term in enumerate(state.correction_terms)
        )
    bindings.extend(
        binding(
            "edge_correction",
            request.edge_ref,
            term.evidence_ref,
            components[term.correction_kind],
            index,
        )
        for index, term in enumerate(request.correction_terms)
    )
    return dict(method_profile_ref="method.energy.coverage.v1", bindings=bindings)


def _request(**updates):
    request = _v3["_request"]()
    payload = request.model_dump(mode="json")
    payload["correction_accounting"] = _coverage(request)
    payload.update(updates)
    return ElectrochemicalReactionRequest.model_validate(payload)


def test_v4_checks_coverage_without_changing_valid_energy_arithmetic():
    label = derive_electrochemical_reaction_label(_request())
    old = derive_electrochemical_reaction_label(_v3["_request"]())
    assert label.contract_version.endswith(".v4")
    assert label.reaction_free_energy_ev == old.reaction_free_energy_ev == 3.2
    assert label.correction_accounting_result.gate.status == "pass"
    assert label.correction_accounting_result.accounted_input_count == 5
    assert "review.energy.components.v1" in label.evidence_refs
    assert label.as_dataset_row()[
        "correction_accounting_result"
    ] == label.correction_accounting_result.model_dump(mode="json")
    assert ElectrochemicalReactionLabel.model_validate_json(label.model_dump_json()) == label
    assert (
        derive_electrochemical_reaction_label(
            ElectrochemicalReactionRequest.model_validate_json(_request().model_dump_json())
        )
        == label
    )


@pytest.mark.parametrize("include_binding", [False, True])
def test_exact_duplicate_correction_is_never_silently_added_or_dropped(include_binding):
    payload = _request().model_dump(mode="json")
    product = payload["states"][1]
    product["correction_terms"].append(copy.deepcopy(product["correction_terms"][0]))
    if include_binding:
        binding = copy.deepcopy(payload["correction_accounting"]["bindings"][3])
        binding["term_index"] = 1
        payload["correction_accounting"]["bindings"].append(binding)
    with pytest.raises(ValueError, match=r"counted_more_than_once|bind exactly"):
        derive_electrochemical_reaction_label(
            ElectrochemicalReactionRequest.model_validate(payload)
        )


@pytest.mark.parametrize(
    "change,message",
    [
        ("included_in_total", "counted_more_than_once"),
        ("edge_overlaps_state", "counted_more_than_once"),
        ("source", "source differs"),
        ("slot", "bind exactly"),
        ("physical_subject", "invalid physical subject"),
        ("omit", "bind exactly"),
    ],
)
def test_coverage_rejects_overlap_or_binding_drift(change, message):
    spec = _request().correction_accounting.model_dump(mode="json")
    bindings = spec["bindings"]
    if change == "included_in_total":
        bindings[2]["component_keys"].extend(copy.deepcopy(bindings[3]["component_keys"]))
    if change == "edge_overlaps_state":
        bindings[4]["component_keys"] = copy.deepcopy(bindings[3]["component_keys"])
    if change == "source":
        bindings[3]["evidence_ref"] = "other"
    if change == "slot":
        bindings[3]["term_index"] = 1
    if change == "physical_subject":
        bindings[3]["component_keys"][0]["subject_ref"] = "state.reactant"
    if change == "omit":
        bindings.pop()
    with pytest.raises(ValueError, match=message):
        derive_electrochemical_reaction_label(_request(correction_accounting=spec))


@pytest.mark.parametrize(
    "component",
    [BASELINE_RESERVOIR_COMPONENT, ELECTRON_CONDITION_COMPONENT, PROTON_CONDITION_COMPONENT],
)
def test_automatic_reservoir_physics_cannot_also_be_manual_even_when_shift_is_zero(component):
    spec = _request().correction_accounting.model_dump(mode="json")
    spec["bindings"][1]["component_keys"][0]["component_ref"] = component
    with pytest.raises(ValueError, match="automatic energy component"):
        derive_electrochemical_reaction_label(_request(correction_accounting=spec))


def test_same_source_and_kind_on_distinct_states_need_not_be_duplicates():
    payload = _request().model_dump(mode="json")
    payload["states"][1]["correction_terms"][0] = copy.deepcopy(
        payload["states"][0]["correction_terms"][0]
    )
    payload["correction_accounting"]["bindings"][3]["evidence_ref"] = "solv.r"
    payload["correction_accounting"]["bindings"][3]["component_keys"][0]["component_ref"] = (
        "component.solvation.v1"
    )
    assert (
        derive_electrochemical_reaction_label(
            ElectrochemicalReactionRequest.model_validate(payload)
        ).correction_accounting_result.gate.status
        == "pass"
    )


def test_v4_requires_explicit_baseline_bookkeeping():
    with pytest.raises(ValueError, match="requires explicit reaction bookkeeping"):
        derive_electrochemical_reaction_label(_request(reaction_bookkeeping=None))


def test_coverage_review_participates_in_hash_and_older_versions_omit_new_fields():
    label = derive_electrochemical_reaction_label(_request())
    spec = _request().correction_accounting.model_dump(mode="json")
    spec["bindings"][0]["review_ref"] = "review.new"
    other = derive_electrochemical_reaction_label(_request(correction_accounting=spec))
    assert other.reaction_free_energy_ev == label.reaction_free_energy_ev
    assert other.input_sha256 != label.input_sha256
    old = derive_electrochemical_reaction_label(_v3["_request"]())
    assert "correction_accounting" not in old.derivation_inputs
    assert "correction_accounting_result" not in old.model_dump()
