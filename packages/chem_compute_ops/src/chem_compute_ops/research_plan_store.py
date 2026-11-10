"""Safe project-local storage for derived research plans and continuation receipts.

The store is intentionally separate from execution authority. It keeps only the
plan and compact receipt needed for a later active-session continuation; task
facts and authorization remain in the external evidence root.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chem_compute_ops._file_lock import project_file_lock

_PLAN_ID_RE = re.compile(r"^research-plan\.[A-Za-z0-9_-]{8,64}$")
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
        plan_id = _plan_id(plan)
        payload = _redact_plan(dict(plan))
        payload["store_schema"] = _STORE_SCHEMA_V2
        payload[_STORAGE_DIGEST_FIELD] = _storage_digest(payload)
        payload["plan_id"] = plan_id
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
        if not isinstance(payload, dict) or payload.get("plan_id") != plan_id:
            raise ResearchPlanStoreError("research_plan_identity_mismatch")
        schema = payload.get("store_schema")
        if schema not in {None, _STORE_SCHEMA_V1, _STORE_SCHEMA_V2}:
            raise ResearchPlanStoreError("research_plan_schema_unsupported")
        if schema == _STORE_SCHEMA_V2:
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
        return payload

    def list_summaries(self, *, status: str | None = None, limit: int = 50) -> dict[str, Any]:
        """List safe summaries without exposing step arguments or project paths.

        Individual records are read through :meth:`read`, so a corrupt or
        replaced file cannot make discovery fail closed for every other plan.
        Atomic replacement makes each successfully read record self-consistent;
        the result is explicitly a snapshot and must not be treated as an
        execution lock or scheduler observation.
        """
        if status is not None and status not in _LISTABLE_STATUSES:
            raise ResearchPlanStoreError("research_plan_status_invalid")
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
        if not isinstance(plan_id, str) or not _PLAN_ID_RE.fullmatch(plan_id):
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
