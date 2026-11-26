"""Monitor persistence in the existing task database; legacy files remain readable."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest

SCOPE = "background_monitor"
REGISTRY_SCOPE = "background_monitor_registry"


def store(directory: Path, *, read_only: bool = False):
    dsn = (os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN") or "").strip()
    if dsn:
        from chem_compute_ops.postgresql_durable_state_store import PostgresqlDurableStateStore

        return PostgresqlDurableStateStore(
            dsn=dsn,
            schema=os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA") or "chem_compute_daily",
            read_only=read_only,
        )
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    return SqliteDurableStateStore(
        database_path=directory.parent.parent / "daily-tasks" / "authority.sqlite3",
        read_only=read_only,
    )


def prefix(directory: Path) -> str:
    return hashlib.sha256(str(directory.resolve()).encode()).hexdigest() + ":"


def available(directory: Path) -> bool:
    return (
        bool(os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN"))
        or (directory.parent.parent / "daily-tasks" / "authority.sqlite3").is_file()
    )


def read(directory: Path, component: str):
    if available(directory):
        record = store(directory, read_only=True).read(
            DurableStateKey(scope=SCOPE, entity_id=prefix(directory) + component)
        )
        if record is not None:
            return record.payload
    path = directory / component
    if path.is_symlink():
        raise ValueError("monitor_storage_symlink_forbidden")
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def legacy_worker_storage(directory: Path) -> bool:
    """An already-running file-backed worker still needs its stop/ack signals."""
    if not (directory / "state.json").is_file():
        return False
    if not available(directory):
        return True
    return store(directory, read_only=True).read(
        DurableStateKey(scope=SCOPE, entity_id=prefix(directory) + "state.json")
    ) is None


def write(directory: Path, component: str, payload: dict, *, immutable: bool = False) -> bool:
    backend = store(directory)
    key = DurableStateKey(scope=SCOPE, entity_id=prefix(directory) + component)
    for _ in range(4):
        current = backend.read(key)
        if immutable and current:
            return False
        receipt = backend.compare_and_set(
            DurableStateWriteRequest(
                key=key,
                schema_ref="chem.compute.monitor-storage.v1",
                expected_revision=current.revision if current else 0,
                payload=payload,
                recorded_at=datetime.now(UTC),
            ),
            retain_history=False,
        )
        if receipt.status.value != "conflict":
            return True
    raise ValueError("monitor_storage_revision_conflict")


def rows(directory: Path, component: str, *, limit: int = 10_000) -> list[dict]:
    if not available(directory):
        return []
    return [
        item.payload
        for item in store(directory, read_only=True).read_scope(
            SCOPE, entity_prefix=prefix(directory) + component, limit=limit
        )
    ]


def registry(directory: Path, payload: dict) -> None:
    backend = store(directory)
    key = DurableStateKey(scope=REGISTRY_SCOPE, entity_id=prefix(directory).rstrip(":"))
    current = backend.read(key)
    backend.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref="chem.compute.monitor-registry.v1",
            expected_revision=current.revision if current else 0,
            payload=payload,
            recorded_at=datetime.now(UTC),
        ),
        retain_history=False,
    )


def registered_directories(root: Path) -> list[Path]:
    directory = root / "background-monitors" / "_lookup"
    if not available(directory):
        return []
    records = store(directory, read_only=True).read_scope(REGISTRY_SCOPE, limit=10_000)
    return [
        Path(item.payload["monitor_dir"])
        for item in records
        if Path(item.payload["monitor_dir"]).is_relative_to(root)
    ]
