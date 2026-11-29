"""VASP project input preparation and staging through explicit engine and execution ports."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    local_vaspkit_pbe_library,
    remote_project_root_for_target,
)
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
from mcp_results import _daily_vasp_submission_receipt as _daily_vasp_submission_receipt
from servers.authorization import assert_no_reparse_path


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
    """Run optional local input preparation, staging, readback, then preflight."""

    remote_input_sources = dict(arguments.get("remote_input_sources") or {})
    nested_preflight = (
        dict(arguments.get("preflight_arguments"))
        if isinstance(arguments.get("preflight_arguments"), dict)
        else {}
    )
    input_bundle_arguments = (
        dict(arguments.get("input_bundle_arguments"))
        if isinstance(arguments.get("input_bundle_arguments"), dict)
        else {}
    )
    compile_fields = {
        "poscar_path",
        "poscar_content",
        "potcar_path",
        "potcar_root",
        "kpoints_strategy",
        "kpoints",
        "line_path",
        "incar_overrides",
        "parameter_reasons",
        "vasp_version",
        "potential_family",
        "potential_mapping",
        "prefer_vaspkit",
        "vaspkit_kspacing",
        "expected_kpoints",
        "vaspkit_incar_template",
        "selective_dynamics_policy",
    }
    if not input_bundle_arguments and (set(nested_preflight) & compile_fields) - {
        "potential_family",
        "potential_mapping",
    }:
        input_bundle_arguments = {
            key: nested_preflight[key] for key in compile_fields if key in nested_preflight
        }
    if input_bundle_arguments.get("selective_dynamics_policy") is not None:
        nested_preflight["selective_dynamics_policy"] = input_bundle_arguments[
            "selective_dynamics_policy"
        ]

    execute = arguments.get("execute") is True
    remote_workdir = optional_string(arguments.get("remote_workdir")) or optional_string(
        nested_preflight.get("remote_workdir")
    )
    if not remote_workdir and backend != "local":
        nested_workdir = optional_string(nested_preflight.get("workdir"))
        if nested_workdir and nested_workdir.startswith("/"):
            remote_workdir = nested_workdir
    daily_mode = (
        backend != "local"
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is not ExecutionMode.CONTROLLED
    )
    previous_plan = arguments.get("_project_preparation_plan") or {}
    local_bundle_value = (
        optional_string(arguments.get("local_bundle_dir"))
        or optional_string(input_bundle_arguments.get("workdir"))
        or optional_string(previous_plan.get("local_bundle_dir"))
    )
    local_bundle_path, local_bundle_error = _project_facade_resolve_local_path(
        local_bundle_value or str(workdir), project_root=project_root, field="local_bundle_dir"
    )
    if local_bundle_error is not None or local_bundle_path is None:
        return (
            {"status": "blocked", **(local_bundle_error or {})},
            {"execution_order": []},
            None,
        )

    neb_contents: dict[str, bytes] = {}
    neb_review: JsonDict | None = None
    if arguments.get("neb_path") is not None:
        from project_neb import neb_candidate_inputs

        try:
            neb_path, neb_review, input_bundle_arguments, neb_contents = neb_candidate_inputs(
                arguments,
                input_bundle_arguments,
                project_root=project_root,
                directory=local_bundle_path,
            )
            arguments = {**arguments, "neb_image_count": neb_path.intermediate_image_count}
        except (OSError, TypeError, ValueError) as exc:
            return (
                {"status": "blocked", "blockers": [str(exc) or "neb_candidate_invalid"]},
                {"execution_order": [], "neb_review": neb_review},
                None,
            )

    explicit_local_poscar = optional_string(
        input_bundle_arguments.get("poscar_path")
    ) or optional_string(nested_preflight.get("poscar_path"))
    inline_poscar = input_bundle_arguments.get("poscar_content")
    local_poscar_exists = (local_bundle_path / "POSCAR").is_file() and not (
        local_bundle_path / "POSCAR"
    ).is_symlink()
    if "POSCAR" in remote_input_sources and (
        explicit_local_poscar or local_poscar_exists or inline_poscar is not None
    ):
        return (
            {"status": "blocked", "blockers": ["vasp_poscar_source_conflict"]},
            {"execution_order": []},
            None,
        )
    generated_remote_conflicts = set(remote_input_sources) & {"INCAR", "KPOINTS"}
    if input_bundle_arguments and generated_remote_conflicts:
        return (
            {
                "status": "blocked",
                "blockers": ["vasp_generated_input_source_conflict"],
                "conflicting_inputs": sorted(generated_remote_conflicts),
            },
            {"execution_order": []},
            None,
        )

    candidate_source_path = None
    candidate_source_hash = None
    candidate_source = arguments.get("candidate_source")
    if candidate_source is not None:
        try:
            if remote_input_sources:
                raise ValueError("candidate_source_requires_local_poscar_bundle")
            source_bytes = _project_facade_candidate_source_bytes(candidate_source)
            if inline_poscar is not None:
                if not isinstance(inline_poscar, str):
                    raise ValueError("inline_poscar_content_invalid")
                if explicit_local_poscar:
                    raise ValueError("inline_poscar_source_conflict")
                candidate_poscar = inline_poscar
            else:
                if not explicit_local_poscar:
                    assert_no_reparse_path(project_root, local_bundle_path / "POSCAR")
                candidate_poscar_path, candidate_poscar_error = _project_facade_resolve_local_path(
                    explicit_local_poscar or str(local_bundle_path / "POSCAR"),
                    project_root=project_root,
                    field="poscar_path",
                    allow_external_source=True,
                )
                if candidate_poscar_error is not None:
                    raise ValueError(candidate_poscar_error["blockers"][0])
                if candidate_poscar_path is None or not candidate_poscar_path.is_file():
                    raise ValueError("candidate_source_requires_local_poscar_bundle")
                assert_no_reparse_path(project_root, candidate_poscar_path)
                candidate_poscar = candidate_poscar_path.read_text(encoding="utf-8")
                if explicit_local_poscar:
                    input_bundle_arguments["poscar_path"] = str(candidate_poscar_path)
            normalized_poscar = candidate_poscar.replace("\r\n", "\n").replace("\r", "\n")
            if not normalized_poscar.endswith("\n"):
                normalized_poscar += "\n"
            if (
                hashlib.sha256(normalized_poscar.encode("utf-8")).hexdigest()
                != candidate_source["poscar_sha256"]
            ):
                raise ValueError("candidate_source_poscar_hash_mismatch")
            candidate_source_path = local_bundle_path / "candidate-source.json"
            assert_no_reparse_path(project_root, candidate_source_path)
            if candidate_source_path.is_symlink():
                raise ValueError("candidate_source_sidecar_conflict")
            if candidate_source_path.exists() and (
                not candidate_source_path.is_file()
                or candidate_source_path.read_bytes() != source_bytes
            ):
                raise ValueError("candidate_source_sidecar_conflict")
            candidate_source_hash = hashlib.sha256(source_bytes).hexdigest()
        except (OSError, TypeError, ValueError) as exc:
            return (
                {"status": "blocked", "blockers": [str(exc) or "candidate_source_invalid"]},
                {"execution_order": []},
                None,
            )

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
            return (
                planned,
                {"execution_order": ["resource_preflight"], "resource_plan": resource_plan},
                None,
            )
        if planned.get("resources"):
            arguments = {**arguments, "resources": planned["resources"]}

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
        if set(previous_plan["local_hashes"]) == set(local_names):
            for name in local_names:
                path = local_bundle_path / name
                if path.is_file() and not path.is_symlink():
                    with path.open("rb") as source:
                        local_hashes[name] = hashlib.file_digest(source, "sha256").hexdigest()
        if local_hashes == previous_plan["local_hashes"]:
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

    explicit_local_potcar = optional_string(
        input_bundle_arguments.get("potcar_path")
    ) or optional_string(nested_preflight.get("potcar_path"))
    local_potcar = (
        Path(explicit_local_potcar) if explicit_local_potcar else local_bundle_path / "POTCAR"
    )
    local_poscar_source = bool(
        explicit_local_poscar or inline_poscar is not None or local_poscar_exists
    )
    local_pbe_library = local_vaspkit_pbe_library()
    requested_potential_family = next(
        (
            optional_string(source.get("potential_family"))
            for source in (input_bundle_arguments, nested_preflight, arguments)
            if optional_string(source.get("potential_family"))
        ),
        None,
    )
    normalized_potential_family = (requested_potential_family or "PBE").upper().replace("-", "_")
    if normalized_potential_family.startswith("PAW_"):
        normalized_potential_family = normalized_potential_family.removeprefix("PAW_")
    potcar_needed = (
        "POTCAR" not in remote_input_sources
        and not explicit_local_potcar
        and not local_potcar.exists()
        and not local_potcar.is_symlink()
        and not optional_string(input_bundle_arguments.get("potcar_root"))
    )
    local_potcar_generation = local_poscar_source and potcar_needed
    if local_potcar_generation and (
        normalized_potential_family != "PBE"
        or not local_pbe_library.get("available")
        or (not requested_potential_family and not local_pbe_library.get("selected"))
    ):
        return (
            {
                "status": "blocked",
                "blockers": [
                    "vaspkit_local_potential_family_unsupported"
                    if normalized_potential_family != "PBE"
                    else "vaspkit_local_pbe_library_unavailable"
                ],
            },
            {"poscar_source": "local", "potcar_execution_location": "local_process"},
            None,
        )
    remote_potcar_generation = backend != "local" and not local_poscar_source and potcar_needed
    if remote_potcar_generation and execute and not remote_workdir:
        return (
            {"status": "blocked", "blockers": ["remote_workdir_required"]},
            {"execution_order": ["local_input_generation", "remote_potcar_generation"]},
            None,
        )
    if (
        remote_potcar_generation
        and execute
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is ExecutionMode.CONTROLLED
    ):
        return (
            {
                "status": "blocked",
                "blockers": ["controlled_remote_potcar_bundle_binding_unsupported"],
            },
            {"execution_order": ["local_input_generation", "remote_potcar_generation"]},
            None,
        )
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

    stage_info: JsonDict = {
        **({"resource_plan": resource_plan} if resource_plan else {}),
        "execution_order": [
            "local_input_generation",
            *(["local_potcar_generation"] if local_potcar_generation else []),
            "local_input_check" if not remote_potcar_generation else "remote_input_check_deferred",
            "remote_input_staging",
            "remote_readback_verification",
            *(["remote_potcar_generation"] if remote_potcar_generation else []),
            "submission_preflight",
        ],
        "local_bundle_dir": str(local_bundle_path),
        **({"neb_review": neb_review} if neb_review is not None else {}),
        **(
            {
                "candidate_source": {
                    "sha256": candidate_source_hash,
                    "source_record": candidate_source,
                    "recorded_in_task": True,
                }
            }
            if candidate_source_path is not None
            else {}
        ),
        **(
            {
                "remote_potcar_source": "vaspkit_default",
                "local_potcar_materialized": False,
            }
            if remote_potcar_generation
            else {}
        ),
        **(
            {
                "local_potcar_source": "configured_pbe_library",
                "local_potcar_materialized": False,
                "local_potcar_library": {
                    key: value
                    for key, value in local_pbe_library.items()
                    if key in {"config_path", "path", "available", "selected"}
                },
            }
            if local_potcar_generation
            else {}
        ),
    }
    compile_result: JsonDict | None = None
    if input_bundle_arguments or local_potcar_generation:
        compile_arguments = dict(input_bundle_arguments)
        compile_arguments["workdir"] = str(local_bundle_path)
        compile_arguments.setdefault(
            "task_family", optional_string(arguments.get("task_family")) or "default"
        )
        if remote_potcar_generation:
            compile_arguments["defer_potcar"] = True
        if backend == "local":
            compile_arguments.setdefault("prefer_vaspkit", True)
        if local_potcar_generation:
            compile_arguments["prefer_vaspkit"] = True
            compile_arguments["potential_family"] = requested_potential_family or "PBE"
            if explicit_local_poscar:
                compile_arguments.setdefault("poscar_path", explicit_local_poscar)
        for key in ("potential_family", "potential_mapping"):
            if nested_preflight.get(key) is not None:
                compile_arguments.setdefault(key, nested_preflight[key])
        compile_arguments["write"] = execute
        compile_result = delegate(
            server="vasp",
            tool="vasp_input_bundle_compile",
            arguments=compile_arguments,
        )
        local_generation = _project_facade_result_payload(compile_result)
        generated_files = local_generation.get("files")
        if isinstance(generated_files, dict):
            local_generation = dict(local_generation)
            local_generation["files"] = {
                name: {key: value for key, value in details.items() if key != "content"}
                if isinstance(details, dict)
                else details
                for name, details in generated_files.items()
            }
        stage_info["local_generation"] = local_generation
        if _project_facade_delegated_blocked(compile_result):
            return compile_result, stage_info, None
    if neb_contents and execute:
        from project_neb import write_neb_candidate_inputs

        try:
            write_neb_candidate_inputs(local_bundle_path, neb_contents)
        except (OSError, TypeError, ValueError) as exc:
            return (
                {"status": "blocked", "blockers": [str(exc) or "neb_candidate_write_failed"]},
                stage_info,
                None,
            )
    generated_preview_without_files = (
        not execute
        and compile_result is not None
        and _project_facade_result_payload(compile_result).get("status") in {"preview", "planned"}
        and not all(
            (local_bundle_path / name).is_file() and not (local_bundle_path / name).is_symlink()
            for name in (
                ("INCAR", "KPOINTS", "POSCAR")
                if remote_potcar_generation
                else ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
            )
        )
    )
    local_check = (
        {
            "call_status": "ok",
            "result": {
                "status": "deferred",
                "required_files": ["INCAR", "KPOINTS", "POSCAR"],
                "deferred_files": ["POTCAR"],
                "message": "POTCAR 将在远端由 VASPKIT 生成, 完整输入检查在远端完成。",
            },
        }
        if remote_potcar_generation
        else {
            "call_status": "ok",
            "result": {
                "status": "planned",
                "message": "输入尚未写入本地目录; 预览不执行本地文件检查。",
            },
        }
        if generated_preview_without_files
        else delegate(
            server="vasp",
            tool="vasp_validate_input_set",
            arguments={
                "backend": "local",
                "workdir": str(local_bundle_path),
                **(
                    {"selective_dynamics_policy": nested_preflight["selective_dynamics_policy"]}
                    if nested_preflight.get("selective_dynamics_policy") is not None
                    else {}
                ),
            },
        )
    )
    stage_info["local_check"] = _project_facade_result_payload(local_check)
    if _project_facade_delegated_blocked(local_check):
        return local_check, stage_info, None
    if execute and local_poscar_source and not remote_potcar_generation:
        from servers.vasp import vasp_potcar_verify_order

        verification = vasp_potcar_verify_order(
            {
                "poscar_path": str(local_bundle_path / "POSCAR"),
                "potcar_path": str(local_bundle_path / "POTCAR"),
                "potential_family": requested_potential_family,
                "potential_mapping": input_bundle_arguments.get(
                    "potential_mapping", nested_preflight.get("potential_mapping")
                ),
                "require_complete": local_potcar_generation,
            }
        )
        if verification["status"] != "ok":
            return (
                {"status": "blocked", "blockers": verification["problems"]},
                stage_info,
                None,
            )
        stage_info["local_potcar_materialized"] = local_potcar_generation
        stage_info["local_potcar_identity"] = {
            "sha256": verification["potcar_sha256"].removeprefix("sha256:"),
            "bytes": verification["potcar_byte_size"],
            "potential_family": verification["potential_family"],
            "potential_mapping": verification["potential_mapping"],
            "execution_location": "local_process",
            "source": "local_vaspkit_104" if local_potcar_generation else "local_input",
            "content_redacted": True,
        }

    handoff = _project_facade_result_payload(compile_result or {}).get("submit_handoff")
    handoff = handoff if isinstance(handoff, dict) else {}
    if remote_potcar_generation:
        handoff = {}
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


def _project_facade_candidate_source_bytes(value: object) -> bytes:
    required = {
        "schema_version",
        "candidate_id",
        "candidate_rank",
        "engineering_score",
        "score_unit",
        "structure_sha256",
        "manifest_sha256",
        "screening_receipt_sha256",
        "screening_output_ref",
        "candidate_preview_sha256",
        "poscar_sha256",
    }
    if not isinstance(value, dict) or set(value) != required:
        raise ValueError("candidate_source_invalid")
    if value.get("schema_version") != "chem.compute.vasp.candidate-source.v1":
        raise ValueError("candidate_source_invalid")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", str(value.get("candidate_id") or "")):
        raise ValueError("candidate_source_invalid")
    if type(value.get("candidate_rank")) is not int or value["candidate_rank"] < 1:
        raise ValueError("candidate_source_invalid")
    score = value.get("engineering_score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError("candidate_source_invalid")
    if value.get("score_unit") != "eV":
        raise ValueError("candidate_source_invalid")
    for key in (
        "structure_sha256",
        "manifest_sha256",
        "screening_receipt_sha256",
        "candidate_preview_sha256",
        "poscar_sha256",
    ):
        if not isinstance(value.get(key), str) or not re.fullmatch(r"[a-f0-9]{64}", value[key]):
            raise ValueError("candidate_source_invalid")
    output_ref = value.get("screening_output_ref")
    if (
        not isinstance(output_ref, dict)
        or output_ref.get("sha256") != value["screening_receipt_sha256"]
        or not isinstance(output_ref.get("ref_id"), str)
    ):
        raise ValueError("candidate_source_invalid")
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


VASP_INPUT_BUNDLE_FILES = ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
