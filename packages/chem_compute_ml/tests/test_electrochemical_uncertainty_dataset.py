"""Uncertainty is replayed at freeze, restoration and append boundaries."""

import copy
import runpy
from pathlib import Path

import pytest
from chem_compute_core.linear_uncertainty import LinearUncertaintyPolicy
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionRequest,
    derive_electrochemical_reaction_label,
)

from chem_compute_ml import (
    DatasetSnapshot,
    append_electrochemical_labels,
    freeze_dataset_snapshot,
    validate_frozen_dataset_snapshot,
)

_v4 = runpy.run_path(str(Path(__file__).with_name("test_energy_correction_dataset.py")))
_producer = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_electrochemical_uncertainty.py")
)


def _row(unknown=False):
    payload = _producer["_request"]().model_dump(mode="json")
    if unknown:
        payload["uncertainty"]["bindings"][-1]["status"] = "unknown"
    request = ElectrochemicalReactionRequest.model_validate(payload)
    return {**derive_electrochemical_reaction_label(request).as_dataset_row(), "split": "train"}


def _request(tmp_path, rows):
    request = _v4["_request"](tmp_path, rows)
    policy = request.electrochemical_policy.model_copy(
        update={
            "uncertainty_policy": LinearUncertaintyPolicy(
                method_profile_ref="method.linear-uncertainty.v1",
                basis_assumption="uncorrelated_unit_variance_sources",
            )
        }
    )
    return request.model_copy(update={"electrochemical_policy": policy})


def test_v5_freeze_restore_replays_uncertainty_and_retains_estimate_provenance(tmp_path):
    snapshot = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    assert "estimate.dft.common" in snapshot.label_provenance[0].evidence_refs
    assert (
        validate_frozen_dataset_snapshot(
            DatasetSnapshot.model_validate_json(snapshot.model_dump_json())
        )
        == snapshot
    )


@pytest.mark.parametrize(
    "change,message",
    [
        ("result", "result differs from replay"),
        ("loading", "result differs from replay"),
        ("sensitivity", "Extra inputs"),
        ("missing", "bind exactly"),
        ("unit", "unit/source"),
        ("source", "unit/source"),
        ("policy", "method differs from policy"),
        ("evidence", "evidence_refs"),
        ("unknown", "uncertainty_input_unknown"),
    ],
)
def test_rehash_cannot_bypass_uncertainty_replay(tmp_path, change, message):
    row = _row()
    spec = row["derivation_inputs"]["uncertainty"]
    if change == "result":
        row["uncertainty_result"]["standard_uncertainty"] = 0.0
    if change == "loading":
        spec["bindings"][0]["source_loadings"]["dft.common"] = 0.5
    if change == "sensitivity":
        spec["bindings"][0]["sensitivity"] = 0.0
    if change == "missing":
        spec["bindings"].pop()
    if change in ("unit", "source"):
        spec["bindings"][0]["unit" if change == "unit" else "evidence_ref"] = "other"
    if change == "policy":
        spec["method_profile_ref"] = "other"
    if change == "evidence":
        row["evidence_refs"].remove("estimate.dft.common")
    if change == "unknown":
        spec["bindings"][-1]["status"] = "unknown"
    _v4["_v3"]["_rehash"](row)
    with pytest.raises(ValueError, match=message):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_unknown_never_enters_frozen_labels(tmp_path):
    with pytest.raises(ValueError, match="uncertainty_input_unknown"):
        freeze_dataset_snapshot(_request(tmp_path, [_row(unknown=True)]))


def test_v5_requires_policy_and_rejects_older_rows_and_training_feature(tmp_path):
    request = _request(tmp_path, [_row()])
    policy = request.electrochemical_policy.model_copy(update={"uncertainty_policy": None})
    with pytest.raises(ValueError, match="explicit uncertainty policy"):
        freeze_dataset_snapshot(request.model_copy(update={"electrochemical_policy": policy}))
    recipe = request.feature_recipe.model_copy(update={"feature_columns": ("uncertainty_result",)})
    with pytest.raises(ValueError, match="metadata"):
        freeze_dataset_snapshot(request.model_copy(update={"feature_recipe": recipe}))
    with pytest.raises(ValueError, match="requires v5"):
        freeze_dataset_snapshot(_request(tmp_path, [_v4["_row"]()]))


def test_v5_append_validates_before_writing_and_retains_parent(tmp_path):
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    original = Path(base.source_hashes[0].source_path).read_bytes()
    new = {
        **derive_electrochemical_reaction_label(
            _producer["_request"](potential_v=0.3)
        ).as_dataset_row(),
        "split": "train",
    }
    update = append_electrochemical_labels(
        base, new_rows=(new,), dataset_id="next", destination=tmp_path / "next.csv", source_refs=()
    )
    assert update.updated_snapshot.row_count == 2
    assert Path(base.source_hashes[0].source_path).read_bytes() == original
    invalid = copy.deepcopy(new)
    invalid["derivation_inputs"]["uncertainty"]["bindings"].pop()
    _v4["_v3"]["_rehash"](invalid)
    with pytest.raises(ValueError, match="bind exactly"):
        append_electrochemical_labels(
            base,
            new_rows=(invalid,),
            dataset_id="bad",
            destination=tmp_path / "bad.csv",
            source_refs=(),
        )
    assert not (tmp_path / "bad.csv").exists()
