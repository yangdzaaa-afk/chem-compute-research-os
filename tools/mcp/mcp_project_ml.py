"""Separate synchronous local MLIP scoring from existing remote batch task operations."""
from __future__ import annotations

from mcp_operation_values import optional_string as optional_string
from mcp_project_context import _project_facade_dry_run as _project_facade_dry_run


def _project_facade_ml_call(*, action, arguments, delegate, filter_arguments):
    if str(arguments.get("backend") or "").lower() == "local":
        parameters = dict(arguments.get("parameters") or {})
        if action in {"prepare", "status"}:
            call_arguments = (
                filter_arguments(
                    server="mlip", tool="mlip_runtime_profile", arguments=arguments,
                    nested_key="preflight_arguments",
                )
                if action == "prepare"
                else {}
            )
            call_arguments["execution_site"] = "local"
            return delegate(
                server="mlip", tool="mlip_runtime_profile",
                arguments=call_arguments,
            )
        if action == "submit":
            operation = parameters.pop("operation", "score")
            if operation not in {"score", "relax_short"}:
                return {"status": "blocked", "blockers": ["local_mlip_operation_not_supported"]}
            tool = "mlip_relax_short" if operation == "relax_short" else "mlip_score_structure"
            call_arguments = filter_arguments(
                server="mlip", tool=tool, arguments={"parameters": parameters},
                nested_key="parameters",
            )
            call_arguments.update({"execution_site": "local", "project_root": arguments.get("project_root"),
                                   "dry_run": _project_facade_dry_run(arguments)})
            return delegate(server="mlip", tool=tool, arguments=call_arguments)
    if action == "prepare":
        call_arguments = filter_arguments(
            server="mlip",
            tool="mlip_runtime_profile",
            arguments=arguments,
            nested_key="preflight_arguments",
        )
        return delegate(
            server="mlip", tool="mlip_runtime_profile", arguments=call_arguments
        )
    if action == "status":
        tool = "mlip_batch_status" if arguments.get("manifest_path") else "mlip_runtime_profile"
        call_arguments = (
            {"manifest_path": arguments["manifest_path"], "target": arguments.get("target")}
            if tool == "mlip_batch_status"
            else {"target": arguments.get("target")}
        )
        return delegate(server="mlip", tool=tool, arguments=call_arguments)
    if action in {"submit", "collect"}:
        tool = "mlip_submit_batch" if action == "submit" else "mlip_collect_batch_results"
        manifest_path = optional_string(arguments.get("manifest_path"))
        if not manifest_path:
            return {
                "status": "blocked",
                "blockers": ["mlip_manifest_path_required"],
                "warnings": [
                    "MLIP 批处理需要 manifest_path; 新批次同时提供 structures 即可生成并执行, 旧 manifest 可直接续跑。"
                ],
            }
        call_arguments = {
            "manifest_path": manifest_path,
            "target": arguments.get("target"),
            "dry_run": _project_facade_dry_run(arguments),
        }
        if action == "submit":
            if "structures" in arguments:
                call_arguments["structures"] = arguments["structures"]
            parameters = arguments.get("parameters")
            parameters = parameters if isinstance(parameters, dict) else {}
            for key in ("model", "operation", "weight_ref", "steps", "fmax", "task"):
                value = arguments.get(key, parameters.get(key))
                if value is not None:
                    call_arguments[key] = value
        for key in ("parameters", "resources", "task_id"):
            if arguments.get(key) is not None:
                call_arguments[key] = arguments[key]
        for key in ("project_lease_path", "lease_id", "project_operation", "project_root"):
            if arguments.get(key) is not None:
                call_arguments[key] = arguments[key]
        for key in ("authorization_ticket", "authorization_ticket_path", "timeout_seconds"):
            if arguments.get(key) is not None:
                call_arguments[key] = arguments[key]
        if action == "submit" and call_arguments.get("project_lease_path"):
            call_arguments["project_operation"] = "submit"
        return delegate(
            server="mlip",
            tool=tool,
            arguments=call_arguments,
        )
