from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_cli.workbench import build_service
from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_ops.workbench_api import create_workbench_app
from starlette.testclient import TestClient


@pytest.fixture
def hub(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    static = tmp_path / "static"
    static.mkdir()
    (static / "workbench.html").write_text("<!doctype html><title>Hub</title>")
    for key in ("CHEM_COMPUTE_TASK_AUTHORITY_DSN", "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT",
                "CHEM_COMPUTE_PROJECT_ROOT", "CHEM_COMPUTE_AUTHORITY_DB"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    config = {"evidence_root": str(evidence), "static_root": str(static),
              "projects": [], "instance_id": "hub-test", "runtime_identity": "hub-test"}
    service = build_service(config)
    return service, config


def _seed_record(project, *, target, cpu, task_id="same-task"):
    prefix = hashlib.sha256(str(project.root).encode()).hexdigest()
    store = project.application.durable_store
    store.compare_and_set(DurableStateWriteRequest(
        key=DurableStateKey(scope="daily_task", entity_id=prefix + ":" + task_id),
        schema_ref="chem_compute.daily-task-authority.v1", expected_revision=0,
        payload={"task_id": task_id, "record": {"task_id": task_id,
            "project_root": str(project.root), "status": "prepared", "lifecycle_stage": "prepared",
            "context": {"display_name": project.root.name, "backend": "remote", "target": target,
                "engine": "vasp", "resources": {"ntasks": cpu}},
            "operation_results": {"analyze": {"huge_grid": [1] * 1000}}}},
        recorded_at=datetime.now(UTC)))


def test_empty_hub_adds_projects_without_restart_and_rejects_cross_site(hub, tmp_path):
    service, _ = hub
    with TestClient(create_workbench_app(service), base_url="http://127.0.0.1") as client:
        initial = client.get("/api/projects").json()
        assert initial["projects"] == [] and initial["default_project"] is None
        assert client.get("/api/tasks").json()["tasks"] == []
        assert client.get("/projection.json").status_code == 404
        assert service.event_snapshot(None)[0]["event"] == "snapshot"
        roots = [tmp_path / name for name in ["first", "second"]]
        for root in roots:
            root.mkdir()
            response = client.post("/api/projects", json={"path": str(root)})
            assert response.status_code == 201, response.text
            assert response.json()["project"]["root"] == str(root)
        listing = client.get("/api/projects").json()
        assert len(listing["projects"]) == 2
        assert len(service.project_snapshot()) == 2
        assert client.post("/api/projects", json={"path": str(roots[0])}).json()["status"] == "already_mounted"
        third = tmp_path / "not-mounted"
        third.mkdir()
        assert client.post("/api/projects", json={"path": str(third)},
            headers={"Origin": "https://other.example"}).status_code == 403
        assert len(service.project_snapshot()) == 2


def test_global_tasks_are_authority_only_and_same_task_ids_stay_project_scoped(hub, tmp_path, monkeypatch):
    service, _ = hub
    roots = [tmp_path / name for name in ["first", "second"]]
    for index, root in enumerate(roots):
        root.mkdir()
        result = service.add_project(str(root))
        project = service.project(result["project_id"])
        _seed_record(project, target=f"cluster-{index}", cpu=index + 1)
        monkeypatch.setattr(project.application, "call", lambda *a, **k: pytest.fail("overview hydrated or queried application"))
    result = service.task_overview()
    assert result["project_errors"] == []
    assert len(result["tasks"]) == 2
    assert {row["task_id"] for row in result["tasks"]} == {"same-task"}
    assert {row["project_root"] for row in result["tasks"]} == set(map(str, roots))
    assert len({row["project_id"] for row in result["tasks"]}) == 2
    assert all(row["stale"] and row["scheduler"]["state"] == "Not provided" for row in result["tasks"])
    assert "huge_grid" not in str(result)
    assert {row["scheduler"]["requested"]["ntasks"] for row in result["tasks"]} == {1, 2}
    service.close()


def test_discovery_retains_original_evidence_and_missing_project_does_not_break_hub(hub, tmp_path):
    service, config = hub
    root = tmp_path / "existing"
    root.mkdir()
    project_id = service.add_project(str(root))["project_id"]
    project = service.project(project_id)
    original_evidence = project.application.authority_context["evidence_root"]
    _seed_record(project, target="old-cluster", cpu=3)
    service.close()
    # Catalog discovery reads the existing original authority and reconstructs
    # this root's defaults without importing defaults from another project.
    restarted = build_service(config)
    restored = restarted.project(project_id)
    assert restored.application.authority_context["evidence_root"] == original_evidence
    assert restored.defaults["target"] == "old-cluster" and restored.defaults["resources"] == {"ntasks": 3}
    root.rename(tmp_path / "moved-existing")
    restarted.discover_projects()
    listing = restarted.project_summaries()
    assert listing[0]["availability"] == "unavailable"
    assert restarted.default_project_id() is None
    assert restarted.task_overview()["project_errors"][0]["project_id"] == project_id
    assert not root.exists()
    restarted.close()


def test_retired_development_rows_no_longer_pollute_live_hub_errors(hub, tmp_path, monkeypatch):
    from chem_compute_ops import workbench_catalog

    service, _ = hub
    temporary = tmp_path / "system-temp"
    temporary.mkdir()
    monkeypatch.setattr(workbench_catalog.tempfile, "gettempdir", lambda: str(temporary))
    stale = temporary / "pytest-of-user" / "pytest-10" / "test_removed" / "project"
    stale_development = service.evidence_root / "weas-upgrade-retired" / "project"
    missing_user_project = tmp_path / "research" / "unmounted"
    for index, root in enumerate([stale, stale_development, missing_user_project]):
        identifier = f"project.{index}"
        service._catalog_rows[identifier] = {
            "id": identifier, "project_id": identifier, "root": str(root), "name": root.name,
            "availability": "unavailable", "error": "project_directory_missing",
        }
    assert [row["root"] for row in service.project_summaries()] == [str(missing_user_project)]
    overview = service.task_overview()
    assert overview["tasks"] == []
    assert overview["project_errors"] == [{
        "project_id": "project.2", "project_root": str(missing_user_project),
        "error": "project_directory_missing",
    }]
    assert len(service._catalog_rows) == 3
    service.close()


def test_catalog_registration_from_another_client_is_discovered_live(hub, tmp_path):
    from chem_compute_cli.workbench import build_project
    from chem_compute_ops.workbench_catalog import register_project

    service, config = hub
    root = tmp_path / "agent-project"
    root.mkdir()
    external = build_project(root, configuration=config)
    register_project(external.application.durable_store, root, Path(external.application.authority_context["evidence_root"]))
    service.discover_projects()
    assert service.project(external.id).root == root
    assert any(event["event"] == "projects.updated" for event in service.events)
    service.close()


def test_factory_mounts_more_than_a_thousand_tasks_using_project_bound_pages(hub, tmp_path, monkeypatch):
    from chem_compute_cli.workbench import build_project

    service, config = hub
    root = tmp_path / "large-history"
    root.mkdir()
    project_id = service.add_project(str(root))["project_id"]
    project = service.project(project_id)
    original = project.application.durable_store
    prefix = hashlib.sha256(str(root).encode()).hexdigest() + ":"
    records = [SimpleNamespace(key=DurableStateKey(scope="daily_task", entity_id=prefix + f"task-{index:05}"),
        payload={"task_id": f"task-{index}", "record": {"context": {"target": f"target-{index}"}}},
        recorded_at=datetime(2026, 1, 1, tzinfo=UTC).replace(microsecond=index)) for index in range(1005)]

    class Store:
        def read_scope_page(self, scope, *, after_entity_id, limit):
            assert scope == "daily_task"
            return [record for record in records if record.key.entity_id > after_entity_id][:limit]

        def read(self, key):
            return original.read(key)

        def compare_and_set(self, *args, **kwargs):
            return original.compare_and_set(*args, **kwargs)

    monkeypatch.setattr("chem_compute_ops.project_application._task_authority_store", lambda *a, **k: Store())
    rebuilt = build_project(root, configuration=config,
        catalog_entry={"evidence_root": project.application.authority_context["evidence_root"]})
    assert rebuilt.defaults["target"] == "target-1004"
    assert "target" not in rebuilt.application.configuration
    service.close()


def test_overview_pages_beyond_one_thousand_and_reports_a_bounded_partial_result(hub, tmp_path):
    service, _ = hub
    root = tmp_path / "large-project"
    root.mkdir()
    project_id = service.add_project(str(root))["project_id"]
    prefix = hashlib.sha256(str(root).encode()).hexdigest() + ":"
    records = [SimpleNamespace(key=DurableStateKey(scope="daily_task", entity_id=prefix + f"task-{index:05}"),
        payload={"task_id": f"task-{index}", "status": "prepared"}, recorded_at=datetime.now(UTC)) for index in range(1005)]

    class Pages:
        def read_scope_page(self, scope, *, after_entity_id, limit):
            assert scope == "daily_task"
            return [record for record in records if record.key.entity_id > after_entity_id][:limit]

        def read_scope(self, *args, **kwargs):
            pytest.fail("overview used capped whole-project reader")

        def read(self, _key):
            return None

    service.operations[project_id].store = Pages()
    overview = service.task_overview()
    assert len(overview["tasks"]) == 1005 and overview["project_errors"] == []
    bounded = service.task_overview(limit_per_project=10)
    assert len(bounded["tasks"]) == 10
    assert bounded["project_errors"][0]["error"] == "project_task_overview_truncated_at_10"
    service.close()


@pytest.mark.parametrize("action", ["status", "collect", "cancel"])
def test_existing_task_binding_wins_over_later_project_defaults(hub, tmp_path, monkeypatch, action):
    from chem_compute_ops.project_task_store import hydrate_task

    service, _ = hub
    root = tmp_path / "many-targets"
    root.mkdir()
    project_id = service.add_project(str(root))["project_id"]
    project = service.project(project_id)
    _seed_record(project, target="old-task-target", cpu=2)
    project.defaults.update(target="new-task-target", resources={"ntasks": 32},
                            project_lease_path="/new-project-profile.lease.yaml")
    # restore_profile may populate application configuration as well. Those
    # values must never route an older recorded task to another cluster/lease.
    project.application.configuration.update(project.defaults)
    observed = []

    def invoke(current_action, arguments):
        assert current_action == action
        hydrated, _ = hydrate_task({**project.application.configuration, **arguments})
        observed.append(hydrated)
        return {"status": "ok"}

    monkeypatch.setattr(project.application, "call", invoke)
    service.call(project, action, {"task_id": "same-task"})
    assert observed[0]["target"] == "old-task-target"
    assert observed[0]["resources"] == {"ntasks": 2}
    assert observed[0]["project_lease_path"] is None
    assert service.arguments(project, {"task_id": "brand-new"})["target"] == "new-task-target"
    service.close()


def test_prepared_task_listing_keeps_checked_context_after_project_profile_changes(hub, tmp_path):
    service, _ = hub
    root = tmp_path / "prepared-project"
    root.mkdir()
    (root / "h2.gjf").write_text("%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nH2\n\n0 1\nH 0.0 0.0 0.0\nH 0.0 0.0 0.8\n\n")
    project_id = service.add_project(str(root))["project_id"]
    project = service.project(project_id)
    project.defaults.update(backend="remote", target="old-target", remote_root="/fixture/old",
        resources={"ntasks": 1, "nodes": 1, "mem": "1GB", "partition": "test", "walltime": "00:01:00"})
    prepared = service.call(project, "prepare", {"task_id": "h2", "engine": "gaussian",
        "input_file": "h2.gjf", "execute": True})
    assert prepared["status"] == "prepared", prepared.get("blockers")
    assert prepared["can_submit"] is True
    before = project.application.task("h2")
    project.defaults.update(target="new-target", resources={"ntasks": 32, "mem": "64GB"})
    project.application.configuration.update(project.defaults)
    listing = service.call(project, "tasks", {"view": "full"})
    row = listing["tasks"][0]
    assert row["can_submit"] is True and row["check_stale"] is False
    assert row["context"]["target"] == "old-target"
    assert project.application.task("h2") == before
    service.close()


def test_factory_preserves_flat_original_evidence_and_ignores_other_host_ticket_root(hub, tmp_path, monkeypatch):
    from chem_compute_cli.workbench import build_project
    from chem_compute_ops.project_application import ProjectApplication
    from chem_compute_ops.workbench_catalog import register_project

    service, config = hub
    root = tmp_path / "legacy-project"
    root.mkdir()
    legacy = tmp_path / "flat-original-evidence"
    legacy.mkdir()
    application = ProjectApplication(root, configuration={"evidence_root": str(legacy),
        "ticket_root": str(legacy / "authorization_tickets")})
    project = SimpleNamespace(root=root, application=application)
    _seed_record(project, target="legacy-target", cpu=2)
    row = register_project(application.durable_store, root, legacy)
    old_task = application.task("same-task")
    other_ticket_root = tmp_path / "another-project-tickets"
    other_ticket_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(other_ticket_root))
    mounted = build_project(root, configuration=config, catalog_entry=row)
    assert Path(mounted.application.authority_context["evidence_root"]) == legacy
    assert mounted.application.durable_store.database_path == legacy / "daily-tasks/authority.sqlite3"
    assert mounted.application.task("same-task") == old_task
    assert mounted.defaults["ticket_root"] == str(legacy / "authorization_tickets")
    assert list(other_ticket_root.iterdir()) == []
    service.close()


@pytest.mark.parametrize("retry_trigger", ["backoff_expired", "evidence_path_changed"])
def test_discovery_retries_transient_factory_failure_without_service_restart(hub, tmp_path, monkeypatch, retry_trigger):
    service, config = hub
    root = tmp_path / "temporarily-unavailable"
    root.mkdir()
    digest = hashlib.sha256(str(root).encode()).hexdigest()
    evidence = Path(config["evidence_root"]) / "projects" / digest[:16]
    evidence.mkdir(parents=True)
    project_id = "project." + digest[:24]
    row = {"id": project_id, "project_id": project_id, "root": str(root), "project_root": str(root),
           "name": root.name, "evidence_root": str(evidence), "availability": "available", "error": None}
    clock, attempts = [100.0], []
    original_factory = service.project_factory

    def factory(entry):
        attempts.append(entry["root"])
        if len(attempts) == 1:
            raise RuntimeError("temporary_authority_connection_failure")
        return original_factory(entry)

    monkeypatch.setattr("chem_compute_ops.workbench_service.time.monotonic", lambda: clock[0])
    service.project_factory = factory
    service.project_discovery = lambda: [dict(row)]
    service.discover_projects()
    assert len(attempts) == 1
    assert service.project_summary(project_id)["error"] == "temporary_authority_connection_failure"
    assert service.project_snapshot() == ()
    clock[0] = 129.9
    service.discover_projects()
    assert len(attempts) == 1
    assert service.project_summary(project_id)["availability"] == "unavailable"
    if retry_trigger == "backoff_expired":
        clock[0] = 130.0
    else:
        changed = tmp_path / "restored-evidence"
        changed.mkdir()
        row["evidence_root"] = str(changed)
    service.discover_projects()
    assert len(attempts) == 2
    assert service.project(project_id).root == root
    assert service.project_summary(project_id)["availability"] == "available"
    assert service.project_summary(project_id)["error"] is None
    assert project_id not in service._mount_failures
    service.close()
