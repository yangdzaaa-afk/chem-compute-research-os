"""ML domain workload for the core's explicit, externally isolated worker."""

from __future__ import annotations

from chem_compute_core.engine_worker import (
    EngineWorkerOutput,
    PreparedEngineWorkload,
    WorkerExecutionRequest,
    WorkerResourceBudget,
    validate_worker_payload_paths,
)

from chem_compute_ml.random_forest_archive import (
    MlRandomForestArchiveSpec,
    canonical_ml_random_forest_archive_bytes,
    compile_ml_random_forest_archive,
)
from chem_compute_ml.random_forest_training import _validated_training_input, fit_ml_random_forest


def prepare_training_worker(request: WorkerExecutionRequest) -> PreparedEngineWorkload:
    if request.workload_kind != "random_forest_training_archive.v1":
        raise ValueError("ml_worker_workload_unsupported")

    # Native payload paths are checked before constructing models whose
    # validators read datasets. Artifacts/source hashes are still revalidated
    # by the original frozen dataset and manifest readers.
    def check_paths() -> None:
        validate_worker_payload_paths(
            request.payload, project_root=request.project_root.resolve(strict=True)
        )

    check_paths()
    # JSON mode preserves the original tuple-based frozen schema contracts.
    import json

    spec = MlRandomForestArchiveSpec.model_validate_json(
        json.dumps(request.payload, allow_nan=False)
    )
    if spec.producer_ref != request.task_id or spec.training_run_id != request.run_id:
        raise ValueError("ml_worker_execution_identity_mismatch")
    training, _, _ = _validated_training_input(spec.training_request)
    preparation = training.manifest.request.training_preparation
    if preparation.model_output_contract.serialization_format != "skops":
        raise ValueError("ml_worker_explicit_skops_output_required")
    if any(metric not in {"mae", "rmse"} for metric in preparation.metrics):
        raise ValueError("ml_worker_supported_regression_metrics_required")
    profile = preparation.resource_profile
    if profile.profile_id != request.runner_profile_id:
        raise ValueError("ml_worker_runner_profile_mismatch")
    resources = WorkerResourceBudget(
        cpu_cores=profile.cpu_cores,
        memory_gb=profile.memory_gb,
        max_walltime_minutes=profile.max_walltime_minutes,
        max_output_bytes=spec.max_archive_bytes,
    )

    def execute() -> EngineWorkerOutput:
        # Original fit revalidates all source content immediately before the
        # backend is constructed; compile revalidates result and source again.
        check_paths()
        result = fit_ml_random_forest(training)
        document = compile_ml_random_forest_archive(result, spec)
        return EngineWorkerOutput(
            filename="training-archive.json",
            content=canonical_ml_random_forest_archive_bytes(document),
            media_type="application/vnd.chem-compute.ml-training-archive+json",
            role="ml_training_archive",
        )

    return PreparedEngineWorkload(resources=resources, execute=execute)
