"""VASP queue strategy, canonical directory checks and scheduler selection."""

from __future__ import annotations

import importlib.util
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.daily_inputs import positive_int as positive_int
from chem_compute_vasp.daily_inputs import (
    vasp_submit_resource_policy as vasp_submit_resource_policy,
)
from chem_compute_vasp.text_output import parse_poscar_summary
from chem_mcp_shared import (
    JsonDict,
    normalize_remote_target,
    optional_string,
    quote_linux,
    quote_linux_args,
    run_remote_process,
)


def vasp_cost_queue_strategy(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_compute_audit import parse_vasp_audit_kpoints, parse_vasp_audit_poscar
    from servers.vasp_recovery import explicit_kpoints_mesh, normalize_vasp_resource_hints
    from servers.vasp_values import is_remote_backend, path_display

    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_workdir = str(arguments["workdir"])
    if remote_backend:
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=raw_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_cost_",
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        result = vasp_cost_queue_strategy(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["workdir"] = raw_workdir
        result["source_workdir"] = raw_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot["status"],
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result
    workdir = Path(raw_workdir).resolve() if not remote_backend else None
    family = normalize_task_family(str(arguments.get("task_family") or "static"))
    parsed_poscar = parse_vasp_audit_poscar(workdir / "POSCAR") if workdir is not None else {}
    parsed_kpoints = parse_vasp_audit_kpoints(workdir / "KPOINTS") if workdir is not None else {}
    explicit_mesh = explicit_kpoints_mesh(arguments)
    missing_inputs = []
    if arguments.get("atom_count") is None and not parsed_poscar.get("atom_count"):
        missing_inputs.append("POSCAR")
    if explicit_mesh is None and not parsed_kpoints.get("mesh"):
        missing_inputs.append("KPOINTS")
    atom_count = int(arguments.get("atom_count") or parsed_poscar.get("atom_count") or 0)
    mesh = [int(value) for value in explicit_mesh or parsed_kpoints.get("mesh") or []]
    if missing_inputs:
        return {
            "status": "REVIEW",
            "workdir": path_display(raw_workdir, workdir),
            "backend": "remote" if remote_backend else "local",
            "task_family": family,
            "atom_count": atom_count,
            "kpoints_mesh": mesh,
            "kpoint_count": 0,
            "missing_inputs": missing_inputs,
            "family_multiplier": None,
            "resource_assumption": {},
            "cost_score": None,
            "queue_strategy": {
                "priority_class": "unknown",
                "recommendation": "provide POSCAR atom count and KPOINTS mesh before queue strategy is treated as actionable",
                "requires_manual_budget_review": True,
            },
            "can_promote_to_success": False,
        }
    kpoint_count = max(1, mesh[0] * mesh[1] * mesh[2]) if len(mesh) >= 3 else 1
    resources = normalize_vasp_resource_hints(arguments)
    family_multiplier = {
        "static": 1.0,
        "relax": 1.8,
        "slab": 2.2,
        "adsorption": 2.5,
        "dos_band": 1.6,
        "charge_post": 0.4,
        "soc_magnetism": 3.0,
        "hybrid": 8.0,
        "neb": 5.0,
        "phonon": 4.0,
        "aimd": 6.0,
        "defect": 2.8,
        "elastic_eos": 3.5,
        "restart": 1.2,
    }.get(family, 1.5)
    node_count = positive_int(resources.get("nodes"), default=1)
    ntasks = positive_int(resources.get("ntasks") or resources.get("cores"), default=0)
    task_units = max(1, atom_count) * max(1, kpoint_count) * family_multiplier
    parallel_units = max(1, ntasks or node_count * 32)
    cost_score = round(task_units / parallel_units, 3)
    if family in {"hybrid", "neb", "aimd", "phonon"} or cost_score >= 25:
        priority = "very_expensive"
        queue_hint = "use idle/long queue with explicit walltime and restart plan"
    elif cost_score >= 8 or family in {"adsorption", "slab", "elastic_eos", "soc_magnetism"}:
        priority = "expensive"
        queue_hint = "prefer normal queue after input and dependency audit pass"
    else:
        priority = "standard"
        queue_hint = "short or normal queue is appropriate after audit pass"
    return {
        "status": "ok",
        "workdir": path_display(raw_workdir, workdir),
        "backend": "remote" if remote_backend else "local",
        "task_family": family,
        "atom_count": atom_count,
        "kpoints_mesh": mesh,
        "kpoint_count": kpoint_count,
        "missing_inputs": [],
        "family_multiplier": family_multiplier,
        "resource_assumption": {
            "nodes": node_count,
            "ntasks": ntasks or None,
            "cores_per_node_assumption": positive_int(
                resources.get("cores_per_node_assumption"),
                default=32,
            )
            if resources.get("cores_per_node_assumption") is not None
            else (None if ntasks else 32),
        },
        "cost_score": cost_score,
        "queue_strategy": {
            "priority_class": priority,
            "recommendation": queue_hint,
            "requires_manual_budget_review": priority == "very_expensive",
        },
        "can_promote_to_success": False,
    }


def vasp_canonical_directory_check(arguments: JsonDict) -> JsonDict:
    from servers.vasp_compute_audit import (
        add_audit_finding,
        canonical_task_name,
        find_duplicate_logical_task_dirs,
        highest_audit_risk,
        read_vasp_metadata,
        resolve_naming_policy,
    )
    from servers.vasp_values import (
        is_remote_backend,
        join_path,
        path_display,
        path_name,
        path_parent,
    )

    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_workdir = str(arguments["workdir"])
    workdir = Path(raw_workdir).resolve() if not remote_backend else None
    metadata = {} if remote_backend else read_vasp_metadata(workdir, arguments.get("metadata_path"))
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "")
    )
    logical_task_id = (
        optional_string(arguments.get("logical_task_id"))
        or optional_string(metadata.get("logical_task_id"))
        or optional_string(metadata.get("task_id"))
        or path_name(raw_workdir)
    )
    naming_policy = resolve_naming_policy(arguments, metadata, path_name(raw_workdir))
    canonical_name = canonical_task_name(str(logical_task_id), naming_policy)
    canonical_workdir = join_path(path_parent(raw_workdir), canonical_name)
    campaign_root_raw = str(arguments.get("campaign_root") or path_parent(raw_workdir))
    campaign_root = Path(campaign_root_raw).resolve() if not remote_backend else None
    duplicate_dirs = (
        []
        if remote_backend
        else find_duplicate_logical_task_dirs(
            campaign_root=campaign_root,
            workdir=workdir,
            logical_task_id=str(logical_task_id),
            canonical_name=canonical_name,
            naming_policy=naming_policy,
        )
    )
    findings: list[JsonDict] = []
    derived_static_layout = (
        family == "static"
        and path_name(raw_workdir).lower() == "static"
        and canonical_name.endswith("-static")
    )
    is_canonical = path_name(raw_workdir) == canonical_name or derived_static_layout
    if derived_static_layout:
        canonical_workdir = raw_workdir
    if not is_canonical:
        add_audit_finding(
            findings,
            "canonical_directory",
            "canonical.noncanonical_directory_name",
            "REVIEW",
            path_display(raw_workdir, workdir),
            path_name(raw_workdir),
            canonical_name,
            "Directory name does not match the logical task canonical slug.",
        )
    if duplicate_dirs:
        add_audit_finding(
            findings,
            "canonical_directory",
            "canonical.duplicate_logical_task_dirs",
            "BLOCK",
            path_display(campaign_root_raw, campaign_root),
            duplicate_dirs,
            "one logical task maps to one canonical directory",
            "Multiple branches can split artifacts, status, and provenance.",
        )
    status = highest_audit_risk([finding["risk"] for finding in findings])
    return {
        "status": status,
        "workdir": path_display(raw_workdir, workdir),
        "backend": "remote" if remote_backend else "local",
        "campaign_root": path_display(campaign_root_raw, campaign_root),
        "logical_task_id": str(logical_task_id),
        "naming_policy": naming_policy,
        "canonical_name": canonical_name,
        "canonical_workdir": str(canonical_workdir.resolve())
        if isinstance(canonical_workdir, Path)
        else canonical_workdir,
        "is_canonical": is_canonical,
        "canonical_layout": "derived_static_subdir" if derived_static_layout else "task_slug",
        "duplicate_dirs": duplicate_dirs,
        "findings": findings,
        "can_promote_to_success": False,
    }


def select_vasp_submit_node(
    arguments: JsonDict, *, backend: str, target: str | None, family: str
) -> JsonDict:
    resource_policy = vasp_submit_resource_policy(family)
    resources = dict(arguments.get("resources") or {})
    requested_cpus = positive_int(resources.get("ntasks") or resources.get("cores"), default=0)
    requested_nodes = positive_int(resources.get("nodes"), default=1)
    required_cpus_per_node = (requested_cpus + requested_nodes - 1) // requested_nodes
    resource_policy["recommended_min_cpus"] = resource_policy["min_cpus"]
    resource_policy["requested_cpus"] = requested_cpus or None
    resource_policy["requested_nodes"] = requested_nodes
    resource_policy["hard_min_cpus_per_node"] = required_cpus_per_node or None
    resource_policy["hard_partition"] = optional_string(resources.get("partition"))
    authorized_nodes = [str(node) for node in arguments.get("authorized_nodes") or [] if str(node)]
    if not authorized_nodes:
        return {
            "status": "blocked",
            "blockers": ["authorized_nodes_required"],
            "reason": "submission requires an explicit authorized node whitelist",
            "resource_policy": resource_policy,
        }
    node_rows, queue_rows, execution = collect_vasp_scheduler_snapshot(arguments, backend, target)
    authorized = {node for node in authorized_nodes}
    active_by_node: dict[str, int] = {}
    for job in queue_rows:
        state = str(job.get("state") or "").upper()
        if state not in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}:
            continue
        for node in authorized:
            if node in str(job.get("reason") or "") or node in str(job.get("workdir") or ""):
                active_by_node[node] = active_by_node.get(node, 0) + 1
    candidates = []
    for row in node_rows:
        node = str(row.get("node") or "")
        if node not in authorized:
            continue
        state = str(row.get("state") or "").lower()
        if any(blocked in state for blocked in ["down", "drain", "fail", "alloc"]):
            continue
        cpus = positive_int(row.get("cpus"), default=0)
        if required_cpus_per_node and cpus < required_cpus_per_node:
            continue
        requested_partition = optional_string(resources.get("partition"))
        row_partitions = {
            str(item) for item in row.get("eligible_partitions", row.get("partitions", [])) or []
        }
        if requested_partition and row_partitions and requested_partition not in row_partitions:
            continue
        state_score = 0 if "idle" in state else 1 if "mix" in state else 2
        queue_penalty = active_by_node.get(node, 0)
        cpu_shortfall = max(0, int(resource_policy["recommended_min_cpus"]) - cpus)
        if resource_policy["prefer_high_cpu"]:
            cpu_score = -cpus * 2
        else:
            cpu_score = max(0, cpus - int(resource_policy["min_cpus"]))
        candidates.append(
            {
                "node": node,
                "state": state,
                "cpus": cpus,
                "cpu_state": row.get("cpu_state"),
                "score": state_score * 10000
                + queue_penalty * 1000
                + cpu_shortfall * 500
                + cpu_score,
                "active_jobs": queue_penalty,
                "cpu_shortfall": cpu_shortfall,
                "eligible_partitions": sorted(row_partitions),
            }
        )
    if not candidates:
        return {
            "status": "blocked",
            "blockers": [
                "no_authorized_node_satisfies_explicit_resources"
                if requested_cpus or optional_string(resources.get("partition"))
                else "no_authorized_idle_or_mixed_node"
            ],
            "authorized_nodes": authorized_nodes,
            "nodes": node_rows,
            "queue": queue_rows,
            "execution": execution,
            "resource_policy": resource_policy,
        }
    selected = sorted(candidates, key=lambda row: (row["score"], str(row["node"])))[0]
    partition = select_vasp_partition(arguments, selected, family)
    if not partition:
        return {
            "status": "blocked",
            "blockers": ["no_partition_satisfies_explicit_resources"],
            "authorized_nodes": authorized_nodes,
            "candidates": candidates,
            "resource_policy": resource_policy,
            "execution": execution,
        }
    return {
        "status": "ok",
        "node": selected["node"],
        "partition": partition,
        "cpus": selected["cpus"],
        "authorized_nodes": authorized_nodes,
        "candidates": candidates,
        "resource_policy": resource_policy,
        "reason": (
            f"selected {selected['node']} because it is {selected['state']} within the "
            f"authorized whitelist with {selected['cpus']} CPUs and "
            f"{selected['active_jobs']} active queued jobs in the snapshot; "
            f"{family} policy priority is {resource_policy['priority_class']}"
        ),
        "execution": execution,
    }


def collect_vasp_scheduler_snapshot(
    arguments: JsonDict, backend: str, target: str | None
) -> tuple[list[JsonDict], list[JsonDict], JsonDict]:
    from servers.vasp_values import is_remote_backend

    remote_cluster = importlib.import_module("servers.remote_cluster")
    if arguments.get("fixture_sinfo_stdout") is not None:
        nodes = remote_cluster.parse_sinfo_rows(str(arguments.get("fixture_sinfo_stdout") or ""))
        jobs = remote_cluster.parse_squeue_rows(str(arguments.get("fixture_squeue_stdout") or ""))
        return nodes, jobs, {"status": "fixture"}
    if not is_remote_backend(backend):
        return [], [], {"status": "missing_fixture"}
    node_payload = remote_cluster.remote_node_status({"target": target})
    queue_payload = remote_cluster.remote_slurm_queue({"target": target})
    return (
        list(node_payload.get("nodes") or []),
        list(queue_payload.get("jobs") or []),
        {"node_status": node_payload.get("execution"), "queue": queue_payload.get("execution")},
    )


def vasp_active_submit_conflict(
    arguments: JsonDict,
    *,
    backend: str,
    target: str | None,
    workdir: str,
    logical_task_id: str,
    scheduler_snapshot: tuple[list[JsonDict], list[JsonDict], JsonDict] | None = None,
) -> JsonDict:
    from servers.vasp_campaign_paths import normalize_scheduler_workdir

    _nodes, jobs, execution = (
        scheduler_snapshot
        if scheduler_snapshot is not None
        else collect_vasp_scheduler_snapshot(arguments, backend, target)
    )
    if execution.get("status") == "missing_fixture":
        return {"status": "PASS", "blockers": [], "jobs": [], "execution": execution}
    active_states = {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING", "R", "PD"}
    normalized_workdir = normalize_scheduler_workdir(workdir)
    conflicts = []
    for job in jobs:
        state = str(job.get("state") or "").upper()
        if state not in active_states:
            continue
        job_workdir = normalize_scheduler_workdir(str(job.get("workdir") or ""))
        job_name = str(job.get("name") or "")
        same_workdir = bool(normalized_workdir and job_workdir == normalized_workdir)
        same_logical_id = bool(logical_task_id and job_name == logical_task_id)
        if same_workdir or same_logical_id:
            conflict = dict(job)
            conflict["match_reason"] = "same_workdir" if same_workdir else "same_logical_task_id"
            conflicts.append(conflict)
    blockers = []
    if any(job.get("match_reason") == "same_workdir" for job in conflicts):
        blockers.append("existing_active_job_same_workdir")
    if any(job.get("match_reason") == "same_logical_task_id" for job in conflicts):
        blockers.append("existing_active_job_same_logical_task_id")
    return {
        "status": "PASS" if not conflicts else "BLOCK",
        "workdir": workdir,
        "logical_task_id": logical_task_id,
        "jobs": conflicts,
        "blockers": blockers,
        "execution": execution,
    }


def select_vasp_partition(arguments: JsonDict, selected: JsonDict, family: str) -> str:
    resources = dict(arguments.get("resources") or {})
    if resources.get("partition"):
        partition = str(resources["partition"])
        cpus = positive_int(selected.get("cpus"), default=0)
        return partition if partition_matches_node_cpus(partition, cpus) else ""
    candidates = [str(partition) for partition in arguments.get("partition_candidates") or []]
    if candidates:
        cpus = positive_int(selected.get("cpus"), default=0)
        for partition in candidates:
            if partition_matches_node_cpus(partition, cpus):
                return partition
        return ""
    policy = vasp_submit_resource_policy(family)
    for partition in policy["partition_preferences"]:
        if partition_matches_node_cpus(partition, positive_int(selected.get("cpus"), default=0)):
            return partition
    cpus = positive_int(selected.get("cpus"), default=0)
    if cpus >= 64:
        return "64cores"
    if cpus >= 52:
        return "52cores"
    return "compute"


def partition_matches_node_cpus(partition: str, cpus: int) -> bool:
    match = re.search(r"(\d+)\s*cores", partition, flags=re.I)
    if not match:
        return partition.lower() == "compute"
    return cpus >= int(match.group(1))


def build_vasp_sbatch_command(
    *,
    workdir: str,
    script_path: str,
    node: str,
    partition: str,
    runtime: JsonDict,
    job_name: str,
) -> str:
    return quote_linux_args(
        [
            "sbatch",
            f"--chdir={workdir}",
            f"--nodelist={node}",
            "-p",
            partition,
            "-N",
            str(runtime["nodes"]),
            "-n",
            str(runtime["ntasks"]),
            "-J",
            job_name,
            script_path,
        ]
    )


def build_vasp_submit_provenance(
    arguments: JsonDict,
    *,
    logical_task_id: str,
    family: str,
    preflight: JsonDict,
    runtime: JsonDict,
    node: str,
    partition: str,
    submitted_at: str,
    job_id: str | None,
) -> JsonDict:
    parent_workdir = optional_string(arguments.get("parent_workdir"))
    decision_source = dict(preflight["decision_source"])
    structure_preflight = dict(preflight["structure_preflight"])
    structure_package = dict(preflight["structure_package"])
    input_bundle = dict(preflight["input_bundle"])
    parameter_reason_coverage = dict(preflight["parameter_reason_coverage"])
    submit_chain_consistency = dict(preflight["submit_chain_consistency"])
    return {
        "stage_id": optional_string(arguments.get("stage_id")) or family,
        "logical_task_id": logical_task_id,
        "parent_stage": "relax" if family == "static" and parent_workdir else None,
        "input_source": parent_workdir or optional_string(arguments.get("input_source")),
        "structure_preflight": structure_preflight,
        "structure_package": structure_package,
        "input_bundle": input_bundle,
        "decision_source": decision_source,
        "parameter_reason_coverage": parameter_reason_coverage,
        "submit_chain_consistency": submit_chain_consistency,
        "node": node,
        "partition": partition,
        "job_id": job_id,
        "runtime": runtime,
        "submitted_at": submitted_at,
        "completed_at": None,
        "can_promote_to_success": False,
    }


def write_remote_vasp_provenance(
    arguments: JsonDict,
    *,
    target: str | None,
    workdir: str,
    provenance_name: str,
    provenance: JsonDict,
) -> JsonDict:
    from servers.vasp_values import join_path

    remote_provenance = join_path(workdir, provenance_name)
    command = "\n".join(
        [
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            f"cat > {quote_linux(remote_provenance)} <<'EOF'",
            json.dumps(provenance, indent=2),
            "EOF",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        tool_id="remote-vasp-provenance-write",
        side_effect_level="P4_remote_write",
    )


def vasp_submit_boundary(payload: JsonDict, *, status: str) -> JsonDict:
    return {
        "status": status,
        "scheduler_completed": False if status == "submitted" else None,
        "vasp_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "side_effect_level": "P5_remote_scheduler_write",
        **payload,
    }


def vasp_job_name(logical_task_id: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", logical_task_id).strip("_.-")
    return (name or "vasp")[:120]


def parse_sbatch_job_id(stdout: str) -> str | None:
    match = re.search(r"(?:Submitted\s+batch\s+job\s+|^|\s)(\d{2,})", stdout)
    return match.group(1) if match else None


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def poscar_symbols(path: Path) -> list[str]:
    summary = parse_poscar_summary(path)
    return [str(symbol) for symbol in (summary or {}).get("symbols", [])]
