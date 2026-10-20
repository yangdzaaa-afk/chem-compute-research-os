"""Verify and activate immutable local releases, preserving a rollback pointer."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from functools import wraps
from pathlib import Path


def diagnose(release: Path, python: Path) -> dict:
    release = release.expanduser().resolve(strict=True)
    manifest = json.loads((release / "install-manifest.json").read_text(encoding="utf-8"))
    files = manifest.get("files")
    if not isinstance(files, dict) or not files or "launch.py" not in files:
        return {"status": "invalid", "failures": ["invalid_file_manifest"], "release": str(release)}
    failures = []
    for relative, expected in files.items():
        path = release / relative
        if (
            not isinstance(expected, dict)
            or Path(relative).is_absolute()
            or path.resolve() != path.absolute()
            or not path.resolve().is_relative_to(release)
            or path.is_symlink()
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected.get("sha256")
        ):
            failures.append(relative)
    if failures:
        return {"status": "invalid", "failures": failures, "release": str(release)}
    probe = subprocess.run(
        [str(python), "-I", str(release / "launch.py"), "--verify-install"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return {
        "status": "ok" if probe.returncode == 0 else "invalid",
        "release": str(release),
        "python": str(python),
        "source_commit": manifest["source_commit"],
        "source_tree_dirty": manifest["source_tree_dirty"],
        "verified_files": len(manifest["files"]),
        "probe_exit_code": probe.returncode,
        "probe_output": probe.stdout[-4000:],
        "probe_error": probe.stderr[-4000:],
    }


def state_path(root: Path) -> Path:
    if root.is_symlink() or not root.is_absolute():
        raise ValueError("manager_root_must_be_absolute_non_symlink")
    if any((parent / "docs" / "ARCHITECTURE_MAP.md").is_file() for parent in [root, *root.parents]):
        raise ValueError("manager_root_must_be_outside_source_repository")
    root.mkdir(parents=True, exist_ok=True)
    path = root / "active-release.json"
    if path.is_symlink() or (root / "launch_active.py").is_symlink():
        raise ValueError("manager_pointer_or_launcher_symlink")
    return path


def serialized_activation(handler):
    @wraps(handler)
    def call(root: Path, *args, **kwargs):
        path = state_path(root)
        lock = path.parent / ".activation-lock"
        try:
            lock.mkdir()
        except FileExistsError as exc:
            raise ValueError("activation_in_progress_reconcile_lock") from exc
        try:
            return handler(root, *args, **kwargs)
        finally:
            lock.rmdir()

    return call


@serialized_activation
def activate(root: Path, release: Path, python: Path) -> dict:
    return _activate(root, release, python)


def _activate(root: Path, release: Path, python: Path) -> dict:
    path = state_path(root)
    verification = diagnose(release, python)
    if verification["status"] != "ok":
        raise ValueError("release_verification_failed:" + json.dumps(verification))
    previous = json.loads(path.read_text()) if path.exists() else {}
    # Resolving a venv symlink selects the base interpreter and loses its dependencies.
    current = {"release": verification["release"], "python": str(python.absolute())}
    if previous.get("current") == current:
        return previous
    state = {
        "version": "chem.compute.active-release.v1",
        "current": current,
        "previous": previous.get("current"),
    }
    launcher = root / "launch_active.py"
    source = """from pathlib import Path
import json, os, sys
root=Path(__file__).resolve().parent
state=json.loads((root/"active-release.json").read_text(encoding="utf-8"))["current"]
python=Path(state["python"])
launch=Path(state["release"])/"launch.py"
os.execv(str(python),[str(python),"-I",str(launch),*sys.argv[1:]])
"""
    if not launcher.exists():
        with launcher.open("x", encoding="utf-8") as handle:
            handle.write(source)
    elif launcher.read_text(encoding="utf-8") != source:
        raise ValueError("active_launcher_modified")
    fd, name = tempfile.mkstemp(prefix=".activate-", dir=root)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(name, path)
    return state


@serialized_activation
def rollback(root: Path) -> dict:
    path = state_path(root)
    state = json.loads(path.read_text())
    previous = state.get("previous")
    if not previous:
        raise ValueError("previous_release_missing")
    return _activate(root, Path(previous["release"]), Path(previous["python"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["diagnose", "activate", "rollback"])
    parser.add_argument("--manager-root", type=Path)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    if args.action == "diagnose":
        if not args.release:
            parser.error("--release is required")
        result = diagnose(args.release, args.python)
    elif args.action == "activate":
        if not args.manager_root or not args.release:
            parser.error("--manager-root and --release required")
        result = activate(args.manager_root, args.release, args.python)
    else:
        if not args.manager_root:
            parser.error("--manager-root required")
        result = rollback(args.manager_root)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
