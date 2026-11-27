"""Common ordinary project action dispatch with injected execution ports."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any


def project_source(arguments: dict, value: str) -> Path:
    root = Path(arguments["project_root"]).resolve()
    path = Path(value).expanduser()
    if ".." in path.parts:
        raise ValueError("source_parent_traversal_forbidden")
    candidate = path if path.is_absolute() else root / path
    if not candidate.resolve().is_relative_to(root):
        raise ValueError("source_path_outside_project")
    return candidate


def resource_blockers(arguments: dict) -> list[str]:
    resources = arguments.get("resources") or {}
    blockers = []
    for name in ("nodes", "ntasks"):
        if type(resources.get(name)) is not int or resources[name] < 1:
            blockers.append("explicit_" + name + "_required")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", str(resources.get("partition") or "")):
        blockers.append("explicit_partition_required")
    if not re.fullmatch(r"(?:\d+-)?\d+:\d{2}:\d{2}", str(resources.get("walltime") or "")):
        blockers.append("explicit_walltime_required")
    if not re.fullmatch(r"\d+[KMGT](?:B)?", str(resources.get("mem") or ""), re.I):
        blockers.append("explicit_memory_required")
    for name in ("module", "executable", "mpi_type", "mpi_library"):
        if arguments.get(name) and not re.fullmatch(r"[A-Za-z0-9_./+-]+", str(arguments[name])):
            blockers.append("invalid_" + name)
    for name in ("job_name", "deffnm"):
        if arguments.get(name) and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", str(arguments[name])):
            blockers.append("invalid_" + name)
    for name in ("remote_root", "remote_workdir"):
        value = str(arguments.get(name) or "")
        if value and (not value.startswith("/") or ".." in Path(value).parts
                      or any(ord(char) < 32 or ord(char) == 127 for char in value)):
            blockers.append("invalid_" + name)
    return blockers


class NativeProjectEngine:
    """Share transport-independent daily action sequencing across engines."""

    engine_id: str
    adapter_version: str

    def __init__(self, runtime: Any):
        self.runtime = runtime

    def call(self, action: str, arguments: dict) -> dict:
        args = {**arguments, "engine": self.engine_id}
        try:
            if action == "prepare":
                return self.runtime.prepare(args, self.sources(args), self.check)
            if action == "submit":
                errors = resource_blockers(args)
                plan = args.get("_project_preparation_plan") or {}
                if plan.get("engine_adapter_version") != self.adapter_version:
                    errors.append("engine_adapter_changed_check_stale")
                if errors:
                    return {"status": "blocked", "blockers": errors, "can_submit": False}
                script = self.script(args)
                expected_script = plan.get("check", {}).get("slurm_script_sha256")
                if expected_script and hashlib.sha256(script.encode()).hexdigest() != expected_script:
                    return {"status": "blocked", "blockers": ["submission_script_changed_check_stale"], "can_submit": False}
                return self.runtime.submit(args, script, self.output_names(args))
            if action == "status":
                result = self.runtime.observe(args, self.log_names(args))
                if result.get("logs"):
                    result["progress"] = self.progress(result["logs"], args)
                return result
            if action == "collect":
                requested = args.get("artifact_names") or self.output_names(args)
                if not isinstance(requested, list) or any(name not in self.output_names(args) for name in requested):
                    return {"status": "blocked", "blockers": ["artifact_not_in_engine_allowlist"]}
                return self.runtime.collect(args, requested)
            if action == "analyze":
                return self.runtime.analyze(args, self.parse)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            return {"status": "blocked", "blockers": [str(exc)], "can_submit": False,
                    "engine": self.engine_id, "engine_adapter_version": self.adapter_version}
        return {"status": "blocked", "blockers": ["engine_project_action_not_supported"]}

    def sources(self, arguments: dict) -> dict[str, Path]:
        raise NotImplementedError

    def check(self, contents: dict[str, bytes], arguments: dict) -> dict:
        raise NotImplementedError

    def script(self, arguments: dict) -> str:
        raise NotImplementedError

    def output_names(self, arguments: dict) -> list[str]:
        raise NotImplementedError

    def log_names(self, arguments: dict) -> list[str]:
        return self.output_names(arguments)[:4]

    def progress(self, logs: list[dict], arguments: dict) -> dict:
        return {"status": "not_provided", "percentage": None}

    def parse(self, workdir: Path, arguments: dict) -> dict:
        raise NotImplementedError

    def recover_geometry(self, arguments: dict, source: dict, record: dict) -> dict:
        """Create one new native input from a verified parent artifact."""
        try:
            return self.runtime.recover_geometry(arguments, source, record, self)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            return {"status": "blocked", "blockers": getattr(exc, "blockers", [str(exc)]), "can_submit": False}

    def recovery_artifact_name(self, arguments: dict) -> str:
        raise ValueError("native_final_geometry_recovery_not_supported_for_engine")

    def final_geometry_inputs(self, inputs: dict[str, bytes], output: Path, arguments: dict) -> dict[str, bytes]:
        raise ValueError("native_final_geometry_recovery_not_supported_for_engine")
