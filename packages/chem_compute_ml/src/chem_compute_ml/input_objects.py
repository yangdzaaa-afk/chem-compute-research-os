from __future__ import annotations

import json
from typing import Any

from chem_compute_core.contracts import (
    DecisionBoundInputManifest,
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
)
from chem_compute_core.execution_mode import ExecutionMode
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_ml.dataset_ops import DatasetSnapshot, validate_frozen_dataset_snapshot
from chem_compute_ml.task_families import (
    FORBIDDEN_OUTPUTS,
    FORBIDDEN_SIDE_EFFECTS,
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    MlTaskFamily,
    normalize_ml_task_family,
    require_non_empty,
    require_non_empty_list,
)


class MlInputObjectPreviewRequest(BaseModel):
    request_id: str
    execution_mode: ExecutionMode = ExecutionMode.CONTROLLED
    research_decision_package_ref: str | None = None
    research_question_ref: str | None = None
    task_graph_ref: str | None = None
    task_family_decision: str
    canonical_object_ref: DomainRef | None = None
    coordinate_set_ref: DomainRef | None = None
    method_decision_ref: str | None = None
    modeling_decision_ref: str | None = None
    parameter_decision_set_refs: list[str] = Field(default_factory=list)
    method_profile_ref: str
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_snapshot: DatasetSnapshot
    target_spec: dict[str, Any] = Field(min_length=1)
    feature_spec: dict[str, Any] = Field(min_length=1)
    split_spec: dict[str, Any] = Field(min_length=1)
    benchmark_suite_ref: str
    source_refs: list[str] = Field(default_factory=list)
    decision_context: ScientificDecisionContext | None = None

    @model_validator(mode="after")
    def validate_request(self) -> MlInputObjectPreviewRequest:
        if self.execution_mode is ExecutionMode.CONTROLLED and self.decision_context is None:
            raise MlQualificationBoundaryError(
                "controlled ML preparation requires decision_context"
            )
        _validate_mode_bindings(self)
        validate_frozen_dataset_snapshot(self.dataset_snapshot)
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.task_family_decision, "task_family_decision")
        require_non_empty(self.method_profile_ref, "method_profile_ref")
        if self.canonical_object_ref is not None and self.canonical_object_ref.ref_type not in {
            "canonical_structure",
            "canonical_molecule",
        }:
            raise MlQualificationBoundaryError("ML input preview requires a canonical object ref")
        if (
            self.coordinate_set_ref is not None
            and self.coordinate_set_ref.ref_type != "coordinate_set"
        ):
            raise MlQualificationBoundaryError("ML input preview requires a coordinate-set ref")
        require_non_empty(self.benchmark_suite_ref, "benchmark_suite_ref")
        if self.dataset_snapshot.row_count <= 0:
            raise MlQualificationBoundaryError(
                "ML input preview requires a non-empty dataset snapshot"
            )
        _validate_frozen_input_specs(self)
        if self.decision_context is None:
            return self
        # _validate_mode_bindings already required these refs in controlled mode.
        if self.research_decision_package_ref is None or self.method_decision_ref is None:
            raise MlQualificationBoundaryError(
                "controlled ML preparation requires decision package and method refs"
            )
        self.decision_context.validate_engine_bindings(
            research_decision_package_ref=self.research_decision_package_ref,
            task_graph_ref=self.task_graph_ref,
            method_decision_ref=self.method_decision_ref,
            modeling_decision_ref=self.modeling_decision_ref,
            parameter_decision_set_refs=self.parameter_decision_set_refs,
        )
        consumption = self.decision_context.require_decision_consumption(EngineFamily.ML)
        authoritative_method_profile = consumption.method_decision.payload.get("method_profile_ref")
        if authoritative_method_profile != self.method_profile_ref:
            raise MlQualificationBoundaryError(
                "ML method_profile_ref does not match authoritative method decision"
            )
        _validate_authoritative_ml_inputs(self, consumption)
        return self


class MlInputObjectPreview(BaseModel):
    preview_id: str
    request_id: str
    execution_mode: ExecutionMode = ExecutionMode.CONTROLLED
    research_decision_package_ref: str | None = None
    research_question_ref: str | None = None
    task_graph_ref: str | None = None
    task_family: str
    canonical_object_ref: DomainRef | None = None
    coordinate_set_ref: DomainRef | None = None
    method_decision_ref: str | None = None
    modeling_decision_ref: str | None = None
    parameter_decision_set_refs: list[str] = Field(default_factory=list)
    method_profile_ref: str
    method_profile_engine_family: EngineFamily = EngineFamily.ML
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_ref: str
    dataset_snapshot: DatasetSnapshot
    target_spec: dict[str, Any]
    feature_spec: dict[str, Any]
    split_spec: dict[str, Any]
    benchmark_suite_ref: str
    planned_input_roles: list[str]
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    dataset_validated: bool = False
    input_object_ready: bool = False
    modeling_success: bool = False
    training_or_evaluation_executed: bool = False
    registry_promotion_permitted: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    source_refs: list[str] = Field(default_factory=list)
    decision_bound_input_manifest: DecisionBoundInputManifest | None = None
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_input_boundary(self) -> MlInputObjectPreview:
        _validate_mode_bindings(self)
        require_non_empty(self.preview_id, "preview_id")
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.method_profile_ref, "method_profile_ref")
        if self.method_profile_engine_family != EngineFamily.ML:
            raise MlQualificationBoundaryError("ML input preview requires an ML method profile")
        if self.dataset_ref != self.dataset_snapshot.dataset_id:
            raise MlQualificationBoundaryError(
                "ML input preview dataset ref must match its frozen snapshot"
            )
        if self.modeling_success:
            raise MlQualificationBoundaryError("ML input preview cannot mark modeling success")
        if self.training_or_evaluation_executed:
            raise MlForbiddenSideEffectError(
                "ML input preview cannot execute training or evaluation"
            )
        if self.registry_promotion_permitted:
            raise MlForbiddenSideEffectError("ML input preview cannot permit registry promotion")
        if self.rejected_remote_execution is not True:
            raise MlForbiddenSideEffectError("ML input preview must reject remote execution")
        if self.qualification_ceiling != "fixture_validated_only":
            raise MlQualificationBoundaryError(
                "ML input preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError("ML input preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MlQualificationBoundaryError("ML input preview evidence must remain dry_run")
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MlForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MlForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if self.blockers and self.input_object_ready:
            raise MlQualificationBoundaryError("blocked ML input previews cannot be marked ready")
        if self.decision_bound_input_manifest is not None:
            if self.decision_bound_input_manifest.engine_family != EngineFamily.ML:
                raise MlQualificationBoundaryError(
                    "ML input manifest must use the ML engine family"
                )
            if self.decision_bound_input_manifest.candidate_ref != self.preview_id:
                raise MlQualificationBoundaryError(
                    "ML input manifest candidate ref does not match preview"
                )
        return self


def prepare_ml_input_object_preview(
    request: MlInputObjectPreviewRequest,
) -> MlInputObjectPreview:
    request = MlInputObjectPreviewRequest.model_validate(request.model_dump())
    blockers = _input_blockers(request)
    preview_id = f"{request.request_id}.preview"
    decision_bound_input_manifest = None
    if request.execution_mode is ExecutionMode.CONTROLLED:
        if request.decision_context is None:
            raise MlQualificationBoundaryError(
                "controlled ML preparation requires decision_context"
            )
        compiled_payload = _compiled_input_bytes(request)
        decision_bound_input_manifest = issue_decision_bound_input_manifest(
            engine_family=EngineFamily.ML,
            candidate_ref=preview_id,
            decision_context=request.decision_context,
            files=(
                compiled_input_file_binding(
                    relative_path="ml-input-preview.json",
                    role="ml_compiled_input_object",
                    content=compiled_payload,
                ),
            ),
        )
    return MlInputObjectPreview(
        preview_id=preview_id,
        request_id=request.request_id,
        execution_mode=request.execution_mode,
        research_decision_package_ref=request.research_decision_package_ref,
        research_question_ref=request.research_question_ref,
        task_graph_ref=request.task_graph_ref,
        task_family=normalize_ml_task_family(request.task_family_decision).value,
        canonical_object_ref=request.canonical_object_ref,
        coordinate_set_ref=request.coordinate_set_ref,
        method_decision_ref=request.method_decision_ref,
        modeling_decision_ref=request.modeling_decision_ref,
        parameter_decision_set_refs=list(request.parameter_decision_set_refs),
        method_profile_ref=request.method_profile_ref,
        method_profile_sha256=request.method_profile_sha256,
        dataset_ref=request.dataset_snapshot.dataset_id,
        dataset_snapshot=request.dataset_snapshot,
        target_spec=dict(request.target_spec),
        feature_spec=dict(request.feature_spec),
        split_spec=dict(request.split_spec),
        benchmark_suite_ref=request.benchmark_suite_ref,
        planned_input_roles=[
            role
            for role in _planned_input_roles()
            if role != "research_question" or request.research_question_ref is not None
        ],
        blockers=blockers,
        next_actions=_next_actions(blockers),
        dataset_validated=not blockers,
        input_object_ready=not blockers,
        source_refs=list(request.source_refs),
        decision_bound_input_manifest=decision_bound_input_manifest,
    )


def _compiled_input_bytes(request: MlInputObjectPreviewRequest) -> bytes:
    if request.execution_mode is not ExecutionMode.CONTROLLED or request.decision_context is None:
        raise MlQualificationBoundaryError("compiled decision-bound inputs require controlled mode")
    if request.canonical_object_ref is None or request.coordinate_set_ref is None:
        raise MlQualificationBoundaryError(
            "controlled ML preparation requires canonical and coordinate refs"
        )
    return json.dumps(
        {
            "research_question_ref": request.research_question_ref,
            "canonical_object_ref": request.canonical_object_ref.model_dump(mode="json"),
            "coordinate_set_ref": request.coordinate_set_ref.model_dump(mode="json"),
            "dataset_snapshot": request.dataset_snapshot.model_dump(mode="json"),
            "target_spec": request.target_spec,
            "feature_spec": request.feature_spec,
            "split_spec": request.split_spec,
            "benchmark_suite_ref": request.benchmark_suite_ref,
            "scientific_decision_consumption": request.decision_context.require_decision_consumption(
                EngineFamily.ML
            ).model_dump(mode="json"),
        },
        default=_json_default,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def decision_bound_manifest_for_preview(
    preview: MlInputObjectPreview,
) -> DecisionBoundInputManifest:
    preview = MlInputObjectPreview.model_validate(preview.model_dump(mode="python"))
    content = compiled_ml_input_bytes(preview)
    if preview.decision_bound_input_manifest is None:
        raise MlQualificationBoundaryError("ML preview has no decision-bound input manifest")
    return issue_decision_bound_input_manifest(
        engine_family=EngineFamily.ML,
        candidate_ref=preview.preview_id,
        decision_context=preview.decision_bound_input_manifest.decision_context,
        files=(
            compiled_input_file_binding(
                relative_path="ml-input-preview.json",
                role="ml_compiled_input_object",
                content=content,
            ),
        ),
    )


def compiled_ml_input_bytes(preview: MlInputObjectPreview) -> bytes:
    """Recompile the exact controlled input bytes consumed by final approval."""
    preview = MlInputObjectPreview.model_validate(preview.model_dump(mode="python"))
    if preview.execution_mode is not ExecutionMode.CONTROLLED:
        raise MlQualificationBoundaryError("decision-bound manifest requires controlled ML preview")
    manifest = preview.decision_bound_input_manifest
    if manifest is None:
        raise MlQualificationBoundaryError("ML decision-bound input manifest is required")
    return _compiled_input_bytes(
        MlInputObjectPreviewRequest(
            request_id=preview.request_id,
            execution_mode=preview.execution_mode,
            research_decision_package_ref=preview.research_decision_package_ref,
            research_question_ref=preview.research_question_ref,
            task_graph_ref=preview.task_graph_ref,
            task_family_decision=preview.task_family,
            canonical_object_ref=preview.canonical_object_ref,
            coordinate_set_ref=preview.coordinate_set_ref,
            method_decision_ref=preview.method_decision_ref,
            modeling_decision_ref=preview.modeling_decision_ref,
            parameter_decision_set_refs=preview.parameter_decision_set_refs,
            method_profile_ref=preview.method_profile_ref,
            method_profile_sha256=preview.method_profile_sha256,
            dataset_snapshot=preview.dataset_snapshot,
            target_spec=preview.target_spec,
            feature_spec=preview.feature_spec,
            split_spec=preview.split_spec,
            benchmark_suite_ref=preview.benchmark_suite_ref,
            decision_context=manifest.decision_context,
        )
    )


def _input_blockers(request: MlInputObjectPreviewRequest) -> list[str]:
    blockers: list[str] = []
    if not request.target_spec.get("column"):
        blockers.append("target_column_required")
    elif request.target_spec.get("column") != request.dataset_snapshot.feature_recipe.target_column:
        blockers.append("target_column_dataset_snapshot_mismatch")
    if not request.feature_spec.get("columns"):
        blockers.append("feature_columns_required")
    elif tuple(request.feature_spec.get("columns", ())) != (
        request.dataset_snapshot.feature_recipe.feature_columns
    ):
        blockers.append("feature_columns_dataset_snapshot_mismatch")
    if not request.split_spec.get("split_refs"):
        blockers.append("split_refs_required")
    elif _normalize_split_refs(request.split_spec.get("split_refs")) != (
        request.dataset_snapshot.split_ref_map
    ):
        blockers.append("split_refs_dataset_snapshot_mismatch")
    if normalize_ml_task_family(request.task_family_decision) in {
        MlTaskFamily.REVIEW_REQUIRED,
        MlTaskFamily.UNSUPPORTED,
    }:
        blockers.append("ml_task_family_review_required")
    return blockers


def _validate_authoritative_ml_inputs(
    request: MlInputObjectPreviewRequest,
    consumption: ScientificDecisionConsumption,
) -> None:
    modeling_payload = consumption.modeling_decision.payload
    modeling_data_model = modeling_payload.get("ml_data_model")
    snapshot = request.dataset_snapshot
    expected_data_model = {
        "dataset_ref": snapshot.dataset_id,
        "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
        "split_strategy_ref": snapshot.split_strategy.strategy_id,
    }
    if modeling_data_model != expected_data_model:
        raise MlQualificationBoundaryError(
            "ML ml_data_model does not match the frozen dataset, feature recipe, and split strategy"
        )

    expected_split_spec = snapshot.split_spec
    values = consumption.parameter_values_for_engine(EngineFamily.ML)
    expected_parameters = {
        "parameter.ml.dataset": {
            "dataset_ref": snapshot.dataset_id,
            "content_hash": snapshot.content_hash,
        },
        "parameter.ml.features": {
            "target_spec": request.target_spec,
            "feature_spec": request.feature_spec,
        },
        "parameter.ml.split": {
            "split_strategy_ref": snapshot.split_strategy.strategy_id,
            **expected_split_spec,
        },
        "ml.benchmark_suite_ref": request.benchmark_suite_ref,
    }
    for key, expected_value in expected_parameters.items():
        if values.get(key) != expected_value:
            raise MlQualificationBoundaryError(
                f"ML authoritative {key} parameter does not match the compiled input"
            )


def _validate_mode_bindings(value: MlInputObjectPreviewRequest | MlInputObjectPreview) -> None:
    decision_fields = (
        "research_decision_package_ref",
        "task_graph_ref",
        "method_decision_ref",
        "modeling_decision_ref",
    )
    if value.execution_mode is ExecutionMode.CONTROLLED:
        for field in decision_fields:
            require_non_empty(getattr(value, field), f"controlled {field}")
        require_non_empty(value.research_question_ref, "controlled research_question_ref")
        require_non_empty_list(
            value.parameter_decision_set_refs, "controlled parameter_decision_set_refs"
        )
        if value.canonical_object_ref is None or value.coordinate_set_ref is None:
            raise MlQualificationBoundaryError(
                "controlled ML preparation requires canonical and coordinate refs"
            )
    elif (
        any(getattr(value, field) is not None for field in decision_fields)
        or value.parameter_decision_set_refs
        or getattr(value, "decision_context", None) is not None
        or getattr(value, "decision_bound_input_manifest", None) is not None
    ):
        raise MlQualificationBoundaryError(
            "daily ML preview cannot carry controlled decision bindings"
        )


def _validate_frozen_input_specs(request: MlInputObjectPreviewRequest) -> None:
    snapshot = request.dataset_snapshot
    if request.split_spec != snapshot.split_spec:
        raise MlQualificationBoundaryError(
            "ML split_spec does not match the frozen dataset snapshot"
        )
    if request.target_spec.get("column") != snapshot.feature_recipe.target_column:
        raise MlQualificationBoundaryError(
            "ML target_spec does not match the frozen feature recipe"
        )
    if tuple(request.feature_spec.get("columns", ())) != snapshot.feature_recipe.feature_columns:
        raise MlQualificationBoundaryError(
            "ML feature_spec does not match the frozen feature recipe"
        )


def _planned_input_roles() -> list[str]:
    return [
        "research_question",
        "dataset_snapshot",
        "target_spec",
        "feature_spec",
        "split_spec",
        "benchmark_suite",
    ]


def _normalize_split_refs(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        return {str(key): str(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        normalized: dict[str, str] = {}
        for item in value:
            split_name = getattr(item, "split_name", None)
            split_ref = getattr(item, "split_ref", None)
            if split_name is None and isinstance(item, dict):
                split_name = item.get("split_name")
                split_ref = item.get("split_ref")
            if split_name and split_ref:
                normalized[str(split_name)] = str(split_ref)
        return normalized
    return {}


def _json_default(value: object) -> object:
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return model_dump(mode="json")
    raise TypeError(f"unsupported ML input payload value: {type(value).__name__}")


def _next_actions(blockers: list[str]) -> list[str]:
    if blockers:
        return ["return_to_ml_input_or_dataset_review"]
    return [
        "continue_to_ml_training_evaluation_preview",
        "keep_modeling_success_blocked_until_benchmark_and_review_gates",
    ]
