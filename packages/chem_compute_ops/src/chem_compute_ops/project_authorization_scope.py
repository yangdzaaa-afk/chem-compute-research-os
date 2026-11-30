"""Pure checks for the existing authorization path and resource scope."""
from __future__ import annotations

import re
from datetime import datetime

from chem_compute_core.runtime_support import JsonDict, optional_string


def _declared_excluded_nodes(resource_budget: object) -> set[str]:
    text = str(resource_budget or "")
    match = re.search(
        r"\bexclude_nodes\s*(?:<=|=|:)?\s*((?:[A-Za-z0-9_.-]+\s*,\s*)*[A-Za-z0-9_.-]+)",
        text,
        re.I,
    )
    if not match:
        match = re.search(
            r"\bexclude\s+(?:nodes?\s+)?((?:[A-Za-z0-9_.-]+\s*,\s*)*[A-Za-z0-9_.-]+)",
            text,
            re.I,
        )
    return {node.strip() for node in match[1].split(",")} if match else set()



def command_allowed(command: str, allowed_commands: list[str]) -> bool:
    normalized = " ".join(command.split())
    for allowed in allowed_commands:
        allowed_normalized = " ".join(allowed.split())
        if allowed_normalized == "*" or normalized == allowed_normalized:
            return True
        if allowed_normalized.endswith("*") and normalized.startswith(
            allowed_normalized[:-1].rstrip()
        ):
            return True
    return False



def ticket_scope_text(ticket: JsonDict) -> str:
    parts: list[str] = []
    for key in [
        "target",
        "resource_budget",
        "walltime_budget",
        "stop_condition",
    ]:
        value = ticket.get(key)
        if value:
            parts.append(str(value))
    for key in ["allowed_commands", "expected_artifacts"]:
        for item in ticket.get(key) or []:
            parts.append(str(item))
    for item in ticket.get("remote_paths") or []:
        parts.append(str(item))
    return "\n".join(parts)



def extract_scope_paths(text: str) -> list[str]:
    paths: list[str] = []
    candidates: list[str] = []
    for match in re.finditer(r"(?:remote_workdir|remote_path|workdir|path)=([^\r\n]+)", text):
        value = re.split(
            r"\s+(?:artifacts|target|resources|nodes|ntasks|walltime)=",
            match.group(1),
            maxsplit=1,
        )[0]
        candidates.append(value)
    for match in re.finditer(
        r"\boutside\s+(.+?)(?=\s+(?:or|and)\s+|[.;,\r\n]|$)",
        text,
        flags=re.IGNORECASE,
    ):
        candidates.append(match.group(1))
    candidates.extend(
        match.group(0) for match in re.finditer(r"(?:[A-Za-z]:)?/[A-Za-z0-9._~@%+=:,/*-]+", text)
    )
    for candidate in candidates:
        path = normalize_path_text(candidate)
        if path and path not in paths:
            paths.append(path)
    return paths



def normalize_path_text(value: object) -> str:
    text = str(value or "").replace("\\", "/").strip()
    return text.strip("'\"`.,;:)").rstrip()



def normalize_scope_text(value: object) -> str:
    return " ".join(str(value or "").strip().split()).lower()



def path_in_scope(path_value: str, scope: str) -> bool:
    path_text = normalize_path_text(path_value).rstrip("/")
    scope_text = normalize_path_text(scope)
    wildcard = scope_text.endswith("*")
    scope_prefix = scope_text.rstrip("*").rstrip("/")
    if not scope_prefix:
        return False
    if wildcard:
        return path_text == scope_prefix or path_text.startswith(scope_prefix)
    return path_text == scope_prefix or path_text.startswith(scope_prefix + "/")



def evaluate_resource_scope(ticket: JsonDict, resources: JsonDict) -> JsonDict:
    gpu_key = "gpus" if "gpus" in resources else "ngpus"
    gpu_value = resources.get(gpu_key)
    gpu_valid = gpu_key not in resources or (type(gpu_value) is int and gpu_value >= 0)
    request: JsonDict = {
        "nodes": positive_int(resources.get("nodes")),
        "ntasks": positive_int(resources.get("ntasks") or resources.get("cores")),
        "gpus": gpu_value if gpu_valid and gpu_key in resources else None,
        "walltime_seconds": parse_walltime_seconds(optional_string(resources.get("walltime"))),
    }
    budget_text = " ".join(
        [
            str(ticket.get("resource_budget") or ""),
            str(ticket.get("walltime_budget") or ""),
            str(ticket.get("stop_condition") or ""),
        ]
    )
    structured = ticket.get("resource_limits")
    structured = structured if isinstance(structured, dict) else {}
    structured_nodes = positive_int(structured.get("max_nodes"))
    structured_cpus = positive_int(structured.get("max_cpus"))
    structured_gpus = structured.get("max_gpus")
    structured_gpus = structured_gpus if type(structured_gpus) is int and structured_gpus >= 0 else None
    structured_walltime = positive_int(structured.get("max_walltime_minutes"))
    text_nodes = parse_int_limit(budget_text, ["max_nodes", "nodes"])
    text_tasks = parse_int_limit(budget_text, ["max_ntasks", "ntasks", "tasks", "cores", "cpus"])
    text_gpus = parse_int_limit(budget_text, ["max_gpus", "gpus", "gpu"])
    text_walltime = (
        parse_walltime_seconds(optional_string(ticket.get("walltime_budget")))
        or parse_walltime_limit_seconds(budget_text)
    )

    def tighter_limit(*values: int | None) -> int | None:
        present = [value for value in values if value is not None]
        return min(present) if present else None

    limits: JsonDict = {
        "max_concurrent_nodes": positive_int(ticket.get("max_concurrent_nodes"))
        or parse_int_limit(budget_text, ["max_concurrent_nodes", "max_project_nodes"])
        or tighter_limit(structured_nodes, text_nodes),
        "nodes": tighter_limit(structured_nodes, text_nodes),
        "ntasks": tighter_limit(structured_cpus, text_tasks),
        "gpus": tighter_limit(structured_gpus, text_gpus),
        "walltime_seconds": tighter_limit(
            structured_walltime * 60 if structured_walltime is not None else None,
            text_walltime,
        ),
    }
    blockers: list[str] = []
    if request["nodes"] is not None and limits["nodes"] is None:
        blockers.append("authorization_resource_scope_missing")
    elif request["nodes"] is not None and request["nodes"] > limits["nodes"]:
        blockers.append("authorization_resource_budget_exceeded")
    if request["ntasks"] is not None and limits["ntasks"] is None:
        blockers.append("authorization_resource_scope_missing")
    elif request["ntasks"] is not None and request["ntasks"] > limits["ntasks"]:
        blockers.append("authorization_resource_budget_exceeded")
    if request["gpus"] is not None and request["gpus"] > 0 and limits["gpus"] is None:
        blockers.append("authorization_gpu_scope_missing")
    elif (
        request["gpus"] is not None
        and limits["gpus"] is not None
        and request["gpus"] > limits["gpus"]
    ):
        blockers.append("authorization_gpu_budget_exceeded")
    if not gpu_valid:
        blockers.append("authorization_gpu_scope_invalid")
    unlimited_requested = str(resources.get("walltime") or "").strip().upper() == "UNLIMITED"
    unlimited_authorized = str(ticket.get("walltime_budget") or "").strip().upper() == "UNLIMITED"
    if unlimited_requested and limits["walltime_seconds"] is not None:
        blockers.append("authorization_walltime_budget_exceeded")
    elif (
        not unlimited_authorized
        and limits["walltime_seconds"] is None
        and (unlimited_requested or request["walltime_seconds"] is not None)
    ):
        blockers.append("authorization_walltime_scope_missing")
    elif (
        request["walltime_seconds"] is not None
        and limits["walltime_seconds"] is not None
        and request["walltime_seconds"] > limits["walltime_seconds"]
    ):
        blockers.append("authorization_walltime_budget_exceeded")
    memory_limit = re.search(
        r"\b(?:max_mem|max_memory|mem|memory)\s*(?:<=|=|:)\s*(\d+(?:\.\d+)?\s*[KMGT]?(?:i?B)?)\b",
        str(ticket.get("resource_budget") or ""),
        re.I,
    )
    if "mem" in resources:
        request["memory_mb"] = parse_resource_memory_mb(resources.get("mem"))
        limits["memory_mb"] = parse_resource_memory_mb(memory_limit[1]) if memory_limit else None
        if limits["memory_mb"] is None:
            blockers.append("authorization_memory_scope_missing")
        elif request["memory_mb"] is None:
            blockers.append("authorization_memory_scope_invalid")
        elif request["memory_mb"] > limits["memory_mb"]:
            blockers.append("authorization_memory_budget_exceeded")
    required_exclusions = _declared_excluded_nodes(ticket.get("resource_budget"))
    requested_exclusions = resources.get("exclude_nodes") or []
    if (
        not isinstance(requested_exclusions, list)
        or any(
            not isinstance(node, str)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", node)
            for node in requested_exclusions
        )
        or len(requested_exclusions) != len(set(requested_exclusions))
    ):
        blockers.append("authorization_resource_exclusion_invalid")
    elif not required_exclusions.issubset(set(requested_exclusions)):
        blockers.append("authorization_resource_exclusion_mismatch")
    if required_exclusions:
        limits["exclude_nodes"] = sorted(required_exclusions)
        request["exclude_nodes"] = sorted(set(requested_exclusions))
    return {
        "request": request,
        "limits": limits,
        "blockers": sorted(set(blockers)),
    }



def parse_resource_memory_mb(value: object) -> float | None:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([KMGT]?)(?:i?B)?\s*", str(value or ""), re.I)
    if not match or float(match[1]) <= 0:
        return None
    return (
        float(match[1]) * {"": 1, "K": 1 / 1024, "M": 1, "G": 1024, "T": 1048576}[match[2].upper()]
    )



def evaluate_artifact_scope(ticket: JsonDict, expected_artifacts: list[str]) -> JsonDict:
    request = [str(item) for item in expected_artifacts if str(item)]
    allowed = [str(item) for item in ticket.get("expected_artifacts") or [] if str(item)]
    if not request:
        return {"request": request, "allowed": allowed, "blockers": []}
    if not allowed:
        return {
            "request": request,
            "allowed": allowed,
            "blockers": ["authorization_artifact_scope_missing"],
        }
    allowed_lower = [item.lower() for item in allowed]
    blockers = []
    for artifact in request:
        lower = artifact.lower()
        if "*" in allowed_lower or any(lower in allowed_item for allowed_item in allowed_lower):
            continue
        blockers.append("authorization_artifact_scope_exceeded")
        break
    return {"request": request, "allowed": allowed, "blockers": blockers}



def positive_int(value: object) -> int | None:
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None



def parse_int_limit(text: str, names: list[str]) -> int | None:
    for name in names:
        pattern = rf"\b{name}\b\s*(?:=|<=|:)?\s*(\d+)"
        match = re.search(pattern, text, flags=re.I)
        if match:
            return int(match.group(1))
    return None



def parse_walltime_limit_seconds(text: str) -> int | None:
    max_match = re.search(r"\bmax_walltime\b\s*(?:=|<=|:)?\s*([0-9:]+)", text, flags=re.I)
    if max_match:
        return parse_walltime_seconds(max_match.group(1))
    minute_match = re.search(r"\b(\d+)\s*(?:minutes?|mins?)\b", text, flags=re.I)
    if minute_match:
        return int(minute_match.group(1)) * 60
    hour_match = re.search(r"\b(\d+)\s*(?:hours?|hrs?)\b", text, flags=re.I)
    if hour_match:
        return int(hour_match.group(1)) * 3600
    return None



def parse_walltime_seconds(value: str | None) -> int | None:
    if not value:
        return None
    text = value.strip()
    if re.fullmatch(r"\d+:\d{2}:\d{2}", text):
        hours, minutes, seconds = [int(part) for part in text.split(":")]
        return hours * 3600 + minutes * 60 + seconds
    if re.fullmatch(r"\d+:\d{2}", text):
        minutes, seconds = [int(part) for part in text.split(":")]
        return minutes * 60 + seconds
    minute_match = re.search(r"\b(\d+)\s*(?:minutes?|mins?)\b", text, flags=re.I)
    if minute_match:
        return int(minute_match.group(1)) * 60
    hour_match = re.search(r"\b(\d+)\s*(?:hours?|hrs?)\b", text, flags=re.I)
    if hour_match:
        return int(hour_match.group(1)) * 3600
    return None



def classify_side_effect(command: str) -> str:
    lower = command.lower()
    if any(word in lower for word in ["rm -rf", "drop table", "scancel", "qdel"]):
        return "P5_dangerous_requires_explicit_text"
    if any(word in lower for word in ["sbatch", "qsub", "vasp_std", "g16", "gmx", "lmp"]):
        return "P4_real_compute_or_scheduler_submit"
    if any(word in lower for word in ["ssh", "scp", "sftp", "rsync", "squeue", "sinfo", "module "]):
        return "P3_remote_or_transfer"
    if any(word in lower for word in ["pytest", "ruff", "compileall", "python", "git"]):
        return "P1_local_process"
    return "P2_local_or_unknown"



def parse_timestamp(text: str) -> datetime | None:
    if not text:
        return None
    return datetime.fromisoformat(text.replace("Z", "+00:00"))



def safe_filename(value: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "_" for char in value)

