"""Persisted and queued research execution through existing project tools."""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from chem_compute_core.execution_mode import active_execution_mode, configured_execution_mode
from chem_mcp_shared import JsonDict
from mcp_invocation import invoke_mcp_tool as invoke_mcp_tool
from mcp_research_context import (
    _research_bind_task,
    _research_blocked,
    _research_persistence_error,
    _research_plan_view,
)
from mcp_tool_registry import build_tools


def _run_queued_research(
    store, plan: JsonDict, *, dispatch_limit: int, consumed_token: str | None = None
) -> JsonDict:
    from chem_compute_campaign.queued_recipe import (
        PROFILE,
        advance_queued_recipe,
        registered_recipe_engine,
        restore_recipe_context,
    )
    from chem_compute_campaign.workflow_recipe_registry import get_default_workflow_recipe_registry
    from chem_compute_core.durable_state import (
        DurableStateKey,
        DurableStateWriteRequest,
        durable_state_payload_sha256,
    )
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    from chem_compute_core import SqliteQueueConsumer

    saved = store.read(plan["plan_id"])
    if saved is None:
        raise ValueError("research_plan_missing")
    # The derived plan deliberately redacts remote locations. Keep first-call
    # operational inputs, then recover them from the existing durable adapter
    # state on later calls; never dispatch the redacted view as real input.
    plan = {**saved, **plan, "plan_content_sha256": saved["plan_content_sha256"]}
    tools = build_tools("compute")
    root = store.project_root
    recipe = get_default_workflow_recipe_registry().recipe(
        plan["recipe_id"], mode="execute", inputs=plan.get("recipe_inputs") or {}
    )
    stage_ids = {stage.stage_id for stage in recipe.stages}

    def authorize_operation(source, action):
        # A queue operation authorizes only invoking this saved finite recipe.
        # Each domain tool retains its current project/remote authorization gate.
        if action not in {"queue.enqueue", "queue.dispatch", "runner.dispatch"} or (
            source.campaign_id != plan["plan_id"]
            or source.runner_profile_ref != PROFILE
            or source.engine_family != registered_recipe_engine(recipe.recipe_id)
            or source.task_payload.get("plan_sha256") != plan["plan_content_sha256"]
            or source.task_payload.get("recipe_id") != plan["recipe_id"]
            or source.task_payload.get("stage_id") not in stage_ids
            or source.task_id != f"{plan['plan_id']}.{source.task_payload.get('stage_id')}"
            or source.task_payload.get("recipe_sha256")
            != durable_state_payload_sha256(recipe.model_dump(mode="json"))
        ):
            raise ValueError("workflow_queue_operation_scope_mismatch")

    def invoke(tool_name, tool_arguments):
        tool_arguments = _research_bind_task(plan, tool_name, tool_arguments)
        if "project_root" in tools[tool_name].input_schema.get("properties", {}):
            tool_arguments.setdefault("project_root", str(root))
        result = invoke_mcp_tool(
            "compute",
            tool_name,
            tools,
            tool_arguments,
            execution_mode=active_execution_mode() or configured_execution_mode(),
        )
        payload = result.get("payload")
        if result.get("call_status") != "ok":
            error = dict(result.get("error") or {})
            failure = RuntimeError(error.get("message") or "project_tool_call_failed")
            failure.details = {
                **dict(error.get("details") or {}),
                "error_code": error.get("code") or "project_tool_call_failed",
                "handler_executed": result.get("handler_executed"),
            }
            raise failure
        return dict(payload) if isinstance(payload, dict) else {"status": "unknown"}

    directory = root / ".chem-compute" / "workbench"
    queue = SqliteQueueConsumer(
        database_path=directory / "research-queue.sqlite3",
        skip_authorization=False,
        operation_authorizer=authorize_operation,
    )
    state = SqliteDurableStateStore(database_path=directory / "research-dispatch.sqlite3")
    plan = restore_recipe_context(plan, state)
    key = DurableStateKey(
        scope="campaign.recipe_advance",
        entity_id=hashlib.sha256(
            f"{plan['plan_id']}:{consumed_token or 'initial'}".encode()
        ).hexdigest(),
    )
    prior = state.read(key)
    if prior is not None and "outcome" in prior.payload:
        payload = {**prior.payload["outcome"], "side_effects_executed": False}
    else:
        if prior is None:
            marker = state.compare_and_set(
                DurableStateWriteRequest(
                    key=key,
                    schema_ref="chem_compute_campaign.recipe_advance.v1",
                    expected_revision=0,
                    payload={"status": "advancing"},
                    recorded_at=datetime.now(UTC),
                )
            )
            if marker.record is None:
                raise ValueError("workflow_queue_advance_marker_failed")
        payload = advance_queued_recipe(
            plan=plan,
            registry=get_default_workflow_recipe_registry(),
            queue=queue,
            state_store=state,
            invoke_tool=invoke,
            operation_authorizer=authorize_operation,
            limit=dispatch_limit,
            reconcile_only=prior is not None,
        )
        payload["continuation_request_ref"] = consumed_token
    try:
        state.compare_and_set(
            DurableStateWriteRequest(
                key=key,
                schema_ref="chem_compute_campaign.recipe_advance.v1",
                expected_revision=prior.revision if prior else 1,
                payload={"outcome": payload},
                recorded_at=datetime.now(UTC),
            )
        )
        store.write_receipt(plan["plan_id"], payload)
    except (ValueError, OSError, TypeError) as exc:
        return {
            **payload,
            "status": "blocked",
            "execution_outcome": payload["status"],
            "blockers": [*payload.get("blockers", []), "research_receipt_persistence_failed"],
            "plan_persistence": _research_persistence_error(exc),
            "next_action": "队列已保存真实执行状态;先对账,不要重新提交。",
            "needs_user_intervention": True,
        }
    return {
        **payload,
        "plan": _research_plan_view(plan),
        "plan_persistence": {"status": "saved", "recoverable": True},
    }


def _run_persisted_research(
    store, plan: JsonDict, request, *, previous=None, dispatch_limit: int = 1
) -> JsonDict:
    if plan.get("execution_backend") == "queue":
        return _run_queued_research(store, plan, dispatch_limit=dispatch_limit)
    from chem_compute_campaign.autonomous_orchestration import (
        continue_autonomous_research,
        orchestrate_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import get_default_workflow_recipe_registry

    recipe_registry = get_default_workflow_recipe_registry()

    plan_id = plan["plan_id"]
    marker = {
        "status": "executing",
        "plan_id": plan_id,
        "completed_steps": [step.model_dump(mode="json") for step in previous.completed_steps]
        if previous
        else [],
        "current_stage": previous.current_stage if previous else None,
        "next_action": "正在推进;进程中断后先对账,禁止自动重放。",
    }
    # This write must succeed before creating or invoking any operation.
    store.write_receipt(plan_id, marker)
    tools = build_tools("compute")
    side_effects = False

    def invoke_project_tool(tool_name: str, tool_arguments: dict[str, Any]) -> JsonDict:
        nonlocal side_effects
        tool_arguments = _research_bind_task(plan, tool_name, tool_arguments)
        if "project_root" in tools[tool_name].input_schema.get("properties", {}):
            tool_arguments.setdefault("project_root", str(store.project_root))
        result = invoke_mcp_tool(
            "compute",
            tool_name,
            tools,
            tool_arguments,
            execution_mode=active_execution_mode() or configured_execution_mode(),
        )
        payload = result.get("payload")
        if isinstance(payload, dict):
            side_effects |= (
                payload.get("side_effects_executed") is True
                or payload.get("mutating_side_effects_executed") is True
            )
        if result.get("call_status") != "ok":
            error = dict(result.get("error") or {})
            return {
                "status": result.get("result_status") or "failed",
                "blockers": [error.get("code") or "project_tool_call_failed"],
                "details": error.get("details") or {},
            }
        return dict(payload) if isinstance(payload, dict) else {"status": "unknown"}

    receipt = (
        continue_autonomous_research(
            request, previous, invoke_project_tool, recipe_registry=recipe_registry
        )
        if previous
        else orchestrate_autonomous_research(
            request,
            invoke_project_tool,
            plan_id=plan_id,
            recipe_registry=recipe_registry,
        )
    )
    compact = {
        **receipt.model_dump(mode="json"),
        "side_effects_executed": side_effects,
        "can_promote_to_success": False,
        "publication_ready": False,
    }
    payload = {**compact, "plan": _research_plan_view(plan)}
    try:
        store.write_receipt(plan_id, compact)
    except (ValueError, OSError, TypeError) as exc:
        # Keep the on-disk executing marker. The returned outcome is evidence,
        # not permission to replay operations whose final save failed.
        return {
            **payload,
            **_research_blocked(
                "research_receipt_persistence_failed",
                plan=_research_plan_view(plan),
                receipt=compact,
            ),
            "execution_outcome": receipt.status,
            "side_effects_executed": side_effects,
            "next_action": "工具已调用,但保存回执失败;先核对现有作业,不要重新提交。",
            "plan_persistence": _research_persistence_error(exc),
        }
    payload["plan_persistence"] = {"status": "saved", "recoverable": True}
    return payload
