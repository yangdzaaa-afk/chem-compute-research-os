from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, Severity
from chem_compute_core.evidence_resolution import (
    ArtifactDigestBinding,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
    ResolvedEvidenceEnvelope,
)
from chem_compute_core.structure_review import (
    AgentReviewReceipt,
    RenderBackendReceipt,
    ResolvedStructureReviewRequest,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthoritySnapshot,
    StructureReviewConsumptionStatus,
    StructureReviewOutcome,
    StructureReviewPathEvidenceBinding,
    StructureReviewReceipt,
    StructureReviewRequest,
    _checked_envelope,
    _utc,
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StructureReviewConsumptionContext(_StrictModel):
    review_subject_sha256: str
    input_candidate_sha256: str | None
    raw_source_bindings: tuple[ArtifactDigestBinding, ...]
    subject_manifest_sha256: str
    canonical_semantic_sha256: str
    runtime_fingerprint_sha256: str
    materialization_manifest_sha256: str | None
    authority_resolution_evidence: ResolvedEvidenceEnvelope[
        StructureReviewAuthorityResolutionReceipt
    ]
    render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...]
    agent_review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...]
    reviewer_authority_evidence: tuple[
        ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...
    ]
    checked_at: datetime
    allow_warnings: bool = True


class StructureReviewCurrentEvidence(_StrictModel):
    review_subject_ref: DomainRef
    review_subject_sha256: str
    input_candidate_ref: DomainRef | None
    input_candidate_sha256: str | None
    raw_source_bindings: tuple[ArtifactDigestBinding, ...]
    subject_manifest_sha256: str
    canonical_semantic_sha256: str
    runtime_fingerprint_sha256: str
    materialization_manifest_sha256: str | None
    authority_snapshot_evidence: ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot]
    authority_resolution_evidence: ResolvedEvidenceEnvelope[
        StructureReviewAuthorityResolutionReceipt
    ]
    render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...]
    image_render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = (
        Field(default=(), exclude_if=lambda value: not value)
    )
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    agent_review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...]
    reviewer_authority_evidence: tuple[
        ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...
    ]


class StructureReviewConsumptionRequest(_StrictModel):
    current_evidence_ref: DomainRef
    checked_at: datetime

    @field_validator("checked_at")
    @classmethod
    def validate_checked_at(cls, value: datetime) -> datetime:
        _utc(value)
        return value


class StructureReviewConsumptionResult(_StrictModel):
    status: StructureReviewConsumptionStatus
    gate: GateResult
    blockers: tuple[str, ...]
    receipt_ref: DomainRef


class StructureReviewRunResult(_StrictModel):
    review_receipt: StructureReviewReceipt
    review_receipt_ref: DomainRef
    execution_receipt_refs: tuple[DomainRef, ...] = ()
    artifact_refs: tuple[DomainRef, ...] = ()


@runtime_checkable
class StructureReviewRequirementResolver(Protocol):
    def resolve(
        self, request: StructureReviewRequest
    ) -> ResolvedEvidenceEnvelope[StructureReviewAuthorityResolutionReceipt]: ...


@runtime_checkable
class StructureReviewAuthorityResolver(Protocol):
    def resolve(
        self, attestation: ResolvedEvidenceEnvelope[ReviewerAttestation]
    ) -> ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt]: ...


@runtime_checkable
class StructureReviewOrchestratorPort(Protocol):
    def run(self, request: ResolvedStructureReviewRequest) -> StructureReviewRunResult: ...


@runtime_checkable
class AgentReviewerPort(Protocol):
    def review(self, packet: BaseModel, profile: DomainRef) -> AgentReviewReceipt: ...


@runtime_checkable
class StructureReviewCurrentEvidenceResolver(Protocol):
    def resolve(
        self, ref: DomainRef, expected_type: str, expected_version: str
    ) -> ResolvedEvidenceEnvelope[StructureReviewCurrentEvidence] | None: ...


def validate_structure_review_receipt(
    receipt: StructureReviewReceipt,
    request: StructureReviewConsumptionRequest,
    resolver: StructureReviewCurrentEvidenceResolver,
) -> StructureReviewConsumptionResult:
    return consume_structure_review_receipt(receipt, request, resolver)


def consume_structure_review_receipt(
    receipt: StructureReviewReceipt,
    request: StructureReviewConsumptionRequest,
    resolver: StructureReviewCurrentEvidenceResolver,
) -> StructureReviewConsumptionResult:
    try:
        checked = StructureReviewReceipt.model_validate(receipt.model_dump(mode="python"))
    except ValidationError:
        return _consumption_result(
            receipt,
            StructureReviewConsumptionStatus.INVALID,
            GateStatus.BLOCKED,
            ("receipt_invalid",),
        )
    try:
        checked_request = StructureReviewConsumptionRequest.model_validate(
            request.model_dump(mode="python")
        )
    except ValidationError:
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.INVALID,
            GateStatus.BLOCKED,
            ("consumption_request_invalid",),
        )
    try:
        resolved = resolver.resolve(
            checked_request.current_evidence_ref,
            "structure_review_current_evidence",
            "1.0.0",
        )
    except EvidenceNotFoundError:
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.MISSING,
            GateStatus.BLOCKED,
            ("current_evidence_missing",),
        )
    except EvidenceUntrustedError:
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.UNTRUSTED,
            GateStatus.BLOCKED,
            ("current_evidence_untrusted",),
        )
    except (EvidenceInvalidError, ValidationError, TypeError, ValueError, AttributeError):
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.INVALID,
            GateStatus.BLOCKED,
            ("current_evidence_invalid",),
        )
    if resolved is None:
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.MISSING,
            GateStatus.BLOCKED,
            ("current_evidence_missing",),
        )
    try:
        current_envelope = _checked_envelope(
            resolved, "structure_review_current_evidence", StructureReviewCurrentEvidence
        )
    except (ValidationError, TypeError, ValueError, AttributeError):
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.INVALID,
            GateStatus.BLOCKED,
            ("current_evidence_invalid",),
        )
    requirements = checked.resolved_request.resolved_requirements
    if (
        current_envelope.object_ref != checked_request.current_evidence_ref
        or current_envelope.resolver_profile_ref != requirements.consumer_resolver_profile_ref
        or current_envelope.issuer_authority_ref != requirements.consumer_issuer_authority_ref
    ):
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.UNTRUSTED,
            GateStatus.BLOCKED,
            ("current_evidence_untrusted",),
        )

    current = current_envelope.content
    resolved_request = checked.resolved_request
    comparisons = (
        ("review_subject_ref", current.review_subject_ref, resolved_request.review_subject_ref),
        (
            "review_subject_sha256",
            current.review_subject_sha256,
            resolved_request.review_subject_sha256,
        ),
        ("input_candidate_ref", current.input_candidate_ref, resolved_request.input_candidate_ref),
        (
            "input_candidate_sha256",
            current.input_candidate_sha256,
            resolved_request.input_candidate_sha256,
        ),
        ("raw_source_bindings", current.raw_source_bindings, resolved_request.raw_source_bindings),
        (
            "subject_manifest_sha256",
            current.subject_manifest_sha256,
            resolved_request.subject_manifest_sha256,
        ),
        (
            "canonical_semantic_sha256",
            current.canonical_semantic_sha256,
            resolved_request.canonical_semantic_sha256,
        ),
        (
            "runtime_fingerprint_sha256",
            current.runtime_fingerprint_sha256,
            resolved_request.runtime_fingerprint_sha256,
        ),
        (
            "materialization_manifest_sha256",
            current.materialization_manifest_sha256,
            resolved_request.materialization_manifest_sha256,
        ),
        (
            "authority_snapshot_evidence",
            current.authority_snapshot_evidence.envelope_sha256,
            resolved_request.authority_snapshot_evidence.envelope_sha256,
        ),
        (
            "authority_resolution_evidence",
            current.authority_resolution_evidence.envelope_sha256,
            resolved_request.authority_resolution_evidence.envelope_sha256,
        ),
        (
            "render_backend_evidence",
            _envelope_ids(current.render_backend_evidence),
            _envelope_ids(checked.render_backend_evidence),
        ),
        (
            "image_render_backend_evidence",
            _envelope_ids(current.image_render_backend_evidence),
            _envelope_ids(checked.image_render_backend_evidence),
        ),
        (
            "path_evidence_bindings",
            current.path_evidence_bindings,
            checked.path_evidence_bindings,
        ),
        (
            "agent_review_evidence",
            _envelope_ids(current.agent_review_evidence),
            _envelope_ids(checked.agent_review_evidence),
        ),
        (
            "reviewer_authority_evidence",
            _envelope_ids(current.reviewer_authority_evidence),
            _envelope_ids(checked.reviewer_authority_evidence),
        ),
    )
    stale = [
        f"{field_name}_changed"
        for field_name, actual, expected in comparisons
        if actual != expected
    ]
    stale.extend(_current_evidence_expiry_blockers(current_envelope, checked_request.checked_at))
    if checked.valid_until is not None and _utc(checked_request.checked_at) > _utc(
        checked.valid_until
    ):
        stale.append("receipt_expired")
    if stale:
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.STALE,
            GateStatus.BLOCKED,
            tuple(sorted(set(stale))),
        )
    if checked.outcome == StructureReviewOutcome.PASS:
        return _consumption_result(
            checked, StructureReviewConsumptionStatus.ACCEPTED, GateStatus.PASS, ()
        )
    if checked.outcome == StructureReviewOutcome.PASS_WITH_WARNINGS:
        if requirements.allow_warnings:
            return _consumption_result(
                checked, StructureReviewConsumptionStatus.ACCEPTED, GateStatus.PASS, ()
            )
        return _consumption_result(
            checked,
            StructureReviewConsumptionStatus.BLOCKED,
            GateStatus.BLOCKED,
            ("authority_policy_disallows_warnings",),
        )
    gate_status = (
        GateStatus.FAIL if checked.outcome == StructureReviewOutcome.FAIL else GateStatus.BLOCKED
    )
    return _consumption_result(
        checked,
        StructureReviewConsumptionStatus.BLOCKED,
        gate_status,
        checked.blockers or ("structure_review_not_accepted",),
    )


def _envelope_ids(
    envelopes: tuple[ResolvedEvidenceEnvelope[Any], ...],
) -> tuple[str, ...]:
    # Evidence order is part of the reducer contract; reordering a roster is drift.
    return tuple(envelope.envelope_sha256 for envelope in envelopes)


def _current_evidence_expiry_blockers(
    envelope: ResolvedEvidenceEnvelope[StructureReviewCurrentEvidence],
    checked_at: datetime,
) -> list[str]:
    checked = _utc(checked_at)
    blockers: list[str] = []

    def check(label: str, item: ResolvedEvidenceEnvelope[Any]) -> None:
        if checked < _utc(item.resolved_at):
            blockers.append(f"{label}_not_yet_resolved")
        if checked > _utc(item.fresh_until):
            blockers.append(f"{label}_envelope_expired")
        if checked > _utc(item.storage_read_receipt.fresh_until):
            blockers.append(f"{label}_storage_expired")

    current = envelope.content
    check("current_evidence", envelope)
    check("authority_snapshot_evidence", current.authority_snapshot_evidence)
    check("authority_resolution_evidence", current.authority_resolution_evidence)
    check(
        "authority_resolution_snapshot",
        current.authority_resolution_evidence.content.authority_snapshot_evidence,
    )
    for index, item in enumerate(current.render_backend_evidence):
        check(f"render_backend_evidence:{index}", item)
    for index, item in enumerate(current.image_render_backend_evidence):
        check(f"image_render_backend_evidence:{index}", item)
    for index, review_item in enumerate(current.agent_review_evidence):
        check(f"agent_review_evidence:{index}", review_item)
        valid_until = review_item.content.attestation.valid_until
        if valid_until is not None and checked > _utc(valid_until):
            blockers.append(f"agent_attestation:{index}_expired")
    for index, authority_item in enumerate(current.reviewer_authority_evidence):
        check(f"reviewer_authority_evidence:{index}", authority_item)
        resolution = authority_item.content
        check(f"reviewer_attestation:{index}", resolution.attestation_evidence)
        check(f"reviewer_authority_snapshot:{index}", resolution.authority_snapshot_evidence)
        if checked > _utc(resolution.authority_snapshot_evidence.content.valid_until):
            blockers.append(f"reviewer_authority_snapshot:{index}_expired")
        valid_until = resolution.attestation_evidence.content.valid_until
        if valid_until is not None and checked > _utc(valid_until):
            blockers.append(f"reviewer_attestation:{index}_expired")
    return blockers


def _consumption_result(
    receipt: StructureReviewReceipt,
    status: StructureReviewConsumptionStatus,
    gate_status: GateStatus,
    blockers: tuple[str, ...],
) -> StructureReviewConsumptionResult:
    severity = Severity.INFO if gate_status == GateStatus.PASS else Severity.HIGH
    gate = GateResult(
        gate_id="core.structure_review.consume.v1",
        status=gate_status,
        severity=severity,
        message="Structure review receipt consumption result.",
        evidence_refs=[receipt.receipt_id],
        blockers=list(blockers),
        recommendations=[f"Resolve blocker: {item}" for item in blockers],
    )
    return StructureReviewConsumptionResult(
        status=status,
        gate=gate,
        blockers=blockers,
        receipt_ref=DomainRef(ref_id=receipt.receipt_id, ref_type="structure_review_receipt"),
    )


__all__ = [
    "AgentReviewerPort",
    "StructureReviewAuthorityResolver",
    "StructureReviewConsumptionContext",
    "StructureReviewConsumptionRequest",
    "StructureReviewConsumptionResult",
    "StructureReviewCurrentEvidence",
    "StructureReviewCurrentEvidenceResolver",
    "StructureReviewOrchestratorPort",
    "StructureReviewRequirementResolver",
    "StructureReviewRunResult",
    "consume_structure_review_receipt",
    "validate_structure_review_receipt",
]
