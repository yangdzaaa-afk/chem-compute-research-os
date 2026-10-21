from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from chem_compute_cli.main import app
from chem_compute_cli.project_client import call_project_action
from typer.testing import CliRunner


def test_project_cli_calls_installed_facade_without_development_import(monkeypatch, tmp_path):
    import chem_compute_cli.project_client as client

    captured = []
    monkeypatch.setattr(
        client,
        "call_project_action",
        lambda action, args, **kwargs: captured.append((action, args)) or {"status": "planned"},
    )
    path = tmp_path / "request.json"
    path.write_text('{"project_root":"/explicit/project","task_id":"one"}')
    result = CliRunner().invoke(app, ["project", "status", "--request", str(path)])
    assert result.exit_code == 0, result.output
    assert captured[0][0] == "status" and captured[0][1]["task_id"] == "one"


@pytest.mark.parametrize(
    "action", ["status", "batch", "workflow", "recover", "advance", "vasp_assess"]
)
def test_project_client_keeps_current_virtualenv_interpreter_and_routes_installed_runtime(
    monkeypatch, tmp_path, action
):
    import chem_compute_cli.project_client as client

    root = tmp_path / "manager"
    root.mkdir()
    python = tmp_path / "python"
    python.write_text("test")
    (root / "launch_active.py").write_text("test")
    (root / "active-release.json").write_text(
        json.dumps({"current": {"python": str(python), "release": str(tmp_path / "release")}})
    )

    def run(command, **kwargs):
        assert command[0] == str(python) and command[1] == "-I"
        configuration = json.loads(command[-1])
        assert configuration["args"][1] == str(root / "launch_active.py")
        request = json.loads(kwargs["input"])
        assert request["action"] == action
        return SimpleNamespace(returncode=0, stdout='{"status":"planned"}', stderr="")

    monkeypatch.setattr(client.subprocess, "run", run)
    assert call_project_action(action, {"task_id": "one"}, manager_root=root)["status"] == "planned"
