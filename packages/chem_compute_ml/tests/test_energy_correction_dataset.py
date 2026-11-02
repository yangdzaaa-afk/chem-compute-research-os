"""Correction coverage survives CSV freeze, restore and append boundaries."""

import copy
import runpy
from pathlib import Path

import pytest
from chem_compute_core.energy_corrections import EnergyCorrectionAccountingPolicy
from chem_compute_vasp.modeling import derive_electrochemical_reaction_label

from chem_compute_ml import (
    DatasetSnapshot,
    append_electrochemical_labels,
    freeze_dataset_snapshot,
    validate_frozen_dataset_snapshot,
)

_v3 = runpy.run_path(str(Path(__file__).with_name("test_reaction_bookkeeping_dataset.py")))
_producer = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_energy_correction_labels.py")
)


def _row():
    return {
        **derive_electrochemical_reaction_label(_producer["_request"]()).as_dataset_row(),
        "split": "train",
    }


def _request(tmp_path, rows):
    request = _v3["_request"](tmp_path, rows)
    policy = request.electrochemical_policy.model_copy(
        update=dict(
            correction_accounting_policy=EnergyCorrectionAccountingPolicy(
                method_profile_ref="method.energy.coverage.v1"
            )
        )
    )
    return request.model_copy(update=dict(electrochemical_policy=policy))


def test_v4_freeze_restore_retains_review_and_recomputes_physical_coverage(tmp_path):
    snapshot = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    assert "review.energy.components.v1" in snapshot.label_provenance[0].evidence_refs
    assert (
        validate_frozen_dataset_snapshot(
            DatasetSnapshot.model_validate_json(snapshot.model_dump_json())
        )
        == snapshot
    )


@pytest.mark.parametrize(
    "change,message",
    [
        ("duplicate", "counted_more_than_once"),
        ("missing_binding", "bind exactly"),
        ("included", "counted_more_than_once"),
        ("cross_layer", "counted_more_than_once"),
        ("automatic", "automatic energy component"),
        ("source", "source differs"),
        ("result", "result differs from replay"),
        ("method", "method differs from policy"),
        ("evidence", "evidence_refs"),
        ("target", "reaction_free_energy_ev"),
    ],
)
def test_rehash_cannot_legitimize_duplicate_or_changed_coverage(tmp_path, change, message):
    row = _row()
    bindings = row["derivation_inputs"]["correction_accounting"]["bindings"]
    if change == "duplicate":
        terms = row["derivation_inputs"]["states"][1]["correction_terms"]
        terms.append(copy.deepcopy(terms[0]))
        binding = copy.deepcopy(bindings[3])
        binding["term_index"] = 1
        bindings.append(binding)
        row["reaction_free_energy_ev"] += 0.2
    if change == "missing_binding":
        bindings.pop()
    if change == "included":
        bindings[2]["component_keys"].extend(copy.deepcopy(bindings[3]["component_keys"]))
    if change == "cross_layer":
        bindings[4]["component_keys"] = copy.deepcopy(bindings[3]["component_keys"])
    if change == "automatic":
        bindings[1]["component_keys"][0]["component_ref"] = (
            "chem_compute.energy_component.electron_condition_shift.v2"
        )
    if change == "source":
        bindings[1]["evidence_ref"] = "other"
    if change == "result":
        row["correction_accounting_result"]["accounted_input_count"] = 100
    if change == "method":
        row["derivation_inputs"]["correction_accounting"]["method_profile_ref"] = "other"
    if change == "evidence":
        row["evidence_refs"].remove("review.energy.components.v1")
    if change == "target":
        row["reaction_free_energy_ev"] += 1
    _v3["_rehash"](row)
    with pytest.raises(ValueError, match=message):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_v4_policy_is_required_and_mixing_v3_is_rejected(tmp_path):
    request = _request(tmp_path, [_row()])
    policy = request.electrochemical_policy.model_copy(
        update={"correction_accounting_policy": None}
    )
    with pytest.raises(ValueError, match="explicit correction accounting policy"):
        freeze_dataset_snapshot(request.model_copy(update={"electrochemical_policy": policy}))
    with pytest.raises(ValueError, match="requires v4"):
        freeze_dataset_snapshot(_request(tmp_path, [_row(), _v3["_row"]("edge.old")]))


def test_v4_append_validates_before_writing_and_preserves_parent(tmp_path):
    row = _row()
    base = freeze_dataset_snapshot(_request(tmp_path, [row]))
    original = Path(base.source_hashes[0].source_path).read_bytes()
    # A new voltage at the same physical state is a separate row in the same group.
    request = _producer["_request"](potential_v=0.3)
    new = {**derive_electrochemical_reaction_label(request).as_dataset_row(), "split": "train"}
    update = append_electrochemical_labels(
        base, new_rows=(new,), dataset_id="next", destination=tmp_path / "next.csv", source_refs=()
    )
    assert update.updated_snapshot.row_count == 2
    assert Path(base.source_hashes[0].source_path).read_bytes() == original
    invalid = copy.deepcopy(new)
    invalid["derivation_inputs"]["correction_accounting"]["bindings"].pop()
    _v3["_rehash"](invalid)
    with pytest.raises(ValueError, match="bind exactly"):
        append_electrochemical_labels(
            base,
            new_rows=(invalid,),
            dataset_id="bad",
            destination=tmp_path / "bad.csv",
            source_refs=(),
        )
    assert not (tmp_path / "bad.csv").exists()


def test_coverage_output_cannot_be_a_training_feature(tmp_path):
    request = _request(tmp_path, [_row()])
    recipe = request.feature_recipe.model_copy(
        update={"feature_columns": ("correction_accounting_result",)}
    )
    with pytest.raises(ValueError, match="metadata"):
        freeze_dataset_snapshot(request.model_copy(update={"feature_recipe": recipe}))
