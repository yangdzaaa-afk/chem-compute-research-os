"""Read-only parity checks for the source and installed Chem MCP runtimes.

The checker never starts a scheduler or scientific backend.  Its optional
subprocess probe only imports the installed router module and reports its
catalog/version metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_hashes(root: Path) -> dict[str, str]:
    """Return normalized relative file hashes for a runtime subtree."""
    root = root.resolve()
    if not root.is_dir():
        return {}
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and path.name != "install-manifest.json"
        and not path.name.startswith("._")
        and "__pycache__" not in path.parts
        and path.suffix not in {".pyc", ".pyo"}
    }


@lru_cache(maxsize=8)
def runtime_content_sha256(runtime_root: Path, packages_root: Path) -> str:
    """Identify all deployed Python implementations once per process.

    A fresh process reads its own bytes. Moving a handler away from the stdio
    entrypoint must not hide a changed implementation from the fallback version.
    The existing parity manifest hashing rules also exclude filesystem metadata.
    """
    hashes = {"tools/mcp/" + name: digest for name, digest in file_hashes(runtime_root).items()
              if name.endswith(".py")}
    for source in sorted(packages_root.glob("*/src")):
        prefix = source.relative_to(packages_root).as_posix() + "/"
        hashes.update({prefix + name: digest for name, digest in file_hashes(source).items()
                       if name.endswith(".py")})
    return hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def compare_runtime_files(source_root: Path, installed_root: Path) -> dict[str, Any]:
    """Compare source and installed ``tools/mcp`` bytes without side effects."""
    source = file_hashes(source_root)
    installed = file_hashes(installed_root)
    missing = sorted(set(source) - set(installed))
    unexpected = sorted(set(installed) - set(source))
    drifted = sorted(
        name for name in set(source) & set(installed) if source[name] != installed[name]
    )
    return {
        "status": "match" if not (missing or unexpected or drifted) else "drift",
        "source_file_count": len(source),
        "installed_file_count": len(installed),
        "missing": missing,
        "unexpected": unexpected,
        "drifted": drifted,
        "source_sha256": hashlib.sha256(
            json.dumps(source, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "installed_sha256": hashlib.sha256(
            json.dumps(installed, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
    }


def probe_new_process(installed_root: Path, python_executable: str | None = None) -> dict[str, Any]:
    """Import the installed router in a fresh process and return its metadata."""
    installed_root = installed_root.resolve()
    environment = os.environ.copy()
    extra_paths = [str(installed_root)]
    packages_root = installed_root.resolve().parents[1] / "packages"
    if packages_root.is_dir():
        extra_paths.extend(
            str(path) for path in sorted(packages_root.glob("*/src")) if path.is_dir()
        )
    environment["PYTHONPATH"] = os.pathsep.join(
        [
            *extra_paths,
            *(part for part in environment.get("PYTHONPATH", "").split(os.pathsep) if part),
        ]
    )
    probe_path = installed_root / "runtime_probe.py"
    if not probe_path.is_file() and (installed_root / "tools" / "mcp" / "runtime_probe.py").is_file():
        probe_path = installed_root / "tools" / "mcp" / "runtime_probe.py"
    completed = subprocess.run(
        [python_executable or sys.executable, str(probe_path)],
        cwd=installed_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode:
        return {
            "status": "error",
            "returncode": completed.returncode,
            "stderr": completed.stderr[-2000:],
        }
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {
            "status": "error",
            "returncode": completed.returncode,
            "stdout": completed.stdout[-2000:],
        }
    payload["status"] = "ok"
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare source and installed Chem MCP runtime bytes."
    )
    parser.add_argument("source_root", type=Path, help="repository tools/mcp directory")
    parser.add_argument("installed_root", type=Path, help="installed tools/mcp directory")
    parser.add_argument("--python", dest="python_executable", default=None)
    args = parser.parse_args(argv)
    report = compare_runtime_files(args.source_root, args.installed_root)
    report["source_process"] = probe_new_process(args.source_root, args.python_executable)
    report["fresh_process"] = probe_new_process(args.installed_root, args.python_executable)
    source_process = report["source_process"]
    installed_process = report["fresh_process"]
    if source_process.get("status") == "ok" and installed_process.get("status") == "ok":
        report["process_version_match"] = source_process.get(
            "server_version"
        ) == installed_process.get("server_version")
    else:
        report["process_version_match"] = False
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0 if report["status"] == "match" and report["process_version_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
