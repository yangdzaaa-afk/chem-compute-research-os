"""Default file transfer ports composed over the shared process executor."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_execution_ports import run_remote_process
from mcp_gaussian_contracts import gaussian_remote_boundary as gaussian_remote_boundary
from mcp_process import run_process
from mcp_transfer import _execute_remote_transfer_put as implementation__execute_remote_transfer_put
from mcp_transfer import remote_checksum as implementation_remote_checksum
from mcp_transfer import remote_pack as implementation_remote_pack
from mcp_transfer import remote_rclone as implementation_remote_rclone
from mcp_transfer import remote_rsync as implementation_remote_rsync
from mcp_transfer import remote_sftp_batch as implementation_remote_sftp_batch
from mcp_transfer import remote_transfer_get as implementation_remote_transfer_get
from mcp_transfer import remote_transfer_put as implementation_remote_transfer_put
from mcp_transfer_paths import _AuthorizedStageTransfer as _AuthorizedStageTransfer
from mcp_transfer_paths import (
    _prepare_authorized_stage_transfer as implementation__prepare_authorized_stage_transfer,
)
from mcp_transfer_paths import _RemoteTransferPutReceipt as _RemoteTransferPutReceipt
from mcp_transfer_paths import (
    resolve_remote_transfer_destination as implementation_resolve_remote_transfer_destination,
)
from mcp_transfer_paths import (
    resolve_remote_transfer_source as implementation_resolve_remote_transfer_source,
)


def _execute_remote_transfer_put(receipt: _RemoteTransferPutReceipt) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__execute_remote_transfer_put(receipt, process_executor=run_process)


def resolve_remote_transfer_destination(
    target: str | None,
    path: str,
    *,
    timeout_seconds: int = 120,
    remote_root: str | None = None,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_resolve_remote_transfer_destination(target, path, timeout_seconds=timeout_seconds, remote_root=remote_root, process_executor=run_process, remote_executor=run_remote_process)


def _prepare_authorized_stage_transfer(
    arguments: JsonDict,
    *,
    local_path: Path,
    archive_name: str,
    authorization: JsonDict,
) -> tuple[JsonDict | None, _AuthorizedStageTransfer | None]:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__prepare_authorized_stage_transfer(arguments, local_path=local_path, archive_name=archive_name, authorization=authorization, process_executor=run_process, remote_executor=run_remote_process)


def resolve_remote_transfer_source(
    target: str | None,
    path: str,
    *,
    timeout_seconds: int = 120,
    scan_descendants: bool = True,
    max_file_bytes: int | None = None,
    remote_root: str | None = None,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_resolve_remote_transfer_source(target, path, timeout_seconds=timeout_seconds, scan_descendants=scan_descendants, max_file_bytes=max_file_bytes, remote_root=remote_root, process_executor=run_process, remote_executor=run_remote_process)


def remote_transfer_get(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_transfer_get(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_transfer_put(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_transfer_put(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_rsync(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_rsync(arguments, process_executor=run_process)


def remote_sftp_batch(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_sftp_batch(arguments, process_executor=run_process)


def remote_rclone(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_rclone(arguments, process_executor=run_process)


def remote_checksum(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_checksum(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_pack(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_remote_pack(arguments, process_executor=run_process, remote_executor=run_remote_process)


def remote_gaussian_hash_check(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    requested_path = str(arguments["path"])
    result = remote_checksum(
        {
            "target": arguments.get("target"),
            "location": "local" if backend == "local" else "remote",
            "path": requested_path,
            "algorithm": arguments.get("algorithm") or "sha256",
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
        }
    )
    return gaussian_remote_boundary(
        {
            "hash": result,
            "path": result.get("resolved_remote_path") or requested_path,
            "requested_path": requested_path,
            "blockers": list(result.get("blockers") or []),
        },
        status="ok" if result.get("status") in {"ok", "completed"} else "BLOCK",
        side_effect_level="P0_readonly" if backend == "local" else "P3_remote_read",
    )
