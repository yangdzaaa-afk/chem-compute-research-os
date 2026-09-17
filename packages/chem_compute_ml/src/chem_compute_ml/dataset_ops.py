from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_ml.task_families import MlQualificationBoundaryError


class SourceHashRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_ref: str
    source_path: str
    content_hash_algorithm: str = "sha256"
    content_hash: str

    @model_validator(mode="after")
    def validate_record(self) -> SourceHashRecord:
        _require_non_empty(self.source_ref, "source_ref")
        _require_non_empty(self.source_path, "source_path")
        _require_non_empty(
            self.content_hash_algorithm,
            "content_hash_algorithm",
        )
        _require_non_empty(self.content_hash, "content_hash")
        return self


class SplitStrategySpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy_id: str
    strategy: str
    split_column: str
    method_profile_ref: str
    source_refs: tuple[str, ...] = Field(min_length=1)
    seed: int | None = None

    @field_validator("source_refs", mode="before")
    @classmethod
    def require_immutable_source_refs(cls, value: object) -> object:
        return _require_immutable_tuple(value, "source_refs")

    @model_validator(mode="after")
    def validate_strategy(self) -> SplitStrategySpec:
        _require_non_empty(self.strategy_id, "strategy_id")
        _require_non_empty(self.strategy, "strategy")
        _require_non_empty(self.split_column, "split_column")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty_tuple(self.source_refs, "source_refs")
        return self


class FeatureRecipeSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    recipe_id: str
    feature_columns: tuple[str, ...] = Field(min_length=1)
    target_column: str
    method_profile_ref: str
    source_refs: tuple[str, ...] = Field(min_length=1)
    excluded_columns: tuple[str, ...] = Field(default_factory=tuple)

    @field_validator("feature_columns", "source_refs", "excluded_columns", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        return _require_immutable_tuple(value, "feature_columns/source_refs")

    @model_validator(mode="after")
    def validate_recipe(self) -> FeatureRecipeSpec:
        _require_non_empty(self.recipe_id, "recipe_id")
        _require_non_empty_tuple(self.feature_columns, "feature_columns")
        _require_non_empty(self.target_column, "target_column")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty_tuple(self.source_refs, "source_refs")
        _require_unique(self.feature_columns, "feature_columns")
        _require_unique(self.excluded_columns, "excluded_columns")
        return self


class SplitReference(BaseModel):
    model_config = ConfigDict(frozen=True)

    split_name: str
    split_ref: str
    row_count: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_reference(self) -> SplitReference:
        _require_non_empty(self.split_name, "split_name")
        _require_non_empty(self.split_ref, "split_ref")
        return self


class LeakageCheckRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    check_id: str
    status: str
    message: str

    @model_validator(mode="after")
    def validate_check(self) -> LeakageCheckRecord:
        _require_non_empty(self.check_id, "check_id")
        _require_non_empty(self.status, "status")
        _require_non_empty(self.message, "message")
        return self


class ReproducibilityMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    content_hash_algorithm: str
    schema_hash: str
    row_order_hash: str
    feature_recipe_ref: str
    split_strategy_ref: str
    source_hash_refs: tuple[str, ...] = Field(min_length=1)

    @field_validator("source_hash_refs", mode="before")
    @classmethod
    def require_immutable_source_hash_refs(cls, value: object) -> object:
        return _require_immutable_tuple(value, "source_hash_refs")

    @model_validator(mode="after")
    def validate_metadata(self) -> ReproducibilityMetadata:
        _require_non_empty(self.content_hash_algorithm, "content_hash_algorithm")
        _require_non_empty(self.schema_hash, "schema_hash")
        _require_non_empty(self.row_order_hash, "row_order_hash")
        _require_non_empty(self.feature_recipe_ref, "feature_recipe_ref")
        _require_non_empty(self.split_strategy_ref, "split_strategy_ref")
        _require_non_empty_tuple(self.source_hash_refs, "source_hash_refs")
        return self


class DatasetFreezeRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_id: str
    source_path: str
    source_refs: tuple[str, ...] = Field(min_length=1)
    split_strategy: SplitStrategySpec
    feature_recipe: FeatureRecipeSpec
    row_identity_columns: tuple[str, ...] = Field(default_factory=tuple)

    @field_validator("source_refs", "row_identity_columns", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        return _require_immutable_tuple(value, "source_refs/row_identity_columns")

    @model_validator(mode="after")
    def validate_request(self) -> DatasetFreezeRequest:
        _require_non_empty(self.dataset_id, "dataset_id")
        _require_non_empty(self.source_path, "source_path")
        _require_non_empty_tuple(self.source_refs, "source_refs")
        _require_unique(self.row_identity_columns, "row_identity_columns")
        return self


class DatasetSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_id: str
    content_hash: str
    row_count: int = Field(ge=0)
    source_refs: tuple[str, ...] = Field(min_length=1)
    source_hashes: tuple[SourceHashRecord, ...] = Field(min_length=1)
    split_strategy: SplitStrategySpec
    split_refs: tuple[SplitReference, ...] = Field(default_factory=tuple)
    feature_recipe: FeatureRecipeSpec
    leakage_checks: tuple[LeakageCheckRecord, ...] = Field(default_factory=tuple)
    reproducibility: ReproducibilityMetadata
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"

    @field_validator("source_refs", "source_hashes", "split_refs", "leakage_checks", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        return _require_immutable_tuple(value, "snapshot tuple fields")

    @property
    def split_ref_map(self) -> dict[str, str]:
        return {record.split_name: record.split_ref for record in self.split_refs}


def freeze_dataset_snapshot(request: DatasetFreezeRequest) -> DatasetSnapshot:
    source_path = Path(request.source_path)
    if not source_path.is_file():
        raise ValueError("source_path must reference an existing dataset file")

    content = source_path.read_bytes()
    content_hash = hashlib.sha256(content).hexdigest()
    rows, fieldnames = _read_csv_rows(content)
    _validate_supported_split_strategy(request.split_strategy)
    _validate_dataset_columns(request, fieldnames)
    leakage_checks = _build_leakage_checks(request, rows)
    split_refs = _build_split_refs(request, rows)
    source_hashes = tuple(
        SourceHashRecord(
            source_ref=source_ref,
            source_path=str(source_path),
            content_hash=content_hash,
        )
        for source_ref in request.source_refs
    )
    return DatasetSnapshot(
        dataset_id=request.dataset_id,
        content_hash=content_hash,
        row_count=len(rows),
        source_refs=request.source_refs,
        source_hashes=source_hashes,
        split_strategy=request.split_strategy,
        split_refs=split_refs,
        feature_recipe=request.feature_recipe,
        leakage_checks=leakage_checks,
        reproducibility=ReproducibilityMetadata(
            content_hash_algorithm="sha256",
            schema_hash=_stable_hash({"fieldnames": fieldnames}),
            row_order_hash=_stable_hash({"rows": rows}),
            feature_recipe_ref=request.feature_recipe.recipe_id,
            split_strategy_ref=request.split_strategy.strategy_id,
            source_hash_refs=tuple(record.source_ref for record in source_hashes),
        ),
    )


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_immutable_tuple(value: object, field_name: str) -> object:
    if isinstance(value, (list, dict, set)):
        raise ValueError(f"{field_name} must be an immutable tuple")
    return value


def _require_non_empty_tuple(values: tuple[str, ...], field_name: str) -> None:
    if not values:
        raise ValueError(f"{field_name} must contain at least one value")
    for index, value in enumerate(values):
        _require_non_empty(value, f"{field_name}[{index}]")


def _require_unique(values: tuple[str, ...], field_name: str) -> None:
    normalized = [value.strip() for value in values]
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{field_name} must not contain duplicates")


def _read_csv_rows(content: bytes) -> tuple[list[dict[str, str]], tuple[str, ...]]:
    rows = list(csv.DictReader(content.decode("utf-8-sig").splitlines()))
    fieldnames = tuple(rows[0].keys()) if rows else tuple()
    if not fieldnames:
        raise ValueError("dataset must include a CSV header and at least one row")
    return rows, fieldnames


def _validate_supported_split_strategy(strategy: SplitStrategySpec) -> None:
    if strategy.strategy != "fixed_column":
        raise MlQualificationBoundaryError(
            f"unsupported_split_strategy: {strategy.strategy}"
        )


def _validate_dataset_columns(
    request: DatasetFreezeRequest,
    fieldnames: tuple[str, ...],
) -> None:
    available = set(fieldnames)
    target_column = request.feature_recipe.target_column
    feature_columns = set(request.feature_recipe.feature_columns)
    split_column = request.split_strategy.split_column
    missing_columns = sorted(
        {target_column, split_column, *feature_columns, *request.row_identity_columns}
        - available
    )
    if missing_columns:
        raise ValueError(f"dataset columns missing: {', '.join(missing_columns)}")
    if target_column in feature_columns:
        raise MlQualificationBoundaryError(
            f"target_column_leakage: {target_column} cannot be a feature"
        )
    if split_column in feature_columns:
        raise MlQualificationBoundaryError(
            f"split_column_leakage: {split_column} cannot be a feature"
        )


def _build_leakage_checks(
    request: DatasetFreezeRequest,
    rows: list[dict[str, str]],
) -> tuple[LeakageCheckRecord, ...]:
    checks = [
        LeakageCheckRecord(
            check_id="target_column_not_in_features",
            status="pass",
            message="target column is excluded from feature columns",
        ),
        LeakageCheckRecord(
            check_id="split_column_not_in_features",
            status="pass",
            message="split column is excluded from feature columns",
        ),
    ]
    if request.row_identity_columns:
        _reject_cross_split_identity_leakage(request, rows)
        checks.append(
            LeakageCheckRecord(
                check_id="row_identity_not_cross_split",
                status="pass",
                message="row identity columns do not cross split partitions",
            )
        )
    return tuple(checks)


def _reject_cross_split_identity_leakage(
    request: DatasetFreezeRequest,
    rows: list[dict[str, str]],
) -> None:
    identity_splits: dict[str, set[str]] = {}
    for row in rows:
        identity = "\x1f".join(
            row[column].strip() for column in request.row_identity_columns
        )
        split_name = row[request.split_strategy.split_column].strip()
        identity_splits.setdefault(identity, set()).add(split_name)
    leaked = {
        identity: sorted(splits)
        for identity, splits in identity_splits.items()
        if len(splits) > 1
    }
    if leaked:
        first_identity = sorted(leaked)[0]
        raise MlQualificationBoundaryError(
            "split_leakage: row identity appears in multiple split partitions "
            f"({first_identity}: {', '.join(leaked[first_identity])})"
        )


def _build_split_refs(
    request: DatasetFreezeRequest,
    rows: list[dict[str, str]],
) -> tuple[SplitReference, ...]:
    split_column = request.split_strategy.split_column
    counts: dict[str, int] = {}
    for row in rows:
        split_name = row[split_column].strip()
        if not split_name:
            raise ValueError("split_column values must be non-empty")
        counts[split_name] = counts.get(split_name, 0) + 1
    return tuple(
        SplitReference(
            split_name=split_name,
            split_ref=f"{request.dataset_id}.split.{split_name}",
            row_count=counts[split_name],
        )
        for split_name in sorted(counts)
    )


def _stable_hash(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()
