"""Frozen local training inputs; no estimator, execution permission or model loading.

The versioned manifest retains the original CSV and complete preparation. Every
load revalidates them before projecting fixed train/validation partitions. Other
partitions, including test targets, are withheld from the returned training data.
Original sources must remain available; this is not remote dataset staging.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Final, Literal

from chem_compute_core.local_engine_files import local_reference_path
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ml.dataset_ops import DatasetSnapshot, _read_csv_rows, _stable_hash
from chem_compute_ml.training_preview import MlTrainingPreparationRequest

TRAINING_MANIFEST_VERSION: Final = "chem_compute_ml.prepared_training_manifest.v1"


class _ManifestModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlTrainingDataLimits(_ManifestModel):
    max_dataset_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_rows: int = Field(strict=True, gt=0, le=1_000_000)
    max_cells: int = Field(strict=True, gt=0, le=8_000_000)


class MlTrainingManifestRequest(_ManifestModel):
    training_preparation: MlTrainingPreparationRequest
    parameters: dict[str, Any]
    value_encoding: Literal["finite_float64"]
    data_limits: MlTrainingDataLimits

    @model_validator(mode="before")
    @classmethod
    def preflight_dataset_limits(cls, value: Any) -> Any:
        if isinstance(value, dict):
            limits = MlTrainingDataLimits.model_validate(value.get("data_limits"))
            prep = value.get("training_preparation")
            if isinstance(prep, MlTrainingPreparationRequest):
                prep = prep.model_dump(mode="json")
            if not isinstance(prep, dict) or not isinstance(prep.get("input_preview"), dict):
                return value
            snapshot = DatasetSnapshot.model_validate_json(
                json.dumps(prep["input_preview"].get("dataset_snapshot"), allow_nan=False)
            )
            paths = {record.source_path for record in snapshot.source_hashes}
            if len(paths) != 1:
                raise ValueError("training manifest requires one frozen local CSV")
            path = local_reference_path(next(iter(paths)))
            if path.stat().st_size > limits.max_dataset_bytes:
                raise ValueError("training manifest dataset byte budget exceeded")
            rows = snapshot.row_count
            columns = len(snapshot.feature_recipe.feature_columns) + 1
            if rows > limits.max_rows or rows * columns > limits.max_cells:
                raise ValueError("training manifest row or cell budget exceeded")
            # Parameter serialization is data only, never an executable object.
            if "parameters" in value:
                json.dumps(value["parameters"], allow_nan=False)
        return value


class MlPreparedTrainingManifest(_ManifestModel):
    """A portable input envelope. Use load_ml_training_manifest before consumption."""

    contract_version: Literal["chem_compute_ml.prepared_training_manifest.v1"] = (
        TRAINING_MANIFEST_VERSION
    )
    request: MlTrainingManifestRequest
    training_data_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class MlTrainingPartition:
    source_row_indices: tuple[int, ...]
    row_sha256: tuple[str, ...]
    features: tuple[tuple[float, ...], ...]
    targets: tuple[float, ...]
    group_values: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class MlPreparedTrainingData:
    """Numeric inputs in frozen order. Construction alone is not source validation."""

    manifest_request_sha256: str
    dataset_ref: str
    dataset_content_hash: str
    feature_recipe_ref: str
    feature_columns: tuple[str, ...]
    target_column: str
    group_columns: tuple[str, ...]
    train: MlTrainingPartition
    validation: MlTrainingPartition
    excluded_splits: tuple[tuple[str, int], ...]


def _numeric(value: str) -> float:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("training inputs require finite numeric features and targets") from exc
    if not math.isfinite(number):
        raise ValueError("training inputs require finite numeric features and targets")
    return number


def _training_data(request: MlTrainingManifestRequest) -> MlPreparedTrainingData:
    snapshot = request.training_preparation.input_preview.dataset_snapshot
    path = local_reference_path(snapshot.source_hashes[0].source_path)
    with path.open("rb") as handle:
        content = handle.read(request.data_limits.max_dataset_bytes + 1)
    if len(content) > request.data_limits.max_dataset_bytes:
        raise ValueError("training manifest dataset byte budget exceeded")
    if hashlib.sha256(content).hexdigest() != snapshot.content_hash:
        raise ValueError("training dataset changed before numeric projection")
    rows, _ = _read_csv_rows(content)
    if len(rows) > request.data_limits.max_rows:
        raise ValueError("training manifest row budget exceeded")
    feature_columns = snapshot.feature_recipe.feature_columns
    if len(rows) * (len(feature_columns) + 1) > request.data_limits.max_cells:
        raise ValueError("training manifest cell budget exceeded")
    selected: dict[str, list[tuple[int, str, tuple[float, ...], float, tuple[str, ...]]]] = {
        "train": [],
        "validation": [],
    }
    excluded: Counter[str] = Counter()
    for index, row in enumerate(rows):
        split = row[snapshot.split_strategy.split_column].strip()
        if split not in selected:
            excluded[split] += 1
            continue
        selected[split].append(
            (
                index,
                _stable_hash(row),
                tuple(_numeric(row[column]) for column in feature_columns),
                _numeric(row[snapshot.feature_recipe.target_column]),
                tuple(row[column].strip() for column in snapshot.group_columns),
            )
        )

    def partition(name: str) -> MlTrainingPartition:
        items = selected[name]
        if not items:
            raise ValueError("training requires nonempty fixed train and validation partitions")
        return MlTrainingPartition(
            tuple(item[0] for item in items),
            tuple(item[1] for item in items),
            tuple(item[2] for item in items),
            tuple(item[3] for item in items),
            tuple(item[4] for item in items),
        )

    return MlPreparedTrainingData(
        manifest_request_sha256=_stable_hash(request.model_dump(mode="json")),
        dataset_ref=snapshot.dataset_id,
        dataset_content_hash=snapshot.content_hash,
        feature_recipe_ref=snapshot.feature_recipe.recipe_id,
        feature_columns=feature_columns,
        target_column=snapshot.feature_recipe.target_column,
        group_columns=snapshot.group_columns,
        train=partition("train"),
        validation=partition("validation"),
        excluded_splits=tuple(sorted(excluded.items())),
    )


def compile_ml_training_manifest(request: MlTrainingManifestRequest) -> MlPreparedTrainingManifest:
    """Prepare a versioned local input without writing, training or dispatching."""
    # Reconstruction reruns the original complete preparation/group/budget gate,
    # including on model_copy/model_construct objects and JSON recovery.
    request = MlTrainingManifestRequest.model_validate(request.model_dump())
    data = _training_data(request)
    return MlPreparedTrainingManifest(
        request=request, training_data_sha256=_stable_hash(asdict(data))
    )


def load_ml_training_manifest(manifest: MlPreparedTrainingManifest) -> MlPreparedTrainingData:
    """Revalidate retained sources and return only fixed train/validation inputs."""
    manifest = MlPreparedTrainingManifest.model_validate(manifest.model_dump())
    data = _training_data(manifest.request)
    if _stable_hash(asdict(data)) != manifest.training_data_sha256:
        raise ValueError("training manifest derived data or preparation drift")
    return data
