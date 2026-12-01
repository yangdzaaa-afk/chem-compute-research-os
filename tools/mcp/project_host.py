"""Compose MCP project ports without changing independent service defaults."""
from __future__ import annotations

import importlib
import os
import uuid
from dataclasses import replace
from functools import wraps
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    normalize_execution_mode,
)
from chem_compute_core.runtime_support import JsonDict
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION

from chem_compute_ops import project_task_store


def native_application_result(action: str, arguments: JsonDict, *, executor, transfer) -> JsonDict | None:
    """Delegate native file workbench tasks to the ordinary project service.

    Advanced historical compiler/recovery paths keep their existing adapters.
    A task prepared by the shared service always returns to that same service,
    including when a later call originates from Codex instead of the browser.
    """
    plan = arguments.get("_project_preparation_plan") or {}
    adapter_version = str(plan.get("engine_adapter_version") or "")
    native_plan = adapter_version.startswith("chem.compute.")
    # Once a task has a saved plan, keep using the adapter that prepared it.
    # A repeated source_directory/input_path from the caller must not silently
    # switch an older daily task to the native workbench on submit/collect.
    native = native_plan or (
        not plan and bool(arguments.get("source_directory") or arguments.get("input_path"))
    )
    if not native:
        return None
    mode = active_execution_mode() or normalize_execution_mode(arguments.get("execution_mode"))
    if mode is ExecutionMode.CONTROLLED:
        return {"contract_version": PROJECT_FACADE_CONTRACT_VERSION, "action": action,
            "engine": arguments.get("engine", ""), "status": "blocked",
            "blockers": ["native_project_workbench_requires_daily_mode"],
            "execution_mode": mode.value, "run_id": str(arguments.get("run_id") or "project." + uuid.uuid4().hex),
            "execution_allowed": False, "execute_requested": arguments.get("execute") is True,
            "can_promote_to_success": False}
    from chem_compute_campaign.project_workbench import build_project_engines
    from chem_compute_ops.project_application import ProjectApplication
    from chem_compute_ops.project_execution import ProjectExecutionRuntime

    root = str(arguments.get("project_root") or os.environ.get("CHEM_COMPUTE_PROJECT_ROOT") or Path.cwd())
    runtime = ProjectExecutionRuntime(executor=executor, transfer=transfer)
    application = ProjectApplication(root, engines=build_project_engines(runtime))
    return application.execute_action(action, {**arguments, "execution_mode": mode.value})


def shared_project_action(action: str, arguments: JsonDict, *, executor, transfer) -> JsonDict:
    """Run a daily action through the shared application boundary.

    Native project tasks use ``ProjectApplication`` directly. Historical and
    specialized tasks retain their existing MCP adapters, composed here so
    background workers do not import the MCP entry module themselves.
    """
    native = native_application_result(action, arguments, executor=executor, transfer=transfer)
    if native is not None:
        return native
    if action == "prepare":
        from mcp_project_preparation import chem_compute_project_prepare

        return chem_compute_project_prepare(arguments)
    if action == "status":
        from mcp_project_observation import chem_compute_project_status

        return chem_compute_project_status(arguments)
    if action == "submit":
        from mcp_project_submission import chem_compute_project_submit

        return chem_compute_project_submit(arguments)
    if action in {"collect", "analyze"}:
        from mcp_project_results import chem_compute_project_analyze, chem_compute_project_collect

        handler = chem_compute_project_collect if action == "collect" else chem_compute_project_analyze
        return handler(arguments)
    raise ValueError(f"unsupported project action: {action}")


def _thread_identity():
    return importlib.import_module("project_background").current_sdk_monitor_thread()


def _register_monitor(arguments, result):
    return importlib.import_module("project_background").register_submission_monitor(arguments, result)


def _engine_tools(executor, *, facade=None):
    return importlib.import_module("project_vasp").project_vasp_tools(executor, facade=facade)


def _layout_operations():
    module = importlib.import_module("project_layout_migration")
    return module.inventory, module.organize_project


def _recover_geometry(arguments, source, record, executor):
    plan = record.get("preparation_plan") or {}
    if str(plan.get("engine_adapter_version") or "").startswith("chem.compute."):
        from chem_compute_campaign.project_workbench import build_project_engines
        from chem_compute_ops.project_application import ProjectApplication
        from chem_compute_ops.project_execution import ProjectExecutionRuntime

        runtime = ProjectExecutionRuntime(executor=executor)
        application = ProjectApplication(source["project_root"], engines=build_project_engines(runtime), executor=executor)
        return application.recover_geometry(arguments, source, record)
    return importlib.import_module("project_vasp").recover_remote_geometry(
        arguments, source, record, executor
    )



def mcp_task_integrations():
    return project_task_store.TaskIntegrations(
        thread_identity=_thread_identity,
        register_monitor=_register_monitor,
        engine_tools=_engine_tools,
        layout_operations=_layout_operations,
        recover_geometry=_recover_geometry,
    )


def bind_mcp_task_integrations(handler):
    """Bind only the MCP invocation; preserve function names for legacy action inference."""
    @wraps(handler)
    def call(arguments):
        with project_task_store.task_integrations_scope(mcp_task_integrations()):
            return handler(arguments)
    return call


def project_task_call(handler, *, action_name=None):
    return bind_mcp_task_integrations(
        project_task_store.project_task_call(handler, action_name=action_name)
    )


def project_task_tools(executor, *, facade=None):
    from chem_compute_ops.project_task_catalog import project_task_tools as catalog

    with project_task_store.task_integrations_scope(mcp_task_integrations()):
        tools = catalog(executor, facade=facade)
    return [replace(tool, handler=bind_mcp_task_integrations(tool.handler)) for tool in tools]
