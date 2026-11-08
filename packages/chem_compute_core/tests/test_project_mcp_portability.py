from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "mcp"))


def test_runtime_does_not_require_developer_directory_markers(monkeypatch: Any) -> None:
    import chem_mcp_shared as shared

    monkeypatch.delenv("CHEM_COMPUTE_RUNTIME_ROOT", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_HOME", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_MAIN_PYTHON", raising=False)
    assert shared._local_runtime_root() == Path(sys.prefix).resolve()


@pytest.mark.parametrize(
    "platform, expected", [("nt", "Scripts/python.exe"), ("posix", "bin/python")]
)
def test_optional_environment_python_layout(platform: str, expected: str) -> None:
    import chem_mcp_shared as shared

    assert (
        shared.environment_python(Path("optional"), platform=platform)
        == Path("optional") / expected
    )


@pytest.mark.parametrize("explicit", [True, False])
def test_source_and_install_roots_are_never_projects(
    monkeypatch: Any, tmp_path: Path, explicit: bool
) -> None:
    from servers import authorization

    install = tmp_path / "installed"
    child = install / "child"
    child.mkdir(parents=True)
    monkeypatch.setenv("CHEM_COMPUTE_INSTALL_ROOT", str(install))
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(child)
    for path in (ROOT, child):
        if not explicit:
            monkeypatch.chdir(path)
        with pytest.raises(authorization.AuthorizationTicketRootPolicyError):
            authorization.resolve_project_root(str(path) if explicit else None)


def test_missing_remote_configuration_refuses_target_and_root(monkeypatch: Any) -> None:
    import chem_mcp_shared as shared

    monkeypatch.setattr(shared, "REMOTE_DEFAULT_TARGET", "")
    monkeypatch.setattr(shared, "REMOTE_TARGET_ALIASES", {"default": ""})
    with pytest.raises(ValueError, match="CHEM_REMOTE_SSH_TARGET"):
        shared.normalize_remote_target(None)
    with pytest.raises(ValueError, match="CHEM_REMOTE_SSH_TARGET"):
        shared.normalize_remote_target("default")
    assert shared.normalize_remote_target("explicit-host") == "explicit-host"
    assert shared.remote_read_path_blocker("/anything", remote_root="") is not None


def clean_environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("CHEM_")}


def test_command_override_is_explicit_and_invalid_override_is_reported(monkeypatch: Any) -> None:
    import chem_mcp_server as router
    import chem_mcp_shared as shared

    monkeypatch.setenv("CHEM_COMPUTE_COMMAND_SSH", "/explicit/ssh")
    monkeypatch.setattr(
        shared.shutil, "which", lambda value: value if value == "/explicit/ssh" else None
    )
    assert router.local_command_path("ssh") == shared.local_command_path("ssh") == "/explicit/ssh"
    monkeypatch.setenv("CHEM_COMPUTE_COMMAND_SSH", "/missing/ssh")
    with pytest.raises(ValueError, match="configured_command_not_found"):
        shared.local_command_path("ssh")


def test_installer_rejects_existing_and_source_destinations(tmp_path: Path) -> None:
    installer = importlib.import_module("install_portable_mcp")
    with pytest.raises(ValueError, match="must_be_new"):
        installer.install(tmp_path)
    with pytest.raises(ValueError, match="outside_source"):
        installer.install(ROOT / "must-not-create-portable-install")


def test_missing_mlip_configuration_cannot_start_transport(monkeypatch: Any) -> None:
    from servers import mlip

    monkeypatch.setattr(mlip, "REMOTE_RUNTIME_ROOT", "")
    monkeypatch.setattr(mlip, "REMOTE_MLIP_ROOT", "")
    monkeypatch.setattr(
        mlip, "run_remote_process", lambda **_kwargs: pytest.fail("transport invoked")
    )
    result = mlip._run_mlip_remote_command(
        arguments={},
        remote_command="true",
        timeout_seconds=1,
        tool_id="mlip_probe",
        side_effect_level="P0_readonly",
        selection=None,
    )
    assert result["failure_class"] == "remote_runtime_not_configured"


def test_installed_launcher_is_relocatable(tmp_path: Path) -> None:
    import subprocess

    from _mcp_test_helpers import initialize_mcp, mcp_request

    installer = importlib.import_module("install_portable_mcp")
    initial = tmp_path / "initial install"
    installer.install(initial)
    moved = tmp_path / "relocated install"
    initial.rename(moved)
    project = tmp_path / "real project"
    project.mkdir()
    env = clean_environment()
    env.pop("PYTHONPATH", None)
    inspection = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import runpy,sys,json; launch=runpy.run_path; runpy.run_path=lambda *a,**k:None; launch(sys.argv[1]); import chem_mcp_shared,chem_compute_core; print(json.dumps([chem_mcp_shared.__file__,chem_compute_core.__file__]))",
            str(moved / "launch.py"),
        ],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    import json

    assert all(Path(path).is_relative_to(moved) for path in json.loads(inspection.stdout))
    process = subprocess.Popen(
        [sys.executable, "-I", str(moved / "launch.py"), "--server", "compute"],
        cwd=project,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        response = initialize_mcp(process)
        assert "serverInfo" in response["result"]
        response = mcp_request(
            process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        )
        assert response["result"]["tools"]
        assert not (project / ".chem-compute").exists()
        assert not (moved / "design").exists()
        assert str(ROOT) not in (moved / "launch.py").read_text()
    finally:
        process.kill()
        process.communicate(timeout=10)


def test_install_manifest_catches_tampering_and_ships_daily_assets(tmp_path: Path) -> None:
    import json
    import subprocess

    installer = importlib.import_module("install_portable_mcp")
    root = installer.install(tmp_path / "auditable-install")
    manifest = json.loads((root / "install-manifest.json").read_text())
    assert manifest["package_versions"]["chem-compute-core"]
    assert (root / "docs/MCP_DAILY_USE.md").is_file()
    assert (root / "skills/chem-real-compute-orchestration/SKILL.md").is_file()
    assert (root / "skills/vasp-calculation-brain/SKILL.md").is_file()
    assert (root / "skills/vasp-calculation-brain/references/execution-authorization.md").is_file()
    assert (root / "skills/vasp-calculation-brain/index/vasp_knowledge.sqlite3").is_file()
    assert not (root / "prompts").exists()
    assert "--hash=sha256:" in (root / "requirements.txt").read_text()
    assert "mcp>=1.28.0,<2" in (root / "requirements.in").read_text()
    command = [sys.executable, "-I", str(root / "launch.py"), "--verify-install"]
    verified = subprocess.run(command, text=True, capture_output=True, check=True)
    assert json.loads(verified.stdout)["status"] == "ok"
    (root / "tools/mcp/chem_mcp_server.py").write_text("tampered")
    failed = subprocess.run(command, text=True, capture_output=True, check=False)
    assert failed.returncode != 0
    assert "installation_integrity_failed" in failed.stderr


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_plan_uses_project_entrypoints_without_research_packets(mode):
    from test_project_mcp_router import load_chem_mcp_server

    router = load_chem_mcp_server()
    result = router.chem_compute_real_run_plan({"engine": "vasp", "execution_mode": mode})
    assert [step["step"] for step in result["steps"]] == [
        "prepare",
        "submit",
        "status",
        "collect",
        "analyze",
    ]
    assert all(step["tool"].startswith("chem_compute_project_") for step in result["steps"])
    assert not result["side_effects_executed"]
