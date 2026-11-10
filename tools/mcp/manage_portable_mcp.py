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
from typing import Any

MANIFEST_SCHEMA = "chem.compute.portable-install.v1"
ERROR_SCHEMA = "chem.compute.portable_manager_error.v1"


class ManagerFailure(ValueError):
    def __init__(
        self,
        error_code: str,
        repair_hint: str,
        *,
        status: str = "failed",
        fields: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> None:
        super().__init__(message or error_code)
        self.error_code = error_code
        self.repair_hint = repair_hint
        self.status = status
        self.fields = fields or {}


def _error_payload(operation: str, failure: ManagerFailure) -> dict[str, Any]:
    return {
        "schema_version": ERROR_SCHEMA,
        "operation": operation,
        "status": failure.status,
        "error_code": failure.error_code,
        "error": failure.error_code,
        "repair_hint": failure.repair_hint,
        **failure.fields,
    }


def _manager_failure(error_code: str, repair_hint: str, **fields: Any) -> ManagerFailure:
    return ManagerFailure(error_code, repair_hint, fields=fields)


def _load_manifest(manifest_path: Path, release_label: str) -> dict[str, Any]:
    try:
        raw = manifest_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise _manager_failure(
            "manifest_missing",
            "重新安装该 release, 或将 --release 指向包含 install-manifest.json 的目录.",
            release=release_label,
            release_path_redacted=True,
        ) from exc
    except PermissionError as exc:
        raise _manager_failure(
            "permission_denied",
            "检查当前用户对 release 目录和 install-manifest.json 的读取权限。",
            release=release_label,
            release_path_redacted=True,
        ) from exc
    except OSError as exc:
        raise _manager_failure(
            "manifest_read_failed",
            "检查 release 路径和文件系统状态后重试 diagnose。",
            release=release_label,
            release_path_redacted=True,
        ) from exc
    except UnicodeError as exc:
        raise _manager_failure(
            "manifest_invalid_encoding",
            "使用 UTF-8 编码重新生成 install-manifest.json。",
            release=release_label,
            release_path_redacted=True,
        ) from exc

    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _manager_failure(
            "manifest_invalid_json",
            "从可信安装源重新生成 install-manifest.json; 不要手工修补哈希清单.",
            release=release_label,
            release_path_redacted=True,
        ) from exc
    if not isinstance(manifest, dict):
        raise _manager_failure(
            "manifest_invalid_shape",
            "重新安装该 release, 使 install-manifest.json 使用受支持的对象格式.",
            release=release_label,
            release_path_redacted=True,
        )
    if "schema_version" not in manifest:
        legacy_files = manifest.get("files")
        if not isinstance(legacy_files, dict) or not legacy_files or "launch.py" not in legacy_files:
            raise _manager_failure(
                "manifest_invalid_file_manifest",
                "重新安装该 release; 其 file manifest 必须包含 launch.py 和文件哈希.",
                status="invalid",
                failures=["invalid_file_manifest"],
                release=release_label,
                release_path_redacted=True,
            )
        raise _manager_failure(
            "manifest_schema_version_missing",
            "重新安装该 release, 生成包含受支持 schema_version 的清单.",
            release=release_label,
            release_path_redacted=True,
        )
    if manifest.get("schema_version") != MANIFEST_SCHEMA:
        raise _manager_failure(
            "manifest_schema_version_unsupported",
            "使用当前安装器重新生成 portable-install.v1 release。",
            release=release_label,
            release_path_redacted=True,
        )
    for field in ("source_commit", "source_tree_dirty", "files"):
        if field not in manifest:
            raise _manager_failure(
                f"manifest_{field}_missing",
                "使用当前安装器重新生成包含完整来源字段的 install-manifest.json。",
                field=field,
                release=release_label,
                release_path_redacted=True,
            )
    if manifest["source_commit"] is not None and not isinstance(
        manifest["source_commit"], str
    ):
        raise _manager_failure(
            "manifest_source_commit_invalid",
            "重新生成来源信息格式正确的 release manifest。",
            field="source_commit",
            release=release_label,
            release_path_redacted=True,
        )
    if manifest["source_tree_dirty"] is not None and not isinstance(
        manifest["source_tree_dirty"], bool
    ):
        raise _manager_failure(
            "manifest_source_tree_dirty_invalid",
            "重新生成来源信息格式正确的 release manifest。",
            field="source_tree_dirty",
            release=release_label,
            release_path_redacted=True,
        )
    files = manifest["files"]
    if not isinstance(files, dict) or not files or "launch.py" not in files:
        raise _manager_failure(
            "manifest_invalid_file_manifest",
            "重新安装该 release; 其 file manifest 必须包含 launch.py 和文件哈希.",
            status="invalid",
            failures=["invalid_file_manifest"],
            release=release_label,
            release_path_redacted=True,
        )
    return manifest


def diagnose(release: Path, python: Path) -> dict[str, Any]:
    release_input = release.expanduser()
    try:
        release = release_input.resolve(strict=True)
    except FileNotFoundError:
        return _error_payload(
            "diagnose",
            _manager_failure(
                "release_not_found",
                "检查 --release 路径, 或先使用 tools/mcp/install_portable_mcp.py 安装副本.",
                release=release_input.name,
                release_path_redacted=True,
            ),
        )
    except PermissionError:
        return _error_payload(
            "diagnose",
            _manager_failure(
                "permission_denied",
                "检查当前用户对 release 路径的读取和执行权限。",
                release=release_input.name,
                release_path_redacted=True,
            ),
        )
    except OSError:
        return _error_payload(
            "diagnose",
            _manager_failure(
                "release_path_unavailable",
                "检查 --release 路径和本机文件系统状态。",
                release=release_input.name,
                release_path_redacted=True,
            ),
        )
    if not release.is_dir():
        return _error_payload(
            "diagnose",
            _manager_failure(
                "release_not_directory",
                "将 --release 指向安装器创建的 release 目录。",
                release=release.name,
                release_path_redacted=True,
            ),
        )

    try:
        manifest = _load_manifest(release / "install-manifest.json", release.name)
    except ManagerFailure as failure:
        return _error_payload("diagnose", failure)

    failures = []
    for relative, expected in manifest["files"].items():
        if not isinstance(relative, str) or not relative or not isinstance(expected, dict):
            return _error_payload(
                "diagnose",
                _manager_failure(
                    "manifest_invalid_file_manifest",
                    "重新安装该 release; file manifest 条目格式无效.",
                    status="invalid",
                    failures=["invalid_file_manifest"],
                    release=release.name,
                    release_path_redacted=True,
                ),
            )
        path = release / relative
        try:
            safe = (
                not Path(relative).is_absolute()
                and path.resolve() == path.absolute()
                and path.resolve().is_relative_to(release)
                and not path.is_symlink()
                and path.is_file()
            )
            matches = safe and hashlib.sha256(path.read_bytes()).hexdigest() == expected.get(
                "sha256"
            )
        except PermissionError:
            return _error_payload(
                "diagnose",
                _manager_failure(
                    "permission_denied",
                    "检查当前用户对 release 文件的读取权限。",
                    release=release.name,
                    release_path_redacted=True,
                ),
            )
        except OSError:
            matches = False
        if not matches:
            failures.append(relative)
    if failures:
        return _error_payload(
            "diagnose",
            ManagerFailure(
                "installed_file_integrity_failed",
                "从可信安装源重新安装该 release, 并保留当前副本以便恢复或审查.",
                status="invalid",
                fields={
                    "failures": failures,
                    "release": release.name,
                    "release_path_redacted": True,
                },
            ),
        )

    try:
        probe = subprocess.run(
            [str(python), "-I", str(release / "launch.py"), "--verify-install"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _error_payload(
            "diagnose",
            _manager_failure(
                "release_verification_timeout",
                "检查 Python 依赖和本机负载后重试 diagnose。",
                release=release.name,
                release_path_redacted=True,
            ),
        )
    except PermissionError:
        return _error_payload(
            "diagnose",
            _manager_failure(
                "permission_denied",
                "检查 Python 解释器和 release 文件的执行权限。",
                release=release.name,
                release_path_redacted=True,
            ),
        )
    except OSError:
        return _error_payload(
            "diagnose",
            _manager_failure(
                "release_verification_launch_failed",
                "检查 --python 解释器路径和 release 的执行权限。",
                release=release.name,
                release_path_redacted=True,
            ),
        )

    probe_payload: dict[str, Any] = {}
    try:
        decoded = json.loads(probe.stdout) if probe.stdout.strip() else None
        if isinstance(decoded, dict):
            probe_payload = decoded
    except json.JSONDecodeError:
        pass
    successful = probe.returncode == 0 and probe_payload.get("status") == "ok"
    return {
        "schema_version": "chem.compute.portable_manager_diagnose.v1",
        "status": "ok" if successful else "invalid",
        "error_code": None if successful else "release_verification_failed",
        "repair_hint": None
        if successful
        else "检查安装副本中的运行依赖; runtime handshake 需通过 portable_install_smoke.py 单独验证.",
        "release": str(release),
        "python": str(python),
        "source_commit": manifest["source_commit"],
        "source_tree_dirty": manifest["source_tree_dirty"],
        "verified_files": len(manifest["files"]),
        "probe_exit_code": probe.returncode,
        "probe_output": probe_payload,
        "probe_error": None if successful else "release verification process failed",
        "source_integrity_verified": False,
        "source_integrity_status": "not_checked",
        "manifest_integrity_verified": True,
        "installed_integrity_verified": True,
        "runtime_handshake_verified": False,
        "runtime_handshake_status": "not_checked",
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
            raise _manager_failure(
                "activation_in_progress",
                "确认另一个 activate/rollback 操作结束后再重试; 不要删除仍在使用的锁目录.",
            ) from exc
        try:
            return handler(root, *args, **kwargs)
        finally:
            lock.rmdir()

    return call


def _read_state(path: Path, *, missing_ok: bool = False) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        if missing_ok:
            return {}
        raise _manager_failure(
            "active_release_missing",
            "先使用 activate 建立有效的 active-release.json, 再执行 rollback.",
        ) from exc
    except PermissionError as exc:
        raise _manager_failure(
            "permission_denied",
            "检查当前用户对 manager root 和 active-release.json 的读取权限。",
        ) from exc
    except (OSError, UnicodeError) as exc:
        raise _manager_failure(
            "active_state_read_failed",
            "检查 manager root 文件系统状态后重试。",
        ) from exc
    except json.JSONDecodeError as exc:
        raise _manager_failure(
            "active_state_invalid_json",
            "备份损坏的 active-release.json, 并从已知有效的 release 重新 activate.",
        ) from exc
    if not isinstance(payload, dict):
        raise _manager_failure(
            "active_state_invalid_shape",
            "备份当前状态, 并使用 activate 重建 active-release.json.",
        )
    return payload


def _success_state(state: dict[str, Any]) -> dict[str, Any]:
    return {**state, "status": "ok", "error_code": None, "repair_hint": None}


@serialized_activation
def activate(root: Path, release: Path, python: Path) -> dict:
    return _activate(root, release, python)


def _activate(root: Path, release: Path, python: Path) -> dict:
    path = state_path(root)
    verification = diagnose(release, python)
    if verification["status"] != "ok":
        raise ManagerFailure(
            verification.get("error_code") or "release_verification_failed",
            "先按 diagnose 返回的 repair_hint 修复 release, 再执行 activate.",
            status="invalid" if verification["status"] == "invalid" else "failed",
            fields={
                "verification_error_code": verification.get("error_code"),
                "release": verification.get("release", Path(release).name),
                "release_path_redacted": True,
            },
            message="release_verification_failed",
        )
    previous = _read_state(path, missing_ok=True)
    if previous.get("current") == {
        "release": verification["release"],
        "python": str(python.absolute()),
    }:
        return _success_state(previous)
    current = {"release": verification["release"], "python": str(python.absolute())}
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
        raise _manager_failure(
            "active_launcher_modified",
            "恢复 manager launch_active.py, 或使用新的隔离 manager root.",
        )
    fd, name = tempfile.mkstemp(prefix=".activate-", dir=root)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(name, path)
    return _success_state(state)


@serialized_activation
def rollback(root: Path) -> dict:
    path = state_path(root)
    state = _read_state(path)
    previous = state.get("previous")
    if not previous:
        raise _manager_failure(
            "previous_release_missing",
            "先 activate 另一个有效 release, 或检查 active-release.json 的 previous 指针.",
        )
    if not isinstance(previous, dict) or not previous.get("release") or not previous.get("python"):
        raise _manager_failure(
            "previous_release_invalid",
            "检查 active-release.json 的 previous.release 和 previous.python 字段。",
        )
    return _activate(root, Path(previous["release"]), Path(previous["python"]))


def _unexpected_os_failure(operation: str, exc: OSError) -> dict[str, Any]:
    code = "permission_denied" if isinstance(exc, PermissionError) else "filesystem_operation_failed"
    hint = (
        "检查当前用户对 manager root、release 和 Python 解释器的读写权限。"
        if code == "permission_denied"
        else "检查 manager root 和 release 的文件系统状态后重试。"
    )
    return _error_payload(operation, ManagerFailure(code, hint))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["diagnose", "activate", "rollback"])
    parser.add_argument("--manager-root", type=Path)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    args = parser.parse_args(argv)
    operation = args.action

    if operation == "diagnose" and not args.release:
        result = _error_payload(
            operation,
            ManagerFailure(
                "release_argument_required",
                "为 diagnose 提供 --release 安装副本目录。",
            ),
        )
    elif operation == "activate" and not args.manager_root:
        result = _error_payload(
            operation,
            ManagerFailure("manager_root_argument_required", "为 activate 提供 --manager-root。"),
        )
    elif operation == "activate" and not args.release:
        result = _error_payload(
            operation,
            ManagerFailure("release_argument_required", "为 activate 提供 --release 安装副本目录。"),
        )
    elif operation == "rollback" and not args.manager_root:
        result = _error_payload(
            operation,
            ManagerFailure("manager_root_argument_required", "为 rollback 提供 --manager-root。"),
        )
    else:
        try:
            if operation == "diagnose":
                result = diagnose(args.release, args.python)
            elif operation == "activate":
                result = activate(args.manager_root, args.release, args.python)
            else:
                result = rollback(args.manager_root)
        except ManagerFailure as failure:
            result = _error_payload(operation, failure)
        except subprocess.TimeoutExpired:
            result = _error_payload(
                operation,
                ManagerFailure(
                    "release_verification_timeout",
                    "检查 Python 依赖和本机负载后重试; 未完成的 release 没有被切换为 active.",
                ),
            )
        except OSError as exc:
            result = _unexpected_os_failure(operation, exc)
        except ValueError as exc:
            code_map = {
                "manager_root_must_be_absolute_non_symlink": "invalid_manager_root",
                "manager_root_must_be_outside_source_repository": "manager_root_inside_source_repository",
                "manager_pointer_or_launcher_symlink": "manager_pointer_symlink",
                "manager_pointer_symlink": "manager_pointer_symlink",
            }
            code = code_map.get(str(exc), "operation_invalid_input")
            result = _error_payload(
                operation,
                ManagerFailure(
                    code,
                    "检查 manager root 和 release 参数; 不要覆盖源码仓库或符号链接路径.",
                ),
            )

    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("status") == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
