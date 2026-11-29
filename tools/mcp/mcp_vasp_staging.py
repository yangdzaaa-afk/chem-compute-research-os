"""Stage VASP inputs, materialize remote potentials and verify exact readback identities."""
from __future__ import annotations

import hashlib
import re

from chem_mcp_shared import REMOTE_PROJECT_ROOT, JsonDict, remote_project_root_for_target
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import (
    _project_facade_resolve_local_path as _project_facade_resolve_local_path,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_vasp_input_intent import VASP_INPUT_BUNDLE_FILES


def _prepare_existing_remote_potcar(intent, resource_plan, *, project_root, backend, remote_executor):
    arguments = intent.arguments
    remote_input_sources = intent.remote_input_sources
    nested_preflight = intent.nested_preflight
    candidate_source_path = intent.candidate_source_path
    if backend != "local" and "POTCAR" in remote_input_sources:
        from project_vasp import stage_remote_inputs
        from servers.vasp_daily import daily_vasp_submit

        staged = stage_remote_inputs(
            {
                **arguments,
                "project_root": str(project_root),
                **(
                    {"candidate_source_path": str(candidate_source_path)}
                    if candidate_source_path is not None
                    else {}
                ),
            },
            remote_executor,
        )
        info = {
            **({"resource_plan": resource_plan} if resource_plan else {}),
            "remote_staging": staged,
            "readback_verified": staged.get("readback_verified", False),
            "input_identity": staged.get("input_identity", {}),
            "remote_potcar_source": (
                "existing_remote_input" if "POTCAR" in remote_input_sources else "local_input"
            ),
        }
        if arguments.get("execute") is not True or not staged.get("readback_verified"):
            return staged, info, None
        preflight = {
            **nested_preflight,
            **arguments,
            "workdir": arguments["remote_workdir"],
            "dry_run": True,
        }
        checked = (
            daily_vasp_submit(preflight, expected_plan=resource_plan)
            if resource_plan.get("script_sha256")
            else daily_vasp_submit(preflight)
        )
        info["submission_preflight"] = checked
        return checked, info, None
    return None


def _prepare_remote_source_inputs(intent, potentials, resource_plan, *, project_root, backend, remote_executor):
    arguments = intent.arguments
    remote_input_sources = intent.remote_input_sources
    nested_preflight = intent.nested_preflight
    remote_workdir = intent.remote_workdir
    candidate_source_path = intent.candidate_source_path
    remote_potcar_generation = potentials.remote_potcar_generation
    if backend != "local" and remote_input_sources and not remote_potcar_generation:
        from project_vasp import stage_remote_inputs
        from servers.vasp_daily import daily_vasp_submit

        staged = stage_remote_inputs(
            {
                **arguments,
                "project_root": str(project_root),
                **(
                    {"candidate_source_path": str(candidate_source_path)}
                    if candidate_source_path is not None
                    else {}
                ),
            },
            remote_executor,
        )
        info = {
            **({"resource_plan": resource_plan} if resource_plan else {}),
            "remote_staging": staged,
            "readback_verified": staged.get("readback_verified", False),
            "input_identity": staged.get("input_identity", {}),
        }
        if arguments.get("execute") is not True or not staged.get("readback_verified"):
            return staged, info, None
        preflight = {**nested_preflight, **arguments, "workdir": remote_workdir, "dry_run": True}
        checked = (
            daily_vasp_submit(preflight, expected_plan=resource_plan)
            if resource_plan.get("script_sha256")
            else daily_vasp_submit(preflight)
        )
        info["submission_preflight"] = checked
        return checked, info, None
    return None


def _stage_remote_potcar(intent, potentials, stage_info, *, project_root, target, delegate, remote_executor):
    arguments = intent.arguments
    nested_preflight = intent.nested_preflight
    input_bundle_arguments = intent.input_bundle_arguments
    remote_workdir = intent.remote_workdir
    local_bundle_path = intent.local_bundle_path
    neb_contents = intent.neb_contents
    candidate_source_path = intent.candidate_source_path
    from project_vasp import stage_remote_inputs

    staged = stage_remote_inputs(
        {
            **arguments,
            "project_root": str(project_root),
            "local_bundle_dir": str(local_bundle_path),
            "remote_workdir": remote_workdir,
            "generate_remote_potcar": True,
            **(
                {"candidate_source_path": str(candidate_source_path)}
                if candidate_source_path is not None
                else {}
            ),
        },
        remote_executor,
    )
    stage_info["remote_staging"] = staged
    if not staged.get("readback_verified"):
        return (
            {
                "status": "blocked",
                "blockers": list(
                    staged.get("blockers") or ["remote_input_staging_not_verified"]
                ),
                "remote_staging": staged,
            },
            stage_info,
            None,
        )
    potcar_arguments: JsonDict = {
        "backend": "remote",
        "target": target,
        "workdir": remote_workdir,
        "remote_root": optional_string(arguments.get("remote_root"))
        or remote_project_root_for_target(target, fallback_root=REMOTE_PROJECT_ROOT)[0],
        "profile": "vaspkit_default",
        "write": True,
        "project_lease_path": arguments.get("project_lease_path"),
        "lease_id": arguments.get("lease_id"),
        "project_operation": "prepare",
        "timeout_seconds": int(arguments.get("timeout_seconds") or 600),
    }
    for source in (input_bundle_arguments, nested_preflight, arguments):
        for key in ("potential_family", "potential_mapping"):
            if source.get(key) is not None:
                potcar_arguments.setdefault(key, source[key])
    generated = delegate(
        server="vasp",
        tool="generate_potcar_default",
        arguments=potcar_arguments,
    )
    generated_payload = _project_facade_result_payload(generated)
    stage_info["remote_potcar_generation"] = generated_payload
    if (
        _project_facade_delegated_blocked(generated)
        or generated_payload.get("status") != "written"
    ):
        return generated, stage_info, None
    staged_identity = staged.get("input_identity")
    staged_identity = staged_identity if isinstance(staged_identity, dict) else {}
    output = generated_payload.get("output")
    output = output if isinstance(output, dict) else {}
    verification = generated_payload.get("verification")
    verification = verification if isinstance(verification, dict) else {}
    potcar_digest = str(output.get("sha256") or "")
    if potcar_digest.startswith("sha256:"):
        potcar_digest = potcar_digest.removeprefix("sha256:")
    verified_potcar_digest = str(verification.get("potcar_sha256") or "")
    if verified_potcar_digest.startswith("sha256:"):
        verified_potcar_digest = verified_potcar_digest.removeprefix("sha256:")
    potcar_size = output.get("byte_size")
    safe_input_identity = {
        name: {
            "sha256": str(details.get("sha256") or ""),
            "source": "remote_stage",
            **(
                {"bytes": details["bytes"]} if type(details.get("bytes")) is int else {}
            ),
        }
        for name, details in staged_identity.items()
        if (name in {"INCAR", "POSCAR", "KPOINTS"} or name in neb_contents)
        and isinstance(details, dict)
        and re.fullmatch(r"[a-fA-F0-9]{64}", str(details.get("sha256") or ""))
    }
    if (
        isinstance(potcar_size, int)
        and not isinstance(potcar_size, bool)
        and potcar_size > 0
        and re.fullmatch(r"[a-fA-F0-9]{64}", potcar_digest)
        and potcar_digest.lower() == verified_potcar_digest.lower()
    ):
        safe_input_identity["POTCAR"] = {
            "sha256": potcar_digest.lower(),
            "bytes": potcar_size,
            "source": "remote_vaspkit_default",
            "content_redacted": True,
        }
    stage_info["input_identity"] = safe_input_identity
    stage_info["readback_verified"] = bool(
        staged.get("readback_verified")
        and {"INCAR", "POSCAR", "KPOINTS"} <= set(safe_input_identity)
        and "POTCAR" in safe_input_identity
        and (
            not neb_contents
            or all(
                safe_input_identity.get(name, {}).get("sha256")
                == hashlib.sha256(data).hexdigest()
                for name, data in neb_contents.items()
            )
        )
        and verification.get("status") == "ok"
    )
    if not stage_info["readback_verified"]:
        return (
            {
                "status": "blocked",
                "blockers": ["remote_potcar_verification_not_confirmed"],
                "remote_potcar_generation": generated_payload,
            },
            stage_info,
            None,
        )
    return None


def _materialize_prepared_inputs(intent, stage_info, handoff, *, project_root, task_id, backend, target, delegate):
    arguments = intent.arguments
    remote_workdir = intent.remote_workdir
    local_bundle_path = intent.local_bundle_path
    candidate_source = intent.candidate_source
    materialize_arguments = (
        dict(arguments.get("materialize_arguments"))
        if isinstance(arguments.get("materialize_arguments"), dict)
        else {}
    )
    manifest_value = optional_string(
        arguments.get("materialization_manifest_path")
    ) or optional_string(arguments.get("manifest_path"))
    if not manifest_value or manifest_value.startswith("/"):
        manifest_value = str(
            project_root / ".chem-compute" / "manifests" / f"{task_id}.json"
        )
    manifest_path, manifest_error = _project_facade_resolve_local_path(
        manifest_value, project_root=project_root, field="manifest_path"
    )
    if manifest_error is not None or manifest_path is None:
        return (
            manifest_error
            or {
                "status": "blocked",
                "blockers": ["manifest_path_invalid"],
            },
            stage_info,
            None,
        )
    materialize_arguments.update(
        {
            "backend": backend,
            "target": target,
            "local_bundle_dir": str(local_bundle_path),
            "remote_workdir": remote_workdir,
            "manifest_path": str(manifest_path),
            "record_manifest": False,
            "project_root": str(project_root),
            **(
                {"remote_root": optional_string(arguments.get("remote_root"))}
                if optional_string(arguments.get("remote_root"))
                else {}
            ),
        }
    )
    for key in (
        "project_lease_path",
        "lease_id",
        "resources",
        "timeout_seconds",
    ):
        if arguments.get(key) is not None:
            materialize_arguments[key] = arguments[key]
    for key in (
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "input_bundle_gate_status",
    ):
        if handoff.get(key) is not None:
            materialize_arguments.setdefault(key, handoff[key])
    materialize_result = delegate(
        server="vasp",
        tool="vasp_materialize_input_bundle",
        arguments=materialize_arguments,
    )
    materialize_payload = _project_facade_result_payload(materialize_result)
    stage_info["remote_staging"] = {
        **materialize_payload,
        "status": "prepared"
        if materialize_payload.get("readback_verified")
        else "blocked",
        "execution": {
            "status": "completed"
            if materialize_payload.get("materialization_performed")
            else "skipped"
        },
    }
    stage_info["readback_verified"] = bool(materialize_payload.get("readback_verified"))
    if (
        _project_facade_delegated_blocked(materialize_result)
        or not stage_info["readback_verified"]
    ):
        return materialize_result, stage_info, None
    stage_info["input_identity"] = {
        row["name"]: {"sha256": row["sha256"], "bytes": row["byte_size"]}
        for row in materialize_payload.get("files", [])
        if isinstance(row, dict)
        and row.get("name") in VASP_INPUT_BUNDLE_FILES
        and isinstance(row.get("sha256"), str)
        and type(row.get("byte_size")) is int
    }
    if candidate_source is not None and (
        stage_info["input_identity"].get("POSCAR", {}).get("sha256")
        != file_sha256(local_bundle_path / "POSCAR")
    ):
        stage_info["readback_verified"] = False
        return (
            {"status": "blocked", "blockers": ["candidate_poscar_readback_mismatch"]},
            stage_info,
            None,
        )
    return None


def _stage_prepared_remote_inputs(intent, potentials, stage_info, handoff, *, project_root, task_id, backend, target, delegate, remote_executor):
    arguments = intent.arguments
    nested_preflight = intent.nested_preflight
    input_bundle_arguments = intent.input_bundle_arguments
    execute = intent.execute
    remote_workdir = intent.remote_workdir
    local_bundle_path = intent.local_bundle_path
    neb_contents = intent.neb_contents
    remote_potcar_generation = potentials.remote_potcar_generation
    if backend != "local":
        if not remote_workdir:
            return (
                (
                    {
                        "status": "blocked",
                        "blockers": ["remote_workdir_required"],
                        "message": "远端准备需要明确提供远端任务目录。",
                    },
                    stage_info,
                    None,
                )
                if execute
                else (
                    {"status": "planned", "blockers": []},
                    {**stage_info, "remote_staging": {"status": "planned"}},
                    None,
                )
            )
        stage_info["remote_workdir"] = remote_workdir
        if execute:
            lease_block = _project_facade_remote_lease_block(
                arguments,
                project_root=project_root,
                engine="vasp",
                operation="prepare",
                remote_paths=[remote_workdir],
            )
            if lease_block is not None:
                return lease_block, stage_info, None
            if remote_potcar_generation:
                failure = _stage_remote_potcar(
                    intent, potentials, stage_info, project_root=project_root, target=target,
                    delegate=delegate, remote_executor=remote_executor,
                )
                if failure is not None:
                    return failure
            elif neb_contents:
                from project_neb import neb_input_identity_matches
                from project_vasp import stage_remote_inputs

                staged = stage_remote_inputs(
                    {
                        **arguments,
                        "project_root": str(project_root),
                        "local_bundle_dir": str(local_bundle_path),
                        "remote_workdir": remote_workdir,
                    },
                    remote_executor,
                )
                stage_info["remote_staging"] = staged
                identity = staged.get("input_identity") or {}
                stage_info["input_identity"] = identity
                stage_info["readback_verified"] = bool(
                    staged.get("readback_verified")
                    and neb_input_identity_matches(identity, neb_contents)
                )
                if not stage_info["readback_verified"]:
                    return staged, stage_info, None
            else:
                failure = _materialize_prepared_inputs(
                    intent, stage_info, handoff, project_root=project_root, task_id=task_id,
                    backend=backend, target=target, delegate=delegate,
                )
                if failure is not None:
                    return failure
        else:
            stage_info["remote_staging"] = {"status": "planned"}
            stage_info["readback_verified"] = False
            if remote_potcar_generation and remote_workdir:
                potcar_arguments = {
                    "backend": "remote",
                    "target": target,
                    "workdir": remote_workdir,
                    "remote_root": optional_string(arguments.get("remote_root"))
                    or remote_project_root_for_target(target, fallback_root=REMOTE_PROJECT_ROOT)[0],
                    "profile": "vaspkit_default",
                    "write": False,
                    "timeout_seconds": int(arguments.get("timeout_seconds") or 600),
                }
                for source in (input_bundle_arguments, nested_preflight, arguments):
                    for key in ("potential_family", "potential_mapping"):
                        if source.get(key) is not None:
                            potcar_arguments.setdefault(key, source[key])
                preview = delegate(
                    server="vasp",
                    tool="generate_potcar_default",
                    arguments=potcar_arguments,
                )
                stage_info["remote_potcar_generation"] = _project_facade_result_payload(preview)
                if _project_facade_delegated_blocked(preview):
                    return preview, stage_info, None
    return None
