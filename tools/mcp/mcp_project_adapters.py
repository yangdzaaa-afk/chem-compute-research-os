"""Native and specialized engine strategy adaptation for existing project actions."""
from __future__ import annotations

from chem_mcp_shared import JsonDict
from mcp_execution_ports import run_remote_process as run_remote_process
from mcp_lifecycle_values import (
    lifecycle_filtered_target_arguments as lifecycle_filtered_target_arguments,
)
from mcp_operation_values import optional_string as optional_string
from mcp_process import run_process as run_process
from mcp_project_gaussian import (
    _project_facade_gaussian_prepare as implementation__project_facade_gaussian_prepare,
)
from mcp_project_md import _project_facade_md_call as implementation__project_facade_md_call
from mcp_project_ml import _project_facade_ml_call as implementation__project_facade_ml_call
from mcp_router_call import lifecycle_delegate_tool as lifecycle_delegate_tool


def _shared_project_application_result(action: str, arguments: JsonDict) -> JsonDict | None:
    from project_host import native_application_result

    return native_application_result(action, arguments, executor=run_remote_process, transfer=run_process)


def _project_facade_engine_call(
    *,
    engine: str,
    action: str,
    arguments: JsonDict,
) -> JsonDict:
    """Use the narrowest existing domain operation for MD/ML project calls."""

    if engine == "structure":
        if action == "prepare":
            call_arguments = lifecycle_filtered_target_arguments(
                server="structure",
                tool="structure_scientific_preflight_by_task_family",
                arguments=arguments,
                nested_key="preflight_arguments",
            )
            structure_path = optional_string(call_arguments.get("structure_path"))
            if structure_path and optional_string(call_arguments.get("task_family")):
                return lifecycle_delegate_tool(
                    server="structure",
                    tool="structure_scientific_preflight_by_task_family",
                    arguments=call_arguments,
                )
            return lifecycle_delegate_tool(
                server="structure",
                tool="structure_profile",
                arguments={},
            )
        if action == "status":
            return lifecycle_delegate_tool(
                server="structure", tool="structure_profile", arguments={}
            )
        return {
            "status": "blocked",
            "blockers": ["structure_execution_entry_not_available"],
            "warnings": [
                "结构入口只提供建模、预检和来源探测; 当前 facade 不伪造远端提交或收集成功。"
            ],
        }

    if engine == "md":
        return _project_facade_md_call(action=action, arguments=arguments)
    if engine == "ml":
        result = _project_facade_ml_call(action=action, arguments=arguments)
        if result is not None:
            return result
    return {
        "status": "blocked",
        "blockers": ["backend_not_configured"],
        "warnings": [f"项目级入口暂未接入 {engine} 后端; 没有伪造成功结果。"],
    }


def _project_facade_gaussian_prepare(arguments, *, project_root, task_id, workdir, backend):
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_gaussian_prepare(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, remote_executor=run_remote_process)


def _project_facade_md_call(*, action, arguments):
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_md_call(action=action, arguments=arguments, delegate=lifecycle_delegate_tool, filter_arguments=lifecycle_filtered_target_arguments)


def _project_facade_ml_call(*, action, arguments):
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_ml_call(action=action, arguments=arguments, delegate=lifecycle_delegate_tool, filter_arguments=lifecycle_filtered_target_arguments)
