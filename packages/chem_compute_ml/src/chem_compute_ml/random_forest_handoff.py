"""Read-only handoff of archived errors to original registry/ranking contracts.

The planned output reference remains unchanged in the archive. A separate,
explicit binding resolves it to a verified stored model in a new result preview.
Registry records are engineering review data, never an external registry write
or proof of training, inference, calibrated uncertainty or scientific fitness.
"""

from __future__ import annotations

from hashlib import sha256
from typing import Any, Literal

from chem_compute_core.contracts import ClaimEligibility, EvidenceLevel
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core import ArtifactStore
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
from chem_compute_ml.random_forest_archive import MlRecoveredRandomForestArchive
from chem_compute_ml.random_forest_validation import (
    MlRandomForestValidationReceipt,
    _canonical,
    _validated_validation_context,
)
from chem_compute_ml.training_preview import (
    MlTrainingEvaluationPreview,
    MlTrainingEvaluationPreviewRequest,
    compile_ml_training_evaluation_preview,
)


class _HandoffModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlRandomForestHandoffRequest(_HandoffModel):
    contract_version: Literal["chem_compute_ml.random_forest_handoff.v1"]
    request_id: str = Field(min_length=1)
    validation_receipt: MlRandomForestValidationReceipt

    @model_validator(mode="after")
    def check_reference(self) -> MlRandomForestHandoffRequest:
        if self.request_id != self.request_id.strip():
            raise ValueError("handoff request reference must be trimmed")
        return self


class MlRandomForestModelBinding(_HandoffModel):
    """Observed identity mapping; no change to the original training request."""

    archive_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    planned_output_contract_id: str
    planned_model_artifact_ref: str
    resolved_output_contract_id: str
    actual_model_artifact_ref: str


class MlRandomForestHandoffReceipt(_HandoffModel):
    contract_version: Literal["chem_compute_ml.random_forest_handoff_receipt.v1"] = (
        "chem_compute_ml.random_forest_handoff_receipt.v1"
    )
    request: MlRandomForestHandoffRequest
    model_binding: MlRandomForestModelBinding
    training_preview: MlTrainingEvaluationPreview
    registry_package: ModelRegistryPackage
    model_execution_verified: Literal[False] = False
    registry_write_performed: Literal[False] = False
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("model_execution_verified", "registry_write_performed", mode="before")
    @classmethod
    def check_unperformed(cls, value: Any) -> Any:
        if value is not False:
            raise ValueError("handoff cannot verify execution or perform registry writes")
        return value


def compile_ml_random_forest_handoff(
    request: MlRandomForestHandoffRequest,
    *,
    artifact_store: ArtifactStore,
) -> MlRandomForestHandoffReceipt:
    """Recompute archived errors and derive original registry/ranking input data.

    Read requests and budgets come from the validation receipt. Original sources
    and local artifacts must remain available. Nothing is written or loaded as
    an estimator; the caller may persist this JSON through the original store.
    """
    return _compile_handoff_context(request, artifact_store=artifact_store)[0]


def _compile_handoff_context(
    request: MlRandomForestHandoffRequest, *, artifact_store: ArtifactStore
) -> tuple[MlRandomForestHandoffReceipt, MlRecoveredRandomForestArchive]:
    """Keep the already verified model bytes for an explicit restoration caller."""
    # Revalidate native copied values before JSON normalization can hide drift.
    original_request = _canonical(request.model_dump(mode="json"))
    request = MlRandomForestHandoffRequest.model_validate(request.model_dump())
    if _canonical(request.model_dump(mode="json")) != original_request:
        raise ValueError("random forest handoff request normalization drift")
    validation, recovered = _validated_validation_context(
        request.validation_receipt, artifact_store=artifact_store
    )
    preparation = recovered.document.spec.training_request.manifest.request.training_preparation
    evaluation = validation.evaluation
    model = evaluation.request.model_artifact
    prediction = evaluation.request.prediction_artifact
    planned = preparation.model_output_contract
    resolved = planned.model_copy(
        update={
            "contract_id": f"{request.request_id}.observed-output",
            "model_artifact_ref": model.artifact_id,
        }
    )
    binding = MlRandomForestModelBinding(
        archive_sha256=validation.request.archive_request.expected_sha256,
        planned_output_contract_id=planned.contract_id,
        planned_model_artifact_ref=planned.model_artifact_ref,
        resolved_output_contract_id=resolved.contract_id,
        actual_model_artifact_ref=model.artifact_id,
    )
    sources = list(
        dict.fromkeys(
            (
                *preparation.source_refs,
                *evaluation.source_refs,
                f"ml.random-forest-validation.sha256.{validation.receipt_sha256}",
            )
        )
    )
    preview = compile_ml_training_evaluation_preview(
        MlTrainingEvaluationPreviewRequest.model_validate(
            {
                **preparation.model_dump(),
                "request_id": request.request_id,
                "model_output_contract": resolved,
                "metric_results": evaluation.metric_results,
                "prediction_evaluation": evaluation,
                "source_refs": sources,
            }
        )
    )
    snapshot = preparation.input_preview.dataset_snapshot
    recipe = snapshot.feature_recipe
    storage = tuple(
        StorageReferenceRecord(
            storage_ref_id=f"{request.request_id}.storage.{name}",
            storage_location=artifact.uri,
            artifact_refs=(artifact.artifact_id,),
            artifact_roles=(artifact.role,),
            content_hashes=(artifact.sha256,),
            byte_sizes=(artifact.byte_size,),
        )
        for name, artifact in (("model", model), ("prediction", prediction))
    )
    package = create_model_registry_package(
        package_id=f"{request.request_id}.registry-review",
        model_artifact=ModelArtifactRecord(
            artifact_id=model.artifact_id,
            model_family=preparation.model_family,
            model_artifact_ref=model.artifact_id,
            storage_ref=storage[0].storage_ref_id,
            serialization_format=planned.serialization_format,
            content_hash=model.sha256,
            byte_size=model.byte_size,
            metadata={
                "model_binding": binding.model_dump(mode="json"),
                "validation_receipt_sha256": validation.receipt_sha256,
                "training_run_id": evaluation.request.training_run_id,
                "training_profile_ref": evaluation.request.training_profile_ref,
                "model_execution_verified": False,
            },
        ),
        feature_schema=FeatureSchemaRecord(
            schema_id=f"{request.request_id}.feature-schema",
            feature_columns=recipe.feature_columns,
            target_column=recipe.target_column,
            excluded_columns=recipe.excluded_columns,
            feature_recipe_ref=recipe.recipe_id,
            source_refs=recipe.source_refs,
        ),
        training_config=TrainingConfigRecord(
            config_id=f"{request.request_id}.training-config",
            model_family=preparation.model_family,
            hyperparameters=recovered.document.spec.training_request.manifest.request.parameters,
            resource_profile_ref=preparation.resource_profile.profile_id,
            stop_condition_refs=tuple(item.condition_id for item in preparation.stop_conditions),
            random_seed=preparation.resource_profile.random_seed,
            training_preview_ref=preview.preview_id,
            source_refs=tuple(sources),
        ),
        dataset_reference=DatasetReferenceRecord(
            dataset_ref_id=f"{request.request_id}.dataset",
            dataset_snapshot_ref=snapshot.dataset_id,
            split_refs=tuple(item.split_ref for item in snapshot.split_refs),
            schema_hash=snapshot.reproducibility.schema_hash,
            row_order_hash=snapshot.reproducibility.row_order_hash,
            split_row_counts={item.split_name: item.row_count for item in snapshot.split_refs},
            leakage_check_refs=tuple(item.check_id for item in snapshot.leakage_checks),
            source_hash_refs=snapshot.reproducibility.source_hash_refs,
        ),
        metric_references=tuple(
            MetricReferenceRecord(
                metric_ref_id=item.evidence_id,
                metric_evidence_refs=(item.evidence_id, evaluation.receipt_sha256),
                metric_name=item.metric_name,
                split_name=item.split_name,
                observed_value=item.observed_value,
                target_value=item.target_value,
                direction=item.direction,
                meets_target=item.meets_target,
                deterministic=item.deterministic,
                source_refs=tuple(dict.fromkeys((item.source_ref, *evaluation.source_refs))),
            )
            for item in preview.metric_evidence
        ),
        storage_references=storage,
        # This is an engineering review package. DRY_RUN describes its authority,
        # not the origin or authenticity of the declared model execution.
        evidence_level=EvidenceLevel.DRY_RUN,
        qualification_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
    )
    payload = {
        "contract_version": "chem_compute_ml.random_forest_handoff_receipt.v1",
        "request": request.model_dump(mode="json"),
        "model_binding": binding.model_dump(mode="json"),
        "training_preview": preview.model_dump(mode="json"),
        "registry_package": package.model_dump(mode="json"),
        "model_execution_verified": False,
        "registry_write_performed": False,
    }
    receipt = MlRandomForestHandoffReceipt.model_validate(
        {
            **payload,
            "request": request,
            "model_binding": binding,
            "training_preview": preview,
            "registry_package": package,
            "receipt_sha256": sha256(_canonical(payload)).hexdigest(),
        }
    )
    return receipt, recovered


def validate_ml_random_forest_handoff_receipt(
    receipt: MlRandomForestHandoffReceipt,
    *,
    artifact_store: ArtifactStore,
) -> MlRandomForestHandoffReceipt:
    """Rebuild the complete mapping/package/preview after re-reading all sources."""
    return _validated_handoff_context(receipt, artifact_store=artifact_store)[0]


def _validated_handoff_context(
    receipt: MlRandomForestHandoffReceipt, *, artifact_store: ArtifactStore
) -> tuple[MlRandomForestHandoffReceipt, MlRecoveredRandomForestArchive]:
    original = _canonical(receipt.model_dump(mode="json"))
    receipt = MlRandomForestHandoffReceipt.model_validate(receipt.model_dump())
    replayed, recovered = _compile_handoff_context(receipt.request, artifact_store=artifact_store)
    if _canonical(replayed.model_dump(mode="json")) != original:
        raise ValueError("random forest handoff receipt drift")
    return replayed, recovered
