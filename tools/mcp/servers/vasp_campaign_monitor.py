"""Read-only VASP campaign monitoring and queue aggregation."""

from __future__ import annotations

from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string


def monitor_vasp_campaign_readonly(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_classification import classify_vasp_campaign_dag

    target = normalize_remote_target(optional_string(arguments.get("target")))
    from servers import remote_cluster

    queue = remote_cluster.remote_slurm_queue(
        {
            "target": target,
            "fixture_stdout": arguments.get("fixture_squeue_stdout"),
            "project_filter": optional_string(arguments.get("project_root")) or "",
        }
    )
    nodes = remote_cluster.remote_node_status(
        {
            "target": target,
            "fixture_stdout": arguments.get("fixture_sinfo_stdout"),
            "dedupe": True,
            "full_node_only": False,
        }
    )
    dag = classify_vasp_campaign_dag({**arguments, "include_scheduler_state": True})
    failures = collect_vasp_campaign_failures(dag)
    idle_nodes = [
        str(node.get("node"))
        for node in nodes.get("nodes", [])
        if "idle" in str(node.get("state") or "").lower()
    ]
    queue_summary = queue_jobs_to_vasp_task_state_summary(queue.get("jobs", []))
    dag_summary = dict(dag.get("summary") or {})
    for state, count in queue_summary.items():
        dag_summary[state] = max(int(dag_summary.get(state, 0) or 0), int(count or 0))
    dag["summary"] = dag_summary
    return {
        "status": "ok",
        "backend": arguments.get("backend") or "remote",
        "target": target,
        "side_effect_level": "P3_remote_read",
        "queue": {"status": queue.get("status"), "jobs": queue.get("jobs", [])},
        "nodes": {"status": nodes.get("status"), "nodes": nodes.get("nodes", [])},
        "idle_nodes": idle_nodes,
        "campaign_classification": dag,
        "stage_dag": dag,
        "recent_failures": failures,
        "mcp_warnings": monitor_vasp_warnings(queue, nodes, dag),
        "can_promote_to_success": False,
    }


def queue_jobs_to_vasp_task_state_summary(jobs: list[JsonDict]) -> JsonDict:
    summary = {
        "finished": 0,
        "running": 0,
        "pending": 0,
        "running_pending": 0,
        "continuable": 0,
        "not_started": 0,
        "blocked": 0,
    }
    for job in jobs:
        state = str(job.get("state") or job.get("job_state") or "").upper()
        if state in {"RUNNING", "R"}:
            summary["running"] += 1
        elif state in {"PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            summary["pending"] += 1
        elif state in {"COMPLETED", "CD"}:
            summary["finished"] += 1
        elif state:
            summary["running_pending"] += 1
    return summary


def collect_vasp_campaign_failures(dag: JsonDict) -> list[JsonDict]:
    failures = []
    for task in dag.get("tasks", []):
        for stage in task.get("stages", []):
            failure = stage.get("failure")
            if not failure or failure.get("failure_family") in {None, "none", "unknown"}:
                continue
            failures.append(
                {
                    "task": task.get("name"),
                    "stage": stage.get("stage"),
                    "workdir": stage.get("workdir"),
                    **failure,
                }
            )
    return failures


def monitor_vasp_warnings(queue: JsonDict, nodes: JsonDict, dag: JsonDict) -> list[str]:
    warnings = []
    if queue.get("status") in {
        "parse_empty",
        "scheduler_mismatch",
        "remote_unreachable",
        "permission_denied",
        "failed",
    }:
        warnings.append("queue_probe_failed")
    if nodes.get("status") not in {"ok", None}:
        warnings.append("node_probe_failed")
    if not dag.get("tasks"):
        warnings.append("campaign_has_no_tasks")
    return warnings
