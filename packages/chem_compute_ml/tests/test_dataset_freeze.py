from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from chem_compute_ml import (
    DatasetFreezeRequest,
    DatasetSnapshot,
    FeatureRecipeSpec,
    MlQualificationBoundaryError,
    SplitStrategySpec,
    freeze_dataset_snapshot,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ml" / "minimal_dataset_snapshot.csv"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def _split_strategy() -> SplitStrategySpec:
    return SplitStrategySpec(
        strategy_id="split.ml.fixture.fixed.v1",
        strategy="fixed_column",
        split_column="split",
        method_profile_ref="method.ml.split.fixed_column.fixture.v1",
        source_refs=("source.ml.fixture",),
    )


def _feature_recipe(
    feature_columns: tuple[str, ...] = ("feature",),
) -> FeatureRecipeSpec:
    return FeatureRecipeSpec(
        recipe_id="feature.ml.fixture.scalar.v1",
        feature_columns=feature_columns,
        target_column="target",
        method_profile_ref="method.ml.feature.scalar.fixture.v1",
        source_refs=("source.ml.fixture",),
    )


def _freeze_request(
    *,
    source_path: Path = FIXTURE_PATH,
    source_refs: tuple[str, ...] = ("source.ml.fixture",),
    split_strategy: SplitStrategySpec | None = None,
    feature_recipe: FeatureRecipeSpec | None = None,
    row_identity_columns: tuple[str, ...] = (),
) -> DatasetFreezeRequest:
    return DatasetFreezeRequest(
        dataset_id="dataset.ml.fixture",
        source_path=str(source_path),
        source_refs=source_refs,
        split_strategy=split_strategy or _split_strategy(),
        feature_recipe=feature_recipe or _feature_recipe(),
        row_identity_columns=row_identity_columns,
    )


def test_freeze_dataset_snapshot_returns_stable_metadata_without_forbidden_outputs() -> None:
    request = _freeze_request()

    snapshot = freeze_dataset_snapshot(request)
    split_refs = {record.split_name: record.split_ref for record in snapshot.split_refs}

    assert isinstance(snapshot, DatasetSnapshot)
    assert snapshot.dataset_id == "dataset.ml.fixture"
    assert len(snapshot.content_hash) == 64
    assert snapshot.row_count == 3
    assert snapshot.source_refs == ("source.ml.fixture",)
    assert snapshot.source_hashes[0].content_hash == snapshot.content_hash
    assert split_refs == {
        "test": "dataset.ml.fixture.split.test",
        "train": "dataset.ml.fixture.split.train",
        "validation": "dataset.ml.fixture.split.validation",
    }
    assert snapshot.split_strategy.strategy == "fixed_column"
    assert snapshot.split_strategy.split_column == "split"
    assert snapshot.feature_recipe.feature_columns == ("feature",)
    assert snapshot.feature_recipe.target_column == "target"
    assert snapshot.reproducibility.content_hash_algorithm == "sha256"
    assert snapshot.reproducibility.feature_recipe_ref == "feature.ml.fixture.scalar.v1"
    assert snapshot.reproducibility.split_strategy_ref == "split.ml.fixture.fixed.v1"
    assert not any(check.status != "pass" for check in snapshot.leakage_checks)
    assert snapshot.qualification_ceiling == "fixture_validated_only"
    assert snapshot.side_effect_level == "P0"
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(snapshot.model_dump())
    assert not hasattr(snapshot.source_refs, "append")
    assert not hasattr(snapshot.feature_recipe.feature_columns, "append")


def test_dataset_freeze_requires_source_refs() -> None:
    with pytest.raises(ValidationError, match="source_refs"):
        _freeze_request(source_refs=())


def test_dataset_freeze_rejects_mutable_inputs() -> None:
    with pytest.raises(ValidationError, match=r"source_refs.*immutable tuple"):
        DatasetFreezeRequest(
            dataset_id="dataset.ml.fixture",
            source_path=str(FIXTURE_PATH),
            source_refs=["source.ml.fixture"],
            split_strategy=_split_strategy(),
            feature_recipe=_feature_recipe(),
        )

    with pytest.raises(ValidationError, match=r"feature_columns.*immutable tuple"):
        FeatureRecipeSpec(
            recipe_id="feature.ml.fixture.scalar.v1",
            feature_columns=["feature"],
            target_column="target",
            method_profile_ref="method.ml.feature.scalar.fixture.v1",
            source_refs=("source.ml.fixture",),
        )


def test_dataset_freeze_rejects_target_and_split_leakage() -> None:
    with pytest.raises(MlQualificationBoundaryError, match="target_column_leakage"):
        freeze_dataset_snapshot(
            _freeze_request(feature_recipe=_feature_recipe(("feature", "target")))
        )

    with pytest.raises(MlQualificationBoundaryError, match="split_column_leakage"):
        freeze_dataset_snapshot(
            _freeze_request(feature_recipe=_feature_recipe(("feature", "split")))
        )


def test_dataset_freeze_rejects_entity_leakage_across_splits(tmp_path: Path) -> None:
    leaking_dataset = tmp_path / "leaking_dataset.csv"
    leaking_dataset.write_text(
        "structure_id,feature,target,split\n"
        "mol-1,0.1,1.0,train\n"
        "mol-1,0.2,1.2,test\n",
        encoding="utf-8",
    )

    with pytest.raises(MlQualificationBoundaryError, match="split_leakage"):
        freeze_dataset_snapshot(
            _freeze_request(
                source_path=leaking_dataset,
                row_identity_columns=("structure_id",),
            )
        )


def test_dataset_freeze_blocks_missing_dataset_file() -> None:
    with pytest.raises(ValueError, match="source_path"):
        freeze_dataset_snapshot(_freeze_request(source_path=FIXTURE_PATH.with_name("missing.csv")))
