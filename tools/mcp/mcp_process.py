"""MCP process receipts and SSH invocation; no engine interpretation."""

from __future__ import annotations

import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportOperation,
)
from chem_mcp_shared import JsonDict, project_transport_receipt
from mcp_operation_values import local_command_path, normalize_remote_target, quote_linux
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT


def run_remote_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
    side_effect_level: str,
    stdin_text: str | None = None,
    observed_at: datetime | None = None,
    process_executor,
) -> JsonDict:
    ssh_target = normalize_remote_target(target)
    result = process_executor(
        command=[local_command_path("ssh"), "-x", "-T", ssh_target, remote_command],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id=tool_id,
        env_id=f"remote:{ssh_target}",
        side_effect_level=side_effect_level,
        stdin_text=stdin_text,
        qualification_boundary="remote command result only; not product authorization or final scientific success",
    )
    client_workdir = str(result.pop("workdir", PROJECT_ROOT))
    return project_transport_receipt(
        result,
        operation=TransportOperation.PROCESS,
        execution_location=TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.SSH_COMMAND,
        target=ssh_target,
        client_workdir=client_workdir,
        observed_at=observed_at,
    )


def resolve_remote_shell_path(
    target: str | None, path: str, *, timeout_seconds: int = 120, process_executor, remote_executor
) -> JsonDict:
    script = "\n".join(
        [
            f"path={quote_linux(path)}",
            'path="${path/#\\$HOME/$HOME}"',
            'path="${path/#\\~/$HOME}"',
            'path="${path//\\$USER/$USER}"',
            'printf "%s\\n" "$path"',
        ]
    )
    result = remote_executor(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-resolve-shell-path",
        side_effect_level="P0_readonly",
    )
    lines = [line.strip() for line in str(result.get("stdout") or "").splitlines() if line.strip()]
    return {**result, "path": lines[-1] if lines else None}


def run_process(
    *,
    command: list[str],
    workdir: str | None,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
    env_id: str,
    side_effect_level: str,
    stdin_text: str | None = None,
    qualification_boundary: str = "local tool execution result only; not final scientific success",
) -> JsonDict:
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
    run_kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "text": True,
        "capture_output": True,
        "timeout": timeout_seconds,
        "check": False,
    }
    if stdin_text is None:
        run_kwargs["stdin"] = subprocess.DEVNULL
    else:
        run_kwargs["input"] = stdin_text
    completed = subprocess.run(command, **run_kwargs)
    artifacts = []
    for output in expected_outputs:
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
        "status": "completed" if completed.returncode == 0 else "failed",
        "tool_id": tool_id,
        "env_id": env_id,
        "workdir": str(cwd),
        "command_preview": command,
        "side_effect_level": side_effect_level,
        "authorization_ref": None,
        "exit_code": completed.returncode,
        "stdout": completed.stdout[-20000:],
        "stderr": completed.stderr[-20000:],
        "duration_seconds": round(time.time() - started, 3),
        "artifacts": artifacts,
        "qualification_boundary": qualification_boundary,
        "can_promote_to_success": False,
    }
