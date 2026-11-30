"""Project collection and analysis actions over retained original sources."""
from __future__ import annotations

from functools import partial
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_lifecycle_collect import chem_compute_real_run_collect as chem_compute_real_run_collect
from mcp_md_collection import (
    _project_facade_collect_gromacs_artifacts as implementation__project_facade_collect_gromacs_artifacts,
)
from mcp_project_adapters import _project_facade_engine_call, _shared_project_application_result
from mcp_project_analysis import (
    chem_compute_project_analyze as implementation_chem_compute_project_analyze,
)
from mcp_project_collection import _project_facade_collect as implementation__project_facade_collect
from mcp_project_context import _project_facade_dry_run as _project_facade_dry_run
from mcp_router_call import lifecycle_delegate_tool as lifecycle_delegate_tool
from mcp_transfer_ports import remote_checksum as remote_checksum
from mcp_transfer_ports import remote_transfer_get as remote_transfer_get
from mcp_transfer_ports import resolve_remote_transfer_source as resolve_remote_transfer_source
from project_host import project_task_call
from servers.authorization import project_authorization_call


def _project_facade_collect_gromacs_artifacts(
    delegated: JsonDict,
    *,
    arguments: JsonDict,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
) -> tuple[JsonDict, JsonDict, JsonDict]:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_collect_gromacs_artifacts(delegated, arguments=arguments, project_root=project_root, local_dir=local_dir, remote_workdir=remote_workdir, checksum_tool=remote_checksum, download=remote_transfer_get)


def chem_compute_project_collect(arguments: JsonDict) -> JsonDict:
    """Collect project outputs, optionally parsing the verified bytes in the same call."""

    if arguments.get("parse") is not True:
        return _project_facade_collect(arguments)
    analyze_arguments = {
        **arguments,
        "execute": arguments.get("execute") is True and not _project_facade_dry_run(arguments),
    }
    result = chem_compute_project_analyze(analyze_arguments)
    return {**result, "action": "collect", "parse_requested": True}


@project_authorization_call
@partial(project_task_call, action_name="collect")
def _project_facade_collect(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation__project_facade_collect(arguments, engine_call=_project_facade_engine_call, native_application=_shared_project_application_result, legacy_collect=chem_compute_real_run_collect, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)


@project_authorization_call
@partial(project_task_call, action_name="analyze")
def chem_compute_project_analyze(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_chem_compute_project_analyze(arguments, engine_call=_project_facade_engine_call, native_application=_shared_project_application_result, delegate=lifecycle_delegate_tool, checksum_tool=remote_checksum, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source)
