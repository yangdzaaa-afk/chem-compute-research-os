"""Native arrays composed over daily VASP checks and the shared submit guard."""

from __future__ import annotations

import uuid

from chem_mcp_shared import quote_linux
from daily_execution import daily_automation_mode, daily_input_guard, submit_daily_script
from project_tasks import hydrate_task, save_task_event
from project_vasp import scoped_paths
from servers.authorization import (
    authorization_record_execution,
    issue_project_operation_ticket,
    project_authorization_scope,
    record_project_execution,
    validate_project_lease_scope,
)


def render_array(entries, concurrency):
    """Each task has its own startup guard and shell, with no shared VASP files."""
    if not entries or type(concurrency) is not int or not 1 <= concurrency <= len(entries):
        raise ValueError("array_concurrency_invalid")
    first = entries[0][1]
    headers = [
        line
        for line in first["slurm_script"].splitlines()
        if line.startswith("#SBATCH")
        and not line.startswith(("#SBATCH --output", "#SBATCH --error", "#SBATCH --dependency"))
    ]
    lines = [
        "#!/bin/bash",
        *headers,
        f"#SBATCH --array=0-{len(entries) - 1}%{concurrency}",
        "#SBATCH --output=slurm-%A_%a.out",
        "set -euo pipefail",
        'case "${SLURM_ARRAY_TASK_ID:?}" in',
    ]
    guards = []
    for index, (values, preview) in enumerate(entries):
        guard = daily_input_guard(
            values["remote_root"],
            values["remote_workdir"],
            {key: item["sha256"] for key, item in preview["input_identity"].items()},
            preview["protected_outputs"],
        )
        body = "\n".join(
            line
            for line in preview["slurm_script"].splitlines()
            if not line.startswith(("#!", "#SBATCH"))
        )
        # Rendered engine scripts contain a fixed cwd; guards bind this same directory.
        lines.extend([f"{index})", *guard, "exec bash -c " + quote_linux(body), ";;"])
        guards.extend([*guard, 'acquire_submit_lock "$path"'])
    lines.extend(["*) exit 64;;", "esac"])
    return "\n".join(lines) + "\n", guards


def submit_project_array(arguments, executor, facade):
    with project_authorization_scope(arguments.get("project_root")):
        return _submit_project_array(arguments, executor, facade)


def _submit_project_array(arguments, executor, facade):
    from servers.vasp_daily import _NO_OVERWRITE, daily_vasp_submit

    daily_automation_mode(arguments)
    tasks = arguments.get("tasks") or []
    if not facade or not 1 <= len(tasks) <= 100:
        raise ValueError("bounded_task_batch_required")
    concurrency = arguments.get("array_concurrency")
    if type(concurrency) is not int or not 1 <= concurrency <= len(tasks):
        raise ValueError("array_concurrency_invalid")
    execute = arguments.get("execute") is True
    prepared, entries, records = [], [], []
    ids, paths = set(), set()
    attempt_id = uuid.uuid4().hex
    # Validate the full manifest before the first preparation side effect.
    for task in tasks:
        values = {**arguments, **task, "engine": "vasp", "backend": "remote", "execute": execute}
        values.pop("tasks", None)
        values.pop("submission_mode", None)
        from project_tasks import latest_task, task_directory

        task_directory(values)
        from project_layout import bind_project_paths

        values = bind_project_paths(values, action="prepare", persist=execute)
        existing = latest_task(values)
        if (
            execute
            and existing
            and (existing.get("job_ids") or existing.get("submission_uncertain"))
        ):
            raise ValueError("array_task_already_submitted_or_uncertain")
        scoped_paths(values, values["remote_workdir"])
        if values["task_id"] in ids or values["remote_workdir"] in paths:
            raise ValueError("batch_independent_task_directories_required")
        ids.add(values["task_id"])
        paths.add(values["remote_workdir"])
        prepared.append(values)
    common = (
        "target",
        "remote_root",
        "project_root",
        "resources",
        "module",
        "executable",
        "launcher",
        "mpi_type",
        "mpi_library",
        "authorized_nodes",
        "scheduler_dependency",
        "project_lease_path",
        "lease_id",
    )
    if any(any(values.get(key) != prepared[0].get(key) for key in common) for values in prepared):
        raise ValueError("array_requires_identical_scheduler_context")
    control = arguments.get("array_workdir")
    scoped_paths(prepared[0], str(control or ""))
    from project_layout import run_path

    run_path(prepared[0]["remote_root"], str(control), remote=True)
    if control in paths:
        raise ValueError("array_control_directory_must_be_distinct")
    for values in prepared:
        outcome = facade["prepare"](values)
        if str(outcome.get("status")).lower() in {"blocked", "block", "failed", "error", "invalid"}:
            return {"status": "blocked", "preparation": outcome, "submission_performed": False}
        values, _ = hydrate_task(values)
        with project_authorization_scope(values["project_root"]):
            daily = {**values, "workdir": values["remote_workdir"], "dry_run": not execute}
            project_lease = bool(
                values.get("project_lease_path") or values.get("lease_id")
            )
            array_remote_paths = [values["remote_workdir"]]
            if control:
                array_remote_paths.append(control)
            if execute and project_lease:
                checked = validate_project_lease_scope(
                    values,
                    target=values["target"],
                    engine="vasp",
                    operation="submit",
                    remote_paths=array_remote_paths,
                    resources=values.get("resources"),
                )
                if checked.get("status") != "authorized":
                    return checked
                daily["project_lease_path"] = checked["lease_path"]
                daily["lease_id"] = checked["lease_id"]
                records.append(
                    {
                        "project_lease_path": checked["lease_path"],
                        "lease_id": checked["lease_id"],
                        "project_root": values["project_root"],
                        "target": values["target"],
                        "engine": "vasp",
                        "operation": "submit",
                        "action": "submit_canonical_vasp_task",
                        "task_path": values["remote_workdir"],
                        "remote_paths": array_remote_paths,
                        "resources": values.get("resources"),
                        "run_id": f"array.{values['task_id']}.{attempt_id}",
                    }
                )
            elif execute:
                ticket = issue_project_operation_ticket(
                    values,
                    action="submit_canonical_vasp_task",
                    engine="vasp",
                    operation="submit",
                    target=values["target"],
                    remote_paths=[values["remote_workdir"], control],
                    expected_artifacts=["OUTCAR", "OSZICAR", "vasprun.xml", "CONTCAR"],
                )
                if ticket.get("status") != "authorized":
                    return ticket
                daily["authorization_ticket_path"] = ticket["ticket_path"]
                records.append(
                    {
                        "ticket_path": ticket["ticket_path"],
                        "target": values["target"],
                        "run_id": f"array.{values['task_id']}.{attempt_id}",
                        "command": "submit_canonical_vasp_task",
                    }
                )
            preview = daily_vasp_submit(daily, render_only=True)
        if not preview.get("can_submit"):
            return {"status": "blocked", "preflight": preview, "submission_performed": False}
        preview["protected_outputs"] = [
            name for name in _NO_OVERWRITE if name not in (values.get("restart_identity") or {})
        ]
        entries.append((values, preview))
    cap = (entries[0][1].get("authorization", {}).get("resource_limits") or {}).get(
        "max_concurrent_nodes"
    )
    nodes = prepared[0]["resources"]["nodes"]
    if execute and (not cap or concurrency * nodes > cap):
        raise ValueError("array_exceeds_project_concurrency_budget")
    script, guards = render_array(entries, concurrency)
    if not execute:
        return {
            "status": "planned",
            "slurm_script": script,
            "batch_is_native_slurm_array": True,
            "submission_performed": False,
        }
    task_record_paths = []
    for index, (values, preview) in enumerate(entries):
        values["scheduler_workdir"] = control
        values["array_task_index"] = index
        save_task_event(
            values,
            action="submit_intent",
            result={
                "status": "pending",
                "submission_uncertain": True,
                "input_identity": preview["input_identity"],
            },
        )
    result = {
        "status": "blocked",
        "submission_attempted": False,
        "submission_performed": False,
    }
    started_count = 0
    for record in records:
        if record.get("project_lease_path"):
            started = record_project_execution({**record, "event": "started", "status": "started"})
        else:
            started = authorization_record_execution({**record, "status": "started"})
        if started.get("status") != "ok":
            result["blockers"] = ["array_execution_record_failed"]
            break
        started_count += 1
    else:
        # The existing prepare operation records control-directory creation.
        from project_vasp import mutation

        created = mutation(
            prepared[0],
            executor,
            "set -euo pipefail\n"
            + f"root=$(readlink -f -- {quote_linux(prepared[0]['remote_root'])})\npath=$(readlink -m -- {quote_linux(control)})\n"
            + 'case "$path" in "$root"/*) ;; *) exit 64;; esac\n'
            + f"mkdir -- {quote_linux(control)}",
            paths=[control],
        )
        if created.get("status") == "completed":
            result = submit_daily_script(
                target=prepared[0]["target"],
                workdir=control,
                remote_root=prepared[0]["remote_root"],
                script=script,
                input_hashes={},
                protected_outputs=[],
                timeout_seconds=120,
                executor=lambda **values: executor(**values, expected_outputs=[]),
                maximum_project_nodes=cap,
                requested_nodes=concurrency * nodes,
                scheduler_dependency=prepared[0].get("scheduler_dependency", ""),
                pre_submit_guard=tuple(guards),
            )
        else:
            result["creation"] = created
            result["blockers"] = created.get("blockers") or ["array_control_directory_creation_failed"]
    result["submission_uncertain"] = result["status"] == "uncertain"
    job = result.get("job_id")
    children = []
    for index, ((values, preview), record) in enumerate(zip(entries, records, strict=True)):
        child = f"{job}_{index}" if job else None
        event = {
            **result,
            "job_id": child,
            "job_ids": [child] if child else [],
            "input_identity": preview["input_identity"],
        }
        task_record_paths.append(save_task_event(values, action="submit", result=event))
        children.append(
            {
                "task_id": values["task_id"],
                "remote_workdir": values["remote_workdir"],
                "job_id": child,
            }
        )
        if index >= started_count:
            continue
        if record.get("project_lease_path"):
            record_project_execution(
                {
                    **record,
                    "event": "completed" if result.get("submission_performed") else "failed",
                    "status": result["status"],
                    "job_id": child,
                    "job_ids": [child] if child else [],
                    "result_summary": result.get("status"),
                }
            )
        else:
            authorization_record_execution({**record, "status": result["status"], "job_id": child})
    monitor_result = {
        **result,
        "scheduler": "slurm",
        "job_ids": [child["job_id"] for child in children if child.get("job_id")],
        "submission_performed": bool(job and children),
        "task_record_ref": task_record_paths[0] if task_record_paths else None,
        "task_record_refs": task_record_paths,
    }
    background_monitor = None
    if execute and monitor_result["job_ids"]:
        from project_background import register_submission_monitor

        try:
            background_monitor = register_submission_monitor(
                {
                    **arguments,
                    "execute": True,
                    "backend": "remote",
                    "target": prepared[0]["target"],
                    "project_root": prepared[0]["project_root"],
                    "task_record_ref": task_record_paths[0] if task_record_paths else None,
                    "task_refs": task_record_paths,
                },
                monitor_result,
            )
        except Exception as exc:
            # The array submission is already durable at this point. A monitor
            # registration failure must remain an explicit follow-up failure,
            # never turn into a resubmission or erase the exact child IDs.
            background_monitor = {
                "status": "failed",
                "reason": f"registration_error:{type(exc).__name__}",
                "submission_preserved": True,
                "job_ids": monitor_result["job_ids"],
            }
        for values, child in zip(prepared, children, strict=True):
            save_task_event(
                values,
                action="monitor_registered" if background_monitor.get("status") in {
                    "registered", "started", "already_registered"
                } else "monitor_registration_failed",
                result={
                    **monitor_result,
                    "job_ids": [child["job_id"]],
                    "job_id": child["job_id"],
                    "background_monitor": background_monitor,
                },
            )
    return {
        **result,
        "tasks": children,
        "batch_is_native_slurm_array": True,
        "retry_permitted": False,
        "background_monitor": background_monitor,
        "task_record_refs": task_record_paths,
    }
