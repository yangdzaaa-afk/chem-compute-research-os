"""Native and specialized engine strategy adaptation for existing project actions."""
from __future__ import annotations

from pathlib import Path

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


def _remote_vasp_bundle_using_legacy_potcar(arguments: JsonDict) -> JsonDict:
    """Use the daily VASP staging adapter for a project bundle missing POTCAR.

    The shared native workbench accepts only complete local bundles. The
    established daily VASP adapter can generate and verify a missing remote
    POTCAR through the target's configured VASPKIT profile. Keep path
    containment and existing task-plan selection intact while choosing that
    already-supported route for a new/unplanned remote task.
    """
    if (
        str(arguments.get("engine") or "").lower() != "vasp"
        or str(arguments.get("backend") or "remote").lower() == "local"
        or arguments.get("local_bundle_dir")
        or arguments.get("input_bundle_arguments")
        or str((arguments.get("_project_preparation_plan") or {}).get("engine_adapter_version") or "").startswith("chem.compute.")
    ):
        return arguments
    source = arguments.get("source_directory")
    selected = arguments.get("input_path")
    value = source or selected
    if not value or not arguments.get("project_root"):
        return arguments
    try:
        from chem_compute_core.project_engine import project_source

        path = project_source(arguments, str(value))
    except (OSError, TypeError, ValueError):
        return arguments
    if selected and not source:
        if path.name not in {"POSCAR", "CONTCAR"} and path.suffix.lower() not in {".vasp", ".poscar"}:
            return arguments
        path = path.parent
    if not path.is_dir() or path.is_symlink():
        return arguments
    potential_path = path / "POTCAR"
    if potential_path.exists() or potential_path.is_symlink():
        return arguments
    if any(
        not (path / name).is_file() or (path / name).is_symlink()
        for name in ("POSCAR", "INCAR", "KPOINTS")
    ):
        return arguments
    root = Path(arguments["project_root"]).expanduser().resolve()
    try:
        from project_layout import directory_path

        checked_path = directory_path(root, path, role="03_计算")
        local_bundle = checked_path.relative_to(root).as_posix()
    except (ValueError, OSError):
        return arguments
    return {
        **{key: item for key, item in arguments.items() if key not in {"source_directory", "input_path"}},
        "local_bundle_dir": local_bundle,
    }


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
