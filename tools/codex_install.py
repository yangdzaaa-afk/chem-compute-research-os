"""Codex-facing installer for the current Chem Compute project.

This bootstrap interface deliberately has no third-party imports.  It can run
before the project environment exists and reports missing Python distributions
instead of installing them.  It never edits Codex configuration or installs
cluster software.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MIN_PYTHON = (3, 12)
_REQUIREMENT_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)(?:\[[^]]+\])?(?:[<>=!~].*)?$")


def _requirement_names(path: Path) -> list[str]:
    names: list[str] = []
    if not path.is_file():
        return names
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("--"):
            continue
        match = _REQUIREMENT_NAME.match(line)
        if match:
            names.append(match.group(1))
    return sorted(dict.fromkeys(names), key=str.casefold)


def _distribution_status(name: str) -> dict[str, Any]:
    try:
        version = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return {"name": name, "status": "missing", "version": None}
    return {"name": name, "status": "installed", "version": version}


def _python_status() -> dict[str, Any]:
    current = tuple(sys.version_info[:2])
    supported = current >= MIN_PYTHON
    return {
        "version": platform.python_version(),
        # Resolving a venv symlink selects the base Python and loses its libraries.
        "executable": str(Path(sys.executable).absolute()),
        "supported": supported,
        "required": ">=3.12",
    }


def build_check_report(source_root: Path = ROOT) -> dict[str, Any]:
    source_root = source_root.expanduser().resolve()
    missing_source = [
        name
        for name in (
            "tools/mcp/install_portable_mcp.py",
            "tools/mcp/portable-requirements.in",
            "tools/mcp/portable-requirements.lock",
            "packages",
            "apps/research_workbench/index.html",
            "apps/research_workbench/app.js",
            "apps/research_workbench/styles.css",
            "apps/research_workbench/task_scope.js",
            "apps/research_workbench/workbench.html",
            "apps/research_workbench/workbench-assets/asset-manifest.json",
            "apps/research_workbench/vendor/3dmol/3Dmol-min.js",
            "apps/research_workbench/vendor/3dmol/source.json",
            "apps/research_workbench/vendor/3dmol/LICENSE.txt",
            "apps/research_workbench/vendor/3dmol/3Dmol-min.js.LICENSE.txt",
            "apps/research_workbench/vendor/3dmol/DEPENDENCY_LICENSES.txt",
        )
        if not (source_root / name).exists()
    ]
    requirements_path = source_root / "tools" / "mcp" / "portable-requirements.in"
    locked_requirements_path = source_root / "tools" / "mcp" / "portable-requirements.lock"
    dependencies = [_distribution_status(name) for name in _requirement_names(requirements_path)]
    missing = [item["name"] for item in dependencies if item["status"] == "missing"]
    python = _python_status()
    return {
        "schema_version": "chem.compute.codex_install_check.v1",
        "status": "invalid_source"
        if missing_source
        else "ready"
        if python["supported"] and not missing
        else "needs_attention",
        "source_root": str(source_root),
        "missing_source_paths": missing_source,
        "platform": platform.system(),
        "python": python,
        "project_dependencies": dependencies,
        "dependency_check": "distribution_presence_only",
        "optional_services": optional_services_report(),
        "missing_python_dependencies": missing,
        "managed_scope": [
            "current Chem Compute source packages",
            "project-owned MCP runtime",
            "scientific web workbench static assets and independent project service",
            "schemas, fixtures, skills, and installation metadata",
        ],
        "not_managed": [
            "Codex global configuration",
            "VASP, Gaussian, Slurm, MPI, GROMACS, and other cluster software",
            "optional scientific Python environments",
            "real project data and execution evidence",
            "MinIO, Qdrant and Redis server binaries, processes and data directories",
        ],
        "next_actions": [
            {
                "kind": "provide_source",
                "required": True,
                "automatic": False,
                "message": "请提供包含安装器、依赖清单和 packages 的完整项目源码。",
            }
        ]
        if missing_source
        else _next_actions(
            python_supported=bool(python["supported"]),
            missing=missing,
            requirements_path=locked_requirements_path,
        ),
    }


def optional_services_report() -> dict[str, Any]:
    """Bootstrap stays stdlib-only; package presence never implies service readiness."""
    path = Path(os.environ.get("CHEM_COMPUTE_SERVICES_CONFIG") or
                Path.home() / ".config" / "chem-compute" / "services.json").expanduser()
    result = {"config_path": str(path), "config_exists": path.is_file(),
              "server_installation": "not_checked", "running": "not_checked",
              "authentication": "not_checked", "workflow_usage": "project_specific",
              "feature_validation": "not_checked",
              "next_action": "chem-compute services status --project <project> --probe"}
    if path.is_file():
        try:
            catalog = json.loads(path.read_text(encoding="utf-8"))
            result["configured_services"] = [name for name in ("minio", "qdrant", "redis")
                                              if name in catalog.get("services", {})]
        except (ValueError, OSError, AttributeError):
            result["configuration_status"] = "invalid"
    return result


def _command(argv: list[str]) -> str:
    if platform.system() == "Windows":
        return "& " + " ".join("'" + part.replace("'", "''") + "'" for part in argv)
    return shlex.join(argv)


def _next_actions(
    *, python_supported: bool, missing: list[str], requirements_path: Path
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    if not python_supported:
        actions.append(
            {
                "kind": "install_python",
                "required": True,
                "automatic": False,
                "message": "请先提供 Python 3.12 或更新版本, 再重新运行安装接口。",
            }
        )
    if missing:
        argv = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--require-hashes",
            "-r",
            str(requirements_path),
        ]
        actions.append(
            {
                "kind": "install_python_dependencies",
                "required": True,
                "automatic": False,
                "message": "安装副本后, 请由用户决定是否安装缺失的 Python 库。",
                "command": _command(argv),
                "argv": argv,
                "packages": missing,
            }
        )
    if python_supported and not missing:
        actions.append(
            {
                "kind": "install_project",
                "required": False,
                "automatic": True,
                "message": "可以安装当前 Chem Compute 项目副本。",
            }
        )
    return actions


def _load_installer(source_root: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "chem_compute_portable_installer", source_root / "tools/mcp/install_portable_mcp.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("portable_installer_unavailable")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    return installer


def install_project(
    install_root: Path,
    source_root: Path = ROOT,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    source_root = source_root.expanduser().resolve()
    install_root = install_root.expanduser().absolute()
    report = build_check_report(source_root)
    if report["missing_source_paths"]:
        return {
            **report,
            "operation": "install",
            "status": "blocked_source",
            "install_root": str(install_root),
        }
    if not report["python"]["supported"]:
        return {
            **report,
            "operation": "install",
            "status": "blocked_python",
            "install_root": str(install_root.resolve()),
        }

    try:
        installer = _load_installer(source_root)
        install_function = installer.install_overwrite if overwrite else installer.install
        installed = Path(install_function(install_root))
    except Exception as exc:  # pragma: no cover - exact installer errors vary by platform
        return {
            **report,
            "operation": "install",
            "status": "failed",
            "install_root": str(install_root.resolve()),
            "error": f"{type(exc).__name__}: {exc}",
        }

    installed_requirements = installed / "requirements.txt"
    launch_argv = [sys.executable, "-I", str(installed / "launch.py"), "--server", "compute"]
    verify_argv = [sys.executable, "-I", str(installed / "launch.py"), "--verify-install"]
    dependency_argv = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--require-hashes",
        "-r",
        str(installed_requirements),
    ]
    result = build_check_report(source_root)
    result["next_actions"] = [
        action
        for action in _next_actions(
            python_supported=True,
            missing=result["missing_python_dependencies"],
            requirements_path=installed_requirements,
        )
        if action["kind"] != "install_project"
    ] + [
        {
            "kind": "verify_install",
            "required": True,
            "automatic": True,
            "message": "依赖就绪后验证副本的完整性和启动环境。",
            "argv": verify_argv,
            "command": _command(verify_argv),
        }
    ]
    result.update(
        {
            "operation": "install",
            "status": "installed_needs_dependencies"
            if report["missing_python_dependencies"]
            else "installed",
            "install_root": str(installed),
            "overwrite": overwrite,
            "launch_argv": launch_argv,
            "launch_command": _command(launch_argv),
            "verify_argv": verify_argv,
            "verify_command": _command(verify_argv),
            "workbench_argv": [sys.executable, "-I", str(installed / "launch.py"), "--workbench"],
            "workbench_projection_required": True,
            "project_workbench_argv": [
                sys.executable, "-I", str(installed / "launch.py"), "--cli", "workbench", "start",
            ],
            "project_workbench_project_required": False,
            "dependency_argv": dependency_argv if report["missing_python_dependencies"] else None,
            "dependency_hint": (
                _command(dependency_argv) if report["missing_python_dependencies"] else None
            ),
            "codex_config_changed": False,
        }
    )
    return result


def verify_install(install_root: Path) -> dict[str, Any]:
    install_root = install_root.resolve()
    launch = install_root / "launch.py"
    if not launch.is_file():
        return {
            "schema_version": "chem.compute.codex_install_verify.v1",
            "operation": "verify",
            "status": "missing_install",
            "install_root": str(install_root),
            "integrity_verified": False,
            "source_integrity_verified": False,
            "source_integrity_status": "not_checked",
            "manifest_integrity_verified": False,
            "installed_integrity_verified": False,
            "runtime_handshake_verified": False,
            "runtime_handshake_status": "not_checked",
            "error_code": "installed_launcher_missing",
            "repair_hint": "使用当前仓库的 tools/codex_install.py install 创建安装副本。",
            "error": "launch.py not found",
        }
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(launch), "--verify-install"],
            cwd=install_root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        timed_out = isinstance(exc, subprocess.TimeoutExpired)
        return {
            "schema_version": "chem.compute.codex_install_verify.v1",
            "operation": "verify",
            "status": "needs_attention",
            "install_root": str(install_root),
            "integrity_verified": False,
            "source_integrity_verified": False,
            "source_integrity_status": "not_checked",
            "manifest_integrity_verified": False,
            "installed_integrity_verified": False,
            "runtime_handshake_verified": False,
            "runtime_handshake_status": "not_checked",
            "error_code": "verification_timeout" if timed_out else "verification_launch_failed",
            "repair_hint": (
                "检查安装副本的依赖和本机负载后重试 verify。"
                if timed_out
                else "检查 Python 解释器和安装目录权限后重试 verify。"
            ),
            "error": {
                "type": type(exc).__name__,
                "message": "verification timed out" if timed_out else "verification process could not start",
            },
            "codex_config_changed": False,
        }

    launcher: dict[str, Any] | None = None
    output_error = None
    if result.stdout.strip():
        try:
            decoded = json.loads(result.stdout)
            if isinstance(decoded, dict):
                launcher = decoded
            else:
                output_error = "verification_output_invalid"
        except json.JSONDecodeError:
            output_error = "verification_output_invalid"
    else:
        output_error = "verification_output_missing"

    launcher_ok = bool(launcher and launcher.get("status") == "ok")
    legacy_installed_integrity = bool(launcher_ok and isinstance(launcher.get("verified_files"), int))
    manifest_verified = launcher.get("manifest_integrity_verified") if launcher else None
    if manifest_verified is None and legacy_installed_integrity:
        manifest_verified = True
    installed_verified = launcher.get("installed_integrity_verified") if launcher else None
    if installed_verified is None and legacy_installed_integrity:
        installed_verified = True
    manifest_verified = manifest_verified is True
    installed_verified = installed_verified is True
    integrity_verified = manifest_verified and installed_verified
    imports_verified = launcher.get("runtime_imports_verified") if launcher else None
    if imports_verified is None and legacy_installed_integrity:
        imports_verified = True
    status = (
        "verified"
        if result.returncode == 0 and integrity_verified and imports_verified is True
        else "needs_attention"
    )
    payload: dict[str, Any] = {
        "schema_version": "chem.compute.codex_install_verify.v1",
        "operation": "verify",
        "status": status,
        "install_root": str(install_root),
        "returncode": result.returncode,
        "integrity_verified": integrity_verified,
        "source_integrity_verified": False,
        "source_integrity_status": "not_checked",
        "manifest_integrity_verified": manifest_verified,
        "installed_integrity_verified": installed_verified,
        "runtime_imports_verified": imports_verified is True,
        "runtime_handshake_verified": False,
        "runtime_handshake_status": "not_checked",
        "error_code": None if status == "verified" else output_error or (launcher or {}).get("error_code", "verification_failed"),
        "repair_hint": None
        if status == "verified"
        else "检查安装清单、文件哈希和运行依赖; 需要确认 Codex 握手时运行 portable_install_smoke.py.",
        "codex_config_changed": False,
    }
    if launcher is not None:
        payload["launcher"] = launcher
    elif result.stdout.strip():
        payload["stdout"] = result.stdout.strip()
    if result.stderr.strip():
        payload["stderr"] = result.stderr.strip()
    return payload


def _emit(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return
    print(f"状态: {payload.get('status', 'unknown')}")
    if payload.get("source_root"):
        print(f"源码目录: {payload['source_root']}")
    if payload.get("install_root"):
        print(f"安装目录: {payload['install_root']}")
    python = payload.get("python")
    if isinstance(python, dict):
        print(
            f"Python: {python.get('version')} ({'可用' if python.get('supported') else '不满足要求'})"
        )
    missing = payload.get("missing_python_dependencies") or []
    if missing:
        print("需要用户处理的 Python 库: " + ", ".join(missing))
    for action in payload.get("next_actions", []):
        if action.get("command"):
            print(f"提示命令 (不会自动执行): {action['command']}")
    if payload.get("error"):
        print(f"错误: {payload['error']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="operation", required=True)

    check = subparsers.add_parser("check", help="检查 Python 和当前项目依赖")
    check.add_argument("--source-root", type=Path, default=ROOT)
    check.add_argument("--json", action="store_true", dest="as_json")

    install = subparsers.add_parser("install", help="安装当前项目的独立运行副本")
    install.add_argument("--install-root", type=Path, required=True)
    install.add_argument("--source-root", type=Path, default=ROOT)
    install.add_argument(
        "--overwrite",
        action="store_true",
        help="仅覆盖已有的 Chem Compute manifest 安装目录, 并在失败时恢复",
    )
    install.add_argument("--json", action="store_true", dest="as_json")

    verify = subparsers.add_parser("verify", help="验证已安装副本的完整性和运行依赖")
    verify.add_argument("--install-root", type=Path, required=True)
    verify.add_argument("--json", action="store_true", dest="as_json")

    arguments = parser.parse_args(argv)
    if arguments.operation == "check":
        payload = build_check_report(arguments.source_root)
    elif arguments.operation == "install":
        payload = install_project(
            arguments.install_root,
            arguments.source_root,
            overwrite=arguments.overwrite,
        )
    else:
        payload = verify_install(arguments.install_root)
    _emit(payload, arguments.as_json)
    return 0 if payload["status"] in {"ready", "installed", "verified"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
