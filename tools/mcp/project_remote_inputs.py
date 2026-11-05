"""Daily input staging over the existing project lease and remote executor."""

from __future__ import annotations

import base64
import hashlib
import re
import uuid
from pathlib import Path, PurePosixPath

from chem_mcp_shared import quote_linux
from servers.authorization import (
    authorization_record_execution,
    issue_project_operation_ticket,
    project_authorization_scope,
)


def scoped_paths(arguments, *paths):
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
    arguments,
    executor,
    command,
    *,
    paths,
    operation="prepare",
    engine="vasp",
    action="daily_vasp_prepare",
):
    """Reuse project permission and log before calling the existing transport."""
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
            run_id="prepare." + uuid.uuid4().hex,
            command=action,
        )
        started = authorization_record_execution({**record, "status": "started"})
        if started.get("status") != "ok":
            return started
        result = executor(
            target=arguments["target"],
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=120,
            tool_id=action,
            side_effect_level="P4_remote_write",
            expected_outputs=[],
        )
        result["execution_record"] = authorization_record_execution(
            {**record, "status": result["status"]}
        )
        return result


def stage_new_remote_files(arguments, executor, files, *, engine, action):
    """Write bounded local bytes into a fresh remote directory and verify identity."""
    workdir = str(arguments.get("remote_workdir") or "")
    root = scoped_paths(arguments, workdir)
    project = Path(arguments["project_root"]).resolve()
    writes, expected = [], {}
    if not files:
        raise ValueError("local_input_files_required")
    for name, source in files.items():
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name):
            raise ValueError("input_basename_invalid")
        path = Path(source)
        if path.is_symlink() or not path.resolve().is_relative_to(project):
            raise ValueError("local_input_outside_project")
        if not path.is_file() or not 0 < path.stat().st_size <= 2_000_000:
            raise ValueError("local_input_missing_or_unsafe")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        expected[name] = digest
        destination = quote_linux(workdir + "/" + name)
        encoded = quote_linux(base64.b64encode(data).decode("ascii"))
        writes.extend(
            [
                f"printf %s {encoded} | base64 --decode > {destination}",
                f"printf '%s  %s\\n' {quote_linux(digest)} {destination} | sha256sum --status -c -",
            ]
        )
    command = "\n".join(
        [
            "set -euo pipefail",
            # A new project's root may not exist yet; create only the declared
            # root. The task workdir below stays a fresh, non-overwriting mkdir.
            f"mkdir -p -- {quote_linux(root)}",
            f"root=$(readlink -f -- {quote_linux(root)})",
            f"path=$(readlink -m -- {quote_linux(workdir)})",
            'case "$path" in "$root"/*) ;; *) exit 64;; esac',
            f"mkdir -- {quote_linux(workdir)}",
            "set -o noclobber",
            *writes,
            f"cd -- {quote_linux(workdir)}",
            "sha256sum -- " + " ".join(quote_linux(name) for name in files),
        ]
    )
    if arguments.get("execute") is not True:
        return {"status": "planned", "readback_verified": False}
    execution = mutation(
        arguments, executor, command, paths=[workdir], engine=engine, action=action
    )
    actual = {}
    for line in str(execution.get("stdout") or "").splitlines():
        digest, sep, name = line.partition("  ")
        if sep and name in expected and re.fullmatch(r"[a-f0-9]{64}", digest):
            actual[name] = digest
    verified = execution.get("status") == "completed" and actual == expected
    return {
        "status": "prepared" if verified else "blocked",
        "readback_verified": verified,
        "input_identity": {
            name: {"sha256": digest, "snapshot_path": str(files[name])}
            for name, digest in expected.items()
        }
        if verified
        else {},
        "execution": execution,
        "blockers": []
        if verified
        else [*(execution.get("blockers") or []), "remote_input_staging_not_verified"],
    }
