"""Daily input staging over the existing project lease and remote executor."""

from __future__ import annotations

import base64
import hashlib
import re
import uuid
from pathlib import Path, PurePosixPath
from typing import Any

from chem_compute_core.runtime_support import quote_linux

from chem_compute_ops.project_authorization import (
    authorization_record_execution,
    issue_project_operation_ticket,
    project_authorization_scope,
    record_project_execution,
    validate_project_lease_scope,
)


def scoped_paths(arguments: dict[str, Any], *paths: Any) -> Any:
    root = str(arguments.get("remote_root") or "")
    target = str(arguments.get("target") or "")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", target):
        raise ValueError("explicit_remote_target_required")
    if not root.startswith("/") or root == "/" or ".." in PurePosixPath(root).parts:
        raise ValueError("remote_root_invalid")
    for path in paths:
        if (
            not str(path).startswith(root.rstrip("/") + "/")
            or any(c in str(path) for c in "\x00\n\r")
            or ".." in PurePosixPath(path).parts
        ):
            raise ValueError("remote_path_outside_project")
    return root


def mutation(
    arguments: dict[str, Any],
    executor: Any,
    command: Any,
    *,
    paths: Any,
    operation: str="prepare",
    engine: str="vasp",
    action: str="daily_vasp_prepare",
) -> Any:
    """Validate the project lease and append correlated events around transport."""
    resources = arguments.get("resources")
    if resources is not None and not isinstance(resources, dict):
        return {
            "status": "blocked",
            "blockers": ["authorization_resource_scope_invalid"],
        }
    run_id = str(arguments.get("run_id") or ("prepare." + uuid.uuid4().hex))
    transport = {"remote_command": "bash -lc " + quote_linux(command)}
    if arguments.get("_stream_remote_script") is True or len(command.encode("utf-8")) > 64 * 1024:
        # Scientific input bundles often exceed the SSH argv limit. The same
        # fixed guarded operation can consume stdin without changing its scope.
        transport = {"remote_command": "bash -s", "stdin_text": command}
    # Explicit project leases use the immutable project authorization and
    # correlated execution log. Direct legacy callers retain ticket support.
    if arguments.get("project_lease_path") or arguments.get("lease_id"):
        lease = validate_project_lease_scope(
            arguments,
            target=arguments["target"],
            engine=engine,
            operation=operation,
            remote_paths=list(paths),
            resources=resources or {},
        )
        if lease.get("status") != "authorized":
            return lease
        record_arguments = {
            **arguments,
            "project_lease_path": lease.get("lease_path")
            or arguments.get("project_lease_path"),
            "lease_id": lease.get("lease_id") or arguments.get("lease_id"),
            "run_id": run_id,
            "operation": operation,
            "action": action,
            "engine": engine,
            "target": arguments["target"],
            "remote_paths": list(paths),
            "resources": resources or {},
            "task_path": arguments.get("remote_workdir")
            or arguments.get("workdir")
            or arguments.get("task_path"),
        }
        started = record_project_execution({**record_arguments, "event": "started"})
        if started.get("status") != "ok":
            return started
        try:
            result = executor(
                target=arguments["target"],
                **transport,
                timeout_seconds=120,
                tool_id=action,
                side_effect_level="P4_remote_write",
                expected_outputs=[],
            )
        except Exception as error:
            result = {
                "status": "failed",
                "blockers": ["remote_execution_failed"],
                "error_type": type(error).__name__,
            }
        event = "completed" if result.get("status") == "completed" else "failed"
        result["execution_record"] = record_project_execution(
            {
                **record_arguments,
                "event": event,
                "status": result.get("status"),
                "result_summary": str(
                    result.get("stderr") or result.get("error_type") or ""
                )[-1000:]
                or None,
            }
        )
        return result
    with project_authorization_scope(arguments.get("project_root")):
        ticket = issue_project_operation_ticket(
            arguments,
            action=action,
            engine=engine,
            operation=operation,
            target=arguments["target"],
            remote_paths=paths,
            command_candidates=[action],
        )
        if ticket.get("status") != "authorized":
            return ticket
        record = dict(
            ticket_path=ticket["ticket_path"],
            target=arguments["target"],
            run_id=run_id,
            command=action,
        )
        started = authorization_record_execution({**record, "status": "started"})
        if started.get("status") != "ok":
            return started
        result = executor(
            target=arguments["target"],
            **transport,
            timeout_seconds=120,
            tool_id=action,
            side_effect_level="P4_remote_write",
            expected_outputs=[],
        )
        result["execution_record"] = authorization_record_execution(
            {**record, "status": result.get("status")}
        )
        return result


def stage_new_remote_files(arguments: dict[str, Any], executor: Any, files: Any, *, engine: Any, action: Any) -> Any:
    """Stage bounded inputs or safely reuse an exact existing input directory."""
    workdir = str(arguments.get("remote_workdir") or "")
    root = scoped_paths(arguments, workdir)
    from chem_compute_ops.project_layout import remote_directory_commands, run_path

    run_path(root, workdir, remote=True)
    project = Path(arguments["project_root"]).resolve()
    writes, expected = [], {}
    local_cache: dict[Path, tuple[bytes, str, int]] = {}
    if not files:
        raise ValueError("local_input_files_required")
    for name, source in files.items():
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name):
            raise ValueError("input_basename_invalid")
        path = Path(source)
        if path.is_symlink() or not path.resolve().is_relative_to(project):
            raise ValueError("local_input_outside_project")
        max_file_bytes = int(arguments.get("max_input_file_bytes") or 2_000_000)
        if not 1 <= max_file_bytes <= 128_000_000:
            raise ValueError("local_input_byte_budget_invalid")
        if not path.is_file() or not 0 < path.stat().st_size <= max_file_bytes:
            raise ValueError("local_input_missing_or_unsafe")
        resolved = path.resolve()
        cached = local_cache.get(resolved)
        if cached is None:
            data = path.read_bytes()
            cached = (data, hashlib.sha256(data).hexdigest(), len(data))
            local_cache[resolved] = cached
        data, digest, size = cached
        expected[name] = {"sha256": digest, "size": size}
        destination = quote_linux(workdir + "/" + name)
        encoded = quote_linux(base64.b64encode(data).decode("ascii"))
        writes.append(f"printf %s {encoded} | base64 --decode > {destination}")

    expected_paths = "|".join(
        quote_linux(workdir + "/" + name) for name in expected
    )
    existing_checks = [
        (
            f"if [ -L {quote_linux(workdir + '/' + name)} ] || "
            f"[ ! -f {quote_linux(workdir + '/' + name)} ]; then exit 67; fi"
        )
        for name in expected
    ]
    existing_summaries, new_summaries = [], []
    for name, identity in expected.items():
        remote_path = quote_linux(workdir + "/" + name)
        expected_size = quote_linux(str(identity["size"]))
        expected_digest = quote_linux(str(identity["sha256"]))
        summary = [
            f"size=$(wc -c < {remote_path})",
            "size=${size//[[:space:]]/}",
            f"digest=$(sha256sum -- {remote_path})",
            "digest=${digest%% *}",
            (
                "printf '__CHEM_INPUT__\\t%s\\t%s\\t%s\\n' "
                f"{quote_linux(name)} \"$size\" \"$digest\""
            ),
        ]
        existing_summaries.extend(
            [
                *summary[:4],
                (
                    f"[ \"$size\" = {expected_size} ] && "
                    f"[ \"$digest\" = {expected_digest} ] || exit 68"
                ),
                summary[4],
            ]
        )
        new_summaries.extend(summary)

    command = "\n".join(
        [
            "set -euo pipefail",
            "unset GLOBIGNORE",
            # Resolve the declared root before writing and require the canonical
            # workdir to remain below it. The file guards reject symlink swaps.
            f"candidate={quote_linux(workdir)}",
            'while [ "$candidate" != / ]; do',
            '  [ -L "$candidate" ] && exit 65',
            '  candidate=${candidate%/*}',
            '  [ -n "$candidate" ] || candidate=/',
            "done",
            f"mkdir -p -- {quote_linux(root)}",
            f"root=$(readlink -f -- {quote_linux(root)})",
            *remote_directory_commands(root),
            f"path=$(readlink -m -- {quote_linux(workdir)})",
            'case "$path" in "$root"/*) ;; *) exit 64;; esac',
            f"[ \"$path\" = {quote_linux(workdir)} ] || exit 68",
            f"if [ -L {quote_linux(workdir)} ]; then exit 65; fi",
            f"if [ -e {quote_linux(workdir)} ]; then",
            f"  [ -d {quote_linux(workdir)} ] || exit 65",
            (
                f"  for entry in {quote_linux(workdir)}/* "
                f"{quote_linux(workdir)}/.[!.]* {quote_linux(workdir)}/..?*; do"
            ),
            '    [ -e "$entry" ] || [ -L "$entry" ] || continue',
            f'    case "$entry" in {expected_paths}) ;; *) exit 66;; esac',
            "  done",
            *["  " + check for check in existing_checks],
            *["  " + line for line in existing_summaries],
            "  printf '__CHEM_INPUT_REUSED__ 1\\n'",
            "else",
            f"  mkdir -- {quote_linux(workdir)}",
            "  set -o noclobber",
            *["  " + write for write in writes],
            *new_summaries,
            "  printf '__CHEM_INPUT_REUSED__ 0\\n'",
            "fi",
        ]
    )
    if arguments.get("execute") is not True:
        return {"status": "planned", "readback_verified": False}
    execution = mutation(
        arguments, executor, command, paths=[root, workdir], engine=engine, action=action
    )
    actual = {}
    malformed = False
    for line in str(execution.get("stdout") or "").splitlines():
        if not line.startswith("__CHEM_INPUT__"):
            continue
        prefix, sep, payload = line.partition("\t")
        fields = payload.split("\t") if sep else []
        if prefix != "__CHEM_INPUT__" or len(fields) != 3:
            malformed = True
            continue
        name, size_text, digest = fields
        if (
            name not in expected
            or name in actual
            or not size_text.isdigit()
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
        ):
            malformed = True
            continue
        actual[name] = {"sha256": digest, "size": int(size_text)}
    record = execution.get("execution_record") or {}
    verified = (
        execution.get("status") == "completed"
        and record.get("status") == "ok"
        and not malformed
        and actual == expected
    )
    return {
        "status": "prepared" if verified else "blocked",
        "readback_verified": verified,
        "input_identity": {
            name: {
                "sha256": identity["sha256"],
                "size": identity["size"],
                "snapshot_path": str(files[name]),
            }
            for name, identity in expected.items()
        }
        if verified
        else {},
        "execution": execution,
        "transfer_summary": {
            "planned_files": len(expected),
            "transferred_files": 0 if "__CHEM_INPUT_REUSED__ 1" in str(execution.get("stdout") or "") else len(expected) if verified else None,
            "transferred_bytes": 0 if "__CHEM_INPUT_REUSED__ 1" in str(execution.get("stdout") or "") else sum(item["size"] for item in expected.values()) if verified else None,
            "reused_files": len(expected) if "__CHEM_INPUT_REUSED__ 1" in str(execution.get("stdout") or "") else 0,
            "temporary_cleanup": "not_needed",
        },
        "blockers": []
        if verified
        else [*(execution.get("blockers") or []), "remote_input_staging_not_verified"],
    }
