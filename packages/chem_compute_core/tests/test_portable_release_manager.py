from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest
from test_project_mcp_router import load_chem_mcp_server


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
