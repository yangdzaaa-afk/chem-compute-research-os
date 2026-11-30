"""Existing local and remote potential assembly and safe readback."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePosixPath

from chem_compute_vasp.daily_inputs import (
    parse_potcar_metadata_bytes as parse_potcar_metadata_bytes,
)
from chem_compute_vasp.vaspkit_runtime import (
    local_vaspkit_pbe_library,
)
from chem_mcp_shared import (
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    normalize_remote_target,
    optional_string,
    quote_linux,
    remote_project_root_for_target,
    run_remote_process,
)


def _assemble_local_potcar(
    *,
    symbols: list[str],
    potcar_root: Path,
    potential_family: str | None,
    potential_mapping: object,
) -> tuple[bytes | None, JsonDict]:
    from servers.vasp_input_checks import normalize_potential_family, normalize_potential_mapping

    if not symbols:
        return None, {"blockers": ["poscar_species_order_unavailable"]}
    declared_mapping = normalize_potential_mapping(potential_mapping)
    if potential_mapping is not None and declared_mapping is None:
        return None, {"blockers": ["potential_mapping_invalid"]}
    if declared_mapping is not None and set(declared_mapping) != set(symbols):
        return None, {"blockers": ["potential_mapping_species_mismatch"]}
    mapping = declared_mapping or {symbol: symbol for symbol in symbols}
    if any(value in {".", ".."} or "/" in value or "\\" in value for value in mapping.values()):
        return None, {"blockers": ["potential_mapping_path_invalid"]}
    entries = [
        (symbol, mapping[symbol], potcar_root / mapping[symbol] / "POTCAR") for symbol in symbols
    ]
    missing = [name for _, name, path in entries if not path.is_file()]
    if missing:
        return None, {
            "missing_entries": missing,
            "blockers": ["potential_component_missing"],
        }
    components = []
    component_bytes = []
    blockers = []
    for symbol, potential_name, path in entries:
        raw = path.read_bytes()
        metadata = parse_potcar_metadata_bytes(raw)
        if metadata["symbols"] != [symbol]:
            blockers.append("potential_component_symbol_mismatch")
        if metadata["dataset_end_count"] != 1:
            blockers.append("potential_component_incomplete")
        component_family = optional_string(metadata.get("potential_family"))
        if not potential_family:
            blockers.append("potential_family_required")
        elif not component_family:
            blockers.append("potential_family_unverified")
        elif normalize_potential_family(component_family) != normalize_potential_family(
            potential_family
        ):
            blockers.append("potential_family_mismatch")
        component_mapping = metadata.get("potential_mapping") or []
        if not component_mapping:
            blockers.append("potential_mapping_unverified")
        elif component_mapping[0].get("potential") != potential_name:
            blockers.append("potential_mapping_mismatch")
        components.append(
            {
                "element": symbol,
                "potential": potential_name,
                "byte_size": len(raw),
                "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "family": component_family,
                "content_redacted": True,
                "source_ref": f"<potcar_root>/{potential_name}/POTCAR",
            }
        )
        component_bytes.append(raw)
    summary = {
        "potential_family": potential_family,
        "species_order": symbols,
        "potential_mapping": [
            {"element": symbol, "potential": mapping[symbol]} for symbol in symbols
        ],
        "components": components,
        "content_redacted": True,
        "content_preview": None,
    }
    if blockers:
        return None, {**summary, "blockers": sorted(set(blockers))}
    combined = b"".join(component_bytes)
    return combined, {
        "schema": "chem.vasp.potcar-assembly.v1",
        **summary,
        "combined": {
            "byte_size": len(combined),
            "sha256": "sha256:" + hashlib.sha256(combined).hexdigest(),
            "content_redacted": True,
        },
    }


def generate_potcar_default(arguments: JsonDict) -> JsonDict:
    from servers.vasp_input_checks import normalize_potential_family, vasp_potcar_verify_order
    from servers.vasp_input_compiler import _publish_vasp_compiled_inputs
    from servers.vasp_submission_nodes import poscar_symbols
    from servers.vasp_submit_authorization import validate_vasp_mutation_authorization
    from servers.vasp_values import is_remote_backend

    backend = str(arguments.get("backend") or "local").lower()
    if is_remote_backend(backend):
        return generate_remote_potcar_default(arguments)
    workdir = Path(str(arguments["workdir"])).resolve()
    potcar_root_value = optional_string(arguments.get("potcar_root"))
    potential_family = optional_string(arguments.get("potential_family"))
    if not potcar_root_value:
        library = local_vaspkit_pbe_library()
        normalized_family = normalize_potential_family(potential_family)
        if library["available"] and (
            normalized_family == "PBE" or (normalized_family is None and library["selected"])
        ):
            potcar_root_value = library["path"]
            potential_family = potential_family or "PBE"
    if not potcar_root_value:
        return {
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "blockers": ["potcar_root_required"],
            "files_written": False,
            "can_promote_to_success": False,
        }
    symbols = poscar_symbols(workdir / "POSCAR")
    combined, manifest = _assemble_local_potcar(
        symbols=symbols,
        potcar_root=Path(potcar_root_value).expanduser().resolve(),
        potential_family=potential_family,
        potential_mapping=arguments.get("potential_mapping"),
    )
    if combined is None:
        return {
            **manifest,
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "symbols": symbols,
            "files_written": False,
            "can_promote_to_success": False,
        }
    mapping = {item["element"]: item["potential"] for item in manifest["potential_mapping"]}
    output_path = workdir / "POTCAR"
    authorization = (
        validate_vasp_mutation_authorization(
            arguments,
            action="generate_potcar_default",
            expected_artifacts=["POTCAR"],
        )
        if arguments.get("write")
        else {"status": "not_required"}
    )
    if arguments.get("write") and authorization["status"] != "authorized":
        return {
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "symbols": symbols,
            "output_path": str(output_path),
            "authorization": authorization,
            "blockers": ["authorization_ticket_required"],
            "side_effect_level": "P2_local_file_write",
            "files_written": False,
            "can_promote_to_success": False,
        }
    if arguments.get("write"):
        try:
            publication = _publish_vasp_compiled_inputs(workdir, {"POTCAR": combined})
        except FileExistsError:
            return {
                "status": "blocked",
                "backend": "local",
                "workdir": str(workdir),
                "output_path": str(output_path),
                "authorization": authorization,
                "blockers": ["potcar_destination_conflict"],
                "files_written": False,
                "existing_destination_preserved": True,
                "side_effect_level": "P2_local_file_write",
                "can_promote_to_success": False,
            }
        status = "written" if publication["written_files"] else "reused"
    else:
        status = "preview"
    verification = (
        vasp_potcar_verify_order(
            {
                "poscar_path": str(workdir / "POSCAR"),
                "potcar_path": str(output_path),
                "potential_family": potential_family,
                "potential_mapping": mapping,
                "require_complete": True,
            }
        )
        if arguments.get("write")
        else {
            "status": "ok",
            "poscar_symbols": symbols,
            "potcar_symbols": symbols,
            "species_order": symbols,
            "potential_family": potential_family,
            "potential_mapping": [
                {"element": symbol, "potential": mapping[symbol]} for symbol in symbols
            ],
            "problems": [],
            "content_redacted": True,
            "content_preview": None,
            "can_promote_to_success": False,
        }
    )
    if not arguments.get("write"):
        verification["verification_mode"] = "planned_components"
        verification["artifact_written"] = False
    elif verification.get("status") != "ok":
        return {
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "output_path": str(output_path),
            "authorization": authorization,
            "verification": verification,
            "blockers": list(verification.get("problems") or ["potcar_verification_failed"]),
            "files_written": bool(publication["written_files"]),
            "potcar_written": True,
            "side_effect_level": "P2_local_file_write",
            "can_promote_to_success": False,
        }
    return {
        "status": status,
        "backend": "local",
        "workdir": str(workdir),
        "symbols": symbols,
        "output_path": str(output_path),
        "potential_family": potential_family,
        "potential_mapping": manifest["potential_mapping"],
        "files_written": bool(arguments.get("write") and status == "written"),
        "potcar_written": bool(arguments.get("write")),
        "authorization": authorization,
        "side_effect_level": "P2_local_file_write" if arguments.get("write") else "P0_readonly",
        "verification": verification,
        "manifest": manifest,
        **({"publication": publication} if arguments.get("write") else {}),
        "can_promote_to_success": False,
    }


def generate_remote_potcar_default(arguments: JsonDict) -> JsonDict:
    from servers.vasp_input_checks import normalize_potential_mapping, vasp_potcar_verify_order
    from servers.vasp_submit_authorization import validate_vasp_mutation_authorization

    workdir = str(arguments["workdir"])
    profile = optional_string(arguments.get("profile")) or "vaspkit_default"
    requested_target = optional_string(arguments.get("target"))
    target = (
        normalize_remote_target(requested_target)
        if requested_target
        else REMOTE_DEFAULT_TARGET or "default"
    )
    if profile != "vaspkit_default":
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "blockers": ["unsupported_vaspkit_profile"],
            "execution_performed": False,
            "files_written": False,
            "potcar_written": False,
            "can_promote_to_success": False,
        }
    generation = "vaspkit -task 103"
    declared_mapping = arguments.get("potential_mapping")
    if declared_mapping is not None:
        mapping = normalize_potential_mapping(declared_mapping)
        if not mapping or any(
            not re.fullmatch(r"[A-Z][a-z]?", symbol)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", potential)
            for symbol, potential in mapping.items()
        ):
            return {
                "status": "blocked",
                "blockers": ["vaspkit_potential_mapping_invalid"],
                "execution_performed": False,
                "files_written": False,
            }
        # Task 104 accepts explicit PAW names. Order them from the actual remote
        # POSCAR instead of relying on mapping insertion order or site defaults.
        generation = "\n".join(
            [
                "(",
                "set -euo pipefail",
                "read -r -a species < <(sed -n '6p' POSCAR)",
                f'test "${{#species[@]}}" -eq {len(mapping)}',
                "selection=(104)",
                'for symbol in "${species[@]}"; do',
                '  case "$symbol" in',
                *[
                    f"    {symbol}) selection+=({quote_linux(potential)});;"
                    for symbol, potential in mapping.items()
                ],
                "    *) exit 65;;",
                "  esac",
                "done",
                "printf '%s\\n' \"${selection[@]}\" | vaspkit",
                ")",
            ]
        )
    remote_script = "\n".join(
        [
            "set +e",
            f"cd {quote_linux(workdir)}",
            "cd_status=$?",
            "task_exit=$cd_status",
            'if [ "$cd_status" -eq 0 ]; then',
            "  if [ ! -s POSCAR ]; then task_exit=66",
            "  else",
            generation,
            "    task_exit=$?; fi",
            "fi",
            "potcar_exists=0; potcar_non_empty=0; size=0; sha256=",
            "if [ -f POTCAR ]; then",
            "  potcar_exists=1",
            "  size=$(wc -c < POTCAR | tr -d ' ') || size=0",
            "  sha256=$(sha256sum POTCAR | awk '{print $1}') || sha256=",
            '  if [ "$size" -gt 0 ] 2>/dev/null; then potcar_non_empty=1; fi',
            "fi",
            'printf \'__CHEM_POTCAR_RESULT__|exists=%s|non_empty=%s|size=%s|sha256=%s|task_exit=%s\\n\' "$potcar_exists" "$potcar_non_empty" "$size" "$sha256" "$task_exit"',
            'exit "$task_exit"',
        ]
    )
    command = "bash -lc " + quote_linux(remote_script)
    if not arguments.get("write"):
        return {
            "status": "preview",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "profile_receipt": {
                "name": profile,
                "target": target,
                "module": None,
                "executable": "vaspkit",
                "resolution": "remote_login_path",
            },
            "workdir": workdir,
            "command": command,
            "execution_performed": False,
            "files_written": False,
            "potcar_written": False,
            "write_required_for_execution": True,
            "can_promote_to_success": False,
        }
    remote_path = PurePosixPath(workdir)
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    remote_root_value = optional_string(arguments.get("remote_root")) or configured_root
    if not remote_root_value:
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "workdir": workdir,
            "blockers": [root_error or "remote_root_not_configured"],
            "configuration_hint": "Set CHEM_REMOTE_PROJECT_ROOTS for this target or pass remote_root.",
            "can_promote_to_success": False,
        }
    remote_root = PurePosixPath(remote_root_value)
    if (
        not remote_path.is_absolute()
        or ".." in remote_path.parts
        or not remote_path.is_relative_to(remote_root)
        or remote_path == remote_root
    ):
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "command": command,
            "blockers": ["remote_workdir_outside_project_root"],
            "side_effect_level": "P4_remote_write",
            "can_promote_to_success": False,
        }
    authorization = validate_vasp_mutation_authorization(
        arguments,
        action="generate_potcar_default",
        expected_artifacts=["POTCAR"],
    )
    if authorization.get("status") != "authorized":
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "command": command,
            "authorization": authorization,
            "blockers": ["authorization_ticket_required"],
            "side_effect_level": "P4_remote_write",
            "can_promote_to_success": False,
        }
    command = "bash -lc " + quote_linux(remote_script)
    execution = run_remote_process(
        target=target,
        remote_command=command,
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        tool_id="generate-potcar-default",
        side_effect_level="P4_remote_write",
    )
    return _verified_remote_potcar_result(arguments, target=target, profile=profile,
        workdir=workdir, authorization=authorization, remote_root_value=remote_root_value,
        command=command, execution=execution, verify_order=vasp_potcar_verify_order)


def _verified_remote_potcar_result(arguments, *, target, profile, workdir, authorization,
                                   remote_root_value, command, execution, verify_order):
    marker = next(
        (
            line.strip()
            for line in str(execution.get("stdout") or "").splitlines()
            if line.startswith("__CHEM_POTCAR_RESULT__|")
        ),
        None,
    )
    fields = {
        key: value
        for key, value in (
            item.split("=", 1) for item in (marker or "").split("|")[1:] if "=" in item
        )
    }
    safe_execution = {
        key: execution.get(key)
        for key in ("status", "exit_code", "duration_seconds", "target", "tool_id", "env_id")
        if key in execution
    }
    size_text = str(fields.get("size") or "")
    sha256 = str(fields.get("sha256") or "")
    try:
        exit_code = int(execution.get("exit_code"))
    except (TypeError, ValueError):
        exit_code = None
    artifact_exists = fields.get("exists") == "1"
    artifact_non_empty = fields.get("non_empty") == "1"
    initial_blockers = []
    try:
        marker_exit_code = int(fields.get("task_exit"))
    except (TypeError, ValueError):
        marker_exit_code = None
    if execution.get("status") != "completed" or exit_code != 0 or marker_exit_code != 0:
        initial_blockers.append("remote_vaspkit_command_failed")
    execution_target = optional_string(execution.get("target"))
    try:
        normalized_execution_target = (
            normalize_remote_target(execution_target) if execution_target else None
        )
    except (TypeError, ValueError):
        normalized_execution_target = None
    if normalized_execution_target != target:
        initial_blockers.append("remote_execution_target_mismatch")
    if not marker:
        initial_blockers.append("remote_vaspkit_receipt_missing")
    if not artifact_exists:
        initial_blockers.append("remote_potcar_missing")
    if not artifact_non_empty or not size_text.isdigit() or int(size_text or 0) <= 0:
        initial_blockers.append("remote_potcar_empty")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256):
        initial_blockers.append("remote_potcar_hash_missing")
    if execution.get("stdout_truncated") is True or execution.get("stderr_truncated") is True:
        initial_blockers.append("remote_vaspkit_receipt_truncated")
    safe_execution = {
        key: execution.get(key)
        for key in ("status", "exit_code", "duration_seconds", "target", "tool_id", "env_id")
        if key in execution
    }
    output_receipt = {
        "path": f"{workdir}/POTCAR",
        "exists": artifact_exists,
        "non_empty": artifact_non_empty,
        "byte_size": int(size_text) if size_text.isdigit() else None,
        "sha256": "sha256:" + sha256.lower() if re.fullmatch(r"[0-9a-fA-F]{64}", sha256) else None,
        "content_redacted": True,
    }
    if initial_blockers:
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "authorization": authorization,
            "execution": safe_execution,
            "command": command,
            "stdout_summary": summarize_remote_process_output(execution.get("stdout")),
            "stderr_summary": summarize_remote_process_output(execution.get("stderr")),
            "exit_code": exit_code,
            "output": output_receipt,
            "blockers": sorted(set(initial_blockers)),
            "side_effect_level": "P4_remote_write",
            "execution_performed": True,
            "files_written": artifact_exists,
            "potcar_written": artifact_exists,
            "can_promote_to_success": False,
        }
    verification = verify_order(
        {
            "poscar_path": f"{workdir}/POSCAR",
            "potcar_path": f"{workdir}/POTCAR",
            "backend": "remote",
            "target": target,
            "remote_root": remote_root_value,
            "potential_family": arguments.get("potential_family"),
            "potential_mapping": arguments.get("potential_mapping"),
            "require_complete": True,
            "remote_fixture_mode": arguments.get("remote_fixture_mode"),
            "remote_max_file_bytes": arguments.get("remote_max_file_bytes"),
        }
    )
    blockers = []
    if verification.get("status") != "ok":
        blockers.extend(str(item) for item in verification.get("problems") or [])
        if not verification.get("problems"):
            blockers.append("remote_potcar_order_verification_failed")
    if verification.get("potcar_sha256") != output_receipt["sha256"]:
        blockers.append("remote_potcar_hash_mismatch")
    if not verification.get("species_order") and not verification.get("poscar_symbols"):
        blockers.append("remote_poscar_species_order_unverified")
    if not optional_string(verification.get("potential_family")):
        blockers.append("remote_potential_family_unverified")
    if not verification.get("potential_mapping"):
        blockers.append("remote_potential_mapping_unverified")
    safe_verification = {
        "status": verification.get("status"),
        "species_order": verification.get("species_order") or verification.get("poscar_symbols"),
        "potential_family": verification.get("potential_family"),
        "potential_mapping": verification.get("potential_mapping"),
        "potcar_sha256": verification.get("potcar_sha256"),
        "problems": verification.get("problems") or [],
        "content_redacted": True,
    }
    if blockers:
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "authorization": authorization,
            "execution": safe_execution,
            "command": command,
            "stdout_summary": summarize_remote_process_output(execution.get("stdout")),
            "stderr_summary": summarize_remote_process_output(execution.get("stderr")),
            "exit_code": exit_code,
            "output": output_receipt,
            "verification": safe_verification,
            "blockers": sorted(set(blockers)),
            "side_effect_level": "P4_remote_write",
            "execution_performed": True,
            "files_written": artifact_exists,
            "potcar_written": artifact_exists,
            "can_promote_to_success": False,
        }
    return {
        "status": "written",
        "backend": "remote",
        "target": target,
        "profile_target": target,
        "profile": profile,
        "profile_receipt": {
            "name": profile,
            "target": target,
            "module": None,
            "executable": "vaspkit",
            "resolution": "remote_login_path",
        },
        "workdir": workdir,
        "authorization": authorization,
        "execution": safe_execution,
        "command": command,
        "stdout_summary": summarize_remote_process_output(execution.get("stdout")),
        "stderr_summary": summarize_remote_process_output(execution.get("stderr")),
        "exit_code": exit_code,
        "output": output_receipt,
        "verification": safe_verification,
        "output_path": f"{workdir}/POTCAR",
        "side_effect_level": "P4_remote_write",
        "execution_performed": True,
        "files_written": True,
        "potcar_written": True,
        "can_promote_to_success": False,
    }


def summarize_remote_process_output(value: object) -> JsonDict:
    text = str(value or "")
    return {
        "byte_count": len(text.encode("utf-8", errors="replace")),
        "line_count": len(text.splitlines()),
        "non_empty": bool(text.strip()),
        "content_redacted": True,
    }
