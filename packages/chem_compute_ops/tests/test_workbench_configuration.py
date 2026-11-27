from __future__ import annotations

from types import SimpleNamespace

from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.workbench_service import OperationStore

from chem_compute_ops import workbench_configuration as configuration


def test_select_existing_scope_persists_new_binding_without_rewriting_lease(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    lease_path = evidence / "existing.lease.yaml"
    original = "target: example-cluster\nremote_root: /user/test/project\n"
    lease_path.write_text(original)
    store = SqliteDurableStateStore(database_path=evidence / "authority.sqlite3")
    project = SimpleNamespace(
        id="project.test", root=root, defaults={}, application=SimpleNamespace(configuration={})
    )
    events = []
    service = SimpleNamespace(
        evidence_root=evidence,
        operations={project.id: OperationStore(store, project.id)},
        emit=lambda event, value: events.append((event, value)),
    )
    checks = []

    def check(arguments):
        checks.append(arguments)
        return {"status": "authorized", "lease_path": str(lease_path), "lease_id": "existing"}

    monkeypatch.setattr(configuration, "authorization_check_project_lease", check)
    receipt = configuration.configure_project(
        service,
        project,
        "select",
        {
            "lease_id": "existing",
            "resources": {"nodes": 1, "ntasks": 1},
        },
    )
    assert receipt["status"] == "ok"
    assert project.defaults["project_lease_path"] == str(lease_path)
    assert "project_lease_path" not in receipt["profile"]
    assert project.application.configuration["target"] == "example-cluster"
    assert lease_path.read_text() == original
    assert checks[0]["project_root"] == str(root)
    restarted = SimpleNamespace(
        id=project.id, root=root, defaults={}, application=SimpleNamespace(configuration={})
    )
    configuration.restore_profile(service, restarted)
    assert restarted.defaults == project.defaults
    assert events[0][0] == "project.updated"


def test_connection_probe_uses_only_fixed_read_only_command(tmp_path, monkeypatch):
    project = SimpleNamespace(
        root=tmp_path, defaults={"target": "selected-cluster"}, application=SimpleNamespace()
    )
    service = SimpleNamespace(evidence_root=tmp_path)
    calls = []
    monkeypatch.setattr(
        configuration,
        "run_remote_process",
        lambda **kwargs: (
            calls.append(kwargs)
            or {"status": "completed", "return_code": 0, "stdout": "test-user\n"}
        ),
    )
    result = configuration.configure_project(service, project, "probe", {"command": "ignored"})
    assert result["status"] == "ok"
    assert calls[0]["remote_command"] == "id -un; pwd"
    assert calls[0]["target"] == "selected-cluster"
