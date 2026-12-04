"""Canonical project-local objectives, derived plans and continuation receipts.

The store is intentionally separate from execution authority. It keeps only the
complete user intent, interpreted scope and receipts for later continuation; task
facts and authorization remain in the external evidence root.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chem_compute_ops._file_lock import project_file_lock

_PLAN_ID_RE = re.compile(r"^research-plan\.[A-Za-z0-9_-]{8,64}$")
_OBJECTIVE_ID_RE = re.compile(r"^research-objective\.[a-f0-9]{32}$")
_REFERENCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
MAX_GOAL_BYTES = 65_536
MAX_SUMMARY_BYTES = 1_024
MAX_SCOPE_BYTES = 131_072
_OBJECTIVE_SCHEMA = "chem_compute.ops.research_objective.v1"
_MAX_PLAN_BYTES = 2_000_000
_MAX_LIST_LIMIT = 100
_RELATIVE_DIR = Path(".chem-compute") / "workbench" / "research-plans"
_STORE_SCHEMA_V1 = "chem_compute.ops.research_plan.v1"
_STORE_SCHEMA_V2 = "chem_compute.ops.research_plan.v2"
_STORAGE_DIGEST_FIELD = "plan_storage_sha256"
_LISTABLE_STATUSES = frozenset(
    {
        "blocked",
        "cancelled",
        "completed",
        "executing",
        "failed",
        "needs_information",
        "partial_failed",
        "planned",
        "review",
        "waiting",
        "unknown",
    }
)


class ResearchPlanStoreError(ValueError):
    """Raised when a project-local research plan cannot be safely read or written."""


class ResearchPlanStore:
    def __init__(self, project_root: str | Path) -> None:
        declared = Path(project_root).expanduser()
        if declared.is_symlink():
            raise ResearchPlanStoreError("project_root_invalid")
        root = declared.resolve()
        if not root.is_dir():
            raise ResearchPlanStoreError("project_root_invalid")
        self.project_root = root
        self.directory = root / _RELATIVE_DIR
        self._validate_location(self.directory)

    def capture_objective(
        self,
        user_goal_text: str,
        *,
        objective_ref: str | None = None,
        user_goal_summary: str | None = None,
        scope_manifest: Mapping[str, Any] | None = None,
        source: str = "user_research_question",
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """Save user words before deriving routes; repeated previews reuse the same goal."""
        _bounded_text(user_goal_text, MAX_GOAL_BYTES, "research_goal")
        _bounded_text(source, MAX_SUMMARY_BYTES, "research_goal_revision_source")
        with self._locked("research-plan.objectives", "store"):
            if objective_ref:
                current = self.read_objective(objective_ref)
                if current is None:
                    raise ResearchPlanStoreError("research_objective_missing")
                if current["user_goal_text"] != user_goal_text:
                    return self.update_objective(
                        objective_ref,
                        user_goal_text=user_goal_text,
                        source=source,
                        user_goal_summary=user_goal_summary,
                        scope_manifest=scope_manifest,
                        session_id=session_id,
                    )
            else:
                matches = [
                    o
                    for o in self.list_objectives()
                    if o["user_goal_text"] == user_goal_text
                    and o["objective_status"] != "superseded"
                ]
                if len(matches) > 1:
                    raise ResearchPlanStoreError("research_objective_selection_required")
                current = matches[0] if matches else None
            if current:
                if scope_manifest is not None or user_goal_summary is not None or session_id:
                    return self.update_objective(
                        current["objective_ref"],
                        scope_manifest=scope_manifest,
                        user_goal_summary=user_goal_summary,
                        session_id=session_id,
                    )
                return current
            reference = "research-objective." + uuid.uuid4().hex
            manifest = _scope_manifest(scope_manifest)
            summary = user_goal_summary if user_goal_summary is not None else user_goal_text[:240]
            _bounded_text(summary, MAX_SUMMARY_BYTES, "research_goal_summary")
            now = datetime.now(UTC).isoformat()
            payload = {
                "objective_ref": reference,
                "record_type": "research_objective",
                "project_root": str(self.project_root),
                "user_goal_text": user_goal_text,
                "user_goal_summary": summary,
                "goal_revision": 1,
                "goal_history": [
                    {
                        "revision": 1,
                        "user_goal_text": user_goal_text,
                        "summary": summary,
                        "source": source,
                        "recorded_at": now,
                    }
                ],
                "scope_manifest": manifest,
                "scope_history": [],
                "branch_states": _initial_branches(manifest),
                "active_plan_id": None,
                "plan_refs": [],
                "objective_status": "active",
                "created_at": now,
                "updated_at": now,
                "codex_thread_ids": [session_id] if session_id else [],
            }
            self._write(payload)
            return payload

    def read_objective(self, objective_ref: str) -> dict[str, Any] | None:
        if not isinstance(objective_ref, str) or not _OBJECTIVE_ID_RE.fullmatch(objective_ref):
            raise ResearchPlanStoreError("research_objective_ref_invalid")
        return self.read(objective_ref)

    def list_objectives(self) -> list[dict[str, Any]]:
        if not self.directory.exists():
            return []
        self._validate_location(self.directory)
        return [
            payload
            for path in sorted(self.directory.iterdir())
            if path.suffix == ".json"
            and _OBJECTIVE_ID_RE.fullmatch(path.stem)
            and (payload := self.read_objective(path.stem)) is not None
        ]

    def update_objective(
        self,
        objective_ref: str,
        *,
        user_goal_text: str | None = None,
        user_goal_summary: str | None = None,
        source: str | None = None,
        scope_manifest: Mapping[str, Any] | None = None,
        branch_updates: list[dict[str, Any]] | None = None,
        complete: bool = False,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        self.read_objective(objective_ref)  # Validate identity before taking the lock.
        with self._locked(objective_ref, "store"):
            payload = self.read_objective(objective_ref)
            if payload is None:
                raise ResearchPlanStoreError("research_objective_missing")
            if session_id and session_id not in payload.setdefault("codex_thread_ids", []):
                payload["codex_thread_ids"].append(session_id)
            if user_goal_summary is not None:
                _bounded_text(user_goal_summary, MAX_SUMMARY_BYTES, "research_goal_summary")
                payload["user_goal_summary"] = user_goal_summary
            if user_goal_text is not None and user_goal_text != payload["user_goal_text"]:
                _bounded_text(user_goal_text, MAX_GOAL_BYTES, "research_goal")
                _bounded_text(source, MAX_SUMMARY_BYTES, "research_goal_revision_source")
                payload["user_goal_text"] = user_goal_text
                payload["goal_revision"] += 1
                if user_goal_summary is None:
                    payload["user_goal_summary"] = user_goal_text[:240]
                payload["goal_history"].append(
                    {
                        "revision": payload["goal_revision"],
                        "user_goal_text": user_goal_text,
                        "summary": payload["user_goal_summary"],
                        "source": source,
                        "recorded_at": datetime.now(UTC).isoformat(),
                    }
                )
                # Revised user scope needs fresh interpretation, not old completion.
                payload["scope_manifest"]["uncovered_scope"] = [
                    "user_goal_revision_requires_scope_review"
                ]
            if scope_manifest is not None:
                manifest = _scope_manifest(scope_manifest)
                branches = _initial_branches(manifest)
                removed = set(payload["branch_states"]) - set(branches)
                # The pre-interpretation placeholder can be replaced before
                # any task is linked. Never discard actual historical evidence.
                if removed == {"scope.pending"} and not payload["branch_states"][
                    "scope.pending"
                ].get("task_evidence"):
                    payload["branch_states"].pop("scope.pending")
                    removed.clear()
                if removed:
                    raise ResearchPlanStoreError(
                        "research_scope_branch_removal_requires_explicit_deferral"
                    )
                if manifest != payload["scope_manifest"]:
                    payload["scope_history"].append(
                        {
                            "scope_manifest": payload["scope_manifest"],
                            "goal_revision": payload["goal_revision"],
                            "source": "agent_interpretation",
                            "recorded_at": datetime.now(UTC).isoformat(),
                        }
                    )
                payload["scope_manifest"] = manifest
                for ref, state in branches.items():
                    if ref in payload["branch_states"]:
                        if (
                            state["research_question_ref"]
                            != payload["branch_states"][ref]["research_question_ref"]
                        ):
                            raise ResearchPlanStoreError("research_question_ref_conflict")
                    else:
                        payload["branch_states"][ref] = state
            for update in branch_updates or []:
                update_ref = update.get("branch_ref")
                state = payload["branch_states"].get(update_ref)
                if (
                    state is None
                    or update.get("research_question_ref") != state["research_question_ref"]
                ):
                    raise ResearchPlanStoreError("research_branch_reference_mismatch")
                status = update.get("status")
                if status not in {"pending", "in_progress", "blocked", "answered", "deferred"}:
                    raise ResearchPlanStoreError("research_branch_status_invalid")
                if status == "answered" and (
                    not update.get("evidence_refs")
                    or not update.get("conclusion")
                    or update.get("remaining_gaps")
                ):
                    raise ResearchPlanStoreError("research_branch_answer_requires_evidence")
                if status == "deferred" and (
                    update.get("source") != "user" or not update.get("reason")
                ):
                    raise ResearchPlanStoreError("research_branch_deferral_requires_user_reason")
                state.setdefault("history", []).append(
                    {
                        "status": state["status"],
                        "update": update,
                        "recorded_at": datetime.now(UTC).isoformat(),
                    }
                )
                state.update(
                    {
                        key: update[key]
                        for key in (
                            "status",
                            "evidence_refs",
                            "remaining_gaps",
                            "conclusion",
                            "source",
                            "reason",
                        )
                        if key in update
                    }
                )
            can_complete = _objective_can_complete(payload)
            if complete and not can_complete:
                raise ResearchPlanStoreError("research_objective_unanswered_scope")
            payload["objective_status"] = (
                "completed"
                if complete or (payload["objective_status"] == "completed" and can_complete)
                else "active"
            )
            payload["updated_at"] = datetime.now(UTC).isoformat()
            self._write(payload)
            return payload

    def bind_plan(self, objective_ref: str, plan_id: str) -> None:
        plan = self.read(plan_id)
        if plan is None or plan.get("objective_ref") != objective_ref:
            raise ResearchPlanStoreError("research_plan_objective_mismatch")
        with self._locked(objective_ref, "store"):
            objective = self.read_objective(objective_ref)
            if objective is None:
                raise ResearchPlanStoreError("research_objective_missing")
            if plan_id not in objective["plan_refs"]:
                objective["plan_refs"].append(plan_id)
            objective["active_plan_id"] = plan_id
            self._write(objective)

    def record_task_result(self, record: Mapping[str, Any], record_ref: str) -> None:
        """Attach execution facts; only explicit evidence review can answer a branch."""
        reference = record.get("objective_ref")
        if not reference:
            return
        with self._locked(reference, "store"):
            objective = self.read_objective(reference)
            state = (objective or {}).get("branch_states", {}).get(record.get("branch_ref"))
            if objective is None or state is None or state["research_question_ref"] != record.get(
                "research_question_ref"
            ):
                raise ResearchPlanStoreError("research_branch_reference_mismatch")
            state.setdefault("task_evidence", {})[record["task_id"]] = {
                "record_ref": record_ref,
                "event_id": record.get("event_id"),
                "research_question_ref": record["research_question_ref"],
                **{
                    key: record.get(key)
                    for key in (
                        "action",
                        "status",
                        "lifecycle_stage",
                        "job_ids",
                        "analysis_id",
                        "scheduler_terminal_confirmed",
                        "submission_uncertain",
                        "assessment",
                        "blockers",
                        "output_identity",
                    )
                },
            }
            if state["status"] == "pending":
                state["status"] = "in_progress"
            self._write(objective)

    def write(self, plan: Mapping[str, Any]) -> Path:
        plan_id = _plan_id(plan)
        with self._locked(plan_id, "store"):
            existing = self.read(plan_id)
            payload = dict(plan)
            digest = _content_digest(payload)
            if existing:
                stored_digest = existing.get("plan_content_sha256")
                matches = (
                    digest == stored_digest
                    if stored_digest
                    else _logical_plan(_redact_plan(payload)) == _logical_plan(existing)
                )
                if not matches:
                    raise ResearchPlanStoreError("research_plan_content_conflict")
                if "latest_receipt" in existing:
                    # A later preview must not replace active execution arguments.
                    return self.path(plan_id)
            payload["plan_content_sha256"] = digest
            redacted = _redact_plan(payload)
            # Only step arguments are dispatched during continuation. Redacting
            # unused planning hints must not block a resolvable project operation.
            payload["execution_context_redacted"] = redacted.get("steps") != payload.get("steps")
            payload["redacted_step_ids"] = [
                original["step_id"]
                for original, safe in zip(
                    payload.get("steps") or [], redacted.get("steps") or [], strict=True
                )
                if original != safe
            ]
            return self._write(payload)

    @contextmanager
    def execution_lock(self, plan_id: str) -> Iterator[None]:
        """Serialize one plan's active-session calls across processes."""
        with self._locked(plan_id, "execution"):
            yield

    @contextmanager
    def _locked(self, plan_id: str, operation: str) -> Iterator[None]:
        destination = self.path(plan_id)
        self._ensure_directory()
        with project_file_lock(destination.with_name(f"{plan_id}.{operation}")):
            self._validate_location(destination)
            yield

    def _ensure_directory(self) -> None:
        for directory in reversed([self.directory, *self.directory.parents]):
            if directory == self.project_root or self.project_root not in directory.parents:
                continue
            self._validate_location(directory)
            directory.mkdir(exist_ok=True, mode=0o700)
            self._validate_location(directory)

    def _write(self, plan: Mapping[str, Any]) -> Path:
        objective = plan.get("record_type") == "research_objective"
        plan_id = str(plan.get("objective_ref")) if objective else _plan_id(plan)
        payload = dict(plan) if objective else _redact_plan(dict(plan))
        payload["store_schema"] = _OBJECTIVE_SCHEMA if objective else _STORE_SCHEMA_V2
        if not objective:
            payload["plan_id"] = plan_id
        payload[_STORAGE_DIGEST_FIELD] = _storage_digest(payload)
        data = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        if len(data) > _MAX_PLAN_BYTES:
            raise ResearchPlanStoreError("research_plan_too_large")
        self._ensure_directory()
        self._validate_location(self.directory)
        destination = self.path(plan_id)
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.directory, prefix=".plan.", suffix=".tmp", delete=False
            ) as handle:
                temporary = handle.name
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, destination)
            temporary = None
        except OSError as exc:
            raise ResearchPlanStoreError("research_plan_write_failed") from exc
        finally:
            if temporary:
                with suppress(FileNotFoundError):
                    os.unlink(temporary)
        return destination

    def read(self, plan_id: str) -> dict[str, Any] | None:
        path = self.path(plan_id)
        if not path.exists():
            return None
        if path.is_symlink() or not path.is_file():
            raise ResearchPlanStoreError("research_plan_not_regular")
        try:
            if path.stat().st_size > _MAX_PLAN_BYTES:
                raise ResearchPlanStoreError("research_plan_too_large")
            payload = json.loads(path.read_text(encoding="utf-8"))
        except ResearchPlanStoreError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ResearchPlanStoreError("research_plan_invalid") from exc
        objective = bool(_OBJECTIVE_ID_RE.fullmatch(plan_id))
        if (
            not isinstance(payload, dict)
            or payload.get("objective_ref" if objective else "plan_id") != plan_id
        ):
            raise ResearchPlanStoreError("research_plan_identity_mismatch")
        schema = payload.get("store_schema")
        if schema not in (
            {_OBJECTIVE_SCHEMA} if objective else {None, _STORE_SCHEMA_V1, _STORE_SCHEMA_V2}
        ):
            raise ResearchPlanStoreError("research_plan_schema_unsupported")
        if schema in {_STORE_SCHEMA_V2, _OBJECTIVE_SCHEMA}:
            digest = payload.get(_STORAGE_DIGEST_FIELD)
            if (
                not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or digest != _storage_digest(payload)
            ):
                raise ResearchPlanStoreError("research_plan_integrity_mismatch")
        receipt = payload.get("latest_receipt")
        if receipt is not None and (
            not isinstance(receipt, dict) or receipt.get("plan_id") != plan_id
        ):
            raise ResearchPlanStoreError("research_receipt_identity_mismatch")
        if not objective:
            payload.update(research_binding(payload))
        return payload

    def list_summaries(
        self, *, status: str | None = None, limit: int = 50, objective_ref: str | None = None
    ) -> dict[str, Any]:
        """List safe summaries without exposing step arguments or project paths.

        Individual records are read through :meth:`read`, so a corrupt or
        replaced file cannot make discovery fail closed for every other plan.
        Atomic replacement makes each successfully read record self-consistent;
        the result is explicitly a snapshot and must not be treated as an
        execution lock or scheduler observation.
        """
        if status is not None and status not in _LISTABLE_STATUSES:
            raise ResearchPlanStoreError("research_plan_status_invalid")
        if objective_ref is not None and self.read_objective(objective_ref) is None:
            raise ResearchPlanStoreError("research_objective_missing")
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= _MAX_LIST_LIMIT
        ):
            raise ResearchPlanStoreError("research_plan_limit_invalid")
        if not self.directory.exists():
            return {
                "plans": [],
                "total": 0,
                "has_more": False,
                "skipped_records": 0,
                "skipped_reasons": {},
            }
        self._validate_location(self.directory)
        try:
            entries = list(self.directory.iterdir())
        except OSError as exc:
            raise ResearchPlanStoreError("research_plan_list_failed") from exc

        summaries: list[tuple[int, dict[str, Any]]] = []
        skipped_reasons: dict[str, int] = {}
        for entry in entries:
            if entry.suffix != ".json" or not _PLAN_ID_RE.fullmatch(entry.stem):
                continue
            try:
                payload = self.read(entry.stem)
                if payload is None:
                    continue
                if objective_ref is not None and payload.get("objective_ref") != objective_ref:
                    continue
                stat = entry.stat()
                summary = _plan_summary(payload, stat.st_mtime)
            except (OSError, ResearchPlanStoreError, TypeError, ValueError):
                reason = "research_plan_unreadable"
                try:
                    # Preserve only a fixed diagnostic class; never return
                    # paths, parser details, or arbitrary exception text.
                    self.read(entry.stem)
                except ResearchPlanStoreError as exc:
                    reason = str(exc)
                except (OSError, TypeError, ValueError):
                    pass
                skipped_reasons[reason] = skipped_reasons.get(reason, 0) + 1
                continue
            if status is None or summary["status"] == status:
                summaries.append((stat.st_mtime_ns, summary))

        summaries.sort(key=lambda item: (-item[0], item[1]["plan_id"]))
        plans = [summary for _, summary in summaries[:limit]]
        return {
            "plans": plans,
            "total": len(summaries),
            "has_more": len(summaries) > limit,
            "skipped_records": sum(skipped_reasons.values()),
            "skipped_reasons": dict(sorted(skipped_reasons.items())),
        }

    def write_receipt(self, plan_id: str, receipt: Mapping[str, Any]) -> Path:
        if receipt.get("plan_id") != plan_id:
            raise ResearchPlanStoreError("research_receipt_identity_mismatch")
        with self._locked(plan_id, "store"):
            plan = self.read(plan_id)
            if plan is None:
                raise ResearchPlanStoreError("research_plan_missing")
            plan["latest_receipt"] = _redact_receipt(dict(receipt))
            return self._write(plan)

    def path(self, plan_id: str) -> Path:
        if not isinstance(plan_id, str) or not (
            _PLAN_ID_RE.fullmatch(plan_id) or _OBJECTIVE_ID_RE.fullmatch(plan_id)
        ):
            raise ResearchPlanStoreError("research_plan_id_invalid")
        destination = self.directory / f"{plan_id}.json"
        self._validate_location(destination)
        return destination

    def _validate_location(self, path: Path) -> None:
        if path.is_symlink():
            raise ResearchPlanStoreError("research_plan_path_symlink")
        if self.project_root not in path.parents and path != self.project_root:
            raise ResearchPlanStoreError("research_plan_path_outside_project")
        for parent in path.parents:
            if parent == self.project_root:
                break
            if parent.is_symlink():
                raise ResearchPlanStoreError("research_plan_parent_symlink")
            if parent.exists() and not parent.is_dir():
                raise ResearchPlanStoreError("research_plan_parent_not_directory")


def _plan_id(plan: Mapping[str, Any]) -> str:
    value = plan.get("plan_id")
    if not isinstance(value, str) or not _PLAN_ID_RE.fullmatch(value):
        raise ResearchPlanStoreError("research_plan_id_invalid")
    return value


def _logical_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    ignored = {
        "latest_receipt",
        "store_schema",
        "plan_content_sha256",
        _STORAGE_DIGEST_FIELD,
        "execution_context_redacted",
        "redacted_step_ids",
        "objective_binding",
    }
    # Copy nested values; callers' execution arguments must remain untouched.
    logical: dict[str, Any] = json.loads(
        json.dumps({key: value for key, value in plan.items() if key not in ignored})
    )
    for step in logical.get("steps") or []:
        step.get("arguments", {}).pop("execute", None)
    return logical


def _content_digest(plan: Mapping[str, Any]) -> str:
    canonical = json.dumps(
        _logical_plan(plan), sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _storage_digest(payload: Mapping[str, Any]) -> str:
    """Hash the complete redacted payload, excluding its own digest field."""
    canonical_payload = {
        key: value for key, value in payload.items() if key != _STORAGE_DIGEST_FIELD
    }
    canonical = json.dumps(
        canonical_payload, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _redact_plan(payload: dict[str, Any]) -> dict[str, Any]:
    payload = _redact_mapping(payload)
    # The plan remains useful for continuation, but secrets and full remote
    # locations are never persisted in the derived project-local view.
    for step in payload.get("steps") or []:
        if isinstance(step, dict):
            arguments = step.get("arguments")
            if isinstance(arguments, dict):
                for key in list(arguments):
                    lowered = key.lower()
                    if lowered != "resume_token" and any(
                        token in lowered
                        for token in ("secret", "token", "password", "credential", "ticket")
                    ):
                        arguments.pop(key, None)
                    elif lowered in {"remote_root", "remote_workdir", "remote_path"}:
                        arguments[key] = "[redacted]"
    return payload


def _redact_receipt(payload: dict[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = _redact_mapping(payload)
    return redacted


def _redact_mapping(value: Any) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if lowered in {"resume_token", "continuation_token", "plan_id"}:
                result[str(key)] = _redact_mapping(item)
                continue
            if lowered in {"remote_root", "remote_workdir", "remote_path"}:
                result[str(key)] = "[redacted]"
                continue
            if any(
                token in lowered
                for token in ("secret", "token", "password", "credential", "ticket")
            ):
                continue
            result[str(key)] = _redact_mapping(item)
        return result
    if isinstance(value, list):
        return [_redact_mapping(item) for item in value]
    return value


__all__ = ["ResearchPlanStore", "ResearchPlanStoreError"]


def _plan_summary(payload: Mapping[str, Any], updated_at: float) -> dict[str, Any]:
    receipt = payload.get("latest_receipt")
    receipt = receipt if isinstance(receipt, Mapping) else {}
    planning_status = str(payload.get("planning_status") or "unknown")
    raw_status = str(receipt.get("status") or "")
    status = (
        raw_status
        if raw_status in _LISTABLE_STATUSES
        else {
            "ready": "planned",
            "needs_information": "needs_information",
            "blocked": "blocked",
        }.get(planning_status, "unknown")
    )
    resume_token = receipt.get("resume_token") if status == "waiting" else None
    return {
        "plan_id": str(payload["plan_id"]),
        **research_binding(payload),
        "status": status,
        "planning_status": planning_status,
        "research_task_kind": str(payload.get("research_task_kind") or "ambiguous"),
        "research_task_kinds": [
            str(item) for item in payload.get("research_task_kinds") or [] if isinstance(item, str)
        ],
        "step_count": len(payload.get("steps") or []),
        "blocker_count": len(payload.get("blockers") or []),
        "information_request_count": len(payload.get("needs_information") or []),
        "current_stage": receipt.get("current_stage"),
        "waiting_stages": [
            str(item) for item in receipt.get("waiting_stages") or [] if isinstance(item, str)
        ],
        "needs_continuation": bool(receipt.get("needs_continuation")),
        "needs_user_intervention": bool(receipt.get("needs_user_intervention")),
        "qualification_ceiling": str(
            receipt.get("qualification_ceiling")
            or payload.get("qualification_ceiling")
            or "not_qualified"
        ),
        "resume_token": resume_token if isinstance(resume_token, str) else None,
        "updated_at": datetime.fromtimestamp(updated_at, UTC).isoformat(),
    }


def _bounded_text(value: object, limit: int, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ResearchPlanStoreError(name + "_invalid")
    if len(value.encode("utf-8")) > limit:
        raise ResearchPlanStoreError(name + "_too_large")


def _scope_manifest(value: Mapping[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {
            "branches": [
                {
                    "branch_ref": "scope.pending",
                    "research_question_ref": "question.pending",
                    "question": "完整用户目标尚待 agent 解释; 当前任务仅提供局部执行证据",
                    "required": True,
                }
            ],
            "uncovered_scope": ["agent_scope_not_interpreted"],
        }
    if not isinstance(value, Mapping):
        raise ResearchPlanStoreError("research_scope_invalid")
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if len(encoded.encode("utf-8")) > MAX_SCOPE_BYTES:
        raise ResearchPlanStoreError("research_scope_too_large")
    result: dict[str, Any] = json.loads(encoded)
    branches = result.get("branches")
    if not isinstance(branches, list):
        raise ResearchPlanStoreError("research_scope_branches_required")
    seen = set()
    for branch in branches:
        if not isinstance(branch, dict):
            raise ResearchPlanStoreError("research_scope_branch_invalid")
        for key in ("branch_ref", "research_question_ref"):
            if not isinstance(branch.get(key), str) or not _REFERENCE_RE.fullmatch(branch[key]):
                raise ResearchPlanStoreError("research_scope_reference_invalid")
        if branch["branch_ref"] in seen:
            raise ResearchPlanStoreError("research_scope_duplicate_branch")
        seen.add(branch["branch_ref"])
        _bounded_text(branch.get("question"), MAX_GOAL_BYTES, "research_branch_question")
    for key in ("uncovered_scope", "blocking_unknowns"):
        if key in result and not isinstance(result[key], list):
            raise ResearchPlanStoreError("research_scope_gaps_invalid")
    return result


def _initial_branches(manifest: Mapping[str, Any]) -> dict[str, Any]:
    return {
        b["branch_ref"]: {
            "status": "pending",
            "research_question_ref": b["research_question_ref"],
            "evidence_refs": [],
            "remaining_gaps": [],
        }
        for b in manifest["branches"]
    }


def _objective_can_complete(objective: Mapping[str, Any]) -> bool:
    manifest = objective["scope_manifest"]
    return (
        bool(manifest["branches"])
        and not (manifest.get("uncovered_scope") or manifest.get("blocking_unknowns"))
        and all(
            (
                state["status"] == "answered"
                and bool(state.get("evidence_refs"))
                and bool(state.get("conclusion"))
                and not state.get("remaining_gaps")
            )
            or (
                state["status"] == "deferred"
                and state.get("source") == "user"
                and bool(state.get("reason"))
            )
            for branch in manifest["branches"]
            if branch.get("required", True)
            for state in [objective["branch_states"][branch["branch_ref"]]]
        )
    )


def research_binding(record: Mapping[str, Any]) -> dict[str, Any]:
    refs = {
        key: record[key]
        for key in ("objective_ref", "research_question_ref", "branch_ref")
        if record.get(key)
    }
    return {**refs, "objective_binding": "bound" if refs.get("objective_ref") else "legacy_unbound"}


def objective_card(objective: Mapping[str, Any]) -> dict[str, Any]:
    states = objective["branch_states"]
    answered = sum(s["status"] == "answered" for s in states.values())
    return {
        "objective_ref": objective["objective_ref"],
        "user_goal_summary": objective["user_goal_summary"],
        "goal_revision": objective["goal_revision"],
        "plan_id": objective["active_plan_id"],
        "objective_status": objective["objective_status"],
        "branch_counts": {
            "total": len(states),
            "answered": answered,
            "unanswered": len(states) - answered,
            "unexpanded": len(states),
        },
        "details": {
            "tool": "chem_compute_research_list_plans",
            "project_root": str(objective.get("project_root", "")),
            "objective_ref": objective["objective_ref"],
        },
        "next_action": "observe_existing_jobs; 读取完整目标、分支和证据缺口后继续, 先 reconcile 不确定提交。",
    }
