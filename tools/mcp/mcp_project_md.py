"""GROMACS project preparation, submission, observation and analysis through the existing MD adapter."""
from __future__ import annotations

from pathlib import PurePosixPath

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_compute_md.msd_profile import GromacsMsdParameters
from chem_compute_md.rdf_profile import GromacsRdfParameters
from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload


def _project_facade_md_gromacs_arguments(arguments: JsonDict, *, operation: str) -> JsonDict:
    nested_key = {
        "submit": "submit_arguments",
        "collect": "collect_arguments",
        "analyze": "analyze_arguments",
    }.get(operation)
    nested = arguments.get(nested_key) if nested_key else None
    nested_values = nested if isinstance(nested, dict) else {}

    def value(name: str, default: object = None) -> object:
        if name in nested_values and nested_values[name] is not None:
            return nested_values[name]
        return arguments.get(name, default)

    job_ids = arguments.get("job_ids")
    job_id = value("job_id")
    if not job_id and isinstance(job_ids, list) and job_ids:
        job_id = job_ids[0]
    result: JsonDict = {
        "operation": operation,
        "target": value("target"),
        "remote_workdir": value("remote_workdir"),
        "remote_root": value("remote_root"),
        "tpr_path": value("tpr_path"),
        "expected_input_identity": value("expected_input_identity"),
        "deffnm": value("deffnm"),
        "job_name": value("job_name"),
        "module": value("module"),
        "executable": value("executable"),
        "runtime_prefix": value("runtime_prefix"),
        "job_id": job_id,
        "resources": value("resources", {}),
        "artifact_names": value("artifact_names", []),
        "authorization_ticket_path": value("authorization_ticket_path"),
        "project_lease_path": arguments.get("project_lease_path"),
        "lease_id": arguments.get("lease_id"),
        "project_operation": arguments.get("project_operation"),
        "project_root": arguments.get("project_root"),
        "execute": bool(arguments.get("execute", False)),
        "run_id": value("run_id"),
        "timeout_seconds": value("timeout_seconds"),
        "analysis_kind": value("analysis_kind"),
        "analysis_source_path": value("analysis_source_path"),
        "analysis_output_name": value("analysis_output_name"),
        "analysis_dir": value("analysis_dir"),
        "analysis_selection": value("analysis_selection"),
        "analysis_index_path": value("analysis_index_path"),
        **{
            key: value(key)
            for key in (GromacsRdfParameters.model_fields | GromacsMsdParameters.model_fields)
            if key != "analysis_selection"
        },
        "execution_mode": (
            active_execution_mode()
            or normalize_execution_mode(
                arguments.get("execution_mode"), default=configured_execution_mode()
            )
        ).value,
    }
    return {key: item for key, item in result.items() if item is not None}


def _project_facade_md_call(*, action, arguments, delegate, filter_arguments):
    if action == "prepare":
        if (
            optional_string(arguments.get("tpr_path"))
            and normalize_execution_mode(
                arguments.get("execution_mode"),
                default=active_execution_mode() or configured_execution_mode(),
            )
            is not ExecutionMode.CONTROLLED
        ):
            # Reuse the actual submission checks without any remote access or
            # mutation. A prepared TPR does not need the research object chain.
            preflight = _project_facade_md_call(
                action="submit", arguments={**arguments, "execute": False}
            , delegate=delegate, filter_arguments=filter_arguments)
            if arguments.get("execute") is not True or _project_facade_delegated_blocked(preflight):
                return preflight
            # Snapshot the existing TPR through the engine's metadata collector.
            # Preparation does not generate a TPR or submit a simulation.
            tpr_name = PurePosixPath(str(arguments["tpr_path"])).name
            snapshot = delegate(
                server="md-engine", tool="md_engine_gromacs_run",
                arguments={
                    **_project_facade_md_gromacs_arguments(arguments, operation="collect"),
                    "artifact_names": [tpr_name], "execute": True,
                },
            )
            payload = _project_facade_result_payload(snapshot)
            present = (payload.get("artifact_manifest") or {}).get("present", [])
            identity = {
                item["name"]: {"sha256": item["remote_sha256"]}
                for item in present if isinstance(item, dict)
                and item.get("name") == tpr_name and item.get("remote_sha256")
            }
            return {
                **snapshot,
                "result": {**payload, "input_identity": identity,
                           "can_submit": not _project_facade_delegated_blocked(snapshot)
                           and len(identity) == 1},
            }
        call_arguments = filter_arguments(
            server="md-engine",
            tool="md_system_preflight",
            arguments=arguments,
            nested_key="preflight_arguments",
        )
        return delegate(
            server="md-engine", tool="md_system_preflight", arguments=call_arguments
        )
    if action == "status":
        if optional_string(arguments.get("remote_workdir")) and (
            arguments.get("job_id") or arguments.get("job_ids")
        ):
            return delegate(
                server="md-engine",
                tool="md_engine_gromacs_run",
                arguments=_project_facade_md_gromacs_arguments(arguments, operation="status"),
            )
        return delegate(
            server="md-engine", tool="md_engine_profile", arguments={}
        )
    if action == "analyze":
        backend = str(arguments.get("backend") or "remote").strip().lower()
        if backend == "local":
            return {
                "status": "blocked",
                "blockers": ["md_gromacs_remote_backend_required"],
                "warnings": ["GROMACS 分析只调用集群软件, 不在本机安装或执行 GROMACS。"],
            }
        if backend not in {"remote", "gromacs", "gromacs-slurm", "gromacs_slurm"}:
            return {
                "status": "blocked",
                "blockers": ["md_gromacs_backend_required"],
                "warnings": ["当前已接入的 MD 分析后端是集群 GROMACS; 其他后端需单独适配。"],
            }
        call_arguments = _project_facade_md_gromacs_arguments(arguments, operation="analyze")
        missing_blockers = []
        for field, blocker in (
            ("remote_workdir", "remote_workdir_required"),
            ("analysis_kind", "gromacs_analysis_kind_required"),
            ("analysis_source_path", "gromacs_analysis_source_required"),
            ("analysis_output_name", "gromacs_analysis_output_name_invalid"),
            ("analysis_selection", "gromacs_analysis_selection_invalid"),
        ):
            if not optional_string(call_arguments.get(field)):
                missing_blockers.append(blocker)
        if missing_blockers:
            return {
                "status": "blocked",
                "blockers": missing_blockers,
                "warnings": ["GROMACS 分析需要明确远端输入、输出和选择项。"],
            }
        return delegate(
            server="md-engine",
            tool="md_engine_gromacs_run",
            arguments=call_arguments,
        )
    backend = str(arguments.get("backend") or "remote").strip().lower()
    if backend == "local":
        return {
            "status": "blocked",
            "blockers": ["md_gromacs_remote_backend_required"],
            "warnings": ["GROMACS 运行入口只调用集群软件, 不在本机安装或执行 GROMACS。"],
        }
    if backend not in {"remote", "gromacs", "gromacs-slurm", "gromacs_slurm"}:
        return {
            "status": "blocked",
            "blockers": ["md_gromacs_backend_required"],
            "warnings": ["当前已接入的 MD 远程后端是集群 GROMACS; 其他后端需单独适配。"],
        }
    call_arguments = _project_facade_md_gromacs_arguments(arguments, operation=action)
    missing_blockers = []
    if not optional_string(call_arguments.get("remote_workdir")):
        missing_blockers.append("remote_workdir_required")
    if action in {"submit", "collect"} and not optional_string(call_arguments.get("tpr_path")):
        missing_blockers.append("gromacs_tpr_path_required")
    if missing_blockers:
        return {
            "status": "blocked",
            "blockers": missing_blockers,
            "warnings": ["GROMACS 远端入口需要明确的集群工作目录和已生成的 .tpr 输入文件。"],
        }
    return delegate(
        server="md-engine",
        tool="md_engine_gromacs_run",
        arguments=call_arguments,
    )
