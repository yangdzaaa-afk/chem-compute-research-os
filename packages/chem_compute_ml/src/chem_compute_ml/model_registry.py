"""ML model artifact registry adapter boundary.

This module provides lightweight registry adapter for model artifacts, feature schemas,
training configs, dataset/metric/storage refs without assuming a specific external
registry is always present. Future integration tasks may add optional adapters to
external registries like MLflow, W&B, DVC, etc.
"""

from __future__ import annotations

from typing import Any

from chem_compute_core.contracts import ClaimEligibility, EvidenceLevel
from pydantic import BaseModel, Field, field_validator, model_validator

from chem_compute_ml.task_families import (
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    require_non_empty,
)


class ModelArtifactRecord(BaseModel):
    """Model artifact registration record.

    Records model binary/checkpoint artifact with content hash, storage location,
    serialization format, and evidence ceiling. Does not assume external registry
    presence.
    """

    artifact_id: str
    model_family: str
    model_artifact_ref: str
    storage_ref: str
    serialization_format: str
    content_hash_algorithm: str = "sha256"
    content_hash: str
    byte_size: int = Field(ge=0)
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    metadata: dict[str, Any] = Field(default_factory=dict)
    registry_write_permitted: bool = False
    external_registry_ref: str | None = None

    @field_validator("content_hash")
    @classmethod
    def validate_content_hash(cls, content_hash: str) -> str:
        if len(content_hash) != 64 or any(
            char not in "0123456789abcdefABCDEF" for char in content_hash
        ):
            raise ValueError("content_hash must be 64 hexadecimal characters for sha256")
        return content_hash.lower()

    @model_validator(mode="after")
    def enforce_registry_boundary(self) -> ModelArtifactRecord:
        require_non_empty(self.artifact_id, "artifact_id")
        require_non_empty(self.model_family, "model_family")
        require_non_empty(self.model_artifact_ref, "model_artifact_ref")
        require_non_empty(self.storage_ref, "storage_ref")
        require_non_empty(self.serialization_format, "serialization_format")
        require_non_empty(self.content_hash, "content_hash")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError("Model artifact record cannot permit registry writes")
        if self.evidence_level not in {EvidenceLevel.DRY_RUN, EvidenceLevel.FIXTURE}:
            raise MlQualificationBoundaryError(
                "Model artifact record evidence must remain dry_run or fixture"
            )
        if self.qualification_ceiling not in {
            ClaimEligibility.ENGINEERING_VALIDATION,
            ClaimEligibility.INTERNAL_REVIEW,
        }:
            raise MlQualificationBoundaryError(
                "Model artifact record ceiling cannot exceed internal_review"
            )
        return self


class FeatureSchemaRecord(BaseModel):
    """Feature schema registration record.

    Records feature column names, target column, excluded columns, and data types
    for reproducibility and validation.
    """

    schema_id: str
    feature_columns: tuple[str, ...] = Field(min_length=1)
    target_column: str
    excluded_columns: tuple[str, ...] = Field(default_factory=tuple)
    feature_dtypes: dict[str, str] = Field(default_factory=dict)
    target_dtype: str | None = None
    feature_recipe_ref: str
    source_refs: tuple[str, ...] = Field(min_length=1)
    registry_write_permitted: bool = False

    @field_validator("feature_columns", "excluded_columns", "source_refs", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise MlQualificationBoundaryError(
                "feature_columns/excluded_columns/source_refs must be immutable tuples"
            )
        return value

    @model_validator(mode="after")
    def validate_schema(self) -> FeatureSchemaRecord:
        require_non_empty(self.schema_id, "schema_id")
        require_non_empty(self.target_column, "target_column")
        require_non_empty(self.feature_recipe_ref, "feature_recipe_ref")
        if len(self.feature_columns) == 0:
            raise MlQualificationBoundaryError("feature_columns cannot be empty")
        if len(self.source_refs) == 0:
            raise MlQualificationBoundaryError("source_refs cannot be empty")
        if self.target_column in self.feature_columns:
            raise MlQualificationBoundaryError("target_column cannot appear in feature_columns")
        if self.target_column in self.excluded_columns:
            raise MlQualificationBoundaryError("target_column cannot appear in excluded_columns")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError("Feature schema record cannot permit registry writes")
        return self


class TrainingConfigRecord(BaseModel):
    """Training configuration registration record.

    Records hyperparameters, resource profile, stop conditions, and random seed
    for reproducibility.
    """

    config_id: str
    model_family: str
    hyperparameters: dict[str, Any] = Field(min_length=1)
    resource_profile_ref: str
    stop_condition_refs: tuple[str, ...] = Field(min_length=1)
    random_seed: int = Field(ge=0)
    training_preview_ref: str
    source_refs: tuple[str, ...] = Field(min_length=1)
    registry_write_permitted: bool = False

    @field_validator("stop_condition_refs", "source_refs", mode="before")
    @classmethod
    def require_immutable_refs(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise MlQualificationBoundaryError(
                "stop_condition_refs/source_refs must be immutable tuples"
            )
        return value

    @model_validator(mode="after")
    def validate_config(self) -> TrainingConfigRecord:
        require_non_empty(self.config_id, "config_id")
        require_non_empty(self.model_family, "model_family")
        require_non_empty(self.resource_profile_ref, "resource_profile_ref")
        require_non_empty(self.training_preview_ref, "training_preview_ref")
        if len(self.hyperparameters) == 0:
            raise MlQualificationBoundaryError("hyperparameters cannot be empty")
        if len(self.stop_condition_refs) == 0:
            raise MlQualificationBoundaryError("stop_condition_refs cannot be empty")
        if len(self.source_refs) == 0:
            raise MlQualificationBoundaryError("source_refs cannot be empty")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError("Training config record cannot permit registry writes")
        return self


class DatasetReferenceRecord(BaseModel):
    """Dataset reference registration record.

    Records dataset snapshot ref, split refs, content hashes, and row counts
    for reproducibility and leakage prevention.
    """

    dataset_ref_id: str
    dataset_snapshot_ref: str
    split_refs: tuple[str, ...] = Field(min_length=1)
    content_hash_algorithm: str = "sha256"
    schema_hash: str
    row_order_hash: str
    split_row_counts: dict[str, int] = Field(min_length=1)
    leakage_check_refs: tuple[str, ...] = Field(default_factory=tuple)
    source_hash_refs: tuple[str, ...] = Field(min_length=1)
    registry_write_permitted: bool = False

    @field_validator("split_refs", "leakage_check_refs", "source_hash_refs", mode="before")
    @classmethod
    def require_immutable_ref_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise MlQualificationBoundaryError(
                "split_refs/leakage_check_refs/source_hash_refs must be immutable tuples"
            )
        return value

    @model_validator(mode="after")
    def validate_dataset_ref(self) -> DatasetReferenceRecord:
        require_non_empty(self.dataset_ref_id, "dataset_ref_id")
        require_non_empty(self.dataset_snapshot_ref, "dataset_snapshot_ref")
        require_non_empty(self.schema_hash, "schema_hash")
        require_non_empty(self.row_order_hash, "row_order_hash")
        if len(self.split_refs) == 0:
            raise MlQualificationBoundaryError("split_refs cannot be empty")
        if len(self.split_row_counts) == 0:
            raise MlQualificationBoundaryError("split_row_counts cannot be empty")
        if len(self.source_hash_refs) == 0:
            raise MlQualificationBoundaryError("source_hash_refs cannot be empty")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "Dataset reference record cannot permit registry writes"
            )
        return self


class MetricReferenceRecord(BaseModel):
    """Metric reference registration record.

    Records metric evidence refs, observed values, target values, and split names
    for evaluation tracking.
    """

    metric_ref_id: str
    metric_evidence_refs: tuple[str, ...] = Field(min_length=1)
    metric_name: str
    split_name: str
    observed_value: float
    target_value: float | None = None
    direction: str | None = None
    meets_target: bool | None = None
    deterministic: bool = True
    source_refs: tuple[str, ...] = Field(min_length=1)
    registry_write_permitted: bool = False

    @field_validator("metric_evidence_refs", "source_refs", mode="before")
    @classmethod
    def require_immutable_metric_refs(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise MlQualificationBoundaryError(
                "metric_evidence_refs/source_refs must be immutable tuples"
            )
        return value

    @model_validator(mode="after")
    def validate_metric_ref(self) -> MetricReferenceRecord:
        require_non_empty(self.metric_ref_id, "metric_ref_id")
        require_non_empty(self.metric_name, "metric_name")
        require_non_empty(self.split_name, "split_name")
        if len(self.metric_evidence_refs) == 0:
            raise MlQualificationBoundaryError("metric_evidence_refs cannot be empty")
        if len(self.source_refs) == 0:
            raise MlQualificationBoundaryError("source_refs cannot be empty")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "Metric reference record cannot permit registry writes"
            )
        return self


class StorageReferenceRecord(BaseModel):
    """Storage reference registration record.

    Records object store location, artifact roles, content hashes, and byte sizes
    for artifact tracking.
    """

    storage_ref_id: str
    storage_location: str
    artifact_refs: tuple[str, ...] = Field(min_length=1)
    artifact_roles: tuple[str, ...] = Field(min_length=1)
    content_hashes: tuple[str, ...] = Field(min_length=1)
    byte_sizes: tuple[int, ...] = Field(min_length=1)
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    registry_write_permitted: bool = False

    @field_validator(
        "artifact_refs", "artifact_roles", "content_hashes", "byte_sizes", mode="before"
    )
    @classmethod
    def require_immutable_storage_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise MlQualificationBoundaryError(
                "artifact_refs/artifact_roles/content_hashes/byte_sizes must be immutable tuples"
            )
        return value

    @model_validator(mode="after")
    def validate_storage_ref(self) -> StorageReferenceRecord:
        require_non_empty(self.storage_ref_id, "storage_ref_id")
        require_non_empty(self.storage_location, "storage_location")
        if len(self.artifact_refs) == 0:
            raise MlQualificationBoundaryError("artifact_refs cannot be empty")
        if len(self.artifact_roles) == 0:
            raise MlQualificationBoundaryError("artifact_roles cannot be empty")
        if len(self.content_hashes) == 0:
            raise MlQualificationBoundaryError("content_hashes cannot be empty")
        if len(self.byte_sizes) == 0:
            raise MlQualificationBoundaryError("byte_sizes cannot be empty")
        if len(self.artifact_refs) != len(self.artifact_roles):
            raise MlQualificationBoundaryError(
                "artifact_refs and artifact_roles must have same length"
            )
        if len(self.artifact_refs) != len(self.content_hashes):
            raise MlQualificationBoundaryError(
                "artifact_refs and content_hashes must have same length"
            )
        if len(self.artifact_refs) != len(self.byte_sizes):
            raise MlQualificationBoundaryError("artifact_refs and byte_sizes must have same length")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "Storage reference record cannot permit registry writes"
            )
        if self.evidence_level not in {EvidenceLevel.DRY_RUN, EvidenceLevel.FIXTURE}:
            raise MlQualificationBoundaryError(
                "Storage reference evidence must remain dry_run or fixture"
            )
        return self


class ModelRegistryPackage(BaseModel):
    """Complete model registry package assembling all registry records.

    Bundles model artifact, feature schema, training config, dataset refs,
    metric refs, and storage refs into one registry package with evidence ceiling.
    """

    package_id: str
    model_artifact: ModelArtifactRecord
    feature_schema: FeatureSchemaRecord
    training_config: TrainingConfigRecord
    dataset_reference: DatasetReferenceRecord
    metric_references: tuple[MetricReferenceRecord, ...] = Field(min_length=1)
    storage_references: tuple[StorageReferenceRecord, ...] = Field(min_length=1)
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    registry_write_permitted: bool = False
    promotion_permitted: bool = False
    limitations: tuple[str, ...] = Field(
        default_factory=lambda: (
            "Registry package does not prove real training execution",
            "No external registry integration",
            "No model serving or deployment capability",
        )
    )

    @field_validator("metric_references", "storage_references", "limitations", mode="before")
    @classmethod
    def require_immutable_package_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise MlQualificationBoundaryError(
                "metric_references/storage_references/limitations must be immutable tuples"
            )
        return value

    @model_validator(mode="after")
    def enforce_package_boundary(self) -> ModelRegistryPackage:
        require_non_empty(self.package_id, "package_id")
        if len(self.metric_references) == 0:
            raise MlQualificationBoundaryError("metric_references cannot be empty")
        if len(self.storage_references) == 0:
            raise MlQualificationBoundaryError("storage_references cannot be empty")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError("Model registry package cannot permit registry writes")
        if self.promotion_permitted:
            raise MlForbiddenSideEffectError("Model registry package cannot permit model promotion")
        if self.evidence_level not in {EvidenceLevel.DRY_RUN, EvidenceLevel.FIXTURE}:
            raise MlQualificationBoundaryError(
                "Model registry package evidence must remain dry_run or fixture"
            )
        if self.qualification_ceiling not in {
            ClaimEligibility.ENGINEERING_VALIDATION,
            ClaimEligibility.INTERNAL_REVIEW,
        }:
            raise MlQualificationBoundaryError(
                "Model registry package ceiling cannot exceed internal_review"
            )
        # Verify model artifact ceiling matches package ceiling
        if self.model_artifact.qualification_ceiling != self.qualification_ceiling:
            raise MlQualificationBoundaryError("Model artifact ceiling must match package ceiling")
        # Verify model artifact evidence level matches package evidence level
        if self.model_artifact.evidence_level != self.evidence_level:
            raise MlQualificationBoundaryError(
                "Model artifact evidence level must match package evidence level"
            )
        return self


def create_model_registry_package(
    *,
    package_id: str,
    model_artifact: ModelArtifactRecord,
    feature_schema: FeatureSchemaRecord,
    training_config: TrainingConfigRecord,
    dataset_reference: DatasetReferenceRecord,
    metric_references: tuple[MetricReferenceRecord, ...],
    storage_references: tuple[StorageReferenceRecord, ...],
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN,
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION,
) -> ModelRegistryPackage:
    """Create a model registry package from individual records.

    Args:
        package_id: Unique package identifier
        model_artifact: Model artifact record
        feature_schema: Feature schema record
        training_config: Training configuration record
        dataset_reference: Dataset reference record
        metric_references: Tuple of metric reference records
        storage_references: Tuple of storage reference records
        evidence_level: Evidence level (default DRY_RUN)
        qualification_ceiling: Qualification ceiling (default ENGINEERING_VALIDATION)

    Returns:
        ModelRegistryPackage with all records assembled

    Raises:
        MlQualificationBoundaryError: If validation fails
        MlForbiddenSideEffectError: If side effects are attempted
    """
    return ModelRegistryPackage(
        package_id=package_id,
        model_artifact=model_artifact,
        feature_schema=feature_schema,
        training_config=training_config,
        dataset_reference=dataset_reference,
        metric_references=metric_references,
        storage_references=storage_references,
        evidence_level=evidence_level,
        qualification_ceiling=qualification_ceiling,
    )
