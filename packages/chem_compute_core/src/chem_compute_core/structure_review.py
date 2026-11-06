from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from hashlib import sha256
from math import isfinite
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.authorization import SideEffectLevel
from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EngineFamily,
    Severity,
)
from chem_compute_core.evidence_resolution import (
    ArtifactDigestBinding,
    ResolvedEvidenceEnvelope,
    canonical_model_sha256,
)

STRUCTURE_REVIEW_CONTRACT_VERSION = "chem_compute_core.structure_review.v1"
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
_QUANTIZATION = Decimal("10000000000")
_ModelT = TypeVar("_ModelT", bound=BaseModel)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StructureReviewOutcome(StrEnum):
    PASS = "pass"
    PASS_WITH_WARNINGS = "pass_with_warnings"
    FAIL = "fail"
    HANDOFF_INCOMPLETE = "handoff_incomplete"


class StructureReviewConsumptionStatus(StrEnum):
    ACCEPTED = "accepted"
    MISSING = "missing"
    INVALID = "invalid"
    UNTRUSTED = "untrusted"
    STALE = "stale"
    BLOCKED = "blocked"


class StructureReviewInvocationKind(StrEnum):
    MANUAL = "manual"
    PRE_SUBMIT = "pre_submit"


class StructureReviewImageRole(StrEnum):
    INITIAL = "initial"
    INTERNAL = "internal"
    FINAL = "final"


def _validate_digest(value: str, label: str) -> str:
    if not _SHA256_PATTERN.fullmatch(value):
        raise ValueError(f"{label} must be lowercase hexadecimal sha256")
    return value


def _validate_vector(vector: tuple[float, ...], label: str) -> tuple[float, float, float]:
    if len(vector) != 3 or not all(isfinite(value) for value in vector):
        raise ValueError(f"{label} must contain three finite values")
    return (vector[0], vector[1], vector[2])


def _quantized(value: float, *, wrap: bool) -> int:
    if not isfinite(value):
        raise ValueError("structure semantic values must be finite")
    decimal_value = Decimal(str(value))
    if wrap:
        decimal_value %= Decimal(1)
        if decimal_value < 0:
            decimal_value += Decimal(1)
    quantized = int((decimal_value * _QUANTIZATION).to_integral_value(rounding=ROUND_HALF_EVEN))
    return quantized % int(_QUANTIZATION) if wrap else quantized


class StructureSemantic(_StrictModel):
    periodic: bool
    pbc: tuple[bool, bool, bool]
    lattice: tuple[tuple[float, float, float], ...]
    atom_order: tuple[str, ...] = Field(min_length=1)
    fractional_coordinates: tuple[tuple[float, float, float], ...] = Field(min_length=1)
    constraints: tuple[tuple[str, tuple[int, ...]], ...] = ()
    properties: tuple[tuple[str, str], ...] = ()

    @model_validator(mode="after")
    def validate_shape(self) -> StructureSemantic:
        if len(self.atom_order) != len(self.fractional_coordinates):
            raise ValueError("atom order and coordinate counts must match")
        if len(self.lattice) != 3:
            raise ValueError("structure semantic requires three lattice vectors")
        for vector in self.lattice:
            _validate_vector(vector, "lattice vector")
        for vector in self.fractional_coordinates:
            _validate_vector(vector, "fractional coordinate")
        if self.periodic != any(self.pbc):
            raise ValueError("periodic flag must match PBC flags")
        if len({key for key, _ in self.properties}) != len(self.properties):
            raise ValueError("semantic properties must have unique keys")
        if len({key for key, _ in self.constraints}) != len(self.constraints):
            raise ValueError("semantic constraints must have unique keys")
        atom_count = len(self.atom_order)
        for _, indices in self.constraints:
            if any(index < 0 or index >= atom_count for index in indices):
                raise ValueError("semantic constraint atom index is out of range")
        return self


def canonical_structure_semantic_sha256(semantic: StructureSemantic) -> str:
    checked = StructureSemantic.model_validate(semantic.model_dump(mode="python"))
    payload = {
        "periodic": checked.periodic,
        "pbc": checked.pbc,
        "lattice_q1e10": tuple(
            tuple(_quantized(value, wrap=False) for value in vector) for vector in checked.lattice
        ),
        "atom_order": checked.atom_order,
        "fractional_coordinates_q1e10": tuple(
            tuple(_quantized(value, wrap=True) for value in vector)
            for vector in checked.fractional_coordinates
        ),
        "constraints": tuple(sorted(checked.constraints, key=lambda item: item[0])),
        "properties": tuple(sorted(checked.properties, key=lambda item: item[0])),
    }
    return _sha256_json(payload)


class StructureReviewImageSource(_StrictModel):
    image_id: str = Field(min_length=1, pattern=r"^\d+$")
    role: StructureReviewImageRole
    raw_source_locator: str | None = None
    raw_source_ref: DomainRef | None = None
    expected_sha256: str | None = None

    @field_validator("expected_sha256")
    @classmethod
    def validate_expected_digest(cls, value: str | None) -> str | None:
        return _validate_digest(value, "structure image expected hash") if value else value

    @model_validator(mode="after")
    def require_source(self) -> StructureReviewImageSource:
        if self.raw_source_locator is None and self.raw_source_ref is None:
            raise ValueError("structure image locator or ref is required")
        return self


def canonical_structure_image_source_manifest_sha256(
    images: tuple[StructureReviewImageSource, ...],
) -> str:
    checked = tuple(
        StructureReviewImageSource.model_validate(image.model_dump(mode="python"))
        for image in images
    )
    _validate_structure_image_sequence(checked)
    if any(image.expected_sha256 is None for image in checked):
        raise ValueError("structure image source manifest requires every actual byte hash")
    return _sha256_json(
        {
            "images": tuple(
                {
                    "image_id": image.image_id,
                    "role": image.role,
                    "raw_input_sha256": image.expected_sha256,
                }
                for image in checked
            )
        }
    )


class StructureReviewRequest(_StrictModel):
    request_id: str = Field(min_length=1)
    engine_family: EngineFamily
    invocation_kind: StructureReviewInvocationKind
    authority_context_ref: DomainRef | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    review_subject_locator: str | None = None
    review_subject_ref: DomainRef | None = None
    input_candidate_locator: str | None = None
    input_candidate_ref: DomainRef | None = None
    raw_source_locators: tuple[str, ...] = ()
    image_sources: tuple[StructureReviewImageSource, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    caller_claims: tuple[tuple[str, str], ...] = ()
    expected_hashes: tuple[tuple[str, str], ...] = ()

    @model_validator(mode="after")
    def require_subject(self) -> StructureReviewRequest:
        if (
            self.review_subject_locator is None
            and self.review_subject_ref is None
            and not self.image_sources
        ):
            raise ValueError("structure review subject locator or ref is required")
        if len({key for key, _ in self.caller_claims}) != len(self.caller_claims):
            raise ValueError("caller claims must have unique keys")
        if self.image_sources:
            _validate_structure_image_sequence(self.image_sources)
            image_locators = tuple(
                item.raw_source_locator
                for item in self.image_sources
                if item.raw_source_locator is not None
            )
            if self.raw_source_locators and self.raw_source_locators != image_locators:
                raise ValueError("structure image raw source locator order mismatch")
        return self


def _validate_structure_image_sequence(
    images: tuple[StructureReviewImageSource, ...],
) -> None:
    _validate_structure_image_identity(
        tuple(item.image_id for item in images),
        tuple(item.role for item in images),
    )


def _validate_structure_image_identity(
    image_ids: tuple[str, ...],
    roles: tuple[StructureReviewImageRole, ...],
) -> None:
    if len(image_ids) < 3:
        raise ValueError("structure image sequence must contain endpoints and an internal image")
    if len(set(image_ids)) != len(image_ids):
        raise ValueError("structure image IDs must be unique")
    widths = {len(image_id) for image_id in image_ids}
    numeric_ids = tuple(int(image_id) for image_id in image_ids)
    if len(widths) != 1 or numeric_ids != tuple(range(len(image_ids))):
        raise ValueError("structure image IDs must be continuous and ordered from zero")
    expected_roles = (
        StructureReviewImageRole.INITIAL,
        *(StructureReviewImageRole.INTERNAL for _ in image_ids[1:-1]),
        StructureReviewImageRole.FINAL,
    )
    if roles != expected_roles:
        raise ValueError("structure image role order must be initial, internal, final")


class StructureReviewAuthorityContext(_StrictModel):
    context_id: str = Field(min_length=1)
    engine_family: EngineFamily
    task_graph_ref: DomainRef
    modeling_decision_ref: DomainRef
    task_decision_ref: DomainRef
    task_family: str = Field(min_length=1)
    review_profile: str = Field(min_length=1)
    task_intent: str = Field(min_length=1)
    review_subject_ref: DomainRef
    review_subject_sha256: str
    input_candidate_ref: DomainRef
    input_candidate_sha256: str
    parent_structure_ref: DomainRef | None = None
    atom_roles: tuple[tuple[str, tuple[int, ...]], ...] = ()

    @field_validator("review_subject_sha256", "input_candidate_sha256")
    @classmethod
    def validate_context_digest(cls, value: str) -> str:
        return _validate_digest(value, "structure review authority context hash")

    @model_validator(mode="after")
    def validate_context(self) -> StructureReviewAuthorityContext:
        if len(dict(self.atom_roles)) != len(self.atom_roles):
            raise ValueError("structure review authority context atom roles must be unique")
        return self


class StructureReviewAuthoritySnapshot(_StrictModel):
    task_graph_ref: DomainRef
    modeling_decision_ref: DomainRef
    task_decision_ref: DomainRef | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    parent_registry_ref: DomainRef
    profile_registry_ref: DomainRef
    task_family: str = Field(min_length=1)
    review_profile: str | None = Field(
        default=None,
        min_length=1,
        exclude_if=lambda value: value is None,
    )
    task_intent: str = Field(min_length=1)
    parent_structure_ref: DomainRef | None = None
    atom_roles: tuple[tuple[str, tuple[int, ...]], ...]
    engine_rule_profile_ref: DomainRef
    render_profile_by_backend: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    review_policy_ref: DomainRef
    agent_profile_by_role: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    required_backend_ids: tuple[str, ...] = Field(min_length=1)
    required_view_ids: tuple[str, ...] = Field(min_length=1)
    required_reviewer_roster: tuple[str, ...] = Field(min_length=1)
    expected_hashes: tuple[tuple[str, str], ...] = ()
    allow_warnings: bool
    consumer_resolver_profile_ref: DomainRef
    consumer_issuer_authority_ref: DomainRef

    @model_validator(mode="after")
    def validate_snapshot(self) -> StructureReviewAuthoritySnapshot:
        _require_unique(self.required_backend_ids, "required backend")
        _require_unique(self.required_view_ids, "required view")
        _require_unique(self.required_reviewer_roster, "required reviewer")
        backend_profiles = dict(self.render_profile_by_backend)
        agent_profiles = dict(self.agent_profile_by_role)
        if set(backend_profiles) != set(self.required_backend_ids):
            raise ValueError("render profile backend roster mismatch")
        if set(agent_profiles) != set(self.required_reviewer_roster):
            raise ValueError("agent profile reviewer roster mismatch")
        if len(dict(self.expected_hashes)) != len(self.expected_hashes):
            raise ValueError("authority expected hashes must have unique keys")
        for _, value in self.expected_hashes:
            _validate_digest(value, "authority expected hash")
        return self


class ResolvedStructureReviewRequirements(_StrictModel):
    requirements_id: str = Field(min_length=1)
    task_family: str = Field(min_length=1)
    review_profile: str | None = Field(
        default=None,
        min_length=1,
        exclude_if=lambda value: value is None,
    )
    task_decision_ref: DomainRef | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    task_intent: str = Field(min_length=1)
    parent_structure_ref: DomainRef | None = None
    atom_roles: tuple[tuple[str, tuple[int, ...]], ...]
    engine_rule_profile_ref: DomainRef
    render_profile_by_backend: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    review_policy_ref: DomainRef
    agent_profile_by_role: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    required_backend_ids: tuple[str, ...] = Field(min_length=1)
    required_view_ids: tuple[str, ...] = Field(min_length=1)
    required_reviewer_roster: tuple[str, ...] = Field(min_length=1)
    expected_hashes: tuple[tuple[str, str], ...]
    allow_warnings: bool
    consumer_resolver_profile_ref: DomainRef
    consumer_issuer_authority_ref: DomainRef
    authority_snapshot_evidence_ref: DomainRef
    authority_snapshot_sha256: str

    @classmethod
    def from_snapshot_evidence(
        cls,
        evidence: ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot],
    ) -> ResolvedStructureReviewRequirements:
        checked = _checked_envelope(
            evidence,
            "structure_review_authority_snapshot",
            StructureReviewAuthoritySnapshot,
        )
        snapshot = checked.content
        values: dict[str, Any] = {
            "task_family": snapshot.task_family,
            "task_intent": snapshot.task_intent,
            "parent_structure_ref": snapshot.parent_structure_ref,
            "atom_roles": snapshot.atom_roles,
            "engine_rule_profile_ref": snapshot.engine_rule_profile_ref,
            "render_profile_by_backend": snapshot.render_profile_by_backend,
            "review_policy_ref": snapshot.review_policy_ref,
            "agent_profile_by_role": snapshot.agent_profile_by_role,
            "required_backend_ids": snapshot.required_backend_ids,
            "required_view_ids": snapshot.required_view_ids,
            "required_reviewer_roster": snapshot.required_reviewer_roster,
            "expected_hashes": snapshot.expected_hashes,
            "allow_warnings": snapshot.allow_warnings,
            "consumer_resolver_profile_ref": snapshot.consumer_resolver_profile_ref,
            "consumer_issuer_authority_ref": snapshot.consumer_issuer_authority_ref,
            "authority_snapshot_evidence_ref": checked.envelope_ref,
            "authority_snapshot_sha256": checked.envelope_sha256,
        }
        if snapshot.review_profile is not None:
            values["review_profile"] = snapshot.review_profile
        if snapshot.task_decision_ref is not None:
            values["task_decision_ref"] = snapshot.task_decision_ref
        digest = _sha256_json(_normalized_payload(values))
        return cls(requirements_id=f"structure-review-requirements.{digest}", **values)

    @field_validator("authority_snapshot_sha256")
    @classmethod
    def validate_snapshot_digest(cls, value: str) -> str:
        return _validate_digest(value, "authority snapshot hash")

    @model_validator(mode="after")
    def validate_requirements(self) -> ResolvedStructureReviewRequirements:
        _require_unique(self.required_backend_ids, "required backend")
        _require_unique(self.required_view_ids, "required view")
        _require_unique(self.required_reviewer_roster, "required reviewer")
        expected = _sha256_json(
            _normalized_payload(self.model_dump(mode="python", exclude={"requirements_id"}))
        )
        if self.requirements_id != f"structure-review-requirements.{expected}":
            raise ValueError("resolved requirements ID mismatch")
        return self

    def content_sha256(self) -> str:
        return canonical_model_sha256(self)


class StructureReviewAuthorityResolutionReceipt(_StrictModel):
    receipt_id: str
    content_sha256: str
    request: StructureReviewRequest
    request_sha256: str
    authority_snapshot_evidence: ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot]
    authority_snapshot_evidence_ref: DomainRef
    authority_snapshot_evidence_sha256: str
    resolved_requirements: ResolvedStructureReviewRequirements
    resolved_requirements_sha256: str
    resolver_profile_ref: DomainRef
    resolver_issuer_id: str = Field(min_length=1)
    resolver_issuer_authority_ref: DomainRef
    caller_claims: tuple[tuple[str, str], ...]
    blockers: tuple[str, ...]
    issued_at: datetime

    @classmethod
    def resolve(
        cls,
        *,
        request: StructureReviewRequest,
        authority_snapshot_evidence: ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot],
        issued_at: datetime,
    ) -> StructureReviewAuthorityResolutionReceipt:
        checked_request = StructureReviewRequest.model_validate(request.model_dump(mode="python"))
        evidence = _checked_envelope(
            authority_snapshot_evidence,
            "structure_review_authority_snapshot",
            StructureReviewAuthoritySnapshot,
        )
        requirements = ResolvedStructureReviewRequirements.from_snapshot_evidence(evidence)
        values: dict[str, Any] = {
            "request": checked_request,
            "request_sha256": canonical_model_sha256(checked_request),
            "authority_snapshot_evidence": evidence,
            "authority_snapshot_evidence_ref": evidence.envelope_ref,
            "authority_snapshot_evidence_sha256": evidence.envelope_sha256,
            "resolved_requirements": requirements,
            "resolved_requirements_sha256": requirements.content_sha256(),
            "resolver_profile_ref": evidence.resolver_profile_ref,
            "resolver_issuer_id": evidence.issuer_id,
            "resolver_issuer_authority_ref": evidence.issuer_authority_ref,
            "caller_claims": checked_request.caller_claims,
            "blockers": _claim_blockers(
                checked_request.caller_claims,
                checked_request.expected_hashes,
                requirements,
            ),
            "issued_at": issued_at,
        }
        digest = _sha256_json(_normalized_payload(values))
        return cls(
            receipt_id=f"structure-review-authority.{digest}",
            content_sha256=digest,
            **values,
        )

    @model_validator(mode="after")
    def validate_receipt(self) -> StructureReviewAuthorityResolutionReceipt:
        request = StructureReviewRequest.model_validate(self.request.model_dump(mode="python"))
        evidence = _checked_envelope(
            self.authority_snapshot_evidence,
            "structure_review_authority_snapshot",
            StructureReviewAuthoritySnapshot,
        )
        requirements = ResolvedStructureReviewRequirements.from_snapshot_evidence(evidence)
        if self.request_sha256 != canonical_model_sha256(request):
            raise ValueError("snapshot-derived request hash mismatch")
        if self.authority_snapshot_evidence_ref != evidence.envelope_ref:
            raise ValueError("snapshot-derived authority evidence ref mismatch")
        if self.authority_snapshot_evidence_sha256 != evidence.envelope_sha256:
            raise ValueError("snapshot-derived authority evidence hash mismatch")
        if self.resolved_requirements != requirements:
            raise ValueError("snapshot-derived requirements mismatch")
        requirements = ResolvedStructureReviewRequirements.model_validate(
            self.resolved_requirements.model_dump(mode="python")
        )
        if self.resolved_requirements_sha256 != requirements.content_sha256():
            raise ValueError("resolved requirements content hash mismatch")
        expected_claim_blockers = _claim_blockers(
            request.caller_claims, request.expected_hashes, requirements
        )
        if self.caller_claims != request.caller_claims:
            raise ValueError("snapshot-derived caller claims mismatch")
        if tuple(sorted(self.blockers)) != expected_claim_blockers:
            raise ValueError("snapshot-derived caller claim blockers mismatch")
        expected = _sha256_json(
            _normalized_payload(
                self.model_dump(mode="python", exclude={"receipt_id", "content_sha256"})
            )
        )
        if self.content_sha256 != expected:
            raise ValueError("authority receipt content hash mismatch")
        if self.receipt_id != f"structure-review-authority.{expected}":
            raise ValueError("authority receipt ID mismatch")
        return self


class ResolvedStructureReviewImage(_StrictModel):
    image_id: str = Field(min_length=1, pattern=r"^\d+$")
    role: StructureReviewImageRole
    source_ref: DomainRef
    raw_source_binding: ArtifactDigestBinding
    semantic: StructureSemantic
    semantic_sha256: str

    @field_validator("semantic_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validate_digest(value, "resolved structure image semantic hash")

    @model_validator(mode="after")
    def validate_semantic(self) -> ResolvedStructureReviewImage:
        if self.semantic_sha256 != canonical_structure_semantic_sha256(self.semantic):
            raise ValueError("resolved structure image semantic hash mismatch")
        return self


def canonical_structure_image_sequence_sha256(
    images: tuple[ResolvedStructureReviewImage, ...],
) -> str:
    checked = tuple(
        ResolvedStructureReviewImage.model_validate(image.model_dump(mode="python"))
        for image in images
    )
    _validate_structure_image_identity(
        tuple(item.image_id for item in checked),
        tuple(item.role for item in checked),
    )
    return _sha256_json(
        {
            "images": tuple(
                {
                    "image_id": image.image_id,
                    "role": image.role,
                    "raw_input_sha256": image.raw_source_binding.sha256,
                    "semantic_sha256": image.semantic_sha256,
                }
                for image in checked
            )
        }
    )


class ResolvedStructureReviewRequest(_StrictModel):
    request_id: str = Field(min_length=1)
    request_sha256: str
    invocation_kind: StructureReviewInvocationKind
    engine_family: EngineFamily
    review_subject_ref: DomainRef
    review_subject_sha256: str
    input_candidate_ref: DomainRef | None = None
    input_candidate_sha256: str | None = None
    raw_source_bindings: tuple[ArtifactDigestBinding, ...] = Field(min_length=1)
    image_sequence: tuple[ResolvedStructureReviewImage, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    subject_manifest_sha256: str
    semantic: StructureSemantic
    canonical_semantic_sha256: str
    authority_snapshot_evidence: ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot]
    authority_resolution_evidence: ResolvedEvidenceEnvelope[
        StructureReviewAuthorityResolutionReceipt
    ]
    runtime_fingerprint_sha256: str
    materialization_manifest_sha256: str | None = None

    @property
    def resolved_requirements(self) -> ResolvedStructureReviewRequirements:
        return self.authority_resolution_evidence.content.resolved_requirements

    @field_validator(
        "request_sha256",
        "review_subject_sha256",
        "subject_manifest_sha256",
        "canonical_semantic_sha256",
        "runtime_fingerprint_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validate_digest(value, "resolved request hash")

    @field_validator("input_candidate_sha256")
    @classmethod
    def validate_optional_digest(cls, value: str | None) -> str | None:
        return _validate_digest(value, "input candidate hash") if value is not None else value

    @model_validator(mode="after")
    def validate_bindings(self) -> ResolvedStructureReviewRequest:
        snapshot_evidence = _checked_envelope(
            self.authority_snapshot_evidence,
            "structure_review_authority_snapshot",
            StructureReviewAuthoritySnapshot,
        )
        authority_evidence = _checked_envelope(
            self.authority_resolution_evidence,
            "structure_review_authority_resolution_receipt",
            StructureReviewAuthorityResolutionReceipt,
        )
        authority = authority_evidence.content
        if authority.authority_snapshot_evidence_ref != snapshot_evidence.envelope_ref:
            raise ValueError("authority snapshot ref binding mismatch")
        if authority.authority_snapshot_evidence_sha256 != snapshot_evidence.envelope_sha256:
            raise ValueError("authority snapshot hash binding mismatch")
        if authority.request_sha256 != self.request_sha256:
            raise ValueError("authority request hash binding mismatch")
        authority_request = authority.request
        request_bindings = (
            ("id", self.request_id, authority_request.request_id),
            ("engine family", self.engine_family, authority_request.engine_family),
            ("invocation kind", self.invocation_kind, authority_request.invocation_kind),
        )
        for label, actual, expected in request_bindings:
            if actual != expected:
                raise ValueError(f"authority request {label} binding mismatch")
        if (
            authority_request.review_subject_ref is not None
            and self.review_subject_ref != authority_request.review_subject_ref
        ):
            raise ValueError("authority request review subject binding mismatch")
        if (
            authority_request.input_candidate_ref is not None
            and self.input_candidate_ref != authority_request.input_candidate_ref
        ):
            raise ValueError("authority request input candidate binding mismatch")
        if authority.blockers:
            raise ValueError("resolved request cannot consume blocked authority")
        if self.image_sequence:
            _validate_structure_image_identity(
                tuple(item.image_id for item in self.image_sequence),
                tuple(item.role for item in self.image_sequence),
            )
            if not authority_request.image_sources:
                raise ValueError(
                    "resolved structure image sequence lacks authority request sources"
                )
            if len(authority_request.image_sources) != len(self.image_sequence):
                raise ValueError("resolved structure image sequence length mismatch")
            for requested, resolved in zip(
                authority_request.image_sources,
                self.image_sequence,
                strict=True,
            ):
                if requested.image_id != resolved.image_id or requested.role != resolved.role:
                    raise ValueError("resolved structure image authority identity mismatch")
                if (
                    requested.expected_sha256 is not None
                    and requested.expected_sha256 != resolved.raw_source_binding.sha256
                ):
                    raise ValueError("resolved structure image authority hash mismatch")
                if (
                    requested.raw_source_ref is not None
                    and requested.raw_source_ref != resolved.source_ref
                ):
                    raise ValueError("resolved structure image authority ref mismatch")
            expected_bindings = tuple(image.raw_source_binding for image in self.image_sequence)
            if self.raw_source_bindings != expected_bindings:
                raise ValueError("resolved structure image raw bindings mismatch")
            if self.semantic != self.image_sequence[0].semantic:
                raise ValueError("resolved structure sequence representative semantic mismatch")
            if self.review_subject_sha256 != canonical_structure_image_source_manifest_sha256(
                tuple(
                    StructureReviewImageSource(
                        image_id=image.image_id,
                        role=image.role,
                        raw_source_locator=image.raw_source_binding.logical_path,
                        raw_source_ref=image.source_ref,
                        expected_sha256=image.raw_source_binding.sha256,
                    )
                    for image in self.image_sequence
                )
            ):
                raise ValueError("resolved structure image source manifest hash mismatch")
            if self.canonical_semantic_sha256 != canonical_structure_image_sequence_sha256(
                self.image_sequence
            ):
                raise ValueError("canonical structure image sequence hash mismatch")
        elif self.canonical_semantic_sha256 != canonical_structure_semantic_sha256(self.semantic):
            raise ValueError("canonical semantic hash mismatch")
        if self.invocation_kind == StructureReviewInvocationKind.PRE_SUBMIT and (
            self.input_candidate_ref is None or self.input_candidate_sha256 is None
        ):
            raise ValueError("pre-submit review requires an input candidate binding")
        return self


class StructureReviewPathEvidenceBinding(_StrictModel):
    evidence_envelope_ref: DomainRef
    evidence_envelope_sha256: str
    object_ref: DomainRef
    object_type: str = Field(min_length=1)
    schema_id: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    content_sha256: str
    image_ids: tuple[str, ...] = Field(min_length=3)
    sequence_semantic_sha256: str
    fresh_until: datetime

    @classmethod
    def from_resolved_evidence(
        cls,
        evidence: ResolvedEvidenceEnvelope[BaseModel],
        *,
        image_ids: tuple[str, ...],
        sequence_semantic_sha256: str,
    ) -> StructureReviewPathEvidenceBinding:
        return cls(
            evidence_envelope_ref=evidence.envelope_ref,
            evidence_envelope_sha256=evidence.envelope_sha256,
            object_ref=evidence.object_ref,
            object_type=evidence.object_type,
            schema_id=evidence.schema_id,
            schema_version=evidence.schema_version,
            content_sha256=evidence.content_sha256,
            image_ids=image_ids,
            sequence_semantic_sha256=sequence_semantic_sha256,
            fresh_until=evidence.fresh_until,
        )

    @field_validator(
        "evidence_envelope_sha256",
        "content_sha256",
        "sequence_semantic_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validate_digest(value, "structure review path evidence hash")

    @model_validator(mode="after")
    def validate_binding(self) -> StructureReviewPathEvidenceBinding:
        expected_envelope_ref = DomainRef(
            ref_id=f"resolved-evidence.{self.evidence_envelope_sha256}",
            ref_type="resolved_evidence",
        )
        if self.evidence_envelope_ref != expected_envelope_ref:
            raise ValueError("path evidence envelope ref/hash mismatch")
        if self.object_ref.ref_type != self.object_type:
            raise ValueError("path evidence object type mismatch")
        if len(set(self.image_ids)) != len(self.image_ids):
            raise ValueError("path evidence image IDs must be unique")
        _utc(self.fresh_until)
        return self


class RenderedViewArtifact(_StrictModel):
    view_id: str = Field(min_length=1)
    artifact_ref: DomainRef
    artifact_sha256: str
    canonical_png_sha256: str
    pixel_sha256: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    color_mode: str = Field(min_length=1)
    non_background_fraction: float = Field(gt=0.0, le=1.0)

    @field_validator("artifact_sha256", "canonical_png_sha256", "pixel_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validate_digest(value, "rendered view hash")


class RenderBackendReceipt(_StrictModel):
    receipt_id: str
    content_sha256: str
    backend_id: str = Field(min_length=1)
    backend_version: str = Field(min_length=1)
    parser_path_id: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    renderer_id: str = Field(min_length=1)
    renderer_version: str = Field(min_length=1)
    raw_input_sha256: str
    source_manifest_sha256: str
    semantic_sha256: str
    render_profile_ref: DomainRef
    render_config_sha256: str
    camera_manifest_sha256: str
    scene_manifest_sha256: str
    required_view_ids: tuple[str, ...] = Field(min_length=1)
    produced_views: tuple[RenderedViewArtifact, ...] = Field(min_length=1)
    render_package_sha256: str
    started_at: datetime
    completed_at: datetime
    exit_status: str = Field(min_length=1)
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    image_id: str | None = Field(
        default=None,
        min_length=1,
        pattern=r"^\d+$",
        exclude_if=lambda value: value is None,
    )
    image_role: StructureReviewImageRole | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    covered_image_ids: tuple[str, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )

    @classmethod
    def issue(cls, **values: Any) -> RenderBackendReceipt:
        values.setdefault("warnings", ())
        values.setdefault("limitations", ())
        package_hash = _sha256_json(_normalized_payload(values))
        receipt_values = {**values, "render_package_sha256": package_hash}
        digest = _sha256_json(_normalized_payload(receipt_values))
        return cls(
            **receipt_values,
            receipt_id=f"render-backend.{digest}",
            content_sha256=digest,
        )

    @field_validator(
        "content_sha256",
        "raw_input_sha256",
        "source_manifest_sha256",
        "semantic_sha256",
        "render_config_sha256",
        "camera_manifest_sha256",
        "scene_manifest_sha256",
        "render_package_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validate_digest(value, "render backend hash")

    @model_validator(mode="after")
    def validate_receipt(self) -> RenderBackendReceipt:
        if _utc(self.completed_at) < _utc(self.started_at):
            raise ValueError("render completion cannot precede start")
        _require_unique(self.required_view_ids, "backend required view")
        produced_ids = tuple(view.view_id for view in self.produced_views)
        _require_unique(produced_ids, "produced render view")
        if set(produced_ids) != set(self.required_view_ids):
            raise ValueError("produced render views must exactly match required views")
        if (self.image_id is None) != (self.image_role is None):
            raise ValueError("render image ID and role must be provided together")
        if self.image_id is not None and self.covered_image_ids:
            raise ValueError("per-image render receipt cannot claim path coverage")
        _require_unique(self.covered_image_ids, "covered render image")
        values = self.model_dump(
            mode="python",
            exclude={"receipt_id", "content_sha256", "render_package_sha256"},
        )
        package_hash = _sha256_json(_normalized_payload(values))
        if self.render_package_sha256 != package_hash:
            raise ValueError("render package hash mismatch")
        receipt_values = {**values, "render_package_sha256": self.render_package_sha256}
        digest = _sha256_json(_normalized_payload(receipt_values))
        if self.content_sha256 != digest:
            raise ValueError("render backend content hash mismatch")
        if self.receipt_id != f"render-backend.{digest}":
            raise ValueError("render backend receipt ID mismatch")
        return self


class StructureReviewFinding(_StrictModel):
    finding_id: str
    rule_id: str = Field(min_length=1)
    rule_version: str = Field(min_length=1)
    category: str = Field(min_length=1)
    severity: Severity
    status_at_issue: Literal["open"] = "open"
    message: str = Field(min_length=1)
    evidence_refs: tuple[str, ...]
    affected_atom_ids: tuple[int, ...] = ()
    affected_image_ids: tuple[str, ...] = ()
    view_ids: tuple[str, ...] = ()
    metrics: tuple[tuple[str, str], ...] = ()
    reviewer_role: str | None = None

    @classmethod
    def issue(cls, **values: Any) -> StructureReviewFinding:
        # The finding ID is derived; serialized caller input cannot choose it.
        values.pop("finding_id", None)
        values.setdefault("status_at_issue", "open")
        values.setdefault("affected_atom_ids", ())
        values.setdefault("affected_image_ids", ())
        values.setdefault("view_ids", ())
        values.setdefault("metrics", ())
        values.setdefault("reviewer_role", None)
        digest = _finding_digest(values)
        return cls(**values, finding_id=f"structure-finding.{digest}")

    @model_validator(mode="after")
    def validate_finding(self) -> StructureReviewFinding:
        expected = _finding_digest(self.model_dump(mode="python", exclude={"finding_id"}))
        if self.finding_id != f"structure-finding.{expected}":
            raise ValueError("finding ID mismatch")
        return self


class ReviewerAttestation(_StrictModel):
    attestation_id: str
    content_sha256: str
    reviewer_role: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    orchestration_run_ref: str = Field(min_length=1)
    agent_profile_ref: DomainRef
    model_id: str = Field(min_length=1)
    provider_id: str = Field(min_length=1)
    output_schema_version: str = Field(min_length=1)
    context_policy_ref: str = Field(min_length=1)
    prompt_protocol_sha256: str
    review_packet_sha256: str
    input_scope_sha256: str
    finding_ids: tuple[str, ...]
    outcome: Literal["pass", "pass_with_warnings", "fail", "block"]
    issued_at: datetime
    valid_until: datetime | None = None
    limitations: tuple[str, ...] = ()

    @classmethod
    def issue(cls, **values: Any) -> ReviewerAttestation:
        values.setdefault("valid_until", None)
        values.setdefault("limitations", ())
        digest = _sha256_json(_normalized_payload(values))
        return cls(
            **values,
            attestation_id=f"reviewer-attestation.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_attestation(self) -> ReviewerAttestation:
        expected = _sha256_json(
            _normalized_payload(
                self.model_dump(mode="python", exclude={"attestation_id", "content_sha256"})
            )
        )
        if self.content_sha256 != expected:
            raise ValueError("reviewer attestation content hash mismatch")
        if self.attestation_id != f"reviewer-attestation.{expected}":
            raise ValueError("reviewer attestation ID mismatch")
        return self


class AgentReviewReceipt(_StrictModel):
    reviewer_role: str = Field(min_length=1)
    review_packet_sha256: str
    findings: tuple[StructureReviewFinding, ...]
    outcome: Literal["pass", "pass_with_warnings", "fail", "block"]
    attestation: ReviewerAttestation

    @model_validator(mode="after")
    def validate_attestation_binding(self) -> AgentReviewReceipt:
        attestation = ReviewerAttestation.model_validate(self.attestation.model_dump(mode="python"))
        if attestation.reviewer_role != self.reviewer_role:
            raise ValueError("agent review role does not match attestation")
        if attestation.review_packet_sha256 != self.review_packet_sha256:
            raise ValueError("agent review packet does not match attestation")
        if tuple(sorted(attestation.finding_ids)) != tuple(
            sorted(finding.finding_id for finding in self.findings)
        ):
            raise ValueError("agent review findings do not match attestation")
        if attestation.outcome != self.outcome:
            raise ValueError("agent review outcome does not match attestation")
        return self


class ReviewerAuthoritySnapshot(_StrictModel):
    issuer_authority_ref: DomainRef
    orchestration_run_ref: str = Field(min_length=1)
    reviewer_role: str = Field(min_length=1)
    agent_profile_ref: DomainRef
    model_id: str = Field(min_length=1)
    provider_id: str = Field(min_length=1)
    output_schema_version: str = Field(min_length=1)
    trusted: bool
    revoked: bool
    valid_from: datetime
    valid_until: datetime

    @model_validator(mode="after")
    def validate_window(self) -> ReviewerAuthoritySnapshot:
        if _utc(self.valid_until) < _utc(self.valid_from):
            raise ValueError("reviewer authority freshness window is invalid")
        return self


class ReviewerAuthorityResolutionReceipt(_StrictModel):
    receipt_id: str
    content_sha256: str
    attestation_evidence: ResolvedEvidenceEnvelope[ReviewerAttestation]
    attestation_evidence_ref: DomainRef
    attestation_evidence_sha256: str
    authority_snapshot_evidence_ref: DomainRef
    authority_snapshot_evidence_sha256: str
    attestation_sha256: str
    authority_snapshot_evidence: ResolvedEvidenceEnvelope[ReviewerAuthoritySnapshot]
    issuer_authority_ref: DomainRef
    orchestration_run_ref: str
    reviewer_role: str
    agent_profile_ref: DomainRef
    model_id: str
    provider_id: str
    output_schema_version: str
    resolver_profile_ref: DomainRef
    resolver_issuer_id: str
    resolver_issuer_authority_ref: DomainRef
    decision: Literal["trusted", "untrusted", "revoked", "stale"]
    blockers: tuple[str, ...]
    issued_at: datetime

    @classmethod
    def resolve(
        cls,
        *,
        attestation_evidence: ResolvedEvidenceEnvelope[ReviewerAttestation],
        authority_snapshot_evidence: ResolvedEvidenceEnvelope[ReviewerAuthoritySnapshot],
        issued_at: datetime,
    ) -> ReviewerAuthorityResolutionReceipt:
        attestation_env = _checked_envelope(
            attestation_evidence, "reviewer_attestation", ReviewerAttestation
        )
        snapshot_env = _checked_envelope(
            authority_snapshot_evidence,
            "reviewer_authority_snapshot",
            ReviewerAuthoritySnapshot,
        )
        values = _reviewer_authority_values(attestation_env, snapshot_env, issued_at)
        digest = _sha256_json(_normalized_payload(values))
        return cls(
            receipt_id=f"reviewer-authority.{digest}",
            content_sha256=digest,
            **values,
        )

    @model_validator(mode="after")
    def validate_receipt(self) -> ReviewerAuthorityResolutionReceipt:
        attestation_env = _checked_envelope(
            self.attestation_evidence, "reviewer_attestation", ReviewerAttestation
        )
        snapshot_env = _checked_envelope(
            self.authority_snapshot_evidence,
            "reviewer_authority_snapshot",
            ReviewerAuthoritySnapshot,
        )
        expected_values = _reviewer_authority_values(attestation_env, snapshot_env, self.issued_at)
        actual_values = self.model_dump(mode="python", exclude={"receipt_id", "content_sha256"})
        if _normalized_payload(actual_values) != _normalized_payload(expected_values):
            raise ValueError("snapshot-derived reviewer authority mismatch")
        expected = _sha256_json(
            _normalized_payload(
                self.model_dump(mode="python", exclude={"receipt_id", "content_sha256"})
            )
        )
        if self.content_sha256 != expected:
            raise ValueError("reviewer authority content hash mismatch")
        if self.receipt_id != f"reviewer-authority.{expected}":
            raise ValueError("reviewer authority receipt ID mismatch")
        return self


class StructureReviewReductionRequest(_StrictModel):
    resolved_request: ResolvedStructureReviewRequest
    render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...]
    image_render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = (
        Field(default=(), exclude_if=lambda value: not value)
    )
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    deterministic_findings: tuple[StructureReviewFinding, ...] = ()
    agent_review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...]
    reviewer_authority_evidence: tuple[
        ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...
    ]
    issued_at: datetime
    valid_until: datetime | None = None


class StructureReviewReceipt(_StrictModel):
    contract_version: str = STRUCTURE_REVIEW_CONTRACT_VERSION
    receipt_id: str
    content_sha256: str
    resolved_request: ResolvedStructureReviewRequest
    render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...]
    image_render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = (
        Field(default=(), exclude_if=lambda value: not value)
    )
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    findings: tuple[StructureReviewFinding, ...]
    agent_review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...]
    reviewer_authority_evidence: tuple[
        ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...
    ]
    outcome: StructureReviewOutcome
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    issued_at: datetime
    valid_until: datetime | None = None
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    side_effect_level: SideEffectLevel = SideEffectLevel.P0
    execution_authorized: bool = False
    materialization_permitted: bool = False
    runner_dispatch_permitted: bool = False
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False

    @model_validator(mode="after")
    def validate_receipt(self) -> StructureReviewReceipt:
        if self.contract_version != STRUCTURE_REVIEW_CONTRACT_VERSION:
            raise ValueError("structure review contract version mismatch")
        if self.qualification_ceiling != ClaimEligibility.ENGINEERING_VALIDATION:
            raise ValueError("structure review qualification ceiling exceeded")
        if self.side_effect_level != SideEffectLevel.P0:
            raise ValueError("structure review receipt must remain P0")
        if any(
            (
                self.execution_authorized,
                self.materialization_permitted,
                self.runner_dispatch_permitted,
                self.scientific_success,
                self.claim_release_performed,
                self.capability_promotion_performed,
            )
        ):
            raise ValueError("structure review receipt cannot authorize downstream effects")
        derived = _derive_result(
            self.resolved_request,
            self.render_backend_evidence,
            self.image_render_backend_evidence,
            self.path_evidence_bindings,
            self.findings,
            self.agent_review_evidence,
            self.reviewer_authority_evidence,
        )
        if derived != (self.outcome, self.blockers, self.warnings):
            raise ValueError("structure review reducer semantics mismatch")
        earliest_expiry = _earliest_evidence_expiry(
            self.resolved_request,
            self.render_backend_evidence,
            self.image_render_backend_evidence,
            self.path_evidence_bindings,
            self.agent_review_evidence,
            self.reviewer_authority_evidence,
        )
        if self.valid_until is None or _utc(self.valid_until) > earliest_expiry:
            raise ValueError("structure review validity exceeds evidence expiry")
        if _utc(self.issued_at) > earliest_expiry or _utc(self.issued_at) > _utc(self.valid_until):
            raise ValueError("structure review validity window is invalid")
        expected = _receipt_sha256(self)
        if self.content_sha256 != expected:
            raise ValueError("structure review receipt content hash mismatch")
        if self.receipt_id != f"structure-review.{expected}":
            raise ValueError("structure review receipt ID mismatch")
        return self


def reduce_structure_review(request: StructureReviewReductionRequest) -> StructureReviewReceipt:
    checked = StructureReviewReductionRequest.model_validate(request.model_dump(mode="python"))
    backends = tuple(
        sorted(checked.render_backend_evidence, key=lambda item: item.content.backend_id)
    )
    image_backends = checked.image_render_backend_evidence
    path_evidence_bindings = tuple(
        sorted(
            checked.path_evidence_bindings,
            key=lambda item: (item.object_type, item.object_ref.ref_id),
        )
    )
    reviews = tuple(
        sorted(checked.agent_review_evidence, key=lambda item: item.content.reviewer_role)
    )
    authorities = tuple(
        sorted(
            checked.reviewer_authority_evidence,
            key=lambda item: item.content.attestation_sha256,
        )
    )
    findings, conflicts = _finding_union(
        (
            *checked.deterministic_findings,
            *(finding for review in reviews for finding in review.content.findings),
        )
    )
    outcome, blockers, warnings = _derive_result(
        checked.resolved_request,
        backends,
        image_backends,
        path_evidence_bindings,
        findings,
        reviews,
        authorities,
        conflicts=conflicts,
    )
    earliest_expiry = _earliest_evidence_expiry(
        checked.resolved_request,
        backends,
        image_backends,
        path_evidence_bindings,
        reviews,
        authorities,
    )
    if _utc(checked.issued_at) > earliest_expiry:
        raise ValueError("structure review evidence is expired at reduction time")
    valid_until = (
        earliest_expiry
        if checked.valid_until is None
        else min(_utc(checked.valid_until), earliest_expiry)
    )
    if valid_until < _utc(checked.issued_at):
        raise ValueError("structure review validity window is invalid")
    values: dict[str, Any] = {
        "resolved_request": checked.resolved_request,
        "render_backend_evidence": backends,
        "findings": findings,
        "agent_review_evidence": reviews,
        "reviewer_authority_evidence": authorities,
        "outcome": outcome,
        "blockers": blockers,
        "warnings": warnings,
        "issued_at": checked.issued_at,
        "valid_until": valid_until,
    }
    if image_backends:
        values["image_render_backend_evidence"] = image_backends
    if path_evidence_bindings:
        values["path_evidence_bindings"] = path_evidence_bindings
    digest = _sha256_json(_receipt_payload(values))
    return StructureReviewReceipt(
        receipt_id=f"structure-review.{digest}",
        content_sha256=digest,
        **values,
    )


def _derive_result(
    request: ResolvedStructureReviewRequest,
    backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...],
    image_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...],
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...],
    findings: tuple[StructureReviewFinding, ...],
    review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...],
    authority_evidence: tuple[ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...],
    *,
    conflicts: tuple[str, ...] = (),
) -> tuple[StructureReviewOutcome, tuple[str, ...], tuple[str, ...]]:
    requirements = request.resolved_requirements
    blockers: list[str] = list(conflicts)
    blockers.extend(
        structure_review_render_blockers(
            request,
            backend_evidence,
            image_backend_evidence,
        )
    )
    blockers.extend(structure_review_path_evidence_blockers(request, path_evidence_bindings))
    reviews = [
        _checked_envelope(item, "agent_review_receipt", AgentReviewReceipt).content
        for item in review_evidence
    ]
    reviewer_roles = tuple(item.reviewer_role for item in reviews)
    blockers.extend(
        _exact_set_blockers(reviewer_roles, requirements.required_reviewer_roster, "reviewer")
    )
    authorities = [
        _checked_envelope(
            item,
            "reviewer_authority_resolution_receipt",
            ReviewerAuthorityResolutionReceipt,
        ).content
        for item in authority_evidence
    ]
    authority_roles = tuple(item.reviewer_role for item in authorities)
    blockers.extend(
        _exact_set_blockers(
            authority_roles,
            requirements.required_reviewer_roster,
            "reviewer_authority",
        )
    )
    authority_by_attestation = {item.attestation_sha256: item for item in authorities}
    agent_profile_by_role = dict(requirements.agent_profile_by_role)
    for review in reviews:
        authority = authority_by_attestation.get(review.attestation.content_sha256)
        if authority is None:
            blockers.append(f"missing_reviewer_authority:{review.reviewer_role}")
        elif (
            authority.decision != "trusted"
            or authority.reviewer_role != review.reviewer_role
            or authority.agent_profile_ref != agent_profile_by_role.get(review.reviewer_role)
        ):
            blockers.append(f"untrusted_reviewer_authority:{review.reviewer_role}")
        if review.outcome in {"fail", "block"}:
            blockers.append(f"agent_outcome:{review.outcome}:{review.reviewer_role}")
    material = tuple(
        f"material_finding:{item.finding_id}"
        for item in findings
        if item.severity in {Severity.HIGH, Severity.CRITICAL}
    )
    warnings = tuple(
        sorted(
            f"open_finding:{item.finding_id}"
            for item in findings
            if item.severity in {Severity.INFO, Severity.LOW, Severity.MEDIUM}
        )
    )
    blockers = sorted(set(blockers))
    if material or any(item.startswith("conflicting_finding_id:") for item in blockers):
        return StructureReviewOutcome.FAIL, tuple(sorted((*material, *blockers))), warnings
    if any(item.startswith("agent_outcome:") for item in blockers):
        return StructureReviewOutcome.FAIL, tuple(blockers), warnings
    if blockers:
        return StructureReviewOutcome.HANDOFF_INCOMPLETE, tuple(blockers), warnings
    if warnings:
        return StructureReviewOutcome.PASS_WITH_WARNINGS, (), warnings
    return StructureReviewOutcome.PASS, (), ()


def structure_review_render_blockers(
    request: ResolvedStructureReviewRequest,
    backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...],
    image_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = (),
) -> tuple[str, ...]:
    checked_request = ResolvedStructureReviewRequest.model_validate(
        request.model_dump(mode="python")
    )
    requirements = checked_request.resolved_requirements
    blockers: list[str] = []
    backends = [
        _checked_envelope(item, "render_backend_receipt", RenderBackendReceipt).content
        for item in backend_evidence
    ]
    backend_ids = tuple(item.backend_id for item in backends)
    blockers.extend(_exact_set_blockers(backend_ids, requirements.required_backend_ids, "backend"))
    raw_hashes = {item.sha256 for item in checked_request.raw_source_bindings}
    profile_by_backend = dict(requirements.render_profile_by_backend)
    for backend in backends:
        expected_raw_sha256 = (
            checked_request.review_subject_sha256 if checked_request.image_sequence else None
        )
        if (
            backend.raw_input_sha256 != expected_raw_sha256
            if expected_raw_sha256 is not None
            else backend.raw_input_sha256 not in raw_hashes
        ):
            blockers.append(f"backend_raw_input_mismatch:{backend.backend_id}")
        if backend.source_manifest_sha256 != checked_request.subject_manifest_sha256:
            blockers.append(f"backend_source_manifest_mismatch:{backend.backend_id}")
        if backend.semantic_sha256 != checked_request.canonical_semantic_sha256:
            blockers.append(f"backend_semantic_mismatch:{backend.backend_id}")
        if profile_by_backend.get(backend.backend_id) != backend.render_profile_ref:
            blockers.append(f"backend_render_profile_mismatch:{backend.backend_id}")
        if tuple(backend.required_view_ids) != tuple(requirements.required_view_ids):
            blockers.append(f"backend_required_view_profile_mismatch:{backend.backend_id}")
        produced_ids = tuple(view.view_id for view in backend.produced_views)
        blockers.extend(
            f"missing_required_view:{backend.backend_id}:{view_id}"
            for view_id in requirements.required_view_ids
            if view_id not in produced_ids
        )
        if backend.exit_status != "completed":
            blockers.append(f"backend_not_completed:{backend.backend_id}")
    expected_image_ids = tuple(item.image_id for item in checked_request.image_sequence)
    if not expected_image_ids:
        if image_backend_evidence:
            blockers.append("unexpected_image_render_evidence")
        blockers.extend(
            f"unexpected_backend_image_coverage:{backend.backend_id}"
            for backend in backends
            if backend.covered_image_ids or backend.image_id is not None
        )
        return tuple(sorted(set(blockers)))

    for backend in backends:
        if backend.image_id is not None:
            blockers.append(f"aggregate_backend_has_image_identity:{backend.backend_id}")
        if backend.covered_image_ids != expected_image_ids:
            blockers.append(f"backend_image_coverage_mismatch:{backend.backend_id}")

    image_receipts = [
        _checked_envelope(item, "render_backend_receipt", RenderBackendReceipt).content
        for item in image_backend_evidence
    ]
    image_by_id = {item.image_id: item for item in checked_request.image_sequence}
    for backend_id in requirements.required_backend_ids:
        backend_images = [item for item in image_receipts if item.backend_id == backend_id]
        actual_ids = tuple(item.image_id or "<missing>" for item in backend_images)
        blockers.extend(
            f"duplicate_image_render:{backend_id}:{image_id}"
            for image_id in set(actual_ids)
            if image_id != "<missing>" and actual_ids.count(image_id) > 1
        )
        blockers.extend(
            f"missing_image_render:{backend_id}:{image_id}"
            for image_id in expected_image_ids
            if image_id not in actual_ids
        )
        blockers.extend(
            f"unexpected_image_render:{backend_id}:{image_id}"
            for image_id in actual_ids
            if image_id not in set(expected_image_ids)
        )
        if actual_ids != expected_image_ids:
            blockers.append(f"image_render_order_mismatch:{backend_id}")

    blockers.extend(
        f"unexpected_image_render_backend:{item.backend_id}"
        for item in image_receipts
        if item.backend_id not in set(requirements.required_backend_ids)
    )
    for receipt in image_receipts:
        if receipt.image_id is None or receipt.image_role is None:
            blockers.append(f"image_render_identity_missing:{receipt.backend_id}")
            continue
        image = image_by_id.get(receipt.image_id)
        if image is None:
            continue
        label = f"{receipt.backend_id}:{receipt.image_id}"
        if receipt.image_role != image.role:
            blockers.append(f"image_render_role_mismatch:{label}")
        if receipt.raw_input_sha256 != image.raw_source_binding.sha256:
            blockers.append(f"image_render_raw_input_mismatch:{label}")
        if receipt.semantic_sha256 != image.semantic_sha256:
            blockers.append(f"image_render_semantic_mismatch:{label}")
        if profile_by_backend.get(receipt.backend_id) != receipt.render_profile_ref:
            blockers.append(f"image_render_profile_mismatch:{label}")
        if tuple(receipt.required_view_ids) != tuple(requirements.required_view_ids):
            blockers.append(f"image_render_required_view_mismatch:{label}")
        if receipt.exit_status != "completed":
            blockers.append(f"image_render_not_completed:{label}")
        if receipt.covered_image_ids:
            blockers.append(f"image_render_claims_path_coverage:{label}")
    return tuple(sorted(set(blockers)))


def structure_review_path_evidence_blockers(
    request: ResolvedStructureReviewRequest,
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = (),
) -> tuple[str, ...]:
    checked_request = ResolvedStructureReviewRequest.model_validate(
        request.model_dump(mode="python")
    )
    bindings = tuple(
        StructureReviewPathEvidenceBinding.model_validate(item.model_dump(mode="python"))
        for item in path_evidence_bindings
    )
    expected_image_ids = tuple(image.image_id for image in checked_request.image_sequence)
    if not expected_image_ids:
        return ("unexpected_path_evidence",) if bindings else ()
    if not bindings:
        return ("missing_path_evidence",)

    blockers: list[str] = []
    object_types = tuple(binding.object_type for binding in bindings)
    blockers.extend(
        f"duplicate_path_evidence:{object_type}"
        for object_type in set(object_types)
        if object_types.count(object_type) > 1
    )
    for binding in bindings:
        if binding.image_ids != expected_image_ids:
            blockers.append(f"path_evidence_image_order_mismatch:{binding.object_type}")
        if binding.sequence_semantic_sha256 != checked_request.canonical_semantic_sha256:
            blockers.append(f"path_evidence_semantic_mismatch:{binding.object_type}")
    return tuple(sorted(set(blockers)))


def _finding_union(
    findings: tuple[StructureReviewFinding, ...],
) -> tuple[tuple[StructureReviewFinding, ...], tuple[str, ...]]:
    selected: dict[str, StructureReviewFinding] = {}
    conflicts: set[str] = set()
    for raw in findings:
        finding = StructureReviewFinding.model_validate(raw.model_dump(mode="python"))
        current = selected.get(finding.finding_id)
        if current is not None and current != finding:
            conflicts.add(f"conflicting_finding_id:{finding.finding_id}")
        else:
            selected[finding.finding_id] = finding
    return tuple(selected[key] for key in sorted(selected)), tuple(sorted(conflicts))


def _reviewer_authority_values(
    attestation_evidence: ResolvedEvidenceEnvelope[ReviewerAttestation],
    authority_snapshot_evidence: ResolvedEvidenceEnvelope[ReviewerAuthoritySnapshot],
    issued_at: datetime,
) -> dict[str, Any]:
    attestation_env = _checked_envelope(
        attestation_evidence, "reviewer_attestation", ReviewerAttestation
    )
    snapshot_env = _checked_envelope(
        authority_snapshot_evidence,
        "reviewer_authority_snapshot",
        ReviewerAuthoritySnapshot,
    )
    attestation = attestation_env.content
    snapshot = snapshot_env.content
    matches = (
        snapshot.issuer_authority_ref == attestation.issuer_authority_ref
        and snapshot.orchestration_run_ref == attestation.orchestration_run_ref
        and snapshot.reviewer_role == attestation.reviewer_role
        and snapshot.agent_profile_ref == attestation.agent_profile_ref
        and snapshot.model_id == attestation.model_id
        and snapshot.provider_id == attestation.provider_id
        and snapshot.output_schema_version == attestation.output_schema_version
    )
    issue_time = _utc(issued_at)
    expiries = [attestation_env.fresh_until, attestation_env.storage_read_receipt.fresh_until]
    expiries.extend([snapshot_env.fresh_until, snapshot_env.storage_read_receipt.fresh_until])
    if attestation.valid_until is not None:
        expiries.append(attestation.valid_until)
    stale = (
        issue_time < _utc(attestation.issued_at)
        or issue_time < _utc(snapshot.valid_from)
        or issue_time > _utc(snapshot.valid_until)
        or issue_time > min(map(_utc, expiries))
    )
    if snapshot.revoked:
        decision = "revoked"
        blockers: tuple[str, ...] = ("reviewer_authority_revoked",)
    elif not snapshot.trusted or not matches:
        decision = "untrusted"
        blockers = ("reviewer_authority_untrusted",)
    elif stale:
        decision = "stale"
        blockers = ("reviewer_authority_stale",)
    else:
        decision = "trusted"
        blockers = ()
    return {
        "attestation_evidence": attestation_env,
        "attestation_evidence_ref": attestation_env.envelope_ref,
        "attestation_evidence_sha256": attestation_env.envelope_sha256,
        "authority_snapshot_evidence_ref": snapshot_env.envelope_ref,
        "authority_snapshot_evidence_sha256": snapshot_env.envelope_sha256,
        "attestation_sha256": attestation.content_sha256,
        "authority_snapshot_evidence": snapshot_env,
        "issuer_authority_ref": attestation.issuer_authority_ref,
        "orchestration_run_ref": attestation.orchestration_run_ref,
        "reviewer_role": attestation.reviewer_role,
        "agent_profile_ref": attestation.agent_profile_ref,
        "model_id": attestation.model_id,
        "provider_id": attestation.provider_id,
        "output_schema_version": attestation.output_schema_version,
        "resolver_profile_ref": snapshot_env.resolver_profile_ref,
        "resolver_issuer_id": snapshot_env.issuer_id,
        "resolver_issuer_authority_ref": snapshot_env.issuer_authority_ref,
        "decision": decision,
        "blockers": blockers,
        "issued_at": issued_at,
    }


def _envelope_expiry(envelope: ResolvedEvidenceEnvelope[Any]) -> datetime:
    return min(_utc(envelope.fresh_until), _utc(envelope.storage_read_receipt.fresh_until))


def _earliest_evidence_expiry(
    request: ResolvedStructureReviewRequest,
    backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...],
    image_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...],
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...],
    review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...],
    authority_evidence: tuple[ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...],
) -> datetime:
    expiries = [
        _envelope_expiry(request.authority_snapshot_evidence),
        _envelope_expiry(request.authority_resolution_evidence),
    ]
    authority_receipt = request.authority_resolution_evidence.content
    expiries.append(_envelope_expiry(authority_receipt.authority_snapshot_evidence))
    for envelope in backend_evidence:
        expiries.append(_envelope_expiry(envelope))
    for envelope in image_backend_evidence:
        expiries.append(_envelope_expiry(envelope))
    for binding in path_evidence_bindings:
        expiries.append(_utc(binding.fresh_until))
    for review_envelope in review_evidence:
        expiries.append(_envelope_expiry(review_envelope))
        if review_envelope.content.attestation.valid_until is not None:
            expiries.append(_utc(review_envelope.content.attestation.valid_until))
    for authority_envelope in authority_evidence:
        expiries.append(_envelope_expiry(authority_envelope))
        resolution = authority_envelope.content
        expiries.extend(
            [
                _envelope_expiry(resolution.attestation_evidence),
                _envelope_expiry(resolution.authority_snapshot_evidence),
                _utc(resolution.authority_snapshot_evidence.content.valid_until),
            ]
        )
        attestation = resolution.attestation_evidence.content
        if attestation.valid_until is not None:
            expiries.append(_utc(attestation.valid_until))
    return min(expiries)


def _claim_blockers(
    claims: tuple[tuple[str, str], ...],
    expected_hash_claims: tuple[tuple[str, str], ...],
    requirements: ResolvedStructureReviewRequirements,
) -> tuple[str, ...]:
    expected = {
        "task_family": requirements.task_family,
        "review_profile": requirements.review_profile or requirements.task_family,
        "task_intent": requirements.task_intent,
        "engine_rule_profile": requirements.engine_rule_profile_ref.ref_id,
        "review_policy": requirements.review_policy_ref.ref_id,
    }
    blockers = [
        f"caller claim mismatch:{name}"
        for name, value in claims
        if name in expected and value != expected[name]
    ]
    authoritative_hashes = dict(requirements.expected_hashes)
    blockers.extend(
        f"caller expected hash mismatch:{name}"
        for name, value in expected_hash_claims
        if authoritative_hashes.get(name) != value
    )
    return tuple(sorted(blockers))


def _exact_set_blockers(
    actual: tuple[str, ...], required: tuple[str, ...], label: str
) -> list[str]:
    blockers: list[str] = []
    seen: set[str] = set()
    for item in actual:
        if item in seen:
            blockers.append(f"duplicate_{label}:{item}")
        seen.add(item)
    blockers.extend(f"missing_required_{label}:{item}" for item in required if item not in seen)
    blockers.extend(f"unexpected_{label}:{item}" for item in seen if item not in set(required))
    return blockers


def _checked_envelope(
    envelope: ResolvedEvidenceEnvelope[Any],
    object_type: str,
    content_type: type[_ModelT],
) -> ResolvedEvidenceEnvelope[_ModelT]:
    checked = ResolvedEvidenceEnvelope[content_type].model_validate(  # type: ignore[valid-type]
        envelope.model_dump(mode="python")
    )
    if checked.object_type != object_type:
        raise ValueError(f"typed evidence object type mismatch: expected {object_type}")
    if not isinstance(checked.content, content_type):
        raise ValueError(f"typed evidence content mismatch: expected {content_type.__name__}")
    return checked


def _finding_digest(values: dict[str, object]) -> str:
    identity = {
        key: values.get(key)
        for key in (
            "rule_id",
            "rule_version",
            "category",
            "severity",
            "status_at_issue",
            "message",
            "evidence_refs",
            "affected_atom_ids",
            "affected_image_ids",
            "view_ids",
            "metrics",
            "reviewer_role",
        )
    }
    return _sha256_json(_normalized_payload(identity))


def _require_unique(values: tuple[str, ...], label: str) -> None:
    if len(set(values)) != len(values):
        raise ValueError(f"{label} values must be unique")


def _receipt_sha256(receipt: StructureReviewReceipt) -> str:
    return _sha256_json(receipt.model_dump(mode="python", exclude={"receipt_id", "content_sha256"}))


def _receipt_payload(values: dict[str, object]) -> object:
    return _normalized_payload(
        {
            "contract_version": STRUCTURE_REVIEW_CONTRACT_VERSION,
            **values,
            "qualification_ceiling": ClaimEligibility.ENGINEERING_VALIDATION,
            "side_effect_level": SideEffectLevel.P0,
            "execution_authorized": False,
            "materialization_permitted": False,
            "runner_dispatch_permitted": False,
            "scientific_success": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
        }
    )


def _normalized_payload(values: object) -> object:
    if isinstance(values, BaseModel):
        return _normalized_payload(values.model_dump(mode="python"))
    if isinstance(values, datetime):
        return _utc(values).isoformat().replace("+00:00", "Z")
    if isinstance(values, StrEnum):
        return values.value
    if isinstance(values, dict):
        return {str(key): _normalized_payload(value) for key, value in values.items()}
    if isinstance(values, (tuple, list)):
        return [_normalized_payload(value) for value in values]
    return values


def _sha256_json(payload: object) -> str:
    return sha256(
        json.dumps(
            _normalized_payload(payload),
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("structure review timestamps must be timezone aware")
    return value.astimezone(UTC)


__all__ = [
    "STRUCTURE_REVIEW_CONTRACT_VERSION",
    "AgentReviewReceipt",
    "RenderBackendReceipt",
    "RenderedViewArtifact",
    "ResolvedStructureReviewImage",
    "ResolvedStructureReviewRequest",
    "ResolvedStructureReviewRequirements",
    "ReviewerAttestation",
    "ReviewerAuthorityResolutionReceipt",
    "ReviewerAuthoritySnapshot",
    "StructureReviewAuthorityContext",
    "StructureReviewAuthorityResolutionReceipt",
    "StructureReviewAuthoritySnapshot",
    "StructureReviewConsumptionStatus",
    "StructureReviewFinding",
    "StructureReviewImageRole",
    "StructureReviewImageSource",
    "StructureReviewInvocationKind",
    "StructureReviewOutcome",
    "StructureReviewPathEvidenceBinding",
    "StructureReviewReceipt",
    "StructureReviewReductionRequest",
    "StructureReviewRequest",
    "StructureSemantic",
    "canonical_structure_image_sequence_sha256",
    "canonical_structure_image_source_manifest_sha256",
    "canonical_structure_semantic_sha256",
    "reduce_structure_review",
    "structure_review_path_evidence_blockers",
    "structure_review_render_blockers",
]
