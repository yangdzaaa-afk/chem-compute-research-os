"""Shared remote observation transport and Slurm parsers."""

from __future__ import annotations

import re
from typing import Any

from chem_compute_core.runtime_support import (
    JsonDict,
    is_transient_ssh_disconnect,
    normalize_remote_target,
    optional_string,
    run_remote_process,
    run_remote_snapshot_process,
)


def remote_text_or_fixture(
    arguments: JsonDict,
    remote_command: str,
    *,
    tool_id: str,
    side_effect_level: str,
    preserve_stdout: bool = False,
) -> tuple[str, JsonDict]:
    fixture_stdout = arguments.get("fixture_stdout")
    if fixture_stdout is not None:
        return str(fixture_stdout), {
            "status": "fixture",
            "tool_id": tool_id,
            "command_preview": remote_command,
        }
    runner = arguments.get("_executor") or (run_remote_snapshot_process if preserve_stdout else run_remote_process)
    call: dict[str, Any] = dict(
        target=normalize_remote_target(optional_string(arguments.get("target"))),
        remote_command=remote_command,
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=tool_id,
        side_effect_level=side_effect_level,
    )
    result = runner(**call)
    retry = tool_id in {"sinfo", "squeue"} and is_transient_ssh_disconnect(result)
    if retry:
        result = runner(**call)
    receipt = compact_process_result(result)
    if retry:
        receipt["retried_after_ssh_disconnect"] = True
    return str(result.get("stdout") or ""), receipt

def compact_process_result(result: JsonDict) -> JsonDict:
    return {
        "status": result.get("status"),
        "failure_class": result.get("failure_class"),
        "exit_code": result.get("exit_code"),
        "tool_id": result.get("tool_id"),
        "env_id": result.get("env_id"),
        "command_preview": result.get("command_preview"),
        "stderr": result.get("stderr"),
        "duration_seconds": result.get("duration_seconds"),
        "stdout_truncated": bool(result.get("stdout_truncated")),
        "stderr_truncated": bool(result.get("stderr_truncated")),
    }

def parse_scontrol_jobs(stdout: str) -> list[JsonDict]:
    logical_lines: list[str] = []
    current: list[str] = []
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if "JobId=" in stripped and current:
            logical_lines.append(" ".join(current))
            current = [stripped]
        else:
            current.append(stripped)
    if current:
        logical_lines.append(" ".join(current))
    jobs: list[JsonDict] = []
    for line in logical_lines:
        fields = dict(re.findall(r"([A-Za-z][A-Za-z0-9_]+)=([^=\s]+)", line))
        if fields:
            jobs.append(fields)
    return jobs

def parse_sacct_jobs(stdout: str) -> list[JsonDict]:
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        return []
    header = [part.strip() for part in lines[0].split("|")]
    data_lines = lines[1:] if any(name.lower() == "jobid" for name in header) else lines
    if not any(name.lower() == "jobid" for name in header):
        header = ["JobID", "JobName", "State", "ExitCode", "NodeList", "WorkDir"]
    jobs: list[JsonDict] = []
    steps: dict[str, list[JsonDict]] = {}
    for line in data_lines:
        parts = line.split("|")
        if len(parts) < 2:
            continue
        raw = {
            header[index]: parts[index].strip() if index < len(parts) else ""
            for index in range(len(header))
        }
        job_id = raw.get("JobID") or raw.get("JobId") or ""
        if "." in job_id:
            allocation = job_id.split(".", 1)[0]
            steps.setdefault(allocation, []).append({
                **raw, "JobId": job_id, "allocation_job_id": allocation,
                "record_scope": "step", "detail_source": "sacct",
            })
            continue
        jobs.append(
            {
                "JobId": job_id,
                "JobName": raw.get("JobName", ""),
                "JobState": raw.get("State", ""),
                "ExitCode": raw.get("ExitCode", ""),
                "NodeList": raw.get("NodeList", ""),
                "WorkDir": raw.get("WorkDir", ""),
                "SubmitLine": raw.get("SubmitLine", ""),
                "detail_source": "sacct",
                **({"StartTime": raw["Start"]} if "Start" in raw else {}),
                **({"SubmitTime": raw["Submit"]} if "Submit" in raw else {}),
                **{
                    key: raw[key] for key in (
                        "AllocCPUS", "AllocTRES", "ElapsedRaw", "NTasks", "TotalCPU", "MaxRSS"
                    ) if key in raw
                },
            }
        )
    for job in jobs:
        if job["JobId"] in steps:
            job["steps"] = steps[job["JobId"]]
    return jobs
