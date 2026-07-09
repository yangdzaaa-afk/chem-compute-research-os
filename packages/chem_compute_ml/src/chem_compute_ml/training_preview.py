from __future__ import annotations

from chem_compute_core.contracts import EvidenceLevel
from pydantic import BaseModel, Field, model_validator

from chem_compute_ml.input_objects import MlInputObjectPreview
from chem_compute_ml.task_families import (
    FORBIDDEN_OUTPUTS,
    FORBIDDEN_SIDE_EFFECTS,
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    require_non_empty,
    require_non_empty_list,
)


class MlTrainingEvaluationPreviewRequest(BaseModel):
    request_id: str
    input_preview: MlInputObjectPreview
    model_family: str
    training_profile_ref: str
    metrics: list[str] = Field(min_length=1)
    benchmark_metric_targets: dict[str, float] = Field(default_factory=dict)
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MlTrainingEvaluationPreviewRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.model_family, "model_family")
        require_non_empty(self.training_profile_ref, "training_profile_ref")
        require_non_empty_list(self.metrics, "metrics")
        if self.input_preview.side_effect_level != "P0":
            raise MlForbiddenSideEffectError(
                "ML training preview requires a P0 input preview"
            )
        if not self.input_preview.input_object_ready:
            raise MlQualificationBoundaryError(
                "ML training preview requires ready local input objects"
            )
        return self


class MlTrainingEvaluationPreview(BaseModel):
    preview_id: str
    request_id: str
    input_preview_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    dataset_ref: str
    model_family: str
    training_profile_ref: str
    metrics: list[str]
    benchmark_metric_targets: dict[str, float] = Field(default_factory=dict)
    feature_artifact_ref: str
    split_artifact_ref: str
    benchmark_summary_ref: str
    expected_artifact_roles: list[str]
    command_preview: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    feature_built: bool = False
    split_locked: bool = False
    training_profile_ready: bool = False
    benchmark_completed: bool = False
    training_run_permitted: bool = False
    benchmark_execution_permitted: bool = False
    model_registry_write_permitted: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    source_refs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_training_boundary(self) -> MlTrainingEvaluationPreview:
        require_non_empty(self.preview_id, "preview_id")
        require_non_empty(self.request_id, "request_id")
        if self.benchmark_completed:
            raise MlQualificationBoundaryError(
                "ML training preview cannot mark benchmark completed"
            )
        if self.training_run_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit training runs"
            )
        if self.benchmark_execution_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit benchmark execution"
            )
        if self.model_registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit model registry writes"
            )
        if self.rejected_remote_execution is not True:
            raise MlForbiddenSideEffectError(
                "ML training preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise MlQualificationBoundaryError(
                "ML training preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError("ML training preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MlQualificationBoundaryError(
                "ML training preview evidence must remain dry_run"
            )
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MlForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MlForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


def compile_ml_training_evaluation_preview(
    request: MlTrainingEvaluationPreviewRequest,
) -> MlTrainingEvaluationPreview:
    return MlTrainingEvaluationPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        input_preview_ref=request.input_preview.preview_id,
        research_decision_package_ref=(
            request.input_preview.research_decision_package_ref
        ),
        task_graph_ref=request.input_preview.task_graph_ref,
        dataset_ref=request.input_preview.dataset_ref,
        model_family=request.model_family,
        training_profile_ref=request.training_profile_ref,
        metrics=list(request.metrics),
        benchmark_metric_targets=dict(request.benchmark_metric_targets),
        feature_artifact_ref=f"{request.request_id}.feature-preview",
        split_artifact_ref=f"{request.request_id}.split-manifest",
        benchmark_summary_ref=f"{request.request_id}.benchmark-summary.preview",
        expected_artifact_roles=[
            "dataset_snapshot",
            "feature_preview",
            "split_manifest",
            "training_profile",
            "benchmark_summary",
        ],
        command_preview=[
            f"blocked: ML training preview for {request.request_id}",
            "blocked: no training run without execution authorization",
            "blocked: no registry write without benchmark and review gates",
        ],
        next_actions=[
            "review_feature_and_split_plan",
            "record_execution_authorization_before_training",
            "bind benchmark evidence before registry review",
        ],
        feature_built=True,
        split_locked=True,
        training_profile_ready=True,
        source_refs=list(request.source_refs),
    )
