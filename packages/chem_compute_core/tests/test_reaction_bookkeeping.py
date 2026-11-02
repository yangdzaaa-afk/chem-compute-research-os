"""Explicit reaction accounting must preserve the caller's states and coefficients."""

import pytest
from chem_compute_core.reaction_bookkeeping import (
    ReactionBookkeepingSpec,
    evaluate_reaction_bookkeeping,
)


def _species(ref, elements, charge=0.0):
    return dict(
        species_ref=ref,
        element_counts=elements,
        charge_e=charge,
        identity_ref=f"structure.{ref}",
        composition_source_ref=f"review.{ref}",
    )


def _spec(**updates):
    values = dict(
        method_profile_ref="method.reaction.bookkeeping.v1",
        balance_tolerance=1e-12,
        state_species=[
            _species("hydrogen", {"H": 2}),
            _species("oxygen", {"O": 2}),
            _species("water", {"H": 2, "O": 1}),
        ],
    )
    values.update(updates)
    return ReactionBookkeepingSpec.model_validate(values)


def _evaluate(spec, stoichiometry):
    return evaluate_reaction_bookkeeping(spec, stoichiometry=stoichiometry)


def test_neutral_chemical_reaction_is_checked_without_auto_balancing():
    spec = _spec()
    balanced = _evaluate(spec, {"hydrogen": -2.0, "oxygen": -1.0, "water": 2.0})
    assert balanced.gate.status == "pass"
    assert balanced.charge_residual_e == 0
    assert balanced.baseline_reservoir_energy_ev == 0
    assert _evaluate(spec, {"hydrogen": -1.0, "oxygen": -1.0, "water": 1.0}).gate.status == "fail"


def test_balanced_elements_do_not_substitute_for_charge_conservation():
    spec = _spec(state_species=[_species("cu_ion", {"Cu": 1}, 2), _species("cu", {"Cu": 1})])
    result = _evaluate(spec, {"cu_ion": -1.0, "cu": 1.0})
    assert all(value == 0 for value in result.element_residuals.values())
    assert result.charge_residual_e == -2
    assert "reaction_charge_imbalance" in result.gate.blockers


def test_baseline_electron_reference_is_subtracted_per_reaction():
    spec = _spec(
        state_species=[_species("cu_ion", {"Cu": 1}, 2), _species("cu", {"Cu": 1})],
        reservoirs=[
            dict(
                species=_species("electron", {}, -1),
                coefficient=-2.0,
                chemical_potential_ev=-0.4,
                chemical_potential_source_ref="energy.electron",
                reference_state_ref="reference.electron.v1",
                role="electron",
            )
        ],
    )
    result = _evaluate(spec, {"cu_ion": -1.0, "cu": 1.0})
    assert result.gate.status == "pass"
    assert result.baseline_reservoir_energy_ev == pytest.approx(0.8)


def test_fractional_coefficients_and_distinct_same_composition_states():
    result = _evaluate(_spec(), {"hydrogen": -1.0, "oxygen": -0.5, "water": 1.0})
    assert result.gate.status == "pass"
    spec = _spec(state_species=[_species("diamond", {"C": 1}), _species("graphite", {"C": 1})])
    assert _evaluate(spec, {"diamond": -1, "graphite": 1}).gate.status == "pass"
    with pytest.raises(ValueError, match="exactly"):
        _evaluate(spec, {"diamond": -1, "missing": 1})


@pytest.mark.parametrize(
    "elements", [{"Xx": 1}, {"H2": 1}, {"H": 0}, {"C": -1}, {"O": float("nan")}]
)
def test_invalid_element_declarations_are_rejected(elements):
    with pytest.raises(ValueError):
        _spec(state_species=[_species("invalid", elements)])


@pytest.mark.parametrize("tolerance", [0, -1, 1e-3, float("nan"), float("inf")])
def test_tolerance_cannot_disable_conservation(tolerance):
    with pytest.raises(ValueError):
        _spec(balance_tolerance=tolerance)


@pytest.mark.parametrize("coefficient", [0, float("nan"), float("inf"), True])
def test_invalid_reaction_coefficients_are_rejected(coefficient):
    with pytest.raises(ValueError, match="finite non-zero"):
        _evaluate(_spec(), {"hydrogen": coefficient, "oxygen": -1, "water": 2})


def test_duplicate_state_or_reservoir_references_are_rejected():
    with pytest.raises(ValueError, match="unique"):
        _spec(state_species=[_species("same", {"Fe": 1}), _species("same", {"Fe": 1})])
    term = dict(
        species=_species("electron", {}, -1),
        coefficient=-1,
        chemical_potential_ev=0,
        chemical_potential_source_ref="mu.e",
        reference_state_ref="ref.e",
        role="electron",
    )
    with pytest.raises(ValueError, match="unique"):
        _spec(reservoirs=[term, term])
    other = {**term, "species": _species("other.electron", {}, -1)}
    with pytest.raises(ValueError, match="one explicit"):
        _spec(reservoirs=[term, other])


@pytest.mark.parametrize(
    "role,elements,charge",
    [
        ("electron", {"H": 1}, -1),
        ("electron", {}, 0),
        ("proton", {"H": 2}, 1),
        ("proton", {"H": 1}, 0),
        ("fixed", {}, -1),
        ("fixed", {"H": 1}, 1),
    ],
)
def test_physical_reservoir_roles_cannot_be_mislabeled(role, elements, charge):
    with pytest.raises(ValueError):
        _spec(
            reservoirs=[
                dict(
                    species=_species("particle", elements, charge),
                    coefficient=-1,
                    chemical_potential_ev=0,
                    chemical_potential_source_ref="mu",
                    reference_state_ref="ref",
                    role=role,
                )
            ]
        )


def test_fixed_molecular_reservoir_energy_and_balance_are_both_used():
    spec = _spec(
        state_species=[_species("surface", {"Ni": 1}), _species("adsorbed", {"Ni": 1, "O": 1})],
        reservoirs=[
            dict(
                species=_species("oxygen", {"O": 2}),
                coefficient=-0.5,
                chemical_potential_ev=-5,
                chemical_potential_source_ref="mu.oxygen",
                reference_state_ref="ref.oxygen",
                role="fixed",
            )
        ],
    )
    result = _evaluate(spec, {"surface": -1, "adsorbed": 1})
    assert result.gate.status == "pass"
    assert result.baseline_reservoir_energy_ev == 2.5
    assert "mu.oxygen" in result.gate.evidence_refs


def test_revalidation_catches_mutated_nested_composition_and_overflow():
    spec = _spec()
    spec.state_species[0].element_counts["invalid"] = 1
    with pytest.raises(ValueError):
        _evaluate(spec, {"hydrogen": -2, "oxygen": -1, "water": 2})
    with pytest.raises(ValueError, match="finite"):
        _evaluate(_spec(), {"hydrogen": -1e308, "oxygen": -1e308, "water": 1e308})


def test_declared_tolerance_applies_to_raw_residual_without_rounding():
    spec = _spec()
    result = _evaluate(spec, {"hydrogen": -2, "oxygen": -1, "water": 2 + 1e-13})
    assert result.gate.status == "pass"
    assert result.element_residuals["H"] != 0
    assert _evaluate(spec, {"hydrogen": -2, "oxygen": -1, "water": 2 + 1e-10}).gate.status == "fail"


def test_missing_optional_structure_dependency_fails_without_installing(monkeypatch):
    import builtins

    original = builtins.__import__

    def without_pymatgen(name, *args, **kwargs):
        if name == "pymatgen.core":
            raise ImportError("synthetic missing extra")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_pymatgen)
    with pytest.raises(ValueError, match="existing pymatgen structure extra"):
        _spec()
