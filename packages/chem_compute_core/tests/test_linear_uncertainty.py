"""Source responses preserve correlation and never replace unknown with zero."""

import math

import pytest
from chem_compute_core.linear_uncertainty import (
    LinearUncertaintyInput,
    LinearUncertaintySpec,
    evaluate_linear_uncertainty,
)


def _input(subject, sensitivity=1.0):
    return LinearUncertaintyInput(
        key=dict(quantity_kind="energy", subject_ref=subject),
        unit="eV",
        evidence_ref="energy." + subject,
        sensitivity=sensitivity,
    )


def _binding(item, loadings=None, status="estimated"):
    return dict(
        key=item.key.model_dump(),
        unit=item.unit,
        evidence_ref=item.evidence_ref,
        review_ref="review.uncertainty",
        status=status,
        source_loadings=loadings or {},
    )


def _spec(bindings):
    refs = sorted({ref for binding in bindings for ref in binding["source_loadings"]})
    return LinearUncertaintySpec(
        method_profile_ref="method.linear-uncertainty.v1",
        basis_assumption="uncorrelated_unit_variance_sources",
        sources=[
            dict(source_ref=ref, evidence_ref="evidence." + ref, review_ref="review.basis")
            for ref in refs
        ],
        bindings=bindings,
    )


@pytest.mark.parametrize("second,expected", [(0.2, 0.0), (-0.2, 0.4)])
def test_shared_source_is_combined_before_squaring(second, expected):
    inputs = (_input("a", -1.0), _input("b"))
    result = evaluate_linear_uncertainty(
        _spec([_binding(inputs[0], {"shared": 0.2}), _binding(inputs[1], {"shared": second})]),
        inputs=inputs,
        output_unit="eV",
    )
    assert result.standard_uncertainty == pytest.approx(expected)
    assert result.variance == pytest.approx(expected**2)
    assert result.gate.status == "pass"


def test_partial_correlation_uses_shared_and_independent_responses():
    inputs = (_input("a", -2.0), _input("b"))
    result = evaluate_linear_uncertainty(
        _spec(
            [
                _binding(inputs[0], {"shared": 0.1, "a.noise": 0.2}),
                _binding(inputs[1], {"shared": 0.1, "b.noise": 0.3}),
            ]
        ),
        inputs=inputs,
        output_unit="eV",
    )
    assert result.standard_uncertainty == pytest.approx(math.sqrt(0.01 + 0.16 + 0.09))
    assert result.source_responses == pytest.approx(
        {"a.noise": -0.4, "b.noise": 0.3, "shared": -0.1}
    )


@pytest.mark.parametrize("sensitivity", [0.0, 1.0])
def test_unknown_is_not_zero_even_if_sensitivity_is_zero(sensitivity):
    item = _input("a", sensitivity)
    result = evaluate_linear_uncertainty(
        _spec([_binding(item, status="unknown")]), inputs=(item,), output_unit="eV"
    )
    assert result.gate.status == "blocked"
    assert result.standard_uncertainty is None and result.variance is None
    assert result.unknown_quantities == (item.key,)
    exact = evaluate_linear_uncertainty(
        _spec([_binding(item, status="exact")]), inputs=(item,), output_unit="eV"
    )
    assert exact.standard_uncertainty == 0.0
    assert exact.gate.status == "pass"


@pytest.mark.parametrize(
    "change", ["missing", "extra", "duplicate", "source", "unit", "unregistered", "unused"]
)
def test_complete_quantity_and_source_bindings_are_required(change):
    item = _input("a")
    spec = _spec([_binding(item, {"noise": 0.2})]).model_dump(mode="json")
    inputs = (item,)
    if change == "missing":
        inputs += (_input("b"),)
    if change == "extra":
        spec["bindings"].append(_binding(_input("b"), status="exact"))
    if change == "duplicate":
        spec["bindings"] *= 2
    if change == "source":
        spec["bindings"][0]["evidence_ref"] = " energy.a"
    if change == "unit":
        spec["bindings"][0]["unit"] = "J"
    if change == "unregistered":
        spec["sources"] = []
    if change == "unused":
        spec["sources"].append(dict(source_ref="unused", evidence_ref="src", review_ref="review"))
    with pytest.raises(ValueError):
        evaluate_linear_uncertainty(
            LinearUncertaintySpec.model_validate(spec), inputs=inputs, output_unit="eV"
        )


@pytest.mark.parametrize("value", [True, "0.2", float("nan"), float("inf")])
def test_estimates_require_finite_numeric_loadings(value):
    with pytest.raises(ValueError):
        _spec([_binding(_input("a"), {"noise": value})])


@pytest.mark.parametrize(
    "status,loadings",
    [
        ("estimated", {}),
        ("estimated", {"noise": 0.0}),
        ("exact", {"noise": 1.0}),
        ("unknown", {"noise": 1.0}),
    ],
)
def test_statuses_have_unambiguous_semantics(status, loadings):
    with pytest.raises(ValueError):
        _spec([_binding(_input("a"), loadings, status)])


def test_model_copy_and_nonfinite_propagation_cannot_bypass_boundary():
    item = _input("a", 1e308)
    spec = _spec([_binding(item, {"noise": 1e308})])
    with pytest.raises(ValueError, match="remain finite"):
        evaluate_linear_uncertainty(spec, inputs=(item,), output_unit="eV")
    spec = spec.model_copy(update={"basis_assumption": "independence_guessed"})
    with pytest.raises(ValueError):
        evaluate_linear_uncertainty(spec, inputs=(item,), output_unit="eV")


def test_order_does_not_change_result_and_sources_are_reviewed():
    inputs = (_input("a", -1.0), _input("b"))
    bindings = [_binding(item, {"shared": 0.1, "noise": 0.2}) for item in inputs]
    spec = _spec(bindings)
    result = evaluate_linear_uncertainty(spec, inputs=inputs, output_unit="eV")
    reordered = _spec(bindings[::-1])
    assert result == evaluate_linear_uncertainty(reordered, inputs=inputs[::-1], output_unit="eV")
    assert "evidence.shared" in result.gate.evidence_refs
    assert "review.basis" in result.gate.evidence_refs
    assert result.scientifically_calibrated is False
