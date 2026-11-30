"""Existing NEB observations and scientific qualification service bridge."""

from __future__ import annotations

import hashlib
import importlib.util
import math
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal

from chem_compute_core.monitor_snapshot import MonitorLogObservation, MonitorSnapshotReceipt
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
    TransportReceiptStatus,
)
from chem_compute_vasp.daily_inputs import (
    parse_potcar_metadata_bytes as parse_potcar_metadata_bytes,
)
from chem_compute_vasp.daily_science import outcar_harmonic_thermochemistry
from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebBarrierQualificationRequest,
    qualify_vasp_neb_barrier,
)
from chem_compute_vasp.neb_observation import (
    RuntimeFatalState,
    VaspNebImageInput,
    VaspNebObservation,
    VaspNebObservationOperation,
    VaspNebObservationRequest,
    VaspNebObservationStatus,
    VaspNebParserFile,
    parse_neb_structure_fingerprint,
    parse_vasp_neb_observation,
)
from chem_mcp_shared import (
    PROJECT_ROOT,
    JsonDict,
    normalize_remote_target,
    optional_string,
    project_transport_receipt,
)
from pydantic import ValidationError

from chem_compute_core import DomainRef

_neb_project_qualification_runtime_factory: Callable[[Path], object] | None = None


VaspNebParserLogicalName = Literal["POSCAR", "CONTCAR", "OSZICAR", "OUTCAR"]


VASP_NEB_PARSER_FILE_LIMITS: dict[VaspNebParserLogicalName, int] = {
    "POSCAR": 64 * 1024,
    "CONTCAR": 64 * 1024,
    "OSZICAR": 64 * 1024,
    "OUTCAR": 256 * 1024,
}


def _resolve_vasp_neb_parser_input(
    arguments: JsonDict,
) -> tuple[str, Path | str, str | None]:
    local_workdir = optional_string(arguments.get("workdir"))
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if (local_workdir is None) == (remote_workdir is None):
        raise ValueError("exactly one of workdir or remote_workdir is required")
    backend = optional_string(arguments.get("backend"))
    normalized_backend = backend.strip().lower() if backend else None
    if normalized_backend not in {None, "local", "remote"}:
        raise ValueError("backend must be local or remote")
    if remote_workdir is not None:
        if normalized_backend == "local":
            raise ValueError("backend=local cannot be combined with remote_workdir")
        target = optional_string(arguments.get("target"))
        if target is None:
            raise ValueError("target is required with remote_workdir")
        remote_path = PurePosixPath(remote_workdir)
        if "\\" in remote_workdir or not remote_path.is_absolute() or ".." in remote_path.parts:
            raise ValueError("remote_workdir must be an absolute POSIX path without traversal")
        return "remote", str(remote_path), normalize_remote_target(target)
    if normalized_backend == "remote":
        raise ValueError("backend=remote requires remote_workdir")
    if optional_string(arguments.get("target")) is not None:
        raise ValueError("target is only valid with remote_workdir")
    assert local_workdir is not None
    return "local", Path(local_workdir).resolve(), None


def _remote_vasp_neb_snapshot(
    arguments: JsonDict, *, remote_workdir: str, target: str
) -> MonitorSnapshotReceipt:
    from servers import remote_cluster as cluster

    snapshot_arguments: JsonDict = {
        "target": target,
        "workdirs": [remote_workdir],
        "include_parser_files": True,
    }
    if arguments.get("fixture_stdout") is not None:
        snapshot_arguments["fixture_stdout"] = str(arguments.get("fixture_stdout") or "")
    if arguments.get("timeout_seconds") is not None:
        snapshot_arguments["timeout_seconds"] = int(arguments["timeout_seconds"])
    snapshot = MonitorSnapshotReceipt.model_validate(
        cluster.remote_vasp_monitor_snapshot(snapshot_arguments)
    )
    if snapshot.target != target:
        raise ValueError("remote NEB snapshot target does not match requested target")
    return snapshot


def _monitor_log_to_neb_parser_file(
    log: MonitorLogObservation,
    *,
    expected_workdir: str | None,
    expected_resolved_workdir: PurePosixPath | None,
) -> VaspNebParserFile:
    if not expected_workdir:
        raise ValueError("remote NEB image observation is missing its requested workdir")
    path_observation = log.path_observation
    expected_path = str(PurePosixPath(expected_workdir) / log.logical_name)
    if path_observation.requested_path != expected_path:
        raise ValueError("remote parser-file requested path does not match its NEB image")
    exists = (
        path_observation.status == TransportPathStatus.OBSERVED and path_observation.exists is True
    )
    if exists:
        assert path_observation.resolved_path is not None
        resolved_path = PurePosixPath(path_observation.resolved_path)
        if (
            not resolved_path.is_absolute()
            or resolved_path.name != log.logical_name
            or (
                expected_resolved_workdir is not None
                and resolved_path.parent != expected_resolved_workdir
            )
        ):
            raise ValueError("remote parser-file resolved path violates its NEB image binding")
    parser_file: VaspNebParserFile = VaspNebParserFile.model_validate(
        {
            "logical_name": log.logical_name,
            "source_ref": log.source_ref,
            "requested_path": path_observation.requested_path,
            "resolved_path": path_observation.resolved_path if exists else None,
            "exists": exists,
            "full_size_bytes": path_observation.byte_size if exists else None,
            "truncated": bool(log.truncated) if exists else False,
            "text": log.tail if exists else "",
        }
    )
    return parser_file


def _resolved_remote_neb_root(
    snapshot: MonitorSnapshotReceipt,
    *,
    remote_workdir: str,
) -> PurePosixPath:
    trusted_root = _trusted_remote_vasp_workdir(snapshot, remote_workdir=remote_workdir)
    root_logs = [log for log in snapshot.logs if log.source_ref.startswith("parser_file:")]
    for log in root_logs:
        expected_path = str(PurePosixPath(remote_workdir) / log.logical_name)
        if log.path_observation.requested_path != expected_path:
            raise ValueError("remote root parser-file requested path violates the NEB root binding")
        resolved_path = log.path_observation.resolved_path
        if resolved_path is not None:
            resolved = PurePosixPath(resolved_path)
            if resolved != trusted_root / log.logical_name:
                raise ValueError(
                    "remote root parser-file resolved path violates the trusted workdir"
                )
    return trusted_root


def _trusted_remote_vasp_workdir(
    snapshot: MonitorSnapshotReceipt,
    *,
    remote_workdir: str,
) -> PurePosixPath:
    matches = [
        observation
        for observation in snapshot.transport_receipt.observations
        if observation.logical_name == "vasp_workdir"
        and observation.requested_path == remote_workdir
    ]
    if len(matches) != 1:
        raise ValueError("remote snapshot must contain one trusted workdir observation")
    observation = matches[0]
    resolved_path = observation.resolved_path
    if (
        observation.status != TransportPathStatus.OBSERVED
        or resolved_path is None
        or not PurePosixPath(resolved_path).is_absolute()
    ):
        raise ValueError("remote snapshot trusted workdir observation is not observed and absolute")
    return PurePosixPath(resolved_path)


def _resolved_remote_image_workdirs(
    snapshot: MonitorSnapshotReceipt,
    *,
    remote_workdir: str,
    resolved_root: PurePosixPath,
) -> dict[str, PurePosixPath | None]:
    resolved_workdirs: dict[str, PurePosixPath | None] = {}
    for image in snapshot.images:
        expected_workdir = str(PurePosixPath(remote_workdir) / image.image_id)
        resolved_workdir: PurePosixPath | None = None
        for log in image.logs:
            expected_path = str(PurePosixPath(expected_workdir) / log.logical_name)
            if log.path_observation.requested_path != expected_path:
                raise ValueError("remote parser-file requested path does not match its NEB image")
            resolved_path = log.path_observation.resolved_path
            if resolved_path is None:
                continue
            expected_resolved_path = resolved_root / image.image_id / log.logical_name
            if PurePosixPath(resolved_path) != expected_resolved_path:
                raise ValueError("remote parser-file resolved path violates the NEB root binding")
            resolved_workdir = expected_resolved_path.parent
        resolved_workdirs[image.image_id] = resolved_workdir
    return resolved_workdirs


def _snapshot_runtime_fatal_evidence(
    snapshot: MonitorSnapshotReceipt,
) -> tuple[tuple[str, ...], RuntimeFatalState]:
    markers = tuple(
        dict.fromkeys(
            fatal.marker
            for fatal in snapshot.fatal_markers
            if any(not source_ref.startswith("image_file:") for source_ref in fatal.source_refs)
        )
    )
    if markers:
        return markers, "observed"
    stderr_logs = tuple(
        log
        for log in snapshot.logs
        if log.logical_name == "vasp.err" and log.source_ref.startswith("log:")
    )
    if any(
        log.path_observation.status == TransportPathStatus.OBSERVED and not log.truncated
        for log in stderr_logs
    ):
        return (), "none_observed"
    return (), "unknown"


def _remote_vasp_neb_observation(
    arguments: JsonDict,
    *,
    remote_workdir: str,
    target: str,
    operation: VaspNebObservationOperation,
) -> VaspNebObservation:
    snapshot = _remote_vasp_neb_snapshot(
        arguments,
        remote_workdir=remote_workdir,
        target=target,
    )
    snapshot_fatal_markers, snapshot_fatal_status = _snapshot_runtime_fatal_evidence(snapshot)
    request_id = f"vasp-neb:{operation.value}:{snapshot.snapshot_id}"
    if not snapshot.images:
        observation_status = (
            VaspNebObservationStatus.BLOCKED
            if snapshot.transport_receipt.status == TransportReceiptStatus.BLOCKED
            else VaspNebObservationStatus.FAILED
        )
        return VaspNebObservation(
            request_id=request_id,
            operation=operation,
            source_snapshot_id=snapshot.snapshot_id,
            observed_at=snapshot.observed_at,
            target=snapshot.target,
            requested_workdir=remote_workdir,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            transport_receipt=snapshot.transport_receipt,
            status=observation_status,
            images=(),
            snapshot_runtime_fatal_markers=snapshot_fatal_markers,
            snapshot_runtime_fatal_status=snapshot_fatal_status,
            parser_blockers=tuple(
                [
                    f"snapshot_{snapshot.status.value}_without_images",
                    *(
                        ("snapshot_runtime_fatal_markers_observed",)
                        if snapshot_fatal_markers
                        else ()
                    ),
                ]
            ),
        )
    resolved_root = _resolved_remote_neb_root(
        snapshot,
        remote_workdir=remote_workdir,
    )
    resolved_workdirs = _resolved_remote_image_workdirs(
        snapshot,
        remote_workdir=remote_workdir,
        resolved_root=resolved_root,
    )
    image_inputs = tuple(
        VaspNebImageInput.model_validate(
            {
                "image_id": image.image_id,
                "role": image.role,
                "requested_workdir": image.workdir_observation.requested_path,
                "resolved_workdir": (
                    str(resolved_workdirs[image.image_id])
                    if resolved_workdirs[image.image_id] is not None
                    else image.workdir_observation.resolved_path
                ),
                "files": tuple(
                    _monitor_log_to_neb_parser_file(
                        log,
                        expected_workdir=image.workdir_observation.requested_path,
                        expected_resolved_workdir=resolved_workdirs[image.image_id],
                    )
                    for log in image.logs
                    if log.logical_name in VASP_NEB_PARSER_FILE_LIMITS
                ),
            }
        )
        for image in snapshot.images
    )
    request = VaspNebObservationRequest(
        request_id=request_id,
        operation=operation,
        source_snapshot_id=snapshot.snapshot_id,
        observed_at=snapshot.observed_at,
        target=snapshot.target,
        requested_workdir=remote_workdir,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        transport_receipt=snapshot.transport_receipt,
        images=image_inputs,
        snapshot_runtime_fatal_markers=snapshot_fatal_markers,
        snapshot_runtime_fatal_status=snapshot_fatal_status,
    )
    return parse_vasp_neb_observation(request)


def _local_neb_parser_file(
    path: Path, logical_name: VaspNebParserLogicalName
) -> tuple[VaspNebParserFile, TransportPathObservation]:
    requested_path = str(path)
    if path.is_symlink():
        parser_file = VaspNebParserFile(
            logical_name=logical_name,
            source_ref=f"local_file:{requested_path}",
            requested_path=requested_path,
            exists=False,
        )
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=requested_path,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class="local_vasp_parser_file_symlink_rejected",
                message="local VASP parser files must not be symbolic links",
                retryable=False,
            ),
        )
        return parser_file, observation
    if not path.is_file():
        parser_file = VaspNebParserFile(
            logical_name=logical_name,
            source_ref=f"local_file:{requested_path}",
            requested_path=requested_path,
            exists=False,
        )
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=requested_path,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.MISSING,
            exists=False,
        )
        return parser_file, observation
    full_size = path.stat().st_size
    limit = VASP_NEB_PARSER_FILE_LIMITS[logical_name]
    with path.open("rb") as handle:
        if full_size > limit:
            handle.seek(full_size - limit)
        raw = handle.read(limit)
    text = raw.decode("utf-8", errors="ignore")
    observed_size = len(text.encode("utf-8"))
    parser_file = VaspNebParserFile(
        logical_name=logical_name,
        source_ref=f"local_file:{requested_path}",
        requested_path=requested_path,
        resolved_path=str(path.resolve()),
        exists=True,
        full_size_bytes=full_size,
        truncated=full_size > observed_size,
        text=text,
    )
    observation = TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        requested_path=requested_path,
        resolved_path=str(path.resolve()),
        missing_policy=TransportMissingPolicy.REPORT,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=full_size,
    )
    return parser_file, observation


def _local_vasp_stderr_evidence(
    path: Path,
) -> tuple[tuple[str, ...], RuntimeFatalState, TransportPathObservation]:
    from servers.vasp_campaign_snapshot import summarize_vasp_stderr_text

    requested_path = str(path)
    if path.is_symlink():
        return (
            (),
            "unknown",
            TransportPathObservation(
                logical_name="vasp.err",
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                requested_path=requested_path,
                resolved_path=None,
                missing_policy=TransportMissingPolicy.REPORT,
                status=TransportPathStatus.FAILED,
                exists=None,
                error=TransportObservationError(
                    failure_class="local_vasp_stderr_symlink_rejected",
                    message="local VASP stderr must not be a symbolic link",
                    retryable=False,
                ),
            ),
        )
    if not path.is_file():
        return (
            (),
            "unknown",
            TransportPathObservation(
                logical_name="vasp.err",
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                requested_path=requested_path,
                resolved_path=None,
                missing_policy=TransportMissingPolicy.REPORT,
                status=TransportPathStatus.MISSING,
                exists=False,
            ),
        )
    full_size = path.stat().st_size
    limit = 64 * 1024
    with path.open("rb") as handle:
        if full_size > limit:
            handle.seek(full_size - limit)
        raw = handle.read(limit)
    text = raw.decode("utf-8", errors="ignore")
    markers = tuple(str(marker) for marker in summarize_vasp_stderr_text(text)["markers"])
    status: RuntimeFatalState = (
        "observed" if markers else "unknown" if full_size > len(raw) else "none_observed"
    )
    return (
        markers,
        status,
        TransportPathObservation(
            logical_name="vasp.err",
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=requested_path,
            resolved_path=str(path.resolve()),
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.OBSERVED,
            exists=True,
            byte_size=full_size,
        ),
    )


def _local_vasp_neb_observation(
    workdir: Path, *, operation: VaspNebObservationOperation
) -> VaspNebObservation:
    observed_at = datetime.now(UTC)
    image_dirs = (
        sorted(
            (child for child in workdir.iterdir() if child.is_dir() and child.name.isdigit()),
            key=lambda child: int(child.name),
        )
        if workdir.is_dir()
        else []
    )
    if len(image_dirs) > 32:
        raise ValueError("NEB parser supports at most 32 numeric image directories")
    path_observations: list[TransportPathObservation] = [
        TransportPathObservation(
            logical_name="neb_workdir",
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=str(workdir),
            resolved_path=str(workdir) if workdir.is_dir() else None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=(
                TransportPathStatus.OBSERVED if workdir.is_dir() else TransportPathStatus.MISSING
            ),
            exists=workdir.is_dir(),
        )
    ]
    snapshot_fatal_markers, snapshot_fatal_status, stderr_observation = _local_vasp_stderr_evidence(
        workdir / "vasp.err"
    )
    path_observations.append(stderr_observation)
    image_inputs: list[VaspNebImageInput] = []
    for index, image_dir in enumerate(image_dirs):
        path_observations.append(
            TransportPathObservation(
                logical_name="image_workdir",
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                requested_path=str(image_dir),
                resolved_path=str(image_dir.resolve()),
                missing_policy=TransportMissingPolicy.REQUIRED,
                status=TransportPathStatus.OBSERVED,
                exists=True,
            )
        )
        files: list[VaspNebParserFile] = []
        for logical_name in VASP_NEB_PARSER_FILE_LIMITS:
            parser_file, path_observation = _local_neb_parser_file(
                image_dir / logical_name,
                logical_name,
            )
            files.append(parser_file)
            path_observations.append(path_observation)
        image_inputs.append(
            VaspNebImageInput.model_validate(
                {
                    "image_id": image_dir.name,
                    "role": (
                        "initial"
                        if index == 0
                        else "final"
                        if index == len(image_dirs) - 1
                        else "internal"
                    ),
                    "requested_workdir": str(image_dir),
                    "resolved_workdir": str(image_dir.resolve()),
                    "files": tuple(files),
                }
            )
        )
    receipt_status = (
        TransportReceiptStatus.COMPLETED
        if workdir.is_dir() and image_inputs
        else TransportReceiptStatus.FAILED
    )
    receipt = project_transport_receipt(
        {},
        operation=TransportOperation.PARSER_INPUT,
        execution_location=TransportExecutionLocation.LOCAL_PROCESS,
        transport=TransportKind.LOCAL_FILESYSTEM,
        target=None,
        client_workdir=str(PROJECT_ROOT),
        observations=tuple(path_observations),
        observed_at=observed_at,
        receipt_status=receipt_status,
        limitations=("bounded_local_neb_parser_files",),
    )["transport_receipt"]
    request = VaspNebObservationRequest(
        request_id=f"vasp-neb:{operation.value}:local:{observed_at.isoformat()}",
        operation=operation,
        source_snapshot_id=f"local-neb-snapshot:{observed_at.isoformat()}",
        observed_at=observed_at,
        target=None,
        requested_workdir=str(workdir),
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        transport_receipt=receipt,
        images=tuple(image_inputs),
        snapshot_runtime_fatal_markers=snapshot_fatal_markers,
        snapshot_runtime_fatal_status=snapshot_fatal_status,
    )
    return parse_vasp_neb_observation(request)


def vasp_parse_neb(arguments: JsonDict) -> JsonDict:
    location, workdir, target = _resolve_vasp_neb_parser_input(arguments)
    if location == "remote":
        assert isinstance(workdir, str) and target is not None
        return _remote_vasp_neb_observation(
            arguments,
            remote_workdir=workdir,
            target=target,
            operation=VaspNebObservationOperation.PARSE,
        ).model_dump(mode="json")
    assert isinstance(workdir, Path)
    observation = _local_vasp_neb_observation(
        workdir,
        operation=VaspNebObservationOperation.PARSE,
    )
    return observation.model_dump(mode="json")


def vasp_neb_check(arguments: JsonDict) -> JsonDict:
    location, workdir, target = _resolve_vasp_neb_parser_input(arguments)
    if location == "remote":
        assert isinstance(workdir, str) and target is not None
        return _remote_vasp_neb_observation(
            arguments,
            remote_workdir=workdir,
            target=target,
            operation=VaspNebObservationOperation.CHECK,
        ).model_dump(mode="json")
    assert isinstance(workdir, Path)
    observation = _local_vasp_neb_observation(
        workdir,
        operation=VaspNebObservationOperation.CHECK,
    )
    return observation.model_dump(mode="json")


def vasp_neb_qualify_barrier(arguments: JsonDict) -> JsonDict:
    request = VaspNebBarrierQualificationRequest.model_validate(arguments["request"])
    result = qualify_vasp_neb_barrier(request).model_dump(mode="json")
    if settings := arguments.get("prepare_ts_frequency"):
        try:
            result["ts_frequency_input"] = prepare_neb_ts_frequency(request, result, settings)
        except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
            result["ts_frequency_input"] = {"status": "unavailable", "reason": str(exc)}
    if corrections := arguments.get("harmonic_correction"):
        try:
            result["harmonic_barriers"] = _neb_harmonic_barriers(result, corrections)
        except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
            result["harmonic_barriers"] = {"status": "unavailable", "reason": str(exc)}
    return result


def prepare_neb_ts_frequency(
    request: VaspNebBarrierQualificationRequest,
    result: JsonDict,
    settings: JsonDict,
) -> JsonDict:
    from pymatgen.io.vasp.inputs import Incar

    from servers.vasp_charge_post import publish_new_vasp_bundle
    from servers.vasp_input_compiler import apply_selective_dynamics_policy_to_poscar

    if result["qualification_ceiling"] != "internal_review_candidate":
        raise ValueError("neb_barrier_review_required_before_ts_frequency")
    image_id = result["transition_image_id"]
    image = next(
        (image for image in request.observation.images if image.image_id == image_id), None
    )
    if (
        image is None
        or image.role != "internal"
        or image.structure is None
        or image.structure.source_file != "CONTCAR"
        or not re.fullmatch(r"\d+", image_id)
    ):
        raise ValueError("qualified_internal_contcar_required")
    root = Path(settings["neb_workdir"]).resolve()
    source = (root / image_id / "CONTCAR").resolve()
    if not source.is_relative_to(root):
        raise ValueError("ts_contcar_required_under_neb_workdir")
    poscar = source.read_bytes()
    if parse_neb_structure_fingerprint(poscar.decode(), source_file="CONTCAR") != image.structure:
        raise ValueError("ts_contcar_differs_from_qualified_image")
    source_sha256 = hashlib.sha256(poscar).hexdigest()
    incar_path = (root / "INCAR").resolve()
    if not incar_path.is_relative_to(root):
        raise ValueError("neb_incar_required_under_workdir")
    incar_bytes = incar_path.read_bytes()
    if hashlib.sha256(incar_bytes).hexdigest() != request.input_evidence.incar_sha256:
        raise ValueError("neb_incar_differs_from_qualified_input")
    incar = Incar.from_str(incar_bytes.decode())
    for tag in ("IMAGES", "SPRING", "LCLIMB", "ICHAIN", "IOPT", "LNEBCELL", "EDIFFG"):
        incar.pop(tag, None)
    potim = settings["potim_angstrom"]
    if not math.isfinite(potim) or potim <= 0:
        raise ValueError("positive_finite_displacement_required")
    incar.update(IBRION=5, ISIF=2, NFREE=2, NSW=1, POTIM=potim, ISTART=0, ICHARG=2)
    if policy := settings.get("selective_dynamics_policy"):
        poscar, _ = apply_selective_dynamics_policy_to_poscar(poscar, policy)
    files = {"POSCAR": poscar, "INCAR": str(incar).encode()}
    for name in ("KPOINTS", "POTCAR"):
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"ts_frequency_reference_input_outside_workdir:{name}")
        files[name] = path.read_bytes()
        if not files[name]:
            raise ValueError(f"ts_frequency_reference_input_empty:{name}")
    potcar = parse_potcar_metadata_bytes(files["POTCAR"])
    if potcar["symbols"] != list(image.structure.species) or potcar["dataset_end_count"] != len(
        image.structure.species
    ):
        raise ValueError("ts_frequency_potcar_order_mismatch")
    path = root / settings["output_directory"]
    destination = path.parent.resolve() / path.name
    if destination == root or not destination.is_relative_to(root):
        raise ValueError("ts_frequency_destination_required_under_neb_workdir")
    publish_new_vasp_bundle(destination, {".": files})
    return {
        "status": "inputs_prepared",
        "task_family": "phonon",
        "workdir": str(destination),
        "transition_image_id": image_id,
        "source_contcar": str(source),
        "source_contcar_sha256": source_sha256,
        "input_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        "project_prepare_arguments": {
            "engine": "vasp",
            "task_family": "phonon",
            "workdir": str(destination),
        },
        "submission_performed": False,
    }


def _neb_harmonic_barriers(result: JsonDict, settings: JsonDict) -> JsonDict:
    if result["forward_barrier_ev"] is None or result["reverse_barrier_ev"] is None:
        raise ValueError("electronic_neb_barriers_required")
    paths = {
        state: Path(settings[f"{state}_outcar"]).resolve()
        for state in ("initial", "transition", "final")
    }
    if len(set(paths.values())) != len(paths):
        raise ValueError("distinct_state_frequency_outcars_required")
    states = {
        state: outcar_harmonic_thermochemistry(
            path,
            temperature=settings["temperature_k"],
            expected_mode_count=settings["expected_mode_count"],
            transition_state=(state == "transition"),
        )
        for state, path in paths.items()
    }
    barriers = {}
    for direction, endpoint in (("forward", "initial"), ("reverse", "final")):
        electronic = result[f"{direction}_barrier_ev"]
        barriers[direction] = {
            "electronic_barrier_ev": electronic,
            "zero_point_corrected_barrier_ev": (
                electronic
                + states["transition"]["zero_point_energy_ev"]
                - states[endpoint]["zero_point_energy_ev"]
            ),
            "harmonic_free_energy_barrier_ev": (
                electronic
                + states["transition"]["frequency_correction_ev"]
                - states[endpoint]["frequency_correction_ev"]
            ),
        }
    return {
        "status": "review",
        "temperature_k": settings["temperature_k"],
        "state_frequency_binding": "caller_supplied",
        "states": states,
        **barriers,
    }


def vasp_neb_qualify_project(arguments: JsonDict) -> JsonDict:
    try:
        project_root = Path(str(arguments["project_root"]))
        if project_root.is_symlink() or not project_root.is_dir():
            raise ValueError("project root is not a real directory")
        project_root = project_root.resolve(strict=True)
        task_ref = DomainRef.model_validate(arguments["task_ref"])
        if task_ref.ref_type != "calculation_task":
            raise ValueError("task ref type mismatch")
    except (OSError, ValidationError, ValueError):
        return _blocked_neb_project_qualification(
            arguments.get("task_ref"),
            "neb_project_qualification_input_invalid",
        )
    try:
        factory = (
            _neb_project_qualification_runtime_factory
            or _neb_project_runtime_factory_from_environment()
        )
        runtime = factory(project_root)
        qualify = getattr(runtime, "qualify_neb_project", None)
        if not callable(qualify):
            raise TypeError("runtime qualifier is unavailable")
        result = qualify(task_ref)
        if not hasattr(result, "model_dump"):
            raise TypeError("runtime qualifier returned an untyped result")
        return result.model_dump(mode="json")
    except Exception as exc:
        blocker = getattr(exc, "blocker", "neb_project_qualification_runtime_failed")
        return _blocked_neb_project_qualification(task_ref, str(blocker))


def _neb_project_runtime_factory_from_environment() -> Callable[[Path], object]:
    factory_path = os.environ.get(
        "CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY",
        "structure_review_factory:build_structure_review_service",
    ).strip()
    module_name, separator, attribute_name = factory_path.partition(":")
    if not separator or not module_name or not attribute_name:
        raise RuntimeError("NEB project qualification runtime factory is invalid")
    module = importlib.import_module(module_name)
    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise TypeError("NEB project qualification runtime factory is unavailable")
    return factory


def _blocked_neb_project_qualification(
    task_ref: object,
    blocker: str,
) -> JsonDict:
    return {
        "status": "blocked",
        "task_ref": (
            task_ref.model_dump(mode="json")
            if isinstance(task_ref, DomainRef)
            else task_ref
            if isinstance(task_ref, dict)
            else None
        ),
        "blockers": [blocker],
        "full_artifact_readback_verified": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }
