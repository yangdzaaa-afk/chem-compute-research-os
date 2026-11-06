from __future__ import annotations

from enum import StrEnum
from typing import Final


class MlBoundaryError(ValueError):
    """Raised when an ML local preview crosses its allowed boundary."""


class MlForbiddenSideEffectError(MlBoundaryError):
    """Raised when an ML preview implies a side effect."""


class MlQualificationBoundaryError(MlBoundaryError):
    """Raised when an ML preview overstates evidence qualification."""


class MlTaskFamily(StrEnum):
    DATASET_DISCOVERY = "dataset_discovery"
    BASELINE_MODELING = "baseline_modeling"
    GRAPH_MODELING = "graph_modeling"
    UNCERTAINTY_CALIBRATION = "uncertainty_calibration"
    ACTIVE_LEARNING = "active_learning"
    EXTERNAL_EVALUATION_BRIDGE = "external_evaluation_bridge"
    LLM_REVIEW_AGENT_STEP = "llm_review_agent_step"
    REVIEW_REQUIRED = "review_required"
    UNSUPPORTED = "unsupported"


FORBIDDEN_OUTPUTS: Final = {
    "RunHandle",
    "accepted_claim",
    "capability_promoted",
    "final_success",
    "production_model",
    "remote_submit_receipt",
    "scientific_conclusion",
}

FORBIDDEN_SIDE_EFFECTS: Final = {
    "capability_registry_promotion",
    "claim_release",
    "external_evaluation_request",
    "filesystem_write_outside_declared_temp_fixture",
    "model_registry_write",
    "network_call",
    "remote_scheduler_submit",
    "training_run",
}


def normalize_ml_task_family(value: str) -> MlTaskFamily:
    normalized = value.strip().casefold().replace(" ", "_").replace("/", "_")
    aliases = {
        "active_learning_screening": MlTaskFamily.ACTIVE_LEARNING,
        "screening": MlTaskFamily.ACTIVE_LEARNING,
        "baseline": MlTaskFamily.BASELINE_MODELING,
        "benchmark": MlTaskFamily.BASELINE_MODELING,
        "graph": MlTaskFamily.GRAPH_MODELING,
        "uncertainty": MlTaskFamily.UNCERTAINTY_CALIBRATION,
        "calibration": MlTaskFamily.UNCERTAINTY_CALIBRATION,
        "external_eval": MlTaskFamily.EXTERNAL_EVALUATION_BRIDGE,
        "external_evaluation": MlTaskFamily.EXTERNAL_EVALUATION_BRIDGE,
        "llm_review": MlTaskFamily.LLM_REVIEW_AGENT_STEP,
        "agent_step": MlTaskFamily.LLM_REVIEW_AGENT_STEP,
    }
    if normalized in aliases:
        return aliases[normalized]
    try:
        return MlTaskFamily(normalized)
    except ValueError:
        return MlTaskFamily.REVIEW_REQUIRED


def require_non_empty(value: str | None, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def require_non_empty_list(values: list[str], field_name: str) -> None:
    if not values:
        raise ValueError(f"{field_name} must contain at least one value")
    for index, value in enumerate(values):
        require_non_empty(value, f"{field_name}[{index}]")
