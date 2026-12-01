"""Project submission with explicit daily and controlled strategies."""
from __future__ import annotations

import hashlib
from functools import partial
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from mcp_lifecycle_submit import chem_compute_real_run_submit as chem_compute_real_run_submit
from mcp_operation_values import optional_string as optional_string
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION
from mcp_project_adapters import (
    _project_facade_engine_call,
    _remote_vasp_bundle_using_legacy_potcar,
    _shared_project_application_result,
)
from mcp_project_context import (
    _project_facade_compose_arguments as _project_facade_compose_arguments,
)
from mcp_project_context import _project_facade_project_and_task as _project_facade_project_and_task
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import (
    _project_facade_remote_ml_manifest_error as _project_facade_remote_ml_manifest_error,
)
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_project_daily_submit import _project_facade_daily_submit as _project_facade_daily_submit
from mcp_project_daily_submit import (
    _project_facade_prepare_and_submit_vasp as implementation__project_facade_prepare_and_submit_vasp,
)
from mcp_project_gaussian import (
    _project_facade_prepare_and_submit_gaussian as implementation__project_facade_prepare_and_submit_gaussian,
)
from mcp_project_preparation import _project_facade_prepare
from project_host import project_task_call
from servers.authorization import (
    project_authorization_call,
    project_authorization_scope,
    validate_project_lease_scope,
)


def _project_facade_prepare_and_submit_vasp(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
) -> JsonDict:
    # The caller already holds the submit reservation. Reuse the prepare handler
    # without recording a second project operation under that reservation.
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_prepare_and_submit_vasp(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, submit=_project_facade_daily_submit, prepare=_project_facade_prepare)


def _project_facade_prepare_and_submit_gaussian(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
) -> JsonDict:
    # Reuse molecular prepare within the caller's existing submit reservation.
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_prepare_and_submit_gaussian(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, submit=_project_facade_daily_submit, prepare=_project_facade_prepare)


@project_authorization_call
@partial(project_task_call, action_name="submit")
def chem_compute_project_submit(arguments: JsonDict) -> JsonDict:
    """Submit a project task without exposing internal ticket/binding fields."""

    arguments = _remote_vasp_bundle_using_legacy_potcar(arguments)
    if shared := _shared_project_application_result("submit", arguments):
        return shared

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or "remote"
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "submit",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    manifest_error = _project_facade_remote_ml_manifest_error(
        arguments,
        backend=backend,
        action="submit",
    )
    if engine == "ml" and manifest_error is not None:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=manifest_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="submit_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    execution_mode = active_execution_mode() or normalize_execution_mode(
        arguments.get("execution_mode"),
        default=configured_execution_mode(),
    )
    daily_bounded_md_submit = (
        engine == "md"
        and backend != "local"
        and execution_mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}
        and arguments.get("execute") is True
    )
    inline_vasp = engine == "vasp" and bool(
        arguments.get("local_bundle_dir") or arguments.get("input_bundle_arguments")
    )
    if (
        engine in {"vasp", "gaussian"}
        and backend != "local"
        and execution_mode is not ExecutionMode.CONTROLLED
    ):
        with project_authorization_scope(str(project_root)):
            if inline_vasp and not arguments.get("_project_preparation_plan"):
                return _project_facade_prepare_and_submit_vasp(
                    arguments,
                    project_root=project_root,
                    task_id=task_id,
                    workdir=workdir,
                    backend=backend,
                )
            if engine == "gaussian" and (
                arguments.get("structure_path") or arguments.get("input_bundle_arguments")
            ):
                return _project_facade_prepare_and_submit_gaussian(
                    arguments,
                    project_root=project_root,
                    task_id=task_id,
                    workdir=workdir,
                    backend=backend,
                )
            return _project_facade_daily_submit(
                arguments,
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
            )
    if inline_vasp and backend != "local":
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["controlled_vasp_explicit_prepare_required"]},
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    if engine in {"vasp", "gaussian"} and backend == "local" and arguments.get("execute") is True:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "BLOCK",
                "blockers": ["local_engine_execution_not_implemented"],
                "message": "本机执行尚未接通, 请使用配置好的远端计算环境。",
            },
            execution_allowed=False,
            execute_requested=True,
        )
    nested_submit = arguments.get("submit_arguments")
    nested_submit = nested_submit if isinstance(nested_submit, dict) else {}
    submit_remote_paths: list[str] = []
    submit_path_fields = ("remote_workdir", "submission_locator")
    if engine not in {"ml", "md"}:
        submit_path_fields = (*submit_path_fields, "workdir")
    for key in submit_path_fields:
        value = nested_submit.get(key) or arguments.get(key)
        if optional_string(value):
            submit_remote_paths.append(str(value))
    if engine == "ml" and optional_string(arguments.get("manifest_path")):
        submit_remote_paths.append(str(arguments["manifest_path"]))
    if engine == "ml" and isinstance(arguments.get("structures"), list):
        submit_remote_paths.extend(str(path) for path in arguments["structures"])
    lease_block = None
    if not daily_bounded_md_submit:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine=engine,
            operation="submit",
            remote_paths=submit_remote_paths,
        )
    if lease_block is not None:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=lease_block,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    internal_authorization: JsonDict | None = None
    if engine not in {"vasp", "gaussian"}:
        project_authorization: JsonDict | None = None
        if backend != "local" and arguments.get("execute") is True and (
            optional_string(arguments.get("project_lease_path"))
            or optional_string(arguments.get("lease_id"))
            or not daily_bounded_md_submit
        ):
            project_authorization = validate_project_lease_scope(
                {**arguments, "project_root": str(project_root)},
                target=optional_string(arguments.get("target")),
                engine=engine,
                operation="submit",
                remote_paths=submit_remote_paths,
                resources=dict(arguments.get("resources") or {}),
            )
            if project_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="submit",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated={
                        "status": "blocked",
                        "blockers": list(project_authorization.get("blockers") or ["project_lease_required"]),
                        "authorization": project_authorization,
                    },
                    execution_allowed=False,
                    execute_requested=True,
                    extra={"project_authorization": project_authorization},
                )
            arguments.update(
                {
                    "project_lease_path": project_authorization["lease_path"],
                    "lease_id": project_authorization["lease_id"],
                    "project_operation": "submit",
                    "project_root": str(project_root),
                }
            )
        engine_result = _project_facade_engine_call(
            engine=engine,
            action="submit",
            arguments=arguments,
        )
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=engine_result,
            execution_allowed=lease_block is None,
            execute_requested=arguments.get("execute") is True,
            extra={
                **({"scheduler": "slurm"} if engine == "md" and backend != "local" else {}),
                **({"project_authorization": project_authorization} if project_authorization else {}),
                **(
                    {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )
    submit_arguments: JsonDict = {
        "engine": engine,
        "project_root": str(project_root),
        "request_id": optional_string(arguments.get("request_id")) or f"project.{task_id}",
        "submission_locator": optional_string(arguments.get("submission_locator")) or str(workdir),
        "submission_ref": {
            "ref_id": "sha256:" + hashlib.sha256(str(workdir).encode("utf-8")).hexdigest(),
            "ref_type": f"{engine}_submission_request",
        },
        "workdir": str(workdir),
        "task_family": optional_string(arguments.get("task_family")) or "default",
        "backend": backend,
        "target": optional_string(arguments.get("target")),
        "execute": bool(arguments.get("execute", False)),
        # The project_task_call wrapper owns durable task recording and shared
        # monitor registration for facade submits; avoid registering twice in
        # the delegated direct-run helper.
        "background_monitor": False,
    }
    for key in ("project_lease_path", "lease_id"):
        if arguments.get(key) is not None:
            submit_arguments[key] = arguments[key]
    if arguments.get("manifest_path") is not None:
        submit_arguments["manifest_path"] = arguments["manifest_path"]
    for key in ("parameters", "resources", "task_id", "logical_task_id"):
        if arguments.get(key) is not None:
            submit_arguments[key] = arguments[key]
    if engine == "vasp" and arguments.get("expected_input_identity") is not None:
        submit_arguments["expected_input_identity"] = arguments["expected_input_identity"]
    nested = arguments.get("submit_arguments")
    if isinstance(nested, dict):
        submit_arguments["submit_arguments"] = dict(nested)
    delegated = chem_compute_real_run_submit(submit_arguments)
    return _project_facade_projection(
        action="submit",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=lease_block is None,
        execute_requested=arguments.get("execute") is True,
        extra={
            "submit_executed": bool(delegated.get("side_effects_executed")),
            **({"scheduler": "slurm"} if backend != "local" else {}),
        },
    )
