from __future__ import annotations

from pathlib import Path

import pytest
from chem_compute_vasp.modeling import (
    ElectrochemicalCorrection,
    ElectrochemicalReactionLabel,
    ElectrochemicalReactionRequest,
    QualifiedEnergyState,
    derive_electrochemical_reaction_label,
)


def _state(
    ref: str,
    energy: float,
    *,
    method: str = "method.vasp.surface_adsorption.v1",
    references: tuple[str, ...] = ("ref.che.1",),
    convergence_status: str = "pass",
    corrections: tuple[ElectrochemicalCorrection, ...] = (),
) -> QualifiedEnergyState:
    return QualifiedEnergyState(
        state_ref=ref,
        total_energy_ev=energy,
        structure_identity_ref=f"structure.{ref}",
        energy_source_ref=f"artifact.{ref}",
        method_profile_ref=method,
        convergence_gate_ref=f"gate.convergence.{ref}",
        convergence_gate_status=convergence_status,
        structure_identity_gate_ref=f"gate.structure.{ref}",
        structure_identity_gate_status="pass",
        reference_state_refs=references,
        correction_terms=corrections,
    )


def _request(**updates: object) -> ElectrochemicalReactionRequest:
    payload: dict[str, object] = {
        "request_id": "electrochem-1",
        "edge_ref": "edge.surface-reduction-1",
        "stoichiometry": {"state.reactant": -1.0, "state.product": 1.0},
        "states": (
            _state(
                "state.reactant",
                -10.0,
                corrections=(
                    ElectrochemicalCorrection(
                        correction_kind="solvation", energy_ev=0.1, evidence_ref="solv.r"
                    ),
                ),
            ),
            _state(
                "state.product",
                -8.0,
                corrections=(
                    ElectrochemicalCorrection(
                        correction_kind="thermal", energy_ev=0.2, evidence_ref="therm.p"
                    ),
                ),
            ),
        ),
        "method_profile_ref": "method.vasp.surface_adsorption.v1",
        "reference_state_refs": ("ref.che.1",),
        "protons_consumed": 1.0,
        "electrons_consumed": 2.0,
        "potential_v": 0.5,
        "potential_reference_v": 0.2,
        "potential_reference_ref": "potential.rhe.1",
        "ph": 7.0,
        "ph_reference": 1.0,
        "ph_reference_ref": "ph.standard.1",
        "reservoir_convention": {"potential_scale": "RHE", "potential_reference_scale": "RHE"},
        "temperature_k": 298.15,
        "correction_terms": (
            ElectrochemicalCorrection(
                correction_kind="solvent_interface", energy_ev=0.3, evidence_ref="edge.corr"
            ),
        ),
    }
    payload.update(updates)
    return ElectrochemicalReactionRequest(**payload)


def test_reaction_edge_label_combines_energy_corrections_and_che_terms() -> None:
    label = derive_electrochemical_reaction_label(_request())

    assert label.state_energy_sum_ev == pytest.approx(2.0)
    assert label.state_correction_ev == pytest.approx(0.1)
    assert label.edge_correction_ev == pytest.approx(0.3)
    nernst = 8.617333262145e-5 * 298.15 * 2.302585092994046
    assert label.potential_correction_ev == pytest.approx(0.6 - 2 * nernst * 6)
    assert label.ph_correction_ev == pytest.approx(
        8.617333262145e-5 * 298.15 * 2.302585092994046 * 6.0
    )
    assert label.reaction_free_energy_ev == pytest.approx(2.0 + 0.1 + 0.3 + 0.6 - nernst * 6)
    assert label.contract_version == "chem_compute_vasp.electrochemical_reaction_label.v2"
    assert label.qualification_ceiling == "engineering_validation"
    assert "not_a_scientific_claim" in " ".join(label.warnings)
    assert label.as_dataset_row()["reaction_edge_ref"] == label.edge_ref
    assert "potential.rhe.1" in label.evidence_refs
    assert "gate.structure.state.product" in label.as_dataset_row()["evidence_refs"]


def test_reaction_edge_label_hash_is_deterministic() -> None:
    first = derive_electrochemical_reaction_label(_request())
    second = derive_electrochemical_reaction_label(_request())

    assert first.input_sha256 == second.input_sha256
    assert len(first.input_sha256) == 64


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"stoichiometry": {"state.reactant": -1.0}}, "at least 2 items"),
        (
            {
                "states": (
                    _state("state.reactant", -10.0),
                    _state("state.product", -8.0, method="method.vasp.other.v1"),
                )
            },
            "declared method profile",
        ),
        (
            {
                "states": (
                    _state("state.reactant", -10.0),
                    _state("state.product", -8.0, convergence_status="blocked"),
                )
            },
            "passing convergence",
        ),
        (
            {
                "states": (
                    _state("state.reactant", -10.0),
                    _state("state.product", -8.0).model_copy(
                        update={"structure_identity_gate_status": "fail"}
                    ),
                )
            },
            "structure identity gates",
        ),
        ({"reference_state_refs": ("ref.other",)}, "do not cover"),
    ],
)
def test_reaction_edge_label_rejects_unbound_or_unqualified_inputs(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _request(**updates)


def test_non_finite_correction_is_rejected() -> None:
    with pytest.raises(ValueError, match="must be finite"):
        ElectrochemicalCorrection(
            correction_kind="solvation", energy_ev=float("nan"), evidence_ref="corr.1"
        )


def test_fixed_pre_v2_label_replays_with_original_target_and_hashes():
    original = ElectrochemicalReactionLabel.model_validate_json(
        (Path(__file__).parent / "fixtures/electrochemical_label_v1.json").read_text()
    )
    request = ElectrochemicalReactionRequest.model_validate(original.derivation_inputs)
    with pytest.raises(ValueError, match="explicit reservoir_convention"):
        derive_electrochemical_reaction_label(request)
    replayed = derive_electrochemical_reaction_label(request, allow_legacy_v1_replay=True)
    assert replayed == original
    assert replayed.as_dataset_row() == original.as_dataset_row()
    assert (
        original.as_dataset_row()["label_sha256"]
        == "cd6a90a3a807eee59744b92ccc4cc506b2d3c80616d144c46819af6bf92c13c9"
    )
    assert (
        replayed.input_sha256 == "5dba7815bdc8d365a9bf48758501a951807b72c27996d69b2bdc103aef180b87"
    )


def test_v2_json_roundtrip_binds_convention_and_changes_legacy_identity():
    request = _request()
    label = derive_electrochemical_reaction_label(request)
    restored = ElectrochemicalReactionRequest.model_validate_json(request.model_dump_json())
    assert derive_electrochemical_reaction_label(restored) == label
    assert label.as_dataset_row()["dataset_row_contract_version"].endswith(".v2")
    legacy = derive_electrochemical_reaction_label(
        request.model_copy(update={"reservoir_convention": None}), allow_legacy_v1_replay=True
    )
    assert legacy.input_sha256 != label.input_sha256
    assert legacy.reaction_free_energy_ev != label.reaction_free_energy_ev
    assert legacy.as_dataset_row()["label_sha256"] != label.as_dataset_row()["label_sha256"]


def test_copied_invalid_reservoir_is_revalidated_before_derivation():
    request = _request()
    invalid = request.reservoir_convention.model_copy(update={"potential_scale": "unknown"})
    with pytest.raises(ValueError):
        derive_electrochemical_reaction_label(
            request.model_copy(update={"reservoir_convention": invalid})
        )


@pytest.mark.parametrize("name", ["protons_consumed", "electrons_consumed"])
def test_non_finite_particle_counts_are_rejected(name):
    with pytest.raises(ValueError, match="finite"):
        _request(**{name: float("inf")})
