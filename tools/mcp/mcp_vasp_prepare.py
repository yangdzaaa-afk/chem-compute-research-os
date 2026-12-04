"""VASP project input preparation and staging through explicit engine and execution ports."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    remote_project_root_for_target,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import _project_facade_delegated_blocked, _project_facade_projection
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_results import _daily_vasp_submission_receipt as _daily_vasp_submission_receipt
from mcp_vasp_input_compile import (
    _compile_and_check_inputs,
    _plan_potential_inputs,
    _preparation_stages,
)
from mcp_vasp_input_intent import VASP_INPUT_BUNDLE_FILES as VASP_INPUT_BUNDLE_FILES
from mcp_vasp_input_intent import (
    _project_facade_candidate_source_bytes as _project_facade_candidate_source_bytes,
)
from mcp_vasp_input_intent import _read_preparation_intent
from mcp_vasp_staging import (
    _prepare_existing_remote_potcar,
    _prepare_remote_source_inputs,
    _stage_prepared_remote_inputs,
)


def _plan_preparation_resources(intent, *, target):
    arguments = intent.arguments
    nested_preflight = intent.nested_preflight
    remote_workdir = intent.remote_workdir
    daily_mode = intent.daily_mode
    resource_plan: JsonDict = {}
    if daily_mode and remote_workdir and arguments.get("resources"):
        from servers.vasp_daily import daily_vasp_submit

        planned = daily_vasp_submit(
            {
                **nested_preflight,
                **arguments,
                "workdir": remote_workdir,
                "remote_root": arguments.get("remote_root")
                or remote_project_root_for_target(
                    target,
                    fallback_root=REMOTE_PROJECT_ROOT,
                )[0],
                "dry_run": True,
            },
            plan_only=True,
        )
        resource_plan = _daily_vasp_submission_receipt(planned)
        if planned.get("blockers"):
            return None, (
                planned,
                {"execution_order": ["resource_preflight"], "resource_plan": resource_plan},
                None,
            )
        if planned.get("resources"):
            arguments = {**arguments, "resources": planned["resources"]}
    intent.arguments = arguments
    return resource_plan, None



def _reuse_prepared_inputs(intent, resource_plan):
    arguments = intent.arguments
    remote_input_sources = intent.remote_input_sources
    nested_preflight = intent.nested_preflight
    input_bundle_arguments = intent.input_bundle_arguments
    execute = intent.execute
    remote_workdir = intent.remote_workdir
    daily_mode = intent.daily_mode
    previous_plan = intent.previous_plan
    local_bundle_path = intent.local_bundle_path
    if (
        execute
        and daily_mode
        and previous_plan.get("input_sha256")
        and previous_plan.get("local_bundle_dir") == str(local_bundle_path)
        and previous_plan.get("local_hashes")
        and resource_plan.get("script_sha256") == previous_plan.get("script_sha256")
        and resource_plan.get("resource_plan_sha256") == previous_plan.get("resource_plan_sha256")
        and (
            "authorized_nodes" not in previous_plan
            or resource_plan.get("authorized_nodes") == previous_plan["authorized_nodes"]
        )
        and resource_plan.get("lease_scope_sha256") == previous_plan.get("lease_scope_sha256")
        and (resource_plan.get("authorization") or {}).get("lease_id")
        == previous_plan.get("lease_id")
        and not (
            input_bundle_arguments or remote_input_sources or arguments.get("materialize_arguments")
        )
        and not (arguments.get("neb_path") or arguments.get("candidate_source"))
    ):
        # Check local files and re-read the staged inputs before reusing a plan.
        # A missing local file follows normal preparation and yields its usual error.
        local_names = ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
        local_hashes = {}
        expected_local_hashes = dict(previous_plan["local_hashes"])
        if set(previous_plan["local_hashes"]) == set(local_names):
            potential = local_bundle_path / "POTCAR"
            if not potential.exists() and not potential.is_symlink():
                # A frozen three-file bundle keeps its POTCAR on the cluster.
                # The expected plan below still revalidates all four remote hashes.
                local_names = ("INCAR", "KPOINTS", "POSCAR")
                expected_local_hashes.pop("POTCAR")
            for name in local_names:
                path = local_bundle_path / name
                if path.is_file() and not path.is_symlink():
                    with path.open("rb") as source:
                        local_hashes[name] = hashlib.file_digest(source, "sha256").hexdigest()
        if local_hashes == expected_local_hashes:
            from servers.vasp_daily import daily_vasp_submit

            cached = daily_vasp_submit(
                {**nested_preflight, **arguments, "workdir": remote_workdir, "dry_run": True},
                expected_plan=previous_plan,
            )
            return (
                cached,
                {
                    "execution_order": ["resource_preflight", "remote_readback_verification"],
                    "local_bundle_dir": str(local_bundle_path),
                    "remote_workdir": remote_workdir,
                    "resource_plan": resource_plan,
                    "submission_preflight": cached,
                    "readback_verified": cached.get("can_submit") is True,
                    "remote_staging": {"status": "skipped", "reused_existing_inputs": True},
                },
                None,
            )
    return None



























def _preflight_prepared_inputs(intent, potentials, resource_plan, stage_info, handoff, *, project_root, task_id, backend, target, preflight):
    arguments = intent.arguments
    nested_preflight = intent.nested_preflight
    execute = intent.execute
    remote_workdir = intent.remote_workdir
    daily_mode = intent.daily_mode
    local_bundle_path = intent.local_bundle_path
    neb_contents = intent.neb_contents
    preflight_workdir = remote_workdir if backend != "local" else str(local_bundle_path)
    if daily_mode:
        if not execute:
            return (
                {"status": "planned", "blockers": [], "side_effects_executed": False},
                stage_info,
                None,
            )
        from servers.vasp_daily import daily_vasp_submit

        daily_arguments = {
            **nested_preflight,
            **arguments,
            "workdir": preflight_workdir,
            "project_root": str(project_root),
            "task_family": arguments.get("task_family"),
            "dry_run": True,
        }
        daily = (
            daily_vasp_submit(daily_arguments, expected_plan=resource_plan)
            if resource_plan.get("script_sha256")
            else daily_vasp_submit(daily_arguments)
        )
        if neb_contents and isinstance(daily.get("input_identity"), dict):
            from project_neb import neb_input_identity_matches

            actual = daily["input_identity"]
            previous_identity = stage_info.get("input_identity") or {}
            unchanged = all(
                actual.get(name, {}).get("sha256") == identity.get("sha256")
                for name, identity in previous_identity.items()
            ) and neb_input_identity_matches(actual, neb_contents)
            if unchanged:
                # Reuse the submit preflight's measured byte counts, including
                # the redacted POTCAR size, without exposing licensed content.
                stage_info["input_identity"] = {
                    name: {
                        key: value for key, value in identity.items() if key in {"sha256", "bytes"}
                    }
                    for name, identity in actual.items()
                }
            else:
                stage_info["readback_verified"] = False
                daily = {
                    **daily,
                    "status": "BLOCK",
                    "blockers": [
                        *(daily.get("blockers") or []),
                        "neb_prepared_input_readback_changed",
                    ],
                }
        stage_info["submission_preflight"] = daily
        return {"result": daily, "status": daily["status"]}, stage_info, None
    nested_preflight.update(
        {
            "workdir": preflight_workdir,
            "backend": backend,
            "target": target,
            "task_family": optional_string(arguments.get("task_family")) or "default",
            "logical_task_id": optional_string(arguments.get("logical_task_id")) or task_id,
            "campaign_root": arguments.get("campaign_root") or str(project_root),
        }
    )
    for key in (
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "input_bundle_gate_status",
    ):
        if handoff.get(key) is not None:
            nested_preflight.setdefault(key, handoff[key])
    delegated_arguments: JsonDict = {
        "engine": "vasp",
        "workdir": preflight_workdir,
        "task_family": nested_preflight["task_family"],
        "backend": backend,
        "target": target,
        "execute": execute,
        "preflight_arguments": nested_preflight,
    }
    for key in (
        "logical_task_id",
        "campaign_root",
        "parameters",
        "resources",
        "task_id",
    ):
        if arguments.get(key) is not None:
            delegated_arguments[key] = arguments[key]
    return preflight(delegated_arguments), stage_info, None



def _project_facade_vasp_prepare(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    target: str | None,
    preflight,
    delegate,
    remote_executor,
) -> tuple[JsonDict, JsonDict, JsonDict | None]:
    """Resolve inputs, compile, stage with readback, then run submission preflight."""
    intent, failure = _read_preparation_intent(arguments, project_root=project_root, workdir=workdir, backend=backend)
    if failure is not None:
        return failure
    resource_plan, failure = _plan_preparation_resources(intent, target=target)
    if failure is not None:
        return failure
    if reused := _reuse_prepared_inputs(intent, resource_plan):
        return reused
    if staged := _prepare_existing_remote_potcar(
        intent, resource_plan, project_root=project_root, backend=backend, remote_executor=remote_executor,
    ):
        return staged
    potentials, failure = _plan_potential_inputs(intent, backend=backend)
    if failure is not None:
        return failure
    if staged := _prepare_remote_source_inputs(
        intent, potentials, resource_plan, project_root=project_root, backend=backend, remote_executor=remote_executor,
    ):
        return staged
    stage_info = _preparation_stages(intent, potentials, resource_plan)
    compile_result, failure = _compile_and_check_inputs(intent, potentials, stage_info, backend=backend, delegate=delegate)
    if failure is not None:
        return failure
    handoff = _project_facade_result_payload(compile_result or {}).get("submit_handoff")
    handoff = handoff if isinstance(handoff, dict) else {}
    if potentials.remote_potcar_generation:
        handoff = {}
    failure = _stage_prepared_remote_inputs(
        intent, potentials, stage_info, handoff, project_root=project_root, task_id=task_id,
        backend=backend, target=target, delegate=delegate, remote_executor=remote_executor,
    )
    if failure is not None:
        return failure
    return _preflight_prepared_inputs(
        intent, potentials, resource_plan, stage_info, handoff, project_root=project_root,
        task_id=task_id, backend=backend, target=target, preflight=preflight,
    )


def prepare_vasp_project(arguments, *, project_root, task_id, workdir, backend, prepare_inputs):
    """Bind measured preparation stages and model identity to the project result."""
    engine = "vasp"
    from chem_compute_vasp.model_identity import (
        bind_model_identity,
        normalize_model_identity_spec,
    )

    scientific_spec = arguments.get("scientific_spec")
    try:
        declared_model = normalize_model_identity_spec(scientific_spec)
    except ValueError as exc:
        return _project_facade_projection(
            action="prepare", project_root=project_root, task_id=task_id,
            engine=engine, workdir=workdir, backend=backend,
            delegated={"status": "blocked", "blockers": [str(exc)]},
            execute_requested=arguments.get("execute") is True, execution_allowed=False,
        )
    delegated, prepare_stages, prepare_error = prepare_inputs(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        target=optional_string(arguments.get("target")),
    )
    if prepare_error is not None:
        delegated = prepare_error
    local_generation = prepare_stages.get("local_generation")
    local_generation = local_generation if isinstance(local_generation, dict) else {}
    local_publication = local_generation.get("publication")
    local_publication = local_publication if isinstance(local_publication, dict) else {}
    local_files_written = bool(local_publication.get("written_files"))
    remote_staging = prepare_stages.get("remote_staging")
    remote_staging = remote_staging if isinstance(remote_staging, dict) else {}
    staging_execution = remote_staging.get("execution")
    staging_execution = staging_execution if isinstance(staging_execution, dict) else {}
    remote_staging_attempted = (
        staging_execution.get("status") in {"completed", "failed"}
        and staging_execution.get("failure_class") != "launch_error"
    )
    remote_potcar_generation = prepare_stages.get("remote_potcar_generation")
    remote_potcar_generation = (
        remote_potcar_generation if isinstance(remote_potcar_generation, dict) else {}
    )
    remote_execution_performed = (
        remote_staging_attempted or remote_potcar_generation.get("execution_performed") is True
    )
    operation_performed = local_files_written or remote_execution_performed
    files_written = bool(
        local_files_written
        or remote_staging.get("materialization_performed") is True
        or remote_staging.get("files_written") is True
        or remote_potcar_generation.get("files_written") is True
    )
    input_identity = prepare_stages.get("input_identity")
    input_identity = input_identity if isinstance(input_identity, dict) else {}
    preflight = prepare_stages.get("submission_preflight") or {}
    preparation_plan: JsonDict = {}
    if preflight.get("can_submit") and all(
        preflight.get(field) for field in ("script_sha256", "resource_plan_sha256", "input_sha256")
    ):
        preparation_plan = {
            field: preflight[field]
            for field in (
                "target", "workdir", "script_sha256", "resource_plan_sha256", "input_sha256",
                "resources", "launcher", "module", "executable",
            )
        }
        preparation_plan["lease_id"] = (preflight.get("authorization") or {}).get("lease_id")
        preparation_plan["lease_scope_sha256"] = preflight.get("lease_scope_sha256")
        for field in (
            "adsorption_scientific_policy", "xy_centering_policy", "xy_centering_reference",
            "xy_centering_anchor_indices",
        ):
            value = arguments.get(field, (arguments.get("preflight_arguments") or {}).get(field))
            if value is not None:
                preparation_plan[field] = value
        if preflight.get("adsorption_scientific_review"):
            preparation_plan["adsorption_scientific_review"] = preflight["adsorption_scientific_review"]
        if preflight.get("jobsub"):
            preparation_plan["jobsub"] = preflight["jobsub"]["profile"]
        if "authorized_nodes" in preflight:
            preparation_plan["authorized_nodes"] = preflight["authorized_nodes"]
        input_identity = {
            name: {field: identity[field] for field in ("sha256", "bytes") if field in identity}
            for name, identity in (preflight.get("input_identity") or {}).items()
        }
        preparation_plan["local_bundle_dir"] = prepare_stages.get("local_bundle_dir")
        preparation_plan["local_hashes"] = {
            name: input_identity[name]["sha256"]
            for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
            if name in input_identity
        }
    model_identity = None
    if (
        declared_model and arguments.get("execute") is True
        and not _project_facade_delegated_blocked(delegated)
    ):
        if backend == "local":
            bundle = Path(prepare_stages["local_bundle_dir"])
            for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
                path = bundle / name
                if path.is_file() and not path.is_symlink():
                    with path.open("rb") as source:
                        digest = hashlib.file_digest(source, "sha256").hexdigest()
                    input_identity[name] = {"sha256": digest, "bytes": path.stat().st_size}
        try:
            model_identity = bind_model_identity(scientific_spec, input_identity)
            if preparation_plan and model_identity:
                preparation_plan["model_sha256"] = model_identity["model_sha256"]
        except ValueError as exc:
            delegated = {"status": "blocked", "blockers": [str(exc)]}
    canonical_input_identity = {
        name: details["sha256"].lower()
        for name, details in sorted(input_identity.items())
        if isinstance(name, str)
        and isinstance(details, dict)
        and re.fullmatch(r"[a-fA-F0-9]{64}", str(details.get("sha256") or ""))
    }
    source_mode = (
        "preview"
        if arguments.get("execute") is not True
        else "real.remote"
        if remote_execution_performed
        else "real.local"
        if local_files_written
        else "mcp.handler"
    )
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
        extra={
            "prepare_stages": prepare_stages,
            "source_mode": source_mode,
            "execution_performed": operation_performed,
            "files_written": files_written,
            "side_effects_executed": operation_performed,
            "mutating_side_effects_executed": operation_performed,
            **({"input_identity": input_identity} if input_identity else {}),
            **({"preparation_plan": preparation_plan} if preparation_plan else {}),
            **({"adsorption_scientific_review": preflight["adsorption_scientific_review"]} if preflight.get("adsorption_scientific_review") else {}),
            **({"model_identity": model_identity} if model_identity else {}),
            **(
                {
                    "input_hash": hashlib.sha256(
                        json.dumps(
                            canonical_input_identity,
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode("utf-8")
                    ).hexdigest()
                }
                if prepare_stages.get("readback_verified") is True and canonical_input_identity
                else {}
            ),
        },
    )
