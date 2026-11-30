"""Existing VASPKIT and VTST local WSL and SSH execution adaptation."""
from __future__ import annotations

import posixpath
import re
from pathlib import Path

from chem_compute_vasp.vaspkit_runtime import (
    LOCAL_VASPKIT_ANALYSIS_INPUTS,
    LOCAL_VASPKIT_INTERACTIVE_TASKS,
    LOCAL_VASPKIT_STRUCTURE_INPUTS,
    LOCAL_VASPKIT_SUMMARY_TASKS,
    local_vaspkit_task_id,
    run_local_vaspkit,
)
from chem_mcp_shared import (
    JsonDict,
)
from mcp_execution_ports import run_remote_process
from mcp_operation_values import classify_tool_side_effect as classify_tool_side_effect
from mcp_operation_values import quote_linux as quote_linux
from mcp_operation_values import quote_linux_args as quote_linux_args
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_process import run_process
from mcp_runtime_inventory import local_tool_registry as local_tool_registry
from mcp_vaspkit_analysis import (
    _run_small_local_vaspkit_analysis as _run_small_local_vaspkit_analysis,
)
from mcp_wsl_runtime import wsl_command_line as wsl_command_line


def is_dangerous_remote_command(command: str) -> bool:
    lowered = command.lower()
    forbidden = [
        "rm -rf",
        "scancel",
        "qdel",
        "pkill",
        "killall",
        "shutdown",
        "reboot",
        "mkfs",
        "dd ",
    ]
    return any(token in lowered for token in forbidden)


def run_backend_command_with_input(
    *,
    backend: str,
    executable: str,
    args: list[str],
    stdin_text: str | None,
    workdir: str | None,
    target: str | None,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
    tty: bool = False,
) -> JsonDict:
    normalized = backend.lower()
    if tty and normalized != "remote" and (
        normalized != "local-wrapper" or tool_id != "vaspkit"
        or local_vaspkit_task_id(args, stdin_text) not in LOCAL_VASPKIT_INTERACTIVE_TASKS
    ):
        raise ValueError("tty requires remote execution or a local VASPKIT interactive task")
    if normalized == "wsl":
        command = wsl_command_line(executable=executable, args=args, workdir=workdir)
        return run_process(
            command=command,
            workdir=str(PROJECT_ROOT),
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id=tool_id,
            env_id="wsl",
            side_effect_level=classify_tool_side_effect(tool_id),
            stdin_text=stdin_text,
            qualification_boundary="VASPKIT/VTST WSL result only; not VASP completion, NEB proof, or final scientific success",
        )
    if normalized == "remote":
        lines = ["set -e"]
        if workdir:
            lines.append(f"cd {quote_linux(workdir)}")
        command = quote_linux_args([executable, *args])
        if tty:
            command = quote_linux_args(
                ["script", "-qefc", f"stty -echo && exec {command}", "/dev/null"]
            )
        output_marker = "__CHEM_REMOTE_EXPECTED_OUTPUTS__"
        if expected_outputs:
            # The SSH client runs in PROJECT_ROOT. Observe files before leaving the remote shell.
            lines.extend(
                [
                    "run_status=0",
                    f"{command} || run_status=$?",
                    f'printf "\\n{output_marker}\\n%s\\n" "$PWD" >&2',
                    f"for output in {quote_linux_args(expected_outputs)}; do",
                    '  if [ -f "$output" ]; then',
                    '    size=$(stat -Lc %s -- "$output" 2>/dev/null || '
                    'stat -Lf %z -- "$output" 2>/dev/null) || size=present',
                    '    digest=$(sha256sum -- "$output" 2>/dev/null | cut -d " " -f 1 || true)',
                    '    printf "%s|%s\\n" "$size" "$digest" >&2',
                    '  elif [ -e "$output" ]; then',
                    '    printf "present\\n" >&2',
                    "  else",
                    '    printf "missing\\n" >&2',
                    "  fi",
                    "done",
                    'exit "$run_status"',
                ]
            )
        else:
            lines.append(command)
        remote_command = "bash -lc " + quote_linux("\n".join(lines))
        result = run_remote_process(
            target=target,
            remote_command=remote_command,
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id=tool_id,
            side_effect_level=classify_tool_side_effect(tool_id),
            stdin_text=stdin_text,
        )
        if expected_outputs:
            stderr, separator, receipt = result["stderr"].rpartition(f"\n{output_marker}\n")
            rows = receipt.splitlines()
            if (
                separator
                and len(rows) == 1 + len(expected_outputs)
                and posixpath.isabs(rows[0])
                and all(
                    value in {"missing", "present"}
                    or (value.split("|", 1)[0].isascii() and value.split("|", 1)[0].isdigit())
                    for value in rows[1:]
                )
            ):
                remote_workdir, *observed = rows
                result["stderr"] = stderr
                result["artifacts"] = [
                    {
                        "path": posixpath.normpath(posixpath.join(remote_workdir, output)),
                        "exists": value != "missing",
                        "size": int(value.split("|", 1)[0])
                        if value.split("|", 1)[0].isascii() and value.split("|", 1)[0].isdigit()
                        else None,
                        **(
                            {"sha256": value.split("|", 1)[1]}
                            if "|" in value and re.fullmatch(r"[a-f0-9]{64}", value.split("|", 1)[1])
                            else {}
                        ),
                    }
                    for output, value in zip(expected_outputs, observed, strict=True)
                ]
                result["artifact_check_status"] = (
                    "missing" if "missing" in observed else "observed"
                )
            else:
                result["artifact_check_status"] = "unavailable"
        return result
    if normalized == "local-wrapper":
        if tool_id == "vaspkit":
            task_id = local_vaspkit_task_id(args, stdin_text)
            if (
                task_id in LOCAL_VASPKIT_ANALYSIS_INPUTS
                or task_id in LOCAL_VASPKIT_STRUCTURE_INPUTS
                or task_id in LOCAL_VASPKIT_SUMMARY_TASKS
            ):
                source = Path(workdir or "").expanduser()
                if source.is_absolute():
                    source = source.resolve()
                return _run_small_local_vaspkit_analysis(
                    task_id=task_id,
                    source=source,
                    destination=source,
                    args=args,
                    timeout_seconds=timeout_seconds,
                    expected_outputs=expected_outputs,
                    stdin_text=stdin_text,
                    executable=executable,
                )
            return run_local_vaspkit(
                args=args,
                workdir=workdir,
                timeout_seconds=timeout_seconds,
                expected_outputs=expected_outputs,
                stdin_text=stdin_text,
                executable=executable,
            )
        candidate = Path(executable).expanduser()
        if candidate.name != executable:
            command_path = str(candidate)
        else:
            wrapper_id = candidate.stem.lower()
            command_path = str(local_tool_registry().get(wrapper_id, {}).get("command") or executable)
        result = run_process(
            command=[command_path, *args],
            workdir=workdir,
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id=tool_id,
            env_id="local-wrapper",
            side_effect_level=classify_tool_side_effect(tool_id),
            stdin_text=stdin_text,
            qualification_boundary="local wrapper VASPKIT/VTST result only; not final scientific success",
        )
        if expected_outputs:
            missing = [
                artifact["path"]
                for artifact in result["artifacts"]
                if not artifact["exists"] or artifact["size"] == 0
            ]
            result["artifact_check_status"] = "missing" if missing else "observed"
            if missing:
                result.update(status="failed", blockers=["expected_outputs_missing_or_empty"])
        return result
    raise ValueError("backend must be one of: wsl, remote, local-wrapper")
