"""Physical coverage detects duplicates across correction layers."""

import pytest
from chem_compute_core.energy_corrections import (
    EnergyContributionInput,
    EnergyCorrectionAccountingSpec,
    evaluate_energy_correction_accounting,
)


def _input(kind, subject, index=None, evidence="source.1"):
    return EnergyContributionInput(
        input_kind=kind, subject_ref=subject, term_index=index, evidence_ref=evidence
    )


def _binding(item, component, *, subject=None):
    return {
        **item.model_dump(mode="json"),
        "review_ref": "review.components.1",
        "component_keys": [
            {"subject_ref": subject or item.subject_ref, "component_ref": component}
        ],
    }


def _spec(bindings):
    return EnergyCorrectionAccountingSpec(
        method_profile_ref="method.energy.coverage.v1", bindings=bindings
    )


def test_state_correction_cannot_repeat_a_component_already_in_total_energy():
    total = _input("state_energy", "state.1")
    correction = _input("state_correction", "state.1", 0)
    result = evaluate_energy_correction_accounting(
        _spec([_binding(total, "component.zpe.v1"), _binding(correction, "component.zpe.v1")]),
        inputs=(total, correction),
        reaction_ref="edge.1",
    )
    assert result.gate.status == "fail"
    assert "energy_component_counted_more_than_once" in result.gate.blockers


def test_reaction_correction_cannot_repeat_a_state_correction():
    state = _input("state_correction", "state.1", 0)
    edge = _input("edge_correction", "edge.1", 0)
    result = evaluate_energy_correction_accounting(
        _spec(
            [
                _binding(state, "component.solvation.v1"),
                _binding(edge, "component.solvation.v1", subject="state.1"),
            ]
        ),
        inputs=(state, edge),
        reaction_ref="edge.1",
    )
    assert result.gate.status == "fail"


def test_same_physical_component_on_distinct_states_is_allowed():
    first = _input("state_energy", "state.1")
    second = _input("state_energy", "state.2")
    result = evaluate_energy_correction_accounting(
        _spec(
            [
                _binding(first, "component.electronic.v1"),
                _binding(second, "component.electronic.v1"),
            ]
        ),
        inputs=(first, second),
        reaction_ref="edge.1",
    )
    assert result.gate.status == "pass"


@pytest.mark.parametrize("index", [-1, True, 0.5, "0"])
def test_correction_indices_must_be_explicit_nonnegative_integers(index):
    with pytest.raises(ValueError):
        _input("state_correction", "state.1", index)


@pytest.mark.parametrize(
    "kind,index", [("state_energy", 0), ("state_correction", None), ("edge_correction", None)]
)
def test_only_corrections_have_indices(kind, index):
    with pytest.raises(ValueError, match="term_index"):
        _input(kind, "state.1", index)


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "extra",
        "duplicate_input",
        "duplicate_binding",
        "source",
        "edge_ref",
        "unknown_subject",
    ],
)
def test_input_slots_sources_and_physical_subjects_are_exact(failure):
    first = _input("state_energy", "state.1")
    inputs = (first,)
    binding = _binding(first, "component.electronic.v1")
    bindings = [binding]
    if failure == "missing":
        inputs += (_input("state_energy", "state.2"),)
    if failure == "extra":
        bindings.append(_binding(_input("state_energy", "state.2"), "component.electronic.v1"))
    if failure == "duplicate_input":
        inputs += (first,)
    if failure == "duplicate_binding":
        bindings *= 2
    if failure == "source":
        binding["evidence_ref"] = "other"
    if failure == "edge_ref":
        edge = _input("edge_correction", "other.edge", 0)
        inputs += (edge,)
        bindings.append(_binding(edge, "component.edge.v1", subject="edge.1"))
    if failure == "unknown_subject":
        binding["component_keys"][0]["subject_ref"] = "state.unknown"
    with pytest.raises(ValueError):
        evaluate_energy_correction_accounting(_spec(bindings), inputs=inputs, reaction_ref="edge.1")


def test_duplicate_key_within_one_claim_and_unknown_fields_are_rejected():
    item = _input("state_energy", "state.1")
    binding = _binding(item, "component.electronic.v1")
    binding["component_keys"] *= 2
    with pytest.raises(ValueError, match="repeat a component"):
        _spec([binding])
    with pytest.raises(ValueError, match="Extra inputs"):
        _spec([{**_binding(item, "component.electronic.v1"), "ignore_duplicate": True}])


def test_copied_or_mutated_spec_is_revalidated_at_public_boundary():
    item = _input("state_energy", "state.1")
    spec = _spec([_binding(item, "component.electronic.v1")])
    spec = spec.model_copy(
        update={"bindings": (spec.bindings[0].model_copy(update={"review_ref": ""}),)}
    )
    with pytest.raises(ValueError):
        evaluate_energy_correction_accounting(spec, inputs=(item,), reaction_ref="edge.1")


def test_atomic_components_of_aggregate_correction_must_not_overlap():
    item = _input("state_correction", "state.1", 0)
    other = _input("state_correction", "state.1", 1)
    aggregate = _binding(item, "component.zpe.v1")
    aggregate["component_keys"].append(
        dict(subject_ref="state.1", component_ref="component.entropy.v1")
    )
    result = evaluate_energy_correction_accounting(
        _spec([aggregate, _binding(other, "component.entropy.v1")]),
        inputs=(item, other),
        reaction_ref="edge.1",
    )
    assert [key.component_ref for key in result.conflicting_component_keys] == [
        "component.entropy.v1"
    ]


def test_distinct_contributions_in_one_state_preserve_order_independent_result():
    energy = _input("state_energy", "state.1")
    correction = _input("state_correction", "state.1", 0, "source.2")
    bindings = [
        _binding(energy, "component.electronic.v1"),
        _binding(correction, "component.zpe.v1"),
    ]
    first = evaluate_energy_correction_accounting(
        _spec(bindings), inputs=(energy, correction), reaction_ref="edge.1"
    )
    second = evaluate_energy_correction_accounting(
        _spec(bindings[::-1]), inputs=(correction, energy), reaction_ref="edge.1"
    )
    assert first == second
    assert first.gate.status == "pass"


def test_opaque_source_refs_are_not_silently_trimmed_or_aliased():
    item = _input("state_energy", "state.1")
    binding = _binding(item, "component.electronic.v1")
    binding["evidence_ref"] = " " + item.evidence_ref
    with pytest.raises(ValueError, match="source differs"):
        evaluate_energy_correction_accounting(
            _spec([binding]), inputs=(item,), reaction_ref="edge.1"
        )
    binding["review_ref"] = "   "
    with pytest.raises(ValueError, match="cannot be blank"):
        _spec([binding])
