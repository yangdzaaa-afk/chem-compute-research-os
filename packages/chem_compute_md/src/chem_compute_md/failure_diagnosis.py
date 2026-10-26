"""Recognized GROMACS symptoms, distinct from recovery and root-cause claims."""

import re
from collections.abc import Mapping

_SCHEDULER = {
    "TIMEOUT": "scheduler_time_limit",
    "OUT_OF_MEMORY": "scheduler_out_of_memory",
    "NODE_FAIL": "scheduler_node_failure",
    "BOOT_FAIL": "scheduler_node_failure",
    "CANCELLED": "scheduler_cancelled",
    "PREEMPTED": "scheduler_preempted",
}
_MARKERS = {
    "gromacs_segmentation_fault": r"\bsegmentation fault\b|\bsigsegv\b",
    "gromacs_constraint_warning": r"\bLINCS\s+WARNING\b|\bSHAKE\s+(?:error|warning)\b|\bSETTLE\s+(?:error|warning)\b",
    "gromacs_fatal_error": r"^\s*Fatal error\s*:",
    "gromacs_domain_decomposition": r"there is no domain decomposition",
    "gromacs_disk_full": r"no space left on device",
}


def diagnose_gromacs_failure(*, raw_state: str, logs: Mapping[str, str]) -> list[dict[str, str]]:
    """Emit fixed codes and sources only, without persisting raw or secret text."""
    observations = []
    code = _SCHEDULER.get(raw_state.upper())
    if code:
        observations.append(
            {"code": code, "source": "scheduler", "certainty": "scheduler_observation"}
        )
    for name, text in logs.items():
        for code, pattern in _MARKERS.items():
            if re.search(pattern, text, flags=re.I | re.M):
                observations.append({"code": code, "source": name, "certainty": "symptom"})
    return observations
