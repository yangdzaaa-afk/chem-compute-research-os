from __future__ import annotations

import posixpath
import re
import secrets
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal

from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    StageReceipt,
    StageSpec,
    WorkflowPlan,
    build_next_stage_handoff,
    output_refs_sha256,
    resume_waiting_receipt,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.research_decision import (
    ResearchQuestionModel,
    build_research_question_from_mission,
    route_specs_for_question,
)
from chem_compute_campaign.workflow_recipe_registry import (
    PROJECT_TOOL_ALLOWLIST,
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeRegistry,
    WorkflowRecipeStage,
    WorkflowStepInvocation,
    get_default_workflow_recipe_registry,
    validate_recipe_inputs,
)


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


def _validate_json_value(value: Any, *, _path: str = "value") -> None:
    """Reject non-JSON answer objects before they can affect plan identity."""

    import math

    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{_path} must contain finite JSON numbers")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, _path=f"{_path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{_path} object keys must be strings")
            _validate_json_value(item, _path=f"{_path}.{key}")
        return
    raise ValueError(f"{_path} must be JSON-compatible")


def build_autonomous_research_plan(
    request: AutonomousResearchRequest,
    *,
    recipe_registry: WorkflowRecipeRegistry | None = None,
) -> AutonomousResearchPlan:
    """Translate a user request into an internal, deterministic project-tool chain."""
    registry = recipe_registry or get_default_workflow_recipe_registry()
    recipe = (
        registry.recipe(request.recipe_id, mode="preview", inputs=request.recipe_inputs)
        if request.recipe_id is not None
        else None
    )
    recipe_inputs = validate_recipe_inputs(recipe, request.recipe_inputs) if recipe else {}
    plan_id = _plan_id_for_request(request)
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
    observations = _extract_characterization_observations(request.characterization)
    candidate_methods = _candidate_methods_for_question(
        str(question.target_system.get("research_task_kind") or "ambiguous")
    )
    research_task_kind = str(question.target_system.get("research_task_kind") or "ambiguous")
    # target_system is untrusted JSON-shaped data; keep the original duck-typed access.
    requested_task_kinds: Any = question.target_system.get("requested_task_kinds")
    task_kinds = list(requested_task_kinds or [research_task_kind])
    quantum_output_analysis = research_task_kind == "quantum_output_analysis"
    output_scope, output_missing = (
        _quantum_existing_analysis_scope(request, question)
        if quantum_output_analysis and not request.steps and recipe is None
        else ({}, [])
    )
    requested_md_observables: Any = question.target_system.get("requested_md_analysis_kinds") or []
    multiple_md_observables = len(requested_md_observables) > 1
    md_observable_mismatch = bool(
        requested_md_observables
        and request.available_resources.get("analysis_kind")
        and request.available_resources["analysis_kind"] not in requested_md_observables
    )
    route_candidates = [
        candidate
        for task_kind in task_kinds
        for candidate in _route_candidates_for_question(
            question,
            research_task_kind=task_kind,
            composite=bool(
                len(task_kinds) > 1
                or multiple_md_observables
                or md_observable_mismatch
                or output_missing
            ),
            md_analysis_kind=_scope_string(request.available_resources, "analysis_kind"),
            quantum_output_engine=_scope_string(output_scope, "engine"),
        )
    ]
    if not candidate_methods:
        candidate_methods = [
            CandidateMethod(
                method_id=profile,
                engine=candidate.engine,
                task_family=candidate.task_family,
                rationale=candidate.rationale,
            )
            for candidate in route_candidates
            for profile in candidate.method_profile_candidates
        ]
    needs_information = list(question.ambiguity_flags)
    trajectory_analysis = research_task_kind == "md_trajectory_analysis"
    analysis_source_path = _scope_string(request.available_resources, "analysis_source_path")
    resolved_materials: list[str] = (
        [analysis_source_path]
        if trajectory_analysis and analysis_source_path
        else []
        if trajectory_analysis
        else []
        if quantum_output_analysis
        else _resolve_materials(request)
    )
    if not resolved_materials and not quantum_output_analysis:
        needs_information.append("materials_or_structure_source")
    needs_information.extend(output_missing)
    blockers: list[str] = []
    md_missing = (
        _md_scope_needs_information(request, resolved_materials)
        if research_task_kind == "molecular_dynamics" and not request.steps and recipe is None
        else []
    )
    needs_information.extend(md_missing)
    analysis_missing = (
        _md_existing_analysis_needs_information(request)
        if trajectory_analysis and not request.steps and recipe is None
        else []
    )
    if multiple_md_observables and not request.steps and recipe is None:
        analysis_missing.append("multiple_md_analysis_routes_required")
    if md_observable_mismatch and not request.steps and recipe is None:
        analysis_missing.append("md_requested_observable_conflicts_with_analysis_kind")
    needs_information.extend(analysis_missing)
    quantum_missing = (
        _quantum_scope_needs_information(
            request,
            resolved_materials,
            engine="gaussian"
            if research_task_kind in {"thermochemistry", "single_point_energy"}
            else "vasp",
        )
        if research_task_kind
        in {
            "surface_adsorption",
            "diffusion",
            "defect_stability",
            "thermochemistry",
            "single_point_energy",
        }
        and not request.steps
        and recipe is None
        else []
    )
    needs_information.extend(quantum_missing)
    if recipe is not None:
        needs_information = []
    steps = (
        [
            AutonomousToolStep(
                step_id=stage.stage_id,
                tool_name=stage.tool_name,
                depends_on=list(stage.depends_on),
                stage_kind=stage.stage_kind,
            )
            for stage in recipe.stages
        ]
        if recipe
        else list(request.steps)
        or (
            []
            if len(task_kinds) > 1
            or md_missing
            or analysis_missing
            or quantum_missing
            or output_missing
            else _default_tool_steps(
                request.model_copy(update={"available_resources": output_scope})
                if quantum_output_analysis
                else request,
                research_task_kind=research_task_kind,
                plan_id=plan_id,
                materials=resolved_materials,
            )
        )
    )
    if not request.steps and recipe is None:
        for task_kind in task_kinds:
            if (
                task_kind not in _EXECUTABLE_TASK_FAMILIES
                or (
                    task_kind == "md_trajectory_analysis"
                    and request.available_resources.get("analysis_kind")
                    not in {"rdf", "energy", "msd"}
                )
            ) and task_kind != "ambiguous":
                needs_information.append(f"execution_route_unavailable:{task_kind}")
        if len(task_kinds) > 1:
            needs_information.append("composite_execution_route_unavailable")
    planning_steps = _build_planning_steps(
        request,
        route_candidates=route_candidates,
        needs_information=_unique_strings(needs_information),
        observations=observations,
    )
    clarification_requests = _clarification_requests_for_information(
        _unique_strings(needs_information), route_candidates=route_candidates
    )
    planning_status: Literal["ready", "needs_information", "blocked"] = (
        "needs_information" if needs_information else "ready"
    )
    return AutonomousResearchPlan(
        plan_id=plan_id,
        research_question=request.research_question,
        research_task_kind=str(question.target_system.get("research_task_kind") or "ambiguous"),
        research_task_kinds=task_kinds,
        normalized_question=question.normalized_question,
        resource_scope=deepcopy(request.available_resources),
        planning_steps=planning_steps,
        clarification_requests=clarification_requests,
        steps=steps,
        blockers=blockers,
        needs_information=_unique_strings(needs_information),
        observations=observations,
        candidate_methods=candidate_methods,
        route_candidates=route_candidates,
        planning_status=planning_status,
        recipe_id=recipe.recipe_id if recipe else None,
        recipe_inputs=recipe_inputs,
        **(
            {
                "automatic_boundary": "已准备的 GROMACS 输入:只推进到结果收回;未声明分析,不自动选择分析项或判断科学合格。"
            }
            if research_task_kind == "molecular_dynamics"
            and not request.available_resources.get("analysis_kind")
            and not request.steps
            else {}
        ),
    )


def replan_autonomous_research(
    previous_plan: AutonomousResearchPlan | Mapping[str, Any],
    answers: Sequence[ResearchClarificationAnswer | Mapping[str, Any]],
) -> AutonomousResearchPlan:
    """Validate answers for one persisted plan and derive a new read-only plan.

    This function deliberately accepts only clarification requests from the parent
    plan. It does not create decision objects, authorization, executable steps, or
    a continuation token.
    """

    import hashlib
    import json

    parent = AutonomousResearchPlan.model_validate(previous_plan)
    if not parent.plan_id.strip():
        raise ValueError("research_plan_parent_identity_missing")
    if parent.planning_status != "needs_information":
        raise ValueError("research_plan_clarification_window_expired")
    if not parent.clarification_requests:
        raise ValueError("research_plan_has_no_clarification_requests")
    if len({item.request_id for item in parent.clarification_requests}) != len(
        parent.clarification_requests
    ):
        raise ValueError("research_plan_clarification_identity_invalid")
    expected = {item.request_id: item for item in parent.clarification_requests}
    if len(answers) > 64:
        raise ValueError("clarification_answers_too_many")
    supplied: list[ResearchClarificationAnswer] = []
    seen: set[str] = set()
    for raw in answers:
        answer = (
            raw
            if isinstance(raw, ResearchClarificationAnswer)
            else ResearchClarificationAnswer.model_validate(raw)
        )
        if answer.request_id in seen:
            raise ValueError("clarification_answer_duplicate_request_id")
        if answer.request_id not in expected:
            raise ValueError("clarification_answer_request_id_unknown")
        seen.add(answer.request_id)
        request = expected[answer.request_id]
        _validate_clarification_answer_shape(request, answer.value)
        supplied.append(answer)
    if seen != set(expected):
        raise ValueError("clarification_answer_missing_request_id")

    canonical_answers = [
        {"request_id": answer.request_id, "value": answer.value}
        for answer in sorted(supplied, key=lambda item: item.request_id)
    ]
    canonical = json.dumps(
        canonical_answers, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    answer_digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    materials: list[str] = []
    context: list[dict[str, Any]] = []
    for answer in supplied:
        request = expected[answer.request_id]
        if request.reason_code == "materials_or_structure_source":
            values = answer.value if isinstance(answer.value, list) else [answer.value]
            materials.extend(str(value).strip() for value in values)
        else:
            context.append({"request_id": answer.request_id, "value": answer.value})
    materials = _unique_strings(materials)
    clarification_text = json.dumps(
        context, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    research_question = parent.research_question or {
        "surface_adsorption": "Calculate adsorption energy on a surface and report adsorption sites.",
        "diffusion": "Calculate a diffusion barrier on a surface.",
        "defect_stability": "Calculate defect formation energy.",
        "thermochemistry": "Calculate thermochemistry.",
        "single_point_energy": "Calculate a single-point energy.",
        "molecular_dynamics": "Run a molecular dynamics simulation.",
        "md_trajectory_analysis": "Analyze a molecular dynamics trajectory for energy.",
        "quantum_output_analysis": "Analyze existing quantum chemistry output.",
        "ml_screening": "Screen materials with machine learning.",
    }.get(parent.research_task_kind, parent.normalized_question)
    if context:
        research_question += (
            "\n用户澄清信息 (仅作为重新规划输入, 仍需独立科学决策): " + clarification_text
        )
    child_request = AutonomousResearchRequest(
        research_question=research_question,
        materials=materials,
        available_resources=deepcopy(parent.resource_scope),
        planning_context={
            "parent_plan_id": parent.plan_id,
            "clarification_answer_digest": answer_digest,
        },
        execute_requested=False,
    )
    child = build_autonomous_research_plan(child_request)
    return child.model_copy(
        update={
            "parent_plan_id": parent.plan_id,
            "replan_source": "clarification_answers",
            "clarification_answer_digest": answer_digest,
            # Preserve the parent's source-labelled characterization facts while
            # keeping clarification answers out of scientific decision objects.
            "observations": deepcopy(parent.observations),
        }
    )


def _validate_clarification_answer_shape(request: ResearchClarificationRequest, value: Any) -> None:
    if request.answer_type in {"text", "selection"}:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("clarification_answer_type_mismatch")
    elif request.answer_type == "path":
        values = value if isinstance(value, list) else [value]
        if not values or any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError("clarification_answer_type_mismatch")
        if any("\x00" in item for item in values):
            raise ValueError("clarification_answer_path_invalid")
    elif request.answer_type == "mapping":
        if not isinstance(value, dict):
            raise ValueError("clarification_answer_type_mismatch")
    elif request.answer_type == "boolean" and type(value) is not bool:
        raise ValueError("clarification_answer_type_mismatch")


_EXECUTABLE_TASK_FAMILIES = frozenset(
    {
        "surface_adsorption",
        "diffusion",
        "thermochemistry",
        "single_point_energy",
        "defect_stability",
        "ml_screening",
        "molecular_dynamics",
        "md_trajectory_analysis",
        "quantum_output_analysis",
    }
)


def _route_engine(route_spec: Mapping[str, Any]) -> str:
    """Derive engine ownership from method families, not arbitrary route prefixes."""
    engines = set()
    for profile in route_spec.get("method_profile_candidates", []):
        parts = str(profile).split(".")
        if len(parts) > 1:
            engines.add(
                {"structure_preview": "structure", "literature": "literature"}.get(
                    parts[1], parts[1]
                )
            )
    return next(iter(engines)) if len(engines) == 1 else "multi_engine" if engines else "unknown"


def _route_candidates_for_question(
    question: ResearchQuestionModel,
    *,
    research_task_kind: str,
    composite: bool = False,
    md_analysis_kind: str | None = None,
    quantum_output_engine: str | None = None,
) -> list[RouteCandidate]:
    if research_task_kind == "ambiguous":
        return []
    routed_question = question.model_copy(
        update={
            "target_system": {
                **question.target_system,
                "research_task_kind": research_task_kind,
                "md_analysis_kind": md_analysis_kind,
                "quantum_output_engine": quantum_output_engine,
            }
        }
    )
    # Only these exact routes correspond to the existing default project chain.
    # A catalogue entry or a tool name alone never proves a runner is available.
    connected_routes = {
        "surface_adsorption": "vasp_surface_adsorption",
        "diffusion": "vasp_neb",
        "thermochemistry": "gaussian_sp_opt_freq",
        "single_point_energy": "gaussian_single_point",
        "defect_stability": "vasp_defect_formation_energy",
        "ml_screening": "ml_screening",
        "molecular_dynamics": "md_molecular_dynamics",
    }
    if md_analysis_kind in {"rdf", "energy", "msd"}:
        connected_routes["md_trajectory_analysis"] = f"gromacs_{md_analysis_kind}_analysis"
    if quantum_output_engine in {"vasp", "gaussian"}:
        connected_routes["quantum_output_analysis"] = (
            f"{quantum_output_engine}_existing_output_analysis"
        )
    candidates = []
    for spec in route_specs_for_question(routed_question):
        workflow_type = str(spec["workflow_type"])
        connected = not composite and connected_routes.get(research_task_kind) == workflow_type
        candidates.append(
            RouteCandidate.model_validate(
                {
                    **spec,
                    "task_family": research_task_kind,
                    "engine": _route_engine(spec),
                    "rationale": (
                        "现有项目工具可编排此任务族;执行前仍须核验输入、方法、软件和资源。"
                        if connected
                        else "候选方法与产物用于路线预览;该路线尚未接通自动执行链。"
                    ),
                    "execution_available": connected,
                }
            )
        )
    return candidates


def _build_planning_steps(
    request: AutonomousResearchRequest,
    *,
    route_candidates: Sequence[RouteCandidate],
    needs_information: Sequence[str],
    observations: Sequence[ScientificObservation],
) -> list[AutonomousPlanningStep]:
    """Compile a reviewable candidate tree without creating executable steps.

    Caller-supplied tool steps are already an explicit execution contract. The
    planning tree is therefore only generated for the autonomous planning path,
    where it records what remains to be reviewed before a future decision package
    or project-tool chain can be admitted.
    """

    if request.steps:
        return []
    steps = [
        AutonomousPlanningStep(
            step_id="identify-question",
            stage_kind="identify_question",
            label="识别科研问题与目标体系",
            required_information=[
                item
                for item in needs_information
                if item
                in {
                    "target_system_missing",
                    "target_property_missing",
                    "research_task_kind_unclear",
                }
            ],
        ),
        AutonomousPlanningStep(
            step_id="review-characterization",
            stage_kind="review_characterization",
            label="审查已有表征与用户观察",
            depends_on=["identify-question"],
            required_information=[] if observations else ["characterization_observations_optional"],
        ),
    ]
    if not route_candidates:
        steps.append(
            AutonomousPlanningStep(
                step_id="route-selection",
                stage_kind="route_selection",
                label="补充路线选择所需信息",
                depends_on=["review-characterization"],
                required_information=list(needs_information),
            )
        )
        return steps
    for index, candidate in enumerate(route_candidates, start=1):
        route_id = f"candidate-route-{index}"
        input_id = f"input-readiness-{index}"
        gate_id = f"decision-gate-{index}"
        steps.extend(
            [
                AutonomousPlanningStep(
                    step_id=route_id,
                    stage_kind="candidate_route",
                    label=f"审查候选路线 {candidate.workflow_type}",
                    depends_on=["review-characterization"],
                    route_workflow_type=candidate.workflow_type,
                    required_information=[candidate.expected_evidence_level],
                ),
                AutonomousPlanningStep(
                    step_id=input_id,
                    stage_kind="input_readiness",
                    label=f"核对路线 {candidate.workflow_type} 的输入与资源",
                    depends_on=[route_id],
                    route_workflow_type=candidate.workflow_type,
                    required_information=list(needs_information),
                ),
                AutonomousPlanningStep(
                    step_id=gate_id,
                    stage_kind="decision_gate",
                    label=f"等待路线 {candidate.workflow_type} 的科学决策与授权门禁",
                    depends_on=[input_id],
                    route_workflow_type=candidate.workflow_type,
                    required_information=[
                        "research_decision_package",
                        "method_modeling_parameter_decisions",
                        "authorization_if_controlled",
                    ],
                ),
            ]
        )
    return steps


def _clarification_requests_for_information(
    needs_information: Sequence[str], *, route_candidates: Sequence[RouteCandidate]
) -> list[ResearchClarificationRequest]:
    route_stage_ids = [
        f"{stage}-{index}"
        for index, _candidate in enumerate(route_candidates, start=1)
        for stage in ("input-readiness", "decision-gate")
    ]
    requests: list[ResearchClarificationRequest] = []
    for reason_code in _unique_strings(needs_information):
        answer_type: Literal["text", "path", "selection", "mapping", "boolean"]
        if reason_code == "materials_or_structure_source":
            question = "请提供要研究的材料或结构文件路径\uff0c并说明每个路径对应的材料。"
            answer_type = "path"
            required_for = route_stage_ids or ["route-selection"]
        elif reason_code == "target_system_missing":
            question = "请说明研究对象\u3001组成和必要的结构或体系范围。"
            answer_type = "text"
            required_for = ["identify-question", "route-selection"]
        elif reason_code == "target_property_missing":
            question = "请说明希望计算或分析的目标性质\uff0c以及需要的输出形式。"
            answer_type = "text"
            required_for = ["identify-question", "route-selection"]
        elif reason_code == "research_task_kind_unclear":
            question = (
                "请明确要进行的任务类型\uff0c例如结构优化\u3001吸附能\u3001轨迹分析或已有输出解析。"
            )
            answer_type = "selection"
            required_for = ["identify-question", "route-selection"]
        elif reason_code.startswith("execution_route_unavailable:"):
            task_kind = reason_code.split(":", 1)[1]
            question = (
                f"当前任务类型 {task_kind} 只有候选路线\uff0c没有接通的自动执行链。"
                "请确认是否只需要路线预览\uff0c或提供经过批准的执行路线。"
            )
            answer_type = "selection"
            required_for = route_stage_ids or ["route-selection"]
        else:
            question = f"请补充规划所需信息\uff1a{reason_code}。"
            answer_type = "text"
            required_for = route_stage_ids or ["route-selection"]
        request_id = "clarification." + re.sub(r"[^A-Za-z0-9_.-]+", "_", reason_code)
        requests.append(
            ResearchClarificationRequest(
                request_id=request_id,
                reason_code=reason_code,
                question=question,
                answer_type=answer_type,
                required_for=required_for,
            )
        )
    return requests


_QUANTUM_OUTPUT_FIELDS = (
    "project_root",
    "task_id",
    "engine",
    "workdir",
    "remote_workdir",
    "backend",
    "target",
    "analysis_kind",
    "log_path",
    "gaussian_log_name",
    "vasp_output_dir",
    "artifact_names",
    "parser",
    "local_dir",
    "resources",
    "timeout_seconds",
    "run_id",
    "execution_mode",
    "dos_projection",
    "dos_elements",
    "analyze_arguments",
    "project_lease_path",
    "lease_id",
    "logical_task_id",
    "authorization_ticket_path",
)


def _quantum_existing_analysis_scope(
    request: AutonomousResearchRequest,
    question: ResearchQuestionModel,
) -> tuple[dict[str, Any], list[str]]:
    """Resolve an existing-output view, leaving path/content checks to its facade."""
    scope = deepcopy(request.available_resources)
    missing: list[str] = []
    nested = scope.get("analyze_arguments")
    if nested is not None and not isinstance(nested, dict):
        return scope, ["quantum_analyze_arguments_mapping_required"]
    for key, value in (nested or {}).items():
        if key in scope and key != "analyze_arguments" and scope[key] != value:
            missing.append(f"quantum_analysis_argument_conflict:{key}")
        elif key in _QUANTUM_OUTPUT_FIELDS:
            scope[key] = deepcopy(value)
    goal_engines: Any = question.target_system.get("requested_quantum_output_engines") or []
    if len(goal_engines) > 1:
        missing.append("multiple_quantum_output_engines_required")
    engine = _scope_string(scope, "engine")
    if engine and goal_engines and engine not in goal_engines:
        missing.append("quantum_output_engine_conflict")
    engine = engine or (goal_engines[0] if len(goal_engines) == 1 else None)
    if engine not in {"vasp", "gaussian"}:
        missing.append("quantum_output_engine_required")
        return scope, missing
    scope["engine"] = engine
    requested: Any = question.target_system.get("requested_quantum_output_analyses") or []
    # The existing VASP DOS facade retains the general output/convergence
    # observations and adds DOS from the same verified source snapshot.
    joint_dos = engine == "vasp" and set(requested) == {"dos", "convergence"}
    if len(requested) > 1 and not joint_dos:
        missing.append("multiple_quantum_output_analyses_required")
    kind = _scope_string(scope, "analysis_kind")
    if kind and requested and kind not in requested:
        missing.append("quantum_requested_observable_conflicts_with_analysis_kind")
    if joint_dos and kind not in {None, "dos"}:
        missing.append("quantum_joint_output_requires_dos_analysis")
    kind = kind or (
        "dos"
        if joint_dos
        else requested[0]
        if len(requested) == 1
        else "log"
        if engine == "gaussian"
        else "output"
    )
    scope["analysis_kind"] = kind
    if kind not in (
        {"output", "convergence", "dos"} if engine == "vasp" else {"log", "output", "convergence"}
    ):
        missing.append(f"{engine}_output_analysis_kind_required")
    if engine == "gaussian" and scope.get("parser") not in (None, "", "text_summary"):
        missing.append("gaussian_log_parser_required")
    backend = _scope_string(scope, "backend") or (
        "remote" if scope.get("remote_workdir") else "local"
    )
    scope["backend"] = backend
    if not _scope_string(scope, "project_root", "workspace_root"):
        missing.append("project_root_required")
    local_field = "vasp_output_dir" if engine == "vasp" else "log_path"
    other_field = "log_path" if engine == "vasp" else "vasp_output_dir"
    if scope.get(other_field) or (scope.get(local_field) and scope.get("remote_workdir")):
        missing.append("quantum_output_source_scope_conflict")
    if backend == "local":
        if scope.get("remote_workdir"):
            missing.append("quantum_output_source_scope_conflict")
        if not _scope_string(scope, local_field):
            missing.append(
                "vasp_output_dir_required" if engine == "vasp" else "gaussian_log_path_required"
            )
    elif backend in {"remote", engine, f"{engine}-slurm", f"{engine}_slurm"}:
        if scope.get(local_field):
            missing.append("quantum_output_source_scope_conflict")
        if not _scope_string(scope, "remote_workdir"):
            missing.append("remote_workdir_required")
        if not _scope_string(scope, "target", "cluster"):
            missing.append("target_required")
        if engine == "vasp" and not scope.get("artifact_names"):
            missing.append("vasp_artifact_names_required_for_read_only_collection")
        if engine == "gaussian" and not _scope_string(scope, "gaussian_log_name"):
            missing.append("gaussian_log_name_required")
    else:
        missing.append(f"{engine}_output_backend_required")
    return scope, missing


_MD_ANALYSIS_FIELDS = (
    "analysis_kind",
    "analysis_source_path",
    "analysis_output_name",
    "analysis_selection",
)
_MD_MSD_FIELDS = (
    "analysis_start_ps",
    "analysis_end_ps",
    "msd_restart_ps",
    "msd_max_lag_ps",
    "msd_fit_start_ps",
    "msd_fit_end_ps",
)
_MD_RDF_FIELDS = (
    "analysis_reference",
    "rdf_bin_width_nm",
    "rdf_max_radius_nm",
    "analysis_start_ps",
    "analysis_end_ps",
    "rdf_use_exclusions",
)


def _md_existing_analysis_needs_information(request: AutonomousResearchRequest) -> list[str]:
    """Analyze declared existing output, never implicitly start a simulation."""
    scope = request.available_resources
    if scope.get("analysis_kind") not in {"rdf", "energy", "msd"}:
        return ["gromacs_existing_output_analysis_route_required"]
    fields: tuple[str, ...] = (*_MD_ANALYSIS_FIELDS, "remote_workdir")
    if scope["analysis_kind"] in {"rdf", "msd"}:
        fields += (
            *(_MD_RDF_FIELDS if scope["analysis_kind"] == "rdf" else _MD_MSD_FIELDS),
            "tpr_path",
        )
    missing = [
        f"gromacs_{key}_required"
        for key in fields
        if scope.get(key) is None or scope.get(key) == ""
    ]
    if not _scope_string(scope, "target", "cluster"):
        missing.append("target_required")
    if not isinstance(scope.get("resources"), dict) or not scope["resources"]:
        missing.append("md_resources_required")
    if str(scope.get("backend") or "remote").lower() not in {
        "remote",
        "gromacs",
        "gromacs-slurm",
        "gromacs_slurm",
    }:
        missing.append("md_gromacs_remote_backend_required")
    return missing


def _md_path_invalid(value: str) -> bool:
    return (
        not value
        or "\\" in value
        or ".." in value.split("/")
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or value.startswith("//")
    )


def _md_input_locations(
    scope: Mapping[str, Any], materials: Sequence[str]
) -> tuple[list[tuple[str, str]], list[str]]:
    """Resolve prepared inputs on the remote POSIX filesystem, without staging."""
    root = _scope_string(scope, "remote_workdir") or ""
    if _md_path_invalid(root) or not root.startswith("/"):
        return [], ["md_remote_workdir_invalid"]
    root = posixpath.normpath(root)
    locations: list[tuple[str, str]] = []
    missing: list[str] = []
    directories: set[str] = set()
    for material in materials:
        if _md_path_invalid(material):
            missing.append("md_input_path_invalid")
            continue
        path = posixpath.normpath(posixpath.join(root, material))
        if not path.startswith(root.rstrip("/") + "/"):
            missing.append("md_input_path_outside_workdir")
            continue
        directory, filename = posixpath.split(path)
        if directory == root or directory in directories:
            missing.append("md_independent_workdirs_required")
        directories.add(directory)
        locations.append((directory, filename))
    return locations, missing


def _md_scope_needs_information(
    request: AutonomousResearchRequest,
    materials: Sequence[str],
) -> list[str]:
    """Admit only the prepared-input route, without inventing MD scientific choices."""
    scope = request.available_resources
    missing = []
    if len(materials) > 1:
        _, path_missing = _md_input_locations(scope, materials)
        missing.extend(path_missing)
        for key in ("analysis_source_path", "analysis_index_path"):
            value = scope.get(key)
            if value is not None and (
                not isinstance(value, str) or _md_path_invalid(value) or value.startswith("/")
            ):
                missing.append("md_branch_analysis_path_invalid")
    if not materials or any(not item.lower().endswith(".tpr") for item in materials):
        missing.append("md_prepared_tpr_required")
    concurrency = scope.get("max_concurrent_tasks", 1)
    if type(concurrency) is not int or concurrency <= 0:
        missing.append("md_max_concurrent_tasks_invalid")
    for key, aliases in (
        ("target", ("target", "cluster")),
        ("remote_workdir", ("remote_workdir",)),
    ):
        if not _scope_string(scope, *aliases):
            missing.append(f"{key}_required")
    if not isinstance(scope.get("resources"), dict) or not scope["resources"]:
        missing.append("md_resources_required")
    if str(scope.get("backend") or "remote").strip().lower() not in {
        "remote",
        "gromacs",
        "gromacs-slurm",
        "gromacs_slurm",
    }:
        missing.append("md_gromacs_remote_backend_required")
    if any(scope.get(key) is not None for key in (*_MD_ANALYSIS_FIELDS, "analysis_index_path")):
        missing.extend(
            f"gromacs_{key}_required"
            for key in _MD_ANALYSIS_FIELDS
            if not _scope_string(scope, key)
        )
        kind = _scope_string(scope, "analysis_kind")
        if kind and kind not in {"energy", "msd", "rdf"}:
            missing.append("gromacs_analysis_kind_unsupported")
        if kind in {"rdf", "msd"}:
            fields = _MD_RDF_FIELDS if kind == "rdf" else _MD_MSD_FIELDS
            missing.extend(f"gromacs_{key}_required" for key in fields if scope.get(key) is None)
    return missing


_QUANTUM_MATERIAL_FIELDS = frozenset(
    {
        "workdir",
        "remote_workdir",
        "module",
        "executable",
        "job_name",
        "parameters",
        "resources",
        "scientific_spec",
        "mpi_library",
        "mpi_type",
        "launcher",
        "manifest_path",
        "logical_task_id",
        "campaign_root",
        "remote_input_sources",
        "local_bundle_dir",
        "input_bundle_arguments",
        "materialize_arguments",
        "preflight_arguments",
        "live_probe",
        "artifact_names",
        "submit_arguments",
        "scheduler_dependency",
        "authorized_nodes",
        "include_scheduler",
        "include_progress",
        "collect_arguments",
        "local_dir",
        "analyze_arguments",
        "analysis_kind",
        "parser",
        "gaussian_log_name",
        "log_path",
        "vasp_output_dir",
        "dos_projection",
        "dos_elements",
        "analysis_source_path",
        "analysis_output_name",
        "analysis_selection",
        "analysis_index_path",
    }
)


def _quantum_material_scopes(
    request: AutonomousResearchRequest, materials: Sequence[str], *, engine: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """Resolve exact caller-selected configurations inside the shared project scope."""
    scope = request.available_resources
    if "material_settings" not in scope:
        return [], []
    settings = scope["material_settings"]
    if not isinstance(settings, dict):
        return [], ["quantum_material_settings_invalid"]
    if set(settings) != set(materials):
        return [], ["quantum_material_settings_keys_mismatch"]
    concurrency = scope.get("max_concurrent_tasks", 1)
    missing = []
    if type(concurrency) is not int or concurrency < 1:
        missing.append("quantum_max_concurrent_tasks_invalid")
    root = _scope_string(scope, "remote_root") or ""
    if _md_path_invalid(root) or not root.startswith("/") or root == "/":
        return [], [*missing, "quantum_remote_root_required"]
    root = posixpath.normpath(root)
    branches = []
    directories: list[str] = []
    local_directories: list[tuple[int, Path]] = []
    project = Path(_scope_string(scope, "project_root", "workspace_root") or ".").expanduser()
    project = project.resolve()
    base_task_id = _scope_string(scope, "task_id", "logical_task_id") or (
        "research-" + _plan_id_for_request(request).rsplit(".", 1)[-1][:12]
    )
    for index, material in enumerate(materials):
        if (
            engine == "gaussian"
            and not material.startswith("smiles:")
            and (
                _md_path_invalid(material)
                or material.startswith("/")
                or posixpath.normpath(material) != material
                or posixpath.splitext(material)[1].lower()
                not in {".gjf", ".com", ".xyz", ".mol", ".sdf"}
            )
        ):
            missing.append("quantum_gaussian_material_handle_invalid")
        selected = settings[material]
        if not isinstance(selected, dict):
            missing.append("quantum_material_settings_invalid")
            continue
        invalid = set(selected) - _QUANTUM_MATERIAL_FIELDS
        if invalid:
            missing.extend(
                "quantum_material_setting_not_allowed:" + str(key)
                for key in sorted(invalid, key=str)
            )
            continue
        branch = deepcopy({**scope, **selected})
        branch.pop("material_settings", None)
        directory = _scope_string(branch, "remote_workdir") or ""
        if _md_path_invalid(directory) or not directory.startswith("/"):
            missing.append("quantum_remote_workdir_invalid")
        else:
            directory = posixpath.normpath(directory)
            if not directory.startswith(root.rstrip("/") + "/"):
                missing.append("quantum_remote_workdir_outside_root")
            if any(
                directory == old
                or directory.startswith(old + "/")
                or old.startswith(directory + "/")
                for old in directories
            ):
                missing.append("quantum_independent_workdirs_required")
            directories.append(directory)
            branch["remote_workdir"] = directory
        task_id = f"{base_task_id}-{index + 1}" if len(materials) > 1 else base_task_id
        workdir = branch.get("workdir", branch.get("task_workdir"))
        local_values = [
            workdir if workdir is not None else f".chem-compute/tasks/{task_id}",
            branch.get("local_dir", f".chem-compute/collected/{task_id}"),
            branch.get("local_dir", f".chem-compute/{engine}/{task_id}"),
        ]
        if engine in {"vasp", "gaussian"}:
            bundle = branch.get("input_bundle_arguments")
            bundle = bundle if isinstance(bundle, dict) else {}
            if branch.get("local_bundle_dir") is not None or bundle.get("workdir") is not None:
                local_values.append(branch.get("local_bundle_dir") or bundle.get("workdir"))
        for value in local_values:
            if not isinstance(value, str) or not value.strip():
                missing.append("quantum_local_dir_invalid")
                continue
            local = Path(value).expanduser()
            if ".." in local.parts:
                missing.append("quantum_local_dir_invalid")
                continue
            local = (project / local).resolve()
            if not local.is_relative_to(project):
                missing.append("quantum_local_dir_outside_project")
            if any(
                owner != index
                and (local == old or local.is_relative_to(old) or old.is_relative_to(local))
                for owner, old in local_directories
            ):
                missing.append("quantum_independent_local_dirs_required")
            local_directories.append((index, local))
        branches.append(branch)
    return branches, missing


def _quantum_scope_needs_information(
    request: AutonomousResearchRequest, materials: Sequence[str], *, engine: str
) -> list[str]:
    if "material_settings" in request.available_resources:
        return _quantum_material_scopes(request, materials, engine=engine)[1]
    if len(materials) < 2:
        return []
    scope = request.available_resources
    missing = []
    if any(scope.get(key) for key in ("workdir", "task_workdir", "remote_workdir")):
        missing.append("quantum_independent_workdirs_required")
    if any(
        scope.get(key)
        for key in (
            "input_bundle_arguments",
            "materialize_arguments",
            "preflight_arguments",
            "remote_input_sources",
            "local_bundle_dir",
            "manifest_path",
        )
    ):
        missing.append("quantum_per_material_input_settings_required")
    return missing


def _quantum_stage_arguments(
    scope: Mapping[str, Any], arguments: dict[str, Any]
) -> tuple[dict[str, Any], ...]:
    """Bind declared settings to their public stage, not to every tool call.

    Prepare persists runtime scope in the existing task authority. Later calls
    hydrate it there, so a redacted derived plan never becomes a remote path.
    Stage-only options remain on their own calls and never alter the caller.
    """
    identity = {
        key: value
        for key, value in arguments.items()
        if key in {"project_root", "task_id", "engine", "workdir", "target", "backend", "execute"}
    }
    controls = {
        key: scope[key]
        for key in ("run_id", "timeout_seconds", "execution_mode")
        if scope.get(key) is not None
    }
    prepare = {
        **arguments,
        **controls,
        **{
            key: scope[key]
            for key in (
                "remote_root",
                "remote_workdir",
                "module",
                "executable",
                "job_name",
                "parameters",
                "scientific_spec",
                "mpi_library",
                "mpi_type",
                "launcher",
                "manifest_path",
                "logical_task_id",
                "campaign_root",
                "remote_input_sources",
                "local_bundle_dir",
                "input_bundle_arguments",
                "materialize_arguments",
                "preflight_arguments",
                "live_probe",
            )
            if scope.get(key) is not None
        },
    }
    stages = []
    for fields in (
        (
            "resources",
            "artifact_names",
            "submit_arguments",
            "scheduler_dependency",
            "authorized_nodes",
        ),
        ("include_scheduler", "include_progress"),
        ("resources", "artifact_names", "collect_arguments", "local_dir"),
        (
            "resources",
            "artifact_names",
            "analyze_arguments",
            "local_dir",
            "analysis_kind",
            "parser",
            "gaussian_log_name",
            "log_path",
            "vasp_output_dir",
            "dos_projection",
            "dos_elements",
            "analysis_source_path",
            "analysis_output_name",
            "analysis_selection",
            "analysis_index_path",
            *_MD_RDF_FIELDS,
            *_MD_MSD_FIELDS,
        ),
    ):
        stages.append(
            {
                **identity,
                **controls,
                **{key: scope[key] for key in fields if scope.get(key) is not None},
            }
        )
    if arguments.get("input_bundle_arguments"):
        prepare["input_bundle_arguments"] = {
            **dict(scope.get("input_bundle_arguments") or {}),
            **arguments["input_bundle_arguments"],
        }
    # Each stage owns nested resources/options; no branch or request shares them.
    return tuple(deepcopy(stage) for stage in (prepare, *stages))


def _default_tool_steps(
    request: AutonomousResearchRequest,
    *,
    research_task_kind: str,
    plan_id: str,
    materials: Sequence[str] | None = None,
) -> list[AutonomousToolStep]:
    """Build a conservative project-tool chain when Codex did not spell it out.

    The generated chain uses the existing project facade for preparation, submission,
    observation, collection, and analysis. It supplies only caller-declared scope and
    identifiers; engine methods and resource parameters remain the responsibility of
    the existing project facade. A running job is represented as a resumable wait,
    never as permission to enter collection or analysis early.
    """

    if research_task_kind == "ambiguous" or research_task_kind not in _EXECUTABLE_TASK_FAMILIES:
        return []
    scope = request.available_resources
    base_task_id = _scope_string(scope, "task_id", "logical_task_id") or (
        "research-" + plan_id.rsplit(".", 1)[-1][:12]
    )
    project_root = _scope_string(scope, "project_root", "workspace_root")
    arguments: dict[str, Any]
    if research_task_kind == "quantum_output_analysis":
        arguments = {
            key: deepcopy(scope[key])
            for key in _QUANTUM_OUTPUT_FIELDS
            if scope.get(key) is not None
        }
        arguments.update(
            task_id=base_task_id,
            project_root=project_root,
            execute=request.execute_requested,
            run_id=_scope_string(scope, "run_id")
            or f"{base_task_id}-{plan_id.rsplit('.', 1)[-1][:12]}",
        )
        target = _scope_string(scope, "target", "cluster")
        if target:
            arguments["target"] = target
        return [
            AutonomousToolStep(
                step_id="analyze",
                tool_name="chem_compute_project_analyze",
                arguments=arguments,
                stage_kind="analyze",
                terminal_statuses=["planned", "ok", "completed", "review", "blocked", "failed"],
                result_requirements=["parsed_result_or_scientific_review"],
            )
        ]
    if research_task_kind == "md_trajectory_analysis":
        if _md_existing_analysis_needs_information(request):
            return []
        arguments = {
            key: deepcopy(scope[key])
            for key in (
                "remote_workdir",
                "tpr_path",
                "module",
                "executable",
                "runtime_prefix",
                "resources",
                "timeout_seconds",
                "execution_mode",
                "local_dir",
                "analysis_index_path",
                *_MD_ANALYSIS_FIELDS,
                *_MD_RDF_FIELDS,
                *_MD_MSD_FIELDS,
            )
            if scope.get(key) is not None
        }
        arguments.update(
            task_id=base_task_id,
            engine="md",
            backend=_scope_string(scope, "backend") or "remote",
            target=_scope_string(scope, "target", "cluster"),
            execute=request.execute_requested,
            run_id=_scope_string(scope, "run_id")
            or f"{base_task_id}-{plan_id.rsplit('.', 1)[-1][:12]}",
        )
        if project_root:
            arguments["project_root"] = project_root
        return [
            AutonomousToolStep(
                step_id="analyze",
                tool_name="chem_compute_project_analyze",
                arguments=arguments,
                stage_kind="analyze",
                terminal_statuses=["planned", "ok", "completed", "review", "blocked", "failed"],
                result_requirements=["parsed_result_or_scientific_review"],
            )
        ]
    engine = {
        "surface_adsorption": "vasp",
        "diffusion": "vasp",
        "thermochemistry": "gaussian",
        "single_point_energy": "gaussian",
        "defect_stability": "vasp",
        "ml_screening": "ml",
        "molecular_dynamics": "md",
    }[research_task_kind]
    target = _scope_string(scope, "target", "cluster")
    backend = _scope_string(scope, "backend")
    steps: list[AutonomousToolStep] = []
    materials = [
        material.strip() for material in (materials or request.materials) if material.strip()
    ]
    md_locations = (
        _md_input_locations(scope, materials)[0] if engine == "md" and len(materials) > 1 else []
    )
    quantum_scopes = (
        _quantum_material_scopes(request, materials, engine=engine)[0]
        if engine in {"vasp", "gaussian"}
        else []
    )
    for index, material in enumerate(materials):
        branch_scope = quantum_scopes[index] if quantum_scopes else scope
        task_id = f"{base_task_id}-{index + 1}" if len(materials) > 1 else base_task_id
        suffix = f"-{index + 1}" if len(materials) > 1 else ""
        prepare_id = f"prepare{suffix}"
        submit_id = f"submit{suffix}"
        monitor_id = f"monitor{suffix}"
        collect_id = f"collect{suffix}"
        analyze_id = f"analyze{suffix}"
        arguments = {
            "task_id": task_id,
            "engine": engine,
            "task_family": research_task_kind,
            "execute": request.execute_requested,
        }
        for key, value in (
            ("project_root", project_root),
            ("target", target),
            ("backend", backend),
        ):
            if value:
                arguments[key] = value
        branch_workdir = _scope_string(branch_scope, "workdir", "task_workdir")
        if branch_workdir and (len(materials) == 1 or quantum_scopes):
            arguments["workdir"] = branch_workdir
        branch_resources = branch_scope.get("resources")
        if isinstance(branch_resources, dict):
            arguments["resources"] = dict(branch_resources)
        if engine == "md":
            arguments["backend"] = backend or "remote"
            declared_run_id = _scope_string(scope, "run_id")
            arguments["run_id"] = (
                declared_run_id + suffix
                if declared_run_id
                else f"{task_id}-{plan_id.rsplit('.', 1)[-1][:12]}"
            )
            for key in (
                "remote_workdir",
                "deffnm",
                "module",
                "executable",
                "job_name",
                "execution_mode",
                "timeout_seconds",
            ):
                if scope.get(key) is not None:
                    arguments[key] = scope[key]
        material_field = {
            "vasp": "structure_path",
            "gaussian": "input_file",
            "ml": "structure",
            "md": "tpr_path",
        }.get(engine)
        if material_field:
            arguments[material_field] = (
                posixpath.basename(material)
                if engine == "gaussian" and quantum_scopes
                else material
            )
        if engine == "gaussian" and (
            material.startswith("smiles:")
            or posixpath.splitext(material)[1].lower() in {".xyz", ".mol", ".sdf"}
        ):
            arguments["input_file"] = "input.gjf"
            arguments["input_bundle_arguments"] = {
                "smiles" if material.startswith("smiles:") else "structure_path": material[
                    len("smiles:") :
                ]
                if material.startswith("smiles:")
                else material
            }
        if md_locations:
            arguments["remote_workdir"], arguments["tpr_path"] = md_locations[index]
        submit_arguments = {**arguments, "execute": request.execute_requested}
        submit_dependencies = [prepare_id]
        resource_dependencies = []
        if md_locations or quantum_scopes:
            # Prepare every task authority before the first wait. Pending submits
            # hydrate their directory there, never from a redacted derived plan.
            submit_arguments.pop("remote_workdir", None)
            concurrency = scope.get("max_concurrent_tasks", 1)
            if index >= concurrency:
                resource_dependencies.append(f"monitor-{index + 1 - concurrency}")
        status_arguments = {
            key: arguments[key]
            for key in ("project_root", "task_id", "engine", "workdir", "target", "backend")
            if key in arguments
        }
        status_arguments["execute"] = request.execute_requested
        if engine == "md":
            # Later stages resolve the remote directory from the existing external
            # task authority. The derived research plan never stores that path.
            for key in (
                "tpr_path",
                "deffnm",
                "module",
                "executable",
                "job_name",
                "run_id",
                "timeout_seconds",
                "execution_mode",
            ):
                if key in arguments:
                    status_arguments[key] = arguments[key]
        collect_arguments = dict(status_arguments)
        if engine == "md" and scope.get("artifact_names") is not None:
            collect_arguments["artifact_names"] = scope["artifact_names"]
        analyze_arguments = dict(status_arguments)
        if engine == "md":
            analyze_arguments.pop("deffnm", None)
            analyze_arguments.pop("job_name", None)
            for key in (
                *_MD_ANALYSIS_FIELDS,
                *_MD_RDF_FIELDS,
                *_MD_MSD_FIELDS,
                "analysis_index_path",
            ):
                if scope.get(key) is not None:
                    analyze_arguments[key] = scope[key]
        if engine in {"vasp", "gaussian"}:
            (
                arguments,
                submit_arguments,
                status_arguments,
                collect_arguments,
                analyze_arguments,
            ) = _quantum_stage_arguments(branch_scope, arguments)
            if quantum_scopes and len(materials) > 1 and scope.get("run_id"):
                for stage_arguments in (
                    arguments,
                    submit_arguments,
                    status_arguments,
                    collect_arguments,
                    analyze_arguments,
                ):
                    stage_arguments["run_id"] = str(scope["run_id"]) + suffix
        branch_steps = [
            AutonomousToolStep(
                step_id=prepare_id,
                tool_name="chem_compute_project_prepare",
                arguments=arguments,
                stage_kind="prepare",
                terminal_statuses=["planned", "ok", "completed", "blocked", "failed"],
                result_requirements=["input_ready_or_explicit_blocker"],
            ),
            AutonomousToolStep(
                step_id=submit_id,
                tool_name="chem_compute_project_submit",
                arguments=submit_arguments,
                depends_on=submit_dependencies,
                after_terminal=resource_dependencies,
                stage_kind="submit",
                terminal_statuses=[
                    "planned",
                    "submitted",
                    "ok",
                    "completed",
                    "blocked",
                    "failed",
                ],
                result_requirements=["submission_or_explicit_blocker"],
            ),
            AutonomousToolStep(
                step_id=monitor_id,
                tool_name="chem_compute_project_status",
                arguments=status_arguments,
                depends_on=[submit_id],
                stage_kind="monitor",
                resume_policy="continue_until_terminal",
                terminal_statuses=[
                    "completed",
                    "collected",
                    "failed",
                    "blocked",
                    "cancelled",
                    "review",
                ],
                poll_after_seconds=30,
                result_requirements=["scheduler_or_engine_terminal_observation"],
            ),
            AutonomousToolStep(
                step_id=collect_id,
                tool_name="chem_compute_project_collect",
                arguments=collect_arguments,
                depends_on=[monitor_id],
                stage_kind="collect",
                terminal_statuses=[
                    "planned",
                    "collected",
                    "ok",
                    "completed",
                    "blocked",
                    "failed",
                ],
                result_requirements=["declared_artifacts_collected_or_explicit_blocker"],
            ),
            AutonomousToolStep(
                step_id=analyze_id,
                tool_name="chem_compute_project_analyze",
                arguments=analyze_arguments,
                depends_on=[collect_id],
                stage_kind="analyze",
                terminal_statuses=["planned", "ok", "completed", "review", "blocked", "failed"],
                result_requirements=["parsed_result_or_scientific_review"],
            ),
        ]
        steps.extend(
            branch_steps[:-1] if engine == "md" and not scope.get("analysis_kind") else branch_steps
        )
    if md_locations or quantum_scopes:
        # Persist every independent task context before the first remote wait;
        # a failed preparation must not become another branch's data dependency.
        return [step for step in steps if step.stage_kind == "prepare"] + [
            step for step in steps if step.stage_kind != "prepare"
        ]
    return steps


def _resolve_materials(request: AutonomousResearchRequest) -> list[str]:
    """Resolve explicitly supplied material handles without scanning or guessing paths."""

    candidates: list[Any] = list(request.materials)
    for key in ("materials", "material_sources", "structure_sources"):
        value = request.available_resources.get(key)
        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            candidates.extend(value)
    for key in ("structure_path", "input_file", "structure", "material", "tpr_path"):
        value = request.available_resources.get(key)
        if isinstance(value, str):
            candidates.append(value)
    return _unique_strings(candidates)


def _extract_characterization_observations(
    characterization: str | list[str] | dict[str, Any],
) -> list[ScientificObservation]:
    """Extract small, typed observations while preserving the original source text.

    This deliberately does not interpret observations as method parameters. It only
    makes user-provided evidence searchable and visible to later scientific routing.
    """

    import hashlib

    rows: list[tuple[str, Any, str | None, str]] = []
    if isinstance(characterization, Mapping):
        for key, value in characterization.items():
            if isinstance(value, Mapping) and "value" in value:
                rows.append((str(key), value.get("value"), _optional_unit(value), str(value)))
            elif isinstance(value, (str, int, float, bool)):
                rows.append((str(key), value, None, str(value)))
    else:
        pieces = characterization if isinstance(characterization, list) else [characterization]
        for piece in pieces:
            if not isinstance(piece, str) or not piece.strip():
                continue
            text = piece.strip()
            match = re.match(
                r"^\s*([^:=]{1,64})\s*[:=]\s*([-+]?\d+(?:\.\d+)?)\s*([A-Za-zµÅ/%^0-9.-]+)?\s*$",
                text,
            )
            if match:
                number = float(match.group(2))
                parsed_value: int | float = int(number) if number.is_integer() else number
                rows.append((match.group(1).strip(), parsed_value, match.group(3), text))
            else:
                rows.append(("observation", text, None, text))
    observations: list[ScientificObservation] = []
    for key, value, unit, raw in rows:
        if not isinstance(value, (str, int, float, bool)) or isinstance(value, bytes):
            continue
        canonical = f"{key}|{value}|{unit or ''}|{raw}"
        observation_id = "obs." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
        observations.append(
            ScientificObservation(
                observation_id=observation_id,
                key=_safe_observation_key(key),
                value=value,
                unit=unit,
                raw=raw,
            )
        )
    return observations


def _candidate_methods_for_question(research_task_kind: str) -> list[CandidateMethod]:
    routes: dict[str, list[tuple[str, str, str]]] = {
        "surface_adsorption": [
            (
                "vasp",
                "method.vasp.surface_adsorption.v1",
                "比较表面吸附构型和吸附能,需要先审查表面模型、覆盖度和参考态。",
            ),
            (
                "vasp",
                "method.vasp.site_coverage_screen.v1",
                "对多个位点或覆盖度做候选筛选,筛选结果仍需独立收敛和资格检查。",
            ),
        ],
        "diffusion": [
            (
                "vasp",
                "method.vasp.neb_diffusion.v1",
                "迁移势垒通常需要端点审查和 NEB,不能仅凭两个静态能量得出能垒。",
            )
        ],
        "single_point_energy": [
            (
                "gaussian",
                "method.gaussian.single_point.v1",
                "固定几何的单点能;方法、基组、电荷和自旋需要显式给出。",
            )
        ],
        "thermochemistry": [
            (
                "gaussian",
                "method.gaussian.thermochemistry.v1",
                "适用于分子几何、频率和热化学候选,方法和基组需要按体系复核。",
            ),
            (
                "vasp",
                "method.vasp.reaction_energy.v1",
                "固体或表面反应能量可以走 DFT 反应能路线,参考态必须显式绑定。",
            ),
        ],
        "defect_stability": [
            (
                "vasp",
                "method.vasp.defect_formation_energy.v1",
                "缺陷形成能需要化学势、超胞、有限尺寸和电荷修正信息。",
            )
        ],
        "ml_screening": [
            (
                "ml",
                "method.ml.candidate_screening.v1",
                "用于候选排序和预筛选,预测不能替代独立高等级计算或实验验证。",
            )
        ],
    }
    return [
        CandidateMethod(
            method_id=method_id,
            engine=engine,
            task_family=research_task_kind,
            rationale=rationale,
        )
        for engine, method_id, rationale in routes.get(research_task_kind, [])
    ]


def _optional_unit(value: Mapping[str, Any]) -> str | None:
    for key in ("unit", "units"):
        unit = value.get(key)
        if isinstance(unit, str) and unit.strip():
            return unit.strip()
    return None


def _safe_observation_key(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "_", value.strip())
    return normalized.strip("_")[:96] or "observation"


def _unique_strings(values: Sequence[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        item = value.strip()
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _scope_string(scope: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = scope.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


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


ToolInvoker = Callable[[str, dict[str, Any]], Mapping[str, Any]]

_ALLOWED_TOOL_PREFIXES = ("chem_compute_project_",)
_WAITING_LIFECYCLES = frozenset(
    {"submitted", "queued", "running", "observed", "waiting", "pending"}
)
_ALLOWED_PROJECT_TOOLS = PROJECT_TOOL_ALLOWLIST


def _step_status(step: AutonomousToolStep, result: Mapping[str, Any]) -> str:
    stage_receipt = _workflow_stage_receipt(result)
    if stage_receipt is not None:
        return str(stage_receipt.get("state") or "unknown").lower()
    lifecycle = _lifecycle_status(result)
    if lifecycle in {"failed", "blocked", "cancelled", "review"}:
        return lifecycle
    return str(result.get("status") or "unknown").lower()


def _step_waiting(step: AutonomousToolStep, recorded: AutonomousStepResult) -> bool:
    stage_receipt = _workflow_stage_receipt(recorded.result)
    if stage_receipt is not None:
        return str(stage_receipt.get("state") or "").lower() == "waiting"
    return (
        step.stage_kind == "monitor" and _lifecycle_status(recorded.result) in _WAITING_LIFECYCLES
    )


def _step_succeeded(step: AutonomousToolStep, recorded: AutonomousStepResult) -> bool:
    stage_receipt = _workflow_stage_receipt(recorded.result)
    if stage_receipt is not None:
        return str(stage_receipt.get("state") or "").lower() == "completed"
    successful = {"ok", "completed", "submitted", "running", "planned"}
    if step.stage_kind in {"monitor", "collect"}:
        successful.add("collected")
    return recorded.status in successful and not _step_waiting(step, recorded)


def _workflow_stage_receipt(result: Mapping[str, Any]) -> Mapping[str, Any] | None:
    value = result.get("stage_receipt")
    if result.get("workflow_recipe_receipt") is True and isinstance(value, Mapping):
        return value
    return None


def _terminal_dependency_satisfied(
    step_id: str,
    by_id: Mapping[str, AutonomousToolStep],
    recorded: Mapping[str, AutonomousStepResult],
) -> bool:
    """A remote error is never proof that a scheduler slot has been released."""
    monitor = by_id[step_id]
    observation = recorded.get(step_id)
    if observation is None:
        return False
    submit = by_id[monitor.depends_on[0]]
    submission = recorded.get(submit.step_id)
    if submission is None:
        return False
    if observation.status == "skipped":
        # No submit was invoked on this branch. Preserve the preceding slot
        # condition so a skipped branch cannot bypass an uncertain remote job.
        return submission.status == "skipped" and all(
            _terminal_dependency_satisfied(parent, by_id, recorded)
            for parent in submit.after_terminal
        )
    result = observation.result
    details = result.get("details")
    details = details if isinstance(details, Mapping) else {}
    confirmed = result.get(
        "scheduler_terminal_confirmed", details.get("scheduler_terminal_confirmed")
    )
    if confirmed is not True or _lifecycle_status(result) not in {
        "completed",
        "collected",
        "failed",
        "cancelled",
    }:
        return False
    expected = submission.result.get("job_id") or monitor.arguments.get("job_id")
    scheduler = details.get("scheduler")
    scheduler = scheduler if isinstance(scheduler, Mapping) else {}
    identities = [value for value in (result.get("job_id"), scheduler.get("job_id")) if value]
    return bool(expected and identities) and all(
        str(value) == str(expected) for value in identities
    )


def _skipped_step(
    step: AutonomousToolStep, blocked_by: list[str], reason: str
) -> AutonomousStepResult:
    return AutonomousStepResult(
        step_id=step.step_id,
        tool_name=step.tool_name,
        status="skipped",
        result={"status": "skipped", "blocked_by": blocked_by, "reason": reason},
    )


def _unsuccessful_dependencies(
    step: AutonomousToolStep,
    by_id: Mapping[str, AutonomousToolStep],
    recorded: Mapping[str, AutonomousStepResult],
) -> list[str]:
    return [
        parent
        for parent in step.depends_on
        if parent in recorded
        and not _step_waiting(by_id[parent], recorded[parent])
        and not _step_succeeded(by_id[parent], recorded[parent])
    ]


def _recipe_attempt_id(plan_id: str, stage_id: str) -> str:
    import hashlib

    digest = hashlib.sha256(f"{plan_id}:{stage_id}".encode()).hexdigest()[:20]
    return f"attempt.{digest}"


def _recipe_steps(recipe: WorkflowRecipe) -> list[AutonomousToolStep]:
    return [
        AutonomousToolStep(
            step_id=stage.stage_id,
            tool_name=stage.tool_name,
            depends_on=list(stage.depends_on),
            stage_kind=stage.stage_kind,
        )
        for stage in recipe.stages
    ]


def _stage_receipt_from_result(result: Mapping[str, Any]) -> StageReceipt:
    value = _workflow_stage_receipt(result)
    if value is None:
        raise ValueError("workflow_stage_receipt_missing")
    return StageReceipt.model_validate(value)


def _validate_recipe_history(
    recipe: WorkflowRecipe,
    records: Mapping[str, AutonomousStepResult],
    resume_stage_receipts: Mapping[str, StageReceipt],
    plan_id: str,
) -> None:
    by_stage = {stage.stage_id: stage for stage in recipe.stages}
    for step_id, item in records.items():
        stage = by_stage.get(step_id)
        if stage is None or item.tool_name != stage.tool_name or item.status == "waiting":
            raise ValueError("workflow_receipt_stage_identity_mismatch")
        receipt = _stage_receipt_from_result(item.result)
        if (
            receipt.identity[:3] != (plan_id, recipe.recipe_id, stage.stage_id)
            or item.result.get("attempt_id") != receipt.attempt_id
            or item.status != receipt.state
            or receipt.preview
        ):
            raise ValueError("workflow_receipt_attempt_identity_mismatch")
    for stage_id, receipt in resume_stage_receipts.items():
        stage = by_stage.get(stage_id)
        checked = StageReceipt.model_validate(receipt.model_dump(mode="python"))
        if (
            stage is None
            or checked.state != "waiting"
            or checked.identity[:3] != (plan_id, recipe.recipe_id, stage_id)
        ):
            raise ValueError("workflow_resume_stage_identity_mismatch")


def _recipe_receipt_projection(
    plan: WorkflowPlan | None,
    records: Mapping[str, AutonomousStepResult],
    *,
    state: str,
) -> dict[str, Any]:
    if plan is None:
        return {}
    mapped_state = (
        state
        if state
        in {"planned", "ready", "running", "waiting", "completed", "failed", "cancelled", "blocked"}
        else "failed"
    )
    checked_plan = WorkflowPlan.model_validate(
        plan.model_dump(mode="json") | {"state": mapped_state, "preview": False}
    )
    receipts: list[StageReceipt] = []
    handoffs: list[NextStageHandoff] = []
    for item in records.values():
        try:
            receipts.append(_stage_receipt_from_result(item.result))
        except ValueError:
            continue
        values = item.result.get("handoffs")
        if isinstance(values, list):
            handoffs.extend(NextStageHandoff.model_validate(value) for value in values)
    return {
        "workflow_plan": checked_plan,
        "stage_receipts": receipts,
        "next_stage_handoffs": handoffs,
    }


def _preview_registered_recipe(
    *,
    request: AutonomousResearchRequest,
    registry: WorkflowRecipeRegistry,
    recipe: WorkflowRecipe,
    plan_id: str,
) -> AutonomousRunReceipt:
    workflow_plan = registry.build_plan(plan_id, recipe, preview=True)
    receipts = [
        StageReceipt(
            workflow_id=plan_id,
            recipe_id=recipe.recipe_id,
            stage_id=stage.stage_id,
            attempt_id=_recipe_attempt_id(plan_id, f"preview.{stage.stage_id}"),
            state="planned",
            preview=True,
            source_mode="preview",
            side_effect_level="none",
            legacy_status="planned",
        )
        for stage in recipe.stages
    ]
    return AutonomousRunReceipt(
        status="planned",
        plan_id=plan_id,
        next_action="Review the registered recipe plan, then explicitly execute it.",
        qualification_ceiling="dry_run",
        workflow_plan=workflow_plan,
        stage_receipts=receipts,
    )


def _invoke_registered_recipe_stage(
    *,
    step: AutonomousToolStep,
    stage: WorkflowRecipeStage,
    recipe: WorkflowRecipe,
    inputs: Mapping[str, Any],
    registry: WorkflowRecipeRegistry,
    invoke_tool: ToolInvoker,
    completed: Mapping[str, AutonomousStepResult],
    resume_stage_receipts: Mapping[str, StageReceipt],
    workflow_id: str,
    resume_token: str | None,
    project_root: str | None,
) -> Mapping[str, Any]:
    if step.tool_name != stage.tool_name:
        raise ValueError("workflow_step_tool_identity_mismatch")
    workflow_stage = StageSpec(
        workflow_id=workflow_id,
        recipe_id=recipe.recipe_id,
        stage_id=stage.stage_id,
        tool_name=stage.tool_name,
        depends_on=stage.depends_on,
        side_effect_level=stage.side_effect_level,
    )
    predecessor_receipts: dict[str, StageReceipt] = {}
    handoffs: list[NextStageHandoff] = []
    for predecessor in stage.depends_on:
        previous = completed.get(predecessor)
        if previous is None:
            raise ValueError("workflow_predecessor_receipt_missing")
        receipt = _stage_receipt_from_result(previous.result)
        if (
            receipt.identity[:3] != (workflow_id, recipe.recipe_id, predecessor)
            or previous.result.get("attempt_id") != receipt.attempt_id
        ):
            raise ValueError("workflow_predecessor_attempt_mismatch")
        operational_handoff = bool(receipt.output_refs) and all(
            ref.media_type
            in {
                "application/vnd.chem-compute.scheduler-job+json",
                "application/vnd.chem-compute.scheduler-observation+json",
            }
            for ref in receipt.output_refs
        )
        if (
            receipt.state != "completed"
            or not receipt.output_refs
            or not (receipt.output_collected or operational_handoff)
        ):
            raise ValueError("workflow_predecessor_output_unavailable")
        handoffs.append(build_next_stage_handoff(receipt, workflow_stage))
        predecessor_receipts[predecessor] = receipt

    arguments: dict[str, Any] = {}
    for name, source in stage.argument_sources.items():
        arguments[name] = _resolve_recipe_source(source, inputs, predecessor_receipts, handoffs)

    resumed = resume_stage_receipts.get(stage.stage_id)
    stage_continuation_token = None
    if resumed is not None:
        stage_continuation_token = resumed.continuation_token or resumed.pending_task_run_attempt
        resumed = resume_waiting_receipt(
            resumed,
            attempt_id=resumed.attempt_id,
            continuation_token=resumed.continuation_token,
            task_run_attempt=resumed.pending_task_run_attempt,
        )
    attempt_id = resumed.attempt_id if resumed else _recipe_attempt_id(workflow_id, stage.stage_id)
    invocation = WorkflowStepInvocation(
        workflow_id=workflow_id,
        recipe_id=recipe.recipe_id,
        stage=stage,
        attempt_id=attempt_id,
        arguments=arguments,
        project_root=project_root,
        handoffs=tuple(handoffs),
        resume_token=resume_token,
        stage_continuation_token=stage_continuation_token,
    )
    adapter = registry.adapter(stage, mode="execute")
    tool_invoked = False

    def invoke_registered_tool(tool_name: str, tool_arguments: dict[str, Any]) -> Mapping[str, Any]:
        nonlocal tool_invoked
        if tool_name != stage.tool_name or tool_invoked:
            raise ValueError("workflow_adapter_tool_identity_mismatch")
        tool_invoked = True
        return invoke_tool(stage.tool_name, dict(tool_arguments))

    raw = adapter.handler(invocation, invoke_registered_tool)
    if isinstance(raw, StageReceipt):
        receipt = StageReceipt.model_validate(raw.model_dump(mode="python"))
    elif isinstance(raw, Mapping):
        receipt_payload = raw.get("stage_receipt", raw)
        if not isinstance(receipt_payload, Mapping):
            raise ValueError("workflow_adapter_stage_receipt_missing")
        receipt = StageReceipt.model_validate(receipt_payload)
    else:
        raise ValueError("workflow_adapter_stage_receipt_invalid")
    if (
        receipt.identity != (workflow_id, recipe.recipe_id, stage.stage_id, attempt_id)
        or receipt.preview
        or receipt.side_effect_level != stage.side_effect_level
    ):
        raise ValueError("workflow_adapter_stage_identity_or_mode_mismatch")
    expected_refs = tuple(ref for handoff in handoffs for ref in handoff.input_refs)
    expected_predecessors = tuple(
        dict.fromkeys(ref for handoff in handoffs for ref in handoff.predecessor_refs)
    )
    if receipt.input_refs != expected_refs or receipt.predecessor_refs != expected_predecessors:
        raise ValueError("workflow_adapter_input_identity_mismatch")
    expected_hash = output_refs_sha256(expected_refs) if expected_refs else None
    if receipt.input_hash != expected_hash:
        raise ValueError("workflow_adapter_input_hash_mismatch")
    payload = receipt.to_legacy_payload()
    payload.update(
        {
            "status": receipt.state,
            "attempt_id": receipt.attempt_id,
            "stage_receipt": receipt.model_dump(mode="json"),
            "workflow_recipe_receipt": True,
            "handoffs": [handoff.model_dump(mode="json") for handoff in handoffs],
        }
    )
    return payload


def _resolve_recipe_source(
    source: RecipeParameterSource,
    inputs: Mapping[str, Any],
    predecessors: Mapping[str, StageReceipt],
    handoffs: Sequence[NextStageHandoff],
) -> Any:
    if source.source == "recipe_input":
        if source.input_name not in inputs:
            raise ValueError("workflow_recipe_input_missing")
        return inputs[source.input_name]
    stage_id = source.predecessor_stage
    receipt = predecessors.get(stage_id or "")
    if receipt is None:
        raise ValueError("workflow_predecessor_receipt_missing")
    if source.source == "receipt_field":
        value = getattr(receipt, str(source.receipt_field))
        if value is None:
            raise ValueError("workflow_predecessor_receipt_field_missing")
        return value
    handoff = next(
        (item for item in handoffs if item.predecessor_refs == (receipt.receipt_ref,)), None
    )
    if (
        handoff is None
        or source.output_index is None
        or source.output_index >= len(handoff.input_refs)
    ):
        raise ValueError("workflow_predecessor_output_ref_missing")
    return handoff.input_refs[source.output_index].model_dump(mode="json")


def orchestrate_autonomous_research(
    request: AutonomousResearchRequest,
    invoke_tool: ToolInvoker,
    *,
    initial_completed_steps: Sequence[AutonomousStepResult] = (),
    plan_id: str | None = None,
    recipe_registry: WorkflowRecipeRegistry | None = None,
    resume_stage_receipts: Mapping[str, StageReceipt] | None = None,
    resume_token: str | None = None,
) -> AutonomousRunReceipt:
    """Advance independent branches while isolating failed data and uncertain jobs."""
    completed = {step.step_id: step for step in initial_completed_steps}
    plan_id = plan_id or _plan_id_for_request(request)
    registry: WorkflowRecipeRegistry | None = None
    recipe: WorkflowRecipe | None = None
    workflow_plan: WorkflowPlan | None = None
    resume_receipts = dict(resume_stage_receipts or {})
    step_invoker = None
    if request.recipe_id is not None:
        registry = recipe_registry or get_default_workflow_recipe_registry()
        try:
            mode = "execute" if request.execute_requested else "preview"
            recipe = registry.recipe(request.recipe_id, mode=mode, inputs=request.recipe_inputs)
            inputs = validate_recipe_inputs(recipe, request.recipe_inputs)
            recipe_steps = _recipe_steps(recipe)
            if request.steps and request.steps != recipe_steps:
                raise ValueError("workflow_recipe_steps_mismatch")
            _validate_recipe_history(recipe, completed, resume_receipts, plan_id)
            workflow_plan = registry.build_plan(
                plan_id, recipe, preview=not request.execute_requested
            )
        except (ValueError, TypeError) as exc:
            return AutonomousRunReceipt(
                status="blocked",
                plan_id=plan_id,
                blockers=[str(exc)],
                next_action="Select a registered recipe and provide its declared inputs.",
            )
        if not request.execute_requested:
            return _preview_registered_recipe(
                request=request,
                registry=registry,
                recipe=recipe,
                plan_id=plan_id,
            )
        request = request.model_copy(update={"steps": recipe_steps})
        stage_by_id = {stage.stage_id: stage for stage in recipe.stages}

        def invoke_registered_step(
            step: AutonomousToolStep, arguments: dict[str, Any]
        ) -> Mapping[str, Any]:
            stage = stage_by_id.get(step.step_id)
            if stage is None:
                raise ValueError("workflow_step_not_registered")
            return _invoke_registered_recipe_stage(
                step=step,
                stage=stage,
                recipe=recipe,
                inputs=inputs,
                registry=registry,
                invoke_tool=invoke_tool,
                completed=completed,
                resume_stage_receipts=resume_receipts,
                workflow_id=plan_id,
                resume_token=resume_token,
                project_root=_scope_string(
                    request.available_resources, "project_root", "workspace_root"
                ),
            )

        step_invoker = invoke_registered_step
    ordered = _topological_order(request.steps)
    by_id = {step.step_id: step for step in ordered}
    # Reject an invalid tool plan before any independent side effect.
    for step in ordered:
        if not _is_allowed_project_tool(step.tool_name) and not (
            recipe is not None and step.tool_name == "chem_compute_call_tool"
        ):
            return AutonomousRunReceipt(
                status="blocked",
                plan_id=plan_id,
                completed_steps=list(completed.values()),
                blocked_step=step.step_id,
                blockers=["tool_not_allowed_for_research_orchestration"],
                next_action="Revise the internal tool plan to use an allowed project operation.",
            )
    waiting: list[AutonomousToolStep] = []
    deferred: list[AutonomousToolStep] = []
    for step in ordered:
        if step.step_id in completed:
            continue
        failed_parents = _unsuccessful_dependencies(step, by_id, completed)
        if failed_parents:
            completed[step.step_id] = _skipped_step(step, failed_parents, "upstream_unsuccessful")
            continue
        if any(
            parent not in completed or not _step_succeeded(by_id[parent], completed[parent])
            for parent in step.depends_on
        ) or any(
            not _terminal_dependency_satisfied(parent, by_id, completed)
            for parent in step.after_terminal
        ):
            deferred.append(step)
            continue
        try:
            arguments = dict(step.arguments)
            result = dict(
                step_invoker(step, arguments)
                if step_invoker is not None
                else invoke_tool(step.tool_name, arguments)
            )
        except Exception as exc:
            result = {"status": "error", "blockers": [type(exc).__name__]}
        recorded = AutonomousStepResult(
            step_id=step.step_id,
            tool_name=step.tool_name,
            status=_step_status(step, result),
            result=result,
        )
        completed[step.step_id] = recorded
        if _step_waiting(step, recorded):
            waiting.append(step)
    if not waiting:
        # Nothing can resolve the remaining resource waits in this invocation.
        # Record them without dispatch; never infer remote termination from an error.
        for step in deferred:
            failed_parents = _unsuccessful_dependencies(step, by_id, completed)
            blocked_by = failed_parents or [
                parent
                for parent in step.after_terminal
                if not _terminal_dependency_satisfied(parent, by_id, completed)
            ]
            completed[step.step_id] = _skipped_step(
                step,
                blocked_by or step.depends_on,
                "upstream_unsuccessful" if failed_parents else "terminal_not_confirmed",
            )
    failed = [
        step.step_id
        for step in ordered
        if step.step_id in completed
        and completed[step.step_id].status != "skipped"
        and not _step_waiting(step, completed[step.step_id])
        and not _step_succeeded(step, completed[step.step_id])
    ]
    skipped = [
        step.step_id
        for step in ordered
        if step.step_id in completed and completed[step.step_id].status == "skipped"
    ]
    blockers = _unique_strings(
        [
            blocker
            for step_id in failed
            for blocker in (
                completed[step_id].result.get("blockers") or [f"step_{completed[step_id].status}"]
            )
        ]
    )
    if any(
        completed[step_id].result.get("reason") == "terminal_not_confirmed" for step_id in skipped
    ):
        blockers.append("resource_terminal_not_confirmed")
    common: dict[str, Any] = {
        "plan_id": plan_id,
        "completed_steps": list(completed.values()),
        "failed_steps": failed,
        "skipped_steps": skipped,
        "blockers": blockers,
        "blocked_step": failed[0] if failed else None,
        "needs_user_intervention": bool(failed or (skipped and not waiting)),
        "qualification_ceiling": "engineering_check" if completed else "not_qualified",
    }
    if waiting:
        current = waiting[0]
        workflow_fields = _recipe_receipt_projection(workflow_plan, completed, state="waiting")
        return AutonomousRunReceipt(
            **common,
            **workflow_fields,
            status="waiting",
            next_action="独立分支继续观察、收回和分析;失败分支及其后继已隔离,不会自动重投。",
            current_stage=current.step_id,
            waiting_stages=[step.step_id for step in waiting],
            next_stage=next(
                (step.step_id for step in ordered if current.step_id in step.depends_on), None
            ),
            needs_continuation=True,
            resume_token=_resume_token(request, current, completed[current.step_id].result),
        )
    if failed or skipped:
        parents = {parent for step in ordered for parent in step.depends_on + step.after_terminal}
        independent_success = any(
            step.step_id not in parents
            and step.step_id in completed
            and _step_succeeded(step, completed[step.step_id])
            for step in ordered
        )
        status = (
            "partial_failed"
            if independent_success
            else ("blocked" if not failed or completed[failed[0]].status == "blocked" else "failed")
        )
        workflow_fields = _recipe_receipt_projection(workflow_plan, completed, state=status)
        return AutonomousRunReceipt(
            **common,
            **workflow_fields,
            status=status,
            current_stage=failed[0] if failed else skipped[0],
            next_action="独立分支的结果已保留;核对失败原因和不确定作业后再制定恢复方案,不要重放原提交。",
        )
    status = "completed" if completed else "planned"
    workflow_fields = _recipe_receipt_projection(workflow_plan, completed, state=status)
    return AutonomousRunReceipt(
        **common,
        **workflow_fields,
        status=status,
        next_action="Review the collected calculation results and scientific limitations.",
        current_stage=ordered[-1].step_id if ordered else None,
    )


def continue_autonomous_research(
    request: AutonomousResearchRequest,
    previous_receipt: AutonomousRunReceipt,
    invoke_tool: ToolInvoker,
    *,
    recipe_registry: WorkflowRecipeRegistry | None = None,
) -> AutonomousRunReceipt:
    """Re-observe waiting jobs; never replay successful, failed or skipped calls."""
    registry = (
        (recipe_registry or get_default_workflow_recipe_registry()) if request.recipe_id else None
    )
    recipe = None
    if registry is not None and request.recipe_id is not None:
        try:
            recipe = registry.recipe(request.recipe_id, mode="execute", inputs=request.recipe_inputs)
        except (ValueError, TypeError):
            recipe = None
    if recipe is not None and not request.steps:
        request = request.model_copy(update={"steps": _recipe_steps(recipe)})
    current_stage = previous_receipt.current_stage
    by_id = {step.step_id: step for step in request.steps}
    ordered = _topological_order(request.steps)
    waiting_ids = previous_receipt.waiting_stages or ([current_stage] if current_stage else [])
    waiting_set = set(waiting_ids)
    recorded = {step.step_id: step for step in previous_receipt.completed_steps}

    def history_consistent() -> bool:
        if not recorded.keys() <= by_id.keys():
            return False
        if request.recipe_id is not None:
            if recipe is None or request.steps != _recipe_steps(recipe):
                return False
            try:
                waiting_receipts = {
                    step_id: _stage_receipt_from_result(recorded[step_id].result)
                    for step_id in waiting_ids
                    if step_id in recorded
                }
                prior_records = {
                    step_id: item
                    for step_id, item in recorded.items()
                    if step_id not in waiting_set
                }
                _validate_recipe_history(
                    recipe,
                    prior_records,
                    waiting_receipts,
                    _plan_id_for_request(request),
                )
            except (ValueError, TypeError):
                return False
        actual_waiting, failed, skipped = [], [], []
        for step in ordered:
            item = recorded.get(step.step_id)
            if item is None:
                continue
            if item.tool_name != step.tool_name:
                return False
            failed_parents = _unsuccessful_dependencies(step, by_id, recorded)
            if item.status == "skipped":
                # The original causal parent remains sufficient when another
                # upstream job fails in a later continuation.
                causal_parents = item.result.get("blocked_by")
                if (
                    not isinstance(causal_parents, list)
                    or not causal_parents
                    or any(not isinstance(parent, str) for parent in causal_parents)
                    or len(set(causal_parents)) != len(causal_parents)
                    or not set(causal_parents) <= set(failed_parents)
                    or item != _skipped_step(step, causal_parents, "upstream_unsuccessful")
                ):
                    return False
                skipped.append(step.step_id)
                continue
            if item.status != _step_status(step, item.result):
                return False
            if any(
                parent not in recorded or not _step_succeeded(by_id[parent], recorded[parent])
                for parent in step.depends_on
            ) or any(
                not _terminal_dependency_satisfied(parent, by_id, recorded)
                for parent in step.after_terminal
            ):
                return False
            if _step_waiting(step, item):
                actual_waiting.append(step.step_id)
            elif not _step_succeeded(step, item):
                failed.append(step.step_id)
        return (
            actual_waiting == waiting_ids
            and failed == previous_receipt.failed_steps
            and skipped == previous_receipt.skipped_steps
        )

    valid = (
        previous_receipt.status == "waiting"
        and previous_receipt.needs_continuation
        and bool(previous_receipt.resume_token)
        and bool(previous_receipt.plan_id)
        and bool(waiting_ids)
        and current_stage == waiting_ids[0]
        and len(waiting_ids) == len(waiting_set)
        and len(recorded) == len(previous_receipt.completed_steps)
        and waiting_set <= recorded.keys()
        and history_consistent()
        and (request.recipe_id is None or previous_receipt.plan_id == _plan_id_for_request(request))
    )
    if not valid:
        return AutonomousRunReceipt(
            status="blocked",
            plan_id=previous_receipt.plan_id,
            completed_steps=previous_receipt.completed_steps,
            blockers=["research_receipt_not_resumable"],
            next_action="核对本项目当前等待阶段与回执,已完成或结果不确定的执行不能重放。",
        )
    if not request.execute_requested:
        return previous_receipt
    prior = [step for step in previous_receipt.completed_steps if step.step_id not in waiting_set]
    resume_receipts = (
        {step_id: _stage_receipt_from_result(recorded[step_id].result) for step_id in waiting_ids}
        if request.recipe_id is not None
        else {}
    )
    return orchestrate_autonomous_research(
        request,
        invoke_tool,
        initial_completed_steps=prior,
        plan_id=previous_receipt.plan_id,
        recipe_registry=registry,
        resume_stage_receipts=resume_receipts,
        resume_token=previous_receipt.resume_token,
    )


def _plan_id_for_request(request: AutonomousResearchRequest) -> str:
    """Hash logical intent; preview/execution switches are runtime controls."""

    import hashlib
    import json

    if request.recipe_id is not None:
        # Persisted recipe identity uses only inputs that the MCP plan stores
        # and that the registered recipe consumes.
        logical = {
            "research_question": request.research_question,
            "available_resources": request.available_resources,
            "recipe_id": request.recipe_id,
            "recipe_inputs": request.recipe_inputs,
        }
    else:
        logical = request.model_dump(mode="json")
        logical.pop("execute_requested", None)
        logical.pop("recipe_id", None)
        logical.pop("recipe_inputs", None)
        for step in logical["steps"]:
            step["arguments"].pop("execute", None)
            if not step["after_terminal"]:
                step.pop("after_terminal")
    canonical = json.dumps(logical, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "research-plan." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def _lifecycle_status(result: Mapping[str, Any]) -> str:
    """Extract the scheduler/engine lifecycle without changing the public facade status."""

    candidates: list[Any] = [result.get("lifecycle_status"), result.get("target_result_status")]
    details = result.get("details")
    if isinstance(details, Mapping):
        candidates.extend(
            [
                details.get("lifecycle_status"),
                details.get("target_status"),
                details.get("scheduler_status"),
            ]
        )
        scheduler = details.get("scheduler")
        if isinstance(scheduler, Mapping):
            candidates.extend([scheduler.get("status"), scheduler.get("state")])
        progress = details.get("progress")
        if isinstance(progress, Mapping):
            candidates.extend([progress.get("status"), progress.get("state")])
    candidates.append(result.get("status"))
    for candidate in candidates:
        value = str(candidate or "").strip().lower()
        if value in {
            "submitted",
            "queued",
            "pending",
            "running",
            "observed",
            "waiting",
            "completed",
            "collected",
            "failed",
            "blocked",
            "cancelled",
            "review",
            "planned",
            "ok",
        }:
            return value
    return "unknown"


def _resume_token(
    request: AutonomousResearchRequest,
    step: AutonomousToolStep,
    result: Mapping[str, Any],
) -> str:
    import hashlib
    import json

    payload = {
        "plan": request.model_dump(mode="json"),
        "observation_nonce": secrets.token_hex(16),
        "step_id": step.step_id,
        "result": {
            key: result.get(key)
            for key in ("task_id", "job_id", "job_ids", "run_id", "status", "details")
            if result.get(key) is not None
        },
    }
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "resume." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _is_allowed_project_tool(tool_name: str) -> bool:
    return tool_name in _ALLOWED_PROJECT_TOOLS and (
        tool_name.startswith(_ALLOWED_TOOL_PREFIXES) or tool_name == "chem_compute_real_run_qualify"
    )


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
        for dependency in by_id[step_id].depends_on + by_id[step_id].after_terminal:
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
        for dependency in by_id[step_id].depends_on + by_id[step_id].after_terminal:
            visit(dependency)
        seen.add(step_id)
        ordered.append(by_id[step_id])

    for step in steps:
        visit(step.step_id)
    return ordered
