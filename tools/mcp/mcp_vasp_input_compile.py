"""Compile and validate local VASP inputs using the existing engine tools and potential library."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_compute_vasp.vaspkit_runtime import (
    local_vaspkit_pbe_library,
)
from chem_mcp_shared import (
    JsonDict,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload


@dataclass(frozen=True)
class VaspPotentialPlan:
    local_poscar_source: bool
    local_pbe_library: JsonDict
    requested_potential_family: str | None
    local_potcar_generation: bool
    remote_potcar_generation: bool


def _plan_potential_inputs(intent, *, backend):
    arguments = intent.arguments
    remote_input_sources = intent.remote_input_sources
    nested_preflight = intent.nested_preflight
    input_bundle_arguments = intent.input_bundle_arguments
    execute = intent.execute
    remote_workdir = intent.remote_workdir
    local_bundle_path = intent.local_bundle_path
    explicit_local_poscar = intent.explicit_local_poscar
    inline_poscar = intent.inline_poscar
    local_poscar_exists = intent.local_poscar_exists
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
    frozen_remote_bundle = (
        backend != "local"
        and not input_bundle_arguments
        and not explicit_local_poscar
        and inline_poscar is None
        and all((local_bundle_path / name).is_file() and not (local_bundle_path / name).is_symlink()
                for name in ("INCAR", "POSCAR", "KPOINTS"))
    )
    local_potcar_generation = local_poscar_source and potcar_needed and not frozen_remote_bundle
    if local_potcar_generation and (
        normalized_potential_family != "PBE"
        or not local_pbe_library.get("available")
        or (not requested_potential_family and not local_pbe_library.get("selected"))
    ):
        return None, (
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
    remote_potcar_generation = backend != "local" and (not local_poscar_source or frozen_remote_bundle) and potcar_needed
    if remote_potcar_generation and execute and not remote_workdir:
        return None, (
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
        return None, (
            {
                "status": "blocked",
                "blockers": ["controlled_remote_potcar_bundle_binding_unsupported"],
            },
            {"execution_order": ["local_input_generation", "remote_potcar_generation"]},
            None,
        )
    return VaspPotentialPlan(
        local_poscar_source=local_poscar_source,
        local_pbe_library=local_pbe_library,
        requested_potential_family=requested_potential_family,
        local_potcar_generation=local_potcar_generation,
        remote_potcar_generation=remote_potcar_generation,
    ), None


def _preparation_stages(intent, potentials, resource_plan):
    local_bundle_path = intent.local_bundle_path
    neb_review = intent.neb_review
    candidate_source_path = intent.candidate_source_path
    candidate_source_hash = intent.candidate_source_hash
    candidate_source = intent.candidate_source
    local_pbe_library = potentials.local_pbe_library
    local_potcar_generation = potentials.local_potcar_generation
    remote_potcar_generation = potentials.remote_potcar_generation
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
    return stage_info


def _compile_and_check_inputs(intent, potentials, stage_info, *, backend, delegate):
    arguments = intent.arguments
    nested_preflight = intent.nested_preflight
    input_bundle_arguments = intent.input_bundle_arguments
    execute = intent.execute
    local_bundle_path = intent.local_bundle_path
    neb_contents = intent.neb_contents
    explicit_local_poscar = intent.explicit_local_poscar
    local_poscar_source = potentials.local_poscar_source
    requested_potential_family = potentials.requested_potential_family
    local_potcar_generation = potentials.local_potcar_generation
    remote_potcar_generation = potentials.remote_potcar_generation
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
            return None, (compile_result, stage_info, None)
    if neb_contents and execute:
        from project_neb import write_neb_candidate_inputs

        try:
            write_neb_candidate_inputs(local_bundle_path, neb_contents)
        except (OSError, TypeError, ValueError) as exc:
            return None, (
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
        return None, (local_check, stage_info, None)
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
            return None, (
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
    return compile_result, None
