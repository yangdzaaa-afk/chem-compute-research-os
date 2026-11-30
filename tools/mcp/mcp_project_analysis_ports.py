"""Existing parser and collector port composition for project results."""
from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_collection_files import (
    _project_reuse_collected_file as implementation__project_reuse_collected_file,
)
from mcp_gaussian_analysis import (
    _project_facade_gaussian_analyze as implementation__project_facade_gaussian_analyze,
)
from mcp_gaussian_collection import (
    _project_facade_collect_gaussian_read_only_log as implementation__project_facade_collect_gaussian_read_only_log,
)
from mcp_gaussian_parse import (
    _project_facade_gaussian_parse_snapshot as implementation__project_facade_gaussian_parse_snapshot,
)
from mcp_router_call import lifecycle_delegate_tool as lifecycle_delegate_tool
from mcp_transfer_ports import remote_checksum as remote_checksum
from mcp_transfer_ports import remote_transfer_get as remote_transfer_get
from mcp_transfer_ports import resolve_remote_transfer_source as resolve_remote_transfer_source
from mcp_vasp_analysis import (
    _project_facade_vasp_analyze as implementation__project_facade_vasp_analyze,
)
from mcp_vasp_collection import (
    _project_facade_collect_vasp_read_only_outputs as implementation__project_facade_collect_vasp_read_only_outputs,
)
from mcp_vasp_parse import (
    _project_facade_vasp_parse_local_outputs as implementation__project_facade_vasp_parse_local_outputs,
)
from mcp_vasp_parse import (
    _project_facade_vasp_parse_neb_outputs as implementation__project_facade_vasp_parse_neb_outputs,
)
from mcp_vasp_parse import (
    _project_facade_vasp_parse_snapshot as implementation__project_facade_vasp_parse_snapshot,
)
from mcp_vaspkit_analysis import (
    _project_facade_vaspkit_analysis as implementation__project_facade_vaspkit_analysis,
)


def _project_facade_vasp_analyze(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    execute_requested: bool,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_vasp_analyze(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, delegate=lifecycle_delegate_tool, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)


def parse_local_vaspkit_band_gap_summary(output: str) -> JsonDict | None:
    patterns = {
        "band_character": r"(?im)^\s*Band Character:\s*(.+?)\s*$",
        "band_gap_ev": r"(?im)^\s*Band Gap \(eV\):\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
        "vbm_ev": r"(?im)^\s*Eigenvalue of VBM \(eV\):\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
        "cbm_ev": r"(?im)^\s*Eigenvalue of CBM \(eV\):\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
        "fermi_energy_ev": r"(?im)^\s*Fermi Energy \(eV\):\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
    }
    matches: dict[str, str] = {}
    for name, pattern in patterns.items():
        match = re.search(pattern, output)
        if match is None:
            return None
        matches[name] = match.group(1).strip()
    try:
        summary: JsonDict = {
            "band_character": matches["band_character"],
            "band_gap_ev": float(matches["band_gap_ev"]),
            "vbm_ev": float(matches["vbm_ev"]),
            "cbm_ev": float(matches["cbm_ev"]),
            "fermi_energy_ev": float(matches["fermi_energy_ev"]),
        }
    except ValueError:
        return None
    indexes = re.search(
        r"(?im)^\s*Band Indexes of VBM & CBM:\s*(\d+)\s+(\d+)", output
    )
    kpoint_indexes = re.search(
        r"(?im)^\s*Kpt Indexes of VBM & CBM:\s*(\d+)\s+(\d+)", output
    )
    if indexes:
        summary["vbm_cbm_band_indexes"] = [int(indexes.group(1)), int(indexes.group(2))]
    if kpoint_indexes:
        summary["vbm_cbm_kpoint_indexes"] = [
            int(kpoint_indexes.group(1)),
            int(kpoint_indexes.group(2)),
        ]
    return summary


def _project_facade_vaspkit_analysis(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    execute_requested: bool,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_vaspkit_analysis(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, delegate=lifecycle_delegate_tool, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)


def _project_facade_vasp_parse_local_outputs(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    output_dir: Path,
    backend: str,
    execute_requested: bool,
    collection: JsonDict | None = None,
    internal_authorization: JsonDict | None = None,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_vasp_parse_local_outputs(arguments, project_root=project_root, task_id=task_id, workdir=workdir, output_dir=output_dir, backend=backend, execute_requested=execute_requested, collection=collection, internal_authorization=internal_authorization, delegate=lifecycle_delegate_tool)


def _project_facade_vasp_parse_neb_outputs(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    output_dir: Path,
    backend: str,
    execute_requested: bool,
    collection: JsonDict | None,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_vasp_parse_neb_outputs(arguments, project_root=project_root, task_id=task_id, workdir=workdir, output_dir=output_dir, backend=backend, execute_requested=execute_requested, collection=collection, delegate=lifecycle_delegate_tool)


def _project_facade_vasp_parse_snapshot(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    output_dir: Path,
    backend: str,
    execute_requested: bool,
    collection: JsonDict | None = None,
    internal_authorization: JsonDict | None = None,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_vasp_parse_snapshot(arguments, project_root=project_root, task_id=task_id, workdir=workdir, output_dir=output_dir, backend=backend, execute_requested=execute_requested, collection=collection, internal_authorization=internal_authorization, delegate=lifecycle_delegate_tool)


def _project_facade_collect_vasp_read_only_outputs(
    *,
    arguments: JsonDict,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
    expected_artifacts: list[str],
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_collect_vasp_read_only_outputs(arguments=arguments, project_root=project_root, local_dir=local_dir, remote_workdir=remote_workdir, expected_artifacts=expected_artifacts, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)


def _project_facade_gaussian_parse_snapshot(
    path: Path,
    *,
    parser_tool: str,
    max_bytes: object = None,
    collection: JsonDict | None = None,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_gaussian_parse_snapshot(path, parser_tool=parser_tool, max_bytes=max_bytes, collection=collection, delegate=lifecycle_delegate_tool)


def _project_facade_gaussian_analyze(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    execute_requested: bool,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_gaussian_analyze(arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, delegate=lifecycle_delegate_tool, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)


def _project_facade_collect_gaussian_read_only_log(
    *,
    arguments: JsonDict,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
    log_name: str,
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_collect_gaussian_read_only_log(arguments=arguments, project_root=project_root, local_dir=local_dir, remote_workdir=remote_workdir, log_name=log_name, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)


def _project_reuse_collected_file(arguments, path, remote_path, name):
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_reuse_collected_file(arguments, path, remote_path, name, checksum_tool=remote_checksum)
