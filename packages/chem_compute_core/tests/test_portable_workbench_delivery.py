"""Payload and dispatch fixtures; never call the project installer or register MCP."""

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
ASSETS = (
    "index.html",
    "app.js",
    "styles.css",
    "task_scope.js",
    "vendor/3dmol/3Dmol-min.js",
    "vendor/3dmol/source.json",
    "vendor/3dmol/LICENSE.txt",
    "vendor/3dmol/3Dmol-min.js.LICENSE.txt",
    "vendor/3dmol/DEPENDENCY_LICENSES.txt",
)


def installer():
    spec = importlib.util.spec_from_file_location(
        "workbench_delivery_installer", ROOT / "tools/mcp/install_portable_mcp.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_workbench_payload_copies_only_owned_runtime_assets(tmp_path):
    source = tmp_path / "source"
    app = source / "apps/research_workbench"
    app.mkdir(parents=True)
    for name in ASSETS:
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_text("asset " + name)
    (app / "projection.json").write_text("private result")
    (app / "tests").mkdir()
    (app / "tests/test.js").write_text("development test")
    bundle = tmp_path / "bundle"
    installer()._copy_workbench(source, bundle)
    output = bundle / "apps/research_workbench"
    assert {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} == set(
        ASSETS
    )
    for name in ASSETS:
        assert (output / name).read_bytes() == (app / name).read_bytes()


def test_missing_workbench_asset_refuses_before_creating_payload(tmp_path):
    source = tmp_path / "source"
    app = source / "apps/research_workbench"
    app.mkdir(parents=True)
    (app / "index.html").write_text("incomplete app")
    with pytest.raises(ValueError, match="workbench_asset_missing_or_unsafe"):
        installer()._copy_workbench(source, tmp_path / "bundle")
    assert not (tmp_path / "bundle").exists()


def test_offline_editor_bundle_is_copied_from_explicit_manifest(tmp_path):
    source = tmp_path / "source"
    app = source / "apps/research_workbench"
    for name in (*ASSETS, "workbench.html", "workbench-assets/workbench.js"):
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_text("asset " + name)
    (app / "workbench-assets/asset-manifest.json").write_text(json.dumps({
        "schema_version": "chem_compute.workbench.assets.v1",
        "files": ["workbench.html", "workbench-assets/workbench.js"],
    }))
    (app / "node_modules").mkdir()
    (app / "node_modules/private.txt").write_text("build only")
    bundle = tmp_path / "bundle"
    installer()._copy_workbench(source, bundle)
    assert (bundle / "apps/research_workbench/workbench-assets/workbench.js").is_file()
    assert not (bundle / "apps/research_workbench/node_modules").exists()
    (app / "workbench-assets/asset-manifest.json").write_text(json.dumps({
        "schema_version": "chem_compute.workbench.assets.v1", "files": ["workbench.html", "../private"],
    }))
    with pytest.raises(ValueError, match="manifest_invalid"):
        installer()._workbench_assets(source)


def fixture_bundle(tmp_path):
    module = installer()
    bundle = tmp_path / "bundle with spaces"
    module._copy_workbench(ROOT, bundle)
    package = bundle / "packages/stub/src/chem_compute_ops"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "workbench_runtime.py").write_text(
        "import json, sys\nprint(json.dumps({'argv':sys.argv[1:]}))\n"
    )
    (bundle / "launch.py").write_text(module.LAUNCHER)
    manifest = {
        "source_commit": "fixture",
        "files": {
            p.relative_to(bundle).as_posix(): {"sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in bundle.rglob("*")
            if p.is_file()
        },
    }
    (bundle / "install-manifest.json").write_text(json.dumps(manifest))
    return bundle


def test_verified_launcher_routes_workbench_to_existing_ops_entry(tmp_path):
    bundle = fixture_bundle(tmp_path)
    projection = str(tmp_path / "project with spaces/projection.json")
    command = [
        sys.executable,
        "-I",
        str(bundle / "launch.py"),
        "--workbench",
        "--projection",
        projection,
        "--port",
        "0",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["argv"] == [
        "--static-root",
        str(bundle / "apps/research_workbench"),
        "--projection",
        projection,
        "--port",
        "0",
    ]


@pytest.mark.parametrize(
    "asset", ["styles.css", "vendor/3dmol/3Dmol-min.js", "vendor/3dmol/LICENSE.txt"]
)
def test_workbench_asset_tampering_blocks_before_dispatch(tmp_path, asset):
    bundle = fixture_bundle(tmp_path)
    (bundle / "apps/research_workbench" / asset).write_text("tampered")
    result = subprocess.run(
        [sys.executable, "-I", str(bundle / "launch.py"), "--workbench"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode != 0
    assert "installation_integrity_failed: apps/research_workbench/" + asset in result.stderr
    assert not result.stdout
