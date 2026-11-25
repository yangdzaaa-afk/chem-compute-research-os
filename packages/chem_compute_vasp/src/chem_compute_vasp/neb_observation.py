"""Bounded VASP/NEB parser observations for local or snapshot text."""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal

from chem_compute_core.transport_observation import (
    TransportObservationReceipt,
    TransportPathDomain,
    TransportReceiptStatus,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

NEB_OBSERVATION_CONTRACT_VERSION = "chem_compute_vasp.neb_observation.v1"
NEB_OBSERVATION_MAX_IMAGES = 32
NEB_PARSER_FILE_MAX_CHARS = 256 * 1024

RequiredAccuracyState = Literal["reached", "not_reached", "unknown"]
RuntimeFatalState = Literal["observed", "none_observed", "unknown"]
LocalMomentsState = Literal["observed", "missing", "incomplete", "unknown"]

_FLOAT = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"
_IONIC_SUMMARY_PATTERN = re.compile(
    rf"^\s*({_FLOAT})\s+F=\s*({_FLOAT})\s+E0=\s*({_FLOAT})",
    re.MULTILINE,
)
_TOTEN_PATTERN = re.compile(rf"TOTEN\s*=\s*({_FLOAT})\s+eV", re.IGNORECASE)
_NUMBER_PATTERN = re.compile(_FLOAT)

_OUTCAR_FATAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("zbrent_fatal_error", re.compile(r"\bZBRENT:\s*fatal error\b", re.IGNORECASE)),
    ("edddav_error", re.compile(r"\bERROR\s+EDDDAV\b", re.IGNORECASE)),
    ("eddrmm_error", re.compile(r"\bERROR\s+EDDRMM\b", re.IGNORECASE)),
    ("very_bad_news", re.compile(r"\bVERY BAD NEWS!\b", re.IGNORECASE)),
    (
        "brmix_serious",
        re.compile(r"\bBRMIX:\s+very serious problems\b", re.IGNORECASE),
    ),
    ("zhegv_failed", re.compile(r"\b(?:call to\s+)?ZHEGV\s+failed\b", re.IGNORECASE)),
    (
        "internal_error",
        re.compile(r"\binternal error in subroutine\b", re.IGNORECASE),
    ),
    (
        "segmentation_fault",
        re.compile(r"\bsegmentation fault\b|\bSIGSEGV\b", re.IGNORECASE),
    ),
    (
        "walltime_stop",
        re.compile(r"\bwall\s*time\b.*\bexceeded\b|\btime limit\b", re.IGNORECASE),
    ),
    (
        "out_of_memory",
        re.compile(
            r"\bout of memory\b|\bOOM\b|\bcannot allocate memory\b",
            re.IGNORECASE,
        ),
    ),
    (
        "mpi_abort",
        re.compile(r"\bMPI_Abort\b|\bMPI_ABORT\b|\bmpirun noticed\b", re.IGNORECASE),
    ),
    (
        "forrtl_error",
        re.compile(r"\bforrtl:\s*(?:severe|error)\b", re.IGNORECASE),
    ),
)


class VaspNebObservationStatus(StrEnum):
    BLOCKED = "blocked"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class VaspNebObservationOperation(StrEnum):
    PARSE = "parse"
    CHECK = "check"


class VaspNebParserFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    logical_name: Literal["POSCAR", "CONTCAR", "OSZICAR", "OUTCAR"]
    source_ref: str = Field(min_length=1)
    requested_path: str = Field(min_length=1)
    resolved_path: str | None = None
    exists: bool
    full_size_bytes: int | None = Field(default=None, ge=0)
    truncated: bool = False
    text: str = Field(default="", max_length=NEB_PARSER_FILE_MAX_CHARS)

    @model_validator(mode="after")
    def validate_file_observation(self) -> VaspNebParserFile:
        observed_bytes = len(self.text.encode("utf-8"))
        if not self.exists:
            if self.resolved_path is not None or self.full_size_bytes is not None:
                raise ValueError("missing parser files cannot have resolved path or size")
            if self.truncated or self.text:
                raise ValueError("missing parser files cannot carry text or truncation")
            return self
        if not self.resolved_path:
            raise ValueError("observed parser files require a resolved path")
        if self.full_size_bytes is None or self.full_size_bytes < observed_bytes:
            raise ValueError("parser file size cannot be smaller than observed text")
        expected_truncated = self.full_size_bytes > observed_bytes
        if self.truncated != expected_truncated:
            raise ValueError("parser file truncation must match full and observed sizes")
        return self


class VaspNebImageInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    image_id: str = Field(min_length=1, pattern=r"^\d+$")
    role: Literal["initial", "internal", "final"]
    requested_workdir: str = Field(min_length=1)
    resolved_workdir: str | None = None
    files: tuple[VaspNebParserFile, ...] = Field(max_length=4)

    @model_validator(mode="after")
    def validate_file_coverage(self) -> VaspNebImageInput:
        names = [item.logical_name for item in self.files]
        if len(names) != len(set(names)):
            raise ValueError("file logical names must be unique within one image")
        return self


class VaspNebObservationRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: str = Field(min_length=1)
    operation: VaspNebObservationOperation = VaspNebObservationOperation.PARSE
    source_snapshot_id: str = Field(min_length=1)
    observed_at: datetime
    target: str | None = None
    requested_workdir: str = Field(min_length=1)
    path_domain: TransportPathDomain
    transport_receipt: TransportObservationReceipt
    images: tuple[VaspNebImageInput, ...] = Field(
        max_length=NEB_OBSERVATION_MAX_IMAGES,
    )
    snapshot_runtime_fatal_markers: tuple[str, ...] = ()
    snapshot_runtime_fatal_status: RuntimeFatalState = "unknown"
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_source_binding(self) -> VaspNebObservationRequest:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("NEB observations require timezone-aware observed_at")
        if self.observed_at != self.transport_receipt.observed_at:
            raise ValueError("NEB observation and transport timestamps must match")
        if (
            self.transport_receipt.target is not None
            and self.target != self.transport_receipt.target
        ):
            raise ValueError("NEB observation target must match the transport receipt")
        if not self.images and self.transport_receipt.status not in {
            TransportReceiptStatus.BLOCKED,
            TransportReceiptStatus.FAILED,
        }:
            raise ValueError("empty NEB image observations require blocked or failed transport")
        image_ids = [image.image_id for image in self.images]
        if len(image_ids) != len(set(image_ids)):
            raise ValueError("NEB image IDs must be unique")
        if (self.snapshot_runtime_fatal_status == "observed") != bool(
            self.snapshot_runtime_fatal_markers
        ):
            raise ValueError("snapshot fatal status must match observed fatal markers")
        if self.path_domain == TransportPathDomain.REMOTE_POSIX:
            root = PurePosixPath(self.requested_workdir)
            if not root.is_absolute():
                raise ValueError("remote NEB workdir must be an absolute POSIX path")
            for image in self.images:
                if PurePosixPath(image.requested_workdir) != root / image.image_id:
                    raise ValueError(
                        "remote image workdirs must be direct children of the NEB root"
                    )
        return self


class VaspStructureFingerprint(BaseModel):
    """Text-representation fingerprints, not canonical physical-equivalence hashes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_file: Literal["POSCAR", "CONTCAR"]
    atom_count: int = Field(gt=0)
    species: tuple[str, ...]
    counts: tuple[int, ...]
    coordinate_mode: Literal["direct", "cartesian"]
    selective_dynamics: bool
    cell_representation_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description=(
            "SHA-256 of the parsed cell representation; not a physical-equivalence "
            "canonical hash and not a scientific gate."
        ),
    )
    species_order_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 of parsed species order; observation evidence only.",
    )
    structure_representation_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description=(
            "SHA-256 of the parsed structure representation; not a physical-equivalence "
            "canonical hash and not a scientific gate."
        ),
    )


class VaspLocalMoment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    atom_index: int = Field(gt=0)
    species: str | None = None
    s: float
    p: float
    d: float
    total: float


class VaspNebImageObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    image_id: str = Field(min_length=1)
    role: Literal["initial", "internal", "final"]
    requested_workdir: str = Field(min_length=1)
    resolved_workdir: str | None = None
    ionic_step: int | float | None = None
    final_energy_ev: float | None = None
    max_force_ev_per_ang: float | None = None
    required_accuracy: Literal["reached", "not_reached", "unknown"]
    runtime_fatal_markers: tuple[str, ...] = ()
    runtime_fatal_status: Literal["observed", "none_observed", "unknown"]
    structure: VaspStructureFingerprint | None = None
    local_moments: tuple[VaspLocalMoment, ...] = ()
    local_moments_status: Literal["observed", "missing", "incomplete", "unknown"]
    parser_blockers: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_runtime_fatal_evidence(self) -> VaspNebImageObservation:
        if self.runtime_fatal_markers and self.runtime_fatal_status != "observed":
            raise ValueError("image runtime fatal markers require observed status")
        return self


class VaspNebObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=NEB_OBSERVATION_CONTRACT_VERSION,
        pattern=r"^chem_compute_vasp\.neb_observation\.v1$",
    )
    request_id: str = Field(min_length=1)
    operation: VaspNebObservationOperation
    source_snapshot_id: str = Field(min_length=1)
    observed_at: datetime
    target: str | None = None
    requested_workdir: str = Field(min_length=1)
    path_domain: TransportPathDomain
    transport_receipt: TransportObservationReceipt
    status: VaspNebObservationStatus
    images: tuple[VaspNebImageObservation, ...]
    snapshot_runtime_fatal_markers: tuple[str, ...] = ()
    snapshot_runtime_fatal_status: RuntimeFatalState = "unknown"
    parser_blockers: tuple[str, ...] = ()
    limitations: tuple[str, ...] = (
        "bounded_parser_text_is_not_complete_artifact_validation",
        "parser_observation_is_not_scientific_convergence",
        "parser_observation_is_not_neb_path_or_barrier_qualification",
        "representation_hashes_are_not_physical_equivalence_or_scientific_gates",
    )
    scientific_qualification_performed: Literal[False] = False
    claim_release_performed: Literal[False] = False
    can_promote_to_success: Literal[False] = False


def parse_vasp_neb_observation(request: VaspNebObservationRequest) -> VaspNebObservation:
    if request.transport_receipt.status in {
        TransportReceiptStatus.BLOCKED,
        TransportReceiptStatus.FAILED,
    }:
        return VaspNebObservation(
            request_id=request.request_id,
            operation=request.operation,
            source_snapshot_id=request.source_snapshot_id,
            observed_at=request.observed_at,
            target=request.target,
            requested_workdir=request.requested_workdir,
            path_domain=request.path_domain,
            transport_receipt=request.transport_receipt,
            status=(
                VaspNebObservationStatus.BLOCKED
                if request.transport_receipt.status == TransportReceiptStatus.BLOCKED
                else VaspNebObservationStatus.FAILED
            ),
            images=(),
            snapshot_runtime_fatal_markers=request.snapshot_runtime_fatal_markers,
            snapshot_runtime_fatal_status=request.snapshot_runtime_fatal_status,
            parser_blockers=tuple(
                [
                    f"transport_{request.transport_receipt.status}",
                    *(
                        ("snapshot_runtime_fatal_markers_observed",)
                        if request.snapshot_runtime_fatal_markers
                        else ()
                    ),
                ]
            ),
            limitations=tuple(
                dict.fromkeys(
                    [
                        *VaspNebObservation.model_fields["limitations"].default,
                        *request.limitations,
                    ]
                )
            ),
        )
    images = tuple(_parse_image(image) for image in request.images)
    if request.snapshot_runtime_fatal_markers:
        images = tuple(
            image
            if image.runtime_fatal_markers
            else image.model_copy(
                update={
                    "runtime_fatal_status": "unknown",
                    "parser_blockers": tuple(
                        dict.fromkeys(
                            [
                                *image.parser_blockers,
                                "snapshot_runtime_fatal_not_attributable_to_image",
                            ]
                        )
                    ),
                }
            )
            for image in images
        )
    blockers = tuple(
        f"image:{image.image_id}:{blocker}" for image in images for blocker in image.parser_blockers
    )
    if request.snapshot_runtime_fatal_markers:
        blockers = (*blockers, "snapshot_runtime_fatal_markers_observed")
    return VaspNebObservation(
        request_id=request.request_id,
        operation=request.operation,
        source_snapshot_id=request.source_snapshot_id,
        observed_at=request.observed_at,
        target=request.target,
        requested_workdir=request.requested_workdir,
        path_domain=request.path_domain,
        transport_receipt=request.transport_receipt,
        status=VaspNebObservationStatus.COMPLETED
        if not blockers
        else VaspNebObservationStatus.PARTIAL,
        images=images,
        snapshot_runtime_fatal_markers=request.snapshot_runtime_fatal_markers,
        snapshot_runtime_fatal_status=request.snapshot_runtime_fatal_status,
        parser_blockers=blockers,
        limitations=tuple(
            dict.fromkeys(
                [
                    *VaspNebObservation.model_fields["limitations"].default,
                    *request.limitations,
                ]
            )
        ),
    )


def _parse_image(image: VaspNebImageInput) -> VaspNebImageObservation:
    files: dict[str, VaspNebParserFile] = {item.logical_name: item for item in image.files}
    oszicar = files.get("OSZICAR")
    outcar = files.get("OUTCAR")
    oszicar_text = oszicar.text if oszicar is not None and oszicar.exists else ""
    outcar_text = outcar.text if outcar is not None and outcar.exists else ""
    ionic_step, oszicar_energy = _parse_latest_oszicar(oszicar_text)
    outcar_energy = _parse_latest_toten(outcar_text)
    final_energy = oszicar_energy if oszicar_energy is not None else outcar_energy
    structure = _select_structure(files)
    max_force = _parse_last_complete_force(
        outcar_text,
        expected_atom_count=structure.atom_count if structure is not None else None,
    )
    required_accuracy = _required_accuracy(outcar)
    fatal_markers, fatal_status = _runtime_fatals(outcar)
    local_moments, local_moments_status = _parse_local_moments(
        outcar,
        structure,
    )
    blockers: list[str] = []
    if ionic_step is None:
        blockers.append("oszicar_has_no_ionic_step")
    if final_energy is None:
        blockers.append("no_final_energy_observed")
    if max_force is None:
        blockers.append("outcar_tail_has_no_complete_force_block")
    if required_accuracy == "unknown":
        blockers.append("outcar_truncated_before_required_accuracy_evidence")
    if fatal_status == "unknown":
        blockers.append("outcar_truncated_before_runtime_fatal_evidence")
    if fatal_markers:
        blockers.append("runtime_fatal_markers_observed")
    if structure is None:
        blockers.append("no_complete_poscar_or_contcar_structure")
    return VaspNebImageObservation(
        image_id=image.image_id,
        role=image.role,
        requested_workdir=image.requested_workdir,
        resolved_workdir=image.resolved_workdir,
        ionic_step=ionic_step,
        final_energy_ev=final_energy,
        max_force_ev_per_ang=max_force,
        required_accuracy=required_accuracy,
        runtime_fatal_markers=fatal_markers,
        runtime_fatal_status=fatal_status,
        structure=structure,
        local_moments=local_moments,
        local_moments_status=local_moments_status,
        parser_blockers=tuple(blockers),
    )


def _parse_latest_oszicar(text: str) -> tuple[int | float | None, float | None]:
    matches = list(_IONIC_SUMMARY_PATTERN.finditer(text))
    if not matches:
        return None, None
    match = matches[-1]
    raw_step = float(match.group(1))
    step: int | float = int(raw_step) if raw_step.is_integer() else raw_step
    return step, _finite_float(match.group(2))


def _parse_latest_toten(text: str) -> float | None:
    matches = _TOTEN_PATTERN.findall(text)
    return _finite_float(matches[-1]) if matches else None


def _parse_last_complete_force(
    text: str,
    *,
    expected_atom_count: int | None,
) -> float | None:
    if expected_atom_count is None:
        return None
    last_block: list[float] | None = None
    current: list[float] | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if "TOTAL-FORCE" in line.upper():
            last_block = None
            current = []
            continue
        if current is None:
            continue
        values = [_finite_float(value) for value in _NUMBER_PATTERN.findall(line)]
        finite_values = [value for value in values if value is not None]
        if len(finite_values) >= 6:
            force_x, force_y, force_z = finite_values[-3:]
            current.append(math.sqrt(force_x**2 + force_y**2 + force_z**2))
            continue
        if "total drift" in line.lower():
            if len(current) == expected_atom_count:
                last_block = current
            current = None
    if last_block:
        return max(last_block)
    return None


def _required_accuracy(outcar: VaspNebParserFile | None) -> RequiredAccuracyState:
    if outcar is None or not outcar.exists:
        return "unknown"
    if "reached required accuracy" in outcar.text.casefold():
        return "reached"
    return "unknown" if outcar.truncated else "not_reached"


def _runtime_fatals(
    outcar: VaspNebParserFile | None,
) -> tuple[tuple[str, ...], RuntimeFatalState]:
    if outcar is None or not outcar.exists:
        return (), "unknown"
    markers = tuple(
        marker for marker, pattern in _OUTCAR_FATAL_PATTERNS if pattern.search(outcar.text)
    )
    if markers:
        return markers, "observed"
    if outcar.truncated:
        return (), "unknown"
    return (), "none_observed"


def _select_structure(
    files: dict[str, VaspNebParserFile],
) -> VaspStructureFingerprint | None:
    for name in ("CONTCAR", "POSCAR"):
        item = files.get(name)
        if item is None or not item.exists or item.truncated:
            continue
        parsed = parse_neb_structure_fingerprint(item.text, source_file=name)
        if parsed is not None:
            return parsed
    return None


def parse_neb_structure_fingerprint(
    text: str,
    *,
    source_file: Literal["POSCAR", "CONTCAR"],
) -> VaspStructureFingerprint | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    try:
        scale = _float_row(lines[1])
        lattice = tuple(_float_row(lines[index])[:3] for index in range(2, 5))
        if len(scale) not in {1, 3} or any(len(row) != 3 for row in lattice):
            return None
        species = tuple(lines[5].split())
        counts = tuple(int(value) for value in lines[6].split())
        if not species or len(species) != len(counts) or any(count <= 0 for count in counts):
            return None
        cursor = 7
        selective_dynamics = lines[cursor].casefold().startswith("selective")
        if selective_dynamics:
            cursor += 1
        raw_mode = lines[cursor].casefold()
        if not raw_mode.startswith(("direct", "cartesian", "k")):
            return None
        coordinate_mode: Literal["direct", "cartesian"] = (
            "direct" if raw_mode.startswith("direct") else "cartesian"
        )
        cursor += 1
        atom_count = sum(counts)
        coordinate_lines = lines[cursor : cursor + atom_count]
        if len(coordinate_lines) != atom_count:
            return None
        coordinates = []
        selective_flags = []
        for line in coordinate_lines:
            parts = line.split()
            if len(parts) < 3:
                return None
            position = tuple(float(value) for value in parts[:3])
            if not all(math.isfinite(value) for value in position):
                return None
            coordinates.append(position)
            if selective_dynamics:
                if len(parts) < 6:
                    return None
                selective_flags.append(tuple(value.upper() for value in parts[3:6]))
        species_order = tuple(
            symbol for symbol, count in zip(species, counts, strict=True) for _ in range(count)
        )
    except (IndexError, ValueError):
        return None
    cell_payload = {"scale": scale, "lattice": lattice}
    species_payload = {"species_order": species_order}
    structure_payload = {
        "cell": cell_payload,
        "species_order": species_order,
        "coordinate_mode": coordinate_mode,
        "coordinates": coordinates,
        "selective_dynamics": selective_dynamics,
        "selective_flags": selective_flags,
    }
    return VaspStructureFingerprint(
        source_file=source_file,
        atom_count=atom_count,
        species=species,
        counts=counts,
        coordinate_mode=coordinate_mode,
        selective_dynamics=selective_dynamics,
        cell_representation_sha256=_sha256_json(cell_payload),
        species_order_sha256=_sha256_json(species_payload),
        structure_representation_sha256=_sha256_json(structure_payload),
    )


def _parse_local_moments(
    outcar: VaspNebParserFile | None,
    structure: VaspStructureFingerprint | None,
) -> tuple[tuple[VaspLocalMoment, ...], LocalMomentsState]:
    if outcar is None or not outcar.exists:
        return (), "unknown"
    tables: list[tuple[list[tuple[int, float, float, float, float]], bool]] = []
    lines = outcar.text.splitlines()
    for index, line in enumerate(lines):
        if "magnetization (x)" not in line.casefold():
            continue
        rows: list[tuple[int, float, float, float, float]] = []
        terminated = False
        for candidate in lines[index + 1 :]:
            stripped = candidate.strip()
            terminator = re.fullmatch(
                rf"tot\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})",
                stripped,
                flags=re.IGNORECASE,
            )
            if rows and terminator:
                terminated = all(
                    math.isfinite(float(terminator.group(item))) for item in range(1, 5)
                )
                break
            if rows and stripped.casefold().startswith("tot"):
                break
            match = re.match(
                rf"^\s*(\d+)\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})\s*$",
                candidate,
            )
            if match:
                s_value, p_value, d_value, total = (
                    float(match.group(item)) for item in range(2, 6)
                )
                values = (s_value, p_value, d_value, total)
                if all(math.isfinite(value) for value in values):
                    rows.append((int(match.group(1)), s_value, p_value, d_value, total))
            elif rows and stripped and set(stripped) != {"-"}:
                break
        if rows:
            tables.append((rows, terminated))
    if not tables:
        return (
            (),
            "unknown" if outcar.truncated else "missing",
        )
    rows, terminated = tables[-1]
    species_order = (
        tuple(
            symbol
            for symbol, count in zip(structure.species, structure.counts, strict=True)
            for _ in range(count)
        )
        if structure is not None
        else ()
    )
    moments = tuple(
        VaspLocalMoment(
            atom_index=atom_index,
            species=species_order[atom_index - 1] if 0 < atom_index <= len(species_order) else None,
            s=s_value,
            p=p_value,
            d=d_value,
            total=total,
        )
        for atom_index, s_value, p_value, d_value, total in rows
    )
    expected_count = structure.atom_count if structure is not None else None
    complete = (
        terminated
        and expected_count is not None
        and len(moments) == expected_count
        and all(moment.atom_index == index for index, moment in enumerate(moments, start=1))
    )
    return moments, ("observed" if complete else "incomplete")


def _float_row(line: str) -> tuple[float, ...]:
    values = tuple(float(value) for value in line.split())
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError("non-finite or empty numeric row")
    return values


def _finite_float(value: str) -> float | None:
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _sha256_json(value: object) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
