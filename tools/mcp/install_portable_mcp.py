"""Create an independent MCP source snapshot on Windows, macOS or Linux."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from datetime import UTC, datetime
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[2]
WORKBENCH_ASSETS = (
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
LAUNCHER = """from pathlib import Path
import hashlib
import json
import os
import runpy
import sys

root = Path(__file__).resolve().parent
verify_mode = sys.argv[1:] == ["--verify-install"]

def fail(error_code, *, manifest_verified=False, installed_verified=False):
    if verify_mode:
        payload = {
            "status": "failed",
            "error_code": error_code,
            "source_integrity_verified": False,
            "source_integrity_status": "not_checked",
            "manifest_integrity_verified": manifest_verified,
            "installed_integrity_verified": installed_verified,
            "runtime_handshake_verified": False,
            "runtime_handshake_status": "not_checked",
        }
        print(json.dumps(payload))
        print("installation_integrity_failed: " + error_code, file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit("installation_integrity_failed: " + error_code)

try:
    manifest = json.loads((root / "install-manifest.json").read_text(encoding="utf-8"))
except FileNotFoundError:
    fail("manifest_missing")
except (OSError, UnicodeError, json.JSONDecodeError):
    fail("manifest_unreadable_or_invalid_json")

if not isinstance(manifest, dict):
    fail("manifest_invalid_shape")
if "schema_version" in manifest and manifest.get("schema_version") != "chem.compute.portable-install.v1":
    fail("manifest_schema_version_unsupported")
files = manifest.get("files")
if "schema_version" in manifest:
    for field in ("source_commit", "source_tree_dirty"):
        if field not in manifest:
            fail("manifest_" + field + "_missing")
    if manifest["source_commit"] is not None and not isinstance(manifest["source_commit"], str):
        fail("manifest_source_commit_invalid")
    if manifest["source_tree_dirty"] is not None and not isinstance(manifest["source_tree_dirty"], bool):
        fail("manifest_source_tree_dirty_invalid")
if not isinstance(files, dict) or not files or "launch.py" not in files:
    fail("manifest_invalid_file_manifest", manifest_verified=True)

for relative, expected in files.items():
    if not isinstance(relative, str) or not isinstance(expected, dict):
        fail("manifest_invalid_file_manifest", manifest_verified=True)
    path = root / relative
    try:
        safe_path = (
            not Path(relative).is_absolute()
            and path.resolve() == path.absolute()
            and path.resolve().is_relative_to(root)
            and not path.is_symlink()
            and path.is_file()
        )
        matches = safe_path and hashlib.sha256(path.read_bytes()).hexdigest() == expected.get("sha256")
    except OSError:
        matches = False
    if not matches:
        if verify_mode:
            fail("installed_file_integrity_failed", manifest_verified=True)
        raise SystemExit("installation_integrity_failed: " + relative)

if verify_mode:
    import importlib
    try:
        for dependency in ("mcp.server", "yaml", "jsonschema", "pydantic", "starlette", "uvicorn"):
            importlib.import_module(dependency)
    except ModuleNotFoundError as exc:
        print(json.dumps({
            "status": "failed",
            "error_code": "runtime_dependency_missing",
            "missing_dependency": exc.name,
            "source_integrity_verified": False,
            "source_integrity_status": "not_checked",
            "manifest_integrity_verified": True,
            "installed_integrity_verified": True,
            "runtime_imports_verified": False,
            "runtime_handshake_verified": False,
            "runtime_handshake_status": "not_checked",
            "verified_files": len(files),
        }))
        raise SystemExit(2)
    print(json.dumps({
        "status": "ok",
        "source_commit": manifest["source_commit"],
        "source_tree_dirty": manifest["source_tree_dirty"],
        "source_integrity_verified": False,
        "source_integrity_status": "not_checked",
        "manifest_integrity_verified": True,
        "installed_integrity_verified": True,
        "runtime_imports_verified": True,
        "runtime_handshake_verified": False,
        "runtime_handshake_status": "not_checked",
        "verified_files": len(files),
    }))
    raise SystemExit(0)

os.environ["CHEM_COMPUTE_INSTALL_ROOT"] = str(root)
os.environ["CHEM_COMPUTE_REPO_ROOT"] = str(root)
sys.path[:0] = [str(root / "tools" / "mcp"), str(root)] + [str(p) for p in sorted((root / "packages").glob("*/src"))]
if sys.argv[1:2] == ["--workbench"]:
    sys.argv = [sys.argv[0], "--static-root", str(root / "apps" / "research_workbench"), *sys.argv[2:]]
    runpy.run_module("chem_compute_ops.workbench_runtime", run_name="__main__")
elif sys.argv[1:2] == ["--cli"]:
    sys.argv.pop(1)
    from chem_compute_cli.main import app
    app()
else:
    runpy.run_path(str(root / "tools" / "mcp" / "chem_mcp_server.py"), run_name="__main__")
"""


def _workbench_assets(source_root: Path) -> list[Path]:
    app = source_root / "apps" / "research_workbench"
    names = list(WORKBENCH_ASSETS)
    manifest_path = app / "workbench-assets" / "asset-manifest.json"
    if manifest_path.exists():
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError("workbench_asset_manifest_unsafe")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        files = manifest.get("files") if isinstance(manifest, dict) else None
        if (not isinstance(manifest, dict)
                or manifest.get("schema_version") != "chem_compute.workbench.assets.v1"
                or not isinstance(files, list) or len(files) > 2000
                or "workbench.html" not in files
                or any(not isinstance(name, str) or Path(name).is_absolute()
                       or ".." in Path(name).parts for name in files)):
            raise ValueError("workbench_asset_manifest_invalid")
        names.extend(files)
        names.append("workbench-assets/asset-manifest.json")
    elif (app / "workbench.html").exists():
        raise ValueError("workbench_asset_manifest_missing")
    paths = [app / name for name in dict.fromkeys(names)]
    for path in paths:
        if path.resolve() != path.absolute() or not path.is_file():
            raise ValueError("workbench_asset_missing_or_unsafe:" + path.name)
        if manifest_path.exists():
            expected = manifest.get("sha256", {}).get(path.relative_to(app).as_posix())
            if expected is not None and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError("workbench_asset_hash_mismatch:" + path.name)
    return paths


def _copy_workbench(source_root: Path, destination_root: Path) -> None:
    paths = _workbench_assets(source_root)
    destination = destination_root / "apps" / "research_workbench"
    destination.mkdir(parents=True)
    for path in paths:
        target = destination / path.relative_to(source_root / "apps" / "research_workbench")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def install(install_root: Path) -> Path:
    root = install_root.expanduser().absolute()
    if root.is_symlink() or root.exists():
        raise ValueError("install_root_must_be_new: existing installations are never overwritten")
    root = root.resolve()
    if root.is_relative_to(SOURCE_ROOT) or SOURCE_ROOT.is_relative_to(root):
        raise ValueError("install_root_must_be_outside_source_repository")
    if Path(sys.executable).absolute().is_relative_to(SOURCE_ROOT):
        raise ValueError(
            "installer_python_must_be_outside_source_repository: use an independent virtual environment"
        )
    _workbench_assets(SOURCE_ROOT)
    root.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".*", "*.egg-info")
    requirements = {"mcp>=1.28.0,<2", "PyYAML>=6.0", "jsonschema>=4.23"}
    versions = {}
    for package in sorted((SOURCE_ROOT / "packages").iterdir()):
        if not (package / "src").is_dir():
            continue
        destination = root / "packages" / package.name
        shutil.copytree(package / "src", destination / "src", ignore=ignore)
        metadata = tomllib.loads((package / "pyproject.toml").read_text(encoding="utf-8"))
        versions[metadata["project"]["name"]] = metadata["project"]["version"]
        shutil.copy2(package / "pyproject.toml", destination / "pyproject.toml")
        requirements.update(
            item
            for item in metadata["project"].get("dependencies", [])
            if not item.startswith("chem-compute-")
        )
        for name, dependencies in metadata["project"].get("optional-dependencies", {}).items():
            extras = root / "requirements-extras"
            extras.mkdir(exist_ok=True)
            lock_root = SOURCE_ROOT / "tools" / "mcp" / "portable-extras"
            stem = f"{package.name}-{name}"
            declared_extra = (lock_root / f"{stem}.in").read_text(encoding="utf-8")
            if declared_extra.splitlines() != dependencies:
                raise ValueError("portable_extra_lock_stale:" + stem)
            shutil.copy2(lock_root / f"{stem}.lock", extras / f"{stem}.txt")
    shutil.copytree(SOURCE_ROOT / "tools" / "mcp", root / "tools" / "mcp", ignore=ignore)
    shutil.copy2(SOURCE_ROOT / "tools" / "design_kb.py", root / "tools" / "design_kb.py")
    _copy_workbench(SOURCE_ROOT, root)
    for directory in ("schemas", "fixtures"):
        if (SOURCE_ROOT / directory).is_dir():
            shutil.copytree(SOURCE_ROOT / directory, root / directory, ignore=ignore)
    (root / "docs").mkdir()
    for name in ("MCP_DAILY_USE.md", "MCP_PORTABLE_INSTALL.md"):
        shutil.copy2(SOURCE_ROOT / "docs" / name, root / "docs" / name)
    reference = Path("docs/usage/VASP_INCAR_TAG_REFERENCE.md")
    (root / reference.parent).mkdir()
    shutil.copy2(SOURCE_ROOT / reference, root / reference)
    shutil.copytree(SOURCE_ROOT / ".codex" / "skills", root / "skills", ignore=ignore)
    (root / "launch.py").write_text(LAUNCHER, encoding="utf-8")
    declared = (SOURCE_ROOT / "tools" / "mcp" / "portable-requirements.in").read_text(
        encoding="utf-8"
    )
    if set(declared.splitlines()) != requirements:
        raise ValueError(
            "portable_dependency_lock_stale: regenerate portable-requirements.in and lock"
        )
    shutil.copy2(
        SOURCE_ROOT / "tools" / "mcp" / "portable-requirements.in", root / "requirements.in"
    )
    shutil.copy2(
        SOURCE_ROOT / "tools" / "mcp" / "portable-requirements.lock", root / "requirements.txt"
    )
    shutil.copy2(SOURCE_ROOT / "tools" / "mcp" / "manage_portable_mcp.py", root / "manage.py")
    for stem in ("gaussian-analysis", "visualization"):
        shutil.copy2(
            SOURCE_ROOT / "tools" / "mcp" / "portable-extras" / f"{stem}.lock",
            root / "requirements-extras" / f"{stem}.txt",
        )
    # This fragment belongs to the destination computer and never changes the global config.
    config = {
        "mcpServers": {
            "chem-compute": {
                "command": sys.executable,
                "args": ["-I", str(root / "launch.py"), "--server", "compute"],
            }
        }
    }
    (root / "mcp-config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(SOURCE_ROOT), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        dirty = (
            subprocess.run(
                ["git", "-C", str(SOURCE_ROOT), "diff", "--quiet"], check=False
            ).returncode
            != 0
        )
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    manifest = {
        "schema_version": "chem.compute.portable-install.v1",
        "created_at": datetime.now(UTC).isoformat(),
        "source_commit": commit,
        "source_tree_dirty": dirty,
        "package_versions": versions,
        "files": {
            str(path.relative_to(root).as_posix()): {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
            for path in sorted(root.rglob("*"))
            if path.is_file()
            and not any(part.startswith(".") for part in path.relative_to(root).parts)
            and path.name != "mcp-config.json"
        },
    }
    (root / "install-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return root


def install_overwrite(install_root: Path) -> Path:
    """Replace an existing managed Chem Compute install safely."""

    root = install_root.expanduser().absolute()
    if root.is_symlink():
        raise ValueError("install_root_must_not_be_symlink")
    if not root.exists():
        return install(root)
    if not root.is_dir():
        raise ValueError("install_root_must_be_directory")
    if not (root / "install-manifest.json").is_file() or not (root / "launch.py").is_file():
        raise ValueError("install_root_not_managed_chem_compute_install")

    backup = Path(tempfile.mkdtemp(prefix=f".{root.name}.backup-", dir=str(root.parent)))
    backup.rmdir()
    os.replace(root, backup)
    try:
        installed = install(root)
    except Exception:
        if root.exists():
            shutil.rmtree(root)
        os.replace(backup, root)
        raise
    shutil.rmtree(backup)
    return installed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install-root", required=True, type=Path)
    arguments = parser.parse_args()
    root = install(arguments.install_root)
    print(
        json.dumps(
            {
                "install_root": str(root),
                "config_fragment": str(root / "mcp-config.json"),
                "requirements": str(root / "requirements.txt"),
                "global_config_changed": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
