"""Approved VASP input materialization and byte readback."""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import shutil
import tarfile
import tempfile
from pathlib import Path

from chem_compute_core.text_hygiene import write_text_lf
from chem_mcp_shared import JsonDict
from mcp_execution_ports import run_remote_process
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux
from mcp_remote_admission import remote_policy_block as remote_policy_block
from mcp_transfer_ports import _execute_remote_transfer_put, _prepare_authorized_stage_transfer
from mcp_vasp_prepare import VASP_INPUT_BUNDLE_FILES as VASP_INPUT_BUNDLE_FILES
from servers.authorization import validate_authorization_ticket_scope, validate_project_lease_scope


def remote_stage_vasp_input_bundle(arguments: JsonDict) -> JsonDict:
    return {
        "status": "BLOCK",
        "failure_class": "submission_entrypoint_policy",
        "blockers": ["immutable_vasp_staging_service_required"],
        "backend": str(arguments.get("backend") or "remote").lower(),
        "local_bundle_dir": optional_string(arguments.get("local_bundle_dir")),
        "remote_workdir": optional_string(arguments.get("remote_workdir")),
        "submission_performed": False,
        "resubmission_permitted": True,
        "can_promote_to_success": False,
        "side_effect_level": "P0_readonly",
    }


def _vasp_materialization_files(source: Path) -> list[JsonDict]:
    files: list[JsonDict] = []
    for name in VASP_INPUT_BUNDLE_FILES:
        path = source / name
        if not path.is_file() or path.is_symlink():
            continue
        files.append(
            {
                "name": name,
                "relative_path": name,
                "source": str(path),
                "byte_size": path.stat().st_size,
                "sha256": file_sha256(path),
            }
        )
    return files


def _vasp_materialization_local_readback(
    destination: Path, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    files: list[JsonDict] = []
    blockers: list[str] = []
    expected_names = {str(item["relative_path"]): item for item in expected_files}
    for relative_path, expected in expected_names.items():
        path = destination / relative_path
        exists = path.is_file() and not path.is_symlink()
        actual_size = path.stat().st_size if exists else None
        actual_sha256 = file_sha256(path) if exists else None
        record = {
            "name": relative_path,
            "relative_path": relative_path,
            "path": str(path),
            "byte_size": actual_size,
            "sha256": actual_sha256,
            "expected_byte_size": int(expected["byte_size"]),
            "expected_sha256": str(expected["sha256"]),
        }
        files.append(record)
        if not exists:
            blockers.append(f"vasp_materialization_file_missing:{relative_path}")
        elif actual_size != int(expected["byte_size"]):
            blockers.append(f"vasp_materialization_byte_size_mismatch:{relative_path}")
        elif actual_sha256 != str(expected["sha256"]):
            blockers.append(f"vasp_materialization_sha256_mismatch:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def _build_vasp_materialization_readback_command(
    remote_workdir: str, expected_files: list[JsonDict]
) -> str:
    names = " ".join(quote_linux(str(item["relative_path"])) for item in expected_files)
    return "\n".join(
        [
            "set -euo pipefail",
            f"cd -- {quote_linux(remote_workdir)}",
            "for relative_path in " + names + "; do",
            '  if [ ! -f "$relative_path" ] || [ -L "$relative_path" ]; then',
            "    printf 'vasp_materialization_readback_block|missing|%s\\n' \"$relative_path\" >&2",
            "    exit 74",
            "  fi",
            '  byte_size=$(wc -c < "$relative_path" | tr -d "[:space:]")',
            "  content_sha256=$(sha256sum -- \"$relative_path\" | awk '{print $1}')",
            '  printf "%s\\t%s\\t%s\\n" "$relative_path" "$byte_size" "$content_sha256"',
            "done",
        ]
    )


def _parse_vasp_materialization_readback(
    result: JsonDict, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    expected = {str(item["relative_path"]): item for item in expected_files}
    files: list[JsonDict] = []
    blockers: list[str] = []
    if result.get("status") not in {"completed", "ok"}:
        blockers.append("vasp_materialization_readback_failed")
    for raw_line in str(result.get("stdout") or "").splitlines():
        parts = raw_line.split("\t")
        if len(parts) != 3:
            continue
        relative_path, raw_size, actual_sha256 = parts
        if relative_path not in expected:
            blockers.append(f"vasp_materialization_unexpected_file:{relative_path}")
            continue
        try:
            byte_size = int(raw_size)
        except ValueError:
            blockers.append(f"vasp_materialization_invalid_size:{relative_path}")
            continue
        item = expected[relative_path]
        expected_size = int(item["byte_size"])
        expected_sha256 = str(item["sha256"])
        files.append(
            {
                "name": relative_path,
                "relative_path": relative_path,
                "byte_size": byte_size,
                "sha256": actual_sha256,
                "expected_byte_size": expected_size,
                "expected_sha256": expected_sha256,
            }
        )
        if byte_size != expected_size:
            blockers.append(f"vasp_materialization_byte_size_mismatch:{relative_path}")
        if actual_sha256 != expected_sha256:
            blockers.append(f"vasp_materialization_sha256_mismatch:{relative_path}")
    observed = {str(item["relative_path"]) for item in files}
    for relative_path in expected:
        if relative_path not in observed:
            blockers.append(f"vasp_materialization_file_missing:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def _build_vasp_materialization_directory_command(
    remote_workdir: str, expected_files: list[JsonDict]
) -> str:
    names = "|".join(str(item["relative_path"]) for item in expected_files)
    checks = [
        f"test \"$(sha256sum -- {quote_linux(posixpath.join(remote_workdir, str(item['relative_path'])))} | awk '{{print $1}}')\" = {quote_linux(str(item['sha256']))}"
        for item in expected_files
    ]
    return "\n".join(
        [
            "set -euo pipefail",
            f"destination={quote_linux(remote_workdir)}",
            f"mkdir -p -- {quote_linux(posixpath.dirname(remote_workdir.rstrip('/')) or '/')}",
            'if [ -e "$destination" ] || [ -L "$destination" ]; then',
            '  test -d "$destination"; test ! -L "$destination"',
            '  while IFS= read -r existing; do',
            '    test ! -L "$existing"',
            '    relative=${existing#"$destination"/}',
            '    case "$relative" in',
            f"      {names}) test -f \"$existing\";;",
            "      *) printf 'vasp_materialization_block|existing_content_conflict\\n' >&2; exit 73;;",
            "    esac",
            '  done < <(find "$destination" -mindepth 1 -maxdepth 1 -print)',
            *["  " + check for check in checks],
            "  printf '__CHEM_VASP_MATERIALIZATION_REUSED__\\n'",
            "  exit 0",
            "fi",
            'mkdir -- "$destination"',
        ]
    )


def materialize_vasp_input_bundle(arguments: JsonDict) -> JsonDict:
    """Write an approved VASP input bundle once and verify every byte before success."""
    backend = str(arguments.get("backend") or "remote").lower()
    source = Path(str(arguments["local_bundle_dir"])).expanduser().resolve()
    requested_workdir = str(arguments["remote_workdir"])
    manifest_path = Path(
        optional_string(arguments.get("manifest_path")) or source / "vasp_stage_manifest.json"
    ).expanduser().resolve()
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    if not source.is_dir():
        return remote_policy_block(
            failure_class="vasp_materialization_input_policy",
            blocker="vasp_materialization_source_missing",
            local_bundle_dir=str(source),
            side_effect_level="P4_remote_file_write"
            if backend != "local"
            else "P2_local_file_write",
        )
    expected_files = _vasp_materialization_files(source)
    missing = [
        name
        for name in VASP_INPUT_BUNDLE_FILES
        if name not in {item["name"] for item in expected_files}
    ]
    if missing:
        return remote_policy_block(
            failure_class="vasp_materialization_input_policy",
            blocker="vasp_materialization_required_file_missing",
            missing_files=missing,
            side_effect_level="P4_remote_file_write"
            if backend != "local"
            else "P2_local_file_write",
        )
    bundle_descriptor = [
        {
            "name": str(item["name"]),
            "byte_size": int(item["byte_size"]),
            "sha256": str(item["sha256"]),
        }
        for item in expected_files
    ]
    bundle_hash = hashlib.sha256(
        json.dumps(bundle_descriptor, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    generated_refs = {
        "input_bundle_ref": f"input-bundle:{bundle_hash}",
        "input_bundle_manifest_ref": f"input-manifest:{bundle_hash}",
        "input_bundle_gate_ref": f"input-gate:{bundle_hash}",
    }
    gate_status = str(arguments.get("input_bundle_gate_status") or "PASS").upper()
    if gate_status not in {"PASS", "OK"}:
        return remote_policy_block(
            failure_class="vasp_materialization_authority",
            blocker="vasp_materialization_input_bundle_gate_required",
            side_effect_level="P4_remote_file_write"
            if backend != "local"
            else "P2_local_file_write",
        )
    refs = {
        name: optional_string(arguments.get(name)) or generated_refs[name]
        for name in ["input_bundle_ref", "input_bundle_manifest_ref", "input_bundle_gate_ref"]
    }

    if backend == "local":
        return _materialize_local_vasp_inputs(
            arguments, source=source, requested_workdir=requested_workdir,
            manifest_path=manifest_path, expected_files=expected_files, refs=refs,
        )
    return _materialize_remote_vasp_inputs(
        arguments, source=source, requested_workdir=requested_workdir,
        manifest_path=manifest_path, expected_files=expected_files, refs=refs,
        backend=backend, timeout_seconds=timeout_seconds,
    )


def _materialize_local_vasp_inputs(
    arguments, *, source, requested_workdir, manifest_path, expected_files, refs,
):
    backend = "local"
    destination_input = Path(requested_workdir).expanduser()
    destination = destination_input.resolve()
    if destination_input.is_symlink():
        return remote_policy_block(
            failure_class="vasp_materialization_destination_policy",
            blocker="vasp_materialization_destination_exists",
            remote_workdir=str(destination),
            side_effect_level="P2_local_file_write",
        )
    if destination.exists():
        if not destination.is_dir() or destination.is_symlink():
            return remote_policy_block(
                failure_class="vasp_materialization_destination_policy",
                blocker="vasp_materialization_destination_exists",
                remote_workdir=str(destination),
                side_effect_level="P2_local_file_write",
            )
        existing_names = {item.name for item in destination.iterdir()}
        expected_names = {str(item["relative_path"]) for item in expected_files}
        readback_files, readback_blockers = _vasp_materialization_local_readback(
            destination, expected_files
        )
        unsafe_entries = [
            item.name
            for item in destination.iterdir()
            if item.is_symlink() or not item.is_file()
        ]
        if existing_names != expected_names or unsafe_entries or readback_blockers:
            return remote_policy_block(
                failure_class="vasp_materialization_destination_policy",
                blocker="vasp_materialization_existing_content_conflict",
                remote_workdir=str(destination),
                conflicting_entries=sorted(unsafe_entries),
                readback_blockers=readback_blockers,
                side_effect_level="P2_local_file_write",
            )
        manifest = {
            "contract_version": "chem_compute_vasp.remote_materialization.v1",
            "backend": backend,
            "source": str(source),
            "remote_workdir": str(destination),
            "files": readback_files,
            "readback_verified": True,
            "input_bundle_refs": refs,
            "materialization_performed": False,
            "reused_existing_inputs": True,
            "transfer_summary": {
                "planned_files": len(expected_files),
                "transferred_files": 0,
                "transferred_bytes": 0,
                "reused_files": len(expected_files),
                "temporary_cleanup": "not_needed",
            },
        }
        if arguments.get("record_manifest", True):
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            write_text_lf(manifest_path, json.dumps(manifest, indent=2))
        return {
            **manifest,
            "status": "ok",
            **({"manifest_path": str(manifest_path)} if arguments.get("record_manifest", True) else {}),
            "blockers": [],
            "side_effect_level": "P2_local_file_write",
            "can_promote_to_success": False,
        }
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=".vasp-materialization.", dir=str(destination.parent))
    )
    try:
        for item in expected_files:
            shutil.copy2(
                source / str(item["relative_path"]), staging / str(item["relative_path"])
            )
        os.replace(staging, destination)
        staging = None
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
    readback_files, readback_blockers = _vasp_materialization_local_readback(
        destination, expected_files
    )
    manifest = {
        "contract_version": "chem_compute_vasp.remote_materialization.v1",
        "backend": backend,
        "source": str(source),
        "remote_workdir": str(destination),
        "files": readback_files,
        "readback_verified": not readback_blockers,
        "input_bundle_refs": refs,
        "materialization_performed": not readback_blockers,
        "reused_existing_inputs": False,
        "transfer_summary": {
            "planned_files": len(expected_files),
            "transferred_files": 0,
            "transferred_bytes": 0,
            "local_copied_files": len(expected_files),
            "reused_files": 0,
            "temporary_cleanup": "removed",
        },
    }
    if arguments.get("record_manifest", True):
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(manifest_path, json.dumps(manifest, indent=2))
    return {
        **manifest,
        "status": "ok" if not readback_blockers else "BLOCK",
        **({"manifest_path": str(manifest_path)} if arguments.get("record_manifest", True) else {}),
        "blockers": readback_blockers,
        "side_effect_level": "P2_local_file_write",
        "can_promote_to_success": False,
    }


def _materialize_remote_vasp_inputs(
    arguments, *, source, requested_workdir, manifest_path, expected_files, refs,
    backend, timeout_seconds,
):
    target = normalize_remote_target(optional_string(arguments.get("target")))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    authorization = (
        validate_authorization_ticket_scope(
            ticket_path=ticket_path or "",
            command_candidates=["vasp_materialize_input_bundle"],
            target=target,
            remote_paths=[requested_workdir],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=[str(item["name"]) for item in expected_files],
            require_exact_command=False,
        )
        if ticket_path
        else validate_project_lease_scope(
            arguments,
            target=target,
            engine="vasp",
            operation="prepare",
            remote_paths=[requested_workdir],
        )
    )
    if authorization.get("status") != "authorized":
        return remote_policy_block(
            failure_class="authorization_required",
            blocker="authorization_ticket_required"
            if not authorization.get("blockers")
            else str(authorization["blockers"][0]),
            authorization=authorization,
            remote_workdir=requested_workdir,
            side_effect_level="P4_remote_file_write",
        )

    with tempfile.TemporaryDirectory(prefix="chem_compute_vasp_stage_") as temp_dir:
        archive_path = Path(temp_dir) / "vasp_input_bundle.tgz"
        with tarfile.open(archive_path, "w:gz") as archive:
            for item in expected_files:
                archive.add(
                    source / str(item["relative_path"]),
                    arcname=str(item["relative_path"]),
                    recursive=False,
                )
        preflight_block, stage_transfer = _prepare_authorized_stage_transfer(
            {**arguments, "remote_workdir": requested_workdir},
            local_path=archive_path,
            archive_name="vasp_input_bundle.tgz",
            authorization=authorization,
        )
        if preflight_block or stage_transfer is None:
            return preflight_block or remote_policy_block(
                failure_class="remote_path_policy",
                blocker="vasp_materialization_transfer_preflight_failed",
                side_effect_level="P4_remote_file_write",
            )
        resolved_workdir = stage_transfer.resolved_workdir
        remote_archive = stage_transfer.transfer.resolved_remote_path
        directory_command = _build_vasp_materialization_directory_command(
            resolved_workdir, expected_files
        )
        mkdir_result = run_remote_process(
            target=target,
            remote_command="bash -lc "
            + quote_linux(directory_command),
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id="remote-vasp-materialization-mkdir",
            side_effect_level="P4_remote_file_write",
        )
        reused = "__CHEM_VASP_MATERIALIZATION_REUSED__" in str(mkdir_result.get("stdout") or "")
        if mkdir_result.get("status") != "completed":
            put_result = {"status": "skipped"}
        elif reused:
            put_result = {"status": "completed", "reused": True}
        else:
            put_result = _execute_remote_transfer_put(stage_transfer.transfer)
        if put_result.get("status") != "completed":
            unpack_result = {"status": "skipped"}
        elif reused:
            unpack_result = {"status": "completed", "reused": True}
        else:
            unpack_result = run_remote_process(
                target=target,
                remote_command="bash -lc "
                + quote_linux(
                    "\n".join(
                        [
                            "set -euo pipefail",
                            "trap " + quote_linux("rm -f -- " + quote_linux(remote_archive)) + " EXIT",
                            f"tar -xzf {quote_linux(remote_archive)} -C {quote_linux(resolved_workdir)}",
                            f"rm -f -- {quote_linux(remote_archive)}",
                        ]
                    )
                ),
                timeout_seconds=timeout_seconds,
                expected_outputs=[],
                tool_id="remote-vasp-materialization-unpack",
                side_effect_level="P4_remote_file_write",
            )
    readback_result = (
        run_remote_process(
            target=target,
            remote_command="bash -lc "
            + quote_linux(
                _build_vasp_materialization_readback_command(resolved_workdir, expected_files)
            ),
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id="remote-vasp-materialization-readback",
            side_effect_level="P3_remote_read",
        )
        if unpack_result.get("status") == "completed"
        else {"status": "skipped"}
    )
    if (
        mkdir_result.get("status") != "completed"
        and "vasp_materialization_block|existing_content_conflict"
        in str(mkdir_result.get("stderr") or "")
    ):
        readback_files, readback_blockers = [], ["vasp_materialization_existing_content_conflict"]
    else:
        readback_files, readback_blockers = _parse_vasp_materialization_readback(
            readback_result, expected_files
        )
        if mkdir_result.get("status") != "completed":
            readback_blockers.append("vasp_materialization_destination_create_failed")
        if put_result.get("status") != "completed":
            readback_blockers.append("vasp_materialization_transfer_failed")
        if unpack_result.get("status") != "completed":
            readback_blockers.append("vasp_materialization_unpack_failed")
    manifest = {
        "contract_version": "chem_compute_vasp.remote_materialization.v1",
        "backend": backend,
        "source": str(source),
        "remote_workdir": resolved_workdir,
        "requested_remote_workdir": requested_workdir,
        "files": readback_files,
        "readback_verified": not readback_blockers,
        "input_bundle_refs": refs,
        "authorization": stage_transfer.authorization,
        "mkdir_status": mkdir_result.get("status"),
        "put_status": put_result.get("status"),
        "unpack_status": unpack_result.get("status"),
        "readback_status": readback_result.get("status"),
        "materialization_performed": not readback_blockers and not reused,
        "reused_existing_inputs": not readback_blockers and reused,
        "transfer_summary": {
            "planned_files": len(expected_files),
            "transferred_files": len(expected_files) if not reused and put_result.get("status") == "completed" else 0,
            "transferred_bytes": sum(int(item["byte_size"]) for item in expected_files) if not reused and put_result.get("status") == "completed" else 0,
            "reused_files": len(expected_files) if reused else 0,
            "temporary_cleanup": "not_needed" if reused else "removed" if unpack_result.get("status") == "completed" else "check_required",
        },
    }
    if arguments.get("record_manifest", True):
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(manifest_path, json.dumps(manifest, indent=2))
    return {
        **manifest,
        "status": "ok" if not readback_blockers else "BLOCK",
        **({"manifest_path": str(manifest_path)} if arguments.get("record_manifest", True) else {}),
        "blockers": list(dict.fromkeys(readback_blockers)),
        "mkdir_result": mkdir_result,
        "put_result": put_result,
        "unpack_result": unpack_result,
        "readback_result": readback_result,
        "side_effect_level": "P4_remote_file_write",
        "can_promote_to_success": False,
    }
