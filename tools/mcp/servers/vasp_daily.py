"""Bounded, project-authorized VASP submission without research approval services."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from chem_compute_core.slurm_queue import validate_dependency
from chem_mcp_shared import (
    JsonDict,
    quote_linux,
    remote_project_root_for_target,
    run_remote_process,
)
from cluster_jobsub import (
    jobsub_generation_guard,
    plan_jobsub_submission,
    resolve_jobsub_profile,
)
from daily_execution import active_queue_guard as _active_queue_guard
from daily_execution import submit_daily_script

from servers import vasp
from servers.authorization import (
    parse_resource_memory_mb,
    parse_walltime_seconds,
    record_project_execution,
    validate_project_lease_scope,
)

_INPUTS = ("INCAR", "POSCAR", "KPOINTS", "POTCAR")
_OUTPUTS = ("OUTCAR", "OSZICAR", "vasprun.xml", "CONTCAR")
_NO_OVERWRITE = (
    *_OUTPUTS,
    "WAVECAR",
    "CHGCAR",
    "CHG",
    "EIGENVAL",
    "DOSCAR",
    "PROCAR",
    "XDATCAR",
    "LOCPOT",
    "PARCHG",
    "REPORT",
    "vasp.out",
    "vasp.err",
    "stdout",
    "stderr",
)


def resolve_partition_walltime(
    arguments: JsonDict, target: str, partition: str
) -> tuple[str | None, JsonDict, str | None]:
    """Resolve Slurm's effective default for an omitted walltime."""
    fixture = arguments.get("fixture_partition_stdout")
    if fixture is not None:
        stdout = str(fixture)
    else:
        execution = run_remote_process(
            target=target,
            remote_command="scontrol show partition -o",
            timeout_seconds=int(arguments.get("timeout_seconds") or 60),
            tool_id="scontrol-partitions",
            side_effect_level="P3_remote_probe",
        )
        if execution.get("status") != "completed":
            return None, {"status": execution.get("status")}, "partition_limits_unavailable"
        stdout = str(execution.get("stdout") or "")
    requested = set(partition.split(","))
    rows = {}
    for line in stdout.splitlines():
        fields = dict(re.findall(r"(?:^|\s)(PartitionName|DefaultTime|MaxTime)=(\S+)", line))
        name = fields.get("PartitionName")
        if name in requested and name is not None:
            rows[name] = {"default_time": fields.get("DefaultTime"), "max_time": fields.get("MaxTime")}
    if set(rows) != requested or any(None in row.values() for row in rows.values()):
        return None, {"status": "unavailable", "partitions": rows}, "partition_limits_missing"
    details = {"status": "unavailable", "partitions": rows}
    effective_times: set[str] = set()
    for row in rows.values():
        default = str(row["default_time"]).upper()
        maximum = str(row["max_time"]).upper()
        effective = maximum if default == "NONE" else default
        limit_seconds = _partition_time_seconds(maximum)
        effective_seconds = _partition_time_seconds(effective)
        if (
            (maximum != "UNLIMITED" and limit_seconds is None)
            or (effective != "UNLIMITED" and effective_seconds is None)
            or (limit_seconds is not None and (
                effective_seconds is None or effective_seconds > limit_seconds
            ))
        ):
            return None, details, "partition_walltime_invalid"
        if effective_seconds is not None:
            hours, remainder = divmod(effective_seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            effective = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        effective_times.add(effective)
    if len(effective_times) != 1:
        return None, details, "partition_limits_conflicting"
    walltime = effective_times.pop()
    return walltime, {**details, "status": "resolved", "effective_walltime": walltime}, None


def _partition_time_seconds(value: str) -> int | None:
    match = re.fullmatch(r"(?:(\d+)-)?(\d+):([0-5]\d):([0-5]\d)", value)
    if match is None:
        return None
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return (days * 86400 + hours * 3600 + minutes * 60 + seconds) or None


def inspect_neb_input_tree(arguments: JsonDict, snapshot: Path) -> JsonDict:
    """Re-read the exact candidate-bound image tree before the scheduler boundary."""
    from chem_compute_vasp.daily_science import incar_values
    from chem_compute_vasp.modeling import NebCandidatePath, review_neb_candidate_path

    result: JsonDict = {"status": "blocked", "blockers": [], "input_identity": {}}
    blockers = result["blockers"]
    incar = incar_values((snapshot / "INCAR").read_text(encoding="utf-8"))
    count_text = incar.get("IMAGES", "")
    if not re.fullmatch(r"[1-9][0-9]?", count_text):
        blockers.append("neb_image_count_invalid")
        return result
    count = int(count_text)
    image_ids = [f"{index:02d}" for index in range(count + 2)]
    local_path = arguments.get("neb_path")
    if not local_path:
        bundle = arguments.get("local_bundle_dir") or (arguments.get("_project_preparation_plan") or {}).get("local_bundle_dir")
        if bundle and (Path(bundle) / "neb-path.json").is_file():
            local_path = json.loads((Path(bundle) / "neb-path.json").read_text())
    names = [*(["neb-path.json"] if not local_path else []), *(image + "/POSCAR" for image in image_ids)]
    workdir = str(arguments["workdir"])
    command = [
        "set -euo pipefail",
        f"root=$(readlink -f -- {quote_linux(str(arguments['remote_root']))})",
        f"path=$(readlink -f -- {quote_linux(workdir)})",
        'case "$path" in "$root"/*) ;; *) exit 64;; esac',
        'cd -- "$path"',
        'for image in [0-9]*; do',
        '  [[ "$image" =~ ^[0-9]+$ ]] || continue',
        '  test -e "$image" || test -L "$image" || continue',
        '  test ! -L "$image"; test -d "$image"',
        '  printf "DIR %s\\n" "$image"',
        "done",
    ]
    for name in names:
        quoted = quote_linux(name)
        command.extend(
            [
                f"test ! -L {quoted}; test -s {quoted}",
                f"bytes=$(wc -c < {quoted} | tr -d '[:space:]'); test \"$bytes\" -le 8000000",
                f"before=$(sha256sum -- {quoted} | cut -d ' ' -f 1)",
                f"printf 'FILE %s %s %s ' {quoted} \"$before\" \"$bytes\"",
                f"base64 < {quoted} | tr -d '\\n'; printf '\\n'",
                f"test \"$before\" = \"$(sha256sum -- {quoted} | cut -d ' ' -f 1)\"",
            ]
        )
    execution = run_remote_process(
        target=arguments["target"],
        remote_command="bash -lc " + quote_linux("\n".join(command)),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        tool_id="vasp_neb_input_identity",
        side_effect_level="P3_remote_probe",
    )
    result["execution_status"] = execution.get("status")
    if execution.get("status") != "completed":
        blockers.append("neb_input_tree_read_failed")
        return result
    observed_dirs, files = [], {}
    try:
        for line in str(execution.get("stdout") or "").splitlines():
            if line.startswith("DIR "):
                observed_dirs.append(line[4:])
                continue
            match = re.fullmatch(r"FILE ([A-Za-z0-9_./-]+) ([a-f0-9]{64}) ([0-9]+) (\S+)", line)
            if match is None or match[1] not in names or match[1] in files:
                raise ValueError("neb_input_tree_observation_invalid")
            data = base64.b64decode(match[4], validate=True)
            if len(data) != int(match[3]) or hashlib.sha256(data).hexdigest() != match[2]:
                raise ValueError("neb_input_tree_observation_hash_mismatch")
            files[match[1]] = data
        if sorted(observed_dirs, key=int) != image_ids or set(files) != set(names):
            raise ValueError("neb_image_count_mismatch")
        path = NebCandidatePath.model_validate(local_path or json.loads(files["neb-path.json"]))
        review = review_neb_candidate_path(path)
        if path.intermediate_image_count != count:
            raise ValueError("neb_images_incar_mismatch")
        if review.get("status") != "ok":
            blockers.extend(review.get("blockers") or ["neb_path_review_blocked"])
        for image in review["images"]:
            name = image["image_id"] + "/POSCAR"
            if files[name] != image["poscar_content"].encode("utf-8"):
                raise ValueError("neb_image_candidate_hash_mismatch:" + name)
        if files["00/POSCAR"] != (snapshot / "POSCAR").read_bytes():
            raise ValueError("neb_initial_root_poscar_mismatch")
        with tempfile.TemporaryDirectory(prefix="chem-neb-input-") as raw:
            local = Path(raw)
            for name, data in files.items():
                destination = local / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
            consistency = vasp.vasp_neb_input_consistency_gate(
                {
                    "initial_poscar": str(local / "00/POSCAR"),
                    "final_poscar": str(local / image_ids[-1] / "POSCAR"),
                    "neb_images": count,
                    "incar": incar,
                }
            )
            family = vasp.check_neb(local, incar, {}, {}, "preflight")
        blockers.extend(consistency["blockers"])
        blockers.extend(family["blockers"])
        result.update(
            input_identity={
                name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                for name, data in files.items()
            },
            image_ids=image_ids,
            review=review,
            consistency=consistency,
            family_check={"status": "BLOCK" if family["blockers"] else "ok", **family},
        )
    except (ValueError, TypeError, KeyError, OSError) as exc:
        blockers.append(str(exc) or "neb_input_tree_invalid")
    result["status"] = "blocked" if blockers else "ok"
    return result


def validate_reviewed_slurm_script(
    script: str,
    digest: str,
    resources: JsonDict,
    job_name: str,
    remote_workdir: str | None = None,
) -> list[str]:
    """Check the scheduler header without disturbing the reviewed shell body."""
    if not isinstance(script, str) or not isinstance(digest, str):
        raise ValueError("reviewed_slurm_script_and_sha256_required")
    try:
        payload = script.encode("utf-8")
    except UnicodeError as exc:
        raise ValueError("reviewed_slurm_script_invalid") from exc
    if not re.fullmatch(r"[a-fA-F0-9]{64}", digest) or hashlib.sha256(
        payload
    ).hexdigest() != digest.lower():
        raise ValueError("reviewed_slurm_script_sha256_mismatch")
    if not 0 < len(payload) <= 16384 or any(c in script for c in "\r\x00"):
        raise ValueError("reviewed_slurm_script_invalid")
    lines = script.split("\n")
    if not re.fullmatch(r"#!(?:/bin/bash(?: -l)?|/usr/bin/env bash)", lines[0]):
        raise ValueError("reviewed_slurm_script_bash_shebang_required")
    options = {}
    aliases = {
        "-n": "ntasks",
        "-N": "nodes",
        "-p": "partition",
        "-J": "job-name",
        "-t": "time",
        "-c": "cpus-per-task",
        "-w": "nodelist",
        "-o": "output",
        "-e": "error",
        "-x": "exclude",
        "-D": "chdir",
    }
    body_started = False
    for line in lines[1:]:
        if line.startswith("#SLURM"):
            # sbatch also recognizes this deprecated directive prefix.
            raise ValueError("reviewed_slurm_script_directive_invalid")
        if line.startswith("#SBATCH"):
            match = re.fullmatch(
                r"#SBATCH[ \t]+(?:(--[a-z][a-z-]*)|(-[A-Za-z])"
                r")(?:=([A-Za-z0-9_./:%,+@-]+)|[ \t]+([A-Za-z0-9_./:%,+@-]+))?[ \t]*",
                line,
            )
            if match is None:
                raise ValueError("reviewed_slurm_script_directive_invalid")
            long_option, short_option, equals_value, separated_value = match.groups()
            if long_option:
                name = long_option[2:]
            else:
                name = aliases.get(short_option)
                if name is None:
                    raise ValueError("reviewed_slurm_script_directive_invalid")
            if body_started or name in options:
                raise ValueError("reviewed_slurm_script_directive_invalid")
            options[name] = equals_value or separated_value
        elif line.strip() and not line.lstrip().startswith("#"):
            body_started = True
    for name, expected in {
        "job-name": job_name,
        "partition": resources["partition"],
        "nodes": str(resources["nodes"]),
        "cpus-per-task": "1",
    }.items():
        if options.pop(name, "1" if name == "cpus-per-task" else None) != expected:
            raise ValueError(f"reviewed_slurm_script_resource_mismatch:{name}")
    whole_node = resources.get("whole_node") is True
    if whole_node:
        if options.pop("ntasks", None) is not None or options.pop("ntasks-per-node", "1") != "1":
            raise ValueError("reviewed_slurm_script_resource_mismatch:ntasks-per-node")
        if "exclusive" not in options:
            raise ValueError("reviewed_slurm_script_exclusive_required")
    elif options.pop("ntasks", None) != str(resources["ntasks"]):
        raise ValueError("reviewed_slurm_script_resource_mismatch:ntasks")
    script_walltime = options.pop("time", None)
    requested_walltime = str(resources.get("walltime") or "")
    if requested_walltime.upper() == "UNLIMITED":
        walltime_matches = script_walltime is None
    else:
        walltime_matches = parse_walltime_seconds(script_walltime) == parse_walltime_seconds(
            requested_walltime
        )
    if not walltime_matches:
        raise ValueError("reviewed_slurm_script_resource_mismatch:time")
    mem = options.pop("mem", "")
    if (mem != "" and not re.fullmatch(r"[1-9][0-9]*[KMGT]?", mem or "", re.I)) or (
        parse_resource_memory_mb(mem) != parse_resource_memory_mb(resources.get("mem"))
    ):
        raise ValueError("reviewed_slurm_script_resource_mismatch:mem")
    host_text = options.pop("nodelist", None)
    hosts = host_text.split(",") if host_text else []
    if (
        len(hosts) != len(set(hosts))
        or (hosts and len(hosts) < resources["nodes"])
        or (not whole_node and not hosts)
        or any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", host) for host in hosts)
    ):
        raise ValueError("reviewed_slurm_script_explicit_nodelist_required")
    exclusions = (options.pop("exclude", None) or "").split(",")
    if exclusions != [""] and any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", host) for host in exclusions):
        raise ValueError("reviewed_slurm_script_exclude_invalid")
    if not set(resources.get("exclude_nodes") or []).issubset(exclusions):
        raise ValueError("reviewed_slurm_script_resource_mismatch:exclude")
    script_workdir = options.pop("chdir", None)
    if script_workdir is not None and (
        remote_workdir is None
        or PurePosixPath(script_workdir) != PurePosixPath(remote_workdir)
    ):
        raise ValueError("reviewed_slurm_script_resource_mismatch:chdir")
    signal = options.pop("signal", None)
    if signal is not None and not re.fullmatch(
        r"(?:B|R):(?:TERM|INT|USR1|USR2|HUP|QUIT|KILL|CONT|STOP)@[1-9][0-9]*",
        signal,
    ):
        raise ValueError("reviewed_slurm_script_directive_invalid:signal")
    if "exclusive" in options and options.pop("exclusive") is not None:
        raise ValueError("reviewed_slurm_script_directive_invalid:exclusive")
    for name in ("output", "error"):
        if name in options and not re.fullmatch(
            r"[A-Za-z0-9_][A-Za-z0-9_.-]*%j[A-Za-z0-9_.-]*", options.pop(name) or ""
        ):
            raise ValueError(f"reviewed_slurm_script_directive_invalid:{name}")
    if options:
        raise ValueError(f"reviewed_slurm_script_directive_unsupported:{min(options)}")
    return hosts


def _json_digest(value) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class VaspDailyRequest:
    """Validated submission parameters shared by the daily VASP steps."""

    dry_run: bool
    launcher_name: str
    dependency: str
    target: str
    workdir: str
    root: str
    resources: JsonDict
    whole_node: bool
    excluded_nodes: list[str]
    family: str
    module: str
    executable: str
    mpi_library: str
    mpi_type: str
    logical_id: str
    job_name: str
    jobsub_profile: JsonDict | None
    partition: str
    unlimited_walltime: bool
    authorized_nodes: list[str]
    reviewed: str | None
    reviewed_sha256: str | None
    reviewed_nodes: list[str] | None
    checked: JsonDict
    has_lease: bool
    authorization: JsonDict



def _normalize_daily_request(arguments, result, *, render_only, plan_only):
    blockers = result["blockers"]
    dry_run = arguments.get("dry_run", True)
    launcher_name = arguments.get("launcher", "srun")
    if launcher_name not in {"srun", "mpirun"}:
        blockers.append("launcher_must_be_srun_or_mpirun")
    if arguments.get("array") is not None or resources_array(arguments):
        blockers.append("array_requires_independent_task_workdirs_use_project_batch")
    dependency = str(arguments.get("scheduler_dependency") or arguments.get("dependency") or "")
    if (
        arguments.get("scheduler_dependency")
        and arguments.get("dependency")
        and arguments["scheduler_dependency"] != arguments["dependency"]
    ):
        blockers.append("scheduler_dependency_conflicting_aliases")
    try:
        validate_dependency(dependency)
    except ValueError as exc:
        blockers.append(str(exc))
    target = str(arguments.get("target") or "").strip()
    workdir = str(arguments.get("workdir") or "")
    configured_root, root_error = remote_project_root_for_target(target or None, fallback_root=os.environ.get("CHEM_REMOTE_PROJECT_ROOT") or None)
    root = str(arguments.get("remote_root") or configured_root or "")
    if not root:
        blockers.append(root_error or "remote_root_not_configured")
    resources = dict(arguments.get("resources") or {})
    whole_node = resources.get("whole_node") is True
    if "whole_node" in resources and type(resources["whole_node"]) is not bool:
        blockers.append("whole_node_must_be_boolean")
    if whole_node:
        if "ntasks" in resources:
            blockers.append("whole_node_uses_max_ntasks_instead_of_ntasks")
        resources["ntasks"] = resources.get("max_ntasks")
        if resources.get("nodes") != 1:
            blockers.append("whole_node_requires_single_node")
    excluded_nodes = resources.get("exclude_nodes", [])
    if not isinstance(excluded_nodes, list) or any(
        not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name)
        for name in excluded_nodes
    ):
        blockers.append("exclude_nodes_invalid")
    if not arguments.get("task_family"):
        blockers.append("explicit_task_family_required")
    family = vasp.normalize_task_family(str(arguments.get("task_family") or ""))
    if family not in vasp.TASK_FAMILY_CHECKS:
        blockers.append("unsupported_task_family")
    module = str(arguments.get("module") or os.environ.get("CHEM_COMPUTE_VASP_MODULE") or "")
    executable = str(
        arguments.get("executable") or os.environ.get("CHEM_COMPUTE_VASP_EXECUTABLE") or "vasp_std"
    )
    mpi_library = str(
        arguments.get("mpi_library") or os.environ.get("CHEM_COMPUTE_VASP_PMI_LIBRARY") or ""
    )
    mpi_type = str(arguments.get("mpi_type") or os.environ.get("CHEM_COMPUTE_VASP_MPI_TYPE") or "")
    logical_id = str(arguments.get("logical_task_id") or PurePosixPath(workdir).name)
    job_name = str(arguments.get("job_name") or logical_id)
    try:
        jobsub_profile = resolve_jobsub_profile(arguments, target)
    except (ValueError, TypeError):
        blockers.append("jobsub_profile_invalid")
        return None
    if jobsub_profile:
        if whole_node:
            blockers.append("jobsub_requires_explicit_ntasks")
        if render_only:
            blockers.append("jobsub_requires_individual_submission")
        if arguments.get("reviewed_slurm_script") is not None:
            blockers.append("jobsub_and_reviewed_slurm_script_conflict")
        if any(arguments.get(field) for field in ("module", "mpi_library", "mpi_type")):
            blockers.append("jobsub_owns_runtime_setup")
        launcher_name = "mpirun"
        module = ""
        executable = "vasp_" + jobsub_profile.get("variant", "std")
    if not isinstance(dry_run, bool):
        blockers.append("dry_run_must_be_boolean")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", target):
        blockers.append("explicit_remote_target_required")
    for label, value in (("workdir", workdir), ("remote_root", root)):
        if (
            not value.startswith("/")
            or ".." in PurePosixPath(value).parts
            or any(c in value for c in "\r\n\x00")
        ):
            blockers.append(f"{label}_invalid")
    if root == "/" or not workdir.startswith(root.rstrip("/") + "/"):
        blockers.append("remote_workdir_outside_project_root")
    for key in ("nodes", "ntasks"):
        value = resources.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            field = "max_ntasks" if whole_node and key == "ntasks" else key
            blockers.append(f"explicit_{field}_required")
    if "mem" in resources:
        memory_mb = parse_resource_memory_mb(resources["mem"])
        if memory_mb is None or not memory_mb.is_integer():
            blockers.append("memory_must_be_positive_whole_megabytes")
        else:
            resources["mem"] = f"{int(memory_mb)}M"
    if not blockers and resources["ntasks"] < resources["nodes"]:
        blockers.append("ntasks_must_cover_requested_nodes")
    partition = str(resources.get("partition") or "")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:,[A-Za-z0-9_][A-Za-z0-9_.-]*)*", partition):
        blockers.append("partition_invalid")
    walltime = str(resources.get("walltime") or "")
    if not walltime and not blockers:
        resolved_walltime, partition_limits, error = resolve_partition_walltime(
            arguments, target, partition
        )
        result["partition_limits"] = partition_limits
        if error:
            blockers.append(error)
        else:
            resources["walltime"] = resolved_walltime
            walltime = str(resolved_walltime)
    unlimited_walltime = walltime.upper() == "UNLIMITED"
    if walltime and not unlimited_walltime and (
        not re.fullmatch(r"[0-9]+(?::[0-9]{1,2}){1,2}", walltime)
        or not parse_walltime_seconds(walltime)
    ):
        blockers.append("explicit_walltime_required")
    elif unlimited_walltime:
        resources["walltime"] = "UNLIMITED"
    for label, value in (("job_name", job_name),):
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", value):
            blockers.append(f"{label}_invalid")
    if module and not re.fullmatch(r"[A-Za-z0-9_./+-]+", module):
        blockers.append("module_invalid")
    if not re.fullmatch(r"[A-Za-z0-9_./+-]+", executable):
        blockers.append("executable_invalid")
    if mpi_library and (
        not mpi_library.startswith("/")
        or ".." in PurePosixPath(mpi_library).parts
        or not re.fullmatch(r"[A-Za-z0-9_./ +:-]+", mpi_library)
    ):
        blockers.append("mpi_library_invalid")
    if mpi_type and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", mpi_type):
        blockers.append("mpi_type_invalid")
    if not dry_run and any(
        key.startswith("fixture_") or key == "remote_fixture_mode" for key in arguments
    ):
        blockers.append("fixture_execution_forbidden")
    authorized_nodes = arguments.get("authorized_nodes")
    if authorized_nodes is None:
        authorized_nodes = []
    if (
        not isinstance(authorized_nodes, list)
        or any(
            not isinstance(node, str)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", node)
            for node in authorized_nodes
        )
        or len(authorized_nodes) != len(set(authorized_nodes))
    ):
        blockers.append("authorized_nodes_invalid")
        authorized_nodes = []
    if blockers:
        return None
    result["authorized_nodes"] = sorted(authorized_nodes)

    reviewed = arguments.get("reviewed_slurm_script")
    reviewed_sha256 = arguments.get("reviewed_slurm_script_sha256")
    reviewed_nodes = None
    if reviewed is not None or reviewed_sha256 is not None:
        if render_only:
            blockers.append("reviewed_slurm_script_requires_individual_submission")
            return None
        try:
            reviewed_nodes = validate_reviewed_slurm_script(
                reviewed, reviewed_sha256, resources, job_name, workdir
            )
        except ValueError as exc:
            blockers.append(str(exc))
            return None
        reviewed_sha256 = reviewed_sha256.lower()
        result["reviewed_slurm_script_sha256"] = reviewed_sha256
    if reviewed_nodes:
        if not authorized_nodes:
            blockers.append("reviewed_slurm_script_authorized_nodes_required")
        elif set(reviewed_nodes) != set(authorized_nodes):
            blockers.append("reviewed_slurm_script_node_scope_mismatch")

    checked = {
        **arguments,
        "backend": "remote",
        "target": target,
        "workdir": workdir,
        "remote_root": root,
        "resources": {**resources, "mem": resources.get("mem")},
    }
    has_lease = bool(checked.get("project_lease_path") or checked.get("lease_id"))
    if has_lease:
        authorization = validate_project_lease_scope(
            checked,
            target=target,
            engine="vasp",
            operation="prepare" if plan_only else "submit",
            remote_paths=[workdir],
            resources=resources,
        )
    else:
        authorization = (
            vasp.validate_vasp_mutation_authorization(
                checked, action="submit_canonical_vasp_task", expected_artifacts=list(_OUTPUTS)
            )
            if not dry_run
            else {"status": "not_required"}
        )
    result["authorization"] = authorization
    if (not dry_run or (plan_only and has_lease)) and authorization.get("status") != "authorized":
        blockers.extend(authorization.get("blockers") or ["authorization_ticket_required"])
        return None
    if authorization.get("lease_id"):
        result["lease_scope_sha256"] = _json_digest({
            key: authorization.get(key)
            for key in (
                "lease_id", "lease_path", "target", "project_root", "remote_root",
                "engines", "resource_limits", "allowed_operations",
            )
        })
    maximum_nodes = (authorization.get("resource_limits") or {}).get("max_concurrent_nodes")
    if maximum_nodes is not None and resources["nodes"] > maximum_nodes:
        blockers.append("project_concurrency_budget_exceeded")
        return None
    return VaspDailyRequest(
        dry_run=dry_run,
        launcher_name=launcher_name,
        dependency=dependency,
        target=target,
        workdir=workdir,
        root=root,
        resources=resources,
        whole_node=whole_node,
        excluded_nodes=excluded_nodes,
        family=family,
        module=module,
        executable=executable,
        mpi_library=mpi_library,
        mpi_type=mpi_type,
        logical_id=logical_id,
        job_name=job_name,
        jobsub_profile=jobsub_profile,
        partition=partition,
        unlimited_walltime=unlimited_walltime,
        authorized_nodes=authorized_nodes,
        reviewed=reviewed,
        reviewed_sha256=reviewed_sha256,
        reviewed_nodes=reviewed_nodes,
        checked=checked,
        has_lease=has_lease,
        authorization=authorization,
    )



def _render_resource_plan(nodes, request, result, arguments, *, plan_only):
    blockers = result["blockers"]
    launcher_name = request.launcher_name
    dependency = request.dependency
    target = request.target
    workdir = request.workdir
    resources = request.resources
    whole_node = request.whole_node
    excluded_nodes = request.excluded_nodes
    family = request.family
    module = request.module
    executable = request.executable
    mpi_library = request.mpi_library
    mpi_type = request.mpi_type
    logical_id = request.logical_id
    job_name = request.job_name
    jobsub_profile = request.jobsub_profile
    partition = request.partition
    unlimited_walltime = request.unlimited_walltime
    authorized_nodes = request.authorized_nodes
    reviewed = request.reviewed
    reviewed_nodes = request.reviewed_nodes
    checked = request.checked
    has_lease = request.has_lease
    whitelist = set(authorized_nodes)
    candidates = [
        node
        for node in nodes
        if (
            re.fullmatch(r"[A-Za-z0-9_.-]+", str(node.get("node") or ""))
            and str(node.get("node")) not in excluded_nodes
            and (not whitelist or str(node["node"]) in whitelist)
            and not any(
                state in str(node.get("state") or "").lower()
                for state in ("down", "drain", "fail", "unknown", "maint")
            )
            and (
                0 < int(node.get("cpus") or 0) <= resources["ntasks"] if whole_node
                else int(node.get("cpus") or 0) * resources["nodes"] >= resources["ntasks"]
            )
            and set(partition.split(",")) & set(node.get("eligible_partitions") or node.get("partitions") or [])
        )
    ]
    candidate_names = {str(node["node"]) for node in candidates}
    if reviewed_nodes is not None and not set(reviewed_nodes).issubset(candidate_names):
        blockers.append("reviewed_slurm_script_nodes_outside_eligible_scope")
    selected = reviewed_nodes or ([] if whole_node else sorted(candidate_names)[: resources["nodes"]])
    if len(candidate_names) < resources["nodes"] or (not whole_node and len(selected) < resources["nodes"]):
        blockers.append("no_nodes_satisfy_explicit_resources")
    excluded = sorted(
        {
            str(node["node"])
            for node in nodes
            if (whitelist and str(node.get("node")) not in whitelist)
            or (whole_node and int(node.get("cpus") or 0) > resources["ntasks"])
        }
        | set(excluded_nodes)
    )
    if whitelist and not whitelist.issubset({str(node.get("node")) for node in nodes}):
        blockers.append("authorized_nodes_missing_from_scheduler_snapshot")
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]+", node) for node in excluded):
        blockers.append("scheduler_node_name_invalid")
    script = reviewed
    jobsub_plan = None
    if jobsub_profile:
        jobsub_plan = plan_jobsub_submission(
            jobsub_profile, target=target, family=family, job_name=job_name,
            resources=resources, excluded_nodes=excluded,
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            executor=run_remote_process,
        )
        result["jobsub"] = jobsub_plan
        if jobsub_plan.get("blockers"):
            blockers.extend(jobsub_plan["blockers"])
            return ""
        resources.update(jobsub_plan["resources"])
        checked["resources"] = resources
        if has_lease:
            effective_authorization = validate_project_lease_scope(
                checked, target=target, engine="vasp",
                operation="prepare" if plan_only else "submit", remote_paths=[workdir],
                resources={**resources, "ntasks": resources["ntasks"] * resources["cpus_per_task"]},
            )
            if effective_authorization.get("status") != "authorized":
                blockers.extend(effective_authorization.get("blockers") or ["project_lease_required"])
                return ""
        script = jobsub_plan["slurm_script"]
    if script is None:
        node_list = ",".join(selected)
        runtime = vasp.build_vasp_submit_runtime(checked, {"cpus": resources["ntasks"]}, family=family)
        script = vasp.render_vasp_slurm_script(
            workdir=workdir,
            job_name=job_name,
            partition=partition,
            node=node_list,
            runtime=runtime,
            module=module or "__none__",
            executable=executable,
        )
        if unlimited_walltime:
            script = "\n".join(
                line for line in script.splitlines() if not line.startswith("#SBATCH --time=")
            ) + "\n"
        # Keep arbitrary workdir characters out of SBATCH directives; pass cwd as an argument.
        script = (
            "\n".join(
                line
                for line in script.splitlines()
                if not line.startswith(("#SBATCH --chdir=", "#SBATCH --nodelist="))
            )
            + "\n"
        )
        if whole_node:
            script = script.replace(f"#SBATCH --ntasks={resources['ntasks']}\n", "#SBATCH --ntasks-per-node=1\n")
        if excluded:
            script = script.replace(
                "set -euo pipefail\n", f"#SBATCH --exclude={','.join(excluded)}\nset -euo pipefail\n", 1
            )
        script = script.replace("set -euo pipefail\n", "#SBATCH --exclusive\nset -euo pipefail\n", 1)
        if dependency:
            script = script.replace(
                "set -euo pipefail\n",
                f"#SBATCH --dependency={dependency}\n#SBATCH --kill-on-invalid-dep=yes\nset -euo pipefail\n",
                1,
            )
        if not module:
            script = script.replace("module load __none__\n", "")
        if resources.get("mem"):
            script = script.replace(
                "set -euo pipefail\n", f"#SBATCH --mem={resources['mem']}\nset -euo pipefail\n", 1
            )
        mpi_setup = ""
        if mpi_library:
            mpi_setup = (
                f"test -f {quote_linux(mpi_library)} || "
                "{ printf '%s\\n' 'vasp_mpi_library_missing' >&2; exit 97; }\n"
                f"export I_MPI_PMI_LIBRARY={quote_linux(mpi_library)}\n"
            )
        launcher = (
            "mpirun -np " + str(resources["ntasks"])
            if launcher_name == "mpirun"
            else "srun" + (f" --mpi={quote_linux(mpi_type)}" if mpi_type else "")
        )
        if launcher_name == "mpirun" and mpi_type:
            blockers.append("mpi_type_only_supported_with_srun")
        if whole_node:
            ranks = (
                'ranks="${SLURM_CPUS_ON_NODE:?SLURM_CPUS_ON_NODE required}"\n'
                '[[ "$ranks" =~ ^[1-9][0-9]*$ ]]\n'
                f'test "$ranks" -le {resources["ntasks"]}\n'
                'export SLURM_NTASKS="$ranks"\n'
                'export SLURM_NTASKS_PER_NODE="$ranks"\n'
                'export OMP_NUM_THREADS=1\n'
            )
            mpi_setup = ranks + mpi_setup
            launcher = (
                'mpirun -np "$ranks"' if launcher_name == "mpirun"
                else 'srun --ntasks="$ranks"' + (f" --mpi={quote_linux(mpi_type)}" if mpi_type else "")
            )
        checks = (
            f"command -v {quote_linux(launcher_name)} >/dev/null || "
            "{ printf '%s\\n' 'vasp_launcher_missing' >&2; exit 97; }\n"
            f"command -v {quote_linux(executable)} >/dev/null || "
            "{ printf '%s\\n' 'vasp_executable_missing' >&2; exit 97; }\n"
        )
        script = script.replace(
            f"srun {executable}\n", f"{checks}{mpi_setup}{launcher} {executable}\n"
        )
    result.update(
        {
            "task_family": family,
            "logical_task_id": logical_id,
            "job_name": job_name,
            "workdir": workdir,
            "target": target,
            "selected_nodes": selected,
            "eligible_nodes": sorted(candidate_names),
            "mpi_ranks_source": "SLURM_CPUS_ON_NODE" if whole_node else "explicit_ntasks",
            "selected_partition": partition,
            "resources": {key: value for key, value in resources.items() if not (whole_node and key == "ntasks")},
            "slurm_script": script,
        }
    )
    result["script_sha256"] = hashlib.sha256(script.encode("utf-8")).hexdigest()
    resource_identity = {
        "resources": result["resources"],
        "selected_nodes": selected,
        "launcher": launcher_name,
        "module": module,
        "executable": executable,
        "target": target,
        "workdir": workdir,
    }
    if jobsub_plan:
        resource_identity["jobsub"] = {
            key: jobsub_plan[key] for key in ("profile", "generation_argv", "sbatch_options")
        }
    result["resource_plan_sha256"] = _json_digest(resource_identity)
    result["launcher"] = launcher_name
    result["module"] = module or None
    result["executable"] = executable
    return script



def _validate_staged_inputs(request, result, arguments, expected_plan):
    blockers = result["blockers"]
    family = request.family
    checked = request.checked
    inputs = vasp.vasp_validate_input_set(checked)
    result["input_set"] = inputs
    if inputs.get("status") != "ok" or (inputs.get("remote") or {}).get("status") != "ok":
        blockers.append("input_set_invalid")
        return None
    snapshot = Path(str(inputs.get("snapshot_workdir") or ""))
    if not inputs.get("snapshot_workdir") or not snapshot.is_dir():
        blockers.append("input_snapshot_missing")
        return None
    if arguments.get("scientific_spec"):
        from chem_compute_vasp.daily_science import compare_geometry_text

        spec = arguments["scientific_spec"]
        parent = Path(spec.get("parent_path") or snapshot / "POSCAR").resolve()
        project = Path(str(arguments.get("project_root") or snapshot)).resolve()
        if not parent.is_relative_to(project) and parent != (snapshot / "POSCAR").resolve():
            blockers.append("scientific_parent_outside_project")
        else:
            scientific = compare_geometry_text(
                parent.read_text(), (snapshot / "POSCAR").read_text(), spec
            )
            result["project_geometry_check"] = scientific
            blockers.extend(scientific["blockers"])
    metadata = {str(row.get("name")): row for row in (inputs.get("remote") or {}).get("files", [])}
    neb = None
    if family == "neb":
        neb = inspect_neb_input_tree(checked, snapshot)
        result["neb_input_tree"] = neb
        if neb["status"] != "ok":
            blockers.extend(neb["blockers"])
            return None
        metadata.update(
            {name: {**identity, "size": identity["bytes"]} for name, identity in neb["input_identity"].items()}
        )
    restart_identity = arguments.get("restart_identity") or {}
    if set(restart_identity) - {"WAVECAR", "CHGCAR"}:
        blockers.append("restart_checkpoint_name_invalid")
    protected = [name for name in _NO_OVERWRITE if name not in restart_identity]
    if neb is not None:
        protected.extend(f"{image}/{name}" for image in neb["image_ids"] for name in _NO_OVERWRITE)
    if any((metadata.get(name) or {}).get("exists") for name in protected):
        blockers.append("existing_outputs_require_new_workdir")
    hashes = {name: str((metadata.get(name) or {}).get("sha256") or "") for name in _INPUTS}
    candidate_metadata = metadata.get("candidate-source.json") or {}
    if candidate_metadata.get("sha256") and candidate_metadata.get("exists", True):
        hashes["candidate-source.json"] = str(candidate_metadata["sha256"])
    if neb is not None:
        hashes.update({name: identity["sha256"] for name, identity in neb["input_identity"].items()})
    for name, identity in restart_identity.items():
        digest = identity.get("sha256")
        if not digest or digest != (metadata.get(name) or {}).get("sha256"):
            blockers.append("restart_checkpoint_identity_changed:" + name)
        binding = identity.get("target_input_sha256") or {}
        if set(binding) != set(_INPUTS) or any(
            digest != hashes.get(filename) for filename, digest in binding.items()
        ):
            blockers.append("restart_target_inputs_changed:" + name)
        hashes[name] = str(digest or "")
    if restart_identity and not blockers:
        from chem_compute_vasp.daily_science import incar_values
        from chem_compute_vasp.electronic_restart import validate_restart

        try:
            incar_text = (snapshot / "INCAR").read_text()
            required = validate_restart(
                incar_text,
                (snapshot / "POSCAR").read_text(),
                restart_identity,
                arguments.get("electronic_restart_mode"),
            )
            actual = incar_values(incar_text)
            if any(actual.get(key) != str(value) for key, value in required.items()):
                blockers.append("explicit_checkpoint_restart_parameters_required")
        except (ValueError, KeyError, TypeError) as exc:
            blockers.append("checkpoint_compatibility_failed:" + str(exc))
    if any(not re.fullmatch(r"[a-fA-F0-9]{64}", value) for value in hashes.values()):
        blockers.append("input_hashes_missing")
    result["input_identity"] = {
        name: {
            "sha256": digest,
            "bytes": (metadata.get(name) or {}).get("size"),
            "snapshot_path": str(snapshot / name),
            **(
                {"text": (snapshot / name).read_text(encoding="utf-8", errors="replace")}
                if name == "INCAR" and (snapshot / name).is_file()
                else {}
            ),
        }
        for name, digest in hashes.items()
    }
    result["input_sha256"] = _json_digest(hashes)
    if expected_plan and expected_plan.get("model_sha256"):
        from chem_compute_vasp.model_identity import bind_model_identity

        try:
            model_identity = bind_model_identity(arguments.get("scientific_spec"), result["input_identity"])
            if not model_identity or expected_plan["model_sha256"] != model_identity["model_sha256"]:
                blockers.append("prepared_vasp_model_identity_changed")
        except ValueError as exc:
            blockers.append(str(exc))
    expected_input_identity = arguments.get("expected_input_identity")
    if expected_input_identity is not None:
        if not isinstance(expected_input_identity, dict):
            blockers.append("prepared_input_identity_invalid")
            expected_input_identity = {}
        required_identity_names = {
            "INCAR",
            "POSCAR",
            "KPOINTS",
            "POTCAR",
        }
        candidate_source_metadata = metadata.get("candidate-source.json")
        if candidate_source_metadata is not None and candidate_source_metadata.get("exists", True) is not False:
            required_identity_names.add("candidate-source.json")
        if neb is not None:
            required_identity_names = {*_INPUTS, *neb["input_identity"]}
        allowed_identity_names = required_identity_names | {"candidate-source.json"}
        actual_metadata = metadata
        for name in sorted(required_identity_names - set(expected_input_identity)):
            blockers.append("prepared_input_identity_missing:" + name)
        invalid_names = set(expected_input_identity) - allowed_identity_names
        if invalid_names:
            blockers.append("prepared_input_identity_invalid")
        for name, expected in expected_input_identity.items():
            if name not in allowed_identity_names:
                continue
            if not isinstance(expected, dict):
                blockers.append("prepared_input_identity_missing:" + name)
                continue
            expected_digest = expected.get("sha256")
            if not isinstance(expected_digest, str) or not re.fullmatch(
                r"[a-fA-F0-9]{64}", expected_digest
            ):
                blockers.append("prepared_input_identity_missing:" + name)
                continue
            expected_size = expected.get("bytes")
            if name == "POTCAR" and (
                isinstance(expected_size, bool)
                or not isinstance(expected_size, int)
                or expected_size <= 0
            ):
                blockers.append("prepared_input_identity_missing:POTCAR")
                continue
            actual = actual_metadata.get(name) or {}
            actual_digest = actual.get("sha256")
            actual_size = actual.get("size")
            if actual_digest != expected_digest.lower() or (
                expected_size is not None
                and (
                    isinstance(expected_size, bool)
                    or not isinstance(expected_size, int)
                    or expected_size <= 0
                    or actual_size != expected_size
                )
            ):
                blockers.append("prepared_input_identity_changed:" + name)
        if blockers:
            result["blockers"] = list(dict.fromkeys(blockers))
            return None
    family_check = neb["family_check"] if neb is not None else vasp.vasp_task_family_check(
        {
            "backend": "local",
            "workdir": str(snapshot),
            "task_family": family,
            "mode": "preflight",
            "remote_file_metadata": metadata,
        }
    )
    result["family_check"] = family_check
    if family_check.get("status") != "ok":
        blockers.append("family_preflight_failed")
    geometry = vasp.build_vasp_submit_structure_preflight_gate(
        checked, family=family, family_workdir=snapshot
    )
    result["structure_preflight"] = geometry
    if geometry.get("adsorption_scientific_review"):
        result["adsorption_scientific_review"] = geometry["adsorption_scientific_review"]
    if geometry.get("adsorption_centering"):
        result["adsorption_centering"] = geometry["adsorption_centering"]
        if restart_identity:
            blockers.append("checkpoint_restart_requires_original_coordinate_frame")
    if geometry.get("problems") or (
        geometry.get("required_for_task_family") and geometry.get("status") != "PASS"
    ):
        blockers.append("structure_preflight_failed")
        blockers.extend(geometry.get("problems") or [])
    if arguments.get("dependencies"):
        dependencies = vasp.vasp_task_dependency_dag_check(checked)
        result["dependency_dag"] = dependencies
        if dependencies.get("status") in {"BLOCK", "FAIL"}:
            blockers.append("dependency_dag_failed")
    return hashes, protected, neb



def _observe_daily_submission(request, result):
    blockers = result["blockers"]
    dry_run = request.dry_run
    target = request.target
    workdir = request.workdir
    logical_id = request.logical_id
    checked = request.checked
    scheduler_snapshot = vasp.collect_vasp_scheduler_snapshot(checked, "remote", target)
    nodes, _jobs, scheduler = scheduler_snapshot
    conflict = vasp.vasp_active_submit_conflict(
        checked,
        backend="remote",
        target=target,
        workdir=workdir,
        logical_task_id=logical_id,
        scheduler_snapshot=scheduler_snapshot,
    )
    result["active_job_conflict"] = conflict
    if conflict.get("status") != "PASS":
        blockers.extend(conflict.get("blockers") or ["active_job_conflict"])
    result["scheduler"] = scheduler
    if not dry_run and any(
        (observation.get(key) or {}).get("status") != "completed"
        for observation in (scheduler, conflict.get("execution") or {})
        for key in ("node_status", "queue")
    ):
        blockers.append("scheduler_observation_failed")
    return nodes



def _execute_daily_submission(request, result, arguments, script, hashes, protected, neb):
    blockers = result["blockers"]
    dependency = request.dependency
    target = request.target
    workdir = request.workdir
    root = request.root
    resources = request.resources
    logical_id = request.logical_id
    reviewed_sha256 = request.reviewed_sha256
    checked = request.checked
    authorization = request.authorization
    if checked.get("project_lease_path"):
        authorization = validate_project_lease_scope(
            checked,
            target=target,
            engine="vasp",
            operation="submit",
            remote_paths=[workdir],
            resources=resources,
        )
        result["authorization"] = authorization
        if authorization.get("status") != "authorized":
            blockers.extend(authorization.get("blockers") or ["project_lease_required"])
            result.update({"status": "blocked", "can_submit": False})
            return result
    execution_record_args = None
    if checked.get("project_lease_path"):
        execution_record_args = {
            "project_lease_path": authorization.get("lease_path"),
            "lease_id": authorization.get("lease_id"),
            "project_root": checked.get("project_root"),
            "target": target,
            "engine": "vasp",
            "operation": "submit",
            "action": "submit_canonical_vasp_task",
            "task_path": workdir,
            "remote_paths": [workdir],
            "resources": resources,
            "run_id": str(arguments.get("run_id") or f"vasp.submit.{uuid.uuid4().hex}"),
        }
        started = record_project_execution(
            {**execution_record_args, "event": "started", "status": "started"}
        )
        if started.get("status") != "ok":
            result["authorization"] = started
            blockers.extend(started.get("blockers") or ["project_lease_required"])
            result.update({"status": "blocked", "can_submit": False})
            return result
    try:
        submit_hashes = dict(hashes)
        pre_submit_guard = _active_queue_guard(workdir, logical_id)
        centering = result.get("adsorption_centering")
        if centering:
            from chem_compute_core.file_output import write_new_bytes
            from daily_execution import daily_input_guard

            from servers.vasp_adsorption_centering import centering_submit_guard

            if any(hashes.get(name) != change["source_sha256"] for name, change in centering["files"].items()):
                raise ValueError("adsorption_centering_source_identity_changed")
            pre_submit_guard = (
                *pre_submit_guard,
                *daily_input_guard(root, workdir, hashes, protected),
                *centering_submit_guard(centering),
            )
            submit_hashes.update({name: change["sha256"] for name, change in centering["files"].items()})
            centered_identity = dict(result["input_identity"])
            for name, change in centering["files"].items():
                source_path = Path(centered_identity[name]["snapshot_path"])
                centered_path = source_path.with_name(name + ".centered." + change["sha256"])
                data = change["content"].encode()
                if not centered_path.exists():
                    write_new_bytes(centered_path, data)
                if centered_path.read_bytes() != data:
                    raise ValueError("adsorption_centering_snapshot_identity_changed")
                centered_identity[name] = {
                    "sha256": change["sha256"], "bytes": change["bytes"],
                    "snapshot_path": str(centered_path),
                    **({"text": change["content"]} if name == "INCAR" else {}),
                }
        jobsub_plan = result.get("jobsub")
        file_submission = {}
        if jobsub_plan:
            file_submission = {
                "submission_script_file": jobsub_plan["script_filename"],
                "script_preparation": jobsub_generation_guard(jobsub_plan),
                "scheduler_options": tuple(jobsub_plan["sbatch_options"]),
                "reviewed_script_sha256": jobsub_plan["script_sha256"],
            }
        submission = submit_daily_script(
            target=target,
            workdir=workdir,
            remote_root=root,
            script=script,
            input_hashes=submit_hashes,
            protected_outputs=protected,
            **({"protected_symlink_paths": tuple(neb["image_ids"])} if neb is not None else {}),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            executor=run_remote_process,
            maximum_project_nodes=(authorization.get("resource_limits") or {}).get(
                "max_concurrent_nodes"
            ),
            requested_nodes=resources["nodes"],
            scheduler_dependency=dependency,
            pre_submit_guard=pre_submit_guard,
            **({"reviewed_script_sha256": reviewed_sha256} if reviewed_sha256 else {}),
            **file_submission,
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
    if centering and submission.get("submission_performed"):
        result["source_input_identity"] = dict(result["input_identity"])
        result["input_identity"] = centered_identity
        result["input_sha256"] = _json_digest(submit_hashes)
        centering["published"] = True
    if result.get("jobsub"):
        artifacts = re.findall(
            r"^CHEM_COMPUTE_JOBSUB_ARTIFACT ([a-f0-9]{64})  ([^\n]+)$",
            str((submission.get("execution") or {}).get("stderr") or ""), re.MULTILINE,
        )
        result["jobsub"]["generated_files"] = {
            name: {"sha256": digest} for digest, name in artifacts
        }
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



def daily_vasp_submit(
    arguments: JsonDict, *, render_only: bool = False, plan_only: bool = False,
    expected_plan: JsonDict | None = None,
) -> JsonDict:
    """Preview or submit an already staged input set within a project lease."""
    result: JsonDict = {
        "status": "BLOCK",
        "blockers": [],
        "submission_performed": False,
        "submission_attempted": False,
        "can_submit": False,
        "can_release_claim": False,
        "publication_ready": False,
        "evidence_ceiling": "engineering_execution_only",
        "side_effect_level": "P0_readonly",
    }
    blockers = result["blockers"]
    request = _normalize_daily_request(arguments, result, render_only=render_only, plan_only=plan_only)
    if request is None:
        return result
    if plan_only:
        nodes, _, scheduler = vasp.collect_vasp_scheduler_snapshot(request.checked, "remote", request.target)
        result["scheduler"] = scheduler
        _render_resource_plan(nodes, request, result, arguments, plan_only=plan_only)
        if not blockers:
            result["status"] = "planned"
        return result
    inputs = _validate_staged_inputs(request, result, arguments, expected_plan)
    if inputs is None:
        return result
    hashes, protected, neb = inputs
    nodes = _observe_daily_submission(request, result)
    script = _render_resource_plan(nodes, request, result, arguments, plan_only=plan_only)
    if expected_plan:
        verified = {
            "target": request.target,
            "workdir": request.workdir,
            "script_sha256": result["script_sha256"],
            "resource_plan_sha256": result["resource_plan_sha256"],
            "input_sha256": result["input_sha256"],
            "authorized_nodes": result["authorized_nodes"],
            "lease_id": request.authorization.get("lease_id"),
            "lease_scope_sha256": result.get("lease_scope_sha256"),
        }
        blockers.extend(
            "prepared_" + field + "_changed"
            for field, value in verified.items()
            if expected_plan.get(field) is not None
            and expected_plan[field] != value
            and (field not in {"lease_id", "lease_scope_sha256"} or not request.dry_run or request.has_lease)
        )
    if blockers:
        return result
    result.update({"status": "planned", "can_submit": True})
    if request.dry_run or render_only:
        return result
    return _execute_daily_submission(request, result, arguments, script, hashes, protected, neb)


def resources_array(arguments: JsonDict) -> bool:
    return any(key in (arguments.get("resources") or {}) for key in ("array", "dependency"))
