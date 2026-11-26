"""Supplement confirmed quantum-job failures with bounded domain log markers."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable
from typing import Any

from remote_log_tail import (
    build_remote_log_tail_command,
    decode_remote_log_tails,
)

_CLUSTER_ENVIRONMENT_FAILURES = {
    "scheduler_boot_failure",
    "scheduler_node_failure",
    "vasp_launcher_missing",
    "vasp_module_missing",
    "vasp_executable_missing",
    "vasp_mpi_library_missing",
}


def quantum_failure_diagnosis(
    *,
    engine: str,
    observation: dict[str, Any],
    arguments: dict[str, Any],
    remote_root: str,
    run_remote: Callable[..., dict[str, Any]],
) -> dict[str, Any] | None:
    jobs = observation.get("jobs") or []
    if len(jobs) != 1 or jobs[0].get("status") not in {"failed", "cancelled"}:
        return None
    job = jobs[0]
    if job.get("terminal_confirmed") is not True:
        return None
    names = ["OUTCAR", "stdout", "stderr"] if engine == "vasp" else ["stdout", "stderr"]
    if engine == "vasp" and re.fullmatch(r"[0-9]+", str(job.get("job_id") or "")):
        names.append(f"slurm-{job['job_id']}.out")
    input_file = arguments.get("input_file")
    if engine == "gaussian" and isinstance(input_file, str) and input_file:
        names.insert(0, posixpath.splitext(posixpath.basename(input_file))[0] + ".log")
    rows = [{"name": name, "status": "unavailable"} for name in names]
    workdir = arguments.get("remote_workdir")
    if not workdir:
        workdirs = arguments.get("workdirs") or []
        workdir = workdirs[0] if len(workdirs) == 1 else None
    reason = "task_directory_unavailable"
    if job.get("source_kind") == "remote" and isinstance(workdir, str) and workdir:
        scheduler_dir = job.get("workdir")
        reason = "scheduler_workdir_conflict"
        if not scheduler_dir or posixpath.normpath(str(scheduler_dir)) == posixpath.normpath(
            workdir
        ):
            reason = "log_read_unavailable"
            try:
                command = build_remote_log_tail_command(
                    workdir=workdir, names=names, remote_root=remote_root
                )
                execution = run_remote(
                    target=arguments.get("target"),
                    remote_command=command,
                    timeout_seconds=min(int(arguments.get("timeout_seconds") or 30), 30),
                    expected_outputs=[],
                    tool_id=f"{engine}-failure-logs",
                    side_effect_level="P3_remote_probe",
                )
                if execution.get("status") == "completed" and execution.get("exit_code") == 0:
                    rows = decode_remote_log_tails(str(execution.get("stdout") or ""), names=names)
                    reason = "bounded_log_observation"
            except (OSError, ValueError, RuntimeError):
                pass  # Supplemental logs never erase a confirmed scheduler state.
    observations = []
    scheduler_code = {
        "TIMEOUT": "scheduler_time_limit",
        "OUT_OF_MEMORY": "scheduler_out_of_memory",
        "NODE_FAIL": "scheduler_node_failure",
        "BOOT_FAIL": "scheduler_boot_failure",
        "CANCELLED": "scheduler_cancelled",
        "PREEMPTED": "scheduler_preempted",
    }.get(job.get("raw_state"))
    if scheduler_code:
        observations.append(
            {"code": scheduler_code, "source": "scheduler", "certainty": "observed"}
        )
    for row in rows:
        if row["status"] != "observed":
            continue
        text = row["text"]
        if engine == "vasp":
            from chem_compute_vasp.text_output import (
                STDERR_ERROR_PATTERNS,
                collect_outcar_error_markers,
            )

            markers = sorted(
                set(collect_outcar_error_markers(text))
                | {code for code, pattern in STDERR_ERROR_PATTERNS if pattern.search(text)}
            )
        else:
            from chem_compute_gaussian.toolkit import classify_error_text

            markers = classify_error_text(text)["markers"]
        observations.extend(
            {"code": f"{engine}_{code}", "source": row["name"], "certainty": "symptom"}
            for code in markers
        )
    failure_domain = (
        "cluster_environment"
        if any(item["code"] in _CLUSTER_ENVIRONMENT_FAILURES for item in observations)
        else None
    )
    return {
        "schema_version": f"chem.compute.{engine}.failure-diagnosis.v1",
        "job_id": job["job_id"],
        "raw_state": job.get("raw_state"),
        "log_binding": "task_directory_only",
        "log_observation": reason,
        "expected_log_count": len(names),
        "logs": [{key: value for key, value in row.items() if key != "text"} for row in rows],
        "observations": observations,
        **({"failure_domain": failure_domain} if failure_domain else {}),
        "retry_performed": False,
        "root_cause_confirmed": False,
    }
