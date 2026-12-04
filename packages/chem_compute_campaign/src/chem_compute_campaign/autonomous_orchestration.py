from __future__ import annotations

import secrets
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    StageReceipt,
    StageSpec,
    WorkflowPlan,
    build_next_stage_handoff,
    output_refs_sha256,
    resume_waiting_receipt,
)

from chem_compute_campaign.autonomous_analysis_scope import (
    _MD_ANALYSIS_FIELDS as _MD_ANALYSIS_FIELDS,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _MD_MSD_FIELDS as _MD_MSD_FIELDS,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _MD_RDF_FIELDS as _MD_RDF_FIELDS,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _QUANTUM_MATERIAL_FIELDS as _QUANTUM_MATERIAL_FIELDS,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _QUANTUM_OUTPUT_FIELDS as _QUANTUM_OUTPUT_FIELDS,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _md_existing_analysis_needs_information as _md_existing_analysis_needs_information,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _md_input_locations as _md_input_locations,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _md_scope_needs_information as _md_scope_needs_information,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _quantum_existing_analysis_scope as _quantum_existing_analysis_scope,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _quantum_material_scopes as _quantum_material_scopes,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _quantum_scope_needs_information as _quantum_scope_needs_information,
)
from chem_compute_campaign.autonomous_analysis_scope import (
    _quantum_stage_arguments as _quantum_stage_arguments,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousPlanningStep as AutonomousPlanningStep,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousResearchPlan as AutonomousResearchPlan,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousResearchRequest as AutonomousResearchRequest,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousRunReceipt as AutonomousRunReceipt,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousStepResult as AutonomousStepResult,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousToolStep as AutonomousToolStep,
)
from chem_compute_campaign.autonomous_models import (
    CandidateMethod as CandidateMethod,
)
from chem_compute_campaign.autonomous_models import (
    ResearchClarificationAnswer as ResearchClarificationAnswer,
)
from chem_compute_campaign.autonomous_models import (
    ResearchClarificationRequest as ResearchClarificationRequest,
)
from chem_compute_campaign.autonomous_models import (
    RouteCandidate as RouteCandidate,
)
from chem_compute_campaign.autonomous_models import (
    ScientificObservation as ScientificObservation,
)
from chem_compute_campaign.autonomous_planning import (
    _build_planning_steps as _build_planning_steps,
)
from chem_compute_campaign.autonomous_planning import (
    _candidate_methods_for_question as _candidate_methods_for_question,
)
from chem_compute_campaign.autonomous_planning import (
    _clarification_requests_for_information as _clarification_requests_for_information,
)
from chem_compute_campaign.autonomous_planning import (
    _extract_characterization_observations as _extract_characterization_observations,
)
from chem_compute_campaign.autonomous_planning import (
    _route_candidates_for_question as _route_candidates_for_question,
)
from chem_compute_campaign.autonomous_planning import (
    _route_engine as _route_engine,
)
from chem_compute_campaign.autonomous_planning import (
    _validate_clarification_answer_shape as _validate_clarification_answer_shape,
)
from chem_compute_campaign.autonomous_planning import (
    build_autonomous_research_plan as build_autonomous_research_plan,
)
from chem_compute_campaign.autonomous_planning import (
    replan_autonomous_research as replan_autonomous_research,
)
from chem_compute_campaign.autonomous_tool_steps import (
    _EXECUTABLE_TASK_FAMILIES as _EXECUTABLE_TASK_FAMILIES,
)
from chem_compute_campaign.autonomous_tool_steps import (
    _default_tool_steps as _default_tool_steps,
)
from chem_compute_campaign.autonomous_tool_steps import (
    _resolve_materials as _resolve_materials,
)
from chem_compute_campaign.autonomous_values import (
    _md_path_invalid as _md_path_invalid,
)
from chem_compute_campaign.autonomous_values import (
    _optional_unit as _optional_unit,
)
from chem_compute_campaign.autonomous_values import (
    _plan_id_for_request as _plan_id_for_request,
)
from chem_compute_campaign.autonomous_values import (
    _safe_observation_key as _safe_observation_key,
)
from chem_compute_campaign.autonomous_values import (
    _scope_string as _scope_string,
)
from chem_compute_campaign.autonomous_values import (
    _topological_order as _topological_order,
)
from chem_compute_campaign.autonomous_values import (
    _unique_strings as _unique_strings,
)
from chem_compute_campaign.autonomous_values import (
    _validate_acyclic as _validate_acyclic,
)
from chem_compute_campaign.autonomous_values import (
    _validate_json_value as _validate_json_value,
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
        if source.input_name is None or source.input_name not in inputs:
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
            recipe = registry.recipe(
                request.recipe_id, mode="execute", inputs=request.recipe_inputs
            )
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
