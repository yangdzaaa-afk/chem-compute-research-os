from __future__ import annotations

import base64
import hashlib
import json
import os
import posixpath
import re
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

JsonDict = dict[str, Any]
ToolHandler = Callable[[JsonDict], Any]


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
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[2]
).resolve()
B_DRIVE_RUNTIME_ROOT = Path(os.environ.get("CHEM_COMPUTE_RUNTIME_ROOT", r"B:\Chem_Compute"))
B_DRIVE_TOOLS_BIN = B_DRIVE_RUNTIME_ROOT / ".tools" / "bin"
B_DRIVE_MAIN_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_MAIN_PYTHON",
        str(B_DRIVE_RUNTIME_ROOT / ".venv-main" / "Scripts" / "python.exe"),
    )
)
B_DRIVE_MAIN_SCRIPTS = B_DRIVE_MAIN_PYTHON.parent
B_DRIVE_DEFECTS_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_DEFECTS_PYTHON",
        str(B_DRIVE_RUNTIME_ROOT / ".venvs" / "defects" / "Scripts" / "python.exe"),
    )
)
B_DRIVE_MD_POST_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_MD_POST_PYTHON",
        str(B_DRIVE_RUNTIME_ROOT / ".venvs" / "md-post" / "Scripts" / "python.exe"),
    )
)
B_DRIVE_PYPROCAR_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_PYPROCAR_PYTHON",
        str(B_DRIVE_RUNTIME_ROOT / ".venvs" / "pyprocar" / "Scripts" / "python.exe"),
    )
)
B_DRIVE_PYPROCAR_SCRIPTS = B_DRIVE_PYPROCAR_PYTHON.parent
DEFAULT_DESIGN_ROOT = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树")
DEFAULT_AUDIT_ROOT = DEFAULT_DESIGN_ROOT / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22"
REMOTE_PROFILE_ID = "yzw-cluster"
REMOTE_DEFAULT_TARGET = os.environ.get("CHEM_REMOTE_YZW_SSH_TARGET", REMOTE_PROFILE_ID)
REMOTE_TARGET_ALIASES = {"default": REMOTE_DEFAULT_TARGET, REMOTE_PROFILE_ID: REMOTE_DEFAULT_TARGET}
REMOTE_PROJECT_ROOT = os.environ.get("CHEM_REMOTE_PROJECT_ROOT", "/home/gengzi/yzw")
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


def normalize_remote_target(target: str | None) -> str:
    text = optional_string(target)
    if not text:
        return REMOTE_DEFAULT_TARGET
    return REMOTE_TARGET_ALIASES.get(text, text)


def read_audit_text(filename: str, *, max_chars: int = 30000) -> str:
    path = DEFAULT_AUDIT_ROOT / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def local_command_path(tool_id: str) -> str:
    key = tool_id.lower()
    commands_path = DEFAULT_AUDIT_ROOT / "windows-commands.json"
    if commands_path.exists():
        for row in json.loads(commands_path.read_text(encoding="utf-8")):
            if str(row.get("name", "")).lower() == key and row.get("found") and row.get("source"):
                return str(row["source"])
    wrappers_path = DEFAULT_AUDIT_ROOT / "chem-tools-bin.json"
    if wrappers_path.exists():
        for row in json.loads(wrappers_path.read_text(encoding="utf-8")):
            if Path(str(row.get("Name", ""))).stem.lower() == key and row.get("FullName"):
                return str(row["FullName"])
    return tool_id


def quote_linux(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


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
            "set -eu",
            'resolved_root=$(readlink -f -- "$1") || exit 64',
            'resolved_path=$(readlink -f -- "$2") || exit 64',
            'case "$resolved_path" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            "  *) echo remote_path_root_escape >&2; exit 65 ;;",
            "esac",
            'tail -n "$3" -- "$resolved_path"',
        ]
    )
    return (
        "bash -lc "
        + quote_linux(script)
        + " -- "
        + quote_linux_args([remote_root, path, str(lines)])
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
    cwd = Path(workdir) if workdir else PROJECT_ROOT
    started = time.time()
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
                return {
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
    except subprocess.TimeoutExpired as exc:
        return {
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
    except OSError as exc:
        return {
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
    return {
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


def _kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    with suppress(OSError):
        os.killpg(os.getpgid(pid), 9)


def _tail_text(value: str | bytes | None, limit: int = 20000) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")[-limit:]
    return value[-limit:]


def run_remote_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
) -> JsonDict:
    ssh_target = normalize_remote_target(target)
    return run_process(
        command=[local_command_path("ssh"), ssh_target, remote_command],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        env_id=f"remote:{ssh_target}",
        side_effect_level=side_effect_level,
        qualification_boundary="remote command result only",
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
) -> JsonDict:
    blocker = remote_read_path_blocker(source_workdir)
    if blocker:
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": [blocker],
            "source_workdir": source_workdir,
        }
    if any(not is_safe_remote_snapshot_basename(name) for name in filenames):
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": ["remote_snapshot_filename_forbidden"],
            "source_workdir": source_workdir,
        }
    script = build_remote_file_snapshot_script(source_workdir, filenames, max_file_bytes)
    result = run_remote_snapshot_process(
        target=target,
        remote_command="bash -lc "
        + quote_linux(script)
        + " -- "
        + quote_linux_args([REMOTE_PROJECT_ROOT, source_workdir]),
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        side_effect_level="P3_remote_read",
    )
    if result.get("status") != "completed":
        return {
            "status": result.get("status"),
            "failure_class": result.get("failure_class"),
            "stderr": result.get("stderr"),
            "exit_code": result.get("exit_code"),
            "tool_id": tool_id,
            "target": normalize_remote_target(target),
        }
    try:
        file_metadata = decode_remote_snapshot_stdout(
            str(result.get("stdout") or ""),
            destination,
            max_total_bytes=decode_total_limit_bytes,
            max_file_bytes=decode_file_limit_bytes,
        )
    except RemoteSnapshotDecodeError as exc:
        return {
            "status": "BLOCK",
            "failure_class": "remote_snapshot_protocol",
            "blockers": [exc.blocker],
            "tool_id": tool_id,
            "target": normalize_remote_target(target),
        }
    return {
        "status": "completed",
        "tool_id": result.get("tool_id"),
        "env_id": result.get("env_id"),
        "target": normalize_remote_target(target),
        "duration_seconds": result.get("duration_seconds"),
        "file_metadata": file_metadata,
    }


def run_remote_snapshot_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
    stdout_limit_bytes: int = MAX_REMOTE_SNAPSHOT_STDOUT_BYTES,
    stderr_limit_bytes: int = MAX_REMOTE_SNAPSHOT_STDERR_BYTES,
) -> JsonDict:
    ssh_target = normalize_remote_target(target)
    command = [local_command_path("ssh"), ssh_target, remote_command]
    started = time.time()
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
        return {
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
    if timed_out:
        return {"status": "failed", "failure_class": "timeout", **common}
    if overflow.is_set():
        return {
            "status": "BLOCK",
            "failure_class": "snapshot_output_limit_exceeded",
            "blockers": ["remote_snapshot_transport_limit_exceeded"],
            **common,
        }
    return {
        "status": "completed" if process.returncode == 0 else "failed",
        "failure_class": None if process.returncode == 0 else "nonzero_exit",
        **common,
    }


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
            "set -eu",
            'resolved_root=$(readlink -f -- "$1") || exit 64',
            'resolved_workdir=$(readlink -f -- "$2") || exit 64',
            'case "$resolved_workdir" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            "  *) echo remote_path_root_escape >&2; exit 65 ;;",
            "esac",
            'cd -- "$resolved_workdir"',
            f"for f in {files}; do",
            '  if [ -f "$f" ]; then',
            '    size=$(stat -c %s -- "$f" 2>/dev/null || wc -c < "$f")',
            '    sha256=$(sha256sum -- "$f" | cut -d " " -f 1)',
            '    normalized_name=$(printf "%s" "$f" | tr "[:lower:]" "[:upper:]")',
            '    case "$normalized_name" in',
            "      POTCAR)",
            '        echo "__CHEM_FILE_META__|$f|$size|metadata_only|$sha256"',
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
            "        OUTCAR|OSZICAR|vasp.err|*.out|*.log)",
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
