"""Daily Gaussian submission using bounded input audits and project authorization."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import uuid
from pathlib import Path, PurePosixPath

from chem_mcp_shared import JsonDict, fetch_remote_file_snapshot, run_remote_process
from daily_execution import submit_daily_script

from servers import gaussian, remote_cluster
from servers.authorization import (
    parse_walltime_seconds,
    record_project_execution,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)


def _memory_mb(value: str) -> int:
    match = re.fullmatch(r"(\d+)([KMGT])B?", value.strip(), re.I)
    return (
        int(int(match[1]) * {"K": 1 / 1024, "M": 1, "G": 1024, "T": 1048576}[match[2].upper()])
        if match
        else 0
    )


def _input_checks(text: str, resources: JsonDict) -> tuple[JsonDict, list[str], list[str]]:
    audit = gaussian.toolkit.audit_input_text({"text": text})
    blockers = list(audit.get("blockers") or [])
    directives: dict[str, str] = {}
    for line in text.splitlines():
        if line.strip().startswith("%"):
            match = re.fullmatch(r"\s*%([A-Za-z0-9_]+)\s*=\s*(.+?)\s*", line)
            if not match or match[1].lower() in directives:
                blockers.append("invalid_or_duplicate_link0")
            else:
                directives[match[1].lower()] = match[2]
    if set(directives) - {"nprocshared", "mem", "chk"}:
        blockers.append("daily_unsupported_link0_use_specialized_path")
    if directives.get("nprocshared") != str(resources["ntasks"]):
        blockers.append("link0_cpu_mismatch")
    if not re.fullmatch(r"\d+[KMGT]B", directives.get("mem", ""), re.I):
        blockers.append("gaussian_memory_requires_byte_unit")
    if not _memory_mb(directives.get("mem", "")) or _memory_mb(directives["mem"]) != _memory_mb(
        str(resources["mem"])
    ):
        blockers.append("link0_memory_mismatch")
    checkpoint = directives.get("chk")
    if checkpoint and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.chk", checkpoint, re.I):
        blockers.append("checkpoint_must_be_task_local_basename")
    if re.search(
        r"--link1--|\bexternal\s*=|\b(?:geom|guess)\s*=\s*(?:\(\s*)?(?:check|allcheck|read)",
        text,
        re.I,
    ) or any(line.strip().startswith("@") for line in text.splitlines()):
        blockers.append("daily_external_or_restart_input_requires_specialized_path")
    lines = text.splitlines()
    route: list[str] = []
    for line in lines:
        if line.strip().startswith("#") or route:
            if not line.strip():
                break
            route.append(line)
    if re.search(r"\boutput\b", " ".join(route), re.I):
        blockers.append("daily_explicit_output_requires_specialized_path")
    charge_index = next(
        (index for index, line in enumerate(lines) if re.fullmatch(r"\s*-?\d+\s+\d+\s*", line)),
        None,
    )
    geometry: list[str] = []
    if charge_index is not None:
        charge, multiplicity = map(int, lines[charge_index].split())
        if multiplicity < 1:
            blockers.append("invalid_multiplicity")
        spin = gaussian.toolkit.audit_charge_multiplicity(
            {"charge": charge, "multiplicity": multiplicity}
        )
        blockers.extend(spin.get("blockers") or [])
        for line in lines[charge_index + 1 :]:
            if not line.strip():
                break
            geometry.append(line)
    if (
        not geometry
        or gaussian.toolkit.gaussian_cartesian_atom_count(text) != len(geometry)
        or any(
            len(line.split()) != 4
            or not all(gaussian.toolkit.token_is_float(token) for token in line.split()[1:])
            for line in geometry
        )
    ):
        blockers.append("daily_explicit_cartesian_geometry_required")
    if any(
        len(line.split()) == 4 and gaussian.toolkit.token_is_int(line.split()[1])
        for line in geometry
    ):
        blockers.append("gaussian_cartesian_first_coordinate_requires_float")
        audit["geometry_hint"] = (
            "Gaussian can interpret an integer first coordinate as a freeze flag. "
            "Use an explicit floating-point coordinate such as 0.0 or 1e-3; the input was not rewritten."
        )
    return audit, blockers, [checkpoint] if checkpoint else []


def daily_gaussian_request_blockers(arguments: JsonDict) -> list[str]:
    """Check the existing daily request contract before input creation or upload."""
    blockers: list[str] = []
    dry_run = arguments.get("dry_run", True)
    target = str(arguments.get("target") or "")
    workdir = str(arguments.get("workdir") or "")
    root = str(arguments.get("remote_root") or os.environ.get("CHEM_REMOTE_PROJECT_ROOT") or "")
    name = str(arguments.get("input_file") or "")
    resources = dict(arguments.get("resources") or {})
    module = str(arguments.get("module") or os.environ.get("CHEM_COMPUTE_GAUSSIAN_MODULE") or "")
    executable = str(
        arguments.get("executable") or os.environ.get("CHEM_COMPUTE_GAUSSIAN_EXECUTABLE") or "g16"
    )
    if not isinstance(dry_run, bool):
        blockers.append("dry_run_must_be_boolean")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", target):
        blockers.append("explicit_remote_target_required")
    if (
        any(
            not path.startswith("/")
            or ".." in PurePosixPath(path).parts
            or any(c in path for c in "\r\n\x00")
            for path in (root, workdir)
        )
        or root == "/"
        or not workdir.startswith(root.rstrip("/") + "/")
    ):
        blockers.append("remote_workdir_outside_project_root")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:gjf|com)", name, re.I):
        blockers.append("explicit_input_basename_required")
    if resources.get("nodes") != 1 or isinstance(resources.get("nodes"), bool):
        blockers.append("gaussian_requires_one_explicit_node")
    if (
        not isinstance(resources.get("ntasks"), int)
        or isinstance(resources.get("ntasks"), bool)
        or resources["ntasks"] < 1
    ):
        blockers.append("explicit_ntasks_required")
    if not re.fullmatch(
        r"\d+:\d{2}:\d{2}", str(resources.get("walltime") or "")
    ) or not parse_walltime_seconds(str(resources.get("walltime") or "")):
        blockers.append("explicit_walltime_required")
    if not _memory_mb(str(resources.get("mem") or "")):
        blockers.append("explicit_memory_required")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", str(resources.get("partition") or "")):
        blockers.append("explicit_partition_required")
    if (module and not re.fullmatch(r"[A-Za-z0-9_./+-]+", module)) or not re.fullmatch(
        r"[A-Za-z0-9_./+-]+", executable
    ):
        blockers.append("invalid_module_or_executable")
    if not dry_run and any(key.startswith("fixture_") for key in arguments):
        blockers.append("fixture_execution_forbidden")
    return blockers


def daily_gaussian_submit(arguments: JsonDict) -> JsonDict:
    """Preview or submit a single, fresh Gaussian input without research paperwork."""
    dry_run = arguments.get("dry_run", True)
    result: JsonDict = {
        "status": "BLOCK",
        "blockers": [],
        "can_submit": False,
        "submission_attempted": False,
        "submission_performed": False,
        "publication_ready": False,
        "can_release_claim": False,
        "evidence_ceiling": "engineering_execution_only",
        "side_effect_level": "P0_readonly",
    }
    blockers = result["blockers"]
    target = str(arguments.get("target") or "")
    workdir = str(arguments.get("workdir") or "")
    root = str(arguments.get("remote_root") or os.environ.get("CHEM_REMOTE_PROJECT_ROOT") or "")
    name = str(arguments.get("input_file") or "")
    resources = dict(arguments.get("resources") or {})
    module = str(arguments.get("module") or os.environ.get("CHEM_COMPUTE_GAUSSIAN_MODULE") or "")
    executable = str(
        arguments.get("executable") or os.environ.get("CHEM_COMPUTE_GAUSSIAN_EXECUTABLE") or "g16"
    )
    blockers.extend(daily_gaussian_request_blockers(arguments))
    if blockers:
        return result
    log_name = Path(name).stem + ".log"
    if not dry_run:
        if arguments.get("project_lease_path"):
            authorization = validate_project_lease_scope(
                arguments,
                target=target,
                engine="gaussian",
                operation="submit",
                remote_paths=[workdir],
                resources=resources,
            )
        else:
            authorization = validate_authorization_ticket_scope(
                ticket_path=str(arguments.get("authorization_ticket_path") or ""),
                command_candidates=["submit_canonical_slurm"],
                target=target,
                remote_paths=[workdir],
                resources=resources,
                expected_artifacts=[log_name],
            )
        result["authorization"] = authorization
        if authorization.get("status") != "authorized":
            blockers.extend(authorization.get("blockers") or ["authorization_ticket_required"])
            return result
    with tempfile.TemporaryDirectory(prefix="chem_gaussian_daily_") as temp:
        fetched = fetch_remote_file_snapshot(
            source_workdir=workdir,
            filenames=[name],
            target=target,
            destination=Path(temp),
            max_file_bytes=2_000_000,
            remote_root=root or None,
        )
        result["input_readback"] = fetched
        path = Path(temp) / name
        if fetched.get("status") != "completed" or not path.is_file():
            blockers.append("gaussian_input_readback_failed")
            return result
        raw = path.read_bytes()
        expected_identity = arguments.get("expected_input_identity")
        if expected_identity is not None and (
            not isinstance(expected_identity, dict)
            or set(expected_identity) != {name}
            or not isinstance(expected_identity.get(name), dict)
            or expected_identity[name].get("sha256") != hashlib.sha256(raw).hexdigest()
        ):
            blockers.append("gaussian_prepared_input_identity_mismatch")
            return result
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            blockers.append("gaussian_input_not_utf8")
            return result
        audit, input_blockers, checkpoints = _input_checks(text, resources)
        result["input_audit"] = audit
        blockers.extend(input_blockers)
    queue = remote_cluster.remote_slurm_queue({"target": target})
    result["queue"] = queue
    if (queue.get("execution") or {}).get("status") != "completed":
        blockers.append("scheduler_observation_failed")
    elif any(
        str(job.get("workdir") or "").rstrip("/") == workdir.rstrip("/")
        and str(job.get("state") or "").upper()
        in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING", "R", "PD"}
        for job in queue.get("jobs") or []
    ):
        blockers.append("existing_active_job_same_workdir")
    if blockers:
        return result
    script = gaussian.render_gaussian_batch_sbatch(
        task_name=Path(name).stem,
        input_file=name,
        partition=str(resources["partition"]),
        node=None,
        cpus=resources["ntasks"],
        mem=f"{_memory_mb(str(resources['mem']))}M",
        scratch_root=workdir + "/.scratch",
    )
    script = script.replace("#SBATCH --exclusive\n", f"#SBATCH --time={resources['walltime']}\n")
    script = script.replace(
        "set -euo pipefail",
        "set -euo pipefail\nset -o noclobber" + (f"\nmodule load {module}" if module else ""),
    )
    script = script.replace("\ng16 <", f"\n{executable} <")
    script = script.replace(
        'mkdir -p "$GAUSS_SCRDIR"',
        'test ! -L .scratch\nmkdir -p -- "$GAUSS_SCRDIR"\n'
        'scratch=$(readlink -f -- "$GAUSS_SCRDIR")\n'
        'case "$scratch" in "$path"/.scratch/*) ;; *) echo SCRATCH_OUTSIDE_TASK >&2; exit 68;; esac',
    )
    result.update(
        {
            "status": "planned",
            "can_submit": True,
            "input_identity": {
                name: {"sha256": hashlib.sha256(raw).hexdigest(), "byte_size": len(raw)}
            },
            "slurm_script": script,
            "workdir": workdir,
            "target": target,
            "resources": resources,
        }
    )
    if not dry_run:
        execution_record_args = None
        if arguments.get("project_lease_path"):
            authorization = validate_project_lease_scope(
                arguments,
                target=target,
                engine="gaussian",
                operation="submit",
                remote_paths=[workdir],
                resources=resources,
            )
            result["authorization"] = authorization
            if authorization.get("status") != "authorized":
                blockers.extend(authorization.get("blockers") or ["project_lease_required"])
                result.update({"status": "BLOCK", "can_submit": False})
                return result
            execution_record_args = {
                "project_lease_path": authorization.get("lease_path"),
                "lease_id": authorization.get("lease_id"),
                "project_root": arguments.get("project_root"),
                "target": target,
                "engine": "gaussian",
                "operation": "submit",
                "action": "submit_canonical_gaussian_task",
                "task_path": workdir,
                "remote_paths": [workdir],
                "resources": resources,
                "run_id": str(arguments.get("run_id") or f"gaussian.submit.{uuid.uuid4().hex}"),
            }
            started = record_project_execution(
                {**execution_record_args, "event": "started", "status": "started"}
            )
            if started.get("status") != "ok":
                result["authorization"] = started
                blockers.extend(started.get("blockers") or ["project_lease_required"])
                result.update({"status": "BLOCK", "can_submit": False})
                return result
        try:
            submission = submit_daily_script(
                target=target,
                workdir=workdir,
                remote_root=root,
                script=script,
                input_hashes={name: hashlib.sha256(raw).hexdigest()},
                protected_outputs=[log_name, *checkpoints, "stdout", "stderr"],
                protected_symlink_paths=(".scratch",),
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
                executor=run_remote_process,
            )
        except Exception as error:
            if execution_record_args is not None:
                record_project_execution(
                    {
                        **execution_record_args,
                        "event": "failed",
                        "status": "failed",
                        "result_summary": f"submission_error:{type(error).__name__}",
                    }
                )
            raise
        result.update(submission)
        if execution_record_args is not None:
            event = "completed" if submission.get("submission_performed") else "failed"
            result["execution_record"] = record_project_execution(
                {
                    **execution_record_args,
                    "event": event,
                    "status": submission.get("status") or "failed",
                    "job_id": submission.get("job_id"),
                    "job_ids": submission.get("job_ids") or (
                        [str(submission["job_id"])] if submission.get("job_id") else []
                    ),
                    "result_summary": submission.get("status"),
                }
            )
    return result
