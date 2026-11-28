from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_ops.project_field_store import ProjectFieldStore
from chem_compute_ops.project_file_store import ProjectFileStore
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.workbench_api import create_workbench_app
from chem_compute_ops.workbench_service import OperationStore, WorkbenchProject, WorkbenchService
from starlette.testclient import TestClient


class Application:
    def __init__(self):
        self.calls = []
        self.gate = threading.Event()

    def call(self, action, arguments):
        self.calls.append((action, arguments))
        if action == "tasks":
            return {"status": "ok", "tasks": [], "view": arguments["view"]}
        if action == "submit":
            self.gate.wait(3)
        return {"status": "ok", "action": action, "task_id": arguments["task_id"]}


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "INCAR").write_text("ENCUT = 400\n")
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    static = tmp_path / "static"
    static.mkdir()
    (static / "workbench.html").write_text("<!doctype html><title>workbench</title>")
    backend = SqliteDurableStateStore(database_path=evidence / "authority.sqlite3")
    files = ProjectFileStore(root, evidence, durable_store=backend)
    application = Application()
    project = WorkbenchProject(root, files, application)
    service = WorkbenchService(
        [project],
        stores={project.id: backend},
        evidence_root=evidence,
        static_root=static,
        poll_seconds=0.2,
    )
    return service, project, application


def test_http_cas_uses_loaded_hash_and_rejects_cross_site(setup):
    service, project, _ = setup
    url = f"/api/projects/{project.id}/contents/INCAR"
    with TestClient(create_workbench_app(service), base_url="http://127.0.0.1") as client:
        original = client.get(url).json()
        result = client.put(
            url,
            json={
                "type": "file",
                "format": "text",
                "content": "ENCUT=500\n",
                "base_sha256": original["hash"],
            },
        )
        assert result.status_code == 200
        assert (project.root / "INCAR").read_text() == "ENCUT=500\n"
        # A metadata GET between edits must not authorize replacing the new disk version.
        client.get(url + "?content=0")
        stale = client.put(
            url,
            json={
                "type": "file",
                "format": "text",
                "content": "ENCUT=600\n",
                "base_sha256": original["hash"],
            },
        )
        assert stale.status_code == 409
        assert (project.root / "INCAR").read_text() == "ENCUT=500\n"
        assert (
            client.put(url, headers={"Origin": "https://unrelated.example"}, json={}).status_code
            == 403
        )
        assert client.get("/api/projects", headers={"Host": "unrelated.example"}).status_code == 403
        assert client.get("/api/projects/unknown/contents/INCAR").status_code == 404
        assert client.get("/").status_code == 200
        assert client.get(f"/api/projects/{project.id}/tasks/").status_code == 200
        assert client.get(f"/api/projects/{project.id}/config/").status_code == 200


@pytest.mark.parametrize("age_seconds, expected_stale", [(0, False), (600, True)])
def test_scheduler_sample_freshness_is_not_identity_or_monitor_success(setup, age_seconds, expected_stale):
    service, project, application = setup
    observed_at = (datetime.now(UTC) - timedelta(seconds=age_seconds)).isoformat()
    task = {"task_id": "historical", "scheduler": {
        "state": "OUT_OF_MEMORY", "query_status": "unverified", "identity_verified": False,
        "observed_at": observed_at, "stale": True,
        "diagnostics": [{"failure_class": "scheduler_submission_identity_not_bound"}],
    }}
    application.call = lambda action, arguments: {"tasks": [task]} if action == "tasks" else {}
    store = service.operations[project.id].store
    store.compare_and_set(DurableStateWriteRequest(
        key=DurableStateKey(scope="workbench_monitor", entity_id=project.id + ":historical"),
        schema_ref="chem_compute.workbench.monitor.v1", expected_revision=0,
        payload={"stale": True, "status": "observing", "last_attempt_at": observed_at,
                 "error": ["scheduler_submission_identity_not_bound"]},
        recorded_at=datetime.now(UTC),
    ))
    with TestClient(create_workbench_app(service), base_url="http://127.0.0.1") as client:
        response = client.get(f"/api/projects/{project.id}/tasks/")
    returned = response.json()["tasks"][0]
    assert returned["scheduler"]["stale"] is expected_stale
    assert returned["scheduler"]["query_status"] == "unverified"
    assert returned["scheduler"]["identity_verified"] is False
    assert returned["monitor"]["stale"] is True


def test_field_route_is_derived_read_only_and_does_not_use_contents_limit(setup):
    service, project, _ = setup
    raw = b"field data larger than the text limit"
    (project.root / "density.cube").write_bytes(raw)
    project.files.max_file_bytes = 8

    class Registry:
        def read_field(self, path, stream, **options):
            import hashlib

            data = stream.read()
            return {"source_sha256": hashlib.sha256(data).hexdigest(), "values": [1.0]}

    project.fields = ProjectFieldStore(project.files, Registry())
    url = f"/api/projects/{project.id}/fields/density.cube"
    with TestClient(create_workbench_app(service), base_url="http://127.0.0.1") as client:
        assert client.get(url).status_code == 405
        response = client.post(url, json={"max_points": 1})
        assert response.status_code == 200 and response.json()["values"] == [1.0]
        assert response.json()["cache"]["hit"] is False
        assert client.post(url, json={"max_points": 1}).json()["cache"]["hit"] is True
    assert (project.root / "density.cube").read_bytes() == raw
    assert project.files.list_revisions("density.cube") == []


def test_operations_outlive_request_and_survive_store_reopen(setup):
    service, project, application = setup
    prefix = f"/api/projects/{project.id}"
    with TestClient(create_workbench_app(service), base_url="http://127.0.0.1") as client:
        for action in ("prepare", "submit", "cancel", "collect", "analyze", "recover", "check"):
            assert client.get(prefix + "/tasks/example/" + action).status_code == 405
        assert not any(action == "submit" for action, _ in application.calls)
        response = client.post(
            prefix + "/tasks/example/submit", json={"arguments": {"engine": "vasp"}}
        )
        assert response.status_code == 202
        operation_id = response.json()["operation_id"]
        assert client.get("/api/operations/" + operation_id).json()["status"] in {
            "accepted",
            "running",
        }
        application.gate.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            payload = client.get("/api/operations/" + operation_id).json()
            if payload["status"] == "completed":
                break
            time.sleep(0.01)
        assert payload["status"] == "completed"
        assert payload["result"]["task_id"] == "example"
        assert (
            next(args for action, args in application.calls if action == "submit")["execute"]
            is True
        )
        reopened = OperationStore(service.operations[project.id].store, project.id)
        assert reopened.get(operation_id)["result"] == payload["result"]
        assert client.get(prefix + "/tasks/example/history").json()["view"] == "history"
        assert (
            client.post(
                prefix + "/tasks/example/prepare",
                json={
                    "arguments": {
                        "project_root": "/tmp/other-project",
                    }
                },
            ).status_code
            == 400
        )
        assert (
            client.post(
                prefix + "/tasks/example/prepare",
                json={
                    "arguments": {
                        "input_file": "/tmp/outside.gjf",
                    }
                },
            ).status_code
            == 400
        )


def test_restart_marks_unknown_submit_and_does_not_resubmit(setup):
    service, project, application = setup
    operation_id = "a" * 32
    store = service.operations[project.id]
    store.update(operation_id, status="running", action="submit", task_id="uncertain")
    store.recover()
    payload = store.get(operation_id)
    assert payload["status"] == "uncertain"
    assert payload["error"]["reconcile_required"] is True
    assert not application.calls
    service.close()


def test_sse_cursor_gap_requests_snapshot_and_keeps_project_identity(setup):
    service, project, _ = setup
    initial = service.event_snapshot(None)[0]
    service.emit("file.changed", {"project_id": project.id, "path": "INCAR", "hash": "new"})
    event = service.event_snapshot(initial["id"])[0]
    assert event["data"]["project_id"] == project.id
    assert event["event"] == "file.changed"
    for _ in range(513):
        service.emit("task.updated", {"project_id": project.id})
    assert service.event_snapshot(initial["id"])[0]["event"] == "snapshot"
    assert service.event_snapshot("previous-instance:1")[0]["event"] == "snapshot"
    service.close()
