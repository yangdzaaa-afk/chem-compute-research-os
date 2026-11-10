from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_project_mcp_router import load_chem_mcp_server

ROOT = Path(__file__).resolve().parents[3]
MANAGER_SCRIPT = ROOT / "tools" / "mcp" / "manage_portable_mcp.py"


def _manager_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(MANAGER_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_immutable_activation_and_rollback_reverify_each_release(tmp_path):
    load_chem_mcp_server()
    installer = importlib.import_module("install_portable_mcp")
    manager = importlib.import_module("manage_portable_mcp")
    first = installer.install(tmp_path / "first")
    second = installer.install(tmp_path / "second")
    root = tmp_path / "manager"
    manager.activate(root, first, Path(sys.executable))
    manager.activate(root, second, Path(sys.executable))
    assert json.loads((root / "active-release.json").read_text())["current"]["release"] == str(
        second
    )
    manager.rollback(root)
    assert json.loads((root / "active-release.json").read_text())["current"]["release"] == str(
        first
    )
    (second / "launch.py").write_text("tamper")
    with pytest.raises(ValueError, match="verification_failed"):
        manager.activate(root, second, Path(sys.executable))
    assert json.loads((root / "active-release.json").read_text())["current"]["release"] == str(
        first
    )


def test_manager_rejects_empty_manifest_without_executing_launcher(tmp_path):
    load_chem_mcp_server()
    manager = importlib.import_module("manage_portable_mcp")
    release = tmp_path / "bad"
    release.mkdir()
    (release / "install-manifest.json").write_text('{"files":{}}')
    (release / "launch.py").write_text("raise AssertionError('must not execute')")
    assert manager.diagnose(release, Path(sys.executable))["failures"] == ["invalid_file_manifest"]
    root = tmp_path / "manager"
    root.mkdir()
    (root / "active-release.json").symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="symlink"):
        manager.activate(root, release, Path(sys.executable))
    assert not (tmp_path / "missing").exists()


def test_manager_cli_returns_json_for_missing_release_without_traceback(tmp_path):
    missing = tmp_path / "private-name" / "absent-release"
    result = _manager_cli("diagnose", "--release", str(missing))
    payload = json.loads(result.stdout)
    assert result.returncode == 2
    assert result.stderr == ""
    assert payload["schema_version"] == "chem.compute.portable_manager_error.v1"
    assert payload["status"] == "failed"
    assert payload["error_code"] == "release_not_found"
    assert payload["repair_hint"]
    assert payload["release_path_redacted"] is True
    assert str(tmp_path) not in result.stdout
    assert "Traceback" not in result.stdout


def test_manager_cli_classifies_corrupt_manifest_json(tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    (release / "install-manifest.json").write_text("{bad json", encoding="utf-8")
    result = _manager_cli("diagnose", "--release", str(release))
    payload = json.loads(result.stdout)
    assert result.returncode == 2
    assert result.stderr == ""
    assert payload["status"] == "failed"
    assert payload["error_code"] == "manifest_invalid_json"
    assert payload["repair_hint"]
    assert "Traceback" not in result.stdout


@pytest.mark.parametrize(
    ("field", "error_code"),
    [
        ("source_commit", "manifest_source_commit_missing"),
        ("source_tree_dirty", "manifest_source_tree_dirty_missing"),
    ],
)
def test_manager_classifies_missing_provenance_fields(tmp_path, field, error_code):
    release = tmp_path / "release"
    release.mkdir()
    manifest = {
        "schema_version": "chem.compute.portable-install.v1",
        "source_commit": "abc",
        "source_tree_dirty": False,
        "files": {"launch.py": {"sha256": "unused"}},
    }
    del manifest[field]
    (release / "install-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = _manager_cli("diagnose", "--release", str(release))
    payload = json.loads(result.stdout)
    assert result.returncode == 2
    assert result.stderr == ""
    assert payload["error_code"] == error_code
    assert payload["field"] == field


def test_manager_classifies_missing_and_unsupported_manifest_schema(tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    path = release / "install-manifest.json"
    path.write_text(json.dumps({"files": {"launch.py": {}}}), encoding="utf-8")
    missing = _manager_cli("diagnose", "--release", str(release))
    assert json.loads(missing.stdout)["error_code"] == "manifest_schema_version_missing"
    path.write_text(
        json.dumps({"schema_version": "chem.compute.portable-install.v9"}), encoding="utf-8"
    )
    unsupported = _manager_cli("diagnose", "--release", str(release))
    assert json.loads(unsupported.stdout)["error_code"] == "manifest_schema_version_unsupported"


def test_manager_cli_classifies_rollback_missing_previous_and_bad_state(tmp_path):
    root = tmp_path / "manager"
    root.mkdir()
    state = root / "active-release.json"
    state.write_text(json.dumps({"current": {"release": "x", "python": "y"}}))
    missing_previous = _manager_cli("rollback", "--manager-root", str(root))
    payload = json.loads(missing_previous.stdout)
    assert missing_previous.returncode == 2
    assert missing_previous.stderr == ""
    assert payload["error_code"] == "previous_release_missing"

    state.write_text("not-json", encoding="utf-8")
    invalid_state = _manager_cli("rollback", "--manager-root", str(root))
    assert invalid_state.returncode == 2
    assert invalid_state.stderr == ""
    assert json.loads(invalid_state.stdout)["error_code"] == "active_state_invalid_json"


def test_manager_cli_classifies_activation_of_missing_release(tmp_path):
    root = tmp_path / "manager"
    missing = tmp_path / "missing-release"
    result = _manager_cli(
        "activate",
        "--manager-root",
        str(root),
        "--release",
        str(missing),
    )
    payload = json.loads(result.stdout)
    assert result.returncode == 2
    assert result.stderr == ""
    assert payload["error_code"] == "release_not_found"
    assert payload["verification_error_code"] == "release_not_found"


def _valid_manifest_release(path: Path) -> Path:
    path.mkdir()
    launcher = path / "launch.py"
    launcher.write_text("print('verified')\n", encoding="utf-8")
    (path / "install-manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "chem.compute.portable-install.v1",
                "source_commit": None,
                "source_tree_dirty": None,
                "files": {
                    "launch.py": {
                        "sha256": hashlib.sha256(launcher.read_bytes()).hexdigest(),
                        "bytes": launcher.stat().st_size,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def test_manager_cli_returns_json_for_verification_timeout(monkeypatch, tmp_path, capsys):
    load_chem_mcp_server()
    manager = importlib.import_module("manage_portable_mcp")
    release = _valid_manifest_release(tmp_path / "release")
    monkeypatch.setattr(
        manager.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            subprocess.TimeoutExpired(args[0], kwargs["timeout"])
        ),
    )
    code = manager.main(["diagnose", "--release", str(release)])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 2
    assert captured.err == ""
    assert payload["error_code"] == "release_verification_timeout"
    assert payload["repair_hint"]


def test_manager_cli_returns_json_for_manifest_permission_error(monkeypatch, tmp_path, capsys):
    load_chem_mcp_server()
    manager = importlib.import_module("manage_portable_mcp")
    release = tmp_path / "release"
    release.mkdir()
    manifest_path = release / "install-manifest.json"
    original_read_text = Path.read_text

    def denied(path, *args, **kwargs):
        if path == manifest_path:
            raise PermissionError("sensitive directory path")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", denied)
    code = manager.main(["diagnose", "--release", str(release)])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 2
    assert captured.err == ""
    assert payload["error_code"] == "permission_denied"
    assert "sensitive directory path" not in captured.out
