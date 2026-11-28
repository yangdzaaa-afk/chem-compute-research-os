from __future__ import annotations

from datetime import UTC, datetime

import pytest
from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_ops.project_application import ProjectApplication
from chem_compute_ops.project_identity import (
    assert_project_directory,
    bind_project_directory,
    directory_identity_matches,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_ops import project_identity


def test_restart_never_attaches_old_authority_to_replacement_directory(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    first = ProjectApplication(root)
    assert ProjectApplication(root).directory_identity == first.directory_identity
    root.rename(tmp_path / "previous-project")
    root.mkdir()
    with pytest.raises(ValueError, match="project_directory_identity_changed"):
        first.call("tasks", {})
    with pytest.raises(ValueError, match="project_directory_identity_changed"):
        ProjectApplication(root)


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_persisted_device_change_requires_darwin_and_matching_birthtime(monkeypatch, platform):
    monkeypatch.setattr(project_identity.sys, "platform", platform)
    expected = {"project_root": "/project", "device": 31, "inode": 123, "birthtime_ns": 100}
    actual = {**expected, "device": 34}
    assert directory_identity_matches(actual, expected) is (platform == "darwin")
    assert not directory_identity_matches({**actual, "birthtime_ns": 101}, expected)
    assert not directory_identity_matches({**actual, "inode": 124}, expected)
    assert not directory_identity_matches({**actual, "project_root": "/replacement"}, expected)


@pytest.mark.parametrize(
    ("recorded_at", "matches"),
    [
        (datetime(1970, 1, 1, 0, 0, 2, tzinfo=UTC), True),
        ("1970-01-01T00:00:02+00:00", True),
        (datetime(1970, 1, 1, tzinfo=UTC), False),
        (datetime(1970, 1, 1, 0, 0, 2), False),
        ("invalid", False),
        (None, False),
    ],
)
def test_legacy_device_change_requires_directory_predating_record(monkeypatch, recorded_at, matches):
    monkeypatch.setattr(project_identity.sys, "platform", "darwin")
    expected = {"project_root": "/project", "device": 31, "inode": 123}
    actual = {**expected, "device": 34, "birthtime_ns": 1_000_000_000}
    assert directory_identity_matches(actual, expected, recorded_at) is matches
    assert not directory_identity_matches(
        {key: value for key, value in actual.items() if key != "birthtime_ns"},
        expected,
        recorded_at,
    )


def test_restart_accepts_legacy_remount_without_rewriting_original_binding(tmp_path, monkeypatch):
    from hashlib import sha256

    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.setattr(project_identity.sys, "platform", "darwin")
    actual = {
        "project_root": str(root), "device": 34, "inode": 123,
        "birthtime_ns": 1_000_000_000,
    }
    legacy = {key: value for key, value in actual.items() if key != "birthtime_ns"}
    legacy["device"] = 31
    monkeypatch.setattr(project_identity, "directory_identity", lambda path: dict(actual))
    store = SqliteDurableStateStore(database_path=tmp_path / "authority.sqlite3")
    key = DurableStateKey(
        scope="project_directory_identity", entity_id=sha256(str(root).encode()).hexdigest()
    )
    store.compare_and_set(DurableStateWriteRequest(
        key=key,
        schema_ref="chem_compute.project.directory_identity.v1",
        expected_revision=0,
        payload=legacy,
        recorded_at=datetime(1970, 1, 1, 0, 0, 2, tzinfo=UTC),
    ))
    before = store.read(key)
    assert bind_project_directory(root, store) == actual
    assert store.read(key) == before
    assert_project_directory(root, actual)
    # An already mounted handle still rejects a live device change. The
    # compatibility rule only applies when re-opening persisted records.
    with pytest.raises(ValueError, match="project_directory_identity_changed"):
        assert_project_directory(root, legacy)
    assert_project_directory(root, {key: value for key, value in actual.items() if key != "birthtime_ns"})
