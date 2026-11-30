"""VASPKIT availability, bounded menu probes and output contracts."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from chem_compute_vasp.vaspkit_runtime import (
    LOCAL_VASPKIT_ANALYSIS_INPUTS,
    LOCAL_VASPKIT_ANALYSIS_MAX_BYTES,
    LOCAL_VASPKIT_ANALYSIS_OUTPUTS,
    LOCAL_VASPKIT_FIXED_STRUCTURE,
    LOCAL_VASPKIT_INTERACTIVE_TASKS,
    LOCAL_VASPKIT_PREPARE_INPUTS,
    LOCAL_VASPKIT_PREPARE_TASKS,
    LOCAL_VASPKIT_SPIN_OUTPUTS,
    LOCAL_VASPKIT_STRUCTURE_INPUTS,
    LOCAL_VASPKIT_STRUCTURE_OUTPUTS,
    LOCAL_VASPKIT_SUMMARY_TASKS,
    LOCAL_VASPKIT_UNVERIFIED_TASKS,
    local_vaspkit_402_filenames,
    local_vaspkit_pbe_library,
    vaspkit_version_from_output,
)
from chem_mcp_shared import (
    REMOTE_DEFAULT_TARGET,
    JsonDict,
)
from chem_mcp_shared import normalize_remote_target as resolve_remote_target
from mcp_execution_ports import run_remote_process
from mcp_operation_values import local_command_path as local_command_path
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux
from mcp_runtime_inventory import read_audit_text as read_audit_text
from mcp_vaspkit_analysis import local_vaspkit_spin_output_names as local_vaspkit_spin_output_names
from mcp_wsl_runtime import wsl_command_registry as wsl_command_registry


def _local_vaspkit_profile(arguments: JsonDict) -> JsonDict:
    probe: JsonDict = {
        "backend": "local-wrapper",
        "path": None,
        "available": False,
        "version": None,
        "pbe_library": local_vaspkit_pbe_library(),
        "prepare_tasks": list(LOCAL_VASPKIT_PREPARE_TASKS),
        "prepare_inputs": LOCAL_VASPKIT_PREPARE_INPUTS,
        "interactive_tasks_local_pty_or_remote_tty": list(LOCAL_VASPKIT_INTERACTIVE_TASKS),
        "interactive_modes": {
            "402": {
                "1": "Fix atoms by atomic indexes or labels",
                "2": "Fix atoms by layers",
                "3": "Fix atoms by heights",
                "4": "Fix atoms from SELECTED_ATOMS_LIST",
            }
        },
        "analysis_inputs": LOCAL_VASPKIT_ANALYSIS_INPUTS,
        "analysis_outputs": LOCAL_VASPKIT_ANALYSIS_OUTPUTS,
        "spin_output_variants": LOCAL_VASPKIT_SPIN_OUTPUTS,
        "summary_tasks": list(LOCAL_VASPKIT_SUMMARY_TASKS),
        "analysis_max_total_input_bytes": LOCAL_VASPKIT_ANALYSIS_MAX_BYTES,
        "structure_inputs": LOCAL_VASPKIT_STRUCTURE_INPUTS,
        "structure_outputs": LOCAL_VASPKIT_STRUCTURE_OUTPUTS,
        "unverified_local_tasks": LOCAL_VASPKIT_UNVERIFIED_TASKS,
        "remote_interactive_tasks": {
            "402": "The menu reads from /dev/tty. Local execution uses the PTY executor and remote execution uses the existing TTY route. Generated POSCAR markers must be read back and match the requested mask.",
        },
    }
    try:
        path = shutil.which(local_command_path("vaspkit"))
    except ValueError as exc:
        return {**probe, "probe_status": str(exc)}
    if not path:
        return {**probe, "probe_status": "executable_not_found"}
    probe.update(path=path, available=True, probe_status="not_requested")
    if arguments.get("probe_local") is not True:
        return probe
    try:
        completed = subprocess.run(
            [path, "-help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=int(arguments.get("timeout_seconds") or 10),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {**probe, "available": False, "probe_status": type(exc).__name__}
    version = vaspkit_version_from_output(completed.stdout + completed.stderr)
    result = {
        **probe,
        "available": completed.returncode == 0,
        "version": version,
        "exit_code": completed.returncode,
        "probe_status": (
            "failed" if completed.returncode else "observed" if version else "version_unrecognized"
        ),
    }
    if arguments.get("include_local_menu_catalog") is True and completed.returncode == 0:
        result["menu_catalog"] = probe_local_vaspkit_menu_catalog(
            path, int(arguments.get("timeout_seconds") or 10)
        )
    return result


_LOCAL_VASPKIT_MENU_SECTIONS = (
    "1", "2", "3", "4", "5", "6", "7", "8", "11", "21", "23", "25",
    "26", "28", "31", "42", "44", "51", "62", "65", "68", "71", "72",
    "74", "78", "84", "91", "92", "95",
)


def probe_local_vaspkit_menu_catalog(executable: str, timeout_seconds: int) -> JsonDict:
    sections = []
    task_pattern = re.compile(r"^\s*(\d{3,4})\)\s+(.+?)\s{2,}.*$")
    for section in _LOCAL_VASPKIT_MENU_SECTIONS:
        try:
            result = subprocess.run(
                [executable],
                input=f"{section}\n0\n",
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {
                "status": "incomplete",
                "failed_section": section,
                "reason": type(exc).__name__,
                "sections": sections,
            }
        tasks = [
            {"task_id": match[1], "name": match[2].strip()}
            for line in result.stdout.splitlines()
            if (match := task_pattern.match(line)) is not None
            and len(match[1]) >= 3
            and match[1].startswith(section.lstrip("0"))
        ]
        if result.returncode != 0:
            return {
                "status": "incomplete",
                "failed_section": section,
                "exit_code": result.returncode,
                "sections": sections,
            }
        sections.append({"section_id": section, "tasks": tasks})
    registered_ids = {
        *LOCAL_VASPKIT_PREPARE_TASKS,
        *LOCAL_VASPKIT_ANALYSIS_INPUTS,
        *LOCAL_VASPKIT_SUMMARY_TASKS,
        *LOCAL_VASPKIT_STRUCTURE_INPUTS,
    }
    total = sum(len(section["tasks"]) for section in sections)
    for section in sections:
        for task in section["tasks"]:
            if task["task_id"] in registered_ids:
                route = "bounded_validated"
            elif task["task_id"] in LOCAL_VASPKIT_INTERACTIVE_TASKS:
                route = "local_pty_runtime_unverified"
            elif task["task_id"] in LOCAL_VASPKIT_UNVERIFIED_TASKS:
                route = "runtime_output_invalid"
            else:
                route = "not_registered_locally"
            if task["task_id"] in LOCAL_VASPKIT_UNVERIFIED_TASKS:
                task["local_blocker"] = LOCAL_VASPKIT_UNVERIFIED_TASKS[task["task_id"]]
            task["local_route"] = route
            task["remote_route"] = "vaspkit_run_task"
    return {
        "status": "complete",
        "section_count": len(sections),
        "task_count": total,
        "registered_local_task_count": sum(
            task["task_id"] in registered_ids
            for section in sections for task in section["tasks"]
        ),
        "sections": sections,
    }


def vaspkit_vtst_profile(arguments: JsonDict | None = None) -> JsonDict:
    arguments = arguments or {}
    requested_target = optional_string(arguments.get("target"))
    effective_target = (
        resolve_remote_target(requested_target)
        if requested_target
        else REMOTE_DEFAULT_TARGET or None
    )
    wsl_registry = wsl_command_registry()
    audit_text = read_audit_text("cluster-yzw-audit.txt", max_chars=30000)
    vtst_tools = [
        "nebmake.pl",
        "nebef.pl",
        "nebbarrier.pl",
        "nebmovie.pl",
        "nebconverge.pl",
        "chgsum.pl",
    ]
    probe: JsonDict = {
        "requested": bool(arguments.get("probe_remote")),
        "status": "not_requested",
        "available": None,
        "path": None,
        "version": None,
    }
    if arguments.get("probe_remote"):
        probe_script = "\n".join(
            [
                "set +e",
                "vaspkit_path=$(command -v vaspkit 2>/dev/null || true)",
                "vaspkit_version=",
                'if [ -n "$vaspkit_path" ]; then',
                '  vaspkit_version=$("$vaspkit_path" -help 2>&1 | '
                r"sed -nE 's/.*VASPKIT[[:space:]]+Version:?[[:space:]]+([0-9][0-9.]+).*/\1/p' | head -n 1)",
                "fi",
                'printf \'__CHEM_VASPKIT_PROBE__|path=%s|version=%s\\n\' "$vaspkit_path" "$vaspkit_version"',
            ]
        )
        execution = run_remote_process(
            target=effective_target,
            remote_command="bash -lc " + quote_linux(probe_script),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="vaspkit-capability-probe",
            side_effect_level="P3_remote_probe",
        )
        marker = next(
            (
                line.strip()
                for line in str(execution.get("stdout") or "").splitlines()
                if line.startswith("__CHEM_VASPKIT_PROBE__|")
            ),
            None,
        )
        fields = {
            key: value
            for key, value in (
                item.split("=", 1) for item in (marker or "").split("|")[1:] if "=" in item
            )
        }
        path = optional_string(fields.get("path"))
        available = bool(path)
        probe = {
            "requested": True,
            "status": "available" if available else "unavailable",
            "available": available,
            "path": path,
            "version": optional_string(fields.get("version")),
            "module_status": "default_path",
            "execution": execution,
        }
        if execution.get("status") != "completed":
            probe["status"] = "failed"
            probe["available"] = None
    audit_seen = "vaspkit" in audit_text
    seen = probe["available"] if probe["requested"] else (True if audit_seen else None)
    return {
        "status": "ok",
        "local": _local_vaspkit_profile(arguments),
        "wsl": {
            "vaspkit": wsl_registry.get("vaspkit"),
            "ifermi": wsl_registry.get("ifermi"),
            "btp2": wsl_registry.get("btp2") or wsl_registry.get("boltztrap2"),
            "bader": wsl_registry.get("bader"),
        },
        "remote": {
            "target": effective_target,
            "vaspkit_seen": seen,
            "vaspkit_availability": probe["status"],
            "vaspkit_availability_source": "remote_probe"
            if probe["requested"]
            else "static_audit_or_unverified",
            "vaspkit_probe": probe,
            "vtst_tools_seen": [tool for tool in vtst_tools if tool in audit_text],
            "module_hints": ["vtstscripts/1029"],
        },
        "legacy_refs": [
            r"vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py",
            r"vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py",
            r"vasp_calculDFT\automation\services\bader_charge_postprocess_service.py",
        ],
        "boundary": "VASPKIT/VTST postprocessing and setup outputs are local/remote tool results; they are not VASP completion, NEB scientific proof, or final claims",
    }


def _local_vaspkit_402_workdir_blocker(
    *, backend: str, task_id: str | None, task_lines: list[str], workdir_value: object
) -> JsonDict | None:
    if backend != "local-wrapper" or task_id != "402":
        return None
    workdir_text = optional_string(workdir_value)
    if not workdir_text:
        return {"status": "blocked", "blockers": ["vaspkit_402_workdir_required"]}
    workdir = Path(workdir_text).expanduser()
    if not workdir.is_absolute() or not workdir.is_dir() or workdir.is_symlink():
        return {
            "status": "blocked",
            "blockers": ["vaspkit_402_workdir_invalid"],
            "workdir": str(workdir),
        }
    filenames = local_vaspkit_402_filenames("\n".join(task_lines))
    source_name = filenames[0] if filenames else "POSCAR"
    source = workdir / source_name
    if source.is_symlink() or not source.is_file() or source.stat().st_size == 0:
        return {
            "status": "blocked",
            "blockers": [
                "vaspkit_402_poscar_required"
                if source_name == "POSCAR"
                else "vaspkit_402_structure_required"
            ],
            "missing_inputs": [source_name],
            "workdir": str(workdir),
        }
    return None


def local_vaspkit_default_outputs(
    task_id: str | None,
    supplied: list[str],
    *,
    workdir: str | None = None,
    stdin_text: str | None = None,
) -> list[str]:
    if supplied:
        return supplied
    if task_id == "101":
        return ["INCAR"]
    if task_id == "102":
        return ["KPOINTS"]
    if task_id == "104":
        return ["POTCAR"]
    if task_id in LOCAL_VASPKIT_INTERACTIVE_TASKS:
        filenames = local_vaspkit_402_filenames(stdin_text)
        if filenames is not None:
            return [filenames[1]]
        return [LOCAL_VASPKIT_FIXED_STRUCTURE]
    if task_id in {"111"}:
        return ["TDOS.dat", "ITDOS.dat"]
    if task_id == "116":
        return list(local_vaspkit_spin_output_names(task_id, Path(workdir or ".")))
    if task_id in LOCAL_VASPKIT_ANALYSIS_OUTPUTS:
        return list(LOCAL_VASPKIT_ANALYSIS_OUTPUTS[task_id])
    return list(LOCAL_VASPKIT_STRUCTURE_OUTPUTS.get(task_id or "", ()))
