"""A project choice must scope every read, including reports and notifications."""

import http.client
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from chem_compute_ops.workbench_runtime import WorkbenchServer


def projection(path, title, *, state="live"):
    path.write_text(
        json.dumps(
            {
                "workspace_id": "same-id-on-purpose",
                "title": title,
                "projection_state": state,
                "tasks": [{"task_id": "same-task", "title": title, "status": "running"}],
            }
        )
    )


def get(url):
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.loads(response.read())


def test_catalog_scopes_identical_workspace_and_task_ids_without_paths(tmp_path):
    first, second, missing = [tmp_path / name for name in ("a.json", "b.json", "missing.json")]
    projection(first, "Project A")
    projection(second, "Project B")
    with WorkbenchServer(first, additional_projections=[second, missing]) as server:
        catalog = get(server.url + "projects")
        assert catalog["schema_version"] == "chem_compute.ops.workbench_projects.v1"
        assert str(tmp_path) not in json.dumps(catalog)
        a, b, absent = catalog["projects"]
        assert a["project_id"] != b["project_id"]
        assert a["running_tasks"] == 1
        assert absent["status"] == "unavailable"
        assert (
            get(server.url + "projection.json?project=" + a["project_id"])["title"] == "Project A"
        )
        assert (
            get(server.url + "projection.json?project=" + b["project_id"])["title"] == "Project B"
        )
        assert get(server.url + "projection.json")["title"] == "Project A"
        projection(second, "Project B updated")
        assert get(server.url + "projects")["projects"][1]["title"] == "Project B updated"


@pytest.mark.parametrize("route", ["projection.json", "events", "report.html", "health"])
@pytest.mark.parametrize(
    "query", ["project=unknown", "project=", "project=a&project=b", "project=../../secret"]
)
def test_bad_project_never_falls_back_to_first(tmp_path, route, query):
    first = tmp_path / "a.json"
    projection(first, "must not leak")
    with WorkbenchServer(first) as server:
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(server.url + route + "?" + query, timeout=2)
        assert error.value.code == 404
        assert b"must not leak" not in error.value.read()


def test_project_configuration_rejects_duplicates_and_unbounded_list(tmp_path):
    with pytest.raises(ValueError, match="duplicate"):
        WorkbenchServer(tmp_path / "a", additional_projections=[tmp_path / "a"])
    with pytest.raises(ValueError, match="32"):
        WorkbenchServer(
            tmp_path / "a", additional_projections=[tmp_path / str(i) for i in range(32)]
        )


def test_events_distinguish_inactive_project_change(tmp_path):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    projection(first, "A")
    projection(second, "B")
    with WorkbenchServer(
        first, additional_projections=[second], event_timeout_seconds=2, poll_interval_seconds=0.01
    ) as server:
        ids = get(server.url + "projects")["projects"]
        connection = http.client.HTTPConnection(*server.address, timeout=3)
        connection.request("GET", "/events?project=" + ids[0]["project_id"])
        response = connection.getresponse()
        assert response.status == 200
        assert response.readline().startswith(b"event: projection.updated")
        response.readline()
        response.readline()
        projection(second, "B changed")
        found = False
        for _ in range(30):
            line = response.readline()
            if line.startswith(b"event: projects.updated"):
                found = True
                break
            assert not line.startswith(b"event: projection.updated")
        connection.close()
        assert found


def test_report_uses_selected_project_only(tmp_path):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    projection(first, "UNIQUE_PROJECT_A")
    projection(second, "UNIQUE_PROJECT_B")
    static = Path(__file__).resolve().parents[3] / "apps/research_workbench"
    with WorkbenchServer(first, additional_projections=[second], static_root=static) as server:
        b = get(server.url + "projects")["projects"][1]["project_id"]
        with urllib.request.urlopen(server.url + "report.html?project=" + b, timeout=3) as response:
            report = response.read()
        assert b"UNIQUE_PROJECT_B" in report
        assert b"UNIQUE_PROJECT_A" not in report


@pytest.mark.parametrize("fault", ["missing", "corrupt"])
def test_broken_selected_project_keeps_other_project_available(tmp_path, fault):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    projection(first, "A")
    if fault == "corrupt":
        second.write_text("not JSON")
    with WorkbenchServer(first, additional_projections=[second]) as server:
        a, b = get(server.url + "projects")["projects"]
        with pytest.raises(urllib.error.HTTPError):
            get(server.url + "projection.json?project=" + b["project_id"])
        assert get(server.url + "projection.json?project=" + a["project_id"])["title"] == "A"
        projection(second, "B repaired")
        assert get(server.url + "projects")["projects"][1]["status"] == "live"
        assert (
            get(server.url + "projection.json?project=" + b["project_id"])["title"] == "B repaired"
        )


def test_project_ids_survive_restart_and_reordered_configuration(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    projection(a, "A")
    projection(b, "B")
    with WorkbenchServer(a, additional_projections=[b]) as server:
        initial = {
            item["title"]: item["project_id"] for item in get(server.url + "projects")["projects"]
        }
    with WorkbenchServer(b, additional_projections=[a]) as server:
        restarted = {
            item["title"]: item["project_id"] for item in get(server.url + "projects")["projects"]
        }
    assert initial == restarted


def test_command_line_accepts_repeated_projection_without_installation(tmp_path, monkeypatch):
    from chem_compute_ops import workbench_runtime

    captured = {}

    class Server:
        url = "http://127.0.0.1:4173/"

        def __init__(self, path, **kwargs):
            captured.update(first=path, **kwargs)
            self.httpd = self

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            captured["closed"] = True

    monkeypatch.setattr(workbench_runtime, "WorkbenchServer", Server)
    assert (
        workbench_runtime.main(
            ["--projection", str(tmp_path / "a"), "--projection", str(tmp_path / "b")]
        )
        == 0
    )
    assert captured["first"] == str(tmp_path / "a")
    assert captured["additional_projections"] == [str(tmp_path / "b")]
    assert captured["closed"]
