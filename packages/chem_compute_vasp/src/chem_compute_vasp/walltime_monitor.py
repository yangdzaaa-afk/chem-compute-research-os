"""Conservative walltime-risk assessment from bounded VASP/Slurm observations.

The loop-time comparison is adapted from AiiDA-VASP's ``monitor_loop_time``
approach, without importing its ORM or transport framework.
"""

from __future__ import annotations

import math
import re
from typing import Any

_DURATION_RE = re.compile(
    r"^(?:(?P<days>\d+)-)?(?P<hours>\d{1,3}):(?P<minutes>[0-5]?\d):(?P<seconds>[0-5]?\d)$"
)
WALLTIME_RULE_ID = "vasp.loop-walltime-budget"
WALLTIME_RULE_VERSION = "1.0.0"
_MINUTES_SECONDS_RE = re.compile(r"^(?P<minutes>\d+):(?P<seconds>[0-5]?\d)$")
_LOOP_RE = re.compile(
    r"\b(?P<tag>LOOP\+?):\s*cpu\s+time\s+[-+0-9.eE]+\s*:\s*real\s+time\s+"
    r"(?P<seconds>\S+)",
    re.IGNORECASE,
)


def parse_slurm_duration(value: object) -> int | None:
    """Parse finite Slurm elapsed/limit fields; return None for unknown formats."""

    if not isinstance(value, str):
        return None
    text = value.strip()
    match = _DURATION_RE.fullmatch(text)
    if match:
        days = int(match.group("days") or 0)
        hours = int(match.group("hours"))
        minutes = int(match.group("minutes"))
        seconds = int(match.group("seconds"))
        if match.group("days") is not None and hours > 23:
            return None
        if match.group("days") is None and minutes > 59:
            return None
        duration = days * 86400 + hours * 3600 + minutes * 60 + seconds
        return duration if duration > 0 else None
    match = _MINUTES_SECONDS_RE.fullmatch(text)
    if match:
        duration = int(match.group("minutes")) * 60 + int(match.group("seconds"))
        return duration if duration > 0 else None
    return None


def parse_outcar_loop_seconds(line: str) -> tuple[str, float] | None:
    """Parse a finite positive LOOP or LOOP+ wall-clock sample."""
    match = _LOOP_RE.search(line)
    if not match:
        return None
    try:
        value = float(match["seconds"])
    except ValueError:
        return None
    return (match["tag"].upper(), value) if value > 0 and math.isfinite(value) else None


def last_electronic_loop_seconds(outcar_tail: str) -> float | None:
    """Extract the last finite positive VASP LOOP real-time value."""

    last: float | None = None
    for line in outcar_tail.splitlines():
        if (sample := parse_outcar_loop_seconds(line)) and sample[0] == "LOOP":
            last = sample[1]
    return last


def assess_walltime_budget(
    job: dict[str, Any],
    outcar_tail: str,
    *,
    minimum_electronic_loops: int = 10,
) -> dict[str, Any]:
    """Classify only when job state, finite walltime fields, and LOOP timing exist."""

    if type(minimum_electronic_loops) is not int or not 1 <= minimum_electronic_loops <= 100:
        raise ValueError("walltime_minimum_electronic_loops_out_of_range")
    state = str(job.get("JobState") or job.get("State") or "").split()[0].upper()
    if state != "RUNNING":
        return {"status": "unknown", "reason": "job_not_running"}
    time_limit = parse_slurm_duration(job.get("TimeLimit"))
    run_time = parse_slurm_duration(job.get("RunTime"))
    loop_seconds = last_electronic_loop_seconds(outcar_tail)
    if time_limit is None or run_time is None:
        return {"status": "unknown", "reason": "finite_slurm_time_unavailable"}
    if loop_seconds is None:
        return {"status": "unknown", "reason": "outcar_loop_timing_unavailable"}

    remaining_seconds = max(0, time_limit - run_time)
    required_seconds = loop_seconds * minimum_electronic_loops
    status = "risk" if required_seconds > remaining_seconds else "within_budget"
    return {
        "status": status,
        "reason": "minimum_electronic_loops_exceed_remaining_walltime"
        if status == "risk"
        else "minimum_electronic_loops_fit_remaining_walltime",
        "minimum_electronic_loops": minimum_electronic_loops,
        "last_loop_seconds": loop_seconds,
        "required_seconds": required_seconds,
        "remaining_seconds": remaining_seconds,
    }
