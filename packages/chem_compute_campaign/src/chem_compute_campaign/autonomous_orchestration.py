from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.research_decision import build_research_question_from_mission


class AutonomousToolStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_step(self) -> AutonomousToolStep:
        if not self.step_id.strip() or not self.tool_name.strip():
            raise ValueError("step_id and tool_name must be non-empty")
        if self.step_id in self.depends_on:
            raise ValueError("a tool step cannot depend on itself")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("depends_on must be unique")
        return self


class AutonomousResearchRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_question: str
    characterization: str | list[str] | dict[str, Any] = ""
    materials: list[str] = Field(default_factory=list)
    available_resources: dict[str, Any] = Field(default_factory=dict)
    steps: list[AutonomousToolStep] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> AutonomousResearchRequest:
        if not self.research_question.strip():
            raise ValueError("research_question must be non-empty")
        if not self.available_resources:
            raise ValueError("available_resources must describe the allowed resource scope")
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("step_id values must be unique")
        known = set(step_ids)
        for step in self.steps:
            missing = set(step.depends_on) - known
            if missing:
                raise ValueError(f"step {step.step_id} has unknown dependencies: {sorted(missing)}")
        _validate_acyclic(self.steps)
        return self


class AutonomousResearchPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    plan_id: str
    research_task_kind: str
    normalized_question: str
    resource_scope: dict[str, Any]
    steps: list[AutonomousToolStep] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    automatic_boundary: str = "Run ordinary project operations within the supplied resource scope; pause on scientific or destructive ambiguity."


def build_autonomous_research_plan(
    request: AutonomousResearchRequest,
) -> AutonomousResearchPlan:
    """Translate a user request into an internal, deterministic project-tool chain."""
    import hashlib
    import json

    canonical = json.dumps(
        request.model_dump(mode="json"), ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    plan_id = "research-plan." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]
    mission_id = "mission." + plan_id.rsplit(".", 1)[-1]
    question = build_research_question_from_mission(
        {
            "mission_id": mission_id,
            "user_goal_text": request.research_question,
            "source_refs": ["source:user-research-question"],
            "operator_ref": "operator:codex",
            "method_refs": ["method:autonomous-orchestration.v1"],
            "evidence_refs": ["evidence:user-characterization"],
        }
    )
    blockers = list(question.ambiguity_flags)
    if not request.materials:
        blockers.append("materials_not_provided_for_execution")
    steps = list(request.steps)
    if not steps:
        blockers.append("internal_tool_plan_not_supplied")
    return AutonomousResearchPlan(
        plan_id=plan_id,
        research_task_kind=str(question.target_system.get("research_task_kind") or "ambiguous"),
        normalized_question=question.normalized_question,
        resource_scope=dict(request.available_resources),
        steps=steps,
        blockers=blockers,
    )


class AutonomousStepResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: str
    tool_name: str
    status: str
    result: dict[str, Any] = Field(default_factory=dict)


class AutonomousRunReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str
    completed_steps: list[AutonomousStepResult] = Field(default_factory=list)
    blocked_step: str | None = None
    blockers: list[str] = Field(default_factory=list)
    next_action: str


ToolInvoker = Callable[[str, dict[str, Any]], Mapping[str, Any]]

_ALLOWED_TOOL_PREFIXES = ("chem_compute_project_",)
_ALLOWED_PROJECT_TOOLS = frozenset(
    {
        "chem_compute_project_advance",
        "chem_compute_project_adopt",
        "chem_compute_project_analyze",
        "chem_compute_project_batch",
        "chem_compute_project_collect",
        "chem_compute_project_free_energy",
        "chem_compute_project_prepare",
        "chem_compute_project_reconcile",
        "chem_compute_project_recover",
        "chem_compute_project_status",
        "chem_compute_project_submit",
        "chem_compute_project_tasks",
        "chem_compute_project_vasp_assess",
        "chem_compute_project_workflow",
    }
)


def orchestrate_autonomous_research(
    request: AutonomousResearchRequest,
    invoke_tool: ToolInvoker,
) -> AutonomousRunReceipt:
    """Run a Codex-authored internal tool chain through existing project tools."""
    completed: dict[str, AutonomousStepResult] = {}
    ordered = _topological_order(request.steps)
    for step in ordered:
        if not _is_allowed_project_tool(step.tool_name):
            return AutonomousRunReceipt(
                status="blocked",
                completed_steps=list(completed.values()),
                blocked_step=step.step_id,
                blockers=["tool_not_allowed_for_research_orchestration"],
                next_action="Revise the internal tool plan to use an allowed project operation.",
            )
        if any(dependency not in completed for dependency in step.depends_on):
            return AutonomousRunReceipt(
                status="blocked",
                completed_steps=list(completed.values()),
                blocked_step=step.step_id,
                blockers=["tool_step_dependency_not_completed"],
                next_action="Resolve the failed prerequisite before continuing.",
            )
        try:
            result = dict(invoke_tool(step.tool_name, dict(step.arguments)))
        except Exception as exc:
            result = {"status": "error", "blockers": [type(exc).__name__]}
        status = str(result.get("status") or "unknown").lower()
        completed[step.step_id] = AutonomousStepResult(
            step_id=step.step_id,
            tool_name=step.tool_name,
            status=status,
            result=result,
        )
        if status not in {"ok", "completed", "submitted", "running", "planned"}:
            blockers = result.get("blockers") or [f"step_{status}"]
            return AutonomousRunReceipt(
                status="blocked" if status == "blocked" else "failed",
                completed_steps=list(completed.values()),
                blocked_step=step.step_id,
                blockers=[str(item) for item in blockers],
                next_action="Inspect the reported blocker; later steps were not run.",
            )
    return AutonomousRunReceipt(
        status="completed" if completed else "planned",
        completed_steps=list(completed.values()),
        next_action="Review the collected calculation results and scientific limitations.",
    )


def _is_allowed_project_tool(tool_name: str) -> bool:
    return tool_name in _ALLOWED_PROJECT_TOOLS and tool_name.startswith(_ALLOWED_TOOL_PREFIXES)


def _validate_acyclic(steps: Sequence[AutonomousToolStep]) -> None:
    state: dict[str, int] = {}
    by_id = {step.step_id: step for step in steps}

    def visit(step_id: str) -> None:
        marker = state.get(step_id, 0)
        if marker == 1:
            raise ValueError("tool steps contain a dependency cycle")
        if marker == 2:
            return
        state[step_id] = 1
        for dependency in by_id[step_id].depends_on:
            visit(dependency)
        state[step_id] = 2

    for step_id in by_id:
        visit(step_id)


def _topological_order(steps: Sequence[AutonomousToolStep]) -> list[AutonomousToolStep]:
    by_id = {step.step_id: step for step in steps}
    ordered: list[AutonomousToolStep] = []
    seen: set[str] = set()

    def visit(step_id: str) -> None:
        if step_id in seen:
            return
        for dependency in by_id[step_id].depends_on:
            visit(dependency)
        seen.add(step_id)
        ordered.append(by_id[step_id])

    for step in steps:
        visit(step.step_id)
    return ordered
