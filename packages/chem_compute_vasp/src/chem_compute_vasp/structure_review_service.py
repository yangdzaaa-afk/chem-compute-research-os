from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chem_compute_core import (
    AgentReviewerPort,
    AgentReviewReceipt,
    DomainRef,
    RenderBackendReceipt,
    ResolvedEvidenceEnvelope,
    ResolvedStructureReviewRequest,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthorityResolver,
    StructureReviewEvidenceResolver,
    StructureReviewFinding,
    StructureReviewPathEvidenceBinding,
    StructureReviewReceipt,
    StructureReviewReductionRequest,
    StructureReviewRequest,
    StructureReviewRequirementResolver,
    StructureReviewRunResult,
    canonical_model_sha256,
    reduce_structure_review,
    structure_review_render_blockers,
)

from .neb_structure_review import VaspNebPathEvidence

_REVIEWER_ROLES = frozenset(
    {
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    }
)
_SCHEMA_VERSION = "1.0.0"
_ModelT = TypeVar("_ModelT", bound=BaseModel)


class StructureReviewServiceError(RuntimeError):
    """Fail-closed service boundary for an incomplete or invalid review run."""


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class VaspStructureReviewBackendResult(_StrictModel):
    render_receipts: tuple[RenderBackendReceipt, ...] = Field(min_length=1)
    image_render_receipts: tuple[RenderBackendReceipt, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    neb_path_evidence: VaspNebPathEvidence | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    deterministic_findings: tuple[StructureReviewFinding, ...] = ()
    execution_receipt_refs: tuple[DomainRef, ...] = ()
    artifact_refs: tuple[DomainRef, ...] = ()


class VaspStructureReviewPacket(_StrictModel):
    packet_version: str = "chem_compute_vasp.structure_review_packet.v1"
    resolved_request: ResolvedStructureReviewRequest
    render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = Field(
        min_length=1
    )
    image_render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = (
        Field(default=(), exclude_if=lambda value: not value)
    )
    neb_path_evidence: VaspNebPathEvidence | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    deterministic_findings: tuple[StructureReviewFinding, ...] = ()

    @model_validator(mode="after")
    def validate_path_evidence(self) -> VaspStructureReviewPacket:
        expected_image_ids = tuple(image.image_id for image in self.resolved_request.image_sequence)
        if not expected_image_ids:
            if self.neb_path_evidence is not None or self.path_evidence_bindings:
                raise ValueError("single-structure packet cannot bind NEB path evidence")
            return self
        if self.neb_path_evidence is None or len(self.path_evidence_bindings) != 1:
            raise ValueError("NEB packet requires one path evidence binding")
        binding = self.path_evidence_bindings[0]
        if binding.object_type != "vasp_neb_path_evidence":
            raise ValueError("NEB packet path evidence type mismatch")
        if binding.image_ids != expected_image_ids:
            raise ValueError("NEB packet path evidence image order mismatch")
        if binding.sequence_semantic_sha256 != self.resolved_request.canonical_semantic_sha256:
            raise ValueError("NEB packet path evidence semantic mismatch")
        if binding.content_sha256 != canonical_model_sha256(self.neb_path_evidence):
            raise ValueError("NEB packet path evidence content mismatch")
        return self


class VaspStructureReviewPreparation(_StrictModel):
    packet: VaspStructureReviewPacket
    execution_receipt_refs: tuple[DomainRef, ...] = ()
    artifact_refs: tuple[DomainRef, ...] = ()


class VaspStructureReviewPreparationResult(_StrictModel):
    preparation: VaspStructureReviewPreparation
    preparation_ref: DomainRef


@runtime_checkable
class VaspStructureReviewRequestResolver(Protocol):
    def resolve(
        self,
        request: StructureReviewRequest,
        authority_resolution_evidence: ResolvedEvidenceEnvelope[
            StructureReviewAuthorityResolutionReceipt
        ],
    ) -> ResolvedStructureReviewRequest: ...


@runtime_checkable
class VaspStructureReviewBackendPort(Protocol):
    def run(self, request: ResolvedStructureReviewRequest) -> VaspStructureReviewBackendResult: ...


@runtime_checkable
class StructureReviewEvidenceWriter(Protocol):
    def write(
        self,
        *,
        content: BaseModel,
        object_type: str,
        schema_id: str,
        schema_version: str,
        revision: str,
    ) -> DomainRef: ...


class StructureReviewService:
    def __init__(
        self,
        *,
        requirement_resolver: StructureReviewRequirementResolver,
        request_resolver: VaspStructureReviewRequestResolver,
        backend: VaspStructureReviewBackendPort,
        evidence_writer: StructureReviewEvidenceWriter,
        evidence_resolver: StructureReviewEvidenceResolver,
        reviewers: Mapping[str, AgentReviewerPort],
        authority_resolver: StructureReviewAuthorityResolver,
        clock: Callable[[], datetime],
    ) -> None:
        self._requirement_resolver = requirement_resolver
        self._request_resolver = request_resolver
        self._backend = backend
        self._evidence_writer = evidence_writer
        self._evidence_resolver = evidence_resolver
        self._reviewers = dict(reviewers)
        self._authority_resolver = authority_resolver
        self._clock = clock

    def review(self, request: StructureReviewRequest) -> StructureReviewRunResult:
        prepared = self.prepare(request)
        reviews = self._collect_reviews(prepared.preparation.packet)
        return self.finalize(prepared.preparation_ref, reviews)

    def prepare(
        self,
        request: StructureReviewRequest,
    ) -> VaspStructureReviewPreparationResult:
        checked_request = _validate_model(
            request, StructureReviewRequest, "structure review request"
        )
        authority_evidence = self._resolve_requirement_authority(checked_request)
        resolved_request = self._resolve_request(checked_request, authority_evidence)
        backend_result = _validate_model(
            self._backend.run(resolved_request),
            VaspStructureReviewBackendResult,
            "VASP structure review backend result",
        )
        if resolved_request.image_sequence:
            path_evidence = backend_result.neb_path_evidence
            if path_evidence is None:
                raise StructureReviewServiceError("NEB path evidence is required")
            expected_image_ids = tuple(image.image_id for image in resolved_request.image_sequence)
            if path_evidence.image_ids != expected_image_ids:
                raise StructureReviewServiceError("NEB path evidence image order mismatch")
            if path_evidence.sequence_semantic_sha256 != resolved_request.canonical_semantic_sha256:
                raise StructureReviewServiceError("NEB path evidence semantic mismatch")
        elif backend_result.neb_path_evidence is not None:
            raise StructureReviewServiceError(
                "NEB path evidence cannot accompany a single-structure review"
            )
        path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = ()
        if backend_result.neb_path_evidence is not None:
            path_evidence_envelope = self._write_and_resolve(
                backend_result.neb_path_evidence,
                object_type="vasp_neb_path_evidence",
                schema_id="schema.vasp_neb_path_evidence",
                content_type=VaspNebPathEvidence,
            )
            path_evidence_bindings = (
                StructureReviewPathEvidenceBinding.from_resolved_evidence(
                    # Core declares an invariant ResolvedEvidenceEnvelope[BaseModel] parameter.
                    path_evidence_envelope,  # type: ignore[arg-type]
                    image_ids=tuple(image.image_id for image in resolved_request.image_sequence),
                    sequence_semantic_sha256=resolved_request.canonical_semantic_sha256,
                ),
            )
        backend_evidence = tuple(
            self._write_and_resolve(
                receipt,
                object_type="render_backend_receipt",
                schema_id="schema.render_backend_receipt",
                content_type=RenderBackendReceipt,
            )
            for receipt in backend_result.render_receipts
        )
        image_backend_evidence = tuple(
            self._write_and_resolve(
                receipt,
                object_type="render_backend_receipt",
                schema_id="schema.render_backend_receipt",
                content_type=RenderBackendReceipt,
            )
            for receipt in backend_result.image_render_receipts
        )
        render_blockers = structure_review_render_blockers(
            resolved_request,
            backend_evidence,
            image_backend_evidence,
        )
        if render_blockers:
            raise StructureReviewServiceError(
                "VASP structure review render evidence is incomplete:" + ",".join(render_blockers)
            )
        packet = VaspStructureReviewPacket(
            resolved_request=resolved_request,
            render_backend_evidence=backend_evidence,
            image_render_backend_evidence=image_backend_evidence,
            neb_path_evidence=backend_result.neb_path_evidence,
            path_evidence_bindings=path_evidence_bindings,
            deterministic_findings=backend_result.deterministic_findings,
        )
        preparation = VaspStructureReviewPreparation(
            packet=packet,
            execution_receipt_refs=backend_result.execution_receipt_refs,
            artifact_refs=backend_result.artifact_refs,
        )
        preparation_evidence = self._write_and_resolve(
            preparation,
            object_type="vasp_structure_review_preparation",
            schema_id="schema.vasp_structure_review_preparation",
            content_type=VaspStructureReviewPreparation,
        )
        return VaspStructureReviewPreparationResult(
            preparation=preparation_evidence.content,
            preparation_ref=preparation_evidence.object_ref,
        )

    def finalize(
        self,
        preparation_ref: DomainRef,
        reviews: Mapping[str, AgentReviewReceipt],
    ) -> StructureReviewRunResult:
        preparation_evidence = self._resolve_preparation(preparation_ref)
        preparation = preparation_evidence.content
        packet = preparation.packet
        review_evidence, reviewer_authority_evidence = self._persist_reviews(packet, reviews)
        receipt = reduce_structure_review(
            StructureReviewReductionRequest(
                resolved_request=packet.resolved_request,
                render_backend_evidence=packet.render_backend_evidence,
                image_render_backend_evidence=packet.image_render_backend_evidence,
                path_evidence_bindings=packet.path_evidence_bindings,
                deterministic_findings=packet.deterministic_findings,
                agent_review_evidence=review_evidence,
                reviewer_authority_evidence=reviewer_authority_evidence,
                issued_at=self._clock(),
            )
        )
        receipt_evidence = self._write_and_resolve(
            receipt,
            object_type="structure_review_receipt",
            schema_id="schema.structure_review_receipt",
            content_type=StructureReviewReceipt,
        )
        return StructureReviewRunResult(
            review_receipt=receipt_evidence.content,
            review_receipt_ref=receipt_evidence.object_ref,
            execution_receipt_refs=preparation.execution_receipt_refs,
            artifact_refs=preparation.artifact_refs,
        )

    def _resolve_preparation(
        self,
        preparation_ref: DomainRef,
    ) -> ResolvedEvidenceEnvelope[VaspStructureReviewPreparation]:
        try:
            return _checked_evidence(
                self._evidence_resolver.resolve(
                    preparation_ref,
                    "vasp_structure_review_preparation",
                    _SCHEMA_VERSION,
                ),
                object_type="vasp_structure_review_preparation",
                schema_id="schema.vasp_structure_review_preparation",
                content_type=VaspStructureReviewPreparation,
                expected_ref=preparation_ref,
            )
        except Exception as exc:
            raise StructureReviewServiceError(
                "vasp_structure_review_preparation evidence readback failed"
            ) from exc

    def _resolve_requirement_authority(
        self,
        request: StructureReviewRequest,
    ) -> ResolvedEvidenceEnvelope[StructureReviewAuthorityResolutionReceipt]:
        try:
            raw = self._requirement_resolver.resolve(request)
            evidence = _checked_evidence(
                raw,
                object_type="structure_review_authority_resolution_receipt",
                schema_id="schema.structure_review_authority_resolution_receipt",
                content_type=StructureReviewAuthorityResolutionReceipt,
            )
        except Exception as exc:
            raise StructureReviewServiceError(
                "structure review requirement authority resolution failed"
            ) from exc
        if evidence.content.request != request:
            raise StructureReviewServiceError("requirement authority request mismatch")
        return evidence

    def _resolve_request(
        self,
        request: StructureReviewRequest,
        authority_evidence: ResolvedEvidenceEnvelope[StructureReviewAuthorityResolutionReceipt],
    ) -> ResolvedStructureReviewRequest:
        try:
            raw = self._request_resolver.resolve(request, authority_evidence)
            resolved = _validate_model(
                raw,
                ResolvedStructureReviewRequest,
                "resolved structure review request",
            )
        except Exception as exc:
            raise StructureReviewServiceError("structure review request resolution failed") from exc
        if resolved.request_sha256 != canonical_model_sha256(request):
            raise StructureReviewServiceError("resolved request hash mismatch")
        if resolved.authority_resolution_evidence != authority_evidence:
            raise StructureReviewServiceError("resolved request authority evidence mismatch")
        roster = resolved.resolved_requirements.required_reviewer_roster
        if len(roster) != len(_REVIEWER_ROLES) or set(roster) != _REVIEWER_ROLES:
            raise StructureReviewServiceError("required reviewer roster mismatch")
        return resolved

    def _collect_reviews(
        self,
        packet: VaspStructureReviewPacket,
    ) -> dict[str, AgentReviewReceipt]:
        requirements = packet.resolved_request.resolved_requirements
        profiles = dict(requirements.agent_profile_by_role)
        reviews: dict[str, AgentReviewReceipt] = {}
        for role in requirements.required_reviewer_roster:
            reviewer = self._reviewers.get(role)
            if reviewer is None:
                raise StructureReviewServiceError(f"required reviewer missing: {role}")
            try:
                review = _validate_model(
                    reviewer.review(packet, profiles[role]),
                    AgentReviewReceipt,
                    f"agent review receipt for {role}",
                )
            except Exception as exc:
                raise StructureReviewServiceError(f"reviewer failed: {role}") from exc
            reviews[role] = review
        return reviews

    def _persist_reviews(
        self,
        packet: VaspStructureReviewPacket,
        reviews: Mapping[str, AgentReviewReceipt],
    ) -> tuple[
        tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...],
        tuple[ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...],
    ]:
        requirements = packet.resolved_request.resolved_requirements
        packet_sha256 = canonical_model_sha256(packet)
        roster = tuple(requirements.required_reviewer_roster)
        if set(reviews) != set(roster) or len(reviews) != len(roster):
            raise StructureReviewServiceError("submitted reviewer roster mismatch")
        review_evidence: list[ResolvedEvidenceEnvelope[AgentReviewReceipt]] = []
        authority_evidence: list[ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt]] = []
        for role in roster:
            try:
                review = _validate_model(
                    reviews[role],
                    AgentReviewReceipt,
                    f"agent review receipt for {role}",
                )
            except KeyError as exc:
                raise StructureReviewServiceError(f"required reviewer missing: {role}") from exc
            if review.reviewer_role != role:
                raise StructureReviewServiceError(f"reviewer role mismatch: expected {role}")
            if review.review_packet_sha256 != packet_sha256:
                raise StructureReviewServiceError(f"reviewer packet mismatch: {role}")
            attestation = self._write_and_resolve(
                review.attestation,
                object_type="reviewer_attestation",
                schema_id="schema.reviewer_attestation",
                content_type=ReviewerAttestation,
            )
            try:
                resolved_authority = _checked_evidence(
                    self._authority_resolver.resolve(attestation),
                    object_type="reviewer_authority_resolution_receipt",
                    schema_id="schema.reviewer_authority_resolution_receipt",
                    content_type=ReviewerAuthorityResolutionReceipt,
                )
            except Exception as exc:
                raise StructureReviewServiceError(
                    f"reviewer authority resolution failed: {role}"
                ) from exc
            if resolved_authority.content.attestation_evidence != attestation:
                raise StructureReviewServiceError(
                    f"reviewer authority attestation mismatch: {role}"
                )
            persisted_review = self._write_and_resolve(
                review,
                object_type="agent_review_receipt",
                schema_id="schema.agent_review_receipt",
                content_type=AgentReviewReceipt,
            )
            review_evidence.append(persisted_review)
            authority_evidence.append(resolved_authority)
        return tuple(review_evidence), tuple(authority_evidence)

    def _write_and_resolve(
        self,
        content: BaseModel,
        *,
        object_type: str,
        schema_id: str,
        content_type: type[_ModelT],
    ) -> ResolvedEvidenceEnvelope[_ModelT]:
        try:
            checked_content = _validate_model(content, content_type, object_type)
            object_ref = DomainRef.model_validate(
                self._evidence_writer.write(
                    content=checked_content,
                    object_type=object_type,
                    schema_id=schema_id,
                    schema_version=_SCHEMA_VERSION,
                    revision="1",
                ).model_dump(mode="python")
            )
            if object_ref.ref_type != object_type:
                raise ValueError("evidence writer returned the wrong object type")
            evidence = _checked_evidence(
                self._evidence_resolver.resolve(
                    object_ref,
                    object_type,
                    _SCHEMA_VERSION,
                ),
                object_type=object_type,
                schema_id=schema_id,
                content_type=content_type,
                expected_ref=object_ref,
                expected_content=checked_content,
            )
        except Exception as exc:
            raise StructureReviewServiceError(
                f"{object_type} evidence write/readback failed"
            ) from exc
        return evidence


def _validate_model(value: object, model_type: type[_ModelT], label: str) -> _ModelT:
    try:
        if not isinstance(value, BaseModel):
            raise TypeError(f"{label} must be a typed model")
        return model_type.model_validate(value.model_dump(mode="python"))
    except (ValidationError, TypeError, ValueError, AttributeError) as exc:
        raise StructureReviewServiceError(f"{label} is invalid") from exc


def _checked_evidence(
    value: object,
    *,
    object_type: str,
    schema_id: str,
    content_type: type[_ModelT],
    expected_ref: DomainRef | None = None,
    expected_content: BaseModel | None = None,
) -> ResolvedEvidenceEnvelope[_ModelT]:
    if not isinstance(value, BaseModel):
        raise TypeError("resolved evidence must be a typed model")
    checked = ResolvedEvidenceEnvelope[content_type].model_validate(  # type: ignore[valid-type]
        value.model_dump(mode="python")
    )
    if checked.object_type != object_type:
        raise ValueError(f"resolved evidence object type mismatch: {object_type}")
    if checked.schema_id != schema_id or checked.schema_version != _SCHEMA_VERSION:
        raise ValueError(f"resolved evidence schema mismatch: {object_type}")
    if expected_ref is not None and checked.object_ref != expected_ref:
        raise ValueError(f"resolved evidence object ref mismatch: {object_type}")
    if expected_content is not None and checked.content != expected_content:
        raise ValueError(f"resolved evidence content mismatch: {object_type}")
    return checked


__all__ = [
    "StructureReviewEvidenceWriter",
    "StructureReviewService",
    "StructureReviewServiceError",
    "VaspStructureReviewBackendPort",
    "VaspStructureReviewBackendResult",
    "VaspStructureReviewPacket",
    "VaspStructureReviewPreparation",
    "VaspStructureReviewPreparationResult",
    "VaspStructureReviewRequestResolver",
]
