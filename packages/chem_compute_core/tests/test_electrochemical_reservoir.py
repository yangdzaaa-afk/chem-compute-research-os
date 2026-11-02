"""Reservoir identities and independent slopes, without atomistic calculations."""

import math

import pytest
from chem_compute_core.electrochemistry import (
    ElectrochemicalReservoirConvention,
    electrochemical_reservoir_corrections,
)


def _corrections(scale="SHE", reference_scale=None, **updates):
    values = dict(
        convention=ElectrochemicalReservoirConvention(
            potential_scale=scale, potential_reference_scale=reference_scale or scale
        ),
        electrons_consumed=1.0,
        protons_consumed=1.0,
        potential_v=-0.6,
        potential_reference_v=0.0,
        ph=1.0,
        ph_reference=0.0,
        temperature_k=298.15,
    )
    values.update(updates)
    return electrochemical_reservoir_corrections(**values)


@pytest.mark.parametrize("scale", ["SHE", "RHE"])
@pytest.mark.parametrize("electrons", [0.0, 0.5, 1.0, 2.0, 3.0])
def test_lower_potential_favors_consumed_electrons(scale, electrons):
    base = sum(_corrections(scale, electrons_consumed=electrons, potential_v=0.0))
    lower = sum(_corrections(scale, electrons_consumed=electrons))
    assert lower - base == pytest.approx(-0.6 * electrons)


@pytest.mark.parametrize("temperature", [273.15, 298.15, 350.0])
@pytest.mark.parametrize(
    "protons,electrons", [(1, 1), (2, 2), (1, 2), (2, 1), (0, 1), (1, 0), (0, 0)]
)
def test_ph_slopes_and_no_double_counting(temperature, protons, electrons):
    # The proton reservoir is subtracted from products-minus-reactants.
    k = 8.617333262145e-5 * temperature * math.log(10)
    values = dict(temperature_k=temperature, protons_consumed=protons, electrons_consumed=electrons)
    she = sum(_corrections("SHE", ph=8, **values)) - sum(_corrections("SHE", ph=1, **values))
    rhe = sum(_corrections("RHE", ph=8, **values)) - sum(_corrections("RHE", ph=1, **values))
    assert she == pytest.approx(7 * protons * k)
    assert rhe == pytest.approx(7 * (protons - electrons) * k)


@pytest.mark.parametrize(
    "scale,reference_scale", [("SHE", "SHE"), ("SHE", "RHE"), ("RHE", "SHE"), ("RHE", "RHE")]
)
def test_equivalent_target_and_reference_representations(scale, reference_scale):
    k = 8.617333262145e-5 * 298.15 * math.log(10)
    # Same physical endpoints represented independently on either scale.
    expected = 2 * (-0.6 - 0.2) + 3 * k * (7 - 2)
    result = sum(
        _corrections(
            scale,
            reference_scale,
            electrons_consumed=2,
            protons_consumed=3,
            potential_v=-0.6 + (7 * k if scale == "RHE" else 0),
            potential_reference_v=0.2 + (2 * k if reference_scale == "RHE" else 0),
            ph=7,
            ph_reference=2,
        )
    )
    assert result == pytest.approx(expected)


@pytest.mark.parametrize(
    "name",
    [
        "electrons_consumed",
        "protons_consumed",
        "potential_v",
        "potential_reference_v",
        "ph",
        "ph_reference",
        "temperature_k",
    ],
)
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, None, "invalid"])
def test_non_finite_or_boolean_conditions_are_rejected(name, bad):
    with pytest.raises(ValueError, match="finite numeric"):
        _corrections(**{name: bad})


def test_unknown_scale_and_mutated_convention_are_rejected():
    with pytest.raises(ValueError):
        ElectrochemicalReservoirConvention(
            potential_scale="Ag/AgCl", potential_reference_scale="SHE"
        )
    convention = ElectrochemicalReservoirConvention(
        potential_scale="SHE", potential_reference_scale="SHE"
    )
    with pytest.raises(ValueError):
        _corrections(convention=convention.model_copy(update={"potential_scale": "unknown"}))


@pytest.mark.parametrize(
    "name,bad", [("electrons_consumed", -1), ("protons_consumed", -1), ("temperature_k", 0)]
)
def test_invalid_counts_or_temperature_are_rejected(name, bad):
    with pytest.raises(ValueError, match="non-negative and temperature positive"):
        _corrections(**{name: bad})
