"""Project locations in the existing task authority, discoverable by a local hub.

Catalog rows contain no task copies, connection strings or credentials. SQLite
discovery only opens the configured evidence base's existing authority paths;
PostgreSQL reads the same scopes across client connections. Discovery is read
only and does not establish or replace directory identity bindings.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)

from chem_compute_ops.project_identity import (
    bind_project_directory,
    directory_identity,
    directory_identity_matches,
)

CATALOG_SCOPE = "workbench_project_catalog"
CATALOG_SCHEMA = "chem_compute.workbench.project_catalog.v1"
_IDENTITY_SCOPE = "project_directory_identity"
_TASK_SCOPE = "daily_task"
_PAGE_SIZE = 500
_MAX_RECORDS = 100000


def register_project(
    store: DurableStateStorePort,
    root: Path,
    evidence_root: Path,
    *,
    name: str | None = None,
    source: str = "explicit",
    observed_at: datetime | None = None,
) -> dict[str, Any]:
    """Append location metadata to the same authority after a successful action.

    Concurrent clients merge by CAS. Directory mtime is deliberately excluded:
    creating files changes mtime without changing the project's identity.
    """
    root = _absolute_path(root)
    evidence = _absolute_path(evidence_root)
    if _path_error(root) is not None:
        raise ValueError("catalog_project_directory_unavailable")
    if _path_error(evidence) is not None or evidence == root or evidence.is_relative_to(root):
        raise ValueError("catalog_evidence_directory_invalid")
    if name is not None and (not isinstance(name, str) or not name.strip() or len(name) > 256):
        raise ValueError("catalog_project_name_invalid")
    if (
        not isinstance(source, str)
        or not source
        or len(source) > 80
        or any(char in source for char in "\r\n\0")
    ):
        raise ValueError("catalog_source_invalid")
    identity = bind_project_directory(root, store)
    digest = _root_digest(root)
    key = DurableStateKey(scope=CATALOG_SCOPE, entity_id=digest)
    now = observed_at or datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("catalog_observed_at_must_be_aware")
    now = now.astimezone(UTC)
    for _ in range(12):
        current = store.read(key)
        previous = current.payload if current else {}
        if current is not None and previous and (
            previous.get("root") != str(root)
            or not directory_identity_matches(
                identity, previous.get("directory_identity"), current.recorded_at
            )
        ):
            raise ValueError("catalog_project_directory_identity_changed")
        last_seen = max(now.isoformat(), str(previous.get("last_seen_at") or ""))
        payload = {
            **previous,
            "id": "project." + digest[:24],
            "project_id": "project." + digest[:24],
            "root": str(root),
            "project_root": str(root),
            "name": name.strip() if name is not None else previous.get("name") or root.name,
            "evidence_root": str(evidence)
            if now.isoformat() >= str(previous.get("last_seen_at") or "")
            else previous["evidence_root"],
            "directory_identity": identity,
            "first_seen_at": previous.get("first_seen_at") or now.isoformat(),
            "last_seen_at": last_seen,
            "source": source,
            "sources": sorted(set(previous.get("sources", [])) | {source}),
            "evidence_roots": sorted(set(previous.get("evidence_roots", [])) | {str(evidence)}),
        }
        receipt = store.compare_and_set(
            DurableStateWriteRequest(
                key=key,
                schema_ref=CATALOG_SCHEMA,
                expected_revision=current.revision if current else 0,
                payload=payload,
                recorded_at=now,
            )
        )
        if receipt.status != DurableStateWriteStatus.CONFLICT:
            return _public_row(payload, source="catalog", fallback_evidence=evidence)
    raise ValueError("catalog_project_record_conflict")


def discover_projects(
    evidence_root: Path,
    *,
    store: DurableStateStorePort | None = None,
    dsn: str | None = None,
    schema: str | None = None,
    max_projects: int = 10000,
    errors: list[dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Read current locations and compatible legacy project references.

    ``errors`` receives non-secret authority/scan errors while preserving other
    projects. If no diagnostics collector is supplied, an incomplete enumeration
    raises a short code rather than silently claiming a complete project list.
    """
    if type(max_projects) is not int or not 1 <= max_projects <= 10000:
        raise ValueError("catalog_project_limit_invalid")
    evidence = _absolute_path(evidence_root)
    diagnostics: list[dict[str, str]] = []
    stores: list[tuple[Any, Path | None, str]] = []
    if store is not None:
        database_path = getattr(store, "database_path", None)
        scoped = Path(database_path).parent.parent if database_path is not None else None
        stores.append((store, scoped, "authority"))
    else:
        selected_dsn = (
            dsn
            if dsn is not None
            else os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN", "").strip()
        )
        if selected_dsn:
            try:
                from chem_compute_ops.postgresql_durable_state_store import (
                    PostgresqlDurableStateStore,
                )

                stores.append(
                    (
                        PostgresqlDurableStateStore(
                            dsn=selected_dsn,
                            schema=schema
                            or os.environ.get(
                                "CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA", "chem_compute_daily"
                            ),
                            read_only=True,
                        ),
                        None,
                        "postgresql",
                    )
                )
            except Exception:
                diagnostics.append(
                    {"source": "postgresql", "error": "catalog_authority_unavailable"}
                )
        else:
            from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

            for path in _sqlite_authorities(evidence, diagnostics):
                try:
                    stores.append(
                        (
                            SqliteDurableStateStore(database_path=path, read_only=True),
                            path.parent.parent,
                            "sqlite",
                        )
                    )
                except Exception:
                    diagnostics.append(
                        {"source": "sqlite", "error": "catalog_authority_unavailable"}
                    )
    rows: dict[str, dict[str, Any]] = {}
    priorities: dict[str, tuple[int, str, bool, str]] = {}
    for authority, scoped_evidence, backend in stores:
        try:
            _discover_store(
                authority, evidence, scoped_evidence, rows, priorities, max_projects, diagnostics
            )
        except Exception as exc:
            error = (
                str(exc)
                if isinstance(exc, _CatalogEnumerationError)
                else "catalog_authority_read_failed"
            )
            diagnostics.append({"source": backend, "error": error})
    if errors is not None:
        errors.extend(diagnostics)
    elif diagnostics:
        raise ValueError(diagnostics[0]["error"])
    return sorted(
        (row for row in rows.values() if not is_expired_development_project(row, evidence)),
        key=lambda item: (item["name"].casefold(), item["root"]),
    )


def is_expired_development_project(row: Mapping[str, Any], evidence_root: Path) -> bool:
    """Omit retired development fixtures from the daily project projection.

    Authority records remain available for inspection. A missing ordinary
    project is still actionable; only a removed pytest session or an unavailable
    development fixture inside the configured execution evidence tree is retired.
    """
    if row.get("availability") != "unavailable":
        return False
    if row.get("error") not in {
        "project_directory_missing", "project_evidence_directory_unavailable"
    }:
        return False
    raw = row.get("root") or row.get("project_root")
    if not isinstance(raw, str):
        return False
    root = Path(raw)
    try:
        temporary = Path(tempfile.gettempdir()).resolve()
        relative = root.resolve().relative_to(temporary)
    except (OSError, ValueError):
        pass
    else:
        parts = relative.parts
        if (
            len(parts) >= 3
            and parts[0].startswith("pytest-of-")
            and re.fullmatch(r"pytest-\d+", parts[1])
            and not (temporary / parts[0] / parts[1]).exists()
        ):
            return True
    try:
        relative = root.relative_to(evidence_root)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0].startswith(("weas-upgrade-", "workbench-"))


class _CatalogEnumerationError(ValueError):
    pass


def _discover_store(
    store: Any,
    evidence: Path,
    scoped_evidence: Path | None,
    rows: dict[str, dict[str, Any]],
    priorities: dict[str, tuple[int, str, bool, str]],
    max_projects: int,
    diagnostics: list[dict[str, str]],
) -> None:
    bindings: dict[str, dict[str, Any]] = {}
    binding_times: dict[str, datetime] = {}
    for record in _records(store, _IDENTITY_SCOPE):
        payload = record.payload
        raw = payload.get("project_root")
        if not isinstance(raw, str):
            continue
        try:
            root = _absolute_path(raw)
        except (TypeError, ValueError):
            _invalid_record(diagnostics, "directory_identity")
            continue
        if record.key.entity_id != _root_digest(root):
            continue
        bindings[str(root)] = dict(payload)
        binding_times[str(root)] = record.recorded_at
    legacy: dict[str, tuple[Path, str, str, str]] = {}
    for record in _records(store, _TASK_SCOPE):
        full = record.payload.get("record") or record.payload
        if not isinstance(full, Mapping) or not isinstance(full.get("project_root"), str):
            continue
        full = dict(full)
        if record.payload.get("project_evidence_root"):
            full["evidence_root"] = record.payload["project_evidence_root"]
        try:
            root = _absolute_path(full["project_root"])
        except (TypeError, ValueError):
            _invalid_record(diagnostics, "legacy_task")
            continue
        if not record.key.entity_id.startswith(_root_digest(root) + ":"):
            continue
        timestamp = record.recorded_at.astimezone(UTC).isoformat()
        try:
            pointer, evidence_source = _evidence_pointer(root, full, scoped_evidence, evidence)
        except (TypeError, ValueError):
            _invalid_record(diagnostics, "legacy_task")
            continue
        previous = legacy.get(str(root))
        if previous is None:
            legacy[str(root)] = (pointer, evidence_source, timestamp, timestamp)
        elif _evidence_score(evidence_source, timestamp) > _evidence_score(
            previous[1], previous[2]
        ):
            legacy[str(root)] = (pointer, evidence_source, timestamp, max(timestamp, previous[3]))
        else:
            legacy[str(root)] = (*previous[:3], max(timestamp, previous[3]))
    for root_string, binding in bindings.items():
        root = Path(root_string)
        if root_string in legacy:
            pointer, evidence_source, pointer_at, seen = legacy[root_string]
        else:
            pointer, evidence_source = _evidence_pointer(root, {}, scoped_evidence, evidence)
            pointer_at = seen = ""
        payload = {
            "root": root_string,
            "evidence_root": str(pointer),
            "directory_identity": binding,
            "directory_identity_recorded_at": binding_times[root_string],
            "last_seen_at": seen,
            "evidence_source": evidence_source,
        }
        row = _project_row(payload, "directory_identity", pointer, diagnostics)
        if row is None:
            continue
        _merge(
            rows,
            priorities,
            row,
            2,
            max_projects,
            pointer_observed_at=pointer_at,
        )
    for root_string, (pointer, evidence_source, pointer_at, seen) in legacy.items():
        payload = {
            "root": root_string,
            "evidence_root": str(pointer),
            "directory_identity": bindings.get(root_string),
            "directory_identity_recorded_at": binding_times.get(root_string),
            "last_seen_at": seen,
            "evidence_source": evidence_source,
        }
        row = _project_row(payload, "legacy_task", pointer, diagnostics)
        if row is None:
            continue
        _merge(
            rows,
            priorities,
            row,
            1,
            max_projects,
            pointer_observed_at=pointer_at,
        )
    for record in _records(store, CATALOG_SCOPE):
        payload = dict(record.payload)
        try:
            root = _absolute_path(payload["root"])
        except (KeyError, TypeError, ValueError):
            _invalid_record(diagnostics, "catalog")
            continue
        if record.key.entity_id != _root_digest(root):
            continue
        payload["directory_identity"] = bindings.get(str(root)) or payload.get("directory_identity")
        payload["directory_identity_recorded_at"] = binding_times.get(str(root)) or record.recorded_at
        row = _project_row(payload, "catalog", scoped_evidence or evidence, diagnostics)
        if row is None:
            continue
        _merge(
            rows,
            priorities,
            row,
            3,
            max_projects,
        )


def _invalid_record(diagnostics: list[dict[str, str]], source: str) -> None:
    diagnostic = {"source": source, "error": "catalog_project_record_invalid"}
    if diagnostic not in diagnostics:
        diagnostics.append(diagnostic)


def _project_row(
    payload: Mapping[str, Any],
    source: str,
    fallback_evidence: Path,
    diagnostics: list[dict[str, str]],
) -> dict[str, Any] | None:
    try:
        return _public_row(payload, source=source, fallback_evidence=fallback_evidence)
    except (KeyError, TypeError, ValueError, OSError):
        _invalid_record(diagnostics, source)
        return None


def _records(store: Any, scope: str) -> Iterator[DurableStateRecord]:
    page_reader = getattr(store, "read_scope_page", None)
    if page_reader is None:
        # Compatibility for injected third-party ports; the production stores
        # page and never stop at the old 1000-row default.
        reader = getattr(store, "read_scope", None)
        if reader is None:
            raise _CatalogEnumerationError("catalog_authority_enumeration_not_supported")
        yield from reader(scope, limit=10000)
        return
    after = None
    seen = 0
    while True:
        page = page_reader(scope, after_entity_id=after, limit=_PAGE_SIZE)
        if not page:
            return
        for record in page:
            if record.key.scope != scope or (after is not None and record.key.entity_id <= after):
                raise _CatalogEnumerationError("catalog_authority_page_invalid")
            seen += 1
            if seen > _MAX_RECORDS:
                raise _CatalogEnumerationError("catalog_authority_record_budget_exceeded")
            yield record
            after = record.key.entity_id
        if len(page) < _PAGE_SIZE:
            return


def _public_row(
    payload: Mapping[str, Any], *, source: str, fallback_evidence: Path
) -> dict[str, Any]:
    root = _absolute_path(payload["root"])
    digest = _root_digest(root)
    pointer = _absolute_path(payload.get("evidence_root") or fallback_evidence)
    evidence_source = payload.get("evidence_source") or "catalog"
    if not isinstance(evidence_source, str):
        raise ValueError("catalog_evidence_source_invalid")
    binding = payload.get("directory_identity")
    error = _path_error(root)
    if error is None:
        try:
            actual = directory_identity(root)
        except FileNotFoundError:
            error = "project_directory_missing"
        except OSError:
            error = "project_directory_unavailable"
        else:
            if binding is not None and not directory_identity_matches(
                actual, binding, payload.get("directory_identity_recorded_at")
            ):
                error = "project_directory_identity_changed"
            elif binding is not None:
                # Mount using this process's device number, without rewriting
                # the authority binding or the identity of historical runs.
                binding = actual
    if error is None and _path_error(pointer) is not None:
        error = "project_evidence_directory_unavailable"
    return {
        "id": "project." + digest[:24],
        "project_id": "project." + digest[:24],
        "root": str(root),
        "project_root": str(root),
        "name": str(payload.get("name") or root.name),
        "evidence_root": str(pointer),
        "availability": "unavailable" if error else "available",
        "error": error,
        "source": source,
        "last_seen_at": _timestamp(payload.get("last_seen_at")),
        "first_seen_at": _timestamp(payload.get("first_seen_at")),
        "directory_identity": binding,
        "identity_status": "bound" if binding else "unbound_legacy",
        "evidence_source": evidence_source,
    }


def _timestamp(value: Any) -> str | None:
    if value is None or value == "":
        return None
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        raise ValueError("catalog_timestamp_must_be_aware")
    return timestamp.astimezone(UTC).isoformat()


def _merge(
    rows: dict[str, dict[str, Any]],
    priorities: dict[str, tuple[int, str, bool, str]],
    row: dict[str, Any],
    priority: int,
    max_projects: int,
    *,
    pointer_observed_at: str | None = None,
) -> None:
    root = row["root"]
    if root not in rows and len(rows) >= max_projects:
        raise _CatalogEnumerationError("catalog_project_limit_exceeded")
    previous = rows.get(root)
    score = (priority, row.get("last_seen_at") or "")
    pointer_score = _evidence_score(
        row["evidence_source"],
        pointer_observed_at if pointer_observed_at is not None else row.get("last_seen_at") or "",
    )
    if previous is None:
        rows[root] = row
        priorities[root] = (*score, *pointer_score)
        return
    previous_score = priorities[root]
    use_metadata = score > previous_score[:2]
    use_pointer = pointer_score > previous_score[2:]
    selected = dict(row if use_metadata else previous)
    pointer = row if use_pointer else previous
    selected.update(
        evidence_root=pointer["evidence_root"],
        evidence_source=pointer["evidence_source"],
        last_seen_at=max(previous.get("last_seen_at") or "", row.get("last_seen_at") or "") or None,
    )
    if selected["error"] in {None, "project_evidence_directory_unavailable"}:
        pointer_error = _path_error(Path(pointer["evidence_root"]))
        selected.update(
            availability="unavailable" if pointer_error else "available",
            error="project_evidence_directory_unavailable" if pointer_error else None,
        )
    rows[root] = selected
    priorities[root] = (
        *(score if use_metadata else previous_score[:2]),
        *(pointer_score if use_pointer else previous_score[2:]),
    )
    if (
        previous.get("error") == "project_directory_identity_changed"
        or row.get("error") == "project_directory_identity_changed"
    ):
        rows[root].update(availability="unavailable", error="project_directory_identity_changed")


def _evidence_score(source: str, observed_at: str) -> tuple[bool, str]:
    return source not in {"configured_scoped_evidence", "configured_evidence_base"}, observed_at


def _evidence_pointer(
    root: Path, record: Mapping[str, Any], scoped: Path | None, base: Path
) -> tuple[Path, str]:
    if scoped is not None:
        return scoped, "authority_location"
    raw_context = record.get("context")
    context = raw_context if isinstance(raw_context, Mapping) else {}
    for candidate in (record.get("evidence_root"), context.get("evidence_root")):
        if isinstance(candidate, str) and Path(candidate).is_absolute():
            return _absolute_path(candidate), "task_context"
    lease = context.get("project_lease_path")
    if isinstance(lease, str) and Path(lease).is_absolute():
        parts = Path(lease).parts
        if "authorization_tickets" in parts:
            index = parts.index("authorization_tickets")
            return Path(*parts[:index]), "task_lease_location"
    input_identity = record.get("input_identity") or {}
    if not isinstance(input_identity, Mapping):
        raise ValueError("catalog_input_identity_invalid")
    for item in input_identity.values():
        path = item.get("snapshot_path") if isinstance(item, Mapping) else None
        if isinstance(path, str) and Path(path).is_absolute():
            parts = Path(path).parts
            if "daily-tasks" in parts:
                index = parts.index("daily-tasks")
                return Path(*parts[:index]), "task_snapshot"
    project_id = hashlib.sha256(os.path.normcase(str(root)).encode()).hexdigest()[:16]
    if base.name == project_id and base.parent.name == "projects":
        return base, "configured_scoped_evidence"
    return base / "projects" / project_id, "configured_evidence_base"


def _sqlite_authorities(base: Path, errors: list[dict[str, str]]) -> list[Path]:
    if _path_error(base) is not None:
        errors.append({"source": "sqlite", "error": "catalog_evidence_base_unavailable"})
        return []
    candidates = [base / "daily-tasks" / "authority.sqlite3"]
    projects = base / "projects"
    if projects.is_dir() and not projects.is_symlink():
        for index, child in enumerate(sorted(projects.iterdir(), key=lambda path: path.name)):
            if index >= 10000:
                errors.append(
                    {"source": "sqlite", "error": "catalog_authority_file_limit_exceeded"}
                )
                break
            if child.name.startswith("._") or child.is_symlink() or not child.is_dir():
                continue
            candidates.append(child / "daily-tasks" / "authority.sqlite3")
    result = []
    for candidate in candidates:
        if candidate.exists() and not _has_symlink(candidate) and candidate.is_file():
            result.append(candidate)
    return result


def _absolute_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute() or ".." in path.parts or "\0" in str(path):
        raise ValueError("catalog_absolute_path_required")
    return Path(os.path.normpath(path))


def _has_symlink(path: Path) -> bool:
    return any(parent.is_symlink() for parent in (path, *path.parents))


def _path_error(path: Path) -> str | None:
    try:
        if _has_symlink(path):
            return "project_directory_symlink"
        info = path.stat()
    except FileNotFoundError:
        return "project_directory_missing"
    except OSError:
        return "project_directory_unavailable"
    return None if stat.S_ISDIR(info.st_mode) else "project_path_not_directory"


def _root_digest(root: Path) -> str:
    return hashlib.sha256(str(root).encode()).hexdigest()
