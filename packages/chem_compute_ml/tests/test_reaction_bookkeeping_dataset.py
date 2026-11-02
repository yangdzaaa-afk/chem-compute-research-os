"""v3 accounting is replayed across CSV freeze, restore and append."""

import copy
import hashlib
import json
import runpy
from pathlib import Path

import pytest
from chem_compute_core.reaction_bookkeeping import ReactionBookkeepingPolicy
from chem_compute_vasp.modeling import derive_electrochemical_reaction_label

from chem_compute_ml import (
    DatasetSnapshot,
    append_electrochemical_labels,
    freeze_dataset_snapshot,
    validate_frozen_dataset_snapshot,
)

_base = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_dataset.py")))
_producer = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_reaction_bookkeeping_labels.py")
)


def _row(edge="edge.1"):
    request = _producer["_request"](edge_ref=edge)
    return {**derive_electrochemical_reaction_label(request).as_dataset_row(), "split": "train"}


def _request(tmp_path, rows):
    request = _base["_request"](tmp_path, rows)
    policy = request.electrochemical_policy.model_copy(
        update=dict(
            method_profile_ref="method.vasp.surface_adsorption.v1",
            reference_state_refs=("ref.che.1",),
            potential_reference_ref="potential.rhe.1",
            ph_reference_ref="ph.standard.1",
            reaction_bookkeeping_policy=ReactionBookkeepingPolicy(
                method_profile_ref="method.reaction.bookkeeping.v1", balance_tolerance=1e-12
            ),
        )
    )
    return request.model_copy(
        update=dict(
            electrochemical_policy=policy,
            source_refs=("artifact.state.reactant", "artifact.state.product", "energy.electron"),
        )
    )


def _hash(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def _rehash(row):
    row["input_sha256"] = _hash(row["derivation_inputs"])
    row["label_sha256"] = _hash(
        {key: value for key, value in row.items() if key not in ("split", "label_sha256")}
    )


def test_v3_csv_freeze_and_restoration_keep_reservoir_provenance(tmp_path):
    row = _row()
    request = _request(tmp_path, [row])
    snapshot = freeze_dataset_snapshot(request)
    assert "energy.electron" in snapshot.label_provenance[0].energy_source_refs
    assert "review.electron" in snapshot.label_provenance[0].evidence_refs
    restored = DatasetSnapshot.model_validate_json(snapshot.model_dump_json())
    assert validate_frozen_dataset_snapshot(restored) == snapshot


@pytest.mark.parametrize(
    "change,message",
    [
        ("target", "reaction_free_energy_ev"),
        ("baseline_result", "baseline reservoir energy"),
        ("gate_result", "result differs"),
        ("charge", "reaction_charge_imbalance"),
        ("element", "reaction_element_imbalance"),
        ("count", "consumed count"),
        ("condition", "baseline conditions"),
        ("review", "binding mismatch"),
        ("tolerance", "differs from policy"),
        ("method", "differs from policy"),
    ],
)
def test_rehashed_inconsistent_v3_rows_are_rejected(tmp_path, change, message):
    row = _row()
    spec = row["derivation_inputs"]["reaction_bookkeeping"]
    if change == "target":
        row["reaction_free_energy_ev"] += 1
    if change == "baseline_result":
        row["baseline_reservoir_energy_ev"] += 1
    if change == "gate_result":
        row["reaction_bookkeeping_result"]["element_residuals"]["Cu"] = 1
    if change == "charge":
        spec["state_species"][1]["charge_e"] = 1
    if change == "element":
        spec["state_species"][1]["element_counts"] = {"Sn": 1}
    if change == "count":
        spec["reservoirs"][0]["coefficient"] = -1
    if change == "condition":
        spec["baseline_conditions"]["ph"] = 0
    if change == "review":
        spec["state_species"][0]["composition_source_ref"] = "other"
    if change == "tolerance":
        spec["balance_tolerance"] = 1e-8
    if change == "method":
        spec["method_profile_ref"] = "other"
    _rehash(row)
    with pytest.raises(ValueError, match=message):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_v3_reservoir_energy_source_must_be_bound_by_dataset(tmp_path):
    request = _request(tmp_path, [_row()])
    with pytest.raises(ValueError, match="source refs"):
        freeze_dataset_snapshot(
            request.model_copy(
                update={"source_refs": ("artifact.state.reactant", "artifact.state.product")}
            )
        )


def test_v3_reservoir_evidence_cannot_be_removed_with_new_digest(tmp_path):
    row = _row()
    row["evidence_refs"].remove("review.electron")
    _rehash(row)
    with pytest.raises(ValueError, match="evidence_refs"):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_v3_requires_explicit_policy_and_cannot_be_downgraded(tmp_path):
    row = _row()
    request = _request(tmp_path, [row])
    policy = request.electrochemical_policy.model_copy(update={"reaction_bookkeeping_policy": None})
    with pytest.raises(ValueError, match="explicit bookkeeping policy"):
        freeze_dataset_snapshot(request.model_copy(update={"electrochemical_policy": policy}))
    row["dataset_row_contract_version"] = "chem_compute_vasp.electrochemical_dataset_row.v2"
    _rehash(row)
    with pytest.raises(ValueError, match="requires v3"):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_v3_policy_rejects_mixed_v2_rows(tmp_path):
    with pytest.raises(ValueError, match="requires v3"):
        freeze_dataset_snapshot(_request(tmp_path, [_row(), _base["_row"]("edge.old")]))


def test_v3_append_revalidates_rows_before_creating_destination(tmp_path):
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    before = Path(base.source_hashes[0].source_path).read_bytes()
    update = append_electrochemical_labels(
        base,
        new_rows=(_row("edge.2"),),
        dataset_id="next",
        destination=tmp_path / "next.csv",
        source_refs=("energy.electron",),
    )
    assert update.updated_snapshot.row_count == 2
    assert Path(base.source_hashes[0].source_path).read_bytes() == before
    invalid = copy.deepcopy(_row("edge.3"))
    invalid["reaction_free_energy_ev"] += 1
    _rehash(invalid)
    with pytest.raises(ValueError, match="reaction_free_energy_ev"):
        append_electrochemical_labels(
            base,
            new_rows=(invalid,),
            dataset_id="bad",
            destination=tmp_path / "invalid.csv",
            source_refs=("energy.electron",),
        )
    assert not (tmp_path / "invalid.csv").exists()


@pytest.mark.parametrize("column", ["reaction_bookkeeping_result", "baseline_reservoir_energy_ev"])
def test_bookkeeping_outputs_are_not_training_features(tmp_path, column):
    request = _request(tmp_path, [_row()])
    recipe = request.feature_recipe.model_copy(update={"feature_columns": (column,)})
    with pytest.raises(ValueError, match="metadata"):
        freeze_dataset_snapshot(request.model_copy(update={"feature_recipe": recipe}))
