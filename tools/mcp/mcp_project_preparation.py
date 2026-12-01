"""Project preparation and structure-screening action ownership."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from typing import Any

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from execution_authority import active_decision_context
from mcp_execution_ports import run_remote_process as run_remote_process
from mcp_lifecycle_preflight import (
    chem_compute_real_run_preflight as chem_compute_real_run_preflight,
)
from mcp_operation_values import optional_string as optional_string
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION
from mcp_project_adapters import (
    _project_facade_engine_call,
    _project_facade_gaussian_prepare,
    _remote_vasp_bundle_using_legacy_potcar,
    _shared_project_application_result,
)
from mcp_project_context import (
    _project_facade_compose_arguments as _project_facade_compose_arguments,
)
from mcp_project_context import _project_facade_project_and_task as _project_facade_project_and_task
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_router_call import chem_compute_call_tool as chem_compute_call_tool
from mcp_router_call import lifecycle_delegate_tool as lifecycle_delegate_tool
from mcp_vasp_prepare import (
    _project_facade_vasp_prepare as implementation__project_facade_vasp_prepare,
)
from mcp_vasp_prepare import prepare_vasp_project
from project_host import project_task_call
from servers.authorization import project_authorization_call


def _project_facade_vasp_prepare(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    target: str | None,
) -> tuple[JsonDict, JsonDict, JsonDict | None]:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_vasp_prepare(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, target=target, preflight=chem_compute_real_run_preflight, delegate=lifecycle_delegate_tool, remote_executor=run_remote_process)


@project_authorization_call
def chem_compute_project_structure_screen(arguments: JsonDict) -> JsonDict:
    from chem_compute_vasp.modeling import (
        StructureScreeningWorkflowRequest,
        issue_adsorbate_candidate_manifest,
    )

    manifest_arguments = arguments.get("manifest")
    candidates = (
        manifest_arguments.get("candidates")
        if isinstance(manifest_arguments, Mapping)
        else None
    )
    requested_top_k = arguments.get("top_k")
    if (
        isinstance(candidates, list)
        and type(requested_top_k) is int
        and requested_top_k > len(candidates)
    ):
        return {
            "status": "blocked",
            "operation": "structure_screening_preview",
            "blockers": ["top_k_exceeds_candidate_count"],
            "candidate_count": len(candidates),
            "requested_top_k": requested_top_k,
            "local_backend_executed": False,
            "remote_upload_performed": False,
            "scheduler_submit_performed": False,
            "qualification_ceiling": "engineering_validation",
        }

    mode = active_execution_mode() or configured_execution_mode()
    try:
        request_arguments = {
            key: value
            for key, value in arguments.items()
            if key not in {"decision_context", "execution_mode", "execution_binding"}
        }
        request = StructureScreeningWorkflowRequest.model_validate(request_arguments)
    except (TypeError, ValueError) as exc:
        return {"status": "blocked", "blockers": [str(exc) or "structure_screening_request_invalid"]}

    manifest = request.manifest
    candidate_output: Mapping[str, Any] | None = None
    if request.adsorbate_request is not None:
        modeling_request = request.adsorbate_request
        active_context = active_decision_context()
        if active_context is not None:
            context_payload = (
                active_context.model_dump(mode="json")
                if hasattr(active_context, "model_dump")
                else dict(active_context)
            )
            supplied_context = modeling_request.decision_context
            if supplied_context is not None and supplied_context.model_dump(mode="json") != context_payload:
                return {
                    "status": "blocked",
                    "blockers": ["adsorbate_decision_context_mismatch"],
                }
            modeling_request = type(modeling_request).model_validate(
                {
                    **modeling_request.model_dump(mode="json", exclude_none=True),
                    "decision_context": context_payload,
                }
            )
        generation_arguments = modeling_request.model_dump(mode="json", exclude_none=True)
        generated = lifecycle_delegate_tool(
            server="vasp",
            tool="vasp_modeling_adsorbate_candidates",
            arguments={**generation_arguments, "execution_mode": mode.value},
        )
        candidate_output_value = generated.get("result")
        if generated.get("call_status") != "ok" or not isinstance(candidate_output_value, Mapping):
            error = generated.get("error")
            error = error if isinstance(error, Mapping) else {}
            return {
                "status": generated.get("result_status") or "blocked",
                "blockers": [str(error.get("code") or "adsorbate_candidate_generation_failed")],
            }
        candidate_output = candidate_output_value
        if candidate_output.get("status") != "ok":
            return {
                "status": "blocked",
                "blockers": candidate_output.get("blockers")
                or ["adsorbate_candidate_generation_failed"],
            }
        manifest_identity = hashlib.sha256(
            json.dumps(
                {
                    "request_id": request.adsorbate_request.request_id,
                    "input_sha256": candidate_output.get("input_sha256"),
                    "output_sha256": candidate_output.get("output_sha256"),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        source_ref = f"campaign:adsorbate-screen/{manifest_identity}"
        try:
            manifest = issue_adsorbate_candidate_manifest(
                candidate_output,
                modeling_request,
                manifest_id=f"adsorbate-screen-{manifest_identity[:24]}",
                source_ref=source_ref,
            )
        except (TypeError, ValueError) as exc:
            return {
                "status": "blocked",
                "blockers": [str(exc) or "generated_candidate_manifest_invalid"],
            }

    if manifest is None:
        return {"status": "blocked", "blockers": ["structure_screening_manifest_missing"]}
    target_arguments = request.model_dump(
        mode="json", exclude={"adsorbate_request", "manifest"}, exclude_none=True
    )
    target_arguments["manifest"] = manifest.model_dump(mode="json")
    delegated_arguments: JsonDict = {
        "server": "vasp",
        "tool": "vasp_modeling_structure_screen_preview",
        "arguments": target_arguments,
        "execution_mode": mode.value,
    }
    for key in ("decision_context", "execution_binding"):
        if arguments.get(key) is not None:
            delegated_arguments[key] = arguments[key]
    result = chem_compute_call_tool(delegated_arguments)
    if result.get("call_status") != "ok":
        error = result.get("error")
        error = error if isinstance(error, dict) else {}
        return {
            "status": result.get("result_status") or "blocked",
            "blockers": [error.get("code") or "structure_screen_tool_call_failed"],
            "details": error.get("details") or {},
        }
    payload = result.get("result")
    if not isinstance(payload, dict):
        return {"status": "unknown"}
    if candidate_output is None:
        return payload
    generation_record = {
        "status": "ok",
        "operation": candidate_output.get("operation"),
        "candidate_count": candidate_output.get("candidate_count"),
        "input_sha256": candidate_output.get("input_sha256"),
        "output_sha256": candidate_output.get("output_sha256"),
        "manifest_id": manifest.manifest_id,
        "manifest_sha256": manifest.content_sha256,
        "qualification_ceiling": candidate_output.get("qualification_ceiling"),
        "warnings": candidate_output.get("warnings", []),
    }
    return {
        **payload,
        "candidate_generation": generation_record,
        "manifest_issuer_authenticity_verified": False,
    }


@partial(project_task_call, action_name="prepare")
def chem_compute_project_prepare(arguments: JsonDict) -> JsonDict:
    """Prepare one project task through the existing engine preflight facade."""

    return _project_facade_prepare(arguments)


def _project_facade_prepare(arguments: JsonDict) -> JsonDict:
    arguments = _remote_vasp_bundle_using_legacy_potcar(arguments)
    if shared := _shared_project_application_result("prepare", arguments):
        return shared
    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or (
        "remote"
        if engine == "vasp" and optional_string(arguments.get("remote_workdir"))
        else "local"
    )
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "prepare",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="preflight_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="prepare",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=True,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    if (
        engine == "gaussian"
        and backend != "local"
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is not ExecutionMode.CONTROLLED
    ):
        return _project_facade_gaussian_prepare(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend)
    if engine not in {"vasp", "gaussian"}:
        engine_result = _project_facade_engine_call(
            engine=engine,
            action="prepare",
            arguments=arguments,
        )
        return _project_facade_projection(
            action="prepare",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=engine_result,
            execution_allowed=True,
            execute_requested=arguments.get("execute") is True,
            extra={"input_identity": _project_facade_result_payload(engine_result).get("input_identity", {})},
        )
    if engine == "vasp" and (
        arguments.get("input_bundle_arguments")
        or arguments.get("local_bundle_dir")
        or arguments.get("remote_workdir")
        or arguments.get("materialize_arguments")
    ):
        return prepare_vasp_project(
            arguments, project_root=project_root, task_id=task_id, workdir=workdir,
            backend=backend, prepare_inputs=_project_facade_vasp_prepare,
        )
    delegated_arguments: JsonDict = {
        "engine": engine,
        "project_root": str(project_root),
        "workdir": str(workdir),
        "task_family": optional_string(arguments.get("task_family")) or "default",
        "backend": backend,
        "target": optional_string(arguments.get("target")),
        "execute": bool(arguments.get("execute", False)),
    }
    if isinstance(arguments.get("preflight_arguments"), dict):
        delegated_arguments["preflight_arguments"] = dict(arguments["preflight_arguments"])
    for key in (
        "manifest_path",
        "structure_path",
        "logical_task_id",
        "campaign_root",
        "parameters",
        "resources",
        "task_id",
    ):
        if arguments.get(key) is not None:
            delegated_arguments[key] = arguments[key]
    delegated = chem_compute_real_run_preflight(delegated_arguments)
    return _project_facade_projection(
        action="prepare",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=True,
        execute_requested=arguments.get("execute") is True,
        extra={"prepare_executed": bool(delegated.get("side_effects_executed"))},
    )
