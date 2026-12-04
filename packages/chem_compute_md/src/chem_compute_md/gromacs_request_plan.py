"""Build bounded GROMACS request and resource plans without executing processes."""

from __future__ import annotations

import math
import posixpath
import re
from pathlib import Path, PurePosixPath
from typing import Any

from chem_compute_core.runtime_support import (
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    normalize_remote_target,
    optional_string,
    remote_read_path_blocker,
)

from chem_compute_md.msd_profile import GromacsMsdParameters
from chem_compute_md.rdf_profile import GromacsRdfParameters

GROMACS_MAX_NODES = 4


GROMACS_MAX_CPUS = 256


GROMACS_MAX_WALLTIME_SECONDS = 7 * 24 * 60 * 60


GROMACS_DEFAULT_ARTIFACTS = ("{deffnm}.log", "{deffnm}.edr", "{deffnm}.xtc", "{deffnm}.gro")


GROMACS_ANALYSIS_KINDS = {"energy", "msd", "rdf"}


GROMACS_ANALYSIS_SOURCE_SUFFIXES = {
    "energy": frozenset({".edr"}),
    "msd": frozenset({".xtc", ".trr"}),
    "rdf": frozenset({".xtc", ".trr", ".tng"}),
}


_SAFE_BASENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")


_SAFE_MODULE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*(?:/[A-Za-z0-9][A-Za-z0-9_.+-]*)*$")


_JOB_ID_RE = re.compile(r"^[0-9]+(?:_[0-9]+)?$")


def _declared_ssh_hosts() -> set[str]:
    """Concrete (non-wildcard) Host aliases from the user's SSH config."""

    config = Path.home() / ".ssh" / "config"
    hosts: set[str] = set()
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return hosts
    for line in lines:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].lower() == "host":
            hosts.update(h for h in parts[1:] if not any(c in h for c in "*?!"))
    return hosts


def _gromacs_run_plan(arguments: JsonDict, *, run_id: str) -> tuple[JsonDict, list[str]]:
    operation = str(arguments.get("operation") or "").strip().lower()
    target = normalize_remote_target(optional_string(arguments.get("target")))
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    runtime_prefix = arguments.get("runtime_prefix")
    module = optional_string(arguments.get("module")) or (
        None if runtime_prefix is not None else "GROMACS/2022"
    )
    executable = optional_string(arguments.get("executable")) or (
        "gmx" if runtime_prefix is not None else "gmx_mpi"
    )
    requested_tpr_path = optional_string(arguments.get("tpr_path"))
    tpr_path = requested_tpr_path or "md.tpr"
    deffnm = optional_string(arguments.get("deffnm")) or "md"
    job_name = optional_string(arguments.get("job_name")) or deffnm
    blockers: list[str] = []
    raw_resources = arguments.get("resources")
    if raw_resources is not None and not isinstance(raw_resources, dict):
        blockers.append("gromacs_resources_invalid")
        raw_resources = {}
    resources = raw_resources or {}

    remote_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    # Known targets: the configured default, or a Host declared in ~/.ssh/config.
    if target != REMOTE_DEFAULT_TARGET and target not in _declared_ssh_hosts():
        blockers.append("remote_target_unknown")
    if not remote_workdir:
        blockers.append("remote_workdir_required")
        remote_workdir = "/"
    else:
        if _remote_path_has_control_characters(remote_workdir):
            blockers.append("gromacs_remote_workdir_invalid")
        path_blocker = remote_read_path_blocker(remote_workdir, remote_root=remote_root)
        if path_blocker:
            blockers.append(path_blocker)
    if runtime_prefix is not None:
        if operation != "analyze":
            blockers.append("gromacs_runtime_prefix_analysis_only")
        if module:
            blockers.append("gromacs_runtime_module_conflict")
        if (
            not isinstance(runtime_prefix, str)
            or not runtime_prefix.startswith("/")
            or runtime_prefix != runtime_prefix.strip()
            or _remote_path_has_control_characters(runtime_prefix)
            or ".." in runtime_prefix.split("/")
            or "\\" in runtime_prefix
        ):
            blockers.append("gromacs_runtime_prefix_invalid")
        else:
            path_blocker = remote_read_path_blocker(runtime_prefix, remote_root=remote_root)
            if path_blocker:
                blockers.append(path_blocker)
    if module and not _SAFE_MODULE_RE.fullmatch(module):
        blockers.append("gromacs_module_invalid")
    if not _SAFE_BASENAME_RE.fullmatch(executable):
        blockers.append("gromacs_executable_invalid")
    for name, value in (("deffnm", deffnm), ("job_name", job_name)):
        if not _SAFE_BASENAME_RE.fullmatch(value) or ".." in value:
            blockers.append(f"gromacs_{name}_invalid")

    resolved_tpr = _gromacs_remote_path(remote_workdir, tpr_path)
    if resolved_tpr is None:
        blockers.append("gromacs_tpr_path_invalid")
        resolved_tpr = remote_workdir

    expected_identity = arguments.get("expected_input_identity")
    expected_tpr_sha256 = None
    if expected_identity is not None:
        name = PurePosixPath(tpr_path).name
        if (
            not isinstance(expected_identity, dict)
            or set(expected_identity) != {name}
            or not isinstance(expected_identity.get(name), dict)
            or not re.fullmatch(r"[a-f0-9]{64}", str(expected_identity[name].get("sha256") or ""))
        ):
            blockers.append("gromacs_prepared_input_identity_invalid")
        else:
            expected_tpr_sha256 = expected_identity[name]["sha256"]

    resource_plan, resource_blockers = _gromacs_resources(resources)
    blockers.extend(resource_blockers)
    artifact_names = [str(item) for item in arguments.get("artifact_names") or []]
    if not artifact_names:
        artifact_names = [item.format(deffnm=deffnm) for item in GROMACS_DEFAULT_ARTIFACTS]
    invalid_artifacts = [name for name in artifact_names if not _SAFE_BASENAME_RE.fullmatch(name)]
    if invalid_artifacts:
        blockers.append("gromacs_artifact_name_invalid")
        artifact_names = []

    job_id = optional_string(arguments.get("job_id"))
    if operation == "status" and (not job_id or not _JOB_ID_RE.fullmatch(job_id)):
        blockers.append("gromacs_job_id_required")
    if operation in {"submit", "collect"} and not requested_tpr_path:
        blockers.append("gromacs_tpr_path_required")

    analysis_kind = optional_string(arguments.get("analysis_kind"))
    analysis_source_path = optional_string(arguments.get("analysis_source_path"))
    analysis_output_name = optional_string(arguments.get("analysis_output_name"))
    analysis_selection = optional_string(arguments.get("analysis_selection"))
    analysis_index_path = optional_string(arguments.get("analysis_index_path"))
    resolved_analysis_source = None
    resolved_analysis_index = None
    rdf_parameters = None
    msd_parameters = None
    energy_window: dict[str, Any] = {}
    if operation == "analyze":
        if analysis_kind not in GROMACS_ANALYSIS_KINDS:
            blockers.append("gromacs_analysis_kind_required")
        if not analysis_source_path:
            blockers.append("gromacs_analysis_source_required")
        else:
            resolved_analysis_source = _gromacs_remote_path(remote_workdir, analysis_source_path)
            if resolved_analysis_source is None:
                blockers.append("gromacs_analysis_source_invalid")
            elif (
                analysis_kind in GROMACS_ANALYSIS_SOURCE_SUFFIXES
                and Path(analysis_source_path).suffix.lower()
                not in GROMACS_ANALYSIS_SOURCE_SUFFIXES[analysis_kind]
            ):
                blockers.append("gromacs_analysis_source_type_invalid")
        if not analysis_output_name or not _SAFE_BASENAME_RE.fullmatch(analysis_output_name):
            blockers.append("gromacs_analysis_output_name_invalid")
        elif Path(analysis_output_name).suffix.lower() != ".xvg":
            blockers.append("gromacs_analysis_output_type_invalid")
        if not analysis_selection or _remote_path_has_control_characters(analysis_selection):
            blockers.append("gromacs_analysis_selection_invalid")
        if analysis_kind in {"msd", "rdf"} and not requested_tpr_path:
            blockers.append("gromacs_tpr_path_required")
        if analysis_kind == "energy":
            for field in ("analysis_start_ps", "analysis_end_ps"):
                if field not in arguments:
                    continue
                value = arguments[field]
                try:
                    valid = type(value) in (int, float) and math.isfinite(value)
                except OverflowError:
                    valid = False
                if not valid or value < 0 or (field == "analysis_end_ps" and value == 0):
                    blockers.append("gromacs_energy_time_window_invalid")
                else:
                    energy_window[field] = value
            if (
                len(energy_window) == 2
                and energy_window["analysis_end_ps"] <= energy_window["analysis_start_ps"]
            ):
                blockers.append("gromacs_energy_time_window_invalid")
        if analysis_kind == "msd":
            if not requested_tpr_path or Path(requested_tpr_path).suffix.lower() != ".tpr":
                blockers.append("gromacs_msd_tpr_required")
            try:
                msd_parameters = GromacsMsdParameters.model_validate(
                    {key: arguments.get(key) for key in GromacsMsdParameters.model_fields}
                ).observation()
            except ValueError:
                blockers.append("gromacs_msd_parameters_invalid")
        if analysis_kind == "rdf":
            if not requested_tpr_path or Path(requested_tpr_path).suffix.lower() != ".tpr":
                blockers.append("gromacs_rdf_tpr_required")
            try:
                rdf_parameters = GromacsRdfParameters.model_validate(
                    {key: arguments.get(key) for key in GromacsRdfParameters.model_fields}
                ).observation()
            except ValueError:
                blockers.append("gromacs_rdf_parameters_invalid")
        if analysis_index_path:
            if analysis_kind == "energy":
                blockers.append("gromacs_energy_index_not_supported")
            resolved_analysis_index = _gromacs_remote_path(remote_workdir, analysis_index_path)
            if resolved_analysis_index is None:
                blockers.append("gromacs_analysis_index_path_invalid")
        if resolved_analysis_source and analysis_output_name:
            resolved_output = posixpath.join(remote_workdir, analysis_output_name)
            if resolved_output == resolved_analysis_source:
                blockers.append("gromacs_analysis_output_overlaps_source")
        artifact_names = [analysis_output_name] if analysis_output_name else []

    analysis_dir = None
    if operation == "analyze" and remote_root:
        from chem_compute_core.project_runtime_ports import directory_path

        try:
            analysis_dir = str(
                directory_path(
                    remote_root,
                    arguments.get("analysis_dir")
                    or f"analyses/{Path(remote_workdir).name}_{analysis_kind}_01",
                    role="analyses",
                    remote=True,
                )
            )
        except ValueError as exc:
            blockers.append(str(exc))
    plan: JsonDict = {
        "run_id": run_id,
        "operation": operation,
        "target": target,
        "remote_workdir": remote_workdir,
        "remote_root": remote_root,
        "tpr_path": resolved_tpr,
        "expected_tpr_sha256": expected_tpr_sha256,
        "deffnm": deffnm,
        "job_name": job_name,
        "module": module,
        "executable": executable,
        **({"runtime_prefix": runtime_prefix} if runtime_prefix is not None else {}),
        "resources": resource_plan,
        "artifact_names": artifact_names,
        "job_id": job_id,
        "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
        "execution_location": "remote_cluster",
        "local_engine_installation_required": False,
        "analysis_kind": analysis_kind,
        "analysis_source_path": resolved_analysis_source,
        "analysis_output_name": analysis_output_name,
        "analysis_dir": analysis_dir,
        "analysis_selection": analysis_selection,
        "analysis_index_path": resolved_analysis_index,
        **energy_window,
        **({"rdf_parameters": rdf_parameters} if analysis_kind == "rdf" else {}),
        **({"msd_parameters": msd_parameters} if analysis_kind == "msd" else {}),
    }
    return plan, blockers


def _gromacs_remote_path(remote_workdir: str, value: str) -> str | None:
    raw = value.strip()
    if not raw or _remote_path_has_control_characters(raw) or "\\" in raw or ".." in raw.split("/"):
        return None
    if raw.startswith("/"):
        candidate = posixpath.normpath(raw)
    else:
        candidate = posixpath.normpath(posixpath.join(remote_workdir, raw))
    if not (candidate == remote_workdir or candidate.startswith(remote_workdir.rstrip("/") + "/")):
        return None
    return candidate


def _gromacs_resources(resources: JsonDict) -> tuple[JsonDict, list[str]]:
    blockers: list[str] = []
    nodes = _positive_resource(resources.get("nodes"), default=1)
    cpu_values = [
        _positive_resource(resources[key], default=1)
        for key in ("cpus_per_task", "cpus", "ntasks")
        if key in resources
    ]
    cpus = cpu_values[0] if cpu_values else 1
    if len(set(cpu_values)) > 1:
        blockers.append("gromacs_resource_cpus_conflicting")
    walltime = str(resources.get("walltime") or "00:10:00")
    seconds = _walltime_seconds(walltime)
    if nodes <= 0:
        blockers.append("gromacs_resource_nodes_invalid")
    elif nodes > GROMACS_MAX_NODES:
        blockers.append("gromacs_resource_nodes_exceeded")
    if cpus <= 0:
        blockers.append("gromacs_resource_cpus_invalid")
    elif cpus > GROMACS_MAX_CPUS:
        blockers.append("gromacs_resource_cpus_exceeded")
    if seconds <= 0:
        blockers.append("gromacs_walltime_invalid")
    elif seconds > GROMACS_MAX_WALLTIME_SECONDS:
        blockers.append("gromacs_resource_walltime_exceeded")
    partition = optional_string(resources.get("partition"))
    if partition and not _SAFE_BASENAME_RE.fullmatch(partition):
        blockers.append("gromacs_partition_invalid")
        partition = None
    memory = optional_string(resources.get("mem"))
    if memory and not re.fullmatch(r"[1-9]\d*[KMGT](?:B)?", memory, re.I):
        blockers.append("gromacs_memory_invalid")
    if memory:
        memory = memory.upper().removesuffix("B")
    return (
        {
            "nodes": nodes,
            "cpus_per_task": cpus,
            "walltime": walltime,
            "walltime_seconds": seconds,
            "partition": partition,
            **({"mem": memory} if memory else {}),
        },
        blockers,
    )


def _positive_resource(value: object, *, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return 0
    if isinstance(value, str) and not value.strip().isdigit():
        return 0
    try:
        parsed = int(value)
    except ValueError:
        return 0
    return parsed if parsed > 0 else 0


def _walltime_seconds(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) not in {2, 3} or any(not part.isdigit() for part in parts):
        return 0
    numbers = [int(part) for part in parts]
    if len(numbers) == 2:
        hours, minutes = numbers
        seconds = 0
    else:
        hours, minutes, seconds = numbers
    if minutes >= 60 or seconds >= 60:
        return 0
    return hours * 3600 + minutes * 60 + seconds


def _gromacs_resource_scope(plan: JsonDict) -> JsonDict:
    resources = dict(plan.get("resources") or {})
    if resources.get("cpus_per_task") is not None:
        resources["ntasks"] = resources["cpus_per_task"]
    return resources


def _remote_path_has_control_characters(value: str) -> bool:
    return any(ord(character) < 0x20 or ord(character) == 0x7F for character in value)
