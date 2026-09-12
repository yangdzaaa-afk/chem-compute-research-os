"""Test ML model artifact registry adapter boundary."""

import pytest
from chem_compute_core.contracts import ClaimEligibility, EvidenceLevel
from chem_compute_ml.model_registry import (
    DatasetReferenceRecord,
    FeatureSchemaRecord,
    MetricReferenceRecord,
    ModelArtifactRecord,
    ModelRegistryPackage,
    StorageReferenceRecord,
    TrainingConfigRecord,
    create_model_registry_package,
)
from pydantic import ValidationError


def test_model_artifact_record_round_trip():
    """Test model artifact record creation and validation with evidence ceiling."""
    artifact = ModelArtifactRecord(
        artifact_id="model-001",
        model_family="random_forest",
        model_artifact_ref="artifact://models/rf_001",
        storage_ref="storage://models/rf_001.pkl",
        serialization_format="pickle",
        content_hash="a" * 64,
        byte_size=1024,
        evidence_level=EvidenceLevel.DRY_RUN,
        qualification_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
    )

    assert artifact.artifact_id == "model-001"
    assert artifact.model_family == "random_forest"
    assert artifact.content_hash == "a" * 64
    assert artifact.byte_size == 1024
    assert artifact.evidence_level == EvidenceLevel.DRY_RUN
    assert artifact.qualification_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert artifact.registry_write_permitted is False
    assert artifact.external_registry_ref is None


def test_model_artifact_record_rejects_registry_write():
    """Test model artifact record rejects registry write permission."""
    with pytest.raises(ValidationError, match="cannot permit registry writes"):
        ModelArtifactRecord(
            artifact_id="model-001",
            model_family="random_forest",
            model_artifact_ref="artifact://models/rf_001",
            storage_ref="storage://models/rf_001.pkl",
            serialization_format="pickle",
            content_hash="a" * 64,
            byte_size=1024,
            registry_write_permitted=True,
        )


def test_model_artifact_record_rejects_high_evidence():
    """Test model artifact record rejects evidence levels beyond dry_run/fixture."""
    with pytest.raises(ValidationError, match="evidence must remain dry_run or fixture"):
        ModelArtifactRecord(
            artifact_id="model-001",
            model_family="random_forest",
            model_artifact_ref="artifact://models/rf_001",
            storage_ref="storage://models/rf_001.pkl",
            serialization_format="pickle",
            content_hash="a" * 64,
            byte_size=1024,
            evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        )


def test_feature_schema_record_round_trip():
    """Test feature schema record creation and validation."""
    schema = FeatureSchemaRecord(
        schema_id="schema-001",
        feature_columns=("temp", "pressure", "volume"),
        target_column="energy",
        excluded_columns=("id", "timestamp"),
        feature_dtypes={"temp": "float64", "pressure": "float64", "volume": "float64"},
        target_dtype="float64",
        feature_recipe_ref="recipe://features/001",
        source_refs=("source://dataset/raw.csv",),
    )

    assert schema.schema_id == "schema-001"
    assert schema.feature_columns == ("temp", "pressure", "volume")
    assert schema.target_column == "energy"
    assert schema.excluded_columns == ("id", "timestamp")
    assert len(schema.feature_dtypes) == 3
    assert schema.registry_write_permitted is False


def test_feature_schema_rejects_target_in_features():
    """Test feature schema rejects target column appearing in features."""
    with pytest.raises(ValidationError, match="target_column cannot appear in feature_columns"):
        FeatureSchemaRecord(
            schema_id="schema-001",
            feature_columns=("temp", "energy"),
            target_column="energy",
            feature_recipe_ref="recipe://features/001",
            source_refs=("source://dataset/raw.csv",),
        )


def test_training_config_record_round_trip():
    """Test training config record creation and validation."""
    config = TrainingConfigRecord(
        config_id="config-001",
        model_family="random_forest",
        hyperparameters={"n_estimators": 100, "max_depth": 10},
        resource_profile_ref="profile://local_small",
        stop_condition_refs=("stop://walltime_limit",),
        random_seed=42,
        training_preview_ref="preview://training/001",
        source_refs=("source://config/001.yaml",),
    )

    assert config.config_id == "config-001"
    assert config.hyperparameters["n_estimators"] == 100
    assert config.random_seed == 42
    assert config.registry_write_permitted is False


def test_dataset_reference_record_round_trip():
    """Test dataset reference record creation and validation."""
    dataset_ref = DatasetReferenceRecord(
        dataset_ref_id="dataset-ref-001",
        dataset_snapshot_ref="snapshot://dataset/001",
        split_refs=("split://train", "split://val", "split://test"),
        schema_hash="b" * 64,
        row_order_hash="c" * 64,
        split_row_counts={"train": 800, "val": 100, "test": 100},
        source_hash_refs=("hash://source/001",),
    )

    assert dataset_ref.dataset_ref_id == "dataset-ref-001"
    assert len(dataset_ref.split_refs) == 3
    assert dataset_ref.split_row_counts["train"] == 800
    assert dataset_ref.registry_write_permitted is False


def test_metric_reference_record_round_trip():
    """Test metric reference record creation and validation."""
    metric_ref = MetricReferenceRecord(
        metric_ref_id="metric-ref-001",
        metric_evidence_refs=("evidence://metric/rmse/001",),
        metric_name="rmse",
        split_name="val",
        observed_value=0.15,
        target_value=0.20,
        direction="lower_is_better",
        meets_target=True,
        source_refs=("source://evaluation/001",),
    )

    assert metric_ref.metric_ref_id == "metric-ref-001"
    assert metric_ref.metric_name == "rmse"
    assert metric_ref.observed_value == 0.15
    assert metric_ref.meets_target is True
    assert metric_ref.registry_write_permitted is False


def test_storage_reference_record_round_trip():
    """Test storage reference record creation and validation."""
    storage_ref = StorageReferenceRecord(
        storage_ref_id="storage-ref-001",
        storage_location="s3://models/experiment-001/",
        artifact_refs=("artifact://model.pkl", "artifact://metrics.json"),
        artifact_roles=("model_checkpoint", "evaluation_metrics"),
        content_hashes=("d" * 64, "e" * 64),
        byte_sizes=(1024, 256),
    )

    assert storage_ref.storage_ref_id == "storage-ref-001"
    assert len(storage_ref.artifact_refs) == 2
    assert storage_ref.artifact_roles[0] == "model_checkpoint"
    assert storage_ref.registry_write_permitted is False


def test_storage_reference_rejects_mismatched_lengths():
    """Test storage reference rejects mismatched tuple lengths."""
    with pytest.raises(ValidationError, match="must have same length"):
        StorageReferenceRecord(
            storage_ref_id="storage-ref-001",
            storage_location="s3://models/experiment-001/",
            artifact_refs=("artifact://model.pkl",),
            artifact_roles=("model_checkpoint", "extra_role"),
            content_hashes=("d" * 64,),
            byte_sizes=(1024,),
        )


def test_model_registry_package_round_trip():
    """Test complete model registry package assembly with all records."""
    # Create all required records
    model_artifact = ModelArtifactRecord(
        artifact_id="model-001",
        model_family="random_forest",
        model_artifact_ref="artifact://models/rf_001",
        storage_ref="storage://models/rf_001.pkl",
        serialization_format="pickle",
        content_hash="a" * 64,
        byte_size=1024,
        evidence_level=EvidenceLevel.DRY_RUN,
        qualification_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
    )

    feature_schema = FeatureSchemaRecord(
        schema_id="schema-001",
        feature_columns=("temp", "pressure"),
        target_column="energy",
        feature_recipe_ref="recipe://features/001",
        source_refs=("source://dataset/raw.csv",),
    )

    training_config = TrainingConfigRecord(
        config_id="config-001",
        model_family="random_forest",
        hyperparameters={"n_estimators": 100},
        resource_profile_ref="profile://local_small",
        stop_condition_refs=("stop://walltime_limit",),
        random_seed=42,
        training_preview_ref="preview://training/001",
        source_refs=("source://config/001.yaml",),
    )

    dataset_reference = DatasetReferenceRecord(
        dataset_ref_id="dataset-ref-001",
        dataset_snapshot_ref="snapshot://dataset/001",
        split_refs=("split://train", "split://val"),
        schema_hash="b" * 64,
        row_order_hash="c" * 64,
        split_row_counts={"train": 800, "val": 200},
        source_hash_refs=("hash://source/001",),
    )

    metric_references = (
        MetricReferenceRecord(
            metric_ref_id="metric-ref-001",
            metric_evidence_refs=("evidence://metric/rmse/001",),
            metric_name="rmse",
            split_name="val",
            observed_value=0.15,
            source_refs=("source://evaluation/001",),
        ),
    )

    storage_references = (
        StorageReferenceRecord(
            storage_ref_id="storage-ref-001",
            storage_location="s3://models/experiment-001/",
            artifact_refs=("artifact://model.pkl",),
            artifact_roles=("model_checkpoint",),
            content_hashes=("d" * 64,),
            byte_sizes=(1024,),
        ),
    )

    # Create package using factory function
    package = create_model_registry_package(
        package_id="package-001",
        model_artifact=model_artifact,
        feature_schema=feature_schema,
        training_config=training_config,
        dataset_reference=dataset_reference,
        metric_references=metric_references,
        storage_references=storage_references,
    )

    # Verify package assembly
    assert package.package_id == "package-001"
    assert package.model_artifact.artifact_id == "model-001"
    assert package.feature_schema.schema_id == "schema-001"
    assert package.training_config.config_id == "config-001"
    assert package.dataset_reference.dataset_ref_id == "dataset-ref-001"
    assert len(package.metric_references) == 1
    assert len(package.storage_references) == 1
    assert package.evidence_level == EvidenceLevel.DRY_RUN
    assert package.qualification_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert package.registry_write_permitted is False
    assert package.promotion_permitted is False
    assert len(package.limitations) == 3


def test_model_registry_package_enforces_ceiling_consistency():
    """Test package enforces model artifact ceiling matches package ceiling."""
    model_artifact = ModelArtifactRecord(
        artifact_id="model-001",
        model_family="random_forest",
        model_artifact_ref="artifact://models/rf_001",
        storage_ref="storage://models/rf_001.pkl",
        serialization_format="pickle",
        content_hash="a" * 64,
        byte_size=1024,
        evidence_level=EvidenceLevel.DRY_RUN,
        qualification_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
    )

    feature_schema = FeatureSchemaRecord(
        schema_id="schema-001",
        feature_columns=("temp",),
        target_column="energy",
        feature_recipe_ref="recipe://features/001",
        source_refs=("source://dataset/raw.csv",),
    )

    training_config = TrainingConfigRecord(
        config_id="config-001",
        model_family="random_forest",
        hyperparameters={"n_estimators": 100},
        resource_profile_ref="profile://local_small",
        stop_condition_refs=("stop://walltime_limit",),
        random_seed=42,
        training_preview_ref="preview://training/001",
        source_refs=("source://config/001.yaml",),
    )

    dataset_reference = DatasetReferenceRecord(
        dataset_ref_id="dataset-ref-001",
        dataset_snapshot_ref="snapshot://dataset/001",
        split_refs=("split://train",),
        schema_hash="b" * 64,
        row_order_hash="c" * 64,
        split_row_counts={"train": 800},
        source_hash_refs=("hash://source/001",),
    )

    metric_references = (
        MetricReferenceRecord(
            metric_ref_id="metric-ref-001",
            metric_evidence_refs=("evidence://metric/rmse/001",),
            metric_name="rmse",
            split_name="val",
            observed_value=0.15,
            source_refs=("source://evaluation/001",),
        ),
    )

    storage_references = (
        StorageReferenceRecord(
            storage_ref_id="storage-ref-001",
            storage_location="s3://models/experiment-001/",
            artifact_refs=("artifact://model.pkl",),
            artifact_roles=("model_checkpoint",),
            content_hashes=("d" * 64,),
            byte_sizes=(1024,),
        ),
    )

    # Try to create package with mismatched ceiling
    with pytest.raises(ValidationError, match="Model artifact ceiling must match package ceiling"):
        ModelRegistryPackage(
            package_id="package-001",
            model_artifact=model_artifact,
            feature_schema=feature_schema,
            training_config=training_config,
            dataset_reference=dataset_reference,
            metric_references=metric_references,
            storage_references=storage_references,
            qualification_ceiling=ClaimEligibility.INTERNAL_REVIEW,
        )


def test_model_registry_package_rejects_promotion():
    """Test package rejects promotion permission."""
    model_artifact = ModelArtifactRecord(
        artifact_id="model-001",
        model_family="random_forest",
        model_artifact_ref="artifact://models/rf_001",
        storage_ref="storage://models/rf_001.pkl",
        serialization_format="pickle",
        content_hash="a" * 64,
        byte_size=1024,
    )

    feature_schema = FeatureSchemaRecord(
        schema_id="schema-001",
        feature_columns=("temp",),
        target_column="energy",
        feature_recipe_ref="recipe://features/001",
        source_refs=("source://dataset/raw.csv",),
    )

    training_config = TrainingConfigRecord(
        config_id="config-001",
        model_family="random_forest",
        hyperparameters={"n_estimators": 100},
        resource_profile_ref="profile://local_small",
        stop_condition_refs=("stop://walltime_limit",),
        random_seed=42,
        training_preview_ref="preview://training/001",
        source_refs=("source://config/001.yaml",),
    )

    dataset_reference = DatasetReferenceRecord(
        dataset_ref_id="dataset-ref-001",
        dataset_snapshot_ref="snapshot://dataset/001",
        split_refs=("split://train",),
        schema_hash="b" * 64,
        row_order_hash="c" * 64,
        split_row_counts={"train": 800},
        source_hash_refs=("hash://source/001",),
    )

    metric_references = (
        MetricReferenceRecord(
            metric_ref_id="metric-ref-001",
            metric_evidence_refs=("evidence://metric/rmse/001",),
            metric_name="rmse",
            split_name="val",
            observed_value=0.15,
            source_refs=("source://evaluation/001",),
        ),
    )

    storage_references = (
        StorageReferenceRecord(
            storage_ref_id="storage-ref-001",
            storage_location="s3://models/experiment-001/",
            artifact_refs=("artifact://model.pkl",),
            artifact_roles=("model_checkpoint",),
            content_hashes=("d" * 64,),
            byte_sizes=(1024,),
        ),
    )

    with pytest.raises(ValidationError, match="cannot permit model promotion"):
        ModelRegistryPackage(
            package_id="package-001",
            model_artifact=model_artifact,
            feature_schema=feature_schema,
            training_config=training_config,
            dataset_reference=dataset_reference,
            metric_references=metric_references,
            storage_references=storage_references,
            promotion_permitted=True,
        )
