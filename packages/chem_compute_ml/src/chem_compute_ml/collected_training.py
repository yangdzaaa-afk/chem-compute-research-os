"""Read collected archives through the engine without model loading or writes."""

from __future__ import annotations

from hashlib import sha256

from chem_compute_core.contracts import ArtifactBundle, ParsedResult
from chem_compute_core.local_engine_files import local_reference_path, verify_artifact_file

from chem_compute_ml.dataset_ops import _stable_hash
from chem_compute_ml.local_output import parse_metric_artifacts
from chem_compute_ml.prediction_evaluation import _bounded_read, _regression_metrics
from chem_compute_ml.random_forest_archive import _MEDIA_TYPE, _ROLE, _decode

_MAX_ARCHIVE_BYTES = 64_000_000


def parse_collected_ml_artifacts(bundle: ArtifactBundle) -> ParsedResult:
    """Reuse the original archive and frozen-source validators at collection.

    A single training archive must bind the complete bundle to its declared
    producer/run. Other JSON outputs retain the original reported-metric path.
    Hashes bind bytes, not executor authenticity. Element/byte budgets do not
    provide hard CPU/memory limits or a cross-source atomic snapshot.
    """
    bundle = ArtifactBundle.model_validate(bundle.model_dump())
    archives = [
        item for item in bundle.artifacts if item.role == _ROLE or item.media_type == _MEDIA_TYPE
    ]
    if not archives:
        return parse_metric_artifacts(bundle)
    if len(bundle.artifacts) > 128:
        raise ValueError("artifact_count_exceeds_128")
    if len(archives) != 1:
        raise ValueError("one_collected_training_archive_required")
    artifact = archives[0]
    if artifact.role != _ROLE or artifact.media_type != _MEDIA_TYPE:
        raise ValueError("collected_training_archive_role_or_media_mismatch")
    if (
        not artifact.artifact_id.strip()
        or not bundle.run_id.strip()
        or not artifact.producer_ref
        or artifact.producer_ref != artifact.producer_ref.strip()
        or any(
            item.producing_run_id != bundle.run_id or item.producer_ref != artifact.producer_ref
            for item in bundle.artifacts
        )
        or len({item.artifact_id for item in bundle.artifacts}) != len(bundle.artifacts)
    ):
        raise ValueError("collected_training_bundle_identity_mismatch")
    path = local_reference_path(artifact.uri)
    if artifact.byte_size > _MAX_ARCHIVE_BYTES or path.stat().st_size > _MAX_ARCHIVE_BYTES:
        raise ValueError("collected_training_archive_byte_budget_exceeded")
    verify_artifact_file(artifact)
    raw = _bounded_read(path, _MAX_ARCHIVE_BYTES)
    if len(raw) != artifact.byte_size or sha256(raw).hexdigest() != artifact.sha256:
        raise ValueError("collected_training_archive_changed_before_parsing")
    recovered = _decode(raw, _MAX_ARCHIVE_BYTES)
    spec = recovered.document.spec
    if spec.training_run_id != bundle.run_id or spec.producer_ref != artifact.producer_ref:
        raise ValueError("collected_training_archive_run_or_producer_mismatch")
    manifest = spec.training_request.manifest
    preparation = manifest.request.training_preparation
    if any(metric not in {"mae", "rmse"} for metric in preparation.metrics):
        raise ValueError("collected_training_requires_supported_regression_metrics")
    snapshot = preparation.input_preview.dataset_snapshot
    truth = dict(
        zip(recovered.data.validation.row_sha256, recovered.data.validation.targets, strict=True)
    )
    if not truth or len(truth) != len(recovered.data.validation.row_sha256):
        raise ValueError("collected_training_requires_unique_nonempty_validation_rows")
    predictions = {row.row_sha256: row.prediction for row in recovered.document.validation_rows}
    metrics = _regression_metrics(
        [abs(predictions[key] - truth[key]) for key in sorted(truth)], preparation.metrics
    )
    summary = {
        "artifact_ref": artifact.artifact_id,
        "source_sha256": artifact.sha256,
        "training_run_id": spec.training_run_id,
        "validation_run_id": spec.validation_run_id,
        "training_manifest_sha256": _stable_hash(manifest.model_dump(mode="json")),
        "dataset_ref": snapshot.dataset_id,
        "dataset_content_hash": snapshot.content_hash,
        "dataset_validation_sha256": _stable_hash(snapshot.model_dump(mode="json")),
        "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
        "feature_recipe_sha256": _stable_hash(snapshot.feature_recipe.model_dump(mode="json")),
        "group_columns": list(recovered.data.group_columns),
        "validation_row_sha256": list(recovered.data.validation.row_sha256),
        "validation_sample_count": len(truth),
        "split_name": "validation",
        "planned_model_ref": preparation.model_output_contract.model_artifact_ref,
        "embedded_model_sha256": recovered.document.model_sha256,
        "training_profile_ref": preparation.training_profile_ref,
        "evaluation_profile_ref": spec.evaluation_profile_ref,
        "source_refs": list(dict.fromkeys((*snapshot.source_refs, artifact.artifact_id))),
        "metrics": metrics,
        "metric_origin": "recomputed_archived_validation_predictions",
        "model_execution_verified": False,
        "qualification_ceiling": "engineering_validation_only",
    }
    reported = []
    for item in bundle.artifacts:
        if item is artifact:
            continue
        other_path = verify_artifact_file(item)
        if other_path.suffix.lower() == ".json":
            reported.append(item)
    files, refs = [], [artifact.artifact_id]
    if reported:
        parsed = parse_metric_artifacts(ArtifactBundle(run_id=bundle.run_id, artifacts=reported))
        files, refs = parsed.data["files"], [*refs, *parsed.artifact_refs]
    return ParsedResult(
        task_id=artifact.producer_ref,
        parser_id="ml.collected_training.v1",
        data={"files": files, "training_archives": [summary]},
        artifact_refs=refs,
    )
