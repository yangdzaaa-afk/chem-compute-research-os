"""VASP parser source snapshots and local or remote identity validation."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
)
from chem_compute_vasp.daily_inputs import last_finite_record_float as last_finite_record_float
from chem_compute_vasp.dos import parse_vasp_dos
from chem_compute_vasp.oszicar_electronic import (
    OSZICAR_ELECTRONIC_CONTRACT,
    parse_oszicar_electronic_history,
)
from chem_mcp_shared import (
    MAX_REMOTE_SNAPSHOT_FILE_BYTES,
    PROJECT_ROOT,
    JsonDict,
    normalize_remote_target,
    optional_string,
    project_transport_receipt,
)

from servers.vasp_values import WINDOWS_PATHS


def _remote_parser_snapshot(
    arguments: JsonDict,
    *,
    logical_name: str,
) -> tuple[Path | None, JsonDict | None, JsonDict | None]:
    """Materialize one remote parser input before invoking the local parser."""
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_values import is_remote_backend

    if not is_remote_backend(arguments.get("backend")):
        return None, None, None
    raw_path = str(arguments["path"])
    remote_path = PurePosixPath(raw_path)
    if (
        "\\" in raw_path
        or not remote_path.is_absolute()
        or ".." in remote_path.parts
        or remote_path.name != logical_name
    ):
        return (
            None,
            None,
            {
                "status": "BLOCK",
                "failure_class": "remote_path_invalid",
                "blockers": ["remote_path_invalid"],
                "path": raw_path,
                "can_promote_to_success": False,
            },
        )
    try:
        target = normalize_remote_target(optional_string(arguments.get("target")))
    except (TypeError, ValueError) as exc:
        return (
            None,
            None,
            {
                "status": "BLOCK",
                "failure_class": "remote_target_invalid",
                "blockers": ["remote_target_invalid"],
                "reason": str(exc),
                "path": raw_path,
                "can_promote_to_success": False,
            },
        )
    try:
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=str(remote_path.parent),
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            prefix="chem_compute_vasp_remote_parser_",
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return (
            None,
            None,
            {
                "status": "BLOCK",
                "failure_class": "remote_snapshot_failed",
                "blockers": ["remote_snapshot_failed"],
                "reason": str(exc),
                "path": raw_path,
                "target": target,
                "can_promote_to_success": False,
            },
        )
    snapshot_public = json.loads(json.dumps(snapshot, default=str))
    local_workdir_value = snapshot_public.get("local_workdir")
    local_workdir = Path(str(local_workdir_value)) if local_workdir_value else None
    local_path = local_workdir / logical_name if local_workdir is not None else None
    snapshot_status = str(snapshot_public.get("status") or "failed")
    files = snapshot_public.get("files") if isinstance(snapshot_public.get("files"), list) else []
    file_metadata = next(
        (item for item in files if isinstance(item, dict) and item.get("name") == logical_name),
        {},
    )
    if snapshot_status != "ok" or local_path is None or not local_path.is_file():
        failure_class = (
            "remote_snapshot_failed" if snapshot_status != "ok" else "remote_parser_file_missing"
        )
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=raw_path,
            resolved_path=None,
            local_materialization_path=None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.FAILED
            if snapshot_status != "ok"
            else TransportPathStatus.MISSING,
            exists=False if snapshot_status == "ok" else None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote parser input was not materialized",
                retryable=failure_class == "remote_snapshot_failed",
            ),
        )
        return (
            None,
            None,
            project_transport_receipt(
                {
                    "status": "BLOCK",
                    "failure_class": failure_class,
                    "blockers": [failure_class],
                    "path": raw_path,
                    "target": target,
                    "remote": snapshot_public,
                    "can_promote_to_success": False,
                },
                operation=TransportOperation.PARSER_INPUT,
                execution_location=TransportExecutionLocation.REMOTE_TARGET,
                transport=TransportKind.SSH_COMMAND,
                target=target,
                client_workdir=str(PROJECT_ROOT),
                observations=(observation,),
                limitations=("remote_parser_input_not_materialized",),
            ),
        )
    observation = TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path=raw_path,
        resolved_path=raw_path,
        local_materialization_path=str(local_path.resolve()),
        missing_policy=TransportMissingPolicy.REQUIRED,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=local_path.stat().st_size,
        content_sha256=file_metadata.get("sha256") if isinstance(file_metadata, dict) else None,
    )
    transport_payload = project_transport_receipt(
        {
            "status": "ok",
            "path": raw_path,
            "source_path": raw_path,
            "snapshot_workdir": str(local_workdir.resolve()),
            "remote": snapshot_public,
        },
        operation=TransportOperation.PARSER_INPUT,
        execution_location=TransportExecutionLocation.LOCAL_SNAPSHOT,
        transport=TransportKind.SNAPSHOT_REPLAY,
        target=target,
        client_workdir=str(PROJECT_ROOT),
        observations=(observation,),
        limitations=("remote_path_materialized_before_parse",),
    )
    return local_path, transport_payload, None


def _remote_parser_result(
    local_payload: JsonDict,
    *,
    raw_path: str,
    transport_payload: JsonDict,
) -> JsonDict:
    result = dict(local_payload)
    result.update(
        {
            "backend": "remote",
            "path": raw_path,
            "source_path": raw_path,
            "snapshot_workdir": transport_payload.get("snapshot_workdir"),
            "remote": transport_payload.get("remote"),
            "execution_location": transport_payload.get("execution_location"),
            "transport": transport_payload.get("transport"),
            "target": transport_payload.get("target"),
            "client_workdir": transport_payload.get("client_workdir"),
            "transport_receipt": transport_payload.get("transport_receipt"),
        }
    )
    return result


def vasp_parse_oszicar(arguments: JsonDict) -> JsonDict:
    raw_path = str(arguments["path"])
    remote_path, transport_payload, remote_blocker = _remote_parser_snapshot(
        arguments, logical_name="OSZICAR"
    )
    if remote_blocker is not None:
        return remote_blocker
    if remote_path is not None and transport_payload is not None:
        local_payload = vasp_parse_oszicar({"path": str(remote_path)})
        return _remote_parser_result(
            local_payload,
            raw_path=raw_path,
            transport_payload=transport_payload,
        )
    path, blocker = local_vasp_parser_input(raw_path, logical_name="OSZICAR")
    if blocker is not None:
        return blocker
    assert path is not None
    source_bytes = path.read_bytes()
    lines = source_bytes.decode("utf-8", errors="replace").splitlines()
    steps: list[JsonDict] = []
    electronic_steps = 0
    last_electronic_step: JsonDict | None = None
    for line in lines:
        if re.match(r"^\s*\d+\s+F=", line):
            step_match = re.match(r"^\s*(\d+)", line)
            steps.append(
                {
                    "step": int(step_match.group(1)) if step_match else len(steps) + 1,
                    "free_energy": last_finite_record_float(line, r"\bF[ \t]*="),
                    "e0": last_finite_record_float(line, r"\bE0[ \t]*="),
                    "delta_e": last_finite_record_float(line, r"\bd[ \t]+E[ \t]*="),
                    "raw": line.strip(),
                }
            )
        elif re.match(r"^\s*(DAV|RMM|CG)\s*:", line):
            electronic_steps += 1
            match = re.match(
                r"^\s*(?:DAV|RMM|CG)\s*:\s*(\d+)\s+\S+\s+"
                r"([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)\s+"
                r"([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
                line,
            )
            if match:
                last_electronic_step = {
                    "iteration": int(match.group(1)),
                    "delta_energy_ev": float(match.group(2)),
                    "delta_eigenvalue_ev": float(match.group(3)),
                    "raw": line.strip(),
                }
    try:
        electronic_history = parse_oszicar_electronic_history(
            ArtifactReceipt(
                artifact_id="vasp.oszicar.electronic",
                uri=str(path),
                sha256=hashlib.sha256(source_bytes).hexdigest(),
                byte_size=len(source_bytes),
                media_type="text/plain",
                role="output",
            )
        )
    except (ValueError, OSError) as exc:
        electronic_history = {
            "schema_version": OSZICAR_ELECTRONIC_CONTRACT,
            "status": "unavailable",
            "reason": str(exc),
            "cycles": [],
        }
    return project_local_vasp_parser_result(
        {
            "status": "ok",
            "path": str(path),
            "electronic_history": electronic_history,
            "ionic_steps": steps,
            "ionic_step_count": len(steps),
            "electronic_step_count": electronic_steps,
            "last_electronic_step": last_electronic_step,
            "last_free_energy": steps[-1]["free_energy"] if steps else None,
        },
        raw_path=raw_path,
        path=path,
        logical_name="OSZICAR",
    )


def vasp_parse_dos_curves(arguments: JsonDict) -> JsonDict:
    raw_path = str(arguments["path"])
    path, blocked = local_vasp_parser_input(raw_path, logical_name="vasprun.xml")
    if blocked is not None:
        return blocked
    try:
        if path is None or Path(raw_path).is_symlink() or not path.is_file():
            raise ValueError("vasp_dos_xml_missing")
        artifact = ArtifactReceipt(
            artifact_id="vasp.dos.xml",
            uri=str(path),
            sha256=str(arguments["source_sha256"]),
            byte_size=path.stat().st_size,
            media_type="application/xml",
            role="output",
        )
        plot = parse_vasp_dos(
            artifact,
            projection=arguments.get("projection", "total"),
            elements=arguments.get("elements", []),
        )
    except (ValueError, OSError, TypeError) as exc:
        return {
            "status": "blocked",
            "blockers": ["vasp_dos_unavailable"],
            "reason": str(exc),
            "can_promote_to_success": False,
        }
    return project_local_vasp_parser_result(
        {"status": "ok", "plot_data": plot, "can_promote_to_success": False},
        raw_path=raw_path,
        path=path,
        logical_name="vasprun.xml",
    )


def local_vasp_parser_input(
    raw_path: str, *, logical_name: str
) -> tuple[Path | None, JsonDict | None]:
    from servers.vasp_values import is_absolute_remote_path

    if (
        "\\" not in raw_path
        and PurePosixPath(raw_path).is_absolute()
        and (WINDOWS_PATHS or is_absolute_remote_path(raw_path))
    ):
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=raw_path,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class="remote_path_requires_snapshot",
                message="remote POSIX parser input requires a local snapshot",
                retryable=False,
            ),
        )
        return None, project_transport_receipt(
            {
                "status": "BLOCK",
                "failure_class": "remote_path_requires_snapshot",
                "blockers": ["remote_path_requires_snapshot"],
                "path": raw_path,
                "can_promote_to_success": False,
            },
            operation=TransportOperation.PARSER_INPUT,
            execution_location=TransportExecutionLocation.LOCAL_PROCESS,
            transport=TransportKind.LOCAL_FILESYSTEM,
            target=None,
            client_workdir=str(PROJECT_ROOT),
            observations=(observation,),
            limitations=("remote_posix_input_not_accessed",),
        )
    return Path(raw_path).resolve(), None


def project_local_vasp_parser_result(
    payload: JsonDict, *, raw_path: str, path: Path, logical_name: str
) -> JsonDict:
    observation = TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        requested_path=raw_path,
        resolved_path=str(path),
        missing_policy=TransportMissingPolicy.REQUIRED,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=path.stat().st_size,
    )
    return project_transport_receipt(
        payload,
        operation=TransportOperation.PARSER_INPUT,
        execution_location=TransportExecutionLocation.LOCAL_PROCESS,
        transport=TransportKind.LOCAL_FILESYSTEM,
        target=None,
        client_workdir=str(PROJECT_ROOT),
        observations=(observation,),
    )
