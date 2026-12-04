"""Ordinary project application service; independent of MCP and Codex.

Task transitions, reservations, event history and layout are the existing daily
project implementation. Host adapters supply engine ports at composition time.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from chem_compute_core.execution_mode import execution_mode_scope, normalize_execution_mode
from chem_compute_core.project_ports import ProjectEnginePort
from chem_compute_core.runtime_support import JsonDict, run_remote_process

from chem_compute_ops.project_authorization import (
    configured_authorization_context,
    project_authorization_scope,
    resolve_project_root,
)
from chem_compute_ops.project_task_store import (
    TaskIntegrations,
    _task_authority_key,
    _task_authority_store,
    hydrate_task,
    latest_task,
    project_task_call,
    read_task_authority_scope,
    read_task_record,
    task_integrations_scope,
)
from chem_compute_ops.project_task_store import (
    task_directory as task_directory_for_event,
)
from chem_compute_ops.task_record_storage import EVENT_SCHEMA, apply_record_changes


class ProjectApplication:
    """Execute daily actions against the authority used by existing MCP tasks.

    ``configuration`` contains only the already selected backend/profile and
    authorization context. ``engines`` are ordinary production adapters, never
    MCP clients. ``actions`` is an optional adapter seam for host composition.
    """

    def __init__(
        self,
        project_root: str | Path,
        *,
        configuration: Mapping[str, Any] | None = None,
        engines: Mapping[str, ProjectEnginePort] | None = None,
        actions: Mapping[str, Callable[[JsonDict], JsonDict]] | None = None,
        executor: Callable[..., JsonDict] = run_remote_process,
    ) -> None:
        self.project_root = resolve_project_root(str(Path(project_root).expanduser().resolve()))
        self.configuration = dict(configuration or {})
        self.configuration["project_root"] = str(self.project_root)
        self.engines = dict(engines or {})
        self.actions = dict(actions or {})
        self.executor = executor
        # Establish the exact existing path once; file revisions and HTTP
        # operation handles receive this same backend rather than another DB.
        self.authority_context = configured_authorization_context(self.configuration)
        self.durable_store = _task_authority_store(self.configuration)
        from chem_compute_ops.project_identity import bind_project_directory

        self.directory_identity = bind_project_directory(self.project_root, self.durable_store)

    def call(self, action: str, arguments: JsonDict | None = None) -> JsonDict:
        from chem_compute_ops.project_identity import assert_project_directory

        assert_project_directory(self.project_root, self.directory_identity)
        action = str(action).removeprefix("chem_compute_project_")
        supplied = dict(arguments or {})
        if supplied.get("project_root") and (
            Path(supplied["project_root"]).expanduser().resolve() != self.project_root
        ):
            return {"status": "blocked", "blockers": ["project_identity_mismatch"]}
        request = {**self.configuration, **supplied, "project_root": str(self.project_root)}
        if action in {"prepare", "check"} and request.get("input_file") and not request.get("input_path"):
            request["input_path"] = request["input_file"]
        mode = normalize_execution_mode(request.get("execution_mode"))
        if mode.value == "controlled" and action not in {"tasks", "history", "rebuild_projection"}:
            return {"status": "blocked", "blockers": ["native_project_workbench_requires_daily_mode"],
                    "execution_mode": mode.value, "execution_allowed": False,
                    "side_effects_executed": False}
        with (
            project_authorization_scope(str(self.project_root)),
            task_integrations_scope(TaskIntegrations(recover_geometry=self.recover_geometry)),
            execution_mode_scope(mode),
        ):
            if action == "history":
                request["view"] = "history"
                action = "tasks"
            if action in {"tasks", "reconcile", "cancel", "recover", "rebuild_projection"}:
                return self._enrich_listing(self._task_action(action, request)) if action == "tasks" else self._task_action(action, request)
            if action not in {"check", "prepare", "submit", "status", "logs", "collect", "analyze"}:
                return {"status": "blocked", "blockers": ["project_action_not_supported"]}
            tracked_action = "prepare" if action == "check" else "status" if action == "logs" else action
            if action == "status":
                request.setdefault("execute", True)
            if action == "check":
                request["check_only"] = True
            if action == "logs":
                request["include_logs"] = True
                request.setdefault("execute", True)

            def invoke(values: Any) -> Any:
                return self.execute_action(tracked_action, values)

            invoke.__name__ = "project_application_" + tracked_action
            return cast(JsonDict, project_task_call(invoke, action_name=tracked_action)(request))

    def execute_action(self, action: str, arguments: JsonDict) -> JsonDict:
        """Shared use case for hosts already inside the existing task wrapper.

        HTTP uses ``call``. The legacy MCP facade already owns the same
        project_task_call wrapper and delegates here without recording twice.
        """
        mode = normalize_execution_mode(arguments.get("execution_mode"))
        outcome = ({"status": "blocked", "blockers": ["native_project_workbench_requires_daily_mode"]}
                   if mode.value == "controlled" else self._engine_action(action, arguments))
        return {"contract_version": "chem.mcp.project-facade.v1", "action": action,
            "project_root": str(self.project_root), "task_id": arguments.get("task_id"),
            "engine": arguments.get("engine", ""), "backend": arguments.get("backend"),
            "source_mode": ("preview" if arguments.get("execute") is not True or arguments.get("dry_run") is True
                            else "real.local" if arguments.get("backend") == "local" else "real.remote"),
            "execution_mode": mode.value, "run_id": str(arguments.get("run_id") or "project." + uuid.uuid4().hex),
            "execution_allowed": not bool(outcome.get("blockers")),
            "execute_requested": arguments.get("execute") is True,
            "execution_performed": bool(outcome.get("prepare_executed") or outcome.get("submit_executed")
                or outcome.get("collect_executed") or outcome.get("output_parsed")),
            "can_promote_to_success": False, "scientific_warnings": outcome.get("warnings") or [],
            "observed_at": datetime.now(UTC).isoformat(), **outcome}

    def _enrich_listing(self, result: dict[str, Any]) -> Any:
        from chem_compute_ops.project_execution import (
            _signature,
            resource_configuration,
            source_inputs_current,
        )

        def enrich(record: Any) -> Any:
            if not isinstance(record, dict) or not record.get("task_id"):
                return record
            full = record if "context" in record else self.task(record["task_id"]) or record
            plan = full.get("preparation_plan") or {}
            hydrated = {**self.configuration, **full.get("context", {})}
            check = plan.get("check") or {}
            stale = bool(plan.get("check_id")) and (
                not source_inputs_current(self.project_root, plan.get("source_input_identity") or {})
                or plan.get("configuration_sha256") != _signature(resource_configuration(hydrated))
            )
            can_submit = bool(plan.get("check_id")) and check.get("can_submit") is True and not stale and not (
                full.get("job_ids") or full.get("submission_uncertain")
            )
            actions = ["status", "history", "check"]
            if full.get("job_ids"):
                actions.append("logs")
                if not full.get("scheduler_terminal_confirmed") and full.get("scheduler_identity"):
                    actions.append("cancel")
            if not full.get("job_ids") and not full.get("submission_uncertain"):
                actions.append("prepare")
            if can_submit:
                actions.append("submit")
            if full.get("submission_uncertain"):
                actions.append("reconcile")
            if full.get("scheduler_terminal_confirmed") or full.get("mlip_batch"):
                actions.extend(["collect", "recover"])
            if full.get("output_identity"):
                actions.append("analyze")
            context = full.get("context") or {}
            operations = full.get("operation_results") or {}
            observed = full.get("last_observation") or operations.get("status") or {}
            snapshot = observed.get("scheduler") or {}
            jobs = full.get("job_ids") or []
            first_job = str(jobs[0]) if jobs else None
            raw_job = snapshot.get("jobs", {}).get("lookup_by_job", {}).get(first_job) or {}
            resources = (observed.get("scheduler_resources") or {}).get(first_job) or {}
            scheduler_time = resources.get("time") or {}
            job_error = snapshot.get("jobs", {}).get("errors_by_job", {}).get(first_job)
            diagnostics = [
                {"source_id": source.get("source_id"), **(source.get("error") or {})}
                for source in snapshot.get("sources", [])
                if source.get("status") == "failed" and source.get("error")
            ]
            if job_error:
                diagnostics.append({"source_id": "job:" + str(first_job), **job_error})
            identity_verified = observed.get("scheduler_identity_verified") is True
            query_status = "not_observed" if not snapshot else (
                "failed" if not raw_job else "unverified" if job_error or not identity_verified else "available"
            )
            action_reasons = {
                "prepare": "本任务已绑定运行记录。如需重算请从“恢复 / 下一轮”创建独立运行。",
                "submit": "需要对已保存输入完成有效检查。且本任务尚未提交。",
                "reconcile": "当前没有待核对的提交。",
                "collect": "需先查询并核实本次作业已经结束。",
                "analyze": "需先回收可解析的输出文件。",
                "recover": "需先核实本次运行已结束再创建下一轮。",
                "cancel": "尚未核实作业归属。请先查询状态。已结束作业不需要取消。",
                "logs": "本任务尚未登记作业号。",
            }
            if stale:
                action_reasons["submit"] = "输入或资源配置已变化。请重新检查。"
            elif full.get("job_ids"):
                action_reasons["submit"] = "本任务已经提交。不能重复提交。"
            if full.get("submission_uncertain"):
                action_reasons["submit"] = "原提交结果尚未确认。请先核对提交。"
            identity_failure = (job_error or {}).get("failure_class")
            if raw_job and identity_failure in {
                "scheduler_submission_identity_not_bound", "scheduler_job_identity_mismatch"
            }:
                reason = (
                    "已读到调度器状态。但这条历史记录缺少可核验的作业归属。需核对历史登记后再操作。"
                    if identity_failure == "scheduler_submission_identity_not_bound"
                    else "读到的作业信息与本次计算登记不一致。需核对项目目录和提交记录后再操作。"
                )
                for action in ("cancel", "collect", "recover"):
                    if action in actions:
                        actions.remove(action)
                    action_reasons[action] = reason
            scheduler = {"cluster": context.get("target"), "job_id": first_job,
                "state": raw_job.get("JobState") or observed.get("status") or "Not provided",
                "reason": raw_job.get("Reason") or "Not provided", "source": raw_job.get("detail_source") or "scontrol/sacct",
                "observed_at": observed.get("observed_at"), "partition": raw_job.get("Partition") or "Not provided",
                "nodes": raw_job.get("NodeList") or "Not provided", "requested": resources.get("requested") or context.get("resources"),
                "allocated": resources.get("allocated") or "Not provided", "observed_usage": resources.get("observed_usage") or "Not provided",
                "submit_time": scheduler_time.get("submit_utc"), "start_time": scheduler_time.get("start_utc"),
                "end_time": scheduler_time.get("end_utc"), "elapsed": scheduler_time.get("elapsed"),
                "time_limit": scheduler_time.get("time_limit"), "exit_code": raw_job.get("ExitCode") or "Not provided",
                "error": job_error, "query_status": query_status,
                "identity_verified": identity_verified, "diagnostics": diagnostics,
            }
            logs = observed.get("logs")
            if isinstance(logs, list):
                log_states = {"missing": "文件不存在", "unsafe": "路径不可读取",
                              "changed": "读取期间文件发生变化", "unavailable": "读取失败"}
                files = [entry for entry in logs if isinstance(entry, dict)]
                logs = {
                    "text": "\n\n".join(
                        f"[{entry.get('name', '日志')}]\n" + (
                            str(entry.get("text") or "日志当前为空") if entry.get("status") == "observed"
                            else log_states.get(str(entry.get("status") or ""), "尚未读取")
                        ) for entry in files
                    ),
                    "source": "remote_file_tail", "observed_at": observed.get("observed_at"),
                    "truncated": any(entry.get("truncated") for entry in files), "files": files,
                }
            title = context.get("display_name") or full.get("task_id")
            state = "analyzed" if full.get("action") == "analyze" and full.get("parser_contract") else (
                full.get("lifecycle_stage") or full.get("status") or "planned")
            card = dict(record.get("task_card") or {})
            if stale:
                card.update(next_action="prepare", submission_state="check_stale")
            elif not can_submit and state == "prepared":
                card.update(next_action="configure", submission_state="configuration_required")
            check_status = "stale" if stale else ("blocked" if check.get("blockers") else (
                "ready" if can_submit else "configuration_required" if plan.get("check_id") else "not_checked"))
            return {**record, "title": title, "display_name": title, "engine": context.get("engine"),
                "backend": context.get("backend"), "task_phase": state, "stage": state,
                "check_status": check_status, "configuration_blockers": check.get("configuration_blockers") or [],
                "scheduler_resources": full.get("scheduler_resources") or {},
                "scheduler": scheduler, "progress": observed.get("progress"), "logs": logs,
                "job_id": first_job, "phase": state,
                "input_files": full.get("input_identity") or {},
                "parse_status": "parsed" if full.get("parser_contract") and full.get("output_identity") else "not_parsed",
                "artifacts": (operations.get("collect") or {}).get("artifacts") or [],
                "task_card": card, "can_submit": can_submit, "check_stale": stale,
                "submission_uncertain": bool(full.get("submission_uncertain")), "available_actions": actions,
                "action_reasons": {action: reason for action, reason in action_reasons.items()
                                   if action not in actions},
                "input_state": "待检查" if stale or not plan.get("check_id") else "已检查"}

        if isinstance(result.get("tasks"), list):
            result["tasks"] = [enrich(item) for item in result["tasks"]]
        if isinstance(result.get("task"), dict):
            result["task"] = enrich(result["task"])
        return result

    def _engine_action(self, action: str, arguments: JsonDict) -> JsonDict:
        if action in self.actions:
            return self.actions[action](arguments)
        engine_id = str(arguments.get("engine") or "").lower()
        if engine_id == "gromacs":
            engine_id = "md"
        port = self.engines.get(engine_id)
        if port is None:
            return {
                "status": "blocked",
                "blockers": ["project_engine_adapter_not_configured"],
                "engine": engine_id,
                "execution_allowed": False,
            }
        return port.call(action, arguments)

    def _task_action(self, action: str, arguments: JsonDict) -> JsonDict:
        from chem_compute_ops.project_task_actions import project_task_actions

        handler = project_task_actions(self.executor).get(action)
        if handler is None:
            return {"status": "blocked", "blockers": ["project_action_not_supported"]}
        return cast(JsonDict, handler(arguments))

    def recover_geometry(self, arguments: dict[str, Any], source: Any, record: Any, executor: Any=None) -> Any:
        """Recover through the same native engine port used for preparation."""
        from chem_compute_ops.project_identity import assert_project_directory

        if normalize_execution_mode(arguments.get("execution_mode")).value == "controlled":
            return {"status": "blocked", "blockers": ["native_project_workbench_requires_daily_mode"],
                    "execution_allowed": False, "side_effects_executed": False}
        assert_project_directory(self.project_root, self.directory_identity)
        engine = self.engines.get(str(source.get("engine") or ""))
        recover = getattr(engine, "recover_geometry", None)
        if not callable(recover):
            return {"status": "blocked", "blockers": ["native_final_geometry_recovery_not_supported_for_engine"]}
        return recover(arguments, source, record)

    def task(self, task_id: str) -> JsonDict | None:
        with project_authorization_scope(str(self.project_root), read_only=True):
            return latest_task({**self.configuration, "task_id": task_id})

    def hydrate(self, arguments: JsonDict) -> tuple[JsonDict, JsonDict | None]:
        with project_authorization_scope(str(self.project_root), read_only=True):
            return hydrate_task({**self.configuration, **arguments})

    def is_protected(self, relative_path: str) -> bool:
        """Protect sealed input bundles through every file mutation entry point."""
        return self.protection_snapshot()(relative_path)

    def protection_snapshot(self) -> Callable[[str], bool]:
        """Read sealed inputs once for one file listing, without caching writes.

        All rows of a Contents response share this snapshot.  Mutation checks
        continue through ``is_protected`` and therefore read fresh authority.
        """
        protected: set[tuple[Path, bool]] = set()
        unresolved_events: list[dict[str, str]] = []

        def recover_legacy_event(values: Any, event_id: Any) -> Any:
            """Import an archived event on first read, keeping browsing usable.

            Older installations may have compact authority rows whose source
            event was left in the external evidence tree.  Resolve that file
            by its immutable event id/hash and use the existing idempotent
            migration path; an unrelated missing event must not hide the
            entire project directory.
            """
            from chem_compute_ops.task_record_migration import import_task_events

            evidence_root = Path(self.authority_context["evidence_root"])
            if not evidence_root.is_dir():
                return None
            try:
                task_directory, _project = task_directory_for_event(values)
            except (OSError, ValueError):
                return None
            if task_directory.is_symlink() or not task_directory.is_dir() or not task_directory.is_relative_to(evidence_root):
                return None
            candidates = sorted(task_directory.glob(f"*-{event_id}.json"))
            for candidate in candidates:
                try:
                    result = import_task_events(values, [candidate])
                    if result.get("events"):
                        return read_task_record(
                            f"chem-task://{_task_authority_key(values).entity_id.replace(':', '/')}/{event_id}",
                            values,
                        )
                except (OSError, ValueError, KeyError, json.JSONDecodeError):
                    continue
            return None

        def remember(value: Any) -> None:
            record = value.get("record", value)
            if not record.get("input_identity") and not record.get("job_ids"):
                return
            context = record.get("context") or {}
            plan = record.get("preparation_plan") or {}
            for raw in (context.get("local_bundle_dir"), context.get("workdir"),
                        plan.get("local_bundle_dir")):
                if not raw:
                    continue
                bundle = Path(raw).resolve()
                if not bundle.is_relative_to(self.project_root):
                    continue
                if bundle == self.project_root:
                    protected.update((bundle / name, False) for name in record.get("input_identity") or {})
                else:
                    protected.add((bundle, True))

        with project_authorization_scope(str(self.project_root), read_only=True):
            records = read_task_authority_scope(self.configuration, read_only=True)
            for entry in records:
                payload = entry["payload"]
                task_id = payload.get("task_id")
                if not task_id:
                    continue
                values = {**self.configuration, "task_id": task_id}
                key = _task_authority_key(values)
                history = self.durable_store.read_history(key)
                # Current authority carries a full record. History may carry
                # deltas. Replay them once, retaining every former input path
                # rather than resolving each event with another history query.
                remember(payload)
                reconstructed: JsonDict = {}
                for item in history:
                    event = item.payload
                    if event.get("version") == EVENT_SCHEMA:
                        previous_event_id = event.get("previous_event_id")
                        if not reconstructed and previous_event_id and previous_event_id != event.get("event_id"):
                            reference = "chem-task://" + key.entity_id.replace(":", "/") + "/" + previous_event_id
                            try:
                                reconstructed = read_task_record(reference, self.configuration)
                            except ValueError as exc:
                                if str(exc) != "task_record_missing":
                                    raise
                                recovered = recover_legacy_event(values, previous_event_id)
                                if recovered is not None:
                                    reconstructed = recovered
                                else:
                                    protected.add((self.project_root, True))
                                    unresolved_events.append({"task_id": str(task_id), "event_id": str(previous_event_id)})
                        reconstructed = apply_record_changes(reconstructed, event["changes"])
                    elif isinstance(event.get("record"), dict):
                        reconstructed = event["record"]
                    elif event.get("event_id"):
                        reference = "chem-task://" + key.entity_id.replace(":", "/") + "/" + event["event_id"]
                        try:
                            reconstructed = read_task_record(reference, self.configuration)
                        except ValueError as exc:
                            if str(exc) != "task_record_missing":
                                raise
                            recovered = recover_legacy_event(values, event["event_id"])
                            if recovered is not None:
                                reconstructed = recovered
                            else:
                                protected.add((self.project_root, True))
                                unresolved_events.append({"task_id": str(task_id), "event_id": str(event["event_id"])})
                    remember(reconstructed)
                if not isinstance(payload.get("record"), dict):
                    try:
                        current = latest_task(values)
                    except ValueError as exc:
                        if str(exc) != "task_record_missing":
                            raise
                        current = None
                        protected.add((self.project_root, True))
                        unresolved_events.append({"task_id": str(task_id), "event_id": str(payload.get("event_id") or "未记录")})
                    if current:
                        remember(current)

        def check(relative_path: str) -> bool:
            relative = Path(relative_path)
            if relative.is_absolute() or ".." in relative.parts:
                return True
            candidate = (self.project_root / relative).resolve()
            if not candidate.is_relative_to(self.project_root):
                return True
            return any(
                candidate == source or source.is_relative_to(candidate)
                or (subtree and candidate.is_relative_to(source))
                for source, subtree in protected
            )

        check.__dict__["protection_warnings"] = [
            {
                "code": "task_record_missing",
                "task_id": task_id,
                "event_id": event_id,
            }
            for task_id, event_id in sorted(
                { (item["task_id"], item["event_id"]) for item in unresolved_events }
            )
        ]
        return check
