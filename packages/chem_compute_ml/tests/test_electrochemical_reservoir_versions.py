"""Versioned condition shifts must survive CSV freezing and reject reinterpretation."""

import hashlib
import json
import math
import runpy
from pathlib import Path

import pytest
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionLabel,
    ElectrochemicalReactionRequest,
    derive_electrochemical_reaction_label,
)

from chem_compute_ml import (
    ElectrochemicalDatasetPolicy,
    append_electrochemical_labels,
    freeze_dataset_snapshot,
)

_fixtures = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_dataset.py")))
_label_sha256, _request, _row = (_fixtures[name] for name in ("_label_sha256", "_request", "_row"))


def _rehash(row):
    row["input_sha256"] = hashlib.sha256(
        json.dumps(
            row["derivation_inputs"],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()
    row["label_sha256"] = _label_sha256(row)
    return row


@pytest.mark.parametrize(
    "scale,reference_scale", [("SHE", "SHE"), ("SHE", "RHE"), ("RHE", "SHE"), ("RHE", "RHE")]
)
@pytest.mark.parametrize("protons,electrons", [(1, 1), (2, 1), (0, 2), (1, 0), (0, 0)])
def test_v2_nonzero_conditions_replay_at_dataset_boundary(
    tmp_path, scale, reference_scale, protons, electrons
):
    convention = dict(potential_scale=scale, potential_reference_scale=reference_scale)
    request = ElectrochemicalReactionRequest.model_validate(
        {
            **_row()["derivation_inputs"],
            "reservoir_convention": convention,
            "protons_consumed": protons,
            "electrons_consumed": electrons,
            "potential_v": -0.6,
            "potential_reference_v": 0.2,
            "ph": 7.0,
            "ph_reference": 2.0,
        }
    )
    label = derive_electrochemical_reaction_label(request)
    k = 8.617333262145e-5 * 298.15 * math.log(10)
    expected = (
        2.0
        + electrons
        * (-0.8 - (7 * k if scale == "RHE" else 0) + (2 * k if reference_scale == "RHE" else 0))
        + protons * k * 5
    )
    assert label.reaction_free_energy_ev == pytest.approx(expected)
    row = {**label.as_dataset_row(), "split": "train"}
    freeze_request = _request(tmp_path, [row])
    freeze_request = freeze_request.model_copy(
        update={
            "electrochemical_policy": freeze_request.electrochemical_policy.model_copy(
                update={"reservoir_convention": request.reservoir_convention}
            )
        }
    )
    snapshot = freeze_dataset_snapshot(freeze_request)
    assert snapshot.label_provenance[0].input_sha256 == label.input_sha256


@pytest.mark.parametrize("mutation", ["scale", "missing", "version", "downgrade", "target"])
def test_rehashed_v2_changes_cannot_reinterpret_or_replace_target(tmp_path, mutation):
    row = _row()
    if mutation == "scale":
        row["derivation_inputs"]["reservoir_convention"]["potential_scale"] = "SHE"
    elif mutation == "missing":
        row["derivation_inputs"].pop("reservoir_convention")
    elif mutation == "version":
        row["derivation_inputs"]["reservoir_convention"]["version"] = "unknown.v3"
    elif mutation == "downgrade":
        row["dataset_row_contract_version"] = "chem_compute_vasp.electrochemical_dataset_row.v1"
    else:
        row["reaction_free_energy_ev"] += 0.6
    _rehash(row)
    with pytest.raises(
        ValueError, match=r"reservoir_convention|legacy replay|differs from derivation"
    ):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def _legacy():
    path = (
        Path(__file__).parents[2] / "chem_compute_vasp/tests/fixtures/electrochemical_label_v1.json"
    )
    label = ElectrochemicalReactionLabel.model_validate_json(path.read_text())
    return label, {**label.as_dataset_row(), "split": "train"}


def test_fixed_legacy_row_requires_explicit_policy_and_keeps_hash(tmp_path):
    label, row = _legacy()
    request = _request(tmp_path, [row])
    with pytest.raises(ValueError, match="explicit legacy replay"):
        freeze_dataset_snapshot(request)
    request = request.model_copy(
        update={
            "source_refs": tuple(s["energy_source_ref"] for s in label.derivation_inputs["states"]),
            "electrochemical_policy": ElectrochemicalDatasetPolicy(
                method_profile_ref=label.method_profile_ref,
                reference_state_refs=label.reference_state_refs,
                potential_reference_ref=label.potential_reference_ref,
                ph_reference_ref=label.ph_reference_ref,
                allow_legacy_v1_replay=True,
            ),
        }
    )
    snapshot = freeze_dataset_snapshot(request)
    assert snapshot.label_provenance[0].input_sha256 == label.input_sha256
    assert row["label_sha256"] == label.as_dataset_row()["label_sha256"]
    assert request.source_path == str(tmp_path / "labels.csv")


def test_mixed_version_append_is_rejected_before_new_file(tmp_path):
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    _, legacy = _legacy()
    target = tmp_path / "mixed.csv"
    with pytest.raises(ValueError, match="explicit legacy replay"):
        append_electrochemical_labels(
            base,
            new_rows=(legacy,),
            dataset_id="mixed",
            destination=target,
            source_refs=("artifact.state.reactant", "artifact.state.product"),
        )
    assert not target.exists()


def test_v2_convention_and_legacy_policy_cannot_mix(tmp_path):
    with pytest.raises(ValueError, match="legacy v1 replay cannot"):
        ElectrochemicalDatasetPolicy.model_validate(
            {
                **_request(tmp_path, [_row()]).electrochemical_policy.model_dump(),
                "allow_legacy_v1_replay": True,
            }
        )


@pytest.mark.parametrize("mutation", ["reservoir", "target"])
def test_legacy_opt_in_does_not_allow_rehashed_reinterpretation(tmp_path, mutation):
    label, row = _legacy()
    if mutation == "reservoir":
        row["derivation_inputs"]["reservoir_convention"] = None
    else:
        row["reaction_free_energy_ev"] += 0.6
    _rehash(row)
    request = _request(tmp_path, [row]).model_copy(
        update={
            "source_refs": tuple(s["energy_source_ref"] for s in label.derivation_inputs["states"]),
            "electrochemical_policy": ElectrochemicalDatasetPolicy(
                method_profile_ref=label.method_profile_ref,
                reference_state_refs=label.reference_state_refs,
                potential_reference_ref=label.potential_reference_ref,
                ph_reference_ref=label.ph_reference_ref,
                allow_legacy_v1_replay=True,
            ),
        }
    )
    with pytest.raises(
        ValueError, match=r"cannot contain reservoir_convention|differs from derivation"
    ):
        freeze_dataset_snapshot(request)
