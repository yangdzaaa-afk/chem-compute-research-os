from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from chem_compute_ml.electrochemical_dataset import (
    TARGET_COLUMN,
    DatasetLabelProvenance,
    ElectrochemicalDatasetPolicy,
    validate_electrochemical_rows,
)
from chem_compute_ml.task_families import MlQualificationBoundaryError

_STRUCTURE_MEMBER_CHECK_ID = "electrochemical_structure_members_not_cross_split.v1"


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
    group_columns: tuple[str, ...] = Field(default_factory=tuple)
    seed: int | None = None

    @field_validator("source_refs", "group_columns", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object, info: ValidationInfo) -> object:
        return _require_immutable_tuple(value, "source_refs/group_columns", info)

    @model_validator(mode="after")
    def validate_strategy(self) -> SplitStrategySpec:
        _require_non_empty(self.strategy_id, "strategy_id")
        _require_non_empty(self.strategy, "strategy")
        _require_non_empty(self.split_column, "split_column")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty_tuple(self.source_refs, "source_refs")
        _require_unique(self.group_columns, "group_columns")
        if any(not column.strip() for column in self.group_columns):
            raise ValueError("group_columns must contain non-empty column names")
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
    def require_immutable_tuples(cls, value: object, info: ValidationInfo) -> object:
        return _require_immutable_tuple(value, "feature_columns/source_refs", info)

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
    def require_immutable_source_hash_refs(cls, value: object, info: ValidationInfo) -> object:
        return _require_immutable_tuple(value, "source_hash_refs", info)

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
    electrochemical_policy: ElectrochemicalDatasetPolicy | None = None

    @field_validator("source_refs", "row_identity_columns", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object, info: ValidationInfo) -> object:
        return _require_immutable_tuple(value, "source_refs/row_identity_columns", info)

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
    group_columns: tuple[str, ...] = Field(default_factory=tuple)
    electrochemical_policy: ElectrochemicalDatasetPolicy | None = None
    label_provenance: tuple[DatasetLabelProvenance, ...] = Field(default_factory=tuple)
    split_refs: tuple[SplitReference, ...] = Field(default_factory=tuple)
    feature_recipe: FeatureRecipeSpec
    leakage_checks: tuple[LeakageCheckRecord, ...] = Field(default_factory=tuple)
    reproducibility: ReproducibilityMetadata
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"

    @field_validator(
        "source_refs",
        "source_hashes",
        "split_refs",
        "leakage_checks",
        "group_columns",
        "label_provenance",
        mode="before",
    )
    @classmethod
    def require_immutable_tuples(cls, value: object, info: ValidationInfo) -> object:
        return _require_immutable_tuple(value, "snapshot tuple fields", info)

    @model_validator(mode="after")
    def validate_group_columns_contract(self) -> DatasetSnapshot:
        if self.split_strategy.group_columns and (
            self.group_columns != self.split_strategy.group_columns
        ):
            raise ValueError("dataset snapshot group_columns must match split strategy")
        return self

    @property
    def split_ref_map(self) -> dict[str, str]:
        return {record.split_name: record.split_ref for record in self.split_refs}

    @property
    def split_spec(self) -> dict[str, object]:
        spec: dict[str, object] = {
            "strategy": self.split_strategy.strategy,
            "split_column": self.split_strategy.split_column,
            "method_profile_ref": self.split_strategy.method_profile_ref,
            "seed": self.split_strategy.seed,
            "split_refs": self.split_ref_map,
        }
        if self.group_columns:
            spec["group_columns"] = list(self.group_columns)
        return spec


def freeze_dataset_snapshot(request: DatasetFreezeRequest) -> DatasetSnapshot:
    request = DatasetFreezeRequest.model_validate(request.model_dump())
    source_path = Path(request.source_path)
    if not source_path.is_file():
        raise ValueError("source_path must reference an existing dataset file")

    return _freeze_dataset_content(request, source_path.read_bytes())


def _freeze_dataset_content(request: DatasetFreezeRequest, content: bytes) -> DatasetSnapshot:
    """Shared validation path for existing CSVs and not-yet-written derivations."""
    source_path = Path(request.source_path)
    content_hash = hashlib.sha256(content).hexdigest()
    rows, fieldnames = _read_csv_rows(content)
    _validate_supported_split_strategy(request.split_strategy)
    _validate_dataset_columns(request, fieldnames)
    label_provenance: tuple[DatasetLabelProvenance, ...] = ()
    if request.feature_recipe.target_column == TARGET_COLUMN or request.electrochemical_policy:
        if request.electrochemical_policy is None:
            raise ValueError("electrochemical target requires an explicit electrochemical_policy")
        if request.feature_recipe.target_column != TARGET_COLUMN:
            raise ValueError("electrochemical policy requires reaction_free_energy_ev target")
        label_provenance = validate_electrochemical_rows(
            rows,
            policy=request.electrochemical_policy,
            source_refs=request.source_refs,
            group_columns=_effective_group_columns(request),
            feature_columns=request.feature_recipe.feature_columns,
        )
    leakage_checks = _build_leakage_checks(request, rows, label_provenance)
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
        group_columns=_effective_group_columns(request),
        electrochemical_policy=request.electrochemical_policy,
        label_provenance=label_provenance,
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


def validate_frozen_dataset_snapshot(snapshot: DatasetSnapshot) -> DatasetSnapshot:
    """Re-read and re-freeze the local source before downstream consumption.

    No cached success flag substitutes for the bytes and complete snapshot.
    Missing/moved files require an explicit new freeze, not a silent fallback.
    """
    snapshot = DatasetSnapshot.model_validate(snapshot.model_dump())
    paths = {record.source_path for record in snapshot.source_hashes}
    if len(paths) != 1:
        raise ValueError("dataset snapshot must bind exactly one CSV source path")
    current = freeze_dataset_snapshot(
        DatasetFreezeRequest(
            dataset_id=snapshot.dataset_id,
            source_path=next(iter(paths)),
            source_refs=snapshot.source_refs,
            split_strategy=snapshot.split_strategy,
            feature_recipe=snapshot.feature_recipe,
            row_identity_columns=snapshot.group_columns,
            electrochemical_policy=snapshot.electrochemical_policy,
        )
    )
    if current != snapshot:
        raise ValueError("dataset snapshot content, groups or provenance drift")
    return current


def _require_immutable_tuple(value: object, field_name: str, info: ValidationInfo) -> object:
    if info.mode == "json" and isinstance(value, list):
        return tuple(value)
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
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    fieldnames = tuple(reader.fieldnames or ())
    rows = list(reader)
    if not fieldnames or not rows:
        raise ValueError("dataset must include a CSV header and at least one row")
    if any(not name.strip() for name in fieldnames) or len(set(fieldnames)) != len(fieldnames):
        raise ValueError("dataset CSV header must contain unique non-empty column names")
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError("dataset CSV rows must match the header width")
    return rows, fieldnames


def _validate_supported_split_strategy(strategy: SplitStrategySpec) -> None:
    if strategy.strategy != "fixed_column":
        raise MlQualificationBoundaryError(f"unsupported_split_strategy: {strategy.strategy}")


def _validate_dataset_columns(
    request: DatasetFreezeRequest,
    fieldnames: tuple[str, ...],
) -> None:
    available = set(fieldnames)
    target_column = request.feature_recipe.target_column
    feature_columns = set(request.feature_recipe.feature_columns)
    split_column = request.split_strategy.split_column
    group_columns = set(_effective_group_columns(request))
    missing_columns = sorted(
        {target_column, split_column, *feature_columns, *group_columns} - available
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
    if group_columns & feature_columns:
        raise MlQualificationBoundaryError("group_column_leakage: group columns cannot be features")


def _build_leakage_checks(
    request: DatasetFreezeRequest,
    rows: list[dict[str, str]],
    label_provenance: tuple[DatasetLabelProvenance, ...],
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
    group_columns = _effective_group_columns(request)
    if group_columns:
        _reject_cross_split_group_leakage(request, rows, group_columns, label_provenance)
        checks.append(
            LeakageCheckRecord(
                check_id="group_not_cross_split",
                status="pass",
                message="configured group columns do not cross split partitions",
            )
        )
        if label_provenance and "structure_identity_refs" in group_columns:
            checks.append(
                LeakageCheckRecord(
                    check_id=_STRUCTURE_MEMBER_CHECK_ID,
                    status="pass",
                    message="each declared electrochemical structure member stays in one partition",
                )
            )
    return tuple(checks)


def _effective_group_columns(request: DatasetFreezeRequest) -> tuple[str, ...]:
    """Prefer explicit split groups while retaining the older identity API."""
    return request.split_strategy.group_columns or request.row_identity_columns


def _reject_cross_split_group_leakage(
    request: DatasetFreezeRequest,
    rows: list[dict[str, str]],
    group_columns: tuple[str, ...],
    label_provenance: tuple[DatasetLabelProvenance, ...],
) -> None:
    for column in group_columns:
        group_splits: dict[str, set[str]] = {}
        for index, row in enumerate(rows):
            # This domain list has already been checked against the label's
            # states and hashes. Shared members must stay together even when
            # complete lists differ. Other columns retain scalar semantics.
            groups = (
                label_provenance[index].structure_identity_refs
                if label_provenance and column == "structure_identity_refs"
                else (row[column],)
            )
            split_name = row[request.split_strategy.split_column].strip()
            for raw_group in groups:
                group = raw_group.strip()
                if not group:
                    raise ValueError("group column values must be non-empty")
                group_splits.setdefault(group, set()).add(split_name)
        leaked = {
            group: sorted(splits) for group, splits in group_splits.items() if len(splits) > 1
        }
        if leaked:
            first_group = sorted(leaked)[0]
            raise MlQualificationBoundaryError(
                "split_leakage: group appears in multiple split partitions "
                f"({column}={first_group!r}: {', '.join(leaked[first_group])})"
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
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
