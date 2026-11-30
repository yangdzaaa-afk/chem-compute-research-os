"""Existing frozen campaign ledger resource and dependency tool adapters."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from chem_compute_core.recovery_receipts import completion_receipt_blockers
from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_text_input_hygiene import relative_path_or_name, sha256_file


def chem_compute_campaign_validate_ledger(arguments: JsonDict) -> JsonDict:
    ledger = dict(arguments.get("ledger") or {})
    tasks = [dict(task) for task in ledger.get("tasks") or []]
    required = ["task_id", "engine", "workdir", "state"]
    task_by_id = {str(task.get("task_id")): task for task in tasks if task.get("task_id")}
    findings: list[JsonDict] = []
    ready_task_ids: list[str] = []
    blocked_tasks: list[JsonDict] = []
    terminal_states = {"COMPLETED", "DONE", "CLOSED"}
    ready_states = {"STAGED", "READY", "PREPARED"}
    known_states = ready_states | terminal_states | {
        "PENDING",
        "SUBMITTED",
        "CONFIGURING",
        "RUNNING",
        "FAILED",
        "CANCELLED",
        "CANCELED",
        "BLOCKED",
    }
    for index, task in enumerate(tasks):
        task_id = str(task.get("task_id") or f"row-{index}")
        missing_fields = [field for field in required if not optional_string(task.get(field))]
        if missing_fields:
            findings.append(
                {
                    "task_id": task_id,
                    "severity": "BLOCK",
                    "code": "missing_required_fields",
                    "fields": missing_fields,
                }
            )
        deps = [str(dep) for dep in task.get("deps") or []]
        missing_deps = [dep for dep in deps if dep not in task_by_id]
        incomplete_deps = [
            dep
            for dep in deps
            if dep in task_by_id
            and str(task_by_id[dep].get("state") or "").upper() not in terminal_states
        ]
        dependency_blockers = {
            dep: list(_campaign_completion_receipt_blockers(task_by_id[dep], dep))
            for dep in deps
            if dep in task_by_id
        }
        dependency_blockers = {
            dep: blockers for dep, blockers in dependency_blockers.items() if blockers
        }
        if missing_deps or incomplete_deps or dependency_blockers:
            blocked_tasks.append(
                {
                    "task_id": task_id,
                    "missing_deps": missing_deps,
                    "incomplete_deps": incomplete_deps,
                    "dependency_blockers": dependency_blockers,
                }
            )
            continue
        state = str(task.get("state") or "").upper()
        if state in ready_states and not missing_fields:
            ready_task_ids.append(task_id)
        elif state and state not in known_states:
            blocked_tasks.append(
                {
                    "task_id": task_id,
                    "state": state,
                    "blockers": ["task_state_unrecognized"],
                }
            )
    return {
        "status": "ok" if not any(item["severity"] == "BLOCK" for item in findings) else "BLOCK",
        "campaign_id": ledger.get("campaign_id"),
        "task_count": len(tasks),
        "ready_task_ids": ready_task_ids,
        "blocked_tasks": blocked_tasks,
        "findings": findings,
        "schema": {
            "required_task_fields": required,
            "optional_task_fields": [
                "deps",
                "job_id",
                "job_name",
                "input_hash",
                "gate",
                "evidence",
                "artifacts",
                "recovery",
            ],
            "gate_statuses": [
                "PASS",
                "PASS_WITH_CAVEAT",
                "REWORKABLE_FAIL",
                "SCIENTIFIC_BLOCK",
                "PENDING",
            ],
        },
        "can_promote_to_success": False,
    }


def chem_compute_campaign_evaluate_resource_policy(arguments: JsonDict) -> JsonDict:
    nodes = [dict(node) for node in arguments.get("nodes") or []]
    active_jobs = [dict(job) for job in arguments.get("active_jobs") or []]
    policy = dict(arguments.get("policy") or {})
    allowed_classes = {
        int(value)
        for value in policy.get("allowed_node_classes") or []
        if str(value).strip().isdigit()
    }
    avoid_regex = optional_string(policy.get("avoid_job_name_regex"))
    avoid_pattern = re.compile(avoid_regex, flags=re.I) if avoid_regex else None
    avoided_nodes = nodes_with_matching_jobs(active_jobs, avoid_pattern)
    eligible: list[JsonDict] = []
    rejected: list[JsonDict] = []
    for node in nodes:
        reasons: list[str] = []
        node_name = str(node.get("node") or "")
        node_class = int(node.get("node_class") or node.get("cpus") or 0)
        if allowed_classes and node_class not in allowed_classes:
            reasons.append("node_class_not_allowed")
        if policy.get("only_idle_nodes") and "idle" not in str(node.get("state") or "").lower():
            reasons.append("node_not_idle")
        if (
            policy.get("require_full_node_eligible", True)
            and node.get("eligible_for_full_node_submit") is False
        ):
            reasons.append("not_full_node_eligible")
        if policy.get("avoid_nodes_with_running_jobs") and node_name in avoided_nodes:
            reasons.append("node_has_avoided_running_job")
        row = {
            "node": node_name,
            "node_class": node_class or None,
            "eligible_partitions": node.get("eligible_partitions") or node.get("partitions") or [],
            "evidence": {
                "source_node": node,
                "matching_jobs": avoided_nodes.get(node_name, []),
            },
        }
        if reasons:
            rejected.append({**row, "reasons": reasons})
        else:
            eligible.append(row)
    return {
        "status": "ok",
        "eligible_nodes": eligible,
        "rejected_nodes": rejected,
        "policy": policy,
        "can_promote_to_success": False,
    }


def nodes_with_matching_jobs(
    jobs: list[JsonDict], pattern: re.Pattern[str] | None
) -> dict[str, list[JsonDict]]:
    matched: dict[str, list[JsonDict]] = {}
    for job in jobs:
        if str(job.get("state") or "").upper() not in {"RUNNING", "CONFIGURING"}:
            continue
        if pattern is not None and not pattern.search(str(job.get("name") or "")):
            continue
        for node in re.findall(r"[A-Za-z]+[0-9]+|master", str(job.get("reason") or "")):
            matched.setdefault(node, []).append(job)
    return matched


def chem_compute_campaign_idempotency_check(arguments: JsonDict) -> JsonDict:
    task = dict(arguments.get("task") or {})
    active_jobs = [dict(job) for job in arguments.get("active_jobs") or []]
    ledger_tasks = [dict(item) for item in arguments.get("ledger_tasks") or []]
    existing = next(
        (
            job
            for job in [*active_jobs, *ledger_tasks]
            if campaign_job_matches_task(job, task)
            and str(job.get("state") or "").upper()
            in {"RUNNING", "PENDING", "SUBMITTED", "CONFIGURING"}
        ),
        None,
    )
    if existing:
        return {
            "status": "existing_active_job",
            "can_submit": False,
            "existing_job": existing,
            "blocking_reasons": ["existing_active_job_same_task"],
            "safe_replacement_required": True,
            "can_promote_to_success": False,
        }
    return {
        "status": "clear",
        "can_submit": True,
        "existing_job": None,
        "blocking_reasons": [],
        "safe_replacement_required": False,
        "can_promote_to_success": False,
    }


def campaign_job_matches_task(job: JsonDict, task: JsonDict) -> bool:
    for key in ["task_id", "workdir", "input_hash"]:
        if optional_string(task.get(key)) and optional_string(job.get(key)) == optional_string(
            task.get(key)
        ):
            return True
    job_name = optional_string(task.get("job_name")) or optional_string(task.get("task_id"))
    return bool(job_name and optional_string(job.get("name")) == job_name)


def chem_compute_campaign_discover_artifacts(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    engine = str(arguments.get("engine") or "").lower()
    artifact_patterns = {
        "log": ["*.log", "*.out"],
        "stderr": ["*.err"],
        "chk": ["*.chk"],
        "fchk": ["*.fchk"],
        "input": ["*.gjf", "*.com", "INCAR", "POSCAR"],
        "outcar": ["OUTCAR"],
        "oszicar": ["OSZICAR"],
        "contcar": ["CONTCAR"],
    }
    artifacts: JsonDict = {}
    for role, patterns in artifact_patterns.items():
        candidates: list[Path] = []
        for pattern in patterns:
            candidates.extend(path for path in workdir.glob(pattern) if path.is_file())
        if not candidates:
            continue
        chosen = max(candidates, key=lambda path: path.stat().st_mtime)
        artifacts[role] = {
            "path": str(chosen),
            "size": chosen.stat().st_size,
            "confidence": artifact_confidence(role=role, engine=engine, path=chosen),
            "candidates": [str(path) for path in sorted(candidates)],
        }
    return {
        "status": "ok" if workdir.exists() else "BLOCK",
        "workdir": str(workdir),
        "engine": engine or None,
        "artifacts": artifacts,
        "missing_core_roles": missing_core_artifact_roles(engine, artifacts),
        "can_promote_to_success": False,
    }


def artifact_confidence(*, role: str, engine: str, path: Path) -> str:
    if role in {"chk", "outcar", "oszicar", "contcar"}:
        return "high"
    if engine == "gaussian" and path.suffix.lower() in {".log", ".chk", ".gjf", ".com"}:
        return "high"
    if engine == "vasp" and path.name in {"OUTCAR", "OSZICAR", "CONTCAR", "INCAR", "POSCAR"}:
        return "high"
    return "medium"


def missing_core_artifact_roles(engine: str, artifacts: JsonDict) -> list[str]:
    if engine == "gaussian":
        required = ["log"]
    elif engine == "vasp":
        required = ["outcar", "oszicar"]
    else:
        required = []
    return [role for role in required if role not in artifacts]


def chem_compute_campaign_plan_followups(arguments: JsonDict) -> JsonDict:
    task = dict(arguments.get("task") or {})
    family = str(task.get("task_family") or task.get("family") or "").lower()
    gate = dict(task.get("gate") or {})
    status = str(gate.get("status") or task.get("gate_status") or "PENDING").upper()
    followups: list[JsonDict] = []
    caveats: list[str] = []
    if status == "PASS" and family in {"ts", "transition_state"}:
        status = "PASS_WITH_CAVEAT"
        caveats.append("ts_requires_irc_and_endpoint_followup")
        followups.extend(
            [
                {"type": "irc", "reason": "confirm_transition_state_connectivity"},
                {"type": "endpoint", "reason": "verify_irc_endpoints"},
            ]
        )
    if status == "PASS" and family in {"open_shell", "radical", "bs_singlet"}:
        status = "PASS_WITH_CAVEAT"
        caveats.append("open_shell_requires_stability_followup")
        followups.append({"type": "stability", "reason": "verify_wavefunction_stability"})
    if status == "PASS" and family == "scan":
        caveats.append("scan_requires_point_gate_review")
    return {
        "status": "ok",
        "task_id": task.get("task_id"),
        "gate_status": status,
        "required_followups": followups,
        "caveats": caveats,
        "can_promote_to_success": False,
    }


def chem_compute_campaign_record_recovery_lineage(arguments: JsonDict) -> JsonDict:
    parent = dict(arguments.get("parent_task") or {})
    recovery = dict(arguments.get("recovery_task") or {})
    changed = dict(arguments.get("changed_parameters") or {})
    chemistry_keys = {"charge", "multiplicity", "geometry", "coordinates", "functional", "basis"}
    scientific_changed = any(key.lower() in chemistry_keys for key in changed)
    return {
        "status": "ok",
        "parent_task_id": parent.get("task_id"),
        "recovery_task_id": recovery.get("task_id"),
        "failure_class": optional_string(arguments.get("failure_class")),
        "changed_parameters": changed,
        "scientific_system_changed": scientific_changed,
        "lineage": {
            "supersedes": parent.get("task_id"),
            "recovery": recovery.get("task_id"),
            "same_workdir": parent.get("workdir") == recovery.get("workdir"),
        },
        "can_promote_to_success": False,
    }


def chem_compute_campaign_plan_dag(arguments: JsonDict) -> JsonDict:
    tasks = [dict(task) for task in arguments.get("tasks") or []]
    task_by_id = {str(task.get("task_id")): task for task in tasks if task.get("task_id")}
    terminal = {"COMPLETED", "DONE", "CLOSED"}
    active = {"RUNNING", "PENDING", "SUBMITTED", "CONFIGURING"}
    ready_states = {"STAGED", "READY", "PREPARED"}
    ready: list[str] = []
    blocked: list[str] = []
    dependency_blockers: dict[str, dict[str, list[str]]] = {}
    active_ids: list[str] = []
    closed: list[str] = []
    for task in tasks:
        task_id = str(task.get("task_id") or "")
        state = str(task.get("state") or "").upper()
        deps = [str(dep) for dep in task.get("deps") or []]
        blockers_by_dependency = {
            dep: list(_campaign_completion_receipt_blockers(task_by_id[dep], dep))
            for dep in deps
            if dep in task_by_id
        }
        blockers_by_dependency = {
            dep: blockers for dep, blockers in blockers_by_dependency.items() if blockers
        }
        dependency_blockers[task_id] = blockers_by_dependency
        deps_satisfied = len(deps) == len([dep for dep in deps if dep in task_by_id]) and not any(
            blockers_by_dependency.values()
        )
        if state in terminal:
            closed.append(task_id)
        elif state in active:
            active_ids.append(task_id)
        elif state in ready_states and deps_satisfied:
            ready.append(task_id)
        else:
            blocked.append(task_id)
    return {
        "status": "ok",
        "ready_task_ids": ready,
        "blocked_task_ids": blocked,
        "active_task_ids": active_ids,
        "closed_task_ids": closed,
        "dependency_blockers": {
            task_id: blockers
            for task_id, blockers in dependency_blockers.items()
            if blockers
        },
        "can_promote_to_success": False,
    }


def _campaign_completion_receipt_blockers(
    parent: Mapping[str, Any], dependency_task_id: str
) -> tuple[str, ...]:
    checked_parent = dict(parent)
    snapshot = checked_parent.get("monitor_snapshot")
    if isinstance(snapshot, Mapping):
        if snapshot.get("snapshot_stale") is True or str(
            snapshot.get("freshness_status") or ""
        ).casefold() in {"stale", "expired"}:
            checked_parent["snapshot_stale"] = True
        elif snapshot.get("freshness_status") is not None:
            checked_parent.setdefault("freshness_status", snapshot.get("freshness_status"))
    return completion_receipt_blockers(checked_parent, dependency_task_id=dependency_task_id)


def chem_compute_campaign_evaluate_triggers(arguments: JsonDict) -> JsonDict:
    metrics = dict(arguments.get("metrics") or {})
    triggers = [dict(trigger) for trigger in arguments.get("triggers") or []]
    triggered: list[JsonDict] = []
    not_triggered: list[JsonDict] = []
    for trigger in triggers:
        metric = str(trigger.get("metric") or "")
        actual = metrics.get(metric)
        ok = compare_trigger(actual, trigger)
        row = {**trigger, "actual": actual}
        if ok:
            triggered.append(row)
        else:
            not_triggered.append(row)
    return {
        "status": "ok",
        "triggered": triggered,
        "not_triggered": not_triggered,
        "can_promote_to_success": False,
    }


def compare_trigger(actual: Any, trigger: JsonDict) -> bool:
    op = str(trigger.get("op") or "==")
    expected = trigger.get("value", trigger.get("threshold"))
    try:
        if op == ">=":
            return float(actual) >= float(expected)
        if op == ">":
            return float(actual) > float(expected)
        if op == "<=":
            return float(actual) <= float(expected)
        if op == "<":
            return float(actual) < float(expected)
    except (TypeError, ValueError):
        return False
    return actual == expected


def chem_compute_campaign_evidence_matrix(arguments: JsonDict) -> JsonDict:
    rows: list[JsonDict] = []
    for task in [dict(item) for item in arguments.get("tasks") or []]:
        gate = dict(task.get("gate") or {})
        rows.append(
            {
                "task_id": task.get("task_id"),
                "claim": task.get("claim") or task.get("conclusion"),
                "gate_status": gate.get("status") or task.get("gate_status"),
                "warnings": gate.get("warnings") or [],
                "evidence": task.get("evidence") or [],
            }
        )
    return {"status": "ok", "rows": rows, "can_promote_to_success": False}


def chem_compute_campaign_hash_manifest(arguments: JsonDict) -> JsonDict:
    source_root = Path(str(arguments.get("source_root") or ".")).resolve()
    files: list[JsonDict] = []
    for raw_path in arguments.get("paths") or []:
        path = Path(str(raw_path)).resolve()
        if not path.is_file():
            files.append({"path": str(path), "status": "missing"})
            continue
        files.append(
            {
                "path": str(path),
                "relative_path": relative_path_or_name(path, source_root),
                "size": path.stat().st_size,
                "sha256": sha256_file(path),
                "status": "ok",
            }
        )
    return {
        "status": "ok" if all(item["status"] == "ok" for item in files) else "partial_ok",
        "source_root": str(source_root),
        "files": files,
        "can_promote_to_success": False,
    }


def chem_compute_campaign_plan_candidate_structures(arguments: JsonDict) -> JsonDict:
    campaign_id = optional_string(arguments.get("campaign_id"))
    remote_root = optional_string(arguments.get("remote_root")).rstrip("/")
    seeds = [dict(seed) for seed in arguments.get("seeds") or []]
    candidates: list[JsonDict] = []
    for seed in seeds:
        candidates.extend(build_candidate_structure_rows(seed, remote_root=remote_root))
    return {
        "status": "ok",
        "campaign_id": campaign_id or None,
        "candidate_count": len(candidates),
        "candidate_manifest": candidates,
        "schema": {
            "required_candidate_fields": [
                "task_id",
                "engine",
                "task_family",
                "workdir",
                "source_seed_id",
            ],
            "optional_candidate_fields": [
                "parent_task_id",
                "structure_source",
                "adsorbate",
                "site",
                "fragment",
                "scan",
                "selection_rationale",
            ],
        },
        "can_promote_to_success": False,
    }


def build_candidate_structure_rows(seed: JsonDict, *, remote_root: str) -> list[JsonDict]:
    seed_id = normalize_candidate_token(optional_string(seed.get("seed_id")) or "seed")
    engine = optional_string(seed.get("engine")) or "generic"
    task_family = optional_string(seed.get("task_family")) or "candidate"
    rationale = normalize_string_list(seed.get("selection_rationale"))
    base = {
        "engine": engine,
        "task_family": task_family,
        "source_seed_id": seed.get("seed_id") or seed_id,
        "parent_task_id": seed.get("parent_task_id"),
        "structure_source": seed.get("structure_source"),
        "selection_rationale": rationale,
    }
    family = task_family.lower()
    rows: list[JsonDict] = []
    if family in {"adsorption", "slab_adsorption"}:
        adsorbates = normalize_string_list(seed.get("adsorbates")) or ["adsorbate"]
        sites = normalize_string_list(seed.get("sites")) or ["site"]
        for adsorbate in adsorbates:
            for site in sites:
                task_id = "__".join(
                    [
                        seed_id,
                        normalize_candidate_token(adsorbate),
                        normalize_candidate_token(site),
                    ]
                )
                rows.append(
                    {
                        **base,
                        "task_id": task_id,
                        "adsorbate": adsorbate,
                        "site": site,
                        "workdir": candidate_workdir(remote_root, task_id),
                    }
                )
        return rows
    if family in {"fragment", "fragments"}:
        fragments = normalize_string_list(seed.get("fragments")) or ["fragment"]
        for fragment in fragments:
            task_id = "__".join([seed_id, normalize_candidate_token(fragment)])
            rows.append(
                {
                    **base,
                    "task_id": task_id,
                    "fragment": fragment,
                    "workdir": candidate_workdir(remote_root, task_id),
                }
            )
        return rows
    if family in {"scan", "relaxed_scan", "modredundant_scan"}:
        scan_values = seed.get("scan_values") or seed.get("values") or []
        if not scan_values:
            scan_values = [None]
        for index, value in enumerate(scan_values, start=1):
            task_id = "__".join([seed_id, f"scan_{index:03d}"])
            rows.append(
                {
                    **base,
                    "task_id": task_id,
                    "scan": {
                        "coordinate": seed.get("scan_coordinate") or seed.get("coordinate"),
                        "atoms": seed.get("atoms") or [],
                        "value": value,
                    },
                    "workdir": candidate_workdir(remote_root, task_id),
                }
            )
        return rows
    task_id = seed_id
    return [
        {
            **base,
            "task_id": task_id,
            "workdir": candidate_workdir(remote_root, task_id),
        }
    ]


def candidate_workdir(remote_root: str, task_id: str) -> str | None:
    if not remote_root:
        return None
    return f"{remote_root}/{task_id}"


def normalize_candidate_token(value: object) -> str:
    text = str(value or "").strip()
    text = re.sub(r"[^A-Za-z0-9_.-]+", "_", text)
    text = text.strip("_")
    return text or "candidate"


def normalize_string_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, Iterable):
        return [str(item) for item in value if str(item)]
    return [str(value)]
