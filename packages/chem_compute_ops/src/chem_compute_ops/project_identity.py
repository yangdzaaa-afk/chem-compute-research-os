"""Bind an explicitly selected project directory to the existing authority."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest


def directory_identity(root: Path) -> dict[str, str | int]:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("project_directory_identity_unavailable")
    stat = root.stat()
    return {"project_root": str(root), "device": stat.st_dev, "inode": stat.st_ino}


def bind_project_directory(root: Path, store) -> dict[str, str | int]:
    identity = directory_identity(root)
    key = DurableStateKey(
        scope="project_directory_identity", entity_id=sha256(str(root).encode()).hexdigest()
    )
    current = store.read(key)
    if current:
        if current.payload != identity:
            raise ValueError("project_directory_identity_changed_use_distinct_project_path")
        return identity
    receipt = store.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref="chem_compute.project.directory_identity.v1",
            expected_revision=0,
            payload=identity,
            recorded_at=datetime.now(UTC),
        )
    )
    if receipt.status.value == "conflict":
        current = store.read(key)
        if not current or current.payload != identity:
            raise ValueError("project_directory_identity_changed_during_registration")
    return identity


def assert_project_directory(root: Path, expected: dict) -> None:
    if directory_identity(root) != expected:
        raise ValueError("project_directory_identity_changed")
