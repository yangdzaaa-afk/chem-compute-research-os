"""Default MCP process and scheduler ports, composed without the startup module."""
from __future__ import annotations

from datetime import datetime

from chem_mcp_shared import JsonDict
from mcp_process import resolve_remote_shell_path as _resolve_remote_shell_path
from mcp_process import run_process
from mcp_process import run_remote_process as _run_remote_process
from mcp_scheduler import remote_scheduler as _remote_scheduler
from mcp_scheduler import remote_tail_file as _remote_tail_file


def run_remote_process(
    *, target: str | None, remote_command: str, timeout_seconds: int,
    expected_outputs: list[str], tool_id: str, side_effect_level: str,
    stdin_text: str | None = None, observed_at: datetime | None = None,
) -> JsonDict:
    return _run_remote_process(
        target=target, remote_command=remote_command, timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs, tool_id=tool_id, side_effect_level=side_effect_level,
        stdin_text=stdin_text, observed_at=observed_at, process_executor=run_process,
    )


def resolve_remote_shell_path(target, path, *, timeout_seconds=120):
    return _resolve_remote_shell_path(
        target, path, timeout_seconds=timeout_seconds,
        process_executor=run_process, remote_executor=run_remote_process,
    )


def remote_scheduler(arguments):
    return _remote_scheduler(
        arguments,
        process_executor=run_process, remote_executor=run_remote_process,
    )


def remote_tail_file(arguments):
    return _remote_tail_file(
        arguments, process_executor=run_process, remote_executor=run_remote_process,
    )
