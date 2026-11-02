"""v5 preserves nominal energy while carrying reviewed first-order uncertainty."""

import copy
import runpy
from pathlib import Path

import pytest
from chem_compute_core.electrochemical_uncertainty import electrochemical_uncertainty_inputs
from chem_compute_core.electrochemistry import (
    ElectrochemicalReservoirConvention,
    electrochemical_reservoir_corrections,
)
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionLabel,
    ElectrochemicalReactionRequest,
    derive_electrochemical_reaction_label,
)

_v4 = runpy.run_path(str(Path(__file__).with_name("test_energy_correction_labels.py")))


def _uncertainty(payload):
    bindings = []
    for item in electrochemical_uncertainty_inputs(payload):
        loading = {}
        if item.key.quantity_kind == "state_energy":
            loading = {"dft.common": 0.2}
        if item.key.quantity_kind == "reservoir_energy":
            loading = {"reservoir.noise": 0.1}
        bindings.append(
            dict(
                key=item.key.model_dump(mode="json"),
                unit=item.unit,
                evidence_ref=item.evidence_ref,
                review_ref="review.uncertainty.inputs",
                status="estimated" if loading else "exact",
                source_loadings=loading,
            )
        )
    refs = sorted({ref for binding in bindings for ref in binding["source_loadings"]})
    return dict(
        method_profile_ref="method.linear-uncertainty.v1",
        basis_assumption="uncorrelated_unit_variance_sources",
        sources=[
            dict(source_ref=ref, evidence_ref="estimate." + ref, review_ref="review.basis")
            for ref in refs
        ],
        bindings=bindings,
    )


def _request(**updates):
    payload = _v4["_request"]().model_dump(mode="json")
    payload.update(updates)
    payload.update(
        potential_evidence_ref="potential.target.synthetic",
        potential_reference_evidence_ref="potential.reference.synthetic",
        ph_evidence_ref="ph.target.synthetic",
        ph_reference_evidence_ref="ph.reference.synthetic",
        temperature_evidence_ref="temperature.synthetic",
    )
    payload["uncertainty"] = _uncertainty(payload)
    return ElectrochemicalReactionRequest.model_validate(payload)


def test_v5_cancels_shared_energy_bias_and_propagates_reservoir_coefficient():
    label = derive_electrochemical_reaction_label(_request())
    old = derive_electrochemical_reaction_label(_v4["_request"]())
    assert label.contract_version.endswith(".v5")
    assert label.reaction_free_energy_ev == old.reaction_free_energy_ev == 3.2
    assert label.uncertainty_result.standard_uncertainty == pytest.approx(0.2)
    assert label.uncertainty_result.source_responses == pytest.approx(
        {"dft.common": 0, "reservoir.noise": -0.2}
    )
    assert label.uncertainty_result.accounted_input_count == 11
    assert "review.basis" in label.evidence_refs
    assert ElectrochemicalReactionLabel.model_validate_json(label.model_dump_json()) == label
    assert (
        derive_electrochemical_reaction_label(
            ElectrochemicalReactionRequest.model_validate_json(_request().model_dump_json())
        )
        == label
    )
    assert "uncertainty" not in old.derivation_inputs
    assert "uncertainty_result" not in old.model_dump()


def test_unknown_remains_inspectable_with_no_numeric_total():
    payload = _request().model_dump(mode="json")
    payload["uncertainty"]["bindings"][-1]["status"] = "unknown"
    label = derive_electrochemical_reaction_label(
        ElectrochemicalReactionRequest.model_validate(payload)
    )
    assert label.uncertainty_result.gate.status == "blocked"
    assert label.uncertainty_result.standard_uncertainty is None
    assert label.uncertainty_result.variance is None
    assert label.reaction_free_energy_ev == 3.2


def test_v5_requires_previous_coverage_and_review_changes_are_hashed():
    request = _request()
    with pytest.raises(ValueError, match="requires explicit correction accounting"):
        derive_electrochemical_reaction_label(
            request.model_copy(update={"correction_accounting": None})
        )
    original = derive_electrochemical_reaction_label(request)
    payload = request.model_dump(mode="json")
    payload["uncertainty"]["bindings"][0]["review_ref"] = "review.new"
    changed = derive_electrochemical_reaction_label(
        ElectrochemicalReactionRequest.model_validate(payload)
    )
    assert changed.input_sha256 != original.input_sha256
    assert (
        changed.uncertainty_result.standard_uncertainty
        == original.uncertainty_result.standard_uncertainty
    )


@pytest.mark.parametrize(
    "target,baseline", [("SHE", "SHE"), ("SHE", "RHE"), ("RHE", "SHE"), ("RHE", "RHE")]
)
@pytest.mark.parametrize("ne,nh", [(2.0, 0.0), (1.0, 1.0), (0.0, 2.0)])
def test_condition_jacobian_matches_independent_central_differences(target, baseline, ne, nh):
    payload = _v4["_request"]().model_dump(mode="json")
    payload.update(
        electrons_consumed=ne,
        protons_consumed=nh,
        temperature_k=320.0,
        potential_v=-0.7,
        potential_reference_v=0.3,
        ph=8.0,
        ph_reference=2.0,
    )
    payload["reservoir_convention"] = dict(
        potential_scale=target, potential_reference_scale=baseline
    )
    payload.update(
        potential_evidence_ref="potential.target.synthetic",
        potential_reference_evidence_ref="potential.reference.synthetic",
        ph_evidence_ref="ph.target.synthetic",
        ph_reference_evidence_ref="ph.reference.synthetic",
        temperature_evidence_ref="temperature.synthetic",
    )
    actual = {
        item.key.quantity_kind: item.sensitivity
        for item in electrochemical_uncertainty_inputs(payload)
    }

    def energy(data):
        return sum(
            electrochemical_reservoir_corrections(
                convention=ElectrochemicalReservoirConvention.model_validate(
                    data["reservoir_convention"]
                ),
                **{
                    name: data[name]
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
        )

    for field in ("potential_v", "potential_reference_v", "ph", "ph_reference", "temperature_k"):
        step = 1e-3 if field == "temperature_k" else 1e-4
        high, low = copy.deepcopy(payload), copy.deepcopy(payload)
        high[field] += step
        low[field] -= step
        numerical = (energy(high) - energy(low)) / (2 * step)
        assert actual[field] == pytest.approx(numerical, abs=2e-10)
    if target == baseline == "RHE" and ne == nh:
        assert actual["ph"] == actual["ph_reference"] == actual["temperature_k"] == 0.0
