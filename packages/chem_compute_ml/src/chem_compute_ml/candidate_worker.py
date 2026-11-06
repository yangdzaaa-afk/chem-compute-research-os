"""Candidate inference domain wiring for the original explicit core worker."""

from __future__ import annotations

import json
from typing import Literal

from chem_compute_core.engine_worker import (
    EngineWorkerOutput,
    EngineWorkerServices,
    PreparedEngineWorkload,
    WorkerExecutionRequest,
    WorkerResourceBudget,
    validate_worker_payload_paths,
)
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_ml.random_forest_candidate_inference import (
    MlRandomForestCandidateInferenceRequest,
    _prepare_pool,
    infer_ml_random_forest_candidates,
)
from chem_compute_ml.random_forest_handoff import _validated_handoff_context
from chem_compute_ml.random_forest_validation import _canonical


class MlCandidateInferenceWorkload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ml.candidate_inference_workload.v1"]
    producer_ref: str = Field(min_length=1)
    runner_profile_id: str = Field(min_length=1)
    resources: WorkerResourceBudget
    inference_request: MlRandomForestCandidateInferenceRequest


def prepare_candidate_inference_worker(
    request: WorkerExecutionRequest, *, services: EngineWorkerServices | None
) -> PreparedEngineWorkload:
    if request.workload_kind != "random_forest_candidate_inference.v1":
        raise ValueError("ml_worker_workload_unsupported")
    if services is None:
        raise ValueError("ml_worker_artifact_reader_required")

    def check_paths() -> None:
        # Candidate input stays project-scoped even when historical model
        # artifacts are explicitly admitted from an external evidence store.
        inference_payload = request.payload.get("inference_request", {})
        if isinstance(inference_payload, dict):
            validate_worker_payload_paths(
                inference_payload.get("pool_artifact"), project_root=request.project_root
            )
        validate_worker_payload_paths(
            request.payload,
            project_root=request.project_root,
            artifact_read_root=request.artifact_read_root,
        )

    check_paths()
    spec = MlCandidateInferenceWorkload.model_validate_json(
        json.dumps(request.payload, allow_nan=False)
    )
    inference = spec.inference_request
    if (
        spec.producer_ref != request.task_id
        or inference.inference_run_id != request.run_id
        or spec.runner_profile_id != request.runner_profile_id
    ):
        raise ValueError("ml_worker_execution_identity_mismatch")
    if spec.resources != request.resources:
        raise ValueError("ml_worker_resource_budget_mismatch")
    if inference.max_prediction_bytes >= spec.resources.max_output_bytes:
        raise ValueError("ml_worker_prediction_output_budget_required")
    handoff = inference.restoration_request.handoff_receipt
    profile = handoff.request.validation_receipt.request.archive_request.profile
    store = services.artifact_store_factory(profile)
    # These original readers replay hashes, frozen groups, validation and pool
    # roles/budgets without importing a model backend or predicting.
    _, recovered = _validated_handoff_context(handoff, artifact_store=store)
    _prepare_pool(inference, recovered)

    def execute() -> tuple[EngineWorkerOutput, ...]:
        check_paths()
        receipt = infer_ml_random_forest_candidates(inference, artifact_store=store)
        return (
            EngineWorkerOutput(
                "candidate-inference.json",
                _canonical(receipt.model_dump(mode="json")),
                "application/vnd.chem-compute.ml-candidate-inference+json",
                "ml_candidate_inference_receipt",
            ),
            EngineWorkerOutput(
                "candidate-predictions.json",
                receipt.prediction_bytes,
                "application/json",
                "raw_output",
            ),
        )

    return PreparedEngineWorkload(spec.resources, execute)
