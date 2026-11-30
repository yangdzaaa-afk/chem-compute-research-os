"""Stable planning, step and receipt contracts for existing research workflows."""

from __future__ import annotations

from typing import Any, Literal

from chem_compute_core.workflow_envelope import NextStageHandoff, StageReceipt, WorkflowPlan
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.autonomous_values import _validate_acyclic, _validate_json_value


class AutonomousToolStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    after_terminal: list[str] = Field(default_factory=list)
    stage_kind: str = "operation"
    resume_policy: str = "continue_in_active_session"
    terminal_statuses: list[str] = Field(default_factory=list)
    poll_after_seconds: int | None = Field(default=None, ge=0)
    result_requirements: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_step(self) -> AutonomousToolStep:
        if not self.step_id.strip() or not self.tool_name.strip():
            raise ValueError("step_id and tool_name must be non-empty")
        dependencies = self.depends_on + self.after_terminal
        if self.step_id in dependencies:
            raise ValueError("a tool step cannot depend on itself")
        if len(set(dependencies)) != len(dependencies):
            raise ValueError("dependency edges must be unique")
        return self


class AutonomousResearchRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_question: str
    characterization: str | list[str] | dict[str, Any] = ""
    materials: list[str] = Field(default_factory=list)
    available_resources: dict[str, Any] = Field(default_factory=dict)
    steps: list[AutonomousToolStep] = Field(default_factory=list)
    planning_context: dict[str, Any] = Field(default_factory=dict)
    execute_requested: bool = False
    recipe_id: str | None = None
    recipe_inputs: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_request(self) -> AutonomousResearchRequest:
        if not self.research_question.strip():
            raise ValueError("research_question must be non-empty")
        if not self.available_resources:
            raise ValueError("available_resources must describe the allowed resource scope")
        if self.recipe_id is not None and (not self.recipe_id.strip() or self.steps):
            raise ValueError("registered recipes cannot be combined with caller-supplied steps")
        if self.recipe_id is None and self.recipe_inputs:
            raise ValueError("recipe_inputs require a registered recipe_id")
        _validate_json_value(self.recipe_inputs, _path="recipe_inputs")
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("step_id values must be unique")
        known = set(step_ids)
        for step in self.steps:
            missing = set(step.depends_on + step.after_terminal) - known
            if missing:
                raise ValueError(f"step {step.step_id} has unknown dependencies: {sorted(missing)}")
        by_id = {step.step_id: step for step in self.steps}
        for step in self.steps:
            for dependency in step.after_terminal:
                monitor = by_id[dependency]
                if (
                    monitor.stage_kind != "monitor"
                    or monitor.tool_name != "chem_compute_project_status"
                    or len(monitor.depends_on) != 1
                    or by_id[monitor.depends_on[0]].stage_kind != "submit"
                    or by_id[monitor.depends_on[0]].tool_name != "chem_compute_project_submit"
                ):
                    raise ValueError("after_terminal requires a monitor with one submit parent")
        _validate_acyclic(self.steps)
        return self


class ScientificObservation(BaseModel):
    """A bounded, source-labelled observation extracted from characterization input."""


    model_config = ConfigDict(frozen=True)

    observation_id: str
    key: str
    value: str | float | int | bool
    unit: str | None = None
    source: str = "user_characterization"
    raw: str | None = None


class CandidateMethod(BaseModel):
    """A route hint, never a scientific approval or final parameter decision."""


    model_config = ConfigDict(frozen=True)

    method_id: str
    engine: str
    task_family: str
    rationale: str
    evidence_level: str = "route_candidate"


class RouteCandidate(BaseModel):
    """A route preview that carries its execution boundary explicitly."""


    model_config = ConfigDict(frozen=True)

    workflow_type: str
    task_family: str
    engine: str
    rationale: str
    modeling_assumptions: list[str] = Field(default_factory=list)
    method_profile_candidates: list[str] = Field(default_factory=list)
    parameter_decision_candidates: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    required_authorizations: list[str] = Field(default_factory=list)
    expected_artifacts: list[str] = Field(default_factory=list)
    expected_evidence_level: str
    execution_available: bool = False
    execution_availability_scope: str = (
        "project_tool_chain_only_not_backend_or_scientific_readiness"
    )


class AutonomousPlanningStep(BaseModel):
    """A read-only planning node, never an executable project-tool call."""


    model_config = ConfigDict(frozen=True)

    step_id: str
    stage_kind: Literal[
        "identify_question",
        "review_characterization",
        "candidate_route",
        "input_readiness",
        "decision_gate",
        "route_selection",
    ]
    label: str
    depends_on: list[str] = Field(default_factory=list)
    route_workflow_type: str | None = None
    required_information: list[str] = Field(default_factory=list)
    execution_ready: Literal[False] = False

    @model_validator(mode="after")
    def validate_planning_step(self) -> AutonomousPlanningStep:
        if not self.step_id.strip() or not self.label.strip():
            raise ValueError("planning step_id and label must be non-empty")
        if self.step_id in self.depends_on:
            raise ValueError("a planning step cannot depend on itself")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("planning dependency edges must be unique")
        return self


class ResearchClarificationRequest(BaseModel):
    """A user-facing question for a missing planning input, never an auto-choice."""


    model_config = ConfigDict(frozen=True)

    request_id: str
    reason_code: str
    question: str
    answer_type: Literal["text", "path", "selection", "mapping", "boolean"]
    required_for: list[str] = Field(default_factory=list)
    blocking: bool = True
    auto_inference_allowed: Literal[False] = False

    @model_validator(mode="after")
    def validate_request(self) -> ResearchClarificationRequest:
        if not self.request_id.strip() or not self.reason_code.strip():
            raise ValueError("clarification request identity must be non-empty")
        if not self.question.strip():
            raise ValueError("clarification question must be non-empty")
        if not self.required_for:
            raise ValueError("clarification request must identify a planning stage")
        return self


class ResearchClarificationAnswer(BaseModel):
    """A typed answer bound to one persisted clarification request."""


    model_config = ConfigDict(frozen=True)

    request_id: str
    value: Any

    @model_validator(mode="after")
    def validate_answer(self) -> ResearchClarificationAnswer:
        if not self.request_id.strip():
            raise ValueError("clarification answer request_id must be non-empty")
        _validate_json_value(self.value)
        return self


class AutonomousResearchPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    plan_id: str
    parent_plan_id: str | None = None
    replan_source: str | None = None
    clarification_answer_digest: str | None = None
    research_question: str | None = None
    planning_context: dict[str, Any] = Field(default_factory=dict)
    research_task_kind: str
    research_task_kinds: list[str] = Field(default_factory=list)
    route_catalog_version: str = "chem_compute.research_routes.v1"
    normalized_question: str
    resource_scope: dict[str, Any]
    planning_steps: list[AutonomousPlanningStep] = Field(default_factory=list)
    clarification_requests: list[ResearchClarificationRequest] = Field(default_factory=list)
    steps: list[AutonomousToolStep] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    needs_information: list[str] = Field(default_factory=list)
    observations: list[ScientificObservation] = Field(default_factory=list)
    candidate_methods: list[CandidateMethod] = Field(default_factory=list)
    route_candidates: list[RouteCandidate] = Field(default_factory=list)
    planning_status: Literal["ready", "needs_information", "blocked"] = "ready"
    recipe_id: str | None = None
    recipe_inputs: dict[str, Any] = Field(default_factory=dict)
    automatic_boundary: str = "Run ordinary project operations within the supplied resource scope; pause on scientific or destructive ambiguity."


class AutonomousStepResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: str
    tool_name: str
    status: str
    result: dict[str, Any] = Field(default_factory=dict)


class AutonomousRunReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str
    plan_id: str | None = None
    completed_steps: list[AutonomousStepResult] = Field(default_factory=list)
    blocked_step: str | None = None
    blockers: list[str] = Field(default_factory=list)
    information_requests: list[str] = Field(default_factory=list)
    next_action: str
    current_stage: str | None = None
    waiting_stages: list[str] = Field(default_factory=list)
    failed_steps: list[str] = Field(default_factory=list)
    skipped_steps: list[str] = Field(default_factory=list)
    next_stage: str | None = None
    needs_continuation: bool = False
    needs_user_intervention: bool = False
    resume_token: str | None = None
    qualification_ceiling: str = "not_qualified"
    workflow_plan: WorkflowPlan | None = None
    stage_receipts: list[StageReceipt] = Field(default_factory=list)
    next_stage_handoffs: list[NextStageHandoff] = Field(default_factory=list)


# Resolve Pydantic annotations in the defining module before retaining the public
# identity used by old Python objects and the explicit orchestration re-exports.
AutonomousToolStep.__module__ = "chem_compute_campaign.autonomous_orchestration"
AutonomousResearchRequest.__module__ = "chem_compute_campaign.autonomous_orchestration"
ScientificObservation.__module__ = "chem_compute_campaign.autonomous_orchestration"
CandidateMethod.__module__ = "chem_compute_campaign.autonomous_orchestration"
RouteCandidate.__module__ = "chem_compute_campaign.autonomous_orchestration"
AutonomousPlanningStep.__module__ = "chem_compute_campaign.autonomous_orchestration"
ResearchClarificationRequest.__module__ = "chem_compute_campaign.autonomous_orchestration"
ResearchClarificationAnswer.__module__ = "chem_compute_campaign.autonomous_orchestration"
AutonomousResearchPlan.__module__ = "chem_compute_campaign.autonomous_orchestration"
AutonomousStepResult.__module__ = "chem_compute_campaign.autonomous_orchestration"
AutonomousRunReceipt.__module__ = "chem_compute_campaign.autonomous_orchestration"
