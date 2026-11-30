"""Gaussian resources over existing execution ports."""
from __future__ import annotations

import re
import time
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_loader import get_remote_cluster_handlers as get_remote_cluster_handlers
from mcp_operation_values import execution_status_ok as execution_status_ok
from mcp_operation_values import normalize_remote_path_text as normalize_remote_path_text
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import positive_int as positive_int


def validate_gaussian_resource_contract(resources_value: object) -> JsonDict:
    if resources_value is None:
        return {
            "status": "PASS",
            "resources": {},
            "consumed_fields": [],
            "blockers": [],
        }
    if not isinstance(resources_value, dict):
        return {
            "status": "BLOCK",
            "blockers": ["resources_must_be_object"],
            "received_type": type(resources_value).__name__,
        }
    allowed = {
        "nodes",
        "ntasks",
        "cpus_per_task",
        "cpus",
        "nprocshared",
        "slurm_allocated_cpus",
        "gaussian_nprocshared",
        "mem",
        "memory",
        "mem_per_cpu",
        "walltime",
        "time",
        "partition",
        "nodelist",
        "node",
        "req_node_list",
        "exclusive",
        "account",
        "qos",
        "constraint",
        "reservation",
        "dependency",
        "gres",
        "licenses",
        "mail_user",
        "mail_type",
        "export",
        "nice",
        "comment",
        "output",
        "error",
    }
    normalized_resources = dict(resources_value)
    requested_node = optional_string(
        resources_value.get("nodelist")
        or resources_value.get("req_node_list")
        or resources_value.get("node")
    )
    if requested_node:
        normalized_resources["nodelist"] = requested_node
    unknown = sorted(str(key) for key in resources_value if str(key) not in allowed)
    blockers = ["unknown_resource_fields"] if unknown else []
    warnings: list[str] = []
    if resources_value.get("mem") and resources_value.get("memory"):
        mem_a = str(resources_value["mem"]).strip()
        mem_b = str(resources_value["memory"]).strip()
        mem_a_mb = parse_memory_to_mb(mem_a)
        mem_b_mb = parse_memory_to_mb(mem_b)
        if mem_a_mb is not None and mem_b_mb is not None and mem_a_mb == mem_b_mb:
            normalized_resources["memory"] = mem_b
            normalized_resources["mem"] = mem_a
            warnings.append("equivalent_memory_aliases_normalized")
        elif mem_a != mem_b:
            blockers.append("conflicting_memory_aliases")
    if (resources_value.get("mem") or resources_value.get("memory")) and resources_value.get(
        "mem_per_cpu"
    ):
        blockers.append("conflicting_memory_modes")
    cpus = positive_int(resources_value.get("cpus_per_task"), default=0)
    slurm_cpus = positive_int(resources_value.get("slurm_allocated_cpus"), default=0)
    if slurm_cpus:
        cpus = slurm_cpus
    nproc = positive_int(resources_value.get("nprocshared"), default=0)
    gaussian_nproc = positive_int(resources_value.get("gaussian_nprocshared"), default=0)
    if nproc and gaussian_nproc and nproc != gaussian_nproc:
        blockers.append("conflicting_nprocshared_aliases")
    if gaussian_nproc:
        nproc = gaussian_nproc
    if cpus and nproc and nproc > cpus:
        blockers.append("nprocshared_exceeds_cpus_per_task")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "resources": normalized_resources,
        "consumed_fields": sorted(str(key) for key in normalized_resources if str(key) in allowed),
        "unknown_fields": unknown,
        "warnings": warnings,
        "blockers": blockers,
    }


def select_gaussian_submit_node(
    arguments: JsonDict, *, backend: str, target: str, family: str
) -> JsonDict:
    resource_policy = gaussian_submit_resource_policy(family)
    authorized_nodes = [str(node) for node in arguments.get("authorized_nodes") or [] if str(node)]
    if not authorized_nodes:
        return {
            "status": "blocked",
            "blockers": ["authorized_nodes_required"],
            "reason": "Gaussian submission requires an explicit authorized node whitelist",
            "resource_policy": resource_policy,
        }
    node_rows, queue_rows, execution = collect_gaussian_scheduler_snapshot(
        arguments, backend, target
    )
    authorized = set(authorized_nodes)
    active_by_node: dict[str, int] = {}
    for job in queue_rows:
        state = str(job.get("state") or "").upper()
        if state not in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}:
            continue
        for node in authorized:
            if node in str(job.get("reason") or "") or node in str(job.get("workdir") or ""):
                active_by_node[node] = active_by_node.get(node, 0) + 1
    candidates = []
    queue_allowed = bool(arguments.get("queue_allowed") or arguments.get("allow_pending"))
    for row in node_rows:
        node = str(row.get("node") or "")
        if node not in authorized:
            continue
        state = str(row.get("state") or "").lower()
        if any(blocked in state for blocked in ["down", "drain", "fail"]):
            continue
        if "alloc" in state and not queue_allowed:
            continue
        cpus = positive_int(row.get("cpus"), default=0)
        state_score = 0 if "idle" in state else 1 if "mix" in state else 2
        if "alloc" in state:
            state_score = 3
        queue_penalty = active_by_node.get(node, 0)
        cpu_shortfall = max(0, int(resource_policy["min_cpus"]) - cpus)
        eligible_partitions = [
            str(partition)
            for partition in (row.get("eligible_partitions") or row.get("partitions") or [])
            if str(partition).strip()
        ]
        fixture_partition = str(row.get("reason") or "").strip()
        if (
            not eligible_partitions
            and fixture_partition
            and fixture_partition.lower() not in {"none", "(null)"}
        ):
            eligible_partitions = [fixture_partition]
        candidates.append(
            {
                "node": node,
                "state": state,
                "cpus": cpus,
                "cpu_state": row.get("cpu_state"),
                "eligible_partitions": eligible_partitions,
                "active_jobs": queue_penalty,
                "cpu_shortfall": cpu_shortfall,
                "score": state_score * 10000 + queue_penalty * 1000 + cpu_shortfall * 500 - cpus,
            }
        )
    if not candidates:
        if queue_allowed:
            fallback_node = authorized_nodes[0]
            resources = dict(arguments.get("resources") or {})
            cpus = positive_int(
                resources.get("slurm_allocated_cpus")
                or resources.get("cpus_per_task")
                or resources.get("cpus"),
                default=positive_int(resources.get("gaussian_nprocshared"), default=0),
            )
            selected = {
                "node": fallback_node,
                "state": "queue_allowed",
                "cpus": cpus,
                "cpu_state": None,
                "active_jobs": active_by_node.get(fallback_node, 0),
                "cpu_shortfall": max(0, int(resource_policy["min_cpus"]) - cpus),
                "score": 999999,
            }
            partition = select_gaussian_partition(arguments, selected, resource_policy)
            return {
                "status": "ok",
                "node": fallback_node,
                "partition": partition,
                "authorized_nodes": authorized_nodes,
                "candidates": [selected],
                "resource_policy": resource_policy,
                "execution": execution,
                "queue_allowed": True,
                "pending_submission": True,
                "reason": "selected authorized node for explicit Slurm queue submission",
            }
        return {
            "status": "blocked",
            "blockers": ["no_authorized_idle_or_mixed_node"],
            "authorized_nodes": authorized_nodes,
            "nodes": node_rows,
            "queue": queue_rows,
            "execution": execution,
            "resource_policy": resource_policy,
        }
    selected = sorted(candidates, key=lambda row: (row["score"], str(row["node"])))[0]
    partition = select_gaussian_partition(arguments, selected, resource_policy)
    return {
        "status": "ok",
        "node": selected["node"],
        "partition": partition,
        "authorized_nodes": authorized_nodes,
        "candidates": candidates,
        "resource_policy": resource_policy,
        "queue_allowed": queue_allowed,
        "pending_submission": "alloc" in str(selected.get("state") or ""),
        "execution": execution,
        "reason": (
            f"selected {selected['node']} because it is {selected['state']} within the "
            f"authorized whitelist with {selected['active_jobs']} active queued jobs; "
            f"{family} policy priority is {resource_policy['priority_class']}"
        ),
    }


def collect_gaussian_scheduler_snapshot(
    arguments: JsonDict, backend: str, target: str
) -> tuple[list[JsonDict], list[JsonDict], JsonDict]:
    handlers = get_remote_cluster_handlers()
    if arguments.get("fixture_sinfo_stdout") is not None:
        nodes = handlers.parse_sinfo_rows(str(arguments.get("fixture_sinfo_stdout") or ""))
        jobs = handlers.parse_squeue_rows(str(arguments.get("fixture_squeue_stdout") or ""))
        return nodes, jobs, {"status": "fixture"}
    if backend != "remote":
        return [], [], {"status": "missing_fixture"}
    node_payload = handlers.remote_node_status({"target": target})
    queue_payload = handlers.remote_slurm_queue({"target": target})
    return (
        list(node_payload.get("nodes") or []),
        list(queue_payload.get("jobs") or []),
        {"node_status": node_payload.get("execution"), "queue": queue_payload.get("execution")},
    )


def gaussian_submit_resource_policy(family: str) -> JsonDict:
    policies: dict[str, JsonDict] = {
        "sp": {"priority_class": "standard", "default_walltime": "04:00:00", "min_cpus": 16},
        "opt": {"priority_class": "standard", "default_walltime": "12:00:00", "min_cpus": 32},
        "freq": {"priority_class": "standard", "default_walltime": "08:00:00", "min_cpus": 32},
        "opt_freq": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "ts": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "irc": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "scan": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "td_dft": {"priority_class": "standard", "default_walltime": "12:00:00", "min_cpus": 32},
        "oniom": {"priority_class": "expensive", "default_walltime": "36:00:00", "min_cpus": 32},
    }
    policy = dict(policies.get(family, policies["opt"]))
    policy["family"] = family
    policy["partition_preferences"] = ["104cores", "64cores", "52cores2", "52cores1", "compute"]
    return policy


def select_gaussian_partition(arguments: JsonDict, selected: JsonDict, policy: JsonDict) -> str:
    resources = dict(arguments.get("resources") or {})
    eligible = [
        str(partition) for partition in selected.get("eligible_partitions") or [] if str(partition)
    ]
    if resources.get("partition"):
        requested = str(resources["partition"])
        if eligible and requested not in eligible:
            raise ValueError(
                f"selected node {selected.get('node')} is not eligible for partition {requested}"
            )
        return requested
    candidates = [str(partition) for partition in arguments.get("partition_candidates") or []]
    if candidates:
        if eligible:
            for candidate in candidates:
                if candidate in eligible:
                    return candidate
            raise ValueError(
                f"selected node {selected.get('node')} has no requested eligible partition"
            )
        return candidates[0]
    for partition in policy["partition_preferences"]:
        if partition in eligible:
            return partition
    cpus = positive_int(selected.get("cpus"), default=0)
    for partition in policy["partition_preferences"]:
        if partition == "104cores" and cpus >= 104:
            return partition
        if partition == "64cores" and cpus >= 64:
            return partition
        if partition.startswith("52cores") and cpus >= 52:
            return partition
    return "compute"


def gaussian_active_workdir_conflict(
    arguments: JsonDict, *, backend: str, target: str, resolved_workdir: str
) -> JsonDict:
    if backend not in {"remote", "local"}:
        return {"status": "PASS", "blockers": [], "reason": "unsupported_backend_skipped"}
    _, queue_rows, execution = collect_gaussian_scheduler_snapshot(arguments, backend, target)
    if execution.get("status") == "missing_fixture":
        return {"status": "PASS", "blockers": [], "execution": execution}
    active_states = {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}
    normalized = normalize_remote_path_text(resolved_workdir)
    conflicts = [
        job
        for job in queue_rows
        if str(job.get("state") or "").upper() in active_states
        and normalize_remote_path_text(str(job.get("workdir") or "")) == normalized
    ]
    status_ok = not conflicts and execution_status_ok(execution)
    blockers = []
    if conflicts:
        blockers.append("active_job_for_workdir")
    if not execution_status_ok(execution):
        blockers.append("queue_snapshot_unavailable")
    return {
        "status": "PASS" if status_ok else "BLOCK",
        "workdir": resolved_workdir,
        "conflicts": conflicts,
        "execution": execution,
        "blockers": blockers,
    }


def parse_memory_to_mb(value: str) -> int | None:
    text = value.strip().replace(" ", "")
    match = re.fullmatch(r"(?i)(\d+(?:\.\d+)?)([KMGT]?)(?:I?B)?", text)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).upper() or "M"
    multipliers = {"K": 1 / 1024, "M": 1, "G": 1024, "T": 1024 * 1024}
    return int(amount * multipliers[unit])


def gaussian_node_resource_catalog(overrides: object) -> dict[str, JsonDict]:
    catalog: dict[str, JsonDict] = {
        "48": {
            "partition": "48cores",
            "cpus_per_task": 48,
            "exclusive": True,
            "memory": "110GB",
            "nprocshared": 48,
        },
        "52": {
            "partition": "52cores",
            "cpus_per_task": 52,
            "exclusive": True,
            "memory": "120GB",
            "nprocshared": 52,
        },
        "64": {
            "partition": "64cores",
            "cpus_per_task": 64,
            "exclusive": True,
            "memory": "160GB",
            "nprocshared": 64,
        },
        "104": {
            "partition": "104cores",
            "cpus_per_task": 104,
            "exclusive": True,
            "memory": "240GB",
            "nprocshared": 64,
        },
    }
    if isinstance(overrides, dict):
        for key, value in overrides.items():
            normalized = str(key).replace("cores", "").strip()
            if isinstance(value, dict):
                base = dict(catalog.get(normalized, {}))
                base.update(value)
                catalog[normalized] = normalize_gaussian_resource_block(base)
    return {key: normalize_gaussian_resource_block(value) for key, value in catalog.items()}


def normalize_gaussian_resource_block(value: JsonDict) -> JsonDict:
    partition = str(value.get("partition") or "")
    cpus = positive_int(
        value.get("cpus_per_task") or value.get("cpus") or value.get("ntasks"), default=1
    )
    nproc = positive_int(value.get("nprocshared") or cpus, default=cpus)
    memory = str(value.get("memory") or value.get("mem") or "")
    return {
        "partition": partition,
        "cpus_per_task": cpus,
        "exclusive": bool(value.get("exclusive", True)),
        "memory": memory,
        "nprocshared": nproc,
    }


def adapt_gaussian_resource_payload(payload: object, resources: JsonDict) -> object:
    if isinstance(payload, dict):
        adapted = {}
        for key, value in payload.items():
            lower = str(key).lower()
            if lower in {"partition", "queue"}:
                adapted[key] = resources["partition"]
            elif lower in {"cpus_per_task", "cpus", "ntasks"}:
                adapted[key] = resources["cpus_per_task"]
            elif lower in {"exclusive"}:
                adapted[key] = resources["exclusive"]
            elif lower in {"memory", "mem"}:
                adapted[key] = resources["memory"]
            elif lower in {"nprocshared", "nproc", "%nprocshared"}:
                adapted[key] = resources["nprocshared"]
            elif lower in {
                "resources",
                "resource",
                "resource_block",
                "scheduler_resources",
            } and isinstance(value, dict):
                nested = dict(adapt_gaussian_resource_payload(value, resources))
                nested.update(resources)
                adapted[key] = nested
            else:
                adapted[key] = adapt_gaussian_resource_payload(value, resources)
        return adapted
    if isinstance(payload, list):
        return [adapt_gaussian_resource_payload(item, resources) for item in payload]
    if isinstance(payload, str):
        return adapt_gaussian_resource_text(payload, resources)
    return payload


def adapt_gaussian_resource_text(text: str, resources: JsonDict) -> str:
    updated = re.sub(r"(?m)^#SBATCH\s+-p\s+\S+", f"#SBATCH -p {resources['partition']}", text)
    updated = re.sub(
        r"(?m)^#SBATCH\s+--partition=\S+",
        f"#SBATCH --partition={resources['partition']}",
        updated,
    )
    updated = re.sub(
        r"(?m)^#SBATCH\s+--cpus-per-task=\d+",
        f"#SBATCH --cpus-per-task={resources['cpus_per_task']}",
        updated,
    )
    updated = re.sub(
        r"(?m)^#SBATCH\s+--mem=\S+",
        f"#SBATCH --mem={resources['memory']}",
        updated,
    )
    updated = re.sub(
        r"(?mi)^%nprocshared=\d+",
        f"%nprocshared={resources['nprocshared']}",
        updated,
    )
    updated = re.sub(r"104cores|64cores|52cores|48cores", str(resources["partition"]), updated)
    return updated


def inject_gaussian_resource_provenance(
    payload: object, *, node_class: str, resources: JsonDict, source_path: Path
) -> object:
    if not isinstance(payload, dict):
        return payload
    adapted = dict(payload)
    provenance = dict(adapted.get("chem_compute_resource_adaptation") or {})
    provenance.update(
        {
            "schema_version": "chem_compute_gaussian_node_resource_adaptation.v1",
            "node_class": node_class,
            "resources": resources,
            "source_path": str(source_path),
            "adapted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scheduler_completed": False,
            "gaussian_normal_termination": None,
            "scientific_gate_status": "unknown",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    )
    adapted["chem_compute_resource_adaptation"] = provenance
    return adapted
