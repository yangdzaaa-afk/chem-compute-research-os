"""Research project scope and nonexecution response values."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from chem_mcp_shared import JsonDict


def _research_blocked(
    reason: str,
    *,
    plan: JsonDict | None = None,
    receipt: JsonDict | None = None,
) -> JsonDict:
    plan_payload = plan if isinstance(plan, dict) else {}
    receipt_payload = receipt if isinstance(receipt, dict) else {}
    plan_id = receipt_payload.get("plan_id") or plan_payload.get("plan_id")
    information_requests = list(
        receipt_payload.get("information_requests") or plan_payload.get("needs_information") or []
    )
    blockers = list(receipt_payload.get("blockers") or [])
    if reason not in blockers:
        blockers.append(reason)
    return {
        "status": "blocked",
        "blockers": blockers,
        "plan": plan,
        "plan_id": plan_id,
        "planning_status": plan_payload.get("planning_status"),
        "execution_skipped_reason": reason,
        "failure_reason": reason,
        "next_action": "核对已保存的研究计划和当前作业状态后继续,不要重复提交。",
        "side_effects_executed": False,
        "can_promote_to_success": False,
        "publication_ready": False,
        "information_requests": information_requests,
        "clarification_requests": list(plan_payload.get("clarification_requests") or []),
        "current_stage": receipt_payload.get("current_stage"),
        "waiting_stages": list(receipt_payload.get("waiting_stages") or []),
        "failed_steps": list(receipt_payload.get("failed_steps") or []),
        "skipped_steps": list(receipt_payload.get("skipped_steps") or []),
        "needs_continuation": False,
        "needs_user_intervention": True,
        "resume_token": None,
        "qualification_ceiling": receipt_payload.get("qualification_ceiling", "not_qualified"),
    }


def _research_project_root(arguments: JsonDict) -> str:
    resources = arguments.get("available_resources") or {}
    declared = [
        value
        for value in (
            arguments.get("project_root"),
            resources.get("project_root"),
            resources.get("workspace_root"),
        )
        if value
    ]
    if not declared:
        declared = [os.environ.get("CHEM_COMPUTE_PROJECT_ROOT") or ""]
    if any(not isinstance(value, str) or not value.strip() for value in declared):
        raise ValueError("research_project_root_required")
    if len({str(Path(value).expanduser().resolve()) for value in declared}) != 1:
        raise ValueError("research_project_root_conflict")
    return declared[0]


def _research_persistence_error(exc: Exception) -> JsonDict:
    return {"status": "failed", "recoverable": False, "error": type(exc).__name__}


def _research_plan_view(plan: JsonDict) -> JsonDict:
    return {key: value for key, value in plan.items() if key != "latest_receipt"}


def _research_nonexecution_metadata(plan: JsonDict, *, execute_requested: bool) -> JsonDict:
    """Explain why a derived plan was returned without dispatching a project tool."""

    needs_information = list(plan.get("needs_information") or [])
    blockers = list(plan.get("blockers") or [])
    if blockers:
        reason = "blocked"
        next_action = "先处理 blockers 中的阻塞项,再重新生成研究计划;当前没有调用项目工具。"
    elif needs_information:
        reason = "needs_information"
        next_action = (
            "补充 information_requests 中列出的信息后重新调用科研入口;"
            "当前没有调用项目工具,也没有生成可继续执行的 resume_token。"
        )
    elif execute_requested:
        reason = "execution_not_started"
        next_action = "计划尚未进入执行阶段;先核对已保存计划和资源范围,再决定是否重新执行。"
    else:
        reason = "preview_only"
        next_action = "这是只读计划预览;确认资源和输入后以 execute=true 重新调用科研入口。"
    return {
        "plan_id": plan.get("plan_id"),
        "planning_status": plan.get("planning_status"),
        "execution_skipped_reason": reason,
        "next_action": next_action,
        "clarification_requests": list(plan.get("clarification_requests") or []),
        "resume_token": None,
        "needs_continuation": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def _research_validate_step_scope(steps: list[Any], project_root: str) -> None:
    root = Path(project_root).expanduser().resolve()
    for step in steps:
        declared = step.arguments.get("project_root")
        if declared and Path(str(declared)).expanduser().resolve() != root:
            raise ValueError("research_project_root_conflict")


def _research_contains_redacted(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_research_contains_redacted(item) for item in value.values())
    if isinstance(value, list):
        return any(_research_contains_redacted(item) for item in value)
    return isinstance(value, str) and "[redacted]" in value


def _research_bind_task(plan: JsonDict, tool_name: str, arguments: JsonDict) -> JsonDict:
    """Bind a local operation to its scientific question without granting authority."""
    if not plan.get("objective_ref") or tool_name not in {
        "chem_compute_project_prepare", "chem_compute_project_submit",
        "chem_compute_project_status", "chem_compute_project_collect", "chem_compute_project_analyze",
    }:
        return arguments
    branches = (plan.get("scope_manifest") or {}).get("branches") or []
    ref = arguments.get("branch_ref") or (plan.get("planning_context") or {}).get("branch_ref")
    if not ref and len(branches) == 1:
        ref = branches[0]["branch_ref"]
    branch = next((branch for branch in branches if branch["branch_ref"] == ref), None)
    if branch is None:
        raise ValueError("research_step_branch_binding_required")
    expected = {"objective_ref": plan["objective_ref"], "branch_ref": ref,
                "research_question_ref": branch["research_question_ref"]}
    if any(arguments.get(key) and arguments[key] != value for key, value in expected.items()):
        raise ValueError("research_step_branch_binding_mismatch")
    return {**arguments, **expected}
