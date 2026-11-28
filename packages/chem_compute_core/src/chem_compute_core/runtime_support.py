from __future__ import annotations

import ast
import base64
import hashlib
import inspect
import json
import os
import posixpath
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportObservationReceipt,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
    TransportReceiptStatus,
)

JsonDict = dict[str, Any]
ToolHandler = Callable[[JsonDict], Any]
REMOTE_PATH_PROBE_MARKER = "__CHEM_TRANSPORT_PATH_V1__"


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: JsonDict
    handler: ToolHandler
    output_schema: JsonDict | None = None
    annotations: JsonDict | None = None
    examples: tuple[JsonDict, ...] = ()


PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[4]
).resolve()


def _local_runtime_root() -> Path:
    """Find the local scientific environment without using the install tree."""
    configured = os.environ.get("CHEM_COMPUTE_RUNTIME_ROOT") or os.environ.get("CHEM_COMPUTE_HOME")
    if configured:
        runtime_root = Path(configured).expanduser().resolve()
        if not runtime_root.is_dir():
            raise RuntimeError(
                "Configured CHEM_COMPUTE_RUNTIME_ROOT/CHEM_COMPUTE_HOME does not exist: "
                f"{runtime_root}"
            )
        return runtime_root

    return Path(sys.prefix).resolve()


def environment_python(root: Path, *, platform: str = os.name) -> Path:
    return root / ("Scripts/python.exe" if platform == "nt" else "bin/python")


B_DRIVE_RUNTIME_ROOT = _local_runtime_root()
B_DRIVE_TOOLS_BIN = B_DRIVE_RUNTIME_ROOT / ".tools" / "bin"
_configured_main_python = (
    Path(os.environ.get("CHEM_COMPUTE_MAIN_PYTHON") or sys.executable).expanduser().absolute()
)
if not _configured_main_python.is_file():
    raise RuntimeError(
        f"Configured CHEM_COMPUTE_MAIN_PYTHON does not exist: {_configured_main_python}"
    )
B_DRIVE_MAIN_PYTHON = _configured_main_python
B_DRIVE_MAIN_SCRIPTS = B_DRIVE_MAIN_PYTHON.parent
B_DRIVE_DEFECTS_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_DEFECTS_PYTHON",
        str(environment_python(B_DRIVE_RUNTIME_ROOT / ".venvs" / "defects")),
    )
)
B_DRIVE_MD_POST_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_MD_POST_PYTHON",
        str(environment_python(B_DRIVE_RUNTIME_ROOT / ".venvs" / "md-post")),
    )
)
B_DRIVE_PYPROCAR_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_PYPROCAR_PYTHON",
        str(environment_python(B_DRIVE_RUNTIME_ROOT / ".venvs" / "pyprocar")),
    )
)
B_DRIVE_PYPROCAR_SCRIPTS = B_DRIVE_PYPROCAR_PYTHON.parent
DEFAULT_DESIGN_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_DESIGN_ROOT") or PROJECT_ROOT / "design"
).resolve()
DEFAULT_AUDIT_ROOT = DEFAULT_DESIGN_ROOT / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22"
REMOTE_PROFILE_ID = os.environ.get("CHEM_REMOTE_PROFILE_ID", "remote-cluster")
REMOTE_DEFAULT_TARGET = (
    os.environ.get("CHEM_REMOTE_SSH_TARGET") or os.environ.get("CHEM_REMOTE_YZW_SSH_TARGET") or ""
).strip()
REMOTE_TARGET_ALIASES = {"default": REMOTE_DEFAULT_TARGET, REMOTE_PROFILE_ID: REMOTE_DEFAULT_TARGET}
if os.environ.get("CHEM_REMOTE_YZW_SSH_TARGET"):
    REMOTE_TARGET_ALIASES["yzw-cluster"] = REMOTE_DEFAULT_TARGET
REMOTE_PROJECT_ROOT = os.environ.get("CHEM_REMOTE_PROJECT_ROOT", "").strip()
REMOTE_SENSITIVE_CONTENT_NAMES = {"POTCAR", "WAVECAR", "CHGCAR", "LOCPOT"}
MAX_REMOTE_POTCAR_SUMMARY_BYTES = 16_384
MAX_REMOTE_SNAPSHOT_STDOUT_BYTES = 16 * 1024 * 1024
MAX_REMOTE_SNAPSHOT_STDERR_BYTES = 1024 * 1024
MAX_REMOTE_SNAPSHOT_DECODE_BYTES = 16 * 1024 * 1024
MAX_REMOTE_SNAPSHOT_FILE_BYTES = 8 * 1024 * 1024
REMOTE_SNAPSHOT_META_REASONS = {"present", "metadata_only", "oversized"}


class RemoteSnapshotDecodeError(ValueError):
    def __init__(self, blocker: str) -> None:
        super().__init__(blocker)
        self.blocker = blocker


@dataclass(frozen=True)
class RemotePathProbeMarker:
    status: TransportPathStatus
    resolved_path: str | None
    failure_class: str | None


def transport_receipt_status(status: object) -> TransportReceiptStatus:
    normalized = str(status or "").strip().lower()
    if normalized in {"completed", "fixture", "ok"}:
        return TransportReceiptStatus.COMPLETED
    if normalized in {"partial", "partial_ok"}:
        return TransportReceiptStatus.PARTIAL
    if normalized in {"block", "blocked"}:
        return TransportReceiptStatus.BLOCKED
    if normalized == "not_applicable":
        return TransportReceiptStatus.NOT_APPLICABLE
    return TransportReceiptStatus.FAILED


def project_transport_receipt(
    payload: JsonDict,
    *,
    operation: TransportOperation,
    execution_location: TransportExecutionLocation,
    transport: TransportKind,
    target: str | None,
    client_workdir: str | None,
    observations: tuple[TransportPathObservation, ...] = (),
    observed_at: datetime | None = None,
    receipt_status: TransportReceiptStatus | None = None,
    limitations: tuple[str, ...] = (),
) -> JsonDict:
    receipt = TransportObservationReceipt(
        operation=operation,
        execution_location=execution_location,
        transport=transport,
        target=target,
        client_workdir=client_workdir,
        observed_at=observed_at or datetime.now(UTC),
        status=receipt_status or transport_receipt_status(payload.get("status")),
        observations=observations,
        stdout_truncated=bool(payload.get("stdout_truncated")),
        stderr_truncated=bool(payload.get("stderr_truncated")),
        limitations=limitations,
    ).model_dump(mode="json")
    return {
        **payload,
        "execution_location": receipt["execution_location"],
        "transport": receipt["transport"],
        "target": receipt["target"],
        "client_workdir": receipt["client_workdir"],
        "transport_receipt": receipt,
    }


def object_schema(properties: JsonDict, required: list[str] | None = None) -> JsonDict:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


def optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def declared_ssh_hosts() -> set[str]:
    """Concrete (non-wildcard) Host aliases from the user's SSH config."""

    config = Path.home() / ".ssh" / "config"
    hosts: set[str] = set()
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return hosts
    for line in lines:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].lower() == "host":
            hosts.update(h for h in parts[1:] if not any(c in h for c in "*?!"))
    return hosts


def known_remote_targets() -> tuple[list[str], dict[str, str], list[str]]:
    """Return configured and locally declared SSH targets without probing them."""

    aliases = {alias: target for alias, target in REMOTE_TARGET_ALIASES.items() if target}
    targets = [REMOTE_DEFAULT_TARGET] if REMOTE_DEFAULT_TARGET else []
    for host in sorted(declared_ssh_hosts()):
        aliases.setdefault(host, host)
        targets.append(host)
    if REMOTE_DEFAULT_TARGET:
        aliases.setdefault(REMOTE_DEFAULT_TARGET, REMOTE_DEFAULT_TARGET)
    return list(dict.fromkeys(targets)), aliases, sorted(declared_ssh_hosts())


def normalize_remote_target(target: str | None) -> str:
    text = optional_string(target)
    resolved = REMOTE_TARGET_ALIASES.get(text, text) if text else REMOTE_DEFAULT_TARGET
    if not resolved:
        raise ValueError("remote_target_not_configured: set CHEM_REMOTE_SSH_TARGET or target")
    return resolved


def remote_project_root_for_target(
    target: str | None, *, fallback_root: str | None = REMOTE_PROJECT_ROOT
) -> tuple[str | None, str | None]:
    """Resolve the configured project root for one SSH target.

    ``CHEM_REMOTE_PROJECT_ROOTS`` is a JSON object keyed by SSH config alias or
    normalized destination.  The legacy single-root setting remains the
    fallback for targets without an entry.
    """
    raw = os.environ.get("CHEM_REMOTE_PROJECT_ROOTS", "").strip()
    roots: dict[str, str] = {}
    if raw:
        try:
            configured = json.loads(raw)
        except json.JSONDecodeError:
            return None, "remote_project_roots_invalid"
        if not isinstance(configured, dict):
            return None, "remote_project_roots_invalid"
        for configured_target, configured_root in configured.items():
            if not isinstance(configured_target, str) or not configured_target.strip():
                return None, "remote_project_roots_invalid"
            if (
                not isinstance(configured_root, str)
                or not configured_root.startswith("/")
                or "\x00" in configured_root
                or configured_root != configured_root.strip()
            ):
                return None, "remote_project_roots_invalid"
            if ".." in configured_root.split("/") or configured_root.rstrip("/") == "":
                return None, "remote_project_roots_invalid"
            try:
                normalized = normalize_remote_target(configured_target)
            except ValueError:
                return None, "remote_project_roots_invalid"
            if normalized in roots:
                return None, "remote_project_roots_invalid"
            roots[normalized] = configured_root.rstrip("/") or "/"
    try:
        normalized_target = normalize_remote_target(target)
    except ValueError:
        return None, "remote_target_not_configured"
    return roots.get(normalized_target) or (fallback_root or None), None


def read_audit_text(filename: str, *, max_chars: int = 30000) -> str:
    path = DEFAULT_AUDIT_ROOT / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def local_command_path(tool_id: str) -> str:
    """Resolve commands on this computer; historical audits are never executable config."""
    key = re.sub(r"[^A-Z0-9]", "_", tool_id.upper())
    configured = os.environ.get(f"CHEM_COMPUTE_COMMAND_{key}")
    if configured:
        resolved = shutil.which(str(Path(configured).expanduser()))
        if not resolved:
            raise ValueError(f"configured_command_not_found: CHEM_COMPUTE_COMMAND_{key}")
        return resolved
    resolved = shutil.which(tool_id)
    if resolved is None and tool_id == "vaspkit" and os.name != "nt":
        # Desktop launches can omit the user's bin directory from PATH.
        resolved = shutil.which(str(Path.home() / ".local" / "bin" / "vaspkit"))
    return resolved or tool_id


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
    if value := settings.get("PBE_PATH"):
        try:
            candidate = Path(value).expanduser()
            if candidate.is_absolute():
                root = candidate
                available = any(
                    entry.is_file() and entry.stat().st_size > 0
                    for entry in root.glob("*/POTCAR")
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
            output_name if name in {VASPKIT_FIXED_STRUCTURE, LOCAL_VASPKIT_FIXED_STRUCTURE} else name
            for name in expected_outputs
        ]
    command_path = (
        local_command_path("vaspkit") if executable == "vaspkit"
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
        missing = len(result["artifacts"]) != len(expected_outputs) or any(
            not entry["exists"] or entry["size"] == 0 for entry in result["artifacts"]
        )
        result["artifact_check_status"] = "missing" if missing else "observed"
        if result["status"] == "completed" and missing:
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
        raise ValueError("workdir is required; refusing to execute with an implicit project-root cwd")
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
                waited, status = os.waitpid(pid, os.WNOHANG)
                if waited == pid:
                    exit_status = status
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
            prompt_tail = scan[-(len(prompt_marker) - 1):]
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


def environment_command(scripts: Path, tool_id: str) -> str:
    suffix = ".exe" if os.name == "nt" else ""
    candidate = scripts / (tool_id + suffix)
    return str(candidate) if candidate.is_file() else local_command_path(tool_id)


def quote_linux(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def remote_python_functions(*helpers: Callable[..., Any]) -> str:
    """Share function bodies with a cluster whose Python lacks newer typing syntax."""
    sources = []
    for helper in helpers:
        tree = ast.parse(inspect.getsource(helper))
        for node in ast.walk(tree):
            if isinstance(node, ast.arg):
                node.annotation = None
            elif isinstance(node, ast.FunctionDef):
                node.returns = None
        sources.append(ast.unparse(tree))
    return "\n\n".join(sources)


def gaussian_module_probe_command(*, module: str, utilities: list[str]) -> str:
    utility_list = " ".join(quote_linux(item) for item in utilities)
    return "\n".join(
        [
            "set +e",
            "if ! type module >/dev/null 2>&1; then",
            "  printf '__CHEM_GAUSSIAN_PROBE__|module_command_missing\\n'",
            "  exit 20",
            "fi",
            f"if module load {quote_linux(module)} >/dev/null 2>&1; then",
            "  printf '__CHEM_GAUSSIAN_PROBE__|module_loaded|%s\\n' \"${GAUSS_EXEDIR-}\"",
            "else",
            "  printf '__CHEM_GAUSSIAN_PROBE__|module_load_failed\\n'",
            "  exit 21",
            "fi",
            "missing=0",
            f"for tool in {utility_list}; do",
            '  if utility_path=$(command -v "$tool" 2>/dev/null); then',
            "    if [ -n \"$utility_path\" ]; then",
            "      printf '__CHEM_GAUSSIAN_PROBE__|utility_available|%s|%s\\n' \"$tool\" \"$utility_path\"",
            "      continue",
            "    fi",
            "  fi",
            "  printf '__CHEM_GAUSSIAN_PROBE__|utility_missing|%s\\n' \"$tool\"",
            "  missing=1",
            "done",
            "printf '__CHEM_GAUSSIAN_PROBE_DONE__\\n'",
            'if [ "$missing" -ne 0 ]; then exit 22; fi',
            "exit 0",
        ]
    )


def parse_gaussian_module_probe(
    execution: JsonDict, *, utilities: list[str]
) -> JsonDict:
    marker = "__CHEM_GAUSSIAN_PROBE__"
    lines = [line.strip() for line in str(execution.get("stdout") or "").splitlines()]
    records = [line for line in lines if line.startswith(marker)]
    done_count = lines.count("__CHEM_GAUSSIAN_PROBE_DONE__")
    try:
        exit_code = int(execution.get("exit_code"))
    except (TypeError, ValueError):
        exit_code = None

    result: JsonDict = {
        "probe_status": "invalid_output",
        "module_load_status": None,
        "gauss_exedir": None,
        "gauss_exedir_status": None,
        "utilities": utilities,
        "available_utilities": {},
        "missing_utilities": [],
        "utility_statuses": {},
        "blockers": ["gaussian_probe_output_invalid"],
    }
    if execution.get("status") not in {"completed", "failed"}:
        result.update(
            probe_status="transport_failed",
            blockers=["gaussian_probe_transport_failed"],
        )
        return result
    if execution.get("status") == "failed" and not records:
        result.update(
            probe_status="transport_failed",
            blockers=["gaussian_probe_transport_failed"],
        )
        return result
    if not records:
        return result

    module_failed = [
        line for line in records if line in {f"{marker}|module_command_missing", f"{marker}|module_load_failed"}
    ]
    if module_failed:
        expected_exit = 20 if module_failed[0].endswith("module_command_missing") else 21
        if (
            len(module_failed) == 1
            and len(records) == 1
            and exit_code == expected_exit
            and execution.get("status") == "failed"
        ):
            result.update(
                probe_status="module_load_failed",
                module_load_status=(
                    "module_command_missing"
                    if expected_exit == 20
                    else "module_load_failed"
                ),
                blockers=["module_load_failed"],
            )
        return result

    module_records = [line for line in records if line.startswith(f"{marker}|module_loaded|")]
    if len(module_records) != 1 or done_count != 1 or exit_code not in {0, 22}:
        if exit_code not in {20, 21, 22} and execution.get("status") == "failed":
            result.update(
                probe_status="transport_failed",
                blockers=["gaussian_probe_transport_failed"],
            )
        return result

    module_parts = module_records[0].split("|", 2)
    if len(module_parts) != 3:
        return result
    available: dict[str, str] = {}
    missing: list[str] = []
    seen: dict[str, int] = {}
    utility_records = [line for line in records if "|utility_" in line]
    for line in utility_records:
        fields = line.split("|", 3)
        if len(fields) == 4 and fields[1] == "utility_available" and fields[3]:
            utility, path = fields[2], fields[3]
            available[utility] = path
            seen[utility] = seen.get(utility, 0) + 1
        elif len(fields) == 3 and fields[1] == "utility_missing":
            utility = fields[2]
            missing.append(utility)
            seen[utility] = seen.get(utility, 0) + 1
        else:
            return result

    if any(seen.get(tool, 0) != utilities.count(tool) for tool in set(utilities)):
        return result
    if any(tool not in utilities for tool in seen):
        return result
    if len(records) != 1 + len(utility_records):
        return result
    if (exit_code == 22) != bool(missing) or execution.get("status") != (
        "failed" if exit_code == 22 else "completed"
    ):
        return result

    utility_statuses = {
        tool: "missing" if tool in missing else "available" for tool in dict.fromkeys(utilities)
    }
    result.update(
        module_load_status="loaded",
        gauss_exedir=module_parts[2],
        gauss_exedir_status="present" if module_parts[2] else "missing",
        available_utilities=available,
        missing_utilities=missing,
        utility_statuses=utility_statuses,
    )
    blockers = []
    if not module_parts[2]:
        blockers.append("gauss_exedir_missing")
    if missing:
        blockers.append("executable_missing")
    if missing:
        result.update(probe_status="executable_missing", blockers=blockers)
    elif not module_parts[2]:
        result.update(probe_status="module_environment_incomplete", blockers=blockers)
    else:
        result.update(probe_status="probe_ok", blockers=[])
    return result


def quote_linux_args(values: list[str]) -> str:
    return " ".join(quote_linux(value) for value in values)


def is_remote_sensitive_content_name(value: str) -> bool:
    name = value.rstrip("/").rsplit("/", 1)[-1].upper()
    return name in REMOTE_SENSITIVE_CONTENT_NAMES or name.startswith("AECCAR")


def is_safe_remote_snapshot_basename(value: str) -> bool:
    return (
        bool(value)
        and value == value.strip()
        and value not in {".", ".."}
        and "\x00" not in value
        and "/" not in value
        and "\\" not in value
        and ":" not in value
        and ".." not in value
    )


def is_remote_potcar_summary_name(value: str) -> bool:
    return is_safe_remote_snapshot_basename(value) and value.upper() == "POTCAR"


def remote_read_path_blocker(path: str, *, remote_root: str = REMOTE_PROJECT_ROOT) -> str | None:
    raw_path = path.strip()
    raw_root = remote_root.strip()
    if not raw_root:
        return "remote_root_not_configured"
    if "\x00" in raw_path or ".." in raw_path.split("/"):
        return "remote_path_traversal_forbidden"
    if not raw_path.startswith("/") or not raw_root.startswith("/"):
        return "remote_path_outside_configured_root"
    normalized_path = posixpath.normpath(raw_path)
    normalized_root = posixpath.normpath(raw_root).rstrip("/") or "/"
    if normalized_path != normalized_root and not normalized_path.startswith(normalized_root + "/"):
        return "remote_path_outside_configured_root"
    return None


def build_guarded_remote_tail_command(
    *, path: str, lines: int, remote_root: str = REMOTE_PROJECT_ROOT
) -> str:
    script = "\n".join(
        [
            "set -u",
            "emit_probe() {",
            '  status="$1"',
            '  resolved="${2-}"',
            '  failure="${3-}"',
            '  if [ -n "$resolved" ]; then',
            '    encoded=$(printf "%s" "$resolved" | od -An -tx1 | tr -d " \\n")',
            "  else",
            '    encoded=""',
            "  fi",
            f'  printf "{REMOTE_PATH_PROBE_MARKER}|%s|%s|%s\\n" "$status" "$encoded" "$failure" >&2',
            "}",
            'if ! resolved_root=$(readlink -f -- "$1"); then',
            '  emit_probe failed "" remote_root_resolution_failed',
            "  exit 64",
            "fi",
            'if [ -e "$2" ] || [ -L "$2" ]; then',
            '  if ! resolved_path=$(readlink -f -- "$2"); then',
            '    emit_probe failed "" remote_path_resolution_failed',
            "    exit 64",
            "  fi",
            "else",
            '  parent=$(dirname -- "$2")',
            '  leaf=$(basename -- "$2")',
            '  if ! resolved_parent=$(readlink -f -- "$parent"); then',
            '    emit_probe failed "" remote_path_resolution_failed',
            "    exit 64",
            "  fi",
            '  resolved_path="$resolved_parent/$leaf"',
            "fi",
            'case "$resolved_path" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            '  *) emit_probe failed "" remote_path_root_escape; exit 65 ;;',
            "esac",
            'if [ ! -e "$resolved_path" ]; then',
            '  emit_probe missing "" remote_path_missing',
            "  exit 0",
            "fi",
            'emit_probe observed "$resolved_path" ""',
            'tail -n "$3" -- "$resolved_path"',
        ]
    )
    return (
        "bash -lc "
        + quote_linux(script)
        + " -- "
        + quote_linux_args([remote_root, path, str(lines)])
    )


def extract_remote_path_probe_marker(
    stderr: str,
) -> tuple[RemotePathProbeMarker | None, str]:
    marker_prefix = REMOTE_PATH_PROBE_MARKER + "|"
    marker_lines: list[str] = []
    retained_lines: list[str] = []
    for line in stderr.splitlines(keepends=True):
        candidate = line.rstrip("\r\n")
        if candidate.startswith(marker_prefix):
            marker_lines.append(candidate)
        else:
            retained_lines.append(line)
    cleaned_stderr = "".join(retained_lines)
    if not marker_lines:
        return None, cleaned_stderr
    if len(marker_lines) != 1:
        return (
            RemotePathProbeMarker(
                status=TransportPathStatus.FAILED,
                resolved_path=None,
                failure_class="remote_path_probe_protocol_error",
            ),
            cleaned_stderr,
        )
    try:
        _prefix, raw_status, encoded_path, failure_class = marker_lines[0].split("|", 3)
        status = TransportPathStatus(raw_status)
        if status not in {
            TransportPathStatus.OBSERVED,
            TransportPathStatus.MISSING,
            TransportPathStatus.FAILED,
        }:
            raise ValueError("unsupported remote path marker status")
        resolved_path = bytes.fromhex(encoded_path).decode("utf-8") if encoded_path else None
        if status == TransportPathStatus.OBSERVED and (resolved_path is None or failure_class):
            raise ValueError("observed remote path marker is incomplete")
        if status == TransportPathStatus.MISSING and (resolved_path or not failure_class):
            raise ValueError("missing remote path marker is inconsistent")
        if status == TransportPathStatus.FAILED and (resolved_path or not failure_class):
            raise ValueError("failed remote path marker is incomplete")
    except (UnicodeDecodeError, ValueError):
        return (
            RemotePathProbeMarker(
                status=TransportPathStatus.FAILED,
                resolved_path=None,
                failure_class="remote_path_probe_protocol_error",
            ),
            cleaned_stderr,
        )
    return (
        RemotePathProbeMarker(
            status=status,
            resolved_path=resolved_path,
            failure_class=failure_class or None,
        ),
        cleaned_stderr,
    )


def project_remote_snapshot_transport(
    payload: JsonDict,
    *,
    source_workdir: str,
    target: str | None,
    destination: Path,
    marker: RemotePathProbeMarker | None,
    materialized: bool,
    logical_name: str = "remote_snapshot_workdir",
    limitations: tuple[str, ...] = (),
) -> JsonDict:
    normalized_target = normalize_remote_target(target)
    failure_class = str(
        marker.failure_class
        if marker is not None and marker.failure_class
        else payload.get("failure_class") or "remote_path_probe_protocol_error"
    )
    if marker is not None and marker.status == TransportPathStatus.OBSERVED:
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=source_workdir,
            resolved_path=marker.resolved_path,
            local_materialization_path=str(destination.resolve()) if materialized else None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.OBSERVED,
            exists=True,
        )
    elif marker is not None and marker.status == TransportPathStatus.MISSING:
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=source_workdir,
            resolved_path=None,
            local_materialization_path=None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.MISSING,
            exists=False,
        )
    else:
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=source_workdir,
            resolved_path=None,
            local_materialization_path=None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote snapshot path observation failed",
                retryable=failure_class in {"launch_error", "timeout"},
            ),
        )
    client_workdir = str(payload.get("client_workdir") or payload.get("workdir") or PROJECT_ROOT)
    payload.pop("workdir", None)
    return project_transport_receipt(
        payload,
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.SSH_COMMAND,
        target=normalized_target,
        client_workdir=client_workdir,
        observations=(observation,),
        limitations=limitations,
    )


def run_process(
    *,
    command: list[str],
    workdir: str | None = None,
    timeout_seconds: int = 120,
    expected_outputs: list[str] | None = None,
    tool_id: str,
    env_id: str,
    side_effect_level: str,
    stdin_text: str | None = None,
    stdin_path: str | None = None,
    qualification_boundary: str = "tool execution result only",
) -> JsonDict:
    if stdin_text is not None and stdin_path is not None:
        raise ValueError("stdin_text and stdin_path are mutually exclusive")
    if not workdir:
        raise ValueError(
            "workdir is required; refusing to execute with an implicit project-root cwd"
        )
    cwd = Path(workdir)
    if not cwd.is_absolute():
        raise ValueError("workdir must be an absolute path")
    if not cwd.exists() or not cwd.is_dir():
        raise ValueError(f"workdir must be an existing directory: {cwd}")
    started = time.time()

    def finalize(payload: JsonDict) -> JsonDict:
        return project_transport_receipt(
            payload,
            operation=TransportOperation.PROCESS,
            execution_location=TransportExecutionLocation.LOCAL_PROCESS,
            transport=TransportKind.LOCAL_SUBPROCESS,
            target=None,
            client_workdir=str(cwd),
        )

    run_kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        run_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        run_kwargs["start_new_session"] = True
    try:
        with ExitStack() as stack:
            if stdin_path is not None:
                resolved_stdin_path = Path(stdin_path)
                if not resolved_stdin_path.is_absolute():
                    resolved_stdin_path = cwd / resolved_stdin_path
                run_kwargs["stdin"] = stack.enter_context(resolved_stdin_path.open("rb"))
            elif stdin_text is None:
                run_kwargs["stdin"] = subprocess.DEVNULL
            else:
                run_kwargs["stdin"] = subprocess.PIPE
            process = subprocess.Popen(command, **run_kwargs)
            try:
                stdout, stderr = process.communicate(
                    input=stdin_text.encode("utf-8") if stdin_text is not None else None,
                    timeout=timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                _kill_process_tree(process.pid)
                stdout, stderr = process.communicate()
                return finalize(
                    {
                        "status": "failed",
                        "failure_class": "timeout",
                        "tool_id": tool_id,
                        "env_id": env_id,
                        "workdir": str(cwd),
                        "command_preview": command,
                        "side_effect_level": side_effect_level,
                        "exit_code": None,
                        "stdout": _tail_text(stdout),
                        "stderr": _tail_text(stderr),
                        "duration_seconds": round(time.time() - started, 3),
                        "artifacts": [],
                        "qualification_boundary": qualification_boundary,
                        "can_promote_to_success": False,
                    }
                )
    except subprocess.TimeoutExpired as exc:
        return finalize(
            {
                "status": "failed",
                "failure_class": "timeout",
                "tool_id": tool_id,
                "env_id": env_id,
                "workdir": str(cwd),
                "command_preview": command,
                "side_effect_level": side_effect_level,
                "exit_code": None,
                "stdout": _tail_text(exc.stdout),
                "stderr": _tail_text(exc.stderr),
                "duration_seconds": round(time.time() - started, 3),
                "artifacts": [],
                "qualification_boundary": qualification_boundary,
                "can_promote_to_success": False,
            }
        )
    except OSError as exc:
        return finalize(
            {
                "status": "failed",
                "failure_class": "launch_error",
                "tool_id": tool_id,
                "env_id": env_id,
                "workdir": str(cwd),
                "command_preview": command,
                "side_effect_level": side_effect_level,
                "exit_code": None,
                "stdout": "",
                "stderr": f"{type(exc).__name__}: {exc}",
                "duration_seconds": round(time.time() - started, 3),
                "artifacts": [],
                "qualification_boundary": qualification_boundary,
                "can_promote_to_success": False,
            }
        )
    artifacts = []
    for output in expected_outputs or []:
        path = Path(output)
        if not path.is_absolute():
            path = cwd / path
        artifacts.append(
            {
                "path": str(path),
                "exists": path.exists(),
                "size": path.stat().st_size if path.exists() and path.is_file() else None,
            }
        )
    return finalize(
        {
            "status": "completed" if process.returncode == 0 else "failed",
            "failure_class": None if process.returncode == 0 else "nonzero_exit",
            "tool_id": tool_id,
            "env_id": env_id,
            "workdir": str(cwd),
            "command_preview": command,
            "side_effect_level": side_effect_level,
            "exit_code": process.returncode,
            "stdout": _tail_text(stdout),
            "stderr": _tail_text(stderr),
            "duration_seconds": round(time.time() - started, 3),
            "artifacts": artifacts,
            "qualification_boundary": qualification_boundary,
            "can_promote_to_success": False,
        }
    )


def _kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    killpg = getattr(os, "killpg", None)
    getpgid = getattr(os, "getpgid", None)
    if not callable(killpg) or not callable(getpgid):
        return
    with suppress(OSError):
        killpg(getpgid(pid), 9)


def _tail_text(value: str | bytes | None, limit: int = 20000) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")[-limit:]
    return value[-limit:]


def is_transient_ssh_disconnect(result: JsonDict) -> bool:
    return (
        result.get("status") == "failed"
        and result.get("exit_code") == 255
        and not str(result.get("stdout") or "").strip()
        and re.fullmatch(
            r"Connection (?:closed|reset) by \S+ port \d+",
            str(result.get("stderr") or "").strip(),
        )
        is not None
    )


def run_remote_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
    expected_outputs: list[str] | None = None,
    stdin_text: str | None = None,
) -> JsonDict:
    ssh_target = normalize_remote_target(target)
    result = run_process(
        command=[local_command_path("ssh"), "-x", "-T", ssh_target, remote_command],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id=tool_id,
        env_id=f"remote:{ssh_target}",
        side_effect_level=side_effect_level,
        stdin_text=stdin_text,
        qualification_boundary="remote command result only",
    )
    client_workdir = str(result.pop("workdir", PROJECT_ROOT))
    return project_transport_receipt(
        result,
        operation=TransportOperation.PROCESS,
        execution_location=TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.SSH_COMMAND,
        target=ssh_target,
        client_workdir=client_workdir,
    )


def fetch_remote_file_snapshot(
    *,
    source_workdir: str,
    filenames: list[str],
    target: str | None,
    destination: Path,
    max_file_bytes: int,
    timeout_seconds: int = 120,
    tool_id: str = "remote-file-snapshot",
    decode_total_limit_bytes: int = MAX_REMOTE_SNAPSHOT_DECODE_BYTES,
    decode_file_limit_bytes: int = MAX_REMOTE_SNAPSHOT_FILE_BYTES,
    remote_root: str | None = None,
) -> JsonDict:
    # Callers that already validated a project-scoped remote root pass it here;
    # otherwise fall back to the global CHEM_REMOTE_PROJECT_ROOT.
    effective_root = (remote_root or "").strip() or REMOTE_PROJECT_ROOT
    blocker = remote_read_path_blocker(source_workdir, remote_root=effective_root)
    if blocker:
        return project_remote_snapshot_transport(
            {
                "status": "BLOCK",
                "failure_class": "remote_read_policy",
                "blockers": [blocker],
                "source_workdir": source_workdir,
            },
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=RemotePathProbeMarker(
                status=TransportPathStatus.FAILED,
                resolved_path=None,
                failure_class=blocker,
            ),
            materialized=False,
            limitations=("transport_not_invoked_local_policy_block",),
        )
    if any(not is_safe_remote_snapshot_basename(name) for name in filenames):
        return project_remote_snapshot_transport(
            {
                "status": "BLOCK",
                "failure_class": "remote_read_policy",
                "blockers": ["remote_snapshot_filename_forbidden"],
                "source_workdir": source_workdir,
            },
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=RemotePathProbeMarker(
                status=TransportPathStatus.FAILED,
                resolved_path=None,
                failure_class="remote_snapshot_filename_forbidden",
            ),
            materialized=False,
            limitations=("transport_not_invoked_local_policy_block",),
        )
    script = build_remote_file_snapshot_script(source_workdir, filenames, max_file_bytes)
    result = run_remote_snapshot_process(
        target=target,
        remote_command="bash -lc "
        + quote_linux(script)
        + " -- "
        + quote_linux_args([effective_root, source_workdir]),
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        side_effect_level="P3_remote_read",
    )
    marker, cleaned_stderr = extract_remote_path_probe_marker(str(result.get("stderr") or ""))
    result = {**result, "stderr": cleaned_stderr}
    if result.get("status") != "completed":
        payload: JsonDict = {
            "status": result.get("status"),
            "failure_class": result.get("failure_class"),
            "stderr": cleaned_stderr,
            "exit_code": result.get("exit_code"),
            "tool_id": tool_id,
        }
        if marker is not None and marker.status == TransportPathStatus.MISSING:
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_required_workdir_missing"
            payload["blockers"] = ["remote_required_workdir_missing"]
        elif marker is not None and marker.failure_class == "remote_path_root_escape":
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_read_policy"
            payload["blockers"] = ["remote_path_root_escape"]
        return project_remote_snapshot_transport(
            payload,
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=marker,
            materialized=False,
        )
    if marker is None or marker.status != TransportPathStatus.OBSERVED:
        payload = {
            "status": "BLOCK"
            if marker is not None and marker.status == TransportPathStatus.MISSING
            else "failed",
            "failure_class": "remote_required_workdir_missing"
            if marker is not None and marker.status == TransportPathStatus.MISSING
            else marker.failure_class
            if marker is not None and marker.failure_class
            else "remote_path_probe_protocol_error",
            "stderr": cleaned_stderr,
            "exit_code": result.get("exit_code"),
            "tool_id": tool_id,
        }
        if payload["status"] == "BLOCK":
            payload["blockers"] = [payload["failure_class"]]
        return project_remote_snapshot_transport(
            payload,
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=marker,
            materialized=False,
        )
    try:
        file_metadata = decode_remote_snapshot_stdout(
            str(result.get("stdout") or ""),
            destination,
            max_total_bytes=decode_total_limit_bytes,
            max_file_bytes=decode_file_limit_bytes,
        )
    except RemoteSnapshotDecodeError as exc:
        return project_remote_snapshot_transport(
            {
                "status": "BLOCK",
                "failure_class": "remote_snapshot_protocol",
                "blockers": [exc.blocker],
                "tool_id": tool_id,
                "stderr": cleaned_stderr,
            },
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=marker,
            materialized=False,
        )
    return project_remote_snapshot_transport(
        {
            "status": "completed",
            "tool_id": result.get("tool_id"),
            "env_id": result.get("env_id"),
            "duration_seconds": result.get("duration_seconds"),
            "file_metadata": file_metadata,
            "stderr": cleaned_stderr,
            "client_workdir": result.get("client_workdir"),
        },
        source_workdir=source_workdir,
        target=target,
        destination=destination,
        marker=marker,
        materialized=True,
    )


def run_remote_snapshot_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
    stdout_limit_bytes: int = MAX_REMOTE_SNAPSHOT_STDOUT_BYTES,
    stderr_limit_bytes: int = MAX_REMOTE_SNAPSHOT_STDERR_BYTES,
    observed_at: datetime | None = None,
    preserve_stdout_bytes: bool = False,
) -> JsonDict:
    ssh_target = normalize_remote_target(target)
    # These are headless commands. Inheriting ForwardX11 from a user's SSH
    # profile can keep a channel open after stdout has completed and turn a
    # successful scheduler query into a timeout.
    command = [local_command_path("ssh"), "-x", "-T", ssh_target, remote_command]
    started = time.time()

    def finalize(payload: JsonDict) -> JsonDict:
        return project_transport_receipt(
            payload,
            operation=TransportOperation.SNAPSHOT,
            execution_location=TransportExecutionLocation.REMOTE_TARGET,
            transport=TransportKind.SSH_COMMAND,
            target=ssh_target,
            client_workdir=str(PROJECT_ROOT),
            observed_at=observed_at,
        )

    run_kwargs: dict[str, Any] = {
        "cwd": str(PROJECT_ROOT),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        run_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        run_kwargs["start_new_session"] = True
    try:
        process = subprocess.Popen(command, **run_kwargs)
    except OSError as exc:
        return finalize(
            {
                "status": "failed",
                "failure_class": "launch_error",
                "exit_code": None,
                "tool_id": tool_id,
                "env_id": f"remote:{ssh_target}",
                "command_preview": command,
                "side_effect_level": side_effect_level,
                "stdout": "",
                "stderr": f"{type(exc).__name__}: {exc}",
                "duration_seconds": round(time.time() - started, 3),
            }
        )
    overflow = threading.Event()
    stdout_state = _bounded_stream_state()
    stderr_state = _bounded_stream_state()
    readers = [
        threading.Thread(
            target=_drain_process_stream,
            args=(
                process.stdout,
                stdout_limit_bytes,
                stdout_state,
                overflow,
                process.pid,
            ),
            daemon=True,
        ),
        threading.Thread(
            target=_drain_process_stream,
            args=(
                process.stderr,
                stderr_limit_bytes,
                stderr_state,
                overflow,
                process.pid,
            ),
            daemon=True,
        ),
    ]
    for reader in readers:
        reader.start()
    timed_out = False
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_tree(process.pid)
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _kill_process_tree(process.pid)
            process.wait(timeout=5)
        for reader in readers:
            reader.join(timeout=5)
        for stream in [process.stdout, process.stderr]:
            if stream is not None:
                with suppress(OSError, ValueError):
                    stream.close()
        for reader in readers:
            reader.join(timeout=1)
    stdout = b"".join(stdout_state["chunks"])
    stderr = b"".join(stderr_state["chunks"])
    common = {
        "exit_code": process.returncode,
        "tool_id": tool_id,
        "env_id": f"remote:{ssh_target}",
        "command_preview": command,
        "side_effect_level": side_effect_level,
        "stdout": _decode_process_text(stdout),
        "stderr": _decode_process_text(stderr),
        "stdout_truncated": bool(stdout_state["truncated"]),
        "stderr_truncated": bool(stderr_state["truncated"]),
        "duration_seconds": round(time.time() - started, 3),
    }
    if preserve_stdout_bytes:
        common["_stdout_bytes"] = stdout
    if timed_out:
        return finalize({"status": "failed", "failure_class": "timeout", **common})
    if overflow.is_set():
        return finalize(
            {
                "status": "BLOCK",
                "failure_class": "snapshot_output_limit_exceeded",
                "blockers": ["remote_snapshot_transport_limit_exceeded"],
                **common,
            }
        )
    return finalize(
        {
            "status": "completed" if process.returncode == 0 else "failed",
            "failure_class": None if process.returncode == 0 else "nonzero_exit",
            **common,
        }
    )


def _bounded_stream_state() -> JsonDict:
    return {"chunks": [], "bytes_seen": 0, "truncated": False}


def _drain_process_stream(
    stream: Any,
    limit_bytes: int,
    state: JsonDict,
    overflow: threading.Event,
    process_id: int,
) -> None:
    if stream is None:
        return
    try:
        read_chunk = getattr(stream, "read1", stream.read)
        while True:
            chunk = read_chunk(65_536)
            if not chunk:
                break
            remaining = max(0, limit_bytes - int(state["bytes_seen"]))
            if remaining:
                state["chunks"].append(chunk[:remaining])
            state["bytes_seen"] = int(state["bytes_seen"]) + len(chunk)
            if int(state["bytes_seen"]) > limit_bytes:
                state["truncated"] = True
                if not overflow.is_set():
                    overflow.set()
                    _kill_process_tree(process_id)
    except (OSError, ValueError):
        return


def build_remote_file_snapshot_script(
    source_workdir: str, filenames: list[str], max_file_bytes: int
) -> str:
    del source_workdir
    if any(not is_safe_remote_snapshot_basename(name) for name in filenames):
        raise ValueError("snapshot filenames must be fixed basenames")
    files = " ".join(quote_linux(name) for name in filenames)
    return "\n".join(
        [
            "set -u",
            "emit_probe() {",
            '  status="$1"',
            '  resolved="${2-}"',
            '  failure="${3-}"',
            '  if [ -n "$resolved" ]; then',
            '    encoded=$(printf "%s" "$resolved" | od -An -tx1 | tr -d " \\n")',
            "  else",
            '    encoded=""',
            "  fi",
            f'  printf "{REMOTE_PATH_PROBE_MARKER}|%s|%s|%s\\n" "$status" "$encoded" "$failure" >&2',
            "}",
            'if ! resolved_root=$(readlink -f -- "$1"); then',
            '  emit_probe failed "" remote_root_resolution_failed',
            "  exit 64",
            "fi",
            'if ! resolved_workdir=$(readlink -f -- "$2"); then',
            '  emit_probe failed "" remote_path_resolution_failed',
            "  exit 64",
            "fi",
            'case "$resolved_workdir" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            '  *) emit_probe failed "" remote_path_root_escape; exit 65 ;;',
            "esac",
            'if [ ! -d "$resolved_workdir" ]; then',
            '  emit_probe missing "" remote_workdir_missing',
            "  exit 66",
            "fi",
            'emit_probe observed "$resolved_workdir" ""',
            'cd -- "$resolved_workdir"',
            f"for f in {files}; do",
            '  if [ -f "$f" ]; then',
            '    size=$(stat -c %s -- "$f" 2>/dev/null || wc -c < "$f")',
            '    sha256=$(sha256sum -- "$f" | cut -d " " -f 1)',
            '    normalized_name=$(printf "%s" "$f" | tr "[:lower:]" "[:upper:]")',
            '    case "$normalized_name" in',
            "      POTCAR)",
            '        echo "__CHEM_FILE_META__|$f|$size|metadata_only|$sha256"',
            '        dataset_end_count=$(grep -Eic "^[[:space:]]*End of Dataset[[:space:]]*$" "$f" || true)',
            '        printf "__CHEM_POTCAR_META__|dataset_end_count|%s\\n" "$dataset_end_count"',
            '        echo "__CHEM_FILE_SUMMARY__|$f"',
            "        grep -E '^[[:space:]]*(VRHFIN|TITEL)[[:space:]]*=' \"$f\" | base64",
            "        echo '__CHEM_ENDSUMMARY__'",
            "        continue",
            "        ;;",
            "      WAVECAR|CHGCAR|AECCAR*|LOCPOT)",
            '        echo "__CHEM_FILE_META__|$f|$size|metadata_only|$sha256"',
            "        continue",
            "        ;;",
            "    esac",
            f'    if [ "$size" -le {max_file_bytes} ]; then',
            '      echo "__CHEM_FILE_META__|$f|$size|present|$sha256"',
            '      echo "__CHEM_FILE__|$f|$size"',
            '      base64 -- "$f"',
            "      echo '__CHEM_ENDFILE__'",
            "    else",
            '      echo "__CHEM_FILE_META__|$f|$size|oversized|$sha256"',
            '      case "$f" in',
            "        POSCAR|CONTCAR|KPOINTS|INCAR)",
            '          echo "__CHEM_FILE__|$f|$size"',
            '          base64 -- "$f"',
            "          echo '__CHEM_ENDFILE__'",
            "          ;;",
            "        OUTCAR|OUTCAR-|OSZICAR|vasp.err|*.out|*.log)",
            '          tail_size="$size"',
            '          if [ "$tail_size" -gt 200000 ]; then tail_size=200000; fi',
            '          tail_sha256=$(tail -c "$tail_size" -- "$f" | sha256sum | cut -d " " -f 1)',
            '          echo "__CHEM_FILE_META__|$f.tail|$tail_size|present|$tail_sha256"',
            '          echo "__CHEM_FILE__|$f.tail|$tail_size"',
            '          tail -c "$tail_size" -- "$f" | base64',
            "          echo '__CHEM_ENDFILE__'",
            "          ;;",
            "      esac",
            "    fi",
            "  fi",
            "done",
        ]
    )


def decode_remote_snapshot_stdout(
    stdout: str,
    destination: Path,
    *,
    max_total_bytes: int = MAX_REMOTE_SNAPSHOT_DECODE_BYTES,
    max_file_bytes: int = MAX_REMOTE_SNAPSHOT_FILE_BYTES,
) -> JsonDict:
    if len(stdout.encode("utf-8")) > max_total_bytes:
        raise RemoteSnapshotDecodeError("remote_snapshot_total_limit_exceeded")
    current_name: str | None = None
    current_lines: list[str] = []
    current_declared_size: int | None = None
    current_encoded_size = 0
    summary_name: str | None = None
    summary_lines: list[str] = []
    summary_size = 0
    metadata: JsonDict = {}
    bodies: dict[str, bytes] = {}
    for line in stdout.splitlines():
        if line.startswith("__CHEM_POTCAR_META__|"):
            parts = line.split("|", 2)
            potcar_metadata = metadata.get("POTCAR")
            if (
                len(parts) != 3
                or parts[1] != "dataset_end_count"
                or not parts[2].isdigit()
                or int(parts[2]) > 10000
                or not isinstance(potcar_metadata, dict)
                or potcar_metadata.get("reason") != "metadata_only"
                or "dataset_end_count" in potcar_metadata
                or current_name is not None
                or summary_name is not None
            ):
                raise RemoteSnapshotDecodeError("remote_snapshot_potcar_meta_invalid")
            potcar_metadata["dataset_end_count"] = int(parts[2])
            continue
        if line.startswith("__CHEM_FILE_META__|"):
            if current_name is not None or summary_name is not None:
                raise RemoteSnapshotDecodeError("remote_snapshot_frame_nesting_invalid")
            parts = line.split("|", 4)
            if len(parts) != 5 or not is_safe_remote_snapshot_basename(parts[1]):
                raise RemoteSnapshotDecodeError("remote_snapshot_meta_invalid")
            _tag, name, size, reason = parts[:4]
            sha256 = parts[4]
            if (
                not size.isdigit()
                or int(size) < 0
                or reason not in REMOTE_SNAPSHOT_META_REASONS
                or re.fullmatch(r"[0-9a-fA-F]{64}", sha256) is None
                or name in metadata
            ):
                raise RemoteSnapshotDecodeError("remote_snapshot_meta_invalid")
            if is_remote_sensitive_content_name(name) and reason != "metadata_only":
                raise RemoteSnapshotDecodeError("remote_snapshot_sensitive_meta_invalid")
            metadata[name] = {
                "exists": True,
                "size": int(size),
                "fetched": False,
                "reason": reason,
                "sha256": sha256.lower(),
            }
            continue
        if line.startswith("__CHEM_FILE_SUMMARY__|"):
            name = line.split("|", 1)[1]
            summary_metadata = metadata.get(name)
            if (
                current_name is not None
                or summary_name is not None
                or not is_remote_potcar_summary_name(name)
                or not isinstance(summary_metadata, dict)
                or summary_metadata.get("reason") != "metadata_only"
            ):
                raise RemoteSnapshotDecodeError("remote_snapshot_summary_frame_invalid")
            summary_name = name
            summary_lines = []
            summary_size = 0
            continue
        if line == "__CHEM_ENDSUMMARY__":
            if summary_name is None:
                raise RemoteSnapshotDecodeError("remote_snapshot_summary_frame_invalid")
            try:
                decoded = base64.b64decode("".join(summary_lines), validate=True)
                summary = decoded.decode("utf-8")
            except (UnicodeDecodeError, ValueError) as exc:
                raise RemoteSnapshotDecodeError("remote_snapshot_summary_body_invalid") from exc
            if len(decoded) > MAX_REMOTE_POTCAR_SUMMARY_BYTES:
                raise RemoteSnapshotDecodeError("remote_snapshot_summary_limit_exceeded")
            safe_lines = [
                item
                for item in summary.splitlines()
                if re.fullmatch(r"\s*(?:VRHFIN|TITEL)\s*=\s*[^\r\n]*", item)
            ]
            if safe_lines:
                metadata[summary_name]["summary"] = safe_lines
            summary_name = None
            summary_lines = []
            summary_size = 0
            continue
        if line.startswith("__CHEM_FILE__|"):
            if current_name is not None or summary_name is not None:
                raise RemoteSnapshotDecodeError("remote_snapshot_frame_nesting_invalid")
            parts = line.split("|", 2)
            if (
                len(parts) != 3
                or not is_safe_remote_snapshot_basename(parts[1])
                or not parts[2].isdigit()
            ):
                raise RemoteSnapshotDecodeError("remote_snapshot_file_frame_invalid")
            current_name = parts[1]
            current_declared_size = int(parts[2])
            current_lines = []
            current_encoded_size = 0
            if current_declared_size > max_file_bytes:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_limit_exceeded")
            if is_remote_sensitive_content_name(current_name):
                raise RemoteSnapshotDecodeError("remote_snapshot_sensitive_body_forbidden")
            if current_name in bodies:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_frame_invalid")
            body_metadata = metadata.get(current_name)
            if not isinstance(body_metadata, dict):
                raise RemoteSnapshotDecodeError("remote_snapshot_file_meta_missing")
            if body_metadata.get("size") != current_declared_size or body_metadata.get(
                "reason"
            ) not in {"present", "oversized"}:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_integrity_mismatch")
            continue
        if line == "__CHEM_ENDFILE__":
            if current_name is None or current_declared_size is None:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_frame_invalid")
            try:
                data = base64.b64decode("".join(current_lines), validate=True)
            except ValueError as exc:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_body_invalid") from exc
            digest = hashlib.sha256(data).hexdigest()
            if len(data) != current_declared_size:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_size_mismatch")
            body_metadata = metadata[current_name]
            if body_metadata.get("sha256") != digest:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_integrity_mismatch")
            bodies[current_name] = data
            current_name = None
            current_declared_size = None
            current_lines = []
            current_encoded_size = 0
            continue
        if current_name:
            encoded_line = line.strip()
            current_encoded_size += len(encoded_line)
            max_encoded_size = ((max_file_bytes + 2) // 3) * 4
            if current_encoded_size > max_encoded_size:
                raise RemoteSnapshotDecodeError("remote_snapshot_file_limit_exceeded")
            current_lines.append(encoded_line)
        elif summary_name:
            summary_size += len(line)
            if summary_size > MAX_REMOTE_POTCAR_SUMMARY_BYTES * 2:
                raise RemoteSnapshotDecodeError("remote_snapshot_summary_limit_exceeded")
            summary_lines.append(line.strip())
    if current_name is not None or summary_name is not None:
        raise RemoteSnapshotDecodeError("remote_snapshot_frame_unclosed")
    if any(
        item.get("reason") == "present" and name not in bodies
        for name, item in metadata.items()
        if isinstance(item, dict)
    ):
        raise RemoteSnapshotDecodeError("remote_snapshot_file_body_missing")
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in bodies.items():
        (destination / name).write_bytes(data)
        metadata[name]["fetched"] = True
        metadata[name]["reason"] = "fetched"
    return metadata


def _decode_process_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
