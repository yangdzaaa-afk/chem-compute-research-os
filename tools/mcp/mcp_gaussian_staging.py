"""Gaussian input and checkpoint staging with exact readback."""
from __future__ import annotations

import json
import os
import posixpath
import re
import shutil
import tarfile
import tempfile
from pathlib import Path

from chem_compute_core.text_hygiene import write_text_lf
from chem_mcp_shared import JsonDict
from mcp_execution_ports import run_remote_process
from mcp_gaussian_contracts import gaussian_remote_boundary as gaussian_remote_boundary
from mcp_gaussian_contracts import (
    validate_gaussian_authorization as validate_gaussian_authorization,
)
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux
from mcp_transfer_ports import _execute_remote_transfer_put, _prepare_authorized_stage_transfer


def remote_stage_gaussian_bundle(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    source = Path(str(arguments["local_bundle_dir"])).resolve()
    remote_workdir = str(arguments["remote_workdir"])
    recursive = bool(arguments.get("recursive"))
    manifest_path = Path(
        str(arguments.get("manifest_path") or source / "gaussian_stage_manifest.json")
    ).resolve()
    if not source.exists():
        return gaussian_remote_boundary(
            {"blockers": ["missing_input"], "local_bundle_dir": str(source)},
            status="BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    try:
        staged_files = gaussian_bundle_stage_files(
            source, recursive=recursive, runtime_files=arguments.get("runtime_files")
        )
    except ValueError as exc:
        return gaussian_remote_boundary(
            {"blockers": [str(exc)]}, status="BLOCK", side_effect_level="P3_remote_file_write"
        )
    if not any(file["relative_path"].lower().endswith((".gjf", ".com")) for file in staged_files):
        return gaussian_remote_boundary(
            {"blockers": ["gaussian_input_missing"], "local_bundle_dir": str(source)},
            status="BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    if backend == "local":
        destination = Path(remote_workdir).resolve()
        reused = False
        if destination.exists() or destination.is_symlink():
            expected_paths = _gaussian_stage_paths(staged_files)
            reused = (
                not Path(remote_workdir).is_symlink()
                and destination.is_dir()
                and {p.relative_to(destination).as_posix() for p in destination.rglob("*")}
                == expected_paths
                and not any(p.is_symlink() for p in destination.rglob("*"))
                and not _gaussian_stage_readback_local(destination, staged_files)[1]
            )
            if not reused:
                return gaussian_remote_boundary(
                    {
                        "blockers": ["remote_stage_destination_exists"],
                        "remote_workdir": str(destination),
                    },
                    status="BLOCK",
                    side_effect_level="P3_remote_file_write",
                )
        if not reused:
            destination.parent.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(prefix=".gaussian-stage.", dir=str(destination.parent)))
            try:
                for file in staged_files:
                    name = str(file["relative_path"])
                    src = source / name
                    dst = staging / name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                os.replace(staging, destination)
                staging = None
            finally:
                if staging is not None:
                    shutil.rmtree(staging, ignore_errors=True)
        files, readback_blockers = _gaussian_stage_readback_local(destination, staged_files)
        manifest = {
            "backend": backend,
            "source": str(source),
            "remote_workdir": str(destination),
            "files": files,
            "readback_verified": not readback_blockers,
            "transfer_summary": {
                "planned_files": len(staged_files),
                "transferred_files": 0,
                "transferred_bytes": 0,
                "local_copied_files": 0 if reused else len(staged_files),
                "reused_files": len(staged_files) if reused else 0,
                "temporary_cleanup": "not_needed" if reused else "removed",
            },
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(manifest_path, json.dumps(manifest, indent=2))
        return gaussian_remote_boundary(
            {
                **manifest,
                "manifest_path": str(manifest_path),
                "output_refs": [str(manifest_path)],
                "blockers": readback_blockers,
            },
            status="ok" if not readback_blockers else "BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    authorization = validate_gaussian_authorization(arguments, action="stage_gaussian_bundle")
    if authorization.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "blockers": ["authorization_ticket_required"],
                "authorization": authorization,
                "local_bundle_dir": str(source),
                "remote_workdir": remote_workdir,
            },
            status="BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    with tempfile.TemporaryDirectory(prefix="chem_compute_gaussian_stage_") as temp_dir:
        archive_path = Path(temp_dir) / "gaussian_bundle.tgz"
        with tarfile.open(archive_path, "w:gz") as archive:
            for file in staged_files:
                name = str(file["relative_path"])
                archive.add(source / name, arcname=name)
        preflight_block, stage_transfer = _prepare_authorized_stage_transfer(
            arguments,
            local_path=archive_path,
            archive_name="gaussian_bundle.tgz",
            authorization=authorization,
        )
        if preflight_block:
            return gaussian_remote_boundary(
                {
                    **preflight_block,
                    "remote_workdir": remote_workdir,
                },
                status="BLOCK",
                side_effect_level="P3_remote_file_write",
            )
        if stage_transfer is None:
            raise RuntimeError("stage transfer preflight returned no receipt")
        resolved_remote_workdir = stage_transfer.resolved_workdir
        remote_archive = stage_transfer.transfer.resolved_remote_path
        mkdir_result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc "
            + quote_linux(_build_gaussian_stage_directory_command(resolved_remote_workdir, staged_files)),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-stage-mkdir",
            side_effect_level="P3_remote_file_write",
        )
        reused = mkdir_result.get("status") == "completed" and (
            "__CHEM_INPUT_REUSED__ 1" in str(mkdir_result.get("stdout") or "").splitlines()
        )
        if reused:
            put_result = {"status": "completed", "reason": "matching_inputs_reused"}
        elif mkdir_result.get("status") == "completed":
            put_result = _execute_remote_transfer_put(stage_transfer.transfer)
        else:
            put_result = {"status": "skipped", "reason": "remote_stage_mkdir_failed"}
    unpack_result = (
        run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc "
            + quote_linux(
                "\n".join(
                    [
                        "set -euo pipefail",
                        "trap " + quote_linux("rm -f -- " + quote_linux(remote_archive)) + " EXIT",
                        f"mkdir -p {quote_linux(resolved_remote_workdir)}",
                        f"tar -xzf {quote_linux(remote_archive)} -C {quote_linux(resolved_remote_workdir)}",
                        f"rm -f -- {quote_linux(remote_archive)}",
                    ]
                )
            ),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-stage-unpack",
            side_effect_level="P3_remote_file_write",
        )
        if put_result.get("status") == "completed" and not reused
        else {"status": "skipped", "reason": "remote_stage_transfer_failed"}
    )
    if reused:
        unpack_result = {"status": "completed", "reason": "matching_inputs_reused"}
    readback_result: JsonDict = {"status": "skipped", "reason": "remote_stage_transfer_failed"}
    readback_files: list[JsonDict] = []
    readback_blockers: list[str] = []
    if unpack_result.get("status") == "completed":
        readback_result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc "
            + quote_linux(
                _build_gaussian_stage_readback_command(resolved_remote_workdir, staged_files)
            ),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-stage-readback",
            side_effect_level="P3_remote_read",
        )
        readback_files, readback_blockers = _parse_gaussian_stage_readback(
            readback_result, staged_files
        )
    if mkdir_result.get("status") != "completed":
        readback_blockers.append("remote_stage_destination_create_failed")
    if put_result.get("status") != "completed":
        readback_blockers.append("remote_stage_transfer_failed")
    if unpack_result.get("status") != "completed":
        readback_blockers.append("remote_stage_unpack_failed")
    manifest = {
        "backend": backend,
        "source": str(source),
        "remote_workdir": resolved_remote_workdir,
        "requested_remote_workdir": remote_workdir,
        "files": readback_files,
        "mkdir_status": mkdir_result.get("status"),
        "put_status": put_result.get("status"),
        "unpack_status": unpack_result.get("status"),
        "readback_status": readback_result.get("status"),
        "readback_verified": not readback_blockers,
        "authorization": stage_transfer.authorization,
        "transfer_summary": {
            "planned_files": len(staged_files),
            "transferred_files": len(staged_files)
            if put_result.get("status") == "completed" and not reused
            else 0,
            "transferred_bytes": sum(int(item["byte_size"]) for item in staged_files)
            if put_result.get("status") == "completed" and not reused
            else 0,
            "reused_files": len(staged_files) if reused else 0,
            "temporary_cleanup": "not_needed" if reused else "removed"
            if unpack_result.get("status") == "completed"
            else "check_required",
        },
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(manifest_path, json.dumps(manifest, indent=2))
    ok = (
        mkdir_result.get("status") == "completed"
        and put_result.get("status") == "completed"
        and unpack_result.get("status") == "completed"
    )
    return gaussian_remote_boundary(
        {
            **manifest,
            "manifest_path": str(manifest_path),
            "mkdir_result": mkdir_result,
            "put_result": put_result,
            "unpack_result": unpack_result,
            "readback_result": readback_result,
            "blockers": list(dict.fromkeys(readback_blockers)),
            "output_refs": [str(manifest_path)],
        },
        status="ok" if ok and not readback_blockers else "BLOCK",
        side_effect_level="P3_remote_file_write",
    )


def gaussian_bundle_stage_files(
    source: Path, *, recursive: bool, runtime_files: list[str] | None = None
) -> list[JsonDict]:
    # Checkpoints are dependencies only when referenced by an input or explicitly
    # selected. Other old outputs and local records remain outside the upload.
    candidates = {
        path for path in (source.rglob("*") if recursive else source.iterdir())
        if path.is_file() and path.suffix.lower() in {".gjf", ".com"}
        and not path.is_symlink()
        and not any(part.startswith(".") for part in path.relative_to(source).parts)
        and not any(parent.is_symlink() for parent in path.parents if parent.is_relative_to(source))
    }
    dependencies = list(runtime_files or [])
    for input_path in sorted(candidates):
        for name in re.findall(
            r"(?im)^\s*%(?:old)?chk\s*=\s*(.+?)\s*$",
            input_path.read_text(encoding="utf-8", errors="replace"),
        ):
            checkpoint = input_path.parent / name.strip("\"'")
            if checkpoint.is_file():
                if not checkpoint.resolve().is_relative_to(source):
                    raise ValueError("gaussian_runtime_file_invalid")
                dependencies.append(checkpoint.relative_to(source).as_posix())
    explicit = set()
    for name in dependencies:
        path = source / name
        if (
            path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(source)
            or any(part.startswith(".") for part in Path(name).parts)
            or any(parent.is_symlink() for parent in path.parents if parent.is_relative_to(source))
        ):
            raise ValueError("gaussian_runtime_file_invalid")
        explicit.add(path.resolve())
    candidates.update(explicit)
    files: list[JsonDict] = []
    for item in sorted(candidates):
        if (
            not item.is_file()
            or item.is_symlink()
            or any(part.startswith(".") for part in item.relative_to(source).parts)
        ):
            continue
        relative = item.relative_to(source).as_posix()
        files.append(
            {
                "name": item.name,
                "relative_path": relative,
                "source": str(item),
                "byte_size": item.stat().st_size,
                "sha256": file_sha256(item),
            }
        )
    return files


def _gaussian_stage_paths(expected_files: list[JsonDict]) -> set[str]:
    paths = set()
    for item in expected_files:
        relative = str(item["relative_path"])
        paths.add(relative)
        parent = posixpath.dirname(relative)
        while parent:
            paths.add(parent)
            parent = posixpath.dirname(parent)
    return paths


def _build_gaussian_stage_directory_command(
    remote_workdir: str, expected_files: list[JsonDict]
) -> str:
    allowed = "|".join(quote_linux("./" + name) for name in sorted(_gaussian_stage_paths(expected_files)))
    checks = []
    for item in expected_files:
        name = quote_linux("./" + str(item["relative_path"]))
        checks.extend([
            f"[ -f {name} ] && [ ! -L {name} ] || exit 73",
            f"digest=$(sha256sum -- {name})",
            f"[ \"${{digest%% *}}\" = {quote_linux(str(item['sha256']))} ] || exit 73",
        ])
    return "\n".join([
        "set -euo pipefail",
        f"if [ -e {quote_linux(remote_workdir)} ] || [ -L {quote_linux(remote_workdir)} ]; then",
        "  printf 'gaussian_stage_check|existing_directory\\n'",
        f"  [ -d {quote_linux(remote_workdir)} ] && [ ! -L {quote_linux(remote_workdir)} ] || exit 73",
        f"  cd -- {quote_linux(remote_workdir)}",
        "  while IFS= read -r -d '' entry; do",
        '    [ ! -L "$entry" ] || exit 73',
        f'    case "$entry" in {allowed}) ;; *) exit 73;; esac',
        "  done < <(find . -mindepth 1 -print0)",
        *["  " + check for check in checks],
        "  printf '__CHEM_INPUT_REUSED__ 1\\n'",
        "else",
        f"  mkdir -p -- {quote_linux(posixpath.dirname(remote_workdir.rstrip('/')) or '/')}",
        f"  mkdir -- {quote_linux(remote_workdir)}",
        "  printf '__CHEM_INPUT_REUSED__ 0\\n'",
        "fi",
    ])


def _gaussian_stage_readback_local(
    destination: Path, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    files: list[JsonDict] = []
    blockers: list[str] = []
    for expected in expected_files:
        relative_path = str(expected["relative_path"]).replace("\\", "/")
        path = destination / relative_path
        expected_size = int(expected["byte_size"])
        expected_sha256 = str(expected["sha256"])
        exists = path.is_file()
        actual_size = path.stat().st_size if exists else None
        actual_sha256 = file_sha256(path) if exists else None
        record = {
            "name": Path(relative_path).name,
            "relative_path": relative_path,
            "path": str(path),
            "byte_size": actual_size,
            "sha256": actual_sha256,
            "expected_byte_size": expected_size,
            "expected_sha256": expected_sha256,
        }
        files.append(record)
        if not exists:
            blockers.append(f"remote_stage_file_missing:{relative_path}")
        elif actual_size != expected_size:
            blockers.append(f"remote_stage_byte_size_mismatch:{relative_path}")
        elif actual_sha256 != expected_sha256:
            blockers.append(f"remote_stage_sha256_mismatch:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def _build_gaussian_stage_readback_command(
    remote_workdir: str, expected_files: list[JsonDict]
) -> str:
    names = " ".join(quote_linux(str(item["relative_path"])) for item in expected_files)
    return "\n".join(
        [
            "set -euo pipefail",
            f"cd -- {quote_linux(remote_workdir)}",
            "for relative_path in " + names + "; do",
            '  if [ ! -f "$relative_path" ]; then',
            "    printf 'gaussian_stage_readback_block|missing|%s\\n' \"$relative_path\" >&2",
            "    exit 74",
            "  fi",
            '  byte_size=$(wc -c < "$relative_path" | tr -d "[:space:]")',
            "  content_sha256=$(sha256sum -- \"$relative_path\" | awk '{print $1}')",
            '  printf "%s\\t%s\\t%s\\n" "$relative_path" "$byte_size" "$content_sha256"',
            "done",
        ]
    )


def _parse_gaussian_stage_readback(
    result: JsonDict, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    expected = {str(item["relative_path"]).replace("\\", "/"): item for item in expected_files}
    files: list[JsonDict] = []
    blockers: list[str] = []
    if result.get("status") not in {"completed", "ok"}:
        blockers.append("remote_stage_readback_failed")
    for raw_line in str(result.get("stdout") or "").splitlines():
        parts = raw_line.split("\t")
        if len(parts) != 3:
            continue
        relative_path, raw_size, actual_sha256 = parts
        relative_path = relative_path.replace("\\", "/")
        if relative_path not in expected:
            blockers.append(f"remote_stage_readback_unexpected_file:{relative_path}")
            continue
        try:
            byte_size = int(raw_size)
        except ValueError:
            blockers.append(f"remote_stage_readback_invalid_size:{relative_path}")
            continue
        item = expected[relative_path]
        expected_size = int(item["byte_size"])
        expected_sha256 = str(item["sha256"])
        files.append(
            {
                "name": Path(relative_path).name,
                "relative_path": relative_path,
                "byte_size": byte_size,
                "sha256": actual_sha256,
                "expected_byte_size": expected_size,
                "expected_sha256": expected_sha256,
            }
        )
        if byte_size != expected_size:
            blockers.append(f"remote_stage_byte_size_mismatch:{relative_path}")
        if actual_sha256 != expected_sha256:
            blockers.append(f"remote_stage_sha256_mismatch:{relative_path}")
    observed = {str(item["relative_path"]) for item in files}
    for relative_path in expected:
        if relative_path not in observed:
            blockers.append(f"remote_stage_file_missing:{relative_path}")
    return files, list(dict.fromkeys(blockers))
