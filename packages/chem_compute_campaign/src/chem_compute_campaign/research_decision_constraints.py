"""Stable constraints and score dimensions for research decision contracts."""

from __future__ import annotations

from typing import Final

_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS: Final = [
    "TaskGraphModel",
    "final_domain_input",
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
]


_SCORE_DIMENSIONS: Final = (
    "scientific_fit",
    "evidence_strength",
    "compute_cost",
    "setup_risk",
    "execution_risk",
    "recovery_ease",
    "available_capability",
    "source_support",
    "user_constraint_fit",
)
