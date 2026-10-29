from __future__ import annotations

import pytest
from chem_compute_vasp.modeling import (
    ElectrochemicalCorrection,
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
    assert label.potential_correction_ev == pytest.approx(-0.6)
    assert label.ph_correction_ev == pytest.approx(
        8.617333262145e-5 * 298.15 * 2.302585092994046 * 6.0
    )
    assert label.reaction_free_energy_ev == pytest.approx(
        2.0 + 0.1 + 0.3 - 0.6 + label.ph_correction_ev
    )
    assert label.contract_version == "chem_compute_vasp.electrochemical_reaction_label.v1"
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
