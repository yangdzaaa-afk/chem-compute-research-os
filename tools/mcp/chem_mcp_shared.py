from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Callable
from contextlib import suppress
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


PROJECT_ROOT = Path(os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[2]).resolve()
DEFAULT_DESIGN_ROOT = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树")
DEFAULT_AUDIT_ROOT = (
    DEFAULT_DESIGN_ROOT / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22"
)
REMOTE_PROFILE_ID = "yzw-cluster"
REMOTE_DEFAULT_TARGET = os.environ.get("CHEM_REMOTE_YZW_SSH_TARGET", REMOTE_PROFILE_ID)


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
    qualification_boundary: str = "tool execution result only",
) -> JsonDict:
    cwd = Path(workdir) if workdir else PROJECT_ROOT
    started = time.time()
    run_kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        run_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    if stdin_text is None:
        run_kwargs["stdin"] = subprocess.DEVNULL
    else:
        run_kwargs["stdin"] = subprocess.PIPE
    try:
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
        os.kill(pid, 9)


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
    ssh_target = target or REMOTE_DEFAULT_TARGET
    return run_process(
        command=[local_command_path("ssh"), ssh_target, remote_command],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        env_id=f"remote:{ssh_target}",
        side_effect_level=side_effect_level,
        qualification_boundary="remote command result only",
    )
