from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DatasetFreezeRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_id: str
    source_path: str
    source_refs: list[str] = Field(min_length=1)
    split_column: str = "split"

    @model_validator(mode="after")
    def validate_request(self) -> DatasetFreezeRequest:
        _require_non_empty(self.dataset_id, "dataset_id")
        _require_non_empty(self.source_path, "source_path")
        _require_non_empty(self.split_column, "split_column")
        for index, source_ref in enumerate(self.source_refs):
            _require_non_empty(source_ref, f"source_refs[{index}]")
        return self


class DatasetSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_id: str
    content_hash: str
    row_count: int = Field(ge=0)
    source_refs: list[str] = Field(min_length=1)
    split_refs: dict[str, str] = Field(default_factory=dict)
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"


def freeze_dataset_snapshot(request: DatasetFreezeRequest) -> DatasetSnapshot:
    source_path = Path(request.source_path)
    if not source_path.is_file():
        raise ValueError("source_path must reference an existing dataset file")

    content = source_path.read_bytes()
    content_hash = hashlib.sha256(content).hexdigest()
    rows = list(csv.DictReader(content.decode("utf-8").splitlines()))
    split_values = sorted(
        {
            row[request.split_column].strip()
            for row in rows
            if row.get(request.split_column, "").strip()
        }
    )
    split_refs = {
        split: f"{request.dataset_id}.split.{split}"
        for split in split_values
    }
    return DatasetSnapshot(
        dataset_id=request.dataset_id,
        content_hash=content_hash,
        row_count=len(rows),
        source_refs=list(request.source_refs),
        split_refs=split_refs,
    )


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
