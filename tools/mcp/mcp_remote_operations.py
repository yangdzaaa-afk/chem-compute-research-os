"""Remote command, scheduler and task-layout tool composition."""
from __future__ import annotations

from chem_mcp_shared import JsonDict, ToolHandler, ToolSpec
from mcp_execution_ports import remote_scheduler, remote_tail_file, run_remote_process
from mcp_gaussian_observation import (
    remote_cancel_own_gaussian_job as remote_cancel_own_gaussian_job,
)
from mcp_gaussian_observation import (
    remote_gaussian_cleanup_scratch as remote_gaussian_cleanup_scratch,
)
from mcp_gaussian_observation import remote_gaussian_module_probe as remote_gaussian_module_probe
from mcp_gaussian_observation import remote_gaussian_scratch_check as remote_gaussian_scratch_check
from mcp_gaussian_observation import remote_gaussian_status as remote_gaussian_status
from mcp_gaussian_observation import remote_gaussian_tail_log as remote_gaussian_tail_log
from mcp_gaussian_observation import (
    remote_rehome_own_pending_gaussian_job as remote_rehome_own_pending_gaussian_job,
)
from mcp_gaussian_recovery import (
    remote_gaussian_adapt_node_resume_package as remote_gaussian_adapt_node_resume_package,
)
from mcp_gaussian_submission import (
    remote_submit_canonical_gaussian_task as remote_submit_canonical_gaussian_task,
)
from mcp_gaussian_submission import remote_submit_gaussian_pbs as remote_submit_gaussian_pbs
from mcp_gaussian_submission import remote_submit_gaussian_slurm as remote_submit_gaussian_slurm
from mcp_loader import remote_cluster_tool_handler as remote_cluster_tool_handler
from mcp_loader import vasp_remote_cluster_proxy_tools as vasp_remote_cluster_proxy_tools
from mcp_process import run_process
from mcp_remote_catalog import remote_cluster_tools as catalog_remote_cluster_tools
from mcp_remote_commands import remote_run_command as implementation_remote_run_command
from mcp_remote_commands import remote_run_shell as implementation_remote_run_shell
from mcp_remote_commands import remote_run_with_modules as implementation_remote_run_with_modules
from mcp_remote_commands import (
    remote_submit_short_smoke_job as implementation_remote_submit_short_smoke_job,
)
from mcp_remote_layout import remote_layout_inventory as implementation_remote_layout_inventory
from mcp_remote_layout import remote_task_layout_profile as remote_task_layout_profile
from mcp_remote_layout import (
    remote_task_materialize_dirs as implementation_remote_task_materialize_dirs,
)
from mcp_remote_layout import remote_task_path_audit as implementation_remote_task_path_audit
from mcp_remote_layout import remote_task_path_plan as remote_task_path_plan
from mcp_remote_profile import remote_cluster_profile as remote_cluster_profile
from mcp_scheduler import remote_tail_scheduler_logs as implementation_remote_tail_scheduler_logs
from mcp_vasp_archive_collection import (
    remote_collect_vasp_artifacts as remote_collect_vasp_artifacts,
)
from mcp_vasp_materialization import (
    remote_stage_vasp_input_bundle as remote_stage_vasp_input_bundle,
)

REMOTE_BACKEND_SELECTOR_TOOLS = {
    "remote_project_tree",
    "remote_vasp_progress",
    "remote_task_path_audit",
    "remote_task_materialize_dirs",
    "remote_stage_vasp_input_bundle",
    "remote_submit_short_smoke_job",
    "remote_tail_scheduler_logs",
    "remote_submit_gaussian_slurm",
    "remote_submit_gaussian_pbs",
    "remote_gaussian_tail_log",
    "remote_collect_vasp_artifacts",
}


def remote_cluster_backend_contract(specs: list[ToolSpec]) -> list[ToolSpec]:
    contracted: list[ToolSpec] = []
    for spec in specs:
        properties = spec.input_schema.get("properties")
        if (
            spec.name not in REMOTE_BACKEND_SELECTOR_TOOLS
            or not isinstance(properties, dict)
            or "backend" not in properties
        ):
            contracted.append(spec)
            continue
        schema = dict(spec.input_schema)
        schema_properties = dict(properties)
        backend_schema = dict(schema_properties["backend"])
        backend_schema["enum"] = ["local", "remote"]
        schema_properties["backend"] = backend_schema
        schema["properties"] = schema_properties
        handler = spec.handler

        def strict_handler(arguments: JsonDict, *, selected_handler: ToolHandler = handler):
            if "backend" in arguments and arguments.get("backend") not in {"local", "remote"}:
                return {
                    "status": "BLOCK",
                    "failure_class": "backend_invalid",
                    "blockers": ["backend_must_be_local_or_remote"],
                    "backend": (
                        arguments.get("backend")
                        if isinstance(arguments.get("backend"), str)
                        else None
                    ),
                    "side_effects_executed": False,
                    "can_promote_to_success": False,
                }
            return selected_handler(arguments)

        contracted.append(
            ToolSpec(
                name=spec.name,
                description=spec.description,
                input_schema=schema,
                handler=strict_handler,
                output_schema=spec.output_schema,
                annotations=spec.annotations,
                examples=spec.examples,
            )
        )
    return contracted


def remote_cluster_tools() -> list[ToolSpec]:
    return catalog_remote_cluster_tools({
        'remote_cancel_own_gaussian_job': remote_cancel_own_gaussian_job,
        'remote_cluster_backend_contract': remote_cluster_backend_contract,
        'remote_cluster_profile': remote_cluster_profile,
        'remote_cluster_tool_handler': remote_cluster_tool_handler,
        'remote_collect_vasp_artifacts': remote_collect_vasp_artifacts,
        'remote_gaussian_adapt_node_resume_package': remote_gaussian_adapt_node_resume_package,
        'remote_gaussian_cleanup_scratch': remote_gaussian_cleanup_scratch,
        'remote_gaussian_module_probe': remote_gaussian_module_probe,
        'remote_gaussian_scratch_check': remote_gaussian_scratch_check,
        'remote_gaussian_status': remote_gaussian_status,
        'remote_gaussian_tail_log': remote_gaussian_tail_log,
        'remote_rehome_own_pending_gaussian_job': remote_rehome_own_pending_gaussian_job,
        'remote_run_command': remote_run_command,
        'remote_run_shell': remote_run_shell,
        'remote_run_with_modules': remote_run_with_modules,
        'remote_scheduler': remote_scheduler,
        'remote_stage_vasp_input_bundle': remote_stage_vasp_input_bundle,
        'remote_submit_canonical_gaussian_task': remote_submit_canonical_gaussian_task,
        'remote_submit_gaussian_pbs': remote_submit_gaussian_pbs,
        'remote_submit_gaussian_slurm': remote_submit_gaussian_slurm,
        'remote_submit_short_smoke_job': remote_submit_short_smoke_job,
        'remote_tail_file': remote_tail_file,
        'remote_tail_scheduler_logs': remote_tail_scheduler_logs,
        'remote_task_layout_profile': remote_task_layout_profile,
        'remote_task_materialize_dirs': remote_task_materialize_dirs,
        'remote_task_path_audit': remote_task_path_audit,
        'remote_task_path_plan': remote_task_path_plan,
        'vasp_remote_cluster_proxy_tools': vasp_remote_cluster_proxy_tools,
    })


def remote_run_command(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_run_command(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_run_shell(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_run_shell(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_run_with_modules(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_run_with_modules(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_submit_short_smoke_job(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_submit_short_smoke_job(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_task_path_audit(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_task_path_audit(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_task_materialize_dirs(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_task_materialize_dirs(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_layout_inventory(
    arguments: JsonDict, workdir: str, roles: list[str]
) -> tuple[list[JsonDict], JsonDict]:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_layout_inventory(arguments, workdir, roles, process_executor=run_process, remote_executor=run_remote_process)


def remote_tail_scheduler_logs(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_tail_scheduler_logs(arguments, process_executor=run_process, remote_executor=run_remote_process)
