"""Existing research orchestration continuation and discovery tool adapters."""
from __future__ import annotations

import hashlib

from chem_mcp_shared import JsonDict
from mcp_profiles import REGISTERED_RECIPE_IDS as REGISTERED_RECIPE_IDS
from mcp_research_context import (
    _research_blocked,
    _research_contains_redacted,
    _research_nonexecution_metadata,
    _research_persistence_error,
    _research_plan_view,
    _research_project_root,
    _research_validate_step_scope,
)
from mcp_research_execution import _run_persisted_research, _run_queued_research


def chem_compute_research_orchestrate(arguments: JsonDict) -> JsonDict:
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        AutonomousToolStep,
        build_autonomous_research_plan,
        orchestrate_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import get_default_workflow_recipe_registry
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    try:
        project_root = _research_project_root(arguments)
    except (ValueError, TypeError, OSError) as exc:
        return _research_blocked(str(exc))
    recipe_registry = get_default_workflow_recipe_registry()
    recipe_id = arguments.get("recipe_id")
    execution_backend = arguments.get("execution_backend", "direct")
    if execution_backend not in {"direct", "queue"}:
        return _research_blocked("workflow_execution_backend_not_supported")
    if execution_backend == "queue" and (
        not isinstance(recipe_id, str) or (
            not recipe_id.startswith("vasp.") and recipe_id not in REGISTERED_RECIPE_IDS
        )
    ):
        return _research_blocked("workflow_queue_requires_registered_recipe")
    dispatch_limit = arguments.get("dispatch_limit", 1)
    if type(dispatch_limit) is not int or not 1 <= dispatch_limit <= 20:
        return _research_blocked("workflow_queue_dispatch_limit_invalid")
    if recipe_id is not None:
        if not isinstance(recipe_id, str):
            return _research_blocked("workflow_recipe_not_registered")
        try:
            recipe_registry.recipe(recipe_id, mode="preview")
        except (ValueError, TypeError) as exc:
            return _research_blocked(str(exc))
    recipe_inputs = arguments.get("recipe_inputs", {})
    if not isinstance(recipe_inputs, dict):
        return _research_blocked("workflow_recipe_inputs_invalid")
    try:
        resources = dict(arguments.get("available_resources") or {})
        if not resources:
            raise ValueError("available_resources must describe the allowed resource scope")
        resources.setdefault("project_root", project_root)
        request = AutonomousResearchRequest(
            research_question=str(arguments.get("research_question") or ""),
            characterization=arguments.get("characterization") or "",
            materials=[str(item) for item in arguments.get("materials") or []],
            available_resources=resources,
            execute_requested=arguments.get("execute") is True,
            recipe_id=recipe_id,
            recipe_inputs=recipe_inputs,
            steps=[
                AutonomousToolStep.model_validate(step) for step in arguments.get("steps") or []
            ],
        )
    except (ValueError, TypeError) as exc:
        return {
            **_research_blocked("invalid_research_orchestration_request"),
            "details": {"message": str(exc)},
        }
    try:
        plan = build_autonomous_research_plan(request, recipe_registry=recipe_registry)
    except (ValueError, TypeError) as exc:
        return _research_blocked(str(exc))
    plan_payload = plan.model_dump(mode="json")
    if execution_backend == "queue":
        # Backend belongs to plan identity: a queued execution cannot reuse a
        # historical direct receipt or change execution paths on continuation.
        plan_payload["execution_backend"] = "queue"
        plan_payload["plan_id"] = "research-plan." + hashlib.sha256(
            (plan.plan_id + ":queue").encode()
        ).hexdigest()[:24]
        plan = plan.model_copy(update={"plan_id": plan_payload["plan_id"]})
    if request.recipe_id is None:
        plan_payload.pop("recipe_id", None)
        plan_payload.pop("recipe_inputs", None)
    execute = request.execute_requested and not plan.blockers and not plan.needs_information
    workflow_preview = None
    try:
        _research_validate_step_scope(plan.steps, project_root)
    except (ValueError, OSError, TypeError) as exc:
        return _research_blocked(str(exc), plan=plan_payload)
    try:
        store = ResearchPlanStore(project_root)
        if not execute:
            store.write(plan_payload)
            persistence = {"status": "saved", "recoverable": True}
            if request.recipe_id is not None:
                workflow_preview = orchestrate_autonomous_research(
                    request,
                    lambda *_: (_ for _ in ()).throw(
                        AssertionError("preview dispatched an adapter")
                    ),
                    plan_id=plan.plan_id,
                    recipe_registry=recipe_registry,
                )
        else:
            with store.execution_lock(plan.plan_id):
                store.write(plan_payload)
                saved = store.read(plan.plan_id)
                latest = saved.get("latest_receipt")
                if latest:
                    if latest.get("status") in {"waiting", "completed", "partial_failed"}:
                        return {
                            **latest,
                            "plan": _research_plan_view(saved),
                            "side_effects_executed": False,
                            "plan_persistence": {"status": "saved", "recoverable": True},
                        }
                    return {
                        **_research_blocked(
                            "research_execution_requires_reconciliation", plan=plan_payload
                        ),
                        "plan_id": plan.plan_id,
                        "plan_persistence": {"status": "saved", "recoverable": True},
                    }
                execution_request = request.model_copy(update={"steps": plan.steps})
                return _run_persisted_research(
                    store, plan_payload, execution_request, dispatch_limit=dispatch_limit
                )
    except (ValueError, OSError, TypeError) as exc:
        persistence = _research_persistence_error(exc)
        if execute:
            return {
                **_research_blocked(
                    str(exc) if isinstance(exc, ValueError) else "research_plan_persistence_failed",
                    plan=plan_payload,
                ),
                "plan_persistence": persistence,
            }
    if plan.blockers:
        status = "blocked"
    elif plan.needs_information and request.execute_requested:
        status = "needs_information"
    else:
        status = "planned"
    return {
        **_research_nonexecution_metadata(
            plan_payload, execute_requested=request.execute_requested
        ),
        "status": status,
        "plan": plan_payload,
        "blockers": plan.blockers,
        "information_requests": plan.needs_information,
        "plan_persistence": persistence,
        "side_effects_executed": False,
        **(
            {
                "workflow_plan": workflow_preview.workflow_plan.model_dump(mode="json"),
                "stage_receipts": [
                    receipt.model_dump(mode="json") for receipt in workflow_preview.stage_receipts
                ],
            }
            if request.recipe_id is not None
            else {}
        ),
    }


def chem_compute_research_replan(arguments: JsonDict) -> JsonDict:
    """Safely replan a saved information-gap plan without dispatching tools."""

    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchPlan,
        replan_autonomous_research,
    )
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    try:
        project_root = _research_project_root(arguments)
        parent_plan_id = str(arguments.get("parent_plan_id") or "")
        if not parent_plan_id:
            raise ValueError("research_plan_parent_identity_missing")
        if arguments.get("execute") is True:
            return _research_blocked("clarification_replan_execution_not_supported")
        raw_answers = arguments.get("answers")
        if not isinstance(raw_answers, list):
            raise ValueError("clarification_answers_must_be_a_list")
        store = ResearchPlanStore(project_root)
        with store.execution_lock(parent_plan_id):
            parent_record = store.read(parent_plan_id)
            if parent_record is None:
                return _research_blocked("research_plan_missing")
            parent_payload = _research_plan_view(parent_record)
            parent = AutonomousResearchPlan.model_validate(parent_payload)
            child = replan_autonomous_research(parent, raw_answers)
            child_payload = child.model_dump(mode="json")
            _research_validate_step_scope(child.steps, project_root)
            store.write(child_payload)
            saved = store.read(child.plan_id)
            if saved is None:
                raise ValueError("research_replan_persistence_missing")
            saved_payload = _research_plan_view(saved)
            return {
                **_research_nonexecution_metadata(saved_payload, execute_requested=False),
                "status": ("needs_information" if child.needs_information else "planned"),
                "plan": saved_payload,
                "parent_plan_id": parent.plan_id,
                "information_requests": list(child.needs_information),
                "clarification_requests": list(saved_payload.get("clarification_requests") or []),
                "plan_persistence": {"status": "saved", "recoverable": True},
                "side_effects_executed": False,
            }
    except (ValueError, TypeError, OSError) as exc:
        return {
            **_research_blocked(
                str(exc) if isinstance(exc, ValueError) else "research_replan_failed"
            ),
            "plan_persistence": _research_persistence_error(exc),
            "side_effects_executed": False,
        }


def chem_compute_research_list_plans(arguments: JsonDict) -> JsonDict:
    """Discover persisted plan identities without entering the execution path."""
    from chem_compute_ops.research_plan_store import ResearchPlanStore, ResearchPlanStoreError

    try:
        project_root = _research_project_root(arguments)
        status = arguments.get("status")
        if status is not None and not isinstance(status, str):
            raise ValueError("research_plan_status_invalid")
        limit = arguments.get("limit", 50)
        result = ResearchPlanStore(project_root).list_summaries(status=status, limit=limit)
    except (ResearchPlanStoreError, ValueError, OSError, TypeError) as exc:
        reason = (
            str(exc)
            if isinstance(exc, (ResearchPlanStoreError, ValueError))
            else "research_plan_list_failed"
        )
        return {
            **_research_blocked(reason),
            "side_effects_executed": False,
            "plans": [],
        }
    waiting = sum(1 for plan in result["plans"] if plan["status"] == "waiting")
    next_action = (
        "使用返回的 plan_id 和 waiting 计划已有 resume_token 显式调用 chem_compute_research_continue;"
        "继续前仍需核对当前作业状态。"
        if waiting
        else "没有可直接继续的 waiting 计划;先查看计划状态或重新规划。"
    )
    return {
        "status": "ok",
        **result,
        "filters": {"status": status or "all", "limit": limit},
        "next_action": next_action,
        "side_effects_executed": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def chem_compute_research_continue(arguments: JsonDict) -> JsonDict:
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        AutonomousRunReceipt,
        AutonomousToolStep,
        continue_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import (
        get_default_workflow_recipe_registry,
        validate_recipe_inputs,
    )
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    try:
        project_root = _research_project_root(arguments)
        store = ResearchPlanStore(project_root)
        plan_id = str(arguments.get("plan_id") or "")
        supplied_token = str(arguments.get("resume_token") or "")
        with store.execution_lock(plan_id):
            plan = store.read(plan_id)
            if plan is None:
                return _research_blocked("research_plan_missing")
            latest = plan.get("latest_receipt")
            if plan.get("execution_backend") == "queue":
                if not supplied_token or not isinstance(latest, dict):
                    return _research_blocked(
                        "research_resume_token_invalid", plan=_research_plan_view(plan)
                    )
                if supplied_token == latest.get("continuation_request_ref"):
                    return {
                        **latest,
                        "side_effects_executed": False,
                        "plan": _research_plan_view(plan),
                    }
                if supplied_token != latest.get("resume_token"):
                    return _research_blocked(
                        "research_resume_token_invalid", plan=_research_plan_view(plan)
                    )
                if arguments.get("execute") is not True:
                    return {
                        **latest,
                        "plan": _research_plan_view(plan),
                        "side_effects_executed": False,
                    }
                return _run_queued_research(
                    store,
                    plan,
                    dispatch_limit=arguments.get("dispatch_limit", 1),
                    consumed_token=supplied_token,
                )
            if (
                not supplied_token
                or not isinstance(latest, dict)
                or latest.get("resume_token") != supplied_token
            ):
                return _research_blocked(
                    "research_resume_token_invalid", plan=_research_plan_view(plan)
                )
            previous = AutonomousRunReceipt.model_validate(latest)
            steps = [AutonomousToolStep.model_validate(step) for step in plan.get("steps") or []]
            _research_validate_step_scope(steps, project_root)
            recipe_id = plan.get("recipe_id")
            recipe_registry = get_default_workflow_recipe_registry()
            recipe_inputs = plan.get("recipe_inputs") or {}
            if not isinstance(recipe_inputs, dict):
                return _research_blocked("workflow_recipe_inputs_invalid")
            if recipe_id is not None:
                if not isinstance(recipe_id, str):
                    return _research_blocked("workflow_recipe_not_registered")
                recipe = recipe_registry.recipe(recipe_id, mode="execute", inputs=recipe_inputs)
                validate_recipe_inputs(recipe, recipe_inputs)
            request = AutonomousResearchRequest(
                research_question=str(
                    plan.get("research_question")
                    or plan.get("normalized_question")
                    or "Continue research plan"
                ),
                available_resources=dict(plan.get("resource_scope") or {}),
                steps=[] if recipe_id is not None else steps,
                execute_requested=False,
                recipe_id=recipe_id,
                recipe_inputs=recipe_inputs,
            )
            if recipe_id is not None:
                request = request.model_copy(update={"steps": steps})
            # Validate the full waiting receipt without performing an observation.
            checked = continue_autonomous_research(
                request,
                previous,
                lambda *_: {},
                recipe_registry=recipe_registry,
            )
            if checked.status != "waiting":
                checked_payload = checked.model_dump(mode="json")
                return {
                    **checked_payload,
                    **_research_blocked(
                        "research_receipt_not_resumable",
                        plan=_research_plan_view(plan),
                        receipt=checked_payload,
                    ),
                    "side_effects_executed": False,
                }
            if arguments.get("execute") is False:
                return {
                    **checked.model_dump(mode="json"),
                    "plan": _research_plan_view(plan),
                    "side_effects_executed": False,
                    "plan_persistence": {"status": "saved", "recoverable": True},
                }
            waiting_ids = previous.waiting_stages or (
                [previous.current_stage] if previous.current_stage else []
            )
            finished_ids = {step.step_id for step in previous.completed_steps} - set(waiting_ids)
            pending_steps = [step for step in steps if step.step_id not in finished_ids]
            redacted_ids = plan.get("redacted_step_ids")
            if (
                (not isinstance(redacted_ids, list) and plan.get("execution_context_redacted"))
                or any(step.step_id in (redacted_ids or []) for step in pending_steps)
                or _research_contains_redacted([step.arguments for step in pending_steps])
            ):
                return _research_blocked(
                    "research_execution_context_redacted", plan=_research_plan_view(plan)
                )
            request = request.model_copy(update={"execute_requested": True})
            return _run_persisted_research(store, plan, request, previous=previous)
    except (ValueError, OSError, TypeError) as exc:
        return {
            **_research_blocked(
                str(exc) if isinstance(exc, ValueError) else "research_plan_persistence_failed"
            ),
            "plan_persistence": _research_persistence_error(exc),
        }
