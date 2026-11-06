from __future__ import annotations

import math
from itertools import pairwise
from typing import Literal

from chem_compute_core.contracts import Severity
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import (
    DomainRef,
    ResolvedStructureReviewImage,
    StructureReviewFinding,
    StructureSemantic,
    canonical_model_sha256,
    canonical_structure_image_sequence_sha256,
)


class VaspNebStructureReviewProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_ref: DomainRef
    version: str = Field(min_length=1)
    lattice_tolerance_angstrom: float = Field(gt=0.0)
    duplicate_image_tolerance_angstrom: float = Field(gt=0.0)
    maximum_adjacent_displacement_angstrom: float = Field(gt=0.0)
    minimum_interatomic_distance_angstrom: float = Field(gt=0.0)
    identity_exchange_margin_angstrom: float = Field(gt=0.0)


VASP_NEB_STRUCTURE_REVIEW_PROFILE = VaspNebStructureReviewProfile(
    profile_ref=DomainRef(
        ref_id="vasp.neb.structure-review.v1",
        ref_type="structure_rule_profile",
    ),
    version="1.0.0",
    lattice_tolerance_angstrom=1e-6,
    duplicate_image_tolerance_angstrom=1e-6,
    maximum_adjacent_displacement_angstrom=1.5,
    minimum_interatomic_distance_angstrom=0.6,
    identity_exchange_margin_angstrom=0.25,
)


class VaspNebImageMetric(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    image_id: str = Field(min_length=1)
    minimum_distance_angstrom: float | None = Field(default=None, gt=0.0)


class VaspNebAdjacentStepMetric(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    from_image_id: str = Field(min_length=1)
    to_image_id: str = Field(min_length=1)
    maximum_wrapped_displacement_angstrom: float | None = Field(default=None, ge=0.0)
    max_mic_displacement_angstrom: float | None = Field(default=None, ge=0.0)
    mean_mic_displacement_angstrom: float | None = Field(default=None, ge=0.0)
    maximum_displacement_atom_id: int | None = Field(default=None, ge=0)
    suspected_identity_exchange_atom_ids: tuple[int, ...] = ()


class _VaspNebPathEvidencePayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_ref: DomainRef
    profile_version: str = Field(min_length=1)
    sequence_semantic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    image_ids: tuple[str, ...] = Field(min_length=3)
    image_metrics: tuple[VaspNebImageMetric, ...] = Field(min_length=3)
    adjacent_steps: tuple[VaspNebAdjacentStepMetric, ...] = Field(min_length=2)
    rule_flags: tuple[str, ...] = ()
    risk_image_ids: tuple[str, ...] = ()
    barrier_qualification_performed: Literal[False] = False
    scientific_success: Literal[False] = False


class VaspNebPathEvidence(_VaspNebPathEvidencePayload):
    evidence_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def issue(cls, **values: object) -> VaspNebPathEvidence:
        payload = _VaspNebPathEvidencePayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            evidence_id=f"vasp-neb-path-evidence.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_evidence(self) -> VaspNebPathEvidence:
        payload = _VaspNebPathEvidencePayload.model_validate(
            self.model_dump(mode="python", exclude={"evidence_id", "content_sha256"})
        )
        expected = canonical_model_sha256(payload)
        if self.content_sha256 != expected:
            raise ValueError("VASP NEB path evidence hash mismatch")
        if self.evidence_id != f"vasp-neb-path-evidence.{expected}":
            raise ValueError("VASP NEB path evidence ID mismatch")
        if tuple(item.image_id for item in self.image_metrics) != self.image_ids:
            raise ValueError("VASP NEB path evidence image metric order mismatch")
        expected_steps = tuple(zip(self.image_ids[:-1], self.image_ids[1:], strict=True))
        actual_steps = tuple((item.from_image_id, item.to_image_id) for item in self.adjacent_steps)
        if actual_steps != expected_steps:
            raise ValueError("VASP NEB adjacent step order mismatch")
        if any(image_id not in self.image_ids for image_id in self.risk_image_ids):
            raise ValueError("VASP NEB risk image is outside the sequence")
        return self


class _FindingSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str
    message: str
    affected_image_ids: tuple[str, ...]
    affected_atom_ids: tuple[int, ...] = ()
    metrics: tuple[tuple[str, str], ...] = ()


def analyze_vasp_neb_image_sequence(
    images: tuple[ResolvedStructureReviewImage, ...],
    *,
    profile: VaspNebStructureReviewProfile = VASP_NEB_STRUCTURE_REVIEW_PROFILE,
) -> tuple[VaspNebPathEvidence, tuple[StructureReviewFinding, ...]]:
    checked = tuple(
        ResolvedStructureReviewImage.model_validate(image.model_dump(mode="python"))
        for image in images
    )
    sequence_sha256 = canonical_structure_image_sequence_sha256(checked)
    base = checked[0].semantic
    finding_specs: list[_FindingSpec] = []
    rule_flags: set[str] = set()
    risk_images: set[str] = set()

    for image in checked[1:]:
        _record_invariant_findings(
            base,
            image.semantic,
            image.image_id,
            profile,
            finding_specs,
            rule_flags,
            risk_images,
        )

    image_metrics: list[VaspNebImageMetric] = []
    for image in checked:
        minimum_distance = _minimum_distance(image.semantic)
        image_metrics.append(
            VaspNebImageMetric(
                image_id=image.image_id,
                minimum_distance_angstrom=_rounded_optional(minimum_distance),
            )
        )
        if (
            minimum_distance is not None
            and minimum_distance < profile.minimum_interatomic_distance_angstrom
        ):
            _append_finding(
                finding_specs,
                rule_flags,
                risk_images,
                rule_id="vasp.neb.interatomic_collision",
                message="An NEB image contains an interatomic distance below the review profile.",
                image_ids=(image.image_id,),
                metrics=(("minimum_distance_angstrom", _metric(minimum_distance)),),
            )

    adjacent_steps: list[VaspNebAdjacentStepMetric] = []
    for previous, current in pairwise(checked):
        step = _adjacent_step(previous, current, profile)
        adjacent_steps.append(step)
        pair = (previous.image_id, current.image_id)
        maximum_mic = step.max_mic_displacement_angstrom
        if maximum_mic is not None and maximum_mic <= profile.duplicate_image_tolerance_angstrom:
            _append_finding(
                finding_specs,
                rule_flags,
                risk_images,
                rule_id="vasp.neb.duplicate_image",
                message="Adjacent NEB images are geometrically duplicate within the review profile.",
                image_ids=pair,
                metrics=(("maximum_mic_displacement_angstrom", _metric(maximum_mic)),),
            )
        if maximum_mic is not None and maximum_mic > profile.maximum_adjacent_displacement_angstrom:
            affected_atom_ids = (
                ()
                if step.maximum_displacement_atom_id is None
                else (step.maximum_displacement_atom_id,)
            )
            _append_finding(
                finding_specs,
                rule_flags,
                risk_images,
                rule_id="vasp.neb.adjacent_displacement",
                message="An adjacent NEB image step exceeds the versioned displacement threshold.",
                image_ids=pair,
                atom_ids=affected_atom_ids,
                metrics=(("maximum_mic_displacement_angstrom", _metric(maximum_mic)),),
            )
        if step.suspected_identity_exchange_atom_ids:
            _append_finding(
                finding_specs,
                rule_flags,
                risk_images,
                rule_id="vasp.neb.atom_identity_exchange",
                message="Same-species nearest mappings conflict with ordered atom identities.",
                image_ids=pair,
                atom_ids=step.suspected_identity_exchange_atom_ids,
            )

    image_ids = tuple(image.image_id for image in checked)
    evidence = VaspNebPathEvidence.issue(
        profile_ref=profile.profile_ref,
        profile_version=profile.version,
        sequence_semantic_sha256=sequence_sha256,
        image_ids=image_ids,
        image_metrics=tuple(image_metrics),
        adjacent_steps=tuple(adjacent_steps),
        rule_flags=tuple(sorted(rule_flags)),
        risk_image_ids=tuple(image_id for image_id in image_ids if image_id in risk_images),
    )
    findings = tuple(
        StructureReviewFinding.issue(
            rule_id=spec.rule_id,
            rule_version=profile.version,
            category="neb_path_geometry",
            severity=Severity.HIGH,
            message=spec.message,
            evidence_refs=(evidence.evidence_id,),
            affected_atom_ids=spec.affected_atom_ids,
            affected_image_ids=spec.affected_image_ids,
            metrics=spec.metrics,
        )
        for spec in finding_specs
    )
    return evidence, findings


def _record_invariant_findings(
    base: StructureSemantic,
    current: StructureSemantic,
    image_id: str,
    profile: VaspNebStructureReviewProfile,
    findings: list[_FindingSpec],
    flags: set[str],
    risk_images: set[str],
) -> None:
    checks = (
        (
            len(current.atom_order) != len(base.atom_order),
            "vasp.neb.atom_count_consistency",
            "An NEB image has a different atom count from the initial endpoint.",
        ),
        (
            current.atom_order != base.atom_order,
            "vasp.neb.species_order_consistency",
            "An NEB image changes the ordered species identity from the initial endpoint.",
        ),
        (
            current.pbc != base.pbc,
            "vasp.neb.pbc_consistency",
            "An NEB image changes periodic boundary conditions from the initial endpoint.",
        ),
        (
            current.constraints != base.constraints,
            "vasp.neb.constraint_consistency",
            "An NEB image changes constraints from the initial endpoint.",
        ),
    )
    for failed, rule_id, message in checks:
        if failed:
            _append_finding(
                findings,
                flags,
                risk_images,
                rule_id=rule_id,
                message=message,
                image_ids=(image_id,),
            )
    lattice_delta = max(
        abs(actual - expected)
        for actual_row, expected_row in zip(current.lattice, base.lattice, strict=True)
        for actual, expected in zip(actual_row, expected_row, strict=True)
    )
    if lattice_delta > profile.lattice_tolerance_angstrom:
        _append_finding(
            findings,
            flags,
            risk_images,
            rule_id="vasp.neb.lattice_consistency",
            message="An NEB image changes the lattice beyond the review profile tolerance.",
            image_ids=(image_id,),
            metrics=(("maximum_lattice_delta_angstrom", _metric(lattice_delta)),),
        )


def _adjacent_step(
    previous: ResolvedStructureReviewImage,
    current: ResolvedStructureReviewImage,
    profile: VaspNebStructureReviewProfile,
) -> VaspNebAdjacentStepMetric:
    if len(previous.semantic.atom_order) != len(current.semantic.atom_order):
        return VaspNebAdjacentStepMetric(
            from_image_id=previous.image_id,
            to_image_id=current.image_id,
        )
    wrapped, mic = _paired_displacements(previous.semantic, current.semantic)
    maximum_index = max(range(len(mic)), key=mic.__getitem__)
    exchange_atoms = _suspected_identity_exchange_atoms(
        previous.semantic,
        current.semantic,
        margin=profile.identity_exchange_margin_angstrom,
    )
    return VaspNebAdjacentStepMetric(
        from_image_id=previous.image_id,
        to_image_id=current.image_id,
        maximum_wrapped_displacement_angstrom=_rounded_optional(max(wrapped)),
        max_mic_displacement_angstrom=_rounded_optional(max(mic)),
        mean_mic_displacement_angstrom=_rounded_optional(sum(mic) / len(mic)),
        maximum_displacement_atom_id=maximum_index,
        suspected_identity_exchange_atom_ids=exchange_atoms,
    )


def _paired_displacements(
    previous: StructureSemantic,
    current: StructureSemantic,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    raw_vectors = tuple(
        _fractional_delta_to_cartesian(
            _vector_delta(first, second),
            previous.lattice,
        )
        for first, second in zip(
            previous.fractional_coordinates,
            current.fractional_coordinates,
            strict=True,
        )
    )
    wrapped = tuple(_norm(vector) for vector in raw_vectors)
    return wrapped, _mic_lengths(raw_vectors, previous.lattice, previous.pbc)


def _minimum_distance(semantic: StructureSemantic) -> float | None:
    if len(semantic.fractional_coordinates) < 2:
        return None
    vectors = []
    for first_index, first in enumerate(semantic.fractional_coordinates[:-1]):
        for second in semantic.fractional_coordinates[first_index + 1 :]:
            vectors.append(
                _fractional_delta_to_cartesian(
                    _vector_delta(first, second),
                    semantic.lattice,
                )
            )
    return min(_mic_lengths(tuple(vectors), semantic.lattice, semantic.pbc))


def _suspected_identity_exchange_atoms(
    previous: StructureSemantic,
    current: StructureSemantic,
    *,
    margin: float,
) -> tuple[int, ...]:
    if previous.atom_order != current.atom_order:
        return ()
    affected: set[int] = set()
    for atom_id, species in enumerate(previous.atom_order):
        identity_distance = _mic_distance_between(
            previous.fractional_coordinates[atom_id],
            current.fractional_coordinates[atom_id],
            previous,
        )
        alternatives = tuple(
            (
                candidate_id,
                _mic_distance_between(
                    previous.fractional_coordinates[atom_id],
                    current.fractional_coordinates[candidate_id],
                    previous,
                ),
            )
            for candidate_id, candidate_species in enumerate(current.atom_order)
            if candidate_species == species
        )
        nearest_id, nearest_distance = min(alternatives, key=lambda item: (item[1], item[0]))
        if nearest_id != atom_id and identity_distance - nearest_distance > margin:
            affected.update((atom_id, nearest_id))
    return tuple(sorted(affected))


def _mic_distance_between(
    first: tuple[float, float, float],
    second: tuple[float, float, float],
    semantic: StructureSemantic,
) -> float:
    raw = _fractional_delta_to_cartesian(
        _vector_delta(first, second),
        semantic.lattice,
    )
    return _mic_lengths((raw,), semantic.lattice, semantic.pbc)[0]


def _mic_lengths(
    vectors: tuple[tuple[float, float, float], ...],
    lattice: tuple[tuple[float, float, float], ...],
    pbc: tuple[bool, bool, bool],
) -> tuple[float, ...]:
    from ase.geometry import find_mic

    _, lengths = find_mic(vectors, cell=lattice, pbc=pbc)  # type: ignore[no-untyped-call]
    return tuple(float(value) for value in lengths)


def _fractional_delta_to_cartesian(
    vector: tuple[float, float, float],
    lattice: tuple[tuple[float, float, float], ...],
) -> tuple[float, float, float]:
    return (
        sum(vector[row] * lattice[row][0] for row in range(3)),
        sum(vector[row] * lattice[row][1] for row in range(3)),
        sum(vector[row] * lattice[row][2] for row in range(3)),
    )


def _vector_delta(
    first: tuple[float, float, float],
    second: tuple[float, float, float],
) -> tuple[float, float, float]:
    return (second[0] - first[0], second[1] - first[1], second[2] - first[2])


def _append_finding(
    findings: list[_FindingSpec],
    flags: set[str],
    risk_images: set[str],
    *,
    rule_id: str,
    message: str,
    image_ids: tuple[str, ...],
    atom_ids: tuple[int, ...] = (),
    metrics: tuple[tuple[str, str], ...] = (),
) -> None:
    findings.append(
        _FindingSpec(
            rule_id=rule_id,
            message=message,
            affected_image_ids=image_ids,
            affected_atom_ids=atom_ids,
            metrics=metrics,
        )
    )
    flags.add(f"{rule_id}:{','.join(image_ids)}")
    risk_images.update(image_ids)


def _norm(vector: tuple[float, float, float]) -> float:
    return math.sqrt(sum(value * value for value in vector))


def _metric(value: float) -> str:
    return f"{value:.12g}"


def _rounded_optional(value: float | None) -> float | None:
    return None if value is None else round(float(value), 12)


__all__ = [
    "VASP_NEB_STRUCTURE_REVIEW_PROFILE",
    "VaspNebAdjacentStepMetric",
    "VaspNebImageMetric",
    "VaspNebPathEvidence",
    "VaspNebStructureReviewProfile",
    "analyze_vasp_neb_image_sequence",
]
