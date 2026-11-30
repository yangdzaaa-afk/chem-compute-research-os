"""Transfer tool catalog over the existing bound transfer operations."""
from __future__ import annotations

from chem_mcp_shared import ToolSpec
from mcp_artifact_collection import (
    remote_collect_gaussian_outputs as remote_collect_gaussian_outputs,
)
from mcp_artifact_collection import (
    transfer_collect_task_artifacts_with_hash as transfer_collect_task_artifacts_with_hash,
)
from mcp_gaussian_staging import remote_stage_gaussian_bundle as remote_stage_gaussian_bundle
from mcp_remote_catalog import remote_transfer_tools as catalog_remote_transfer_tools
from mcp_remote_profile import remote_transfer_profile as remote_transfer_profile
from mcp_transfer_ports import remote_checksum as remote_checksum
from mcp_transfer_ports import remote_gaussian_hash_check as remote_gaussian_hash_check
from mcp_transfer_ports import remote_pack as remote_pack
from mcp_transfer_ports import remote_rclone as remote_rclone
from mcp_transfer_ports import remote_rsync as remote_rsync
from mcp_transfer_ports import remote_sftp_batch as remote_sftp_batch
from mcp_transfer_ports import remote_transfer_get as remote_transfer_get
from mcp_transfer_ports import remote_transfer_put as remote_transfer_put
from mcp_vasp_archive_collection import (
    remote_collect_vasp_artifacts as remote_collect_vasp_artifacts,
)


def remote_transfer_tools() -> list[ToolSpec]:
    return catalog_remote_transfer_tools({
        'remote_checksum': remote_checksum,
        'remote_collect_gaussian_outputs': remote_collect_gaussian_outputs,
        'remote_collect_vasp_artifacts': remote_collect_vasp_artifacts,
        'remote_gaussian_hash_check': remote_gaussian_hash_check,
        'remote_pack': remote_pack,
        'remote_rclone': remote_rclone,
        'remote_rsync': remote_rsync,
        'remote_sftp_batch': remote_sftp_batch,
        'remote_stage_gaussian_bundle': remote_stage_gaussian_bundle,
        'remote_transfer_get': remote_transfer_get,
        'remote_transfer_profile': remote_transfer_profile,
        'remote_transfer_put': remote_transfer_put,
        'transfer_collect_task_artifacts_with_hash': transfer_collect_task_artifacts_with_hash,
    })
