from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from chem_compute_ml import DatasetFreezeRequest, DatasetSnapshot, freeze_dataset_snapshot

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


def test_freeze_dataset_snapshot_returns_stable_metadata_without_forbidden_outputs() -> None:
    request = DatasetFreezeRequest(
        dataset_id="dataset.ml.fixture",
        source_path=str(FIXTURE_PATH),
        source_refs=["source.ml.fixture"],
        split_column="split",
    )

    snapshot = freeze_dataset_snapshot(request)

    assert isinstance(snapshot, DatasetSnapshot)
    assert snapshot.dataset_id == "dataset.ml.fixture"
    assert len(snapshot.content_hash) == 64
    assert snapshot.row_count == 3
    assert snapshot.source_refs == ["source.ml.fixture"]
    assert snapshot.split_refs == {
        "test": "dataset.ml.fixture.split.test",
        "train": "dataset.ml.fixture.split.train",
        "validation": "dataset.ml.fixture.split.validation",
    }
    assert snapshot.qualification_ceiling == "fixture_validated_only"
    assert snapshot.side_effect_level == "P0"
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(snapshot.model_dump())


def test_dataset_freeze_requires_source_refs() -> None:
    with pytest.raises(ValidationError, match="source_refs"):
        DatasetFreezeRequest(
            dataset_id="dataset.ml.fixture",
            source_path=str(FIXTURE_PATH),
            source_refs=[],
        )


def test_dataset_freeze_blocks_missing_dataset_file() -> None:
    with pytest.raises(ValueError, match="source_path"):
        freeze_dataset_snapshot(
            DatasetFreezeRequest(
                dataset_id="dataset.ml.fixture",
                source_path=str(FIXTURE_PATH.with_name("missing.csv")),
                source_refs=["source.ml.fixture"],
            )
        )
