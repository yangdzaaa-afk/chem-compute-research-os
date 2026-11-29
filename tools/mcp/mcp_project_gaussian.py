"""Gaussian project preparation and inline submission using the existing molecular and daily adapters."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_project_context import _project_facade_projection as _project_facade_projection


def _project_facade_prepare_and_submit_gaussian(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, backend: str, submit, prepare) -> JsonDict:
    # Reuse molecular prepare within the caller's existing submit reservation.
    prepared = prepare(arguments)
    execute = arguments.get("execute") is True
    details = prepared.get("details") or {}
    preflight = details.get("preflight") or {}
    preparation = details.get("preparation") or {}
    name = prepared.get("input_file")
    identity = prepared.get("input_identity") or {}
    evidence = {
        key: prepared[key]
        for key in ("input_file", "input_identity", "visualization_structures")
        if key in prepared
    }
    if preparation.get("input_path"):
        evidence["prepare_stages"] = {
            "readback_verified": preparation.get("readback_verified") is True,
            "local_bundle_dir": str(Path(preparation["input_path"]).parent),
            "input_file": name,
            "input_identity": identity,
        }
    if execute and prepared["status"] == "planned" and (
        preparation.get("readback_verified") is not True
        or preflight.get("can_submit") is not True
        or not name
        or not identity.get(name, {}).get("sha256")
    ):
        prepared = {
            **prepared,
            "status": "blocked",
            "blockers": ["prepared_gaussian_input_not_submit_ready"],
        }
    if not execute or prepared["status"] != "planned":
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=prepared,
            execution_allowed=not execute and prepared["status"] == "planned",
            execute_requested=execute,
            extra={**evidence, "details": details},
        )
    submitted = submit(
        {**arguments, "input_file": name, "expected_input_identity": identity},
        project_root=project_root,
        task_id=task_id,
        engine="gaussian",
        workdir=workdir,
        backend=backend,
    )
    return {
        **submitted,
        **evidence,
        "details": {**details, **submitted.get("details", {})},
    }


def _project_facade_gaussian_prepare(arguments, *, project_root, task_id, workdir, backend, remote_executor):
    engine = 'gaussian'
    from servers.gaussian_daily import daily_gaussian_submit

    molecular = bool(arguments.get("structure_path") or arguments.get("input_bundle_arguments"))
    preparation = {}
    if molecular:
        from project_gaussian import prepare_molecular_input

        daily, preparation = prepare_molecular_input(arguments, remote_executor)
    elif arguments.get("execute") is not True:
        daily = {"status": "planned", "blockers": [], "can_submit": False}
    else:
        daily = daily_gaussian_submit(
            {**arguments, "workdir": arguments.get("remote_workdir"), "dry_run": True}
        )
    return _project_facade_projection(
        action="prepare",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated={
            "result": daily,
            "side_effects_executed": bool(preparation.get("input_path")),
            "mutating_side_effects_executed": bool(preparation.get("input_path")),
        },
        execution_allowed=daily.get("can_submit") is True,
        execute_requested=arguments.get("execute") is True,
        extra={
            "details": {"preflight": daily, "preparation": preparation},
            "input_file": daily.get("input_file") or arguments.get("input_file"),
            "input_identity": daily.get("input_identity", {}),
            "visualization_structures": preparation.get("visualization_structures", []),
        },
    )
