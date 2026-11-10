from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from chem_compute_ops.workbench_runtime import (
    ProjectionFileStore,
    ProjectionReadError,
    WorkbenchServer,
)


def _write_projection(path: Path, *, state: str = "live") -> None:
    path.write_text(
        json.dumps(
            {
                "workspace_id": "workspace.test",
                "title": "测试工作台",
                "projection_state": state,
                "qualification_ceiling": "engineering_validation",
                "updated_at": "2026-10-25T00:00:00Z",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _get(url: str) -> tuple[int, dict[str, object]]:
    with urllib.request.urlopen(url, timeout=2) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def test_projection_store_validates_and_fingerprints_changes(tmp_path: Path) -> None:
    path = tmp_path / "projection.json"
    _write_projection(path)
    store = ProjectionFileStore(path)

    first = store.read()
    _write_projection(path, state="stale")
    second = store.read()

    assert first.projection.projection_state == "live"
    assert second.projection.projection_state == "stale"
    assert first.fingerprint != second.fingerprint


def test_projection_store_rejects_missing_or_symlink_file(tmp_path: Path) -> None:
    path = tmp_path / "projection.json"
    store = ProjectionFileStore(path)
    with pytest.raises(ProjectionReadError, match="projection_file_missing"):
        store.read()
    target = tmp_path / "target.json"
    _write_projection(target)
    path.symlink_to(target)
    with pytest.raises(ProjectionReadError, match="projection_file_not_regular"):
        store.read()


def test_loopback_server_exposes_health_projection_and_figure_capabilities(tmp_path: Path) -> None:
    projection = tmp_path / "projection.json"
    _write_projection(projection)
    with WorkbenchServer(projection, port=0).start() as server:
        status, health = _get(server.url + "health")
        assert status == 200
        assert health["read_only"] is True
        assert health["authoritative_state"] is False
        status, payload = _get(server.url + "projection.json")
        assert status == 200
        assert payload["projection_state"] == "live"
        status, capabilities = _get(server.url + "figure-capabilities")
        assert status == 200
        assert capabilities["extensible"] is True
        assert any(item["figure_type"] == "dos" for item in capabilities["capabilities"])


def test_project_catalog_marks_empty_projection_without_calling_it_healthy(tmp_path: Path) -> None:
    projection = tmp_path / "projection.json"
    _write_projection(projection)
    with WorkbenchServer(projection, port=0).start() as server:
        status, catalog = _get(server.url + "projects")
    assert status == 200
    item = catalog["projects"][0]
    assert item["empty"] is True
    assert item["source_mode"] == "workbench.projection"
    assert item["result_state"] in {"unavailable", "needs_review"}
    assert item["result_state"] != "completed"
    assert item["qualification_ceiling"] == "engineering_validation"


def test_server_rejects_non_loopback_binding(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        WorkbenchServer(tmp_path / "projection.json", host="0.0.0.0")


def test_static_root_is_confined(tmp_path: Path) -> None:
    projection = tmp_path / "projection.json"
    _write_projection(projection)
    static_root = tmp_path / "static"
    static_root.mkdir()
    (static_root / "index.html").write_text("ok", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    with WorkbenchServer(projection, static_root=static_root, port=0).start() as server:
        with urllib.request.urlopen(server.url, timeout=2) as response:
            assert response.read() == b"ok"
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(server.url + "../secret.txt", timeout=2)
        assert error.value.code == 404


def test_events_emit_when_projection_changes(tmp_path: Path) -> None:
    projection = tmp_path / "projection.json"
    _write_projection(projection)
    with WorkbenchServer(
        projection,
        port=0,
        event_timeout_seconds=2,
        poll_interval_seconds=0.02,
    ).start() as server:
        host, port = server.address
        connection = http.client.HTTPConnection(host, port, timeout=2)
        connection.request("GET", "/events")
        response = connection.getresponse()
        assert response.status == 200
        assert response.readline().decode("utf-8").startswith("event: projection.updated")
        _write_projection(projection, state="stale")
        lines: list[str] = []
        for _ in range(8):
            line = response.readline().decode("utf-8")
            lines.append(line)
            if line.startswith("event: projection.updated"):
                break
        connection.close()
        assert lines[-1].startswith("event: projection.updated")
