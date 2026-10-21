"""Small daily-use boundaries composed over existing project authorization."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from chem_mcp_shared import JsonDict, optional_string, quote_linux
from servers.authorization import AuthorizationTicketRootPolicyError, resolve_project_root


def daily_automation_mode(arguments):
    from chem_compute_core.execution_mode import (
        ExecutionMode,
        active_execution_mode,
        configured_execution_mode,
        normalize_execution_mode,
    )

    mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    if mode is ExecutionMode.CONTROLLED:
        raise ValueError("controlled_daily_automation_not_supported")
    return mode.value


def call_with_output_guard(handler: Callable[..., JsonDict], arguments: JsonDict) -> JsonDict:
    """Render single-file outputs privately, then publish with atomic no-clobber semantics."""
    raw = arguments.get("output_path")
    if not raw:
        return handler(arguments)
    destination = Path(str(raw)).expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        return {"status": "BLOCK", "blockers": ["local_output_exists"]}
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".chem-output-", dir=destination.parent))
    staged = staging / destination.name
    result = handler({**arguments, "output_path": str(staged)})
    status = str(result.get("status", "")).lower()
    if (
        staged.is_file()
        and not staged.is_symlink()
        and status not in {"block", "blocked", "failed", "error", "invalid"}
    ):
        try:
            os.link(staged, destination)
        except FileExistsError:
            return {
                "status": "BLOCK",
                "blockers": ["local_output_exists"],
                "staged_output": str(staged),
            }

        def remap(value):
            if isinstance(value, dict):
                return {key: remap(item) for key, item in value.items()}
            if isinstance(value, list):
                return [remap(item) for item in value]
            return str(destination) if value == str(staged) else value

        result = remap(result)
        shutil.rmtree(staging)
    elif not any(staging.iterdir()):
        staging.rmdir()
    return result


def local_output_block(tool: str, arguments: JsonDict) -> JsonDict | None:
    """Check known input writers before any directory creation or file write."""
    paths: list[Path] = []
    if tool == "vasp_input_bundle_compile" and arguments.get("write") is True:
        workdir = Path(str(arguments["workdir"]))
        paths = [workdir / name for name in ("INCAR", "KPOINTS", "runbook.md")]
        for field, name in (("poscar_path", "POSCAR"), ("potcar_path", "POTCAR")):
            source = Path(str(arguments.get(field) or workdir / name))
            if source.resolve() != (workdir / name).resolve():
                paths.append(workdir / name)
    elif arguments.get("output_path"):
        paths = [Path(str(arguments["output_path"]))]
    if not paths:
        return None
    try:
        project = resolve_project_root(optional_string(arguments.get("project_root")))
    except AuthorizationTicketRootPolicyError as exc:
        return {"status": "BLOCK", "blockers": [exc.code]}
    for path in paths:
        resolved = path.resolve()
        if not resolved.is_relative_to(project):
            return {"status": "BLOCK", "blockers": ["local_output_outside_project"]}
        if path.exists() or path.is_symlink():
            return {
                "status": "BLOCK",
                "blockers": ["local_output_exists"],
                "message": "Use a new task/output path; daily input generation never overwrites files.",
            }
    return None


def daily_input_guard(
    remote_root, workdir, input_hashes, protected_outputs, protected_symlink_paths=()
):
    return [
        "set -euo pipefail",
        f"root=$(readlink -f -- {quote_linux(remote_root)})",
        f"path=$(readlink -f -- {quote_linux(workdir)})",
        'case "$path" in "$root"/*) ;; *) exit 64;; esac',
        'cd -- "$path"',
        *[
            f"test ! -e {quote_linux(name)}; test ! -L {quote_linux(name)}"
            for name in protected_outputs
        ],
        *[
            f"test ! -L {quote_linux(name)}; test -s {quote_linux(name)}; printf '%s  %s\\n' {quote_linux(digest)} {quote_linux(name)} | sha256sum --status -c -"
            for name, digest in input_hashes.items()
        ],
        *[f"test ! -L {quote_linux(name)}" for name in protected_symlink_paths],
    ]


def submit_daily_script(
    *,
    target: str,
    workdir: str,
    remote_root: str,
    script: str,
    input_hashes: dict[str, str],
    protected_outputs: list[str],
    protected_symlink_paths: tuple[str, ...] = (),
    timeout_seconds: int,
    executor: Callable[..., JsonDict],
    maximum_project_nodes: int | None = None,
    requested_nodes: int = 1,
    scheduler_dependency: str = "",
    pre_submit_guard: tuple[str, ...] = (),
) -> JsonDict:
    """Atomically reserve a fresh workdir and submit without replacing any output."""
    input_guard = [
        "set -euo pipefail",
        f"root=$(readlink -f -- {quote_linux(remote_root)})",
        f"path=$(readlink -f -- {quote_linux(workdir)})",
        'case "$path" in "$root"/*) ;; *) echo REMOTE_PATH_OUTSIDE_ROOT >&2; exit 64;; esac',
        'cd -- "$path"',
        *[
            f"{{ test ! -e {quote_linux(name)} && test ! -L {quote_linux(name)}; }} || {{ echo EXISTING_OUTPUT >&2; exit 66; }}"
            for name in protected_outputs
        ],
        *[
            f"test ! -L {quote_linux(name)}; test -s {quote_linux(name)}; printf '%s  %s\\n' {quote_linux(digest)} {quote_linux(name)} | sha256sum --status -c -"
            for name, digest in input_hashes.items()
        ],
        *[
            f"test ! -L {quote_linux(name)} || {{ echo UNSAFE_SYMLINK >&2; exit 67; }}"
            for name in protected_symlink_paths
        ],
    ]
    # Queue waiting must not turn a previously checked input into an unchecked run.
    startup = "set -euo pipefail\n" + "\n".join(input_guard) + "\n"
    if "set -euo pipefail\n" not in script:
        raise ValueError("daily submission script lacks the startup guard marker")
    script = script.replace("set -euo pipefail\n", startup, 1)
    from chem_compute_core.slurm_queue import project_queue_guard, validate_dependency

    validate_dependency(scheduler_dependency)
    queue_guard = (
        project_queue_guard(remote_root, maximum_project_nodes, requested_nodes)
        if maximum_project_nodes is not None
        else ["project_dependency=''"]
    )
    guard = [
        *input_guard,
        *queue_guard,
        *pre_submit_guard,
        f"path=$(readlink -f -- {quote_linux(workdir)})",
        'cd -- "$path"',
        f"dependency={quote_linux(scheduler_dependency)}",
        'if test -n "$project_dependency"; then dependency="${dependency:+$dependency,}$project_dependency"; fi',
        'sbatch_args=(--parsable --chdir="$path"); if test -n "$dependency"; then sbatch_args+=("--dependency=$dependency" "--kill-on-invalid-dep=yes"); fi',
        "mkdir -- .chem-compute-daily-submit.lock || { echo SUBMISSION_ALREADY_ATTEMPTED >&2; exit 65; }",
        f'job=$(printf %s {quote_linux(script)} | sbatch "${{sbatch_args[@]}}")',
        'printf "%s\\n" "$job" > .chem-compute-daily-submit.lock/job-id',
        'printf "%s\\n" "$job"',
    ]
    execution = executor(
        target=target,
        remote_command="bash -lc " + quote_linux("\n".join(guard)),
        timeout_seconds=timeout_seconds,
        tool_id="sbatch",
        side_effect_level="P5_remote_scheduler_write",
    )
    match = re.fullmatch(r"([0-9]+)(?:;[^\s]+)?", str(execution.get("stdout") or "").strip())
    submitted = execution.get("status") == "completed" and match is not None
    return {
        "status": "submitted" if submitted else "BLOCK",
        "slurm_script": script,
        "execution": execution,
        "submission_attempted": True,
        "submission_performed": submitted,
        "job_id": match.group(1) if submitted else None,
        "can_submit": submitted,
        "side_effect_level": "P5_remote_scheduler_write",
        "blockers": []
        if submitted
        else ["submission_not_confirmed_check_remote_lock_before_retry"],
    }
