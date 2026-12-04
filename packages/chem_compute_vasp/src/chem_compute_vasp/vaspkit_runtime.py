"""Existing local VASPKIT task contracts, output checks and prompt-driven execution."""

from __future__ import annotations

import os
import re
import select
import signal
import time
from contextlib import suppress
from pathlib import Path

from chem_compute_core.runtime_support import (
    JsonDict,
    _tail_text,
    local_command_path,
    project_transport_receipt,
    run_process,
)
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportOperation,
)


def local_vaspkit_pbe_library() -> JsonDict:
    """Read the configured PBE path without exposing potential contents."""
    config = Path.home() / ".vaspkit"
    settings = {}
    try:
        for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
            key, sep, value = line.partition("#")[0].partition("=")
            if sep and key.strip().upper() in {"PBE_PATH", "POTCAR_TYPE"}:
                settings[key.strip().upper()] = value.strip().strip("\"'")
    except OSError:
        pass
    root = None
    available = False
    if configured_path := settings.get("PBE_PATH"):
        try:
            candidate = Path(configured_path).expanduser()
            if candidate.is_absolute():
                root = candidate
                available = any(
                    entry.is_file() and entry.stat().st_size > 0 for entry in root.glob("*/POTCAR")
                )
        except (OSError, RuntimeError):
            pass
    return {
        "config_path": str(config),
        "path": str(root) if root is not None else None,
        "available": available,
        "selected": settings.get("POTCAR_TYPE", "").upper() == "PBE",
    }


def vaspkit_version_from_output(output: str) -> str | None:
    version = re.search(
        r"\bVASPKIT\s+(?:(?:Standard Edition|Version:?)\s+)?(\d+(?:\.\d+)+)", output
    )
    return version.group(1) if version else None


LOCAL_VASPKIT_PREPARE_TASKS = ("101", "102", "104")


LOCAL_VASPKIT_PREPARE_INPUTS = {
    "101": (),
    "102": ("POSCAR", "POTCAR"),
    "104": ("POSCAR",),
    "402": ("POSCAR",),
}


LOCAL_VASPKIT_INTERACTIVE_TASKS = ("402",)


LOCAL_VASPKIT_FIXED_STRUCTURE = "POSCAR_FIX.vasp"


VASPKIT_FIXED_STRUCTURE = "POSCAR_FIX"


LOCAL_VASPKIT_ANALYSIS_INPUTS = {
    "111": ("DOSCAR", "INCAR"),
    "116": ("DOSCAR", "INCAR", "POSCAR", "PROCAR"),
    "211": ("DOSCAR", "INCAR", "EIGENVAL", "POSCAR", "KPOINTS"),
    "252": ("DOSCAR", "INCAR", "EIGENVAL", "POSCAR", "KPOINTS", "KPATH.in"),
    "911": ("DOSCAR", "INCAR", "EIGENVAL", "OUTCAR"),
}


LOCAL_VASPKIT_ANALYSIS_OUTPUTS = {
    "111": ("TDOS.dat", "ITDOS.dat"),
    "116": ("PDOS_ELEMENTS.dat",),
    "211": ("KLABELS", "BAND.dat", "REFORMATTED_BAND.dat", "KLINES.dat"),
    "252": ("KLABELS", "BAND.dat", "REFORMATTED_BAND.dat", "KLINES.dat"),
}


LOCAL_VASPKIT_SPIN_OUTPUTS = {
    "116": {
        "1": ("PDOS_ELEMENTS.dat",),
        "2": ("PDOS_ELEMENTS_UP.dat", "PDOS_ELEMENTS_DW.dat"),
    }
}


# The 1.5.0 macOS binary reports zero atoms for its 608/609 structure
# outputs, even with the bundled POSCAR examples. Keep these explicit empty
# maps so callers can report the observed remote-only boundary.
LOCAL_VASPKIT_STRUCTURE_INPUTS: dict[str, tuple[str, ...]] = {}


LOCAL_VASPKIT_STRUCTURE_OUTPUTS: dict[str, tuple[str, ...]] = {}


LOCAL_VASPKIT_SUMMARY_TASKS = ("911",)


LOCAL_VASPKIT_UNVERIFIED_TASKS = {
    "103": "vaspkit_local_potcar_path_invalid",
    "608": "vaspkit_local_structure_atom_count_zero",
    "609": "vaspkit_local_structure_atom_count_zero",
}


LOCAL_VASPKIT_ANALYSIS_MAX_BYTES = 32 * 1024 * 1024


def local_vaspkit_task_id(args: list[str], stdin_text: str | None) -> str | None:
    if args == ["-help"] and not stdin_text:
        return "-help"
    if args:
        if args.count("-task") != 1:
            return None
        index = args.index("-task") + 1
        return args[index] if index < len(args) else None
    if stdin_text:
        lines = [line.strip() for line in stdin_text.splitlines() if line.strip()]
        if len(lines) > 1 and lines[0] in {"4", "04"} and lines[1] == "402":
            return "402"
        return lines[0] if lines else None
    return None


def local_vaspkit_402_filenames(stdin_text: str | None) -> tuple[str, str] | None:
    lines = [line.strip() for line in (stdin_text or "").splitlines() if line.strip()]
    if len(lines) < 3 or lines[0] not in {"4", "04"} or lines[1] != "402":
        return None
    source_name = {"1": "POSCAR", "2": "CONTCAR"}.get(lines[2])
    if lines[2] == "3" and len(lines) > 3:
        source_name = lines[3]
    if not source_name or Path(source_name).name != source_name or source_name in {".", ".."}:
        return None
    return source_name, f"{source_name}_FIX.vasp"


def vaspkit_task_error(output: str) -> str | None:
    if re.search(r"(?im)^.*(?:atom-indexes to choose.*<=\s*0\]|total atoms:\s*0\s*$)", output):
        return "vaspkit_structure_atom_count_zero"
    if re.search(r"(?im)^.*(?:Error: No atoms were selected|Selections beyond boundaries)", output):
        return "vaspkit_atom_selection_invalid"
    if re.search(
        r"(?im)^\s*(?:Error:|\+[-]+ Error [-]+\+|Unsupported Parameter|ERR\*\*|forrtl:\s*severe)",
        output,
    ):
        return "vaspkit_reported_task_error"
    return None


def run_local_vaspkit(
    *,
    args: list[str],
    workdir: str | None,
    timeout_seconds: int,
    expected_outputs: list[str],
    stdin_text: str | None = None,
    executable: str = "vaspkit",
) -> JsonDict:
    task_id = local_vaspkit_task_id(args, stdin_text)
    if task_id in LOCAL_VASPKIT_UNVERIFIED_TASKS:
        return {
            "status": "blocked",
            "blockers": [LOCAL_VASPKIT_UNVERIFIED_TASKS[task_id]],
            "task_id": task_id,
            "recommended_backend": "remote",
            "exit_code": None,
            "artifacts": [],
        }
    if (
        task_id != "-help"
        and task_id not in LOCAL_VASPKIT_PREPARE_TASKS
        and task_id not in LOCAL_VASPKIT_INTERACTIVE_TASKS
        and task_id not in LOCAL_VASPKIT_ANALYSIS_INPUTS
        and task_id not in LOCAL_VASPKIT_STRUCTURE_INPUTS
        and task_id not in LOCAL_VASPKIT_SUMMARY_TASKS
    ):
        return {
            "status": "blocked",
            "blockers": ["vaspkit_task_not_enabled_locally"],
            "task_id": task_id,
            "recommended_backend": "remote",
            "exit_code": None,
            "artifacts": [],
        }
    required_names = LOCAL_VASPKIT_PREPARE_INPUTS.get(task_id, ())
    if task_id in LOCAL_VASPKIT_INTERACTIVE_TASKS:
        filenames = local_vaspkit_402_filenames(stdin_text)
        if filenames is None:
            return {
                "status": "blocked",
                "blockers": ["vaspkit_402_structure_selection_invalid"],
                "task_id": task_id,
                "exit_code": None,
                "artifacts": [],
            }
        required_names = (filenames[0],)
    if required_names:
        root = Path(workdir or "").expanduser()
        missing = [
            name
            for name in required_names
            if not (root / name).is_file() or (root / name).stat().st_size == 0
        ]
        if missing:
            return {
                "status": "blocked",
                "blockers": ["vaspkit_input_files_missing"],
                "task_id": task_id,
                "missing_inputs": missing,
                "recommended_backend": "local_with_inputs_or_remote",
                "exit_code": None,
                "artifacts": [],
            }
    if task_id in LOCAL_VASPKIT_INTERACTIVE_TASKS and (not stdin_text or args):
        return {
            "status": "blocked",
            "blockers": ["vaspkit_402_menu_input_required"],
            "task_id": task_id,
            "recommended_backend": "local_or_remote_tty",
            "exit_code": None,
            "artifacts": [],
        }
    if task_id in LOCAL_VASPKIT_INTERACTIVE_TASKS:
        filenames = local_vaspkit_402_filenames(stdin_text)
        if filenames is None:
            return {
                "status": "blocked",
                "blockers": ["vaspkit_402_structure_selection_invalid"],
                "task_id": task_id,
                "exit_code": None,
                "artifacts": [],
            }
        source_name, output_name = filenames
        root = Path(workdir or "")
        source = root / source_name
        if source.is_symlink() or not source.is_file() or source.stat().st_size == 0:
            return {
                "status": "blocked",
                "blockers": ["vaspkit_402_poscar_required"],
                "task_id": task_id,
                "missing_inputs": [source_name],
                "exit_code": None,
                "artifacts": [],
            }
        output = root / output_name
        if output.exists() or output.is_symlink():
            return {
                "status": "blocked",
                "blockers": ["vaspkit_constraint_output_exists"],
                "task_id": task_id,
                "exit_code": None,
                "artifacts": [],
            }
        expected_outputs = [
            output_name
            if name in {VASPKIT_FIXED_STRUCTURE, LOCAL_VASPKIT_FIXED_STRUCTURE}
            else name
            for name in expected_outputs
        ]
    command_path = (
        local_command_path("vaspkit")
        if executable == "vaspkit"
        else str(Path(executable).expanduser())
    )
    if task_id in LOCAL_VASPKIT_INTERACTIVE_TASKS:
        result = run_local_interactive_process(
            command=[command_path, *args],
            workdir=workdir,
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id="vaspkit",
            env_id="local-wrapper",
            side_effect_level="P2_local_science_tool",
            stdin_text=stdin_text or "",
            qualification_boundary="VASPKIT local preparation or postprocessing only",
        )
    else:
        result = run_process(
            command=[command_path, *args],
            workdir=workdir,
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id="vaspkit",
            env_id="local-wrapper",
            side_effect_level="P2_local_science_tool",
            stdin_text=stdin_text,
            qualification_boundary="VASPKIT local preparation or postprocessing only",
        )
    result["version"] = vaspkit_version_from_output(result["stdout"] + result["stderr"])
    output_text = str(result.get("stdout") or "") + "\n" + str(result.get("stderr") or "")
    if error := vaspkit_task_error(output_text):
        result.update(status="failed", failure_class=error, blockers=[error])
    if expected_outputs:
        outputs_missing = len(result["artifacts"]) != len(expected_outputs) or any(
            not entry["exists"] or entry["size"] == 0 for entry in result["artifacts"]
        )
        result["artifact_check_status"] = "missing" if outputs_missing else "observed"
        if result["status"] == "completed" and outputs_missing:
            result.update(status="failed", blockers=["expected_outputs_missing_or_empty"])
    return result


def run_local_interactive_process(
    *,
    command: list[str],
    workdir: str | None,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
    env_id: str,
    side_effect_level: str,
    stdin_text: str,
    qualification_boundary: str,
) -> JsonDict:
    if os.name == "nt":
        return {
            "status": "blocked",
            "blockers": ["local_pty_not_supported_on_windows"],
            "tool_id": tool_id,
            "env_id": env_id,
            "exit_code": None,
            "artifacts": [],
            "qualification_boundary": qualification_boundary,
            "can_promote_to_success": False,
        }
    if not workdir:
        raise ValueError(
            "workdir is required; refusing to execute with an implicit project-root cwd"
        )
    cwd = Path(workdir)
    if not cwd.is_absolute() or not cwd.is_dir():
        raise ValueError("workdir must be an existing absolute directory")
    import pty

    started = time.monotonic()
    lines = [line.rstrip("\r") for line in stdin_text.splitlines()]
    output = bytearray()
    sent_lines = 0
    prompt_marker = b"------------>>"
    prompt_tail = b""
    automatic_quits = 0
    failure_class = None
    try:
        pid, master_fd = pty.fork()
    except OSError:
        return {
            "status": "failed",
            "failure_class": "local_pty_unavailable",
            "blockers": ["local_pty_unavailable"],
            "interactive_transport": "local_pty",
            "workdir": str(cwd),
            "exit_code": None,
            "artifacts": [],
            "stdout": "",
            "stderr": "",
        }
    if pid == 0:
        try:
            os.chdir(cwd)
            os.execvpe(command[0], command, os.environ.copy())
        except BaseException:
            os._exit(127)
    deadline = started + timeout_seconds
    exit_status = None
    try:
        os.set_blocking(master_fd, False)
        tty_open = True
        while time.monotonic() < deadline:
            if not tty_open:
                waited, wait_status = os.waitpid(pid, os.WNOHANG)
                if waited == pid:
                    exit_status = wait_status
                    break
                time.sleep(0.02)
                continue
            if not select.select([master_fd], [], [], 0.05)[0]:
                continue
            try:
                chunk = os.read(master_fd, 65536)
            except BlockingIOError:
                continue
            except OSError:
                chunk = b""
            if not chunk:
                tty_open = False
                continue
            output.extend(chunk)
            if len(output) > 1_000_000:
                del output[:-1_000_000]
            scan = prompt_tail + chunk
            prompt_count = scan.count(prompt_marker)
            prompt_tail = scan[-(len(prompt_marker) - 1) :]
            if error := vaspkit_task_error(output.decode("utf-8", errors="replace")):
                failure_class = error
                break
            for _ in range(prompt_count):
                if sent_lines < len(lines):
                    answer = lines[sent_lines]
                    sent_lines += 1
                elif automatic_quits < 2:
                    answer = "0"
                    automatic_quits += 1
                else:
                    failure_class = "interactive_prompt_limit"
                    break
                data = answer.encode("utf-8") + b"\n"
                try:
                    if os.write(master_fd, data) != len(data):
                        raise OSError("partial PTY write")
                except OSError:
                    failure_class = "interactive_answer_write_failed"
                    break
            if failure_class:
                break
        else:
            failure_class = "timeout"
    finally:
        if exit_status is None:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            with suppress(ChildProcessError):
                _, exit_status = os.waitpid(pid, 0)
        with suppress(OSError):
            os.close(master_fd)
    if failure_class == "timeout":
        status = "failed"
        exit_code = None
    elif failure_class:
        status = "failed"
        exit_code = os.waitstatus_to_exitcode(exit_status) if exit_status is not None else None
    elif exit_status is None:
        status = "failed"
        failure_class = "interactive_process_status_unavailable"
        exit_code = None
    else:
        exit_code = os.waitstatus_to_exitcode(exit_status)
        status = "completed" if exit_code == 0 else "failed"
        failure_class = None if exit_code == 0 else "nonzero_exit"
    artifacts = []
    for name in expected_outputs:
        path = cwd / name
        artifacts.append(
            {
                "path": str(path),
                "exists": path.is_file() and not path.is_symlink(),
                "size": path.stat().st_size if path.is_file() and not path.is_symlink() else None,
            }
        )
    missing = [item for item in artifacts if not item["exists"] or not item["size"]]
    if status == "completed" and missing:
        status = "failed"
        failure_class = "expected_outputs_missing_or_empty"
    payload: JsonDict = {
        "status": status,
        "failure_class": failure_class,
        "tool_id": tool_id,
        "env_id": env_id,
        "workdir": str(cwd),
        "command_preview": command,
        "side_effect_level": side_effect_level,
        "exit_code": exit_code,
        "stdout": _tail_text(bytes(output)),
        "stderr": "",
        "duration_seconds": round(time.monotonic() - started, 3),
        "artifacts": artifacts,
        "qualification_boundary": qualification_boundary,
        "can_promote_to_success": False,
        "interactive_transport": "local_pty",
        "interactive_answers_sent": sent_lines,
    }
    if failure_class:
        payload["blockers"] = [failure_class]
    return project_transport_receipt(
        payload,
        operation=TransportOperation.PROCESS,
        execution_location=TransportExecutionLocation.LOCAL_PROCESS,
        transport=TransportKind.LOCAL_SUBPROCESS,
        target=None,
        client_workdir=str(cwd),
    )
