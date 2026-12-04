"""Bind an explicitly selected project directory to the existing authority."""

from __future__ import annotations

import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest


def directory_identity(root: Path) -> dict[str, str | int]:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("project_directory_identity_unavailable")
    stat = root.stat()
    identity: dict[str, str | int] = {"project_root": str(root), "device": stat.st_dev, "inode": stat.st_ino}
    birthtime_ns = getattr(stat, "st_birthtime_ns", None)
    if birthtime_ns is None:
        birthtime = getattr(stat, "st_birthtime", None)
        if birthtime is not None:
            birthtime_ns = round(birthtime * 1_000_000_000)
    if birthtime_ns is not None:
        identity["birthtime_ns"] = birthtime_ns
    return identity


def directory_identity_matches(
    actual: Mapping[str, Any],
    expected: Mapping[str, Any] | None,
    recorded_at: datetime | str | None = None,
) -> bool:
    """Compare persisted identity across mounts without accepting a replacement.

    Darwin device numbers can differ after remounting. Legacy records lack a
    birth time, so a device-only change also requires evidence that this inode
    existed before the original record. This function never rewrites that record.
    Live handles retain their strict device check in ``assert_project_directory``.
    """
    if not isinstance(expected, Mapping):
        return False
    if (
        not isinstance(actual.get("project_root"), str)
        or not actual.get("project_root")
        or actual.get("project_root") != expected.get("project_root")
        or not isinstance(actual.get("inode"), int)
        or actual.get("inode") != expected.get("inode")
        or not isinstance(actual.get("device"), int)
        or not isinstance(expected.get("device"), int)
    ):
        return False
    birthtime_ns = actual.get("birthtime_ns")
    expected_birthtime_ns = expected.get("birthtime_ns")
    if expected_birthtime_ns is not None and birthtime_ns != expected_birthtime_ns:
        return False
    if actual["device"] == expected["device"]:
        return True
    if sys.platform != "darwin" or not isinstance(birthtime_ns, int):
        return False
    if expected_birthtime_ns is not None:
        return True
    if isinstance(recorded_at, str):
        try:
            recorded_at = datetime.fromisoformat(recorded_at)
        except ValueError:
            return False
    if not isinstance(recorded_at, datetime) or recorded_at.tzinfo is None:
        return False
    since_epoch = recorded_at.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    recorded_ns = (
        (since_epoch.days * 86400 + since_epoch.seconds) * 1_000_000_000
        + since_epoch.microseconds * 1000
    )
    return birthtime_ns <= recorded_ns


def bind_project_directory(root: Path, store: Any) -> dict[str, str | int]:
    identity = directory_identity(root)
    key = DurableStateKey(
        scope="project_directory_identity", entity_id=sha256(str(root).encode()).hexdigest()
    )
    current = store.read(key)
    if current:
        if not directory_identity_matches(identity, current.payload, current.recorded_at):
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
        if not current or not directory_identity_matches(
            identity, current.payload, current.recorded_at
        ):
            raise ValueError("project_directory_identity_changed_during_registration")
    return identity


def assert_project_directory(root: Path, expected: dict[str, Any]) -> None:
    actual = directory_identity(root)
    if actual["device"] != expected.get("device") or not directory_identity_matches(actual, expected):
        raise ValueError("project_directory_identity_changed")
