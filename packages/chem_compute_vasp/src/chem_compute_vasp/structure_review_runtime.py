from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

if __package__:
    from .structure_review_profiles import (
        RawVaspRenderRequest,
        RenderIntegrityError,
    )
else:
    from structure_review_profiles import (  # type: ignore[no-redef]
        RawVaspRenderRequest,
        RenderIntegrityError,
    )

_PROCESS_FIELDS = {
    "schema_version",
    "process_id",
    "chain_id",
    "backend_id",
    "backend_version",
    "parser_path_id",
    "parser_version",
    "renderer_id",
    "renderer_version",
    "interpreter",
    "operating_system",
    "package_versions",
    "source_identity",
    "loaded_inputs",
}
RuntimeManifestLoader = Callable[[str, str, str], Mapping[str, object]]
RuntimeManifestWriter = Callable[[str, Mapping[str, object]], tuple[str, str]]


def runtime_source_files_for_process(process_id: str) -> tuple[Path, ...]:
    package_dir = Path(__file__).resolve().parent
    renderer = "render_ovito.py" if process_id.startswith("a.") else "render_pyvista.py"
    return (
        package_dir / renderer,
        package_dir / "structure_review_coverage.py",
        package_dir / "structure_review_profiles.py",
        package_dir / "structure_review_rules.py",
        package_dir / "structure_review_runtime.py",
    )


def build_runtime_process_manifest(
    request: RawVaspRenderRequest,
    *,
    process_id: str,
    chain_id: str,
    package_versions: Mapping[str, str],
    loaded_inputs: Mapping[str, str],
    source_files: Sequence[Path],
) -> dict[str, object]:
    return {
        "schema_version": "chem_compute_vasp.runtime_process.v1",
        "process_id": process_id,
        "chain_id": chain_id,
        "backend_id": request.profile.backend_id,
        "backend_version": request.profile.backend_version,
        "parser_path_id": request.profile.parser_path_id,
        "parser_version": request.profile.parser_version,
        "renderer_id": request.profile.renderer_id,
        "renderer_version": request.profile.renderer_version,
        "interpreter": {
            "path": str(Path(sys.executable).absolute()),
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
        },
        "operating_system": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
        },
        "package_versions": dict(sorted(package_versions.items())),
        "source_identity": _source_identity(source_files),
        "loaded_inputs": dict(sorted(loaded_inputs.items())),
    }


def build_validated_runtime_audit_payload(
    request: RawVaspRenderRequest,
    refs: object,
    *,
    scene_sha256: str,
    camera_sha256: str,
    render_config_sha256: str,
    load_manifest: RuntimeManifestLoader,
    expected_interpreters: Mapping[str, Path] | None = None,
    source_files_by_process: Mapping[str, Sequence[Path]] | None = None,
) -> dict[str, object]:
    expected = _expectations(
        request,
        scene_sha256=scene_sha256,
        camera_sha256=camera_sha256,
        render_config_sha256=render_config_sha256,
    )
    items = _mapping_sequence(refs, "runtime_processes")
    if tuple(str(item.get("process_id")) for item in items) != tuple(expected):
        raise RenderIntegrityError("runtime_process_ids_mismatch")
    normalized = []
    for item, (process_id, (chain_id, packages, inputs)) in zip(
        items, expected.items(), strict=True
    ):
        if set(item) != {"process_id", "manifest_file", "manifest_sha256"}:
            raise RenderIntegrityError(f"runtime_process_ref_invalid:{process_id}")
        file_name = _nonempty_string(item.get("manifest_file"), "runtime_manifest_file")
        digest = _sha256(item.get("manifest_sha256"), "runtime_manifest_sha256")
        validate_runtime_process_manifest(
            load_manifest(file_name, digest, process_id),
            request,
            process_id=process_id,
            chain_id=chain_id,
            required_packages=packages,
            loaded_inputs=inputs,
            expected_interpreter=(
                None if expected_interpreters is None else expected_interpreters.get(process_id)
            ),
            source_files=(
                None if source_files_by_process is None else source_files_by_process.get(process_id)
            ),
        )
        normalized.append(
            {"process_id": process_id, "manifest_file": file_name, "manifest_sha256": digest}
        )
    return {
        "schema_version": "chem_compute_vasp.runtime_audit.v1",
        "backend_id": request.profile.backend_id,
        "raw_input_sha256": request.raw_input_sha256,
        "processes": normalized,
    }


def write_validated_runtime_audit(
    request: RawVaspRenderRequest,
    refs: object,
    *,
    scene_sha256: str,
    camera_sha256: str,
    render_config_sha256: str,
    load_manifest: RuntimeManifestLoader,
    write_manifest: RuntimeManifestWriter,
    expected_interpreters: Mapping[str, Path] | None = None,
    source_files_by_process: Mapping[str, Sequence[Path]] | None = None,
) -> tuple[str, str]:
    payload = build_validated_runtime_audit_payload(
        request,
        refs,
        scene_sha256=scene_sha256,
        camera_sha256=camera_sha256,
        render_config_sha256=render_config_sha256,
        load_manifest=load_manifest,
        expected_interpreters=expected_interpreters,
        source_files_by_process=source_files_by_process,
    )
    return write_manifest("runtime-audit", payload)


def validate_runtime_audit(
    request: RawVaspRenderRequest,
    audit: Mapping[str, object],
    *,
    scene_sha256: str,
    camera_sha256: str,
    render_config_sha256: str,
    load_manifest: RuntimeManifestLoader,
    expected_interpreters: Mapping[str, Path] | None = None,
    source_files_by_process: Mapping[str, Sequence[Path]] | None = None,
) -> None:
    expected = build_validated_runtime_audit_payload(
        request,
        audit.get("processes"),
        scene_sha256=scene_sha256,
        camera_sha256=camera_sha256,
        render_config_sha256=render_config_sha256,
        load_manifest=load_manifest,
        expected_interpreters=expected_interpreters,
        source_files_by_process=source_files_by_process,
    )
    if dict(audit) != expected:
        raise RenderIntegrityError("runtime_audit_manifest_mismatch")


def validate_runtime_process_manifest(
    manifest: Mapping[str, object],
    request: RawVaspRenderRequest,
    *,
    process_id: str,
    chain_id: str,
    required_packages: Mapping[str, str],
    loaded_inputs: Mapping[str, str],
    source_files: Sequence[Path] | None = None,
    expected_interpreter: Path | None = None,
) -> None:
    if set(manifest) != _PROCESS_FIELDS:
        raise RenderIntegrityError(f"runtime_process_fields_mismatch:{process_id}")
    expected = {
        "schema_version": "chem_compute_vasp.runtime_process.v1",
        "process_id": process_id,
        "chain_id": chain_id,
        "backend_id": request.profile.backend_id,
        "backend_version": request.profile.backend_version,
        "parser_path_id": request.profile.parser_path_id,
        "parser_version": request.profile.parser_version,
        "renderer_id": request.profile.renderer_id,
        "renderer_version": request.profile.renderer_version,
        "loaded_inputs": dict(sorted(loaded_inputs.items())),
    }
    if any(manifest.get(field) != value for field, value in expected.items()):
        raise RenderIntegrityError(f"runtime_process_identity_mismatch:{process_id}")
    interpreter = manifest.get("interpreter")
    if (
        not isinstance(interpreter, Mapping)
        or set(interpreter)
        != {
            "path",
            "python_implementation",
            "python_version",
        }
        or not Path(str(interpreter.get("path"))).is_absolute()
    ):
        raise RenderIntegrityError(f"runtime_interpreter_invalid:{process_id}")
    if not all(
        isinstance(interpreter[field], str) and interpreter[field]
        for field in ("path", "python_implementation", "python_version")
    ):
        raise RenderIntegrityError(f"runtime_interpreter_invalid:{process_id}")
    if expected_interpreter is not None and _interpreter_location(
        Path(str(interpreter["path"]))
    ) != _interpreter_location(expected_interpreter):
        raise RenderIntegrityError(f"runtime_interpreter_mismatch:{process_id}")
    operating_system = manifest.get("operating_system")
    if (
        not isinstance(operating_system, Mapping)
        or set(operating_system)
        != {
            "system",
            "release",
            "version",
            "machine",
        }
        or not all(isinstance(value, str) and value for value in operating_system.values())
    ):
        raise RenderIntegrityError(f"runtime_operating_system_invalid:{process_id}")
    packages = manifest.get("package_versions")
    if not isinstance(packages, Mapping) or not required_packages.items() <= packages.items():
        raise RenderIntegrityError(f"runtime_package_versions_mismatch:{process_id}")
    probe_interpreter = (
        expected_interpreter if expected_interpreter is not None else Path(str(interpreter["path"]))
    )
    if required_packages and _probe_package_versions(
        probe_interpreter,
        tuple(required_packages),
    ) != dict(required_packages):
        raise RenderIntegrityError(f"runtime_package_probe_mismatch:{process_id}")
    source_identity = manifest.get("source_identity")
    _validate_source_identity(source_identity, process_id)
    expected_source_identity = _source_identity(
        tuple(source_files)
        if source_files is not None
        else runtime_source_files_for_process(process_id)
    )
    if source_identity != expected_source_identity:
        raise RenderIntegrityError(f"runtime_source_identity_mismatch:{process_id}")


def _expectations(
    request: RawVaspRenderRequest,
    *,
    scene_sha256: str,
    camera_sha256: str,
    render_config_sha256: str,
) -> dict[str, tuple[str, dict[str, str], dict[str, str]]]:
    if request.profile.backend_id == "ovito-tachyon":
        return {
            "a.ovito.raw-parse-tachyon-render": (
                "A",
                {"ovito": request.profile.parser_version},
                {"raw_input_sha256": request.raw_input_sha256},
            )
        }
    return {
        "b.ase.raw-parse": (
            "B",
            {"ase": request.profile.parser_version},
            {"raw_input_sha256": request.raw_input_sha256},
        ),
        "b.pyvista-vtk.dto-render": (
            "B",
            {"pyvista": "0.48.4", "vtk": "9.6.2"},
            {
                "request_raw_input_sha256": request.raw_input_sha256,
                "scene_manifest_sha256": scene_sha256,
                "camera_manifest_sha256": camera_sha256,
                "render_config_sha256": render_config_sha256,
            },
        ),
    }


def _validate_source_identity(value: object, process_id: str) -> None:
    if not isinstance(value, Mapping) or set(value) != {
        "git_commit",
        "git_dirty",
        "git_status_sha256",
        "files_sha256",
    }:
        raise RenderIntegrityError(f"runtime_source_identity_invalid:{process_id}")
    files = value["files_sha256"]
    if not isinstance(files, Mapping) or not files:
        raise RenderIntegrityError(f"runtime_source_identity_invalid:{process_id}")
    for digest in files.values():
        _sha256(digest, "runtime_source_file_sha256")
    commit, dirty, status = value["git_commit"], value["git_dirty"], value["git_status_sha256"]
    if commit is None:
        if dirty is not None or status is not None:
            raise RenderIntegrityError(f"runtime_git_identity_invalid:{process_id}")
    elif not isinstance(commit, str) or len(commit) not in {40, 64}:
        raise RenderIntegrityError(f"runtime_git_identity_invalid:{process_id}")
    else:
        _sha256(status, "runtime_git_status_sha256")
        if not isinstance(dirty, bool):
            raise RenderIntegrityError(f"runtime_git_identity_invalid:{process_id}")


def _source_identity(source_files: Sequence[Path]) -> dict[str, object]:
    resolved = tuple(sorted({path.resolve() for path in source_files}, key=str))
    if not resolved:
        raise RenderIntegrityError("runtime_source_files_empty")
    files_sha256 = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in resolved}
    root = next((parent for parent in resolved[0].parents if (parent / ".git").exists()), None)
    commit = status = None
    if root is not None:
        relative = tuple(path.relative_to(root).as_posix() for path in resolved)
        commit = _git_output(root, ("rev-parse", "HEAD"))
        status = _git_output(
            root,
            ("status", "--porcelain=v1", "--untracked-files=all", "--", *relative),
        )
    return {
        "git_commit": commit,
        "git_dirty": None if status is None else bool(status),
        "git_status_sha256": (
            None if status is None else hashlib.sha256(status.encode("utf-8")).hexdigest()
        ),
        "files_sha256": files_sha256,
    }


def _git_output(root: Path, arguments: Sequence[str]) -> str | None:
    git_command = shutil.which("git")
    if git_command is None:
        return None
    command: tuple[str, ...] = (
        git_command,
        "-c",
        f"safe.directory={root.as_posix()}",
        "-C",
        str(root),
        *arguments,
    )
    try:
        if Path(git_command).suffix.casefold() in {".bat", ".cmd"}:
            completed = subprocess.run(
                subprocess.list2cmdline(command),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
                shell=True,
            )
        else:
            completed = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout.strip() if completed.returncode == 0 else None


def _interpreter_location(interpreter: Path) -> str:
    # Resolving the final symlink bypasses pyvenv.cfg and merges unrelated venvs.
    path = interpreter.absolute()
    return os.path.normcase(str(path.parent.resolve() / path.name))


def _probe_package_versions(interpreter: Path, package_names: Sequence[str]) -> dict[str, str]:
    command = (
        str(interpreter),
        str(Path(__file__).resolve()),
        "--probe-packages",
        *sorted(set(package_names)),
    )
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RenderIntegrityError("runtime_package_probe_failed") from exc
    if completed.returncode != 0:
        raise RenderIntegrityError("runtime_package_probe_failed")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RenderIntegrityError("runtime_package_probe_invalid") from exc
    if not isinstance(payload, dict) or set(payload) != set(package_names):
        raise RenderIntegrityError("runtime_package_probe_invalid")
    if not all(isinstance(name, str) and isinstance(value, str) for name, value in payload.items()):
        raise RenderIntegrityError("runtime_package_probe_invalid")
    return payload


def _mapping_sequence(value: object, field: str) -> tuple[Mapping[str, object], ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise RenderIntegrityError(f"{field}_must_be_sequence")
    result: list[Mapping[str, object]] = []
    for item in value:
        if not isinstance(item, Mapping):
            raise RenderIntegrityError(f"{field}_item_must_be_mapping")
        result.append(item)
    return tuple(result)


def _nonempty_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise RenderIntegrityError(f"{field}_must_be_nonempty_string")
    return value


def _sha256(value: object, field: str) -> str:
    text = _nonempty_string(value, field)
    if len(text) != 64 or any(character not in "0123456789abcdef" for character in text):
        raise RenderIntegrityError(f"{field}_must_be_sha256")
    return text


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-packages", nargs="+", required=True)
    args = parser.parse_args(argv)
    payload = {}
    try:
        for package_name in args.probe_packages:
            payload[package_name] = version(package_name)
    except PackageNotFoundError as exc:
        print(f"package_missing:{exc.name}", file=sys.stderr)
        return 1
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "build_runtime_process_manifest",
    "runtime_source_files_for_process",
    "validate_runtime_audit",
    "write_validated_runtime_audit",
]
