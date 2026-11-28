from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateWriteRequest,
)
from chem_compute_ops.project_identity import directory_identity
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_ops import project_identity
from chem_compute_ops import workbench_catalog as catalog

NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch):
    for key in (
        "CHEM_COMPUTE_TASK_AUTHORITY_DSN",
        "CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA",
        "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT",
        "CHEM_COMPUTE_PROJECT_ROOT",
        "CHEM_COMPUTE_AUTHORITY_DB",
    ):
        monkeypatch.delenv(key, raising=False)


def _digest(root: Path | str) -> str:
    return hashlib.sha256(str(root).encode()).hexdigest()


def _project(tmp_path, name="project"):
    root = tmp_path / name
    root.mkdir(parents=True)
    return root


def _store(base, root):
    scoped = base / "projects" / _digest(root)[:16]
    store = SqliteDurableStateStore(database_path=scoped / "daily-tasks" / "authority.sqlite3")
    return store, scoped


def _record(scope, entity, payload, *, at=NOW):
    return DurableStateRecord.issue(
        key=DurableStateKey(scope=scope, entity_id=entity),
        schema_ref="test.catalog.v1",
        revision=1,
        payload=payload,
        recorded_at=at,
    )


class PagedAuthority:
    """A shared remote authority with no SQLite location or connection hints."""

    def __init__(self, records):
        self.records = records
        self.calls = []

    def read_scope_page(self, scope, *, after_entity_id=None, limit=500):
        self.calls.append((scope, after_entity_id, limit))
        return sorted(
            (
                record
                for record in self.records
                if record.key.scope == scope
                and (after_entity_id is None or record.key.entity_id > after_entity_id)
            ),
            key=lambda record: record.key.entity_id,
        )[:limit]


def test_independent_client_registration_is_discovered_without_restarting(tmp_path):
    root = _project(tmp_path, "研究 project ?#")
    evidence = tmp_path / "evidence"
    writer, scoped = _store(evidence, root)
    # The hub has already completed a read before the independent client writes.
    assert catalog.discover_projects(evidence) == []
    catalog.register_project(writer, root, scoped, name="研究项目", observed_at=NOW)
    rows = catalog.discover_projects(evidence)
    assert len(rows) == 1
    assert rows[0]["root"] == str(root)
    assert rows[0]["name"] == "研究项目"
    assert rows[0]["evidence_root"] == str(scoped)
    assert rows[0]["availability"] == "available"
    assert rows[0]["identity_status"] == "bound"
    # Creating ordinary input files changes mtime, never directory identity.
    (root / "input.txt").write_text("input")
    assert catalog.discover_projects(evidence)[0]["availability"] == "available"


def test_discovery_retires_only_expired_development_sources(tmp_path, monkeypatch):
    temporary = tmp_path / "system-temp"
    temporary.mkdir()
    monkeypatch.setattr(catalog.tempfile, "gettempdir", lambda: str(temporary))
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    expired_pytest = temporary / "pytest-of-user" / "pytest-12" / "test_old" / "project"
    active_session = temporary / "pytest-of-user" / "pytest-13"
    active_session.mkdir(parents=True)
    missing_active_fixture = active_session / "test_current" / "moved-project"
    valid_pytest = _project(active_session / "test_current", "live-project")
    missing_ordinary = tmp_path / "research" / "temporarily-unmounted"
    expired_development = _project(evidence / "weas-upgrade-old", "project")
    valid_development = _project(evidence / "workbench-current", "project")
    ordinary_evidence_project = evidence / "research" / "missing-project"
    roots = [expired_pytest, missing_active_fixture, valid_pytest, missing_ordinary,
             expired_development, valid_development, ordinary_evidence_project]
    records = [
        _record(catalog.CATALOG_SCOPE, _digest(root), {
            "root": str(root),
            "evidence_root": str(evidence / "retired-evidence")
            if root == expired_development else str(evidence),
        })
        for root in roots
    ]
    rows = catalog.discover_projects(evidence, store=PagedAuthority(records))
    assert {row["root"] for row in rows} == {
        str(root) for root in roots if root not in {expired_pytest, expired_development}
    }
    available = {row["root"] for row in rows if row["availability"] == "available"}
    assert available == {str(valid_pytest), str(valid_development)}
    # No record is deleted or rewritten when a stale fixture is omitted.
    assert len(records) == len(roots)


def test_development_identity_and_authority_failures_remain_visible(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"
    root = evidence / "workbench-current" / "project"
    row = {"root": str(root), "availability": "unavailable"}
    for error in ("project_directory_identity_changed", "catalog_authority_unavailable"):
        assert not catalog.is_expired_development_project({**row, "error": error}, evidence)


def test_same_basename_is_project_scoped_and_unavailable_roots_are_independent(tmp_path):
    evidence = tmp_path / "evidence"
    roots = [_project(tmp_path, f"{index}/same") for index in range(4)]
    for root in roots:
        writer, scoped = _store(evidence, root)
        catalog.register_project(writer, root, scoped, observed_at=NOW)
    roots[0].rename(roots[0].with_name("moved"))
    roots[1].rename(roots[1].with_name("old"))
    roots[1].mkdir()
    roots[2].rename(roots[2].with_name("target"))
    roots[2].symlink_to(roots[2].with_name("target"), target_is_directory=True)
    rows = catalog.discover_projects(evidence)
    assert len({row["id"] for row in rows}) == 4
    errors = {row["root"]: row["error"] for row in rows}
    assert errors == {
        str(roots[0]): "project_directory_missing",
        str(roots[1]): "project_directory_identity_changed",
        str(roots[2]): "project_directory_symlink",
        str(roots[3]): None,
    }
    store, scoped = _store(evidence, roots[1])
    with pytest.raises(ValueError, match="identity_changed"):
        catalog.register_project(store, roots[1], scoped)


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_catalog_reopens_legacy_directory_binding_after_macos_remount(
    tmp_path, monkeypatch, platform
):
    root = _project(tmp_path)
    actual = directory_identity(root)
    if "birthtime_ns" not in actual:
        pytest.skip("legacy remount recovery requires filesystem creation-time evidence")
    monkeypatch.setattr(project_identity.sys, "platform", platform)
    evidence = tmp_path / "evidence"
    store, scoped = _store(evidence, root)
    old_identity = {
        key: value for key, value in actual.items() if key != "birthtime_ns"
    }
    old_identity["device"] -= 1
    recorded_at = datetime.now(UTC)
    binding_key = DurableStateKey(scope="project_directory_identity", entity_id=_digest(root))
    store.compare_and_set(
        DurableStateWriteRequest(
            key=binding_key,
            schema_ref="chem_compute.project.directory_identity.v1",
            expected_revision=0,
            payload=old_identity,
            recorded_at=recorded_at,
        )
    )
    catalog_key = DurableStateKey(scope=catalog.CATALOG_SCOPE, entity_id=_digest(root))
    store.compare_and_set(
        DurableStateWriteRequest(
            key=catalog_key,
            schema_ref=catalog.CATALOG_SCHEMA,
            expected_revision=0,
            payload={
                "root": str(root),
                "evidence_root": str(scoped),
                "name": "原有项目",
                "directory_identity": old_identity,
                "first_seen_at": recorded_at.isoformat(),
                "last_seen_at": recorded_at.isoformat(),
            },
            recorded_at=recorded_at,
        )
    )
    binding_before = store.read(binding_key)
    row = catalog.discover_projects(evidence)[0]
    if platform == "linux":
        assert row["availability"] == "unavailable"
        assert row["error"] == "project_directory_identity_changed"
        with pytest.raises(ValueError, match="identity_changed"):
            catalog.register_project(store, root, scoped)
    else:
        assert row["availability"] == "available"
        assert row["directory_identity"] == actual
        assert row["name"] == "原有项目"
        catalog.register_project(store, root, scoped, source="workbench")
        assert store.read(catalog_key).payload["directory_identity"] == actual
        assert catalog.discover_projects(evidence)[0]["availability"] == "available"
    # Discovery is read-only; registration updates the catalog without rebinding
    # the old authority record or moving its original recording timestamp.
    assert store.read(binding_key) == binding_before


def test_concurrent_clients_preserve_name_first_seen_and_all_evidence_locations(tmp_path):
    root = _project(tmp_path)
    store, scoped = _store(tmp_path / "evidence", root)
    catalog.register_project(
        store, root, scoped, name="用户名称", source="initial", observed_at=NOW
    )
    key = DurableStateKey(scope=catalog.CATALOG_SCOPE, entity_id=_digest(root))
    old = store.read(key)
    store.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref=catalog.CATALOG_SCHEMA,
            expected_revision=old.revision,
            payload={**old.payload, "custom_metadata": "preserved"},
            recorded_at=NOW,
        )
    )
    pointers = [_project(tmp_path, f"other-evidence/{index}") for index in range(4)]

    def register(index):
        independent = SqliteDurableStateStore(database_path=store.database_path)
        return catalog.register_project(
            independent,
            root,
            pointers[index],
            source=f"client-{index}",
            observed_at=NOW + timedelta(seconds=index + 1),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(register, range(4)))
    final = store.read(key).payload
    assert final["name"] == "用户名称"
    assert final["first_seen_at"] == NOW.isoformat()
    assert final["last_seen_at"] == (NOW + timedelta(seconds=4)).isoformat()
    assert final["evidence_root"] == str(pointers[-1])
    assert final["custom_metadata"] == "preserved"
    assert set(final["evidence_roots"]) == {str(scoped), *map(str, pointers)}
    assert set(final["sources"]) == {"initial", "client-0", "client-1", "client-2", "client-3"}


def test_task_persistence_registers_scoped_project_and_catalog_failure_preserves_success(
    tmp_path, monkeypatch
):
    from chem_compute_ops.project_authorization import configured_authorization_context
    from chem_compute_ops.project_task_store import (
        latest_task,
        read_task_authority,
        save_task_event,
    )

    root = _project(tmp_path)
    evidence = _project(tmp_path, "evidence")
    arguments = {
        "project_root": str(root),
        "evidence_root": str(evidence),
        "task_id": "one",
        "engine": "vasp",
        "backend": "remote",
        "target": "fixture",
    }
    saved = save_task_event(
        arguments, action="submit", result={"status": "submitted", "job_id": "123"}
    )
    assert saved.startswith("chem-task://")
    scoped = configured_authorization_context(arguments)["evidence_root"]
    assert read_task_authority(arguments)["payload"]["project_evidence_root"] == str(scoped)
    assert catalog.discover_projects(evidence)[0]["evidence_root"] == str(scoped)

    def unavailable(*args, **kwargs):
        raise OSError("connection password=must-not-leak")

    monkeypatch.setattr(catalog, "register_project", unavailable)
    second = {**arguments, "task_id": "two"}
    result = {"status": "submitted", "job_id": "456", "warnings": None}
    assert save_task_event(second, action="submit", result=result).startswith("chem-task://")
    assert latest_task(second)["status"] == "submitted"
    assert latest_task(second)["job_ids"] == ["456"]
    assert result["warnings"] == ["project_catalog_registration_pending"]
    assert read_task_authority(second)["payload"]["project_evidence_root"] == str(scoped)
    assert "must-not-leak" not in str(result)


@pytest.mark.parametrize("pointer_source", ["payload", "context", "snapshot", "lease"])
def test_legacy_remote_task_retains_original_evidence_base(tmp_path, pointer_source):
    root = _project(tmp_path)
    original = _project(tmp_path, "original-evidence/projects/original-scope")
    new_base = _project(tmp_path, "new-hub-evidence")
    full = {"project_root": str(root), "context": {}}
    payload = {"record": full}
    if pointer_source == "payload":
        payload["project_evidence_root"] = str(original)
    elif pointer_source == "context":
        full["context"]["evidence_root"] = str(original)
    elif pointer_source == "snapshot":
        full["input_identity"] = {
            "POSCAR": {"snapshot_path": str(original / "daily-tasks/a/inputs/POSCAR")}
        }
    else:
        full["context"]["project_lease_path"] = str(original / "authorization_tickets/lease.json")
    task = _record("daily_task", _digest(root) + ":a", payload)
    binding = _record("project_directory_identity", _digest(root), directory_identity(root))
    rows = catalog.discover_projects(new_base, store=PagedAuthority([binding, task]))
    assert len(rows) == 1
    assert rows[0]["evidence_root"] == str(original)
    assert rows[0]["source"] == "directory_identity"
    assert rows[0]["availability"] == "available"


def test_legacy_task_pages_find_a_project_after_first_thousand_tasks(tmp_path):
    roots = sorted([_project(tmp_path, "one"), _project(tmp_path, "two")], key=_digest)
    evidence = _project(tmp_path, "evidence")
    original = _project(tmp_path, "original")
    records = [
        _record(
            "daily_task",
            _digest(roots[0]) + f":task-{index:04}",
            {"record": {"project_root": str(roots[0]), "evidence_root": str(original)}},
        )
        for index in range(1001)
    ]
    records.append(
        _record(
            "daily_task",
            _digest(roots[1]) + ":late",
            {"record": {"project_root": str(roots[1]), "evidence_root": str(original)}},
        )
    )
    authority = PagedAuthority(records)
    rows = catalog.discover_projects(evidence, store=authority)
    assert {row["root"] for row in rows} == set(map(str, roots))
    assert len([call for call in authority.calls if call[0] == "daily_task"]) == 3


@pytest.mark.parametrize("newest", ["task", "catalog", "fallback"])
def test_latest_exact_evidence_pointer_preserves_catalog_name_and_identity(tmp_path, newest):
    root = _project(tmp_path)
    base = _project(tmp_path, "hub-evidence")
    original = _project(tmp_path, "original-evidence")
    newer = _project(tmp_path, "newer-evidence")
    exact_task_at = NOW + timedelta(seconds=10)
    catalog_at = NOW + timedelta(seconds=20) if newest == "catalog" else NOW
    catalog_row = _record(
        catalog.CATALOG_SCOPE,
        _digest(root),
        {
            "root": str(root),
            "evidence_root": str(original),
            "name": "用户项目名称",
            "directory_identity": directory_identity(root),
            "last_seen_at": catalog_at.isoformat(),
        },
        at=catalog_at,
    )
    # Older clients can keep the full task at the payload root without `record`.
    task_payload = {"project_root": str(root)}
    if newest != "fallback":
        task_payload["project_evidence_root"] = str(newer)
    task = _record("daily_task", _digest(root) + ":one", task_payload, at=exact_task_at)
    rows = catalog.discover_projects(base, store=PagedAuthority([catalog_row, task]))
    assert rows[0]["name"] == "用户项目名称"
    assert rows[0]["directory_identity"] == directory_identity(root)
    assert rows[0]["evidence_root"] == str(newer if newest == "task" else original)
    assert rows[0]["source"] == "catalog"
    assert rows[0]["availability"] == "available"


def test_later_task_without_pointer_does_not_erase_older_exact_task_location(tmp_path):
    root = _project(tmp_path)
    base = _project(tmp_path, "hub-evidence")
    original = _project(tmp_path, "original-evidence")
    exact = _record(
        "daily_task",
        _digest(root) + ":one",
        {"project_root": str(root), "project_evidence_root": str(original)},
        at=NOW,
    )
    fallback = _record(
        "daily_task",
        _digest(root) + ":two",
        {"project_root": str(root)},
        at=NOW + timedelta(seconds=30),
    )
    rows = catalog.discover_projects(base, store=PagedAuthority([exact, fallback]))
    assert rows[0]["evidence_root"] == str(original)
    assert rows[0]["last_seen_at"] == (NOW + timedelta(seconds=30)).isoformat()
    assert rows[0]["availability"] == "available"


@pytest.mark.parametrize(
    "scope", ["project_directory_identity", "daily_task", catalog.CATALOG_SCOPE]
)
def test_unsupported_historic_path_does_not_hide_following_healthy_project(tmp_path, scope):
    root = _project(tmp_path)
    evidence = _project(tmp_path, "evidence")
    if scope == "project_directory_identity":
        bad = {"project_root": "C:\\legacy\\project", "device": 1, "inode": 2}
    elif scope == "daily_task":
        bad = {"record": {"project_root": "relative/historic"}}
    else:
        bad = {"root": "C:\\legacy\\project", "evidence_root": str(evidence)}
    good = _record(
        catalog.CATALOG_SCOPE,
        _digest(root),
        {"root": str(root), "evidence_root": str(evidence), "last_seen_at": NOW.isoformat()},
    )
    authority = PagedAuthority([_record(scope, "0000:bad", bad), good])
    errors = []
    rows = catalog.discover_projects(evidence, store=authority, errors=errors)
    assert [row["root"] for row in rows] == [str(root)]
    assert errors and all(row["error"] == "catalog_project_record_invalid" for row in errors)
    assert "C:\\legacy\\project" not in str(errors)
    assert "relative/historic" not in str(errors)


def test_malformed_metadata_is_isolated_before_next_good_catalog_row(tmp_path):
    roots = sorted([_project(tmp_path, "one"), _project(tmp_path, "two")], key=_digest)
    evidence = _project(tmp_path, "evidence")
    bad = _record(
        catalog.CATALOG_SCOPE,
        _digest(roots[0]),
        {"root": str(roots[0]), "evidence_root": str(evidence), "last_seen_at": ["bad"]},
    )
    good = _record(
        catalog.CATALOG_SCOPE,
        _digest(roots[1]),
        {"root": str(roots[1]), "evidence_root": str(evidence), "last_seen_at": NOW.isoformat()},
    )
    errors = []
    rows = catalog.discover_projects(evidence, store=PagedAuthority([bad, good]), errors=errors)
    assert [row["root"] for row in rows] == [str(roots[1])]
    assert errors == [{"source": "catalog", "error": "catalog_project_record_invalid"}]


def test_configured_postgresql_never_scans_or_falls_back_to_sqlite(tmp_path, monkeypatch):
    from chem_compute_ops import postgresql_durable_state_store as postgresql

    root = _project(tmp_path)
    store, scoped = _store(tmp_path / "evidence", root)
    catalog.register_project(store, root, scoped)
    monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", "postgresql://fixture@localhost/db")
    monkeypatch.setattr(
        catalog, "_sqlite_authorities", lambda *args: pytest.fail("PG scanned SQLite")
    )
    monkeypatch.setattr(
        postgresql, "PostgresqlDurableStateStore", lambda **kwargs: PagedAuthority([])
    )
    assert catalog.discover_projects(tmp_path / "evidence") == []

    def failed_pg(**kwargs):
        raise OSError("password=must-not-leak")

    monkeypatch.setattr(postgresql, "PostgresqlDurableStateStore", failed_pg)
    errors = []
    assert catalog.discover_projects(tmp_path / "evidence", errors=errors) == []
    assert errors == [{"source": "postgresql", "error": "catalog_authority_unavailable"}]
    with pytest.raises(ValueError, match="catalog_authority_unavailable"):
        catalog.discover_projects(tmp_path / "evidence")


def test_sqlite_discovery_stays_within_fixed_authority_locations(tmp_path):
    evidence = _project(tmp_path, "evidence")
    allowed = _project(tmp_path, "allowed")
    legacy = _project(tmp_path, "legacy")
    hidden = _project(tmp_path, "hidden")
    outside = _project(tmp_path, "outside")
    writer, scoped = _store(evidence, allowed)
    catalog.register_project(writer, allowed, scoped)
    old = SqliteDurableStateStore(database_path=evidence / "daily-tasks/authority.sqlite3")
    catalog.register_project(old, legacy, evidence)
    nested = evidence / "projects/extra/deeper"
    nested_store = SqliteDurableStateStore(database_path=nested / "daily-tasks/authority.sqlite3")
    catalog.register_project(nested_store, hidden, nested)
    external, external_scope = _store(tmp_path / "external-evidence", outside)
    catalog.register_project(external, outside, external_scope)
    (evidence / "projects/symlink").symlink_to(external_scope, target_is_directory=True)
    assert {row["root"] for row in catalog.discover_projects(evidence)} == {
        str(allowed),
        str(legacy),
    }


def test_project_limit_is_explicit_without_hiding_already_discovered_rows(tmp_path):
    root = _project(tmp_path, "one")
    other = _project(tmp_path, "two")
    evidence = _project(tmp_path, "evidence")
    records = [
        _record(
            catalog.CATALOG_SCOPE,
            _digest(path),
            {"root": str(path), "evidence_root": str(evidence)},
        )
        for path in (root, other)
    ]
    errors = []
    rows = catalog.discover_projects(
        evidence, store=PagedAuthority(records), max_projects=1, errors=errors
    )
    assert len(rows) == 1
    assert errors == [{"source": "authority", "error": "catalog_project_limit_exceeded"}]
    with pytest.raises(ValueError, match="catalog_project_limit_exceeded"):
        catalog.discover_projects(evidence, store=PagedAuthority(records), max_projects=1)
