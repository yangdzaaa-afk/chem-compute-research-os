"""Gaussian observation over existing execution ports."""
from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import JsonDict, gaussian_module_probe_command, parse_gaussian_module_probe
from mcp_execution_ports import (
    remote_scheduler,
    remote_tail_file,
    resolve_remote_shell_path,
    run_remote_process,
)
from mcp_gaussian_contracts import gaussian_remote_boundary, validate_gaussian_authorization
from mcp_loader import get_remote_cluster_handlers as get_remote_cluster_handlers
from mcp_operation_values import normalize_remote_path_text as normalize_remote_path_text
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import positive_int as positive_int
from mcp_operation_values import quote_linux as quote_linux
from mcp_operation_values import quote_linux_args as quote_linux_args


def remote_gaussian_status(arguments: JsonDict) -> JsonDict:
    remote_cluster_handlers = get_remote_cluster_handlers()
    if arguments.get("fixture_stdout"):
        rows = remote_cluster_handlers.parse_squeue_rows(str(arguments["fixture_stdout"]))
        return gaussian_remote_boundary(
            {"jobs": rows, "execution": {"status": "fixture"}},
            status="ok",
            scheduler_completed=None,
            side_effect_level="P3_remote_probe",
        )
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    if job_ids:
        return remote_cluster_handlers.remote_job_detail(arguments)
    job_name = optional_string(arguments.get("job_name"))
    args = ["-h", "-o", "%i|%P|%j|%u|%T|%M|%D|%R|%Z"]
    if job_name:
        args.extend(["--name", job_name])
    result = remote_scheduler(
        {
            "target": arguments.get("target"),
            "scheduler_command": "squeue",
            "args": args,
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
        }
    )
    jobs = remote_cluster_handlers.parse_squeue_rows(str(result.get("stdout") or ""))
    return gaussian_remote_boundary(
        {"jobs": jobs, "execution": result},
        status="ok" if result.get("status") == "completed" else "BLOCK",
        scheduler_completed=None,
        side_effect_level="P3_remote_probe",
    )


def remote_gaussian_tail_log(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    lines = int(arguments.get("lines") or 200)
    log_path = str(arguments["log_path"])
    if backend == "local":
        path = Path(log_path).resolve()
        if not path.exists():
            return gaussian_remote_boundary(
                {"blockers": ["missing_input"], "log_path": str(path)},
                status="BLOCK",
                side_effect_level="P0_readonly",
            )
        text_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        return gaussian_remote_boundary(
            {"log_path": str(path), "lines": text_lines},
            status="ok",
            side_effect_level="P0_readonly",
        )
    result = remote_tail_file(arguments | {"path": log_path, "lines": lines})
    return gaussian_remote_boundary(
        {
            "log_path": log_path,
            "execution": result,
            "lines": str(result.get("stdout") or "").splitlines(),
        },
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P3_remote_read",
    )


def remote_cancel_own_gaussian_job(arguments: JsonDict) -> JsonDict:
    scheduler = str(arguments.get("scheduler") or "slurm").lower()
    command = "scancel" if scheduler == "slurm" else "qdel"
    resources = dict(arguments.get("resources") or {})
    result = remote_scheduler(
        {
            "target": arguments.get("target"),
            "scheduler_command": command,
            "args": [str(arguments["job_id"])],
            "workdir": arguments.get("remote_workdir"),
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
            "resources": resources,
            "authorization_ticket": arguments.get("authorization_ticket"),
            "authorization_ticket_path": arguments.get("authorization_ticket_path"),
            "project_lease_path": arguments.get("project_lease_path"),
            "lease_id": arguments.get("lease_id"),
            "project_operation": arguments.get("project_operation"),
            "project_engine": "gaussian",
            "project_root": arguments.get("project_root"),
        }
    )
    return gaussian_remote_boundary(
        {
            "scheduler": scheduler,
            "job_id": str(arguments["job_id"]),
            "execution": result,
            "authorization": result.get("authorization"),
            "blockers": list(result.get("blockers") or []),
        },
        status="cancelled" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P5_remote_scheduler_write",
    )


def remote_gaussian_cleanup_scratch(arguments: JsonDict) -> JsonDict:
    ticket = validate_gaussian_authorization(arguments, action="cleanup_scratch")
    scratch_path = str(arguments["scratch_path"])
    if ticket.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "blockers": ["authorization_ticket_required"],
                "scratch_path": scratch_path,
                "authorization": ticket,
            },
            status="BLOCK",
            side_effect_level="P5_remote_file_delete",
        )
    resolve_result = resolve_remote_shell_path(
        optional_string(arguments.get("target")),
        scratch_path,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return gaussian_remote_boundary(
            {
                "blockers": ["remote_scratch_path_resolution_failed"],
                "scratch_path": scratch_path,
                "resolve_result": resolve_result,
            },
            status="BLOCK",
            side_effect_level="P5_remote_file_delete",
        )
    resolved_scratch_path = str(resolve_result["path"])
    if (
        not resolved_scratch_path.startswith(("/tmp/", "/scratch/", "/home/"))
        or len(resolved_scratch_path) < 8
    ):
        return gaussian_remote_boundary(
            {"blockers": ["unsafe_scratch_path"], "scratch_path": resolved_scratch_path},
            status="BLOCK",
            side_effect_level="P5_remote_file_delete",
        )
    command = f"test -d {quote_linux(resolved_scratch_path)} && rm -rf -- {quote_linux(resolved_scratch_path)}"
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-cleanup-scratch",
        side_effect_level="P5_remote_file_delete",
    )
    return gaussian_remote_boundary(
        {
            "scratch_path": resolved_scratch_path,
            "requested_scratch_path": scratch_path,
            "execution": result,
            "authorization": ticket,
        },
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P5_remote_file_delete",
    )


def remote_gaussian_module_probe(arguments: JsonDict) -> JsonDict:
    module = str(arguments.get("module") or "Gaussian/16.A03")
    utilities = [
        str(item)
        for item in arguments.get("utilities") or ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
    ]
    command = gaussian_module_probe_command(module=module, utilities=utilities)
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-module-probe",
        side_effect_level="P3_remote_probe",
    )
    probe = parse_gaussian_module_probe(result, utilities=utilities)
    return gaussian_remote_boundary(
        {
            "module": module,
            **probe,
            "execution": result,
            "can_promote_to_claim_evidence": False,
            "claim_release_performed": False,
        },
        status="ok" if probe["probe_status"] == "probe_ok" else "BLOCK",
        side_effect_level="P3_remote_probe",
    )


def remote_gaussian_scratch_check(arguments: JsonDict) -> JsonDict:
    scratch_path = str(arguments.get("scratch_path") or "$GAUSS_SCRDIR")
    command = "\n".join(
        [
            "set -euo pipefail",
            f"scratch={quote_linux(scratch_path)}",
            'scratch="${scratch/#\\$HOME/$HOME}"',
            'scratch="${scratch/#\\~/$HOME}"',
            'scratch="${scratch//\\$USER/$USER}"',
            'test -d "$scratch"',
            'df -h "$scratch"',
            'test -w "$scratch"',
            'printf "\\nresolved_scratch=%s\\n" "$scratch"',
        ]
    )
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-scratch-check",
        side_effect_level="P3_remote_probe",
    )
    return gaussian_remote_boundary(
        {"scratch_path": scratch_path, "execution": result},
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P3_remote_probe",
    )


def remote_rehome_own_pending_gaussian_job(arguments: JsonDict) -> JsonDict:
    job_id = str(arguments["job_id"])
    target_node = str(arguments["target_node"])
    target_partition = str(arguments["target_partition"])
    dry_run = bool(arguments.get("dry_run", True))
    if arguments.get("fixture_job_detail_stdout") is not None:
        jobs = parse_rehome_scontrol_jobs(str(arguments.get("fixture_job_detail_stdout") or ""))
    else:
        detail = get_remote_cluster_handlers().remote_job_detail(
            {
                "target": arguments.get("target"),
                "job_ids": [job_id],
                "timeout_seconds": arguments.get("timeout_seconds", 60),
            }
        )
        jobs = list(detail.get("jobs") or [])
    job = next(
        (item for item in jobs if str(item.get("job_id") or item.get("JobId")) == job_id), {}
    )
    state = str(job.get("state") or job.get("JobState") or "").upper()
    blockers: list[str] = []
    if not job:
        blockers.append("job_detail_missing")
    if state and state != "PENDING":
        blockers.append("job_not_pending")
    plan = {
        "old_job_id": job_id,
        "target_node": target_node,
        "target_partition": target_partition,
        "supersedes_job_ids": [job_id],
        "scheduler_actions": [
            {"action": "verify_owner_and_pending", "job_id": job_id},
            {"action": "scancel", "job_id": job_id},
            {
                "action": "resubmit",
                "partition": target_partition,
                "nodelist": target_node,
                "same_workdir": job.get("workdir") or job.get("WorkDir"),
            },
        ],
        "dry_run": dry_run,
    }
    return gaussian_remote_boundary(
        {
            "job": job,
            "plan": plan,
            "blockers": blockers,
            "status_detail": "planned" if not blockers else "blocked",
        },
        status="planned" if not blockers else "BLOCK",
        side_effect_level="P0_readonly" if dry_run else "P5_remote_scheduler_write",
    )


def parse_rehome_scontrol_jobs(stdout: str) -> list[JsonDict]:
    jobs: list[JsonDict] = []
    for line in stdout.splitlines():
        if "JobId=" not in line:
            continue
        fields = dict(re.findall(r"([A-Za-z][A-Za-z0-9_]+)=([^=\s]+)", line))
        if fields:
            if "JobId" in fields:
                fields["job_id"] = fields["JobId"]
            if "JobState" in fields:
                fields["state"] = fields["JobState"]
            if "WorkDir" in fields:
                fields["workdir"] = fields["WorkDir"]
            jobs.append(fields)
    return jobs


def gaussian_post_submit_verification(
    arguments: JsonDict,
    *,
    target: str,
    job_id: str,
    workdir: str,
    script_path: str,
    node: str,
    partition: str,
    runtime: JsonDict,
) -> JsonDict:
    detail = gaussian_job_detail_snapshot(
        arguments,
        target=target,
        job_id=job_id,
    )
    if detail["status"] != "ok":
        return {
            "status": "BLOCK",
            "blockers": ["job_detail_unavailable"],
            "job_id": job_id,
            "job_detail": detail,
        }
    jobs = list(detail.get("jobs") or [])
    if not jobs:
        return {
            "status": "BLOCK",
            "blockers": ["job_detail_missing"],
            "job_id": job_id,
            "job_detail": detail,
        }
    job = jobs[0]
    blockers = []
    if normalize_remote_path_text(str(job.get("WorkDir") or "")) != normalize_remote_path_text(
        workdir
    ):
        blockers.append("post_submit_workdir_mismatch")
    if normalize_remote_path_text(str(job.get("Command") or "")) != normalize_remote_path_text(
        script_path
    ):
        blockers.append("post_submit_command_mismatch")
    if str(job.get("Partition") or "") != partition:
        blockers.append("post_submit_partition_mismatch")
    job_state = str(job.get("JobState") or "").upper()
    node_list = str(job.get("NodeList") or "")
    node_unassigned = node_list.strip().lower() in {"", "(null)", "null", "none", "n/a"}
    if node and job_state == "PENDING" and node_unassigned:
        requested_nodes = str(job.get("ReqNodeList") or "")
        requested_unassigned = requested_nodes.strip().lower() in {
            "",
            "(null)",
            "null",
            "none",
            "n/a",
        }
        if not requested_unassigned and node not in requested_nodes:
            blockers.append("post_submit_requested_node_mismatch")
    elif node and node not in node_list:
        blockers.append("post_submit_node_mismatch")
    if not slurm_num_nodes_matches(job.get("NumNodes"), runtime.get("nodes")):
        blockers.append("post_submit_num_nodes_mismatch")
    if positive_int(job.get("NumTasks"), default=0) != positive_int(
        runtime.get("ntasks"), default=1
    ):
        blockers.append("post_submit_num_tasks_mismatch")
    expected_num_cpus = positive_int(runtime.get("ntasks"), default=1) * positive_int(
        runtime.get("cpus_per_task"), default=0
    )
    actual_num_cpus = positive_int(job.get("NumCPUs"), default=0)
    min_cpus_node = positive_int(job.get("MinCPUsNode"), default=0)
    pending_cpu_request_matches = (
        job_state == "PENDING"
        and node_unassigned
        and min_cpus_node == positive_int(runtime.get("cpus_per_task"), default=0)
    )
    if actual_num_cpus != expected_num_cpus and not pending_cpu_request_matches:
        blockers.append("post_submit_num_cpus_mismatch")
    if runtime.get("exclusive") and str(job.get("OverSubscribe") or "").upper() in {"OK", "YES"}:
        blockers.append("post_submit_exclusive_not_enforced")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "job_id": job_id,
        "expected": {
            "WorkDir": workdir,
            "Command": script_path,
            "Partition": partition,
            "NodeList": node,
            "NumNodes": runtime.get("nodes"),
            "NumTasks": runtime.get("ntasks"),
            "NumCPUs": expected_num_cpus,
            "exclusive": bool(runtime.get("exclusive")),
        },
        "actual": job,
        "blockers": blockers,
        "job_detail": detail,
    }


def slurm_num_nodes_matches(actual: object, expected: object) -> bool:
    expected_nodes = positive_int(expected, default=1)
    text = str(actual or "").strip()
    if positive_int(text, default=0) == expected_nodes:
        return True
    match = re.fullmatch(r"(\d+)-(\d+)", text)
    if not match:
        return False
    minimum = int(match.group(1))
    maximum = int(match.group(2))
    return minimum <= expected_nodes <= maximum


def gaussian_job_detail_snapshot(arguments: JsonDict, *, target: str, job_id: str) -> JsonDict:
    fixture_stdout = arguments.get("fixture_scontrol_stdout")
    if fixture_stdout is not None:
        handlers = get_remote_cluster_handlers()
        return {
            "status": "ok",
            "target": target,
            "job_ids": [job_id],
            "jobs": handlers.parse_scontrol_jobs(str(fixture_stdout)),
            "execution": {
                "status": "fixture",
                "command_preview": quote_linux_args(["scontrol", "show", "job", job_id, "-o"]),
            },
        }
    handlers = get_remote_cluster_handlers()
    return handlers.remote_job_detail(
        {
            "target": target,
            "job_ids": [job_id],
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
        }
    )
