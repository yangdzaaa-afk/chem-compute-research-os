"""MCP host integrations for the shared project task application store."""

import importlib
import sys

from chem_compute_ops import project_task_store as _implementation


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


_implementation.configure_task_integrations(_implementation.TaskIntegrations(
    thread_identity=_thread_identity,
    register_monitor=_register_monitor,
    engine_tools=_engine_tools,
    layout_operations=_layout_operations,
    recover_geometry=_recover_geometry,
))
def __getattr__(name):
    return getattr(_implementation, name)


sys.modules[__name__] = _implementation
