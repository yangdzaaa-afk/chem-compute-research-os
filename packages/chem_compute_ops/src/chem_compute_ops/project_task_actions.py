"""Project task continuation, reconciliation, cancellation and recovery actions."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Any

from chem_compute_core.file_output import write_new_bytes
from chem_compute_core.runtime_support import quote_linux

from chem_compute_ops import project_task_store as _store
from chem_compute_ops.project_authorization import (
    authorization_record_execution,
    configured_authorization_context,
    issue_project_operation_ticket,
    project_authorization_scope,
    record_project_execution,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)
from chem_compute_ops.project_task_store import (
    CONTEXT_FIELDS,
    _calculation_id,
    _safe_input_identity,
    _task_authority_available,
    _task_authority_key,
    _task_authority_store,
    hydrate_task,
    latest_task,
    read_task_authority_page,
    read_task_authority_scope,
    read_task_record,
    save_task_event,
    task_directory,
    task_recovery_card,
)
from chem_compute_ops.task_record_storage import (
    parse_task_record_ref,
    task_record_receipt,
    task_record_ref,
)


def task_integrations() -> Any:
    return _store.task_integrations()


def guarded(handler: Any) -> Any:
    def call(arguments: dict[str, Any]) -> Any:
        try:
            return handler(arguments)
        except (ValueError, OSError, KeyError) as exc:
            return {"status": "blocked", "blockers": [str(exc)], "retry_permitted": False}

    return call


class _ProjectTaskActions:
    def __init__(self, executor: Any) -> None:
        self.executor = executor

    def blocked(self, code: Any) -> Any:
        return {"status": "blocked", "blockers": [code], "retry_permitted": False}

    def missing_task(self, arguments: dict[str, Any], *, action: Any) -> Any:
        result = self.blocked("task_record_missing")
        fields = ["project_root", "task_id", "job_id", "target", "remote_root", "remote_workdir"]
        if all(arguments.get(key) for key in fields):
            result["next_action"] = {
                "tool": "chem_compute_project_adopt",
                "arguments": {
                    **{key: arguments[key] for key in fields},
                    **({"engine": arguments["engine"]} if arguments.get("engine") else {}),
                    "execute": True,
                },
            }
        else:
            result["next_action"] = {"tool": "chem_compute_project_adopt", "required_fields": fields}
        result["resume_tool"] = "chem_compute_project_" + action
        return result

    def historical_owner_guard(self, record: Any) -> Any:
        owner = (record.get("historical_job") or {}).get("owner")
        if not owner:
            return []
        return [
            f'test "$(id -un)" = {quote_linux(owner)} '
            '|| { echo HISTORICAL_JOB_OWNER_MISMATCH >&2; exit 65; }',
        ]

    def listing(self, arguments: dict[str, Any]) -> Any:
        if arguments.get("view") in {"layout", "organize"}:
            inventory, organize_project = task_integrations().layout_operations()

            if arguments["view"] == "layout":
                from chem_compute_ops.project_layout import (
                    LOCAL_DIRECTORIES,
                    REMOTE_DIRECTORIES,
                    layout_state,
                )

                _, _, current = layout_state(arguments, read_only=True)
                return {"status": "ok", "inventory": inventory(arguments["project_root"]),
                        "local_directories": list(LOCAL_DIRECTORIES), "remote_directories": list(REMOTE_DIRECTORIES),
                        "max_directory_depth": 3, "bindings": current.payload if current else {}}
            return organize_project(arguments, executor=self.executor)
        if arguments.get("view") == "compact":
            return self.compact_context(arguments)
        if arguments.get("record_ref"):
            if arguments["record_ref"].startswith("chem-file://"):
                from chem_compute_ops.task_record_migration import read_imported_document

                raw = read_imported_document(arguments, arguments["record_ref"])
                try:
                    document = json.loads(raw)
                except json.JSONDecodeError:
                    document = [json.loads(line) for line in raw.splitlines() if line.strip()]
                return {"status": "ok", "record_ref": arguments["record_ref"], "record": document}
            if not arguments["record_ref"].startswith("chem-task://"):
                return {
                    "status": "ok", "record_ref": arguments["record_ref"],
                    "record": read_task_record(arguments["record_ref"], arguments),
                }
            project = str(Path(configured_authorization_context(arguments)["project_root"]).resolve())
            task_id, _ = parse_task_record_ref(arguments["record_ref"], project)
            arguments = {**arguments, "task_id": task_id}
        summary = arguments.get("view") == "summary"
        if arguments.get("task_id"):
            record = (
                read_task_record(arguments["record_ref"], arguments)
                if arguments.get("record_ref") else latest_task(arguments)
            )
            if not record:
                return self.blocked("task_record_missing")
            if arguments.get("view") == "annotate":
                note = str(arguments.get("note") or "").strip()
                if not note:
                    return self.blocked("task_note_required")
                reference = save_task_event(arguments, action="supplement", result={
                    "status": record["status"], "note": note,
                    "evidence_refs": arguments.get("evidence_refs") or [],
                }, expected_record=record, expected_event_id=record["event_id"])
                return {"status": "recorded", "task_id": record["task_id"], **task_record_receipt(reference)}
            if arguments.get("view") == "export":
                path = Path(arguments.get("export_path") or "")
                if not path.is_absolute():
                    return self.blocked("task_export_absolute_path_required")
                write_new_bytes(path, json.dumps(record, ensure_ascii=False, indent=2).encode())
                return {"status": "exported", "task_id": record["task_id"], "task_record_path": str(path)}
            if arguments.get("view") == "history":
                events = _task_authority_store(arguments, read_only=True).read_history(
                    _task_authority_key(arguments)
                )
                legacy = _task_authority_store(arguments, read_only=True).read_scope(
                    "daily_task_legacy_event", entity_prefix=_task_authority_key(arguments).entity_id+":"
                )
                combined = {entry.payload["event_id"]: dict(entry.payload) for entry in [*events, *legacy]}
                ordered = sorted(combined.values(), key=lambda item: item.get("recorded_at_ns") or item.get("event_recorded_at_ns") or 0)
                return {
                    "status": "ok", "task_id": record["task_id"],
                    "task_record_ref": task_record_ref(record, current=True),
                    "events": ordered[-int(arguments.get("limit", 20)):],
                    "total": len(ordered),
                }
            from chem_compute_ops.task_record_migration import related_documents

            return {
                "status": "ok",
                "task_id": record["task_id"],
                "task_record_ref": task_record_ref(record, current=True),
                "task": record if arguments.get("view") == "full" else task_recovery_card(record),
                **({"related_records": related_documents(arguments)}
                   if arguments.get("view") == "full" else {}),
                "history_is_authorization": False,
            }
        context = configured_authorization_context(arguments)
        root = Path(context["evidence_root"]) / "daily-tasks"
        limit = min(int(arguments.get("limit", 20)), 100)
        if limit < 1:
            return self.blocked("limit_invalid")
        records = []
        if _task_authority_available(arguments):
            page = read_task_authority_page(arguments, limit=limit)
            for entry in page.pop("entries"):
                record = entry["payload"].get("record")
                if not isinstance(record, dict):
                    record = latest_task({**arguments, "task_id": entry["payload"]["task_id"]})
                if record:
                    records.append(record)
            if page["total"] or arguments.get("cursor"):
                return {
                    "status": "ok",
                    "tasks": [task_recovery_card(record) if summary else record for record in records],
                    **page,
                    "history_is_authorization": False,
                }
        if arguments.get("cursor"):
            return self.blocked("task_cursor_requires_durable_index")
        seen = {record["task_id"] for record in records}
        if root.exists():
            for directory in root.iterdir():
                if len(records) >= 1000:
                    return self.blocked("task_index_scan_limit_exceeded")
                if directory.is_dir() and not directory.is_symlink() and directory.name not in seen:
                    record = latest_task({**arguments, "task_id": directory.name})
                    if record and (not arguments.get("engine") or (record.get("context") or {}).get("engine") == arguments["engine"]):
                        records.append(record)
        records.sort(key=lambda r: r["recorded_at_ns"], reverse=True)
        return {
            "status": "ok",
            "tasks": [task_recovery_card(record) if summary else record for record in records[:limit]],
            "total": len(records),
            "has_more": len(records) > limit,
            "next_cursor": None,
            "pagination_status": "legacy_index_required" if len(records) > limit else "complete",
            "history_is_authorization": False,
        }

    def compact_context(self, arguments: dict[str, Any]) -> Any:
        session_id = arguments.get("session_id") or ""
        if not isinstance(session_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", session_id
        ):
            return {}
        with project_authorization_scope(arguments.get("project_root"), read_only=True):
            page: dict[str, Any] = read_task_authority_page(
                arguments, limit=4, codex_thread_id=session_id
            ) if _task_authority_available(arguments) else {"entries": [], "total": 0}
            records = page["entries"]
            bound = [
                entry["payload"]
                for entry in records
                if entry["payload"].get("codex_thread_id") == session_id
            ]
            bound.sort(key=lambda record: record["event_recorded_at_ns"], reverse=True)
            cards = []
            for entry in bound[:4]:
                record = latest_task({**arguments, "task_id": entry["task_id"]})
                if record is None or record.get("codex_thread_id") != session_id:
                    continue
                card = task_recovery_card(record)
                cards.append({
                    key: card[key]
                    for key in (
                        "task_id",
                        "stage",
                        "next_action",
                        "input_revision",
                        "input_identity",
                        "job_ids",
                        "objective_ref",
                        "research_question_ref",
                        "branch_ref",
                        "objective_binding",
                    )
                    if key in card
                })
                if card.get("objective_ref"):
                    from chem_compute_ops.research_plan_store import (
                        ResearchPlanStore,
                        objective_card,
                    )

                    objective = ResearchPlanStore(arguments["project_root"]).read_objective(card["objective_ref"])
                    if objective:
                        cards[-1]["objective_context"] = objective_card(objective)
                cards[-1]["unexpanded_task_count"] = max(0, page["total"] - 4)
            from chem_compute_ops.research_plan_store import ResearchPlanStore, objective_card

            represented = {card.get("objective_ref") for card in cards}
            for objective in ResearchPlanStore(arguments["project_root"]).list_objectives():
                if objective["objective_ref"] not in represented and session_id in objective.get("codex_thread_ids", []):
                    cards.append({"objective_ref": objective["objective_ref"],
                                  "objective_context": objective_card(objective),
                                  "stage": "no_current_task", "next_action": "observe_existing_jobs"})
        if not cards:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "Chem Compute 持久任务恢复 " + json.dumps(cards, ensure_ascii=False),
            }
        }

    def reconcile(self, arguments: dict[str, Any]) -> Any:
        arguments, record = hydrate_task(arguments)
        if not record:
            return self.missing_task(arguments, action="reconcile")
        workdir = str(arguments.get("remote_workdir") or "")
        if not workdir.startswith("/") or ".." in Path(workdir).parts:
            return self.blocked("remote_workdir_invalid")
        scheduler_workdir = record.get("context", {}).get("scheduler_workdir") or workdir
        array_index = record.get("context", {}).get("array_task_index")
        if array_index is not None and (type(array_index) is not int or not 0 <= array_index < 100):
            return self.blocked("array_task_index_invalid")
        lock_name = ".chem-compute-gromacs-submit.lock" if (
            (record.get("preparation_plan") or {}).get("engine_adapter_version") == "chem.compute.md.prepared-tpr.v1"
        ) else ".chem-compute-daily-submit.lock"
        lock_path = str(scheduler_workdir).rstrip("/") + "/" + lock_name + "/job-id"
        command = "\n".join(
            [
                "set -euo pipefail",
                *self.historical_owner_guard(record),
                f"path=$(readlink -f -- {quote_linux(workdir)})",
                'test -d "$path"',
                'printf "WORKDIR=%s\\n" "$path"',
                "lock_job=''",
                f"if test -f {quote_linux(lock_path)} && test ! -L {quote_linux(lock_path)}; then",
                f"lock_job=$(head -c 128 -- {quote_linux(lock_path)})",
                "lock_job=${lock_job%%;*}",
                "if [[ ! \"$lock_job\" =~ ^[0-9]+(_[0-9]+)?$ ]]; then lock_job=''; fi",
                *(
                    [f'if test -n "$lock_job"; then lock_job="${{lock_job}}_{array_index}"; fi']
                    if array_index is not None
                    else []
                ),
                'if test -n "$lock_job"; then printf "LOCK_JOB=%s\\n" "$lock_job"; fi; fi',
                'squeue --noheader --array --user="$(id -un)" --format="%i|%Z"',
            ]
        )
        indexed_jobs = [str(job) for job in record.get("job_ids", [])]
        historical_job = record.get("historical_job") or {}
        accounting_fields = "JobID%64,State,ExitCode"
        if historical_job:
            accounting_fields += ",User,WorkDir"
        if indexed_jobs and all(re.fullmatch(r"\d+(?:_\d+)?", job) for job in indexed_jobs):
            command += "\n" + "\n".join(
                [
                    f"if accounting=$(sacct -n -P -j {','.join(indexed_jobs)} --format={accounting_fields}); then",
                    "printf '%s\\n' \"$accounting\" | sed 's/^/ACCOUNT|/'",
                    "else echo ACCOUNTING_UNAVAILABLE; fi",
                ]
            )
        elif not indexed_jobs:
            command += '\nif test -n "$lock_job"; then\n' + "\n".join(
                [
                    'if accounting=$(sacct -n -P -j "$lock_job" --format=JobID%64,State,ExitCode); then',
                    "printf '%s\\n' \"$accounting\" | sed 's/^/ACCOUNT|/'",
                    "else echo ACCOUNTING_UNAVAILABLE; fi\nfi",
                ]
            )
        if arguments.get("execute") is not True:
            return {"status": "planned", "remote_command": command, "retry_permitted": False}
        execution = self.executor(
            target=arguments.get("target"),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=30,
            tool_id="squeue",
            side_effect_level="P3_remote_probe",
            expected_outputs=[],
        )
        matches = []
        accounting = {}
        queue_rows = []
        actual = None
        for line in str(execution.get("stdout") or "").splitlines():
            if line.startswith("WORKDIR="):
                actual = line.removeprefix("WORKDIR=")
            elif line.startswith("LOCK_JOB=") and not indexed_jobs:
                candidate = line.removeprefix("LOCK_JOB=")
                if re.fullmatch(r"\d+(?:_\d+)?", candidate) and (
                    array_index is None or candidate.endswith("_" + str(array_index))
                ):
                    indexed_jobs.append(candidate)
            elif line.startswith("ACCOUNT|"):
                fields = line.split("|")
                if len(fields) >= 4 and fields[1] in indexed_jobs:
                    if historical_job and fields[4:6] != [historical_job["owner"], scheduler_workdir]:
                        continue
                    accounting[fields[1]] = {"state": fields[2], "exit_code": fields[3]}
            elif "|" in line:
                queue_rows.append(line.split("|", 1))
        if execution.get("status") != "completed":
            reason = (
                "historical_job_owner_mismatch"
                if "HISTORICAL_JOB_OWNER_MISMATCH" in str(execution.get("stderr") or "")
                else "scheduler_reconciliation_failed"
            )
            return {**self.blocked(reason), "execution": execution}
        if actual != workdir:
            return {**self.blocked("scheduler_reconciliation_workdir_mismatch"), "execution": execution}
        for job, scheduler_path in queue_rows:
            if scheduler_path != scheduler_workdir or not re.fullmatch(r"\d+(?:_\d+)?", job):
                continue
            if indexed_jobs and job not in indexed_jobs:
                continue
            if not indexed_jobs and array_index is not None and not job.endswith(f"_{array_index}"):
                continue
            if not indexed_jobs and array_index is None and scheduler_workdir != workdir:
                continue
            matches.append(job)
        result = {
            "status": "observed",
            "execution": execution,
            "job_ids": indexed_jobs or matches,
            "matching_active_job_ids": matches,
            "accounting": accounting,
            "scheduler_terminal_confirmed": bool(indexed_jobs)
            and all(
                accounting.get(job, {}).get("state", "").split(" ", 1)[0]
                in {
                    "COMPLETED",
                    "FAILED",
                    "CANCELLED",
                    "TIMEOUT",
                    "NODE_FAIL",
                    "OUT_OF_MEMORY",
                    "PREEMPTED",
                    "BOOT_FAIL",
                    "DEADLINE",
                }
                for job in indexed_jobs
            ),
            "retry_permitted": False,
            "submission_uncertain": not bool(matches or indexed_jobs),
        }
        if matches or accounting or (indexed_jobs and not record.get("job_ids")):
            save_task_event(arguments, action="reconcile", result=result, expected_record=record)
        return result

    def cancel(self, arguments: dict[str, Any]) -> Any:
        if "tasks" in arguments:
            tasks = arguments.get("tasks")
            if not isinstance(tasks, list) or not 1 <= len(tasks) <= 100:
                return self.blocked("bounded_exact_task_list_required")
            identities = []
            for task in tasks:
                if (
                    not isinstance(task, dict)
                    or set(task) != {"task_id", "job_id"}
                    or not isinstance(task["task_id"], str)
                    or not task["task_id"]
                    or not isinstance(task["job_id"], str)
                    or not re.fullmatch(r"\d+(?:_\d+)?", task["job_id"])
                ):
                    return self.blocked("exact_task_and_job_identity_required")
                identities.append((task["task_id"], task["job_id"]))
            if len(set(identities)) != len(identities):
                return self.blocked("duplicate_batch_task_identity")
            common = {key: value for key, value in arguments.items() if key not in {"tasks", "task_id", "job_id"}}
            results = []
            for task in tasks:
                try:
                    result = self.cancel({**common, **task})
                except (OSError, TypeError, ValueError) as exc:
                    result = self.blocked(str(exc) or "batch_cancel_failed")
                results.append({**task, **result})
            complete = all(row.get("status") in {"cancel_requested", "planned", "skipped"} for row in results)
            return {
                "status": "completed" if complete else "partial",
                "tasks": results,
                "side_effects_executed": any(row.get("side_effects_executed") for row in results),
                "scheduler_terminal_confirmed": False,
            }
        arguments, record = hydrate_task(arguments)
        if not record:
            return self.missing_task(arguments, action="cancel")
        jobs = record.get("job_ids") or []
        requested = str(arguments.get("job_id") or (jobs[0] if len(jobs) == 1 else ""))
        if requested not in jobs or not re.fullmatch(r"\d+(?:_\d+)?", requested):
            return self.blocked("indexed_job_id_required")
        workdir = str(arguments.get("remote_workdir") or "")
        remote_root = str(arguments.get("remote_root") or "")
        scheduler_workdir = str(record.get("context", {}).get("scheduler_workdir") or workdir)
        if not workdir.startswith("/") or not remote_root.startswith("/") or workdir == remote_root:
            return self.blocked("remote_project_scope_required")
        command = "\n".join(
            [
                "set -euo pipefail",
                *self.historical_owner_guard(record),
                f"root=$(readlink -f -- {quote_linux(remote_root)})",
                f"path=$(readlink -f -- {quote_linux(workdir)})",
                'case "$path" in "$root"/*) ;; *) exit 64;; esac',
                f"scheduler_path=$(readlink -f -- {quote_linux(scheduler_workdir)})",
                'case "$scheduler_path" in "$root"/*) ;; *) exit 64;; esac',
                f"job={quote_linux(requested)}",
                'actual=$(squeue --noheader --array --jobs="$job" --format="%i|%u|%Z")',
                'test "$actual" = "$job|$(id -un)|$scheduler_path" || { echo JOB_OWNER_OR_WORKDIR_MISMATCH >&2; exit 65; }',
                *(
                    [
                        'state=$(squeue --noheader --array --jobs="$job" --format="%T")',
                        'if test "$state" != PENDING; then printf "SKIPPED_NOT_PENDING\\n"; exit 0; fi',
                        'scancel --state=PENDING --user="$(id -un)" -- "$job"',
                    ]
                    if arguments.get("only_pending") is True
                    else ['scancel --user="$(id -un)" -- "$job"']
                ),
            ]
        )
        if arguments.get("execute") is not True:
            return {
                "status": "planned",
                "job_id": requested,
                "remote_command": command,
                "side_effects_executed": False,
            }
        with project_authorization_scope(arguments.get("project_root")):
            remote_paths = list(dict.fromkeys([workdir, scheduler_workdir]))
            run_id = "cancel." + uuid.uuid4().hex
            project_lease = bool(
                arguments.get("project_lease_path") or arguments.get("lease_id")
            )
            if project_lease:
                checked = validate_project_lease_scope(
                    arguments,
                    target=arguments.get("target"),
                    engine=arguments["engine"],
                    operation="cancel",
                    remote_paths=remote_paths,
                    resources=arguments.get("resources"),
                )
                if checked.get("status") != "authorized":
                    return checked
                record_args = {
                    "project_lease_path": checked.get("lease_path"),
                    "lease_id": checked.get("lease_id"),
                    "target": arguments.get("target"),
                    "engine": arguments["engine"],
                    "operation": "cancel",
                    "action": "cancel_own_job",
                    "task_path": workdir,
                    "remote_paths": remote_paths,
                    "run_id": run_id,
                    "job_id": requested,
                }
                started = record_project_execution({**record_args, "event": "started"})
            else:
                ticket = issue_project_operation_ticket(
                    arguments,
                    action="cancel_own_job",
                    engine=arguments["engine"],
                    operation="cancel",
                    target=arguments.get("target"),
                    remote_paths=remote_paths,
                    command_candidates=["scancel"],
                )
                if ticket.get("status") != "authorized":
                    return ticket
                checked = validate_authorization_ticket_scope(
                    ticket_path=ticket["ticket_path"],
                    command_candidates=["cancel_own_job"],
                    target=arguments.get("target"),
                    remote_paths=remote_paths,
                )
                if checked.get("status") != "authorized":
                    return checked
                record_args = {
                    "ticket_path": ticket["ticket_path"],
                    "target": arguments.get("target"),
                    "run_id": run_id,
                    "command": "cancel_own_job",
                    "job_id": requested,
                }
                started = authorization_record_execution({**record_args, "status": "started"})
            if started.get("status") != "ok":
                return started
            execution = self.executor(
                target=arguments.get("target"),
                remote_command="bash -lc " + quote_linux(command),
                timeout_seconds=30,
                tool_id="scancel",
                side_effect_level="P5_remote_scheduler_write",
                expected_outputs=[],
            )
            result = {
                "status": "skipped"
                if execution.get("status") == "completed" and "SKIPPED_NOT_PENDING" in str(execution.get("stdout") or "")
                else "cancel_requested"
                if execution.get("status") == "completed"
                else "blocked",
                "job_id": requested,
                "execution": execution,
                "side_effects_executed": execution.get("status") == "completed" and "SKIPPED_NOT_PENDING" not in str(execution.get("stdout") or ""),
                "scheduler_terminal_confirmed": False,
            }
            if result["status"] == "blocked":
                stderr = str(execution.get("stderr") or "")
                if "HISTORICAL_JOB_OWNER_MISMATCH" in stderr:
                    result["blockers"] = ["historical_job_owner_mismatch"]
                elif "JOB_OWNER_OR_WORKDIR_MISMATCH" in stderr:
                    result["blockers"] = ["job_identity_mismatch"]
            if project_lease:
                result["execution_record"] = record_project_execution(
                    {
                        **record_args,
                        "event": "completed" if result["status"] in {"cancel_requested", "skipped"} else "failed",
                        "status": result["status"],
                        "result_summary": result["status"],
                    }
                )
            else:
                result["execution_record"] = authorization_record_execution(
                    {**record_args, "status": result["status"]}
                )
            save_task_event(arguments, action="cancel", result=result)
            return result

    def adjust_queue(self, arguments: dict[str, Any]) -> Any:
        arguments, record = hydrate_task(arguments)
        if not record:
            return self.missing_task(arguments, action="adjust_queue")
        context = record.get("context", {})
        target = context.get("target")
        engine = context.get("engine")
        workdir = context.get("remote_workdir") or ""
        scheduler_workdir = context.get("scheduler_workdir") or workdir
        remote_root = context.get("remote_root") or ""
        if not target or not engine or not all(
            path.startswith("/") for path in (remote_root, workdir, scheduler_workdir)
        ):
            return self.blocked("indexed_remote_task_scope_required")
        jobs = record.get("job_ids") or []
        job_id = str(arguments.get("job_id") or (jobs[0] if len(jobs) == 1 else ""))
        if job_id not in jobs or not re.fullmatch(r"[0-9]+(?:_[0-9]+)?", job_id):
            return self.blocked("indexed_job_id_required")

        priority = arguments.get("priority")
        nice = arguments.get("nice")
        partition = arguments.get("partition")
        if priority is None and nice is None and partition is None:
            return self.blocked("queue_setting_required")
        if priority is not None and nice is not None:
            return self.blocked("priority_and_nice_are_mutually_exclusive")
        if priority is not None and (type(priority) is not int or not 1 <= priority <= 4294967293):
            return self.blocked("invalid_slurm_priority")
        if nice is not None and (type(nice) is not int or not 0 <= nice <= 2147483645):
            return self.blocked("invalid_slurm_nice")
        if partition is not None and (
            not isinstance(partition, str)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", partition)
        ):
            return self.blocked("invalid_slurm_partition")
        settings = {
            key: value
            for key, value in (("Priority", priority), ("Nice", nice), ("Partition", partition))
            if value is not None
        }
        update = " ".join(
            quote_linux(value)
            for value in [
                "scontrol",
                "update",
                f"JobId={job_id}",
                *(f"{key}={value}" for key, value in settings.items()),
            ]
        )
        result = {"status": "planned", "job_id": job_id, "settings": settings}
        if arguments.get("execute") is not True:
            return {**result, "side_effects_executed": False}

        command = "\n".join(
            [
                "set -euo pipefail",
                *self.historical_owner_guard(record),
                f"root=$(readlink -f -- {quote_linux(remote_root)})",
                f"path=$(readlink -f -- {quote_linux(workdir)})",
                'case "$path" in "$root"/*) ;; *) exit 64;; esac',
                f"scheduler_path=$(readlink -f -- {quote_linux(scheduler_workdir)})",
                'case "$scheduler_path" in "$root"/*) ;; *) exit 64;; esac',
                f"job={quote_linux(job_id)}",
                'actual=$(squeue --noheader --array --jobs="$job" --format="%i|%u|%Z|%T")',
                'test "$actual" = "$job|$(id -un)|$scheduler_path|PENDING" || '
                '{ echo JOB_NOT_PENDING_OR_IDENTITY_MISMATCH >&2; exit 65; }',
                update,
            ]
        )
        resources = dict(context.get("resources") or {})
        if partition is not None:
            resources["partition"] = partition
        operation = {
            **arguments,
            "action": "adjust_own_job_queue",
            "operation": "adjust_queue",
            "target": target,
            "engine": engine,
            "remote_paths": list(dict.fromkeys((workdir, scheduler_workdir))),
            "task_path": workdir,
            "resources": resources,
            "job_id": job_id,
            "run_id": "adjust_queue." + uuid.uuid4().hex,
        }
        with project_authorization_scope(arguments.get("project_root")):
            started = record_project_execution({**operation, "event": "started"})
            if started.get("status") != "ok":
                return started
            execution = self.executor(
                target=target,
                remote_command="bash -lc " + quote_linux(command),
                timeout_seconds=30,
                tool_id="scontrol",
                side_effect_level="P5_remote_scheduler_write",
                expected_outputs=[],
            )
            updated = execution.get("status") == "completed"
            result["status"] = "queue_update_accepted" if updated else "queue_update_unconfirmed"
            execution_record = record_project_execution(
                {
                    **operation,
                    "project_lease_path": started["authorization"]["lease_path"],
                    "lease_id": started["lease_id"],
                    "event": "completed" if updated else "failed",
                    "status": result["status"],
                    "result_summary": f"{result['status']} {json.dumps(settings, sort_keys=True)}",
                }
            )
        return {
            **result,
            "execution": execution,
            "execution_record": execution_record,
            "side_effects_executed": True if updated else None,
        }

    def recover(self, arguments: dict[str, Any]) -> Any:
        source, record = hydrate_task(arguments)
        if not record:
            return self.blocked("task_record_missing")
        from chem_compute_ops.project_layout import recovery_paths

        paths = recovery_paths(source, arguments)
        arguments = {**arguments, "new_remote_workdir": paths.get("remote_workdir"),
                     "_recovery_workdir": paths["workdir"]}
        if arguments.get("recovery_mode", "original") != "original":
            return task_integrations().recover_geometry(arguments, source, record, self.executor)
        new_id = str(arguments.get("new_task_id") or "")
        if new_id == record["task_id"]:
            return self.blocked("new_task_identity_required")
        # Validate task id and project before creating anything.
        _, project = task_directory({**source, "task_id": new_id})
        destination = Path(paths["workdir"])
        remote = str(arguments.get("new_remote_workdir") or "")
        old_remote = str(source.get("remote_workdir") or "")
        root = str(source.get("remote_root") or "")
        if source.get("backend", "remote") == "remote" and (
            not remote.startswith(root.rstrip("/") + "/")
            or not root.startswith("/")
            or ".." in Path(remote).parts
            or remote == old_remote
        ):
            return self.blocked("new_remote_workdir_in_project_required")
        plan = record.get("preparation_plan") or {}
        original = Path(
            plan.get("local_bundle_dir") or source.get("workdir") or project / record["task_id"]
        ).resolve()
        if not original.is_relative_to(project):
            return self.blocked("recovery_source_outside_project")
        names = list(record.get("input_identity") or {})
        inputs: list[tuple[str, bytes]] = []
        for name in names:
            if Path(name).name != name:
                continue
            path = original / name
            snapshot = record["input_identity"][name].get("snapshot_path")
            allowed_root = original
            if not path.exists() and snapshot:
                allowed_root = Path(configured_authorization_context(source)["evidence_root"])
                path = Path(snapshot)
            if path.is_symlink() or not path.resolve().is_relative_to(allowed_root):
                return self.blocked("recovery_input_symlink_forbidden")
            if path.is_file():
                if (
                    path.stat().st_size > 128_000_000
                    or sum(len(data) for _, data in inputs) + path.stat().st_size > 256_000_000
                ):
                    return self.blocked("recovery_input_copy_budget_exceeded")
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != record["input_identity"][name]["sha256"]:
                    return self.blocked("recovery_input_identity_changed")
                inputs.append((name, data))
            else:
                return self.blocked("recovery_original_input_missing:" + name)
        if not inputs:
            return self.blocked("recovery_original_inputs_missing")
        next_args = {
            **{
                key: source[key]
                for key in CONTEXT_FIELDS
                if key in source and key not in {"scheduler_workdir", "array_task_index",
                    "source_directory", "input_path", "input_paths", "local_bundle_dir"}
            },
            "project_root": str(project),
            "task_id": new_id,
            "workdir": str(destination),
            "local_bundle_dir": str(destination),
            "remote_workdir": remote,
            "logical_task_id": source.get("logical_task_id") or record["task_id"],
            "input_paths": [str(destination / name) for name, _ in inputs],
        }
        selected = Path(str(source.get("input_file") or "POSCAR")).name
        native_recovery = str(plan.get("engine_adapter_version") or "").startswith("chem.compute.")
        if selected in dict(inputs):
            next_args["input_file"] = selected
            if source.get("engine") != "vasp" or native_recovery:
                next_args["input_path"] = str(destination / selected)
        if source.get("engine") == "vasp" and native_recovery:
            next_args["source_directory"] = str(destination)
        for key in ("tpr_path", "manifest_path"):
            if source.get(key):
                next_args[key] = str(destination / Path(source[key]).name)
        recovered_identity = {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                              for name, data in inputs}
        existing_child = latest_task(next_args)
        if existing_child:
            lineage = existing_child.get("lineage") or {}
            context = existing_child.get("context") or {}
            if (lineage.get("parent_calculation_id") != _calculation_id(record)
                or lineage.get("parent_task_id") != record["task_id"]
                or lineage.get("recovery_mode", "original") != "original"
                or context.get("workdir") != str(destination) or context.get("remote_workdir") != remote
                or _safe_input_identity(existing_child) != recovered_identity):
                return self.blocked("recovery_child_task_already_exists")
            if any((destination / name).is_symlink() or not (destination / name).is_file()
                   or (destination / name).read_bytes() != data for name, data in inputs):
                return self.blocked("recovery_destination_content_mismatch")
            # An identical retry returns the existing child without appending
            # an event or reverting a child that has since advanced.
            return {"status": "inputs_recovered", "task_id": new_id, "workdir": str(destination),
                    "remote_workdir": remote, "recovery_reused": True, "submission_performed": False,
                    **task_record_receipt(task_record_ref(existing_child))}
        if arguments.get("execute") is not True:
            return {
                "status": "planned",
                "new_workdir": str(destination),
                "new_remote_workdir": remote,
                "input_files": [name for name, _ in inputs],
                "submission_performed": False,
            }
        destination.mkdir(parents=True, exist_ok=True)
        for name, data in inputs:
            path = destination / name
            if path.exists():
                if path.is_symlink() or path.read_bytes() != data:
                    return self.blocked("recovery_destination_content_mismatch")
            else:
                write_new_bytes(path, data)
        receipt = save_task_event(
            next_args, action="recover_inputs", result={
                "status": "inputs_recovered", "job_ids": [],
                "input_identity": recovered_identity,
                "lineage": {"parent_task_id": record["task_id"],
                            "parent_calculation_id": _calculation_id(record),
                            "parent_input_revision": record.get("input_revision"),
                            "recovery_mode": "original", "parent_input_identity": record["input_identity"],
                            "reason": arguments.get("input_revision_reason") or "original_inputs"},
            }, expected_record={},
        )
        return {
            "status": "inputs_recovered",
            "task_id": new_id,
            "workdir": str(destination),
            "remote_workdir": remote,
            **task_record_receipt(receipt),
            "submission_performed": False,
            "message": "已在新目录恢复原始输入。提交时仍会重新检查许可、资源和远端输入。",
        }

    def rebuild_projection(self, arguments: dict[str, Any]) -> Any:
        project_root = arguments.get("project_root")
        if not isinstance(project_root, str) or not project_root.strip():
            return self.blocked("project_root_required")
        records = read_task_authority_scope(arguments, limit=int(arguments.get("limit", 1000)))
        from chem_compute_ops.workbench_projection import (
            rebuild_project_projection_from_authority,
        )

        path = rebuild_project_projection_from_authority(
            project_root=project_root,
            authority_records=records,
            title=str(arguments.get("title") or "科研工作区"),
        )
        from chem_compute_ops.project_layout import update_overview

        update_overview(arguments)
        return {
            "status": "ok",
            "projection_path": str(path),
            "authority_record_count": len(records),
            "authoritative_state": True,
            "projection_is_derived": True,
        }


def project_task_actions(executor: Any) -> Any:
    actions = _ProjectTaskActions(executor)
    return {
        "tasks": guarded(actions.listing),
        "rebuild_projection": guarded(actions.rebuild_projection),
        "reconcile": guarded(actions.reconcile),
        "cancel": guarded(actions.cancel),
        "adjust_queue": guarded(actions.adjust_queue),
        "recover": guarded(actions.recover),
    }

