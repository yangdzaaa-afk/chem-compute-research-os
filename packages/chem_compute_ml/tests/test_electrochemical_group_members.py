"""Audit explicitly selected structure groups using valid synthetic labels."""

from __future__ import annotations

import csv
import hashlib
import json
import runpy
from pathlib import Path

import pytest
from chem_compute_ml.dataset_ops import validate_frozen_dataset_snapshot
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionRequest,
    derive_electrochemical_reaction_label,
)

import chem_compute_ml as ml

_helpers = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_dataset.py")))
_row, _request = _helpers["_row"], _helpers["_request"]
_training_payload = runpy.run_path(str(Path(__file__).with_name("test_daily_training_preview.py")))[
    "training_payload"
]
_MEMBER_CHECK = "electrochemical_structure_members_not_cross_split.v1"
_GROUPS = ("reaction_edge_ref", "structure_identity_refs")


def _row_members(edge, members, split="train"):
    inputs = _row(edge)["derivation_inputs"]
    for state, member in zip(inputs["states"], members, strict=True):
        state["structure_identity_ref"] = member
    request = ElectrochemicalReactionRequest.model_validate_json(json.dumps(inputs))
    return {**derive_electrochemical_reaction_label(request).as_dataset_row(), "split": split}


def _grouped_request(tmp_path, rows, *, fallback=False):
    request = _request(tmp_path, rows)
    return request.model_copy(
        update={
            "split_strategy": request.split_strategy.model_copy(
                update={"group_columns": () if fallback else _GROUPS}
            ),
            "row_identity_columns": _GROUPS if fallback else (),
        }
    )


def _legacy_snapshot(tmp_path, rows):
    # Reconstruct the exact old scalar-comparison snapshot: the old implementation
    # emitted the same generic group check for reaction-only and list grouping.
    scalar = ml.freeze_dataset_snapshot(_request(tmp_path, rows))
    return scalar.model_copy(
        update={
            "split_strategy": scalar.split_strategy.model_copy(update={"group_columns": _GROUPS}),
            "group_columns": _GROUPS,
        }
    )


def _input_request(snapshot):
    return {
        "request_id": "input.structure-groups",
        "execution_mode": "assist",
        "task_family_decision": "active_learning",
        "method_profile_ref": "method.ml.structure-groups.v1",
        "method_profile_sha256": "a" * 64,
        "dataset_snapshot": snapshot.model_dump(mode="json"),
        "target_spec": {"column": snapshot.feature_recipe.target_column},
        "feature_spec": {"columns": list(snapshot.feature_recipe.feature_columns)},
        "split_spec": snapshot.split_spec,
        "benchmark_suite_ref": "benchmark.synthetic",
        "source_refs": ["source.synthetic"],
    }


@pytest.mark.parametrize(
    "splits",
    [
        ("train", "test"),
        ("train", "validation"),
        ("validation", "test"),
        ("test", "train"),
        ("validation", "train"),
        ("test", "validation"),
    ],
)
@pytest.mark.parametrize("reverse_rows", [False, True])
def test_declared_structure_group_rejects_any_shared_member(tmp_path, splits, reverse_rows):
    rows = [
        _row_members("edge.a", ("structure.shared", "structure.a"), splits[0]),
        _row_members("edge.b", ("structure.b", "structure.shared"), splits[1]),
    ]
    if reverse_rows:
        rows.reverse()
    with pytest.raises(ValueError, match=r"split_leakage.*structure_identity_refs"):
        ml.freeze_dataset_snapshot(_grouped_request(tmp_path, rows))


@pytest.mark.parametrize("encoding", ["pretty_json", "reversed_members"])
def test_structural_group_cannot_be_bypassed_by_json_representation(tmp_path, encoding):
    first = _row_members("edge.a", ("structure.a", "structure.b"), "train")
    second = _row_members("edge.b", ("structure.a", "structure.b"), "test")
    if encoding == "reversed_members":
        second["structure_identity_refs"].reverse()
        content = {k: v for k, v in second.items() if k not in {"split", "label_sha256"}}
        second["label_sha256"] = hashlib.sha256(
            json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    else:
        second["structure_identity_refs"] = json.dumps(second["structure_identity_refs"], indent=2)
    with pytest.raises(ValueError, match="split_leakage"):
        ml.freeze_dataset_snapshot(_grouped_request(tmp_path, [first, second]))


@pytest.mark.parametrize("split", ["train", "validation", "test"])
def test_connected_structure_groups_may_share_members_within_one_partition(tmp_path, split):
    rows = [
        _row_members("edge.a", ("structure.a", "structure.b"), split),
        _row_members("edge.b", ("structure.b", "structure.c"), split),
        _row_members("edge.c", ("structure.c", "structure.d"), split),
    ]
    snapshot = ml.freeze_dataset_snapshot(_grouped_request(tmp_path, rows))
    assert snapshot.group_columns == _GROUPS
    assert snapshot.row_count == 3
    assert any(check.check_id == _MEMBER_CHECK for check in snapshot.leakage_checks)
    restored = ml.DatasetSnapshot.model_validate_json(snapshot.model_dump_json())
    assert validate_frozen_dataset_snapshot(restored) == snapshot


def test_connected_group_cannot_bridge_to_another_partition(tmp_path):
    rows = [
        _row_members("edge.a", ("structure.a", "structure.b"), "train"),
        _row_members("edge.b", ("structure.b", "structure.c"), "train"),
        _row_members("edge.c", ("structure.c", "structure.d"), "test"),
    ]
    with pytest.raises(ValueError, match="split_leakage"):
        ml.freeze_dataset_snapshot(_grouped_request(tmp_path, rows))


def test_explicit_identity_column_fallback_uses_the_same_member_check(tmp_path):
    rows = [
        _row_members("edge.a", ("structure.shared", "structure.a"), "train"),
        _row_members("edge.b", ("structure.shared", "structure.b"), "test"),
    ]
    with pytest.raises(ValueError, match="split_leakage"):
        ml.freeze_dataset_snapshot(_grouped_request(tmp_path, rows, fallback=True))


def test_reaction_only_choice_does_not_claim_structure_isolation(tmp_path):
    rows = [
        _row_members("edge.a", ("structure.shared", "structure.a"), "train"),
        _row_members("edge.b", ("structure.shared", "structure.b"), "test"),
    ]
    snapshot = ml.freeze_dataset_snapshot(_request(tmp_path, rows))
    assert snapshot.group_columns == ("reaction_edge_ref",)
    assert all(check.check_id != _MEMBER_CHECK for check in snapshot.leakage_checks)


def test_old_scalar_only_snapshot_cannot_skip_new_declared_group_check(tmp_path):
    rows = [
        _row_members("edge.a", ("structure.a", "structure.b"), "train"),
        _row_members("edge.b", ("structure.c", "structure.d"), "test"),
    ]
    legacy = _legacy_snapshot(tmp_path, rows)
    with pytest.raises(ValueError, match=r"snapshot.*drift"):
        validate_frozen_dataset_snapshot(legacy)
    fresh = ml.freeze_dataset_snapshot(_grouped_request(tmp_path, rows))
    assert validate_frozen_dataset_snapshot(fresh) == fresh


@pytest.mark.parametrize("stage", ["snapshot", "input", "evaluation"])
def test_downstream_rechecks_old_leaking_source_instead_of_trusting_success(tmp_path, stage):
    rows = [
        _row_members("edge.a", ("structure.shared", "structure.a"), "train"),
        _row_members("edge.b", ("structure.shared", "structure.b"), "validation"),
    ]
    legacy = _legacy_snapshot(tmp_path, rows)
    with pytest.raises(ValueError, match="split_leakage"):
        if stage == "snapshot":
            validate_frozen_dataset_snapshot(legacy)
        elif stage == "input":
            ml.prepare_ml_input_object_preview(
                ml.MlInputObjectPreviewRequest.model_validate_json(
                    json.dumps(_input_request(legacy))
                )
            )
        else:
            reaction_only = ml.freeze_dataset_snapshot(_request(tmp_path, rows))
            preview = ml.prepare_ml_input_object_preview(
                ml.MlInputObjectPreviewRequest.model_validate_json(
                    json.dumps(_input_request(reaction_only))
                )
            )
            payload = _training_payload(preview)
            payload["input_preview"]["dataset_snapshot"] = legacy.model_dump(mode="json")
            payload["input_preview"]["split_spec"] = legacy.split_spec
            payload["model_output_contract"]["target_column"] = legacy.feature_recipe.target_column
            payload["model_output_contract"]["feature_columns"] = list(
                legacy.feature_recipe.feature_columns
            )
            ml.compile_ml_training_evaluation_preview(
                ml.MlTrainingEvaluationPreviewRequest.model_validate_json(json.dumps(payload))
            )


@pytest.mark.parametrize("split", ["test", "validation"])
def test_update_refuses_shared_structure_before_creating_destination(tmp_path, split):
    base = ml.freeze_dataset_snapshot(
        _grouped_request(
            tmp_path, [_row_members("edge.a", ("structure.shared", "structure.a"), "train")]
        )
    )
    source = Path(base.source_hashes[0].source_path)
    before = source.read_bytes()
    destination = tmp_path / "not-created" / "updated.csv"
    with pytest.raises(ValueError, match="split_leakage"):
        ml.prepare_ml_dataset_update(
            ml.MlDatasetUpdateRequest(
                base_snapshot=base,
                new_rows=(_row_members("edge.b", ("structure.shared", "structure.b"), split),),
                dataset_id="dataset.next",
                destination=str(destination),
                source_refs=("artifact.edge.b.reactant", "artifact.edge.b.product"),
            )
        )
    assert not destination.parent.exists()
    assert source.read_bytes() == before


def test_valid_member_group_update_can_publish_and_restore(tmp_path):
    base = ml.freeze_dataset_snapshot(
        _grouped_request(
            tmp_path, [_row_members("edge.a", ("structure.shared", "structure.a"), "train")]
        )
    )
    request = ml.MlDatasetUpdateRequest(
        base_snapshot=base,
        new_rows=(_row_members("edge.b", ("structure.shared", "structure.b"), "train"),),
        dataset_id="dataset.next",
        destination=str(tmp_path / "updated.csv"),
        source_refs=("artifact.edge.b.reactant", "artifact.edge.b.product"),
    )
    plan = ml.prepare_ml_dataset_update(request)
    restored = ml.MlDatasetUpdatePlan.model_validate_json(plan.model_dump_json())
    receipt = ml.materialize_ml_dataset_update(restored, expected_plan_sha256=plan.plan_sha256)
    assert ml.validate_ml_dataset_update_receipt(receipt) == receipt
    assert any(check.check_id == _MEMBER_CHECK for check in receipt.updated_snapshot.leakage_checks)


def test_valid_structure_groups_reach_input_and_evaluation_preview_without_training(tmp_path):
    rows = [
        _row_members("edge.a", ("structure.shared", "structure.a"), "train"),
        _row_members("edge.b", ("structure.shared", "structure.b"), "train"),
        _row_members("edge.c", ("structure.c", "structure.d"), "validation"),
        _row_members("edge.d", ("structure.e", "structure.f"), "test"),
    ]
    snapshot = ml.freeze_dataset_snapshot(_grouped_request(tmp_path, rows))
    preview = ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest.model_validate_json(json.dumps(_input_request(snapshot)))
    )
    payload = _training_payload(preview)
    payload["model_output_contract"]["target_column"] = snapshot.feature_recipe.target_column
    payload["model_output_contract"]["feature_columns"] = list(
        snapshot.feature_recipe.feature_columns
    )
    training = ml.compile_ml_training_evaluation_preview(
        ml.MlTrainingEvaluationPreviewRequest.model_validate_json(json.dumps(payload))
    )
    assert training.group_columns == _GROUPS
    assert training.training_run_permitted is False
    assert training.benchmark_completed is False
    assert (
        ml.MlTrainingEvaluationPreview.model_validate_json(training.model_dump_json()) == training
    )
    assert validate_frozen_dataset_snapshot(preview.dataset_snapshot) == snapshot


def test_non_electrochemical_json_looking_group_ids_keep_scalar_semantics(tmp_path):
    path = tmp_path / "ordinary.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerows(
            [
                ["structure_identity_refs", "feature", "target", "split"],
                ['["a","b"]', 1, 2, "train"],
                ['["a","c"]', 3, 4, "test"],
            ]
        )
    template = _request(tmp_path, [_row()])
    request = template.model_copy(
        update={
            "source_path": str(path),
            "electrochemical_policy": None,
            "feature_recipe": template.feature_recipe.model_copy(
                update={"target_column": "target", "feature_columns": ("feature",)}
            ),
            "split_strategy": template.split_strategy.model_copy(
                update={"group_columns": ("structure_identity_refs",)}
            ),
        }
    )
    snapshot = ml.freeze_dataset_snapshot(request)
    assert snapshot.row_count == 2
    assert all(check.check_id != _MEMBER_CHECK for check in snapshot.leakage_checks)
