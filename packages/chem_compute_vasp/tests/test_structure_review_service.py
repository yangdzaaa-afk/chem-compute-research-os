from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.evidence_resolution import canonical_model_bytes
from chem_compute_vasp.neb_structure_review import analyze_vasp_neb_image_sequence
from chem_compute_vasp.structure_review_service import (
    StructureReviewService,
    StructureReviewServiceError,
    VaspStructureReviewBackendResult,
    VaspStructureReviewPacket,
)
from pydantic import BaseModel

import chem_compute_vasp as vasp
from chem_compute_core import (
    AgentReviewReceipt,
    ArtifactDigestBinding,
    DomainRef,
    EvidenceInvalidError,
    RenderBackendReceipt,
    ResolvedEvidenceEnvelope,
    ResolvedStructureReviewImage,
    ResolvedStructureReviewRequest,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    ReviewerAuthoritySnapshot,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthoritySnapshot,
    StructureReviewFinding,
    StructureReviewImageSource,
    StructureReviewOutcome,
    StructureReviewReplayDocument,
    StructureReviewRequest,
    TypedStorageReadReceipt,
    canonical_model_sha256,
    canonical_structure_image_sequence_sha256,
    canonical_structure_image_source_manifest_sha256,
    canonical_structure_semantic_sha256,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FIXTURE = _REPO_ROOT / "fixtures" / "core" / "structure_review" / "complete_pass.json"
_ROLE_MAP = {
    "visual_geometry_reviewer": "geometry",
    "vasp_task_family_reviewer": "chemistry",
    "adversarial_consistency_reviewer": "intent",
}


@dataclass(frozen=True)
class _FixtureContext:
    request: StructureReviewRequest
    authority_resolution_evidence: ResolvedEvidenceEnvelope[
        StructureReviewAuthorityResolutionReceipt
    ]
    resolved_request: ResolvedStructureReviewRequest
    render_receipts: tuple[RenderBackendReceipt, ...]
    image_render_receipts: tuple[RenderBackendReceipt, ...]
    neb_path_evidence: object | None
    deterministic_findings: tuple[StructureReviewFinding, ...]
    review_templates: Mapping[str, AgentReviewReceipt]
    reviewer_authority_snapshots: Mapping[str, ResolvedEvidenceEnvelope[ReviewerAuthoritySnapshot]]
    issued_at: datetime


class _RoundTripEvidenceStore:
    def __init__(self, now) -> None:
        self._now = now
        self._records: dict[str, tuple[type[BaseModel], bytes, str, str, str, str]] = {}
        self.write_types: list[str] = []
        self.resolve_types: list[str] = []
        self.tamper_type: str | None = None

    def write(
        self,
        *,
        content: BaseModel,
        object_type: str,
        schema_id: str,
        schema_version: str,
        revision: str,
    ) -> DomainRef:
        payload = canonical_model_bytes(content)
        digest = sha256(payload).hexdigest()
        object_ref = DomainRef(ref_id=f"test-evidence.{object_type}.{digest}", ref_type=object_type)
        manifest_sha256 = sha256(
            f"{object_type}:{schema_id}:{schema_version}:{revision}:{digest}".encode("ascii")
        ).hexdigest()
        self._records[object_ref.ref_id] = (
            type(content),
            payload,
            schema_id,
            schema_version,
            revision,
            manifest_sha256,
        )
        self.write_types.append(object_type)
        return object_ref

    def resolve(
        self,
        ref: DomainRef,
        expected_type: str,
        expected_version: str,
    ) -> ResolvedEvidenceEnvelope[BaseModel]:
        self.resolve_types.append(expected_type)
        try:
            model_type, payload, schema_id, schema_version, revision, manifest_sha256 = (
                self._records[ref.ref_id]
            )
        except KeyError as exc:
            raise EvidenceInvalidError("test evidence is missing") from exc
        if ref.ref_type != expected_type or schema_version != expected_version:
            raise EvidenceInvalidError("test evidence type or version mismatch")
        if self.tamper_type == expected_type:
            raise EvidenceInvalidError("test evidence readback was tampered")
        content = model_type.model_validate_json(payload)
        content_sha256 = canonical_model_sha256(content)
        fresh_until = self._now + timedelta(days=1)
        resolver_ref = DomainRef(ref_id="test.structure-review-resolver.v1", ref_type="resolver")
        issuer_ref = DomainRef(ref_id="test.structure-review-authority.v1", ref_type="authority")
        authority_sha256 = "a" * 64
        read_receipt = TypedStorageReadReceipt.issue(
            storage_profile_ref=DomainRef(
                ref_id="test.structure-review-store.v1", ref_type="storage_profile"
            ),
            resolver_profile_ref=resolver_ref,
            object_ref=ref,
            object_type=expected_type,
            schema_id=schema_id,
            schema_version=schema_version,
            revision=revision,
            object_sha256=content_sha256,
            manifest_sha256=manifest_sha256,
            issuer_authority_ref=issuer_ref,
            authority_snapshot_sha256=authority_sha256,
            read_at=self._now,
            fresh_until=fresh_until,
        )
        return ResolvedEvidenceEnvelope[type(content)].issue(
            object_ref=ref,
            object_type=expected_type,
            schema_id=schema_id,
            schema_version=schema_version,
            revision=revision,
            content=content,
            manifest_sha256=manifest_sha256,
            storage_read_receipt=read_receipt,
            resolver_profile_ref=resolver_ref,
            issuer_id="test.structure-review-store",
            issuer_authority_ref=issuer_ref,
            authority_snapshot_sha256=authority_sha256,
            resolved_at=self._now,
            fresh_until=fresh_until,
        )


class _RequirementResolver:
    def __init__(self, context: _FixtureContext) -> None:
        self.context = context
        self.calls = 0

    def resolve(self, request):
        self.calls += 1
        assert request == self.context.request
        return self.context.authority_resolution_evidence


class _RequestResolver:
    def __init__(self, context: _FixtureContext) -> None:
        self.context = context
        self.calls = 0

    def resolve(self, request, authority_resolution_evidence):
        self.calls += 1
        assert request == self.context.request
        assert authority_resolution_evidence == self.context.authority_resolution_evidence
        return self.context.resolved_request


class _Backend:
    def __init__(self, context: _FixtureContext) -> None:
        self.context = context
        self.calls = 0

    def run(self, request) -> VaspStructureReviewBackendResult:
        self.calls += 1
        assert request == self.context.resolved_request
        return VaspStructureReviewBackendResult(
            render_receipts=self.context.render_receipts,
            image_render_receipts=self.context.image_render_receipts,
            neb_path_evidence=self.context.neb_path_evidence,
            deterministic_findings=self.context.deterministic_findings,
            execution_receipt_refs=(
                DomainRef(ref_id="render-execution.fixture", ref_type="execution_receipt"),
            ),
            artifact_refs=(DomainRef(ref_id="render-artifact.fixture", ref_type="artifact"),),
        )


class _Reviewer:
    def __init__(
        self,
        template: AgentReviewReceipt,
        reviewer_role: str,
        *,
        returned_role: str | None = None,
    ) -> None:
        self.template = template
        self.reviewer_role = reviewer_role
        self.returned_role = returned_role
        self.packet_hashes: list[str] = []
        self.profiles: list[DomainRef] = []

    def review(self, packet: BaseModel, profile: DomainRef) -> AgentReviewReceipt:
        assert isinstance(packet, VaspStructureReviewPacket)
        packet_sha256 = canonical_model_sha256(packet)
        self.packet_hashes.append(packet_sha256)
        self.profiles.append(profile)
        role = self.returned_role or self.reviewer_role
        template_attestation = self.template.attestation
        attestation = ReviewerAttestation.issue(
            reviewer_role=role,
            issuer_authority_ref=template_attestation.issuer_authority_ref,
            orchestration_run_ref=template_attestation.orchestration_run_ref,
            agent_profile_ref=profile,
            model_id=template_attestation.model_id,
            provider_id=template_attestation.provider_id,
            output_schema_version=template_attestation.output_schema_version,
            context_policy_ref=template_attestation.context_policy_ref,
            prompt_protocol_sha256=template_attestation.prompt_protocol_sha256,
            review_packet_sha256=packet_sha256,
            input_scope_sha256=template_attestation.input_scope_sha256,
            finding_ids=tuple(item.finding_id for item in self.template.findings),
            outcome=self.template.outcome,
            issued_at=template_attestation.issued_at,
            valid_until=template_attestation.valid_until,
            limitations=template_attestation.limitations,
        )
        return AgentReviewReceipt(
            reviewer_role=role,
            review_packet_sha256=packet_sha256,
            findings=self.template.findings,
            outcome=self.template.outcome,
            attestation=attestation,
        )


class _AuthorityResolver:
    def __init__(
        self,
        context: _FixtureContext,
        store: _RoundTripEvidenceStore,
        *,
        trusted: bool = True,
    ) -> None:
        self.store = store
        self.trusted = trusted
        self.issued_at = context.issued_at
        self.snapshots = context.reviewer_authority_snapshots

    def resolve(self, attestation):
        role = attestation.content.reviewer_role
        snapshot = self.snapshots[role]
        if not self.trusted:
            content = ReviewerAuthoritySnapshot.model_validate(
                snapshot.content.model_dump(mode="python") | {"trusted": False}
            )
            snapshot_ref = self.store.write(
                content=content,
                object_type="reviewer_authority_snapshot",
                schema_id="chem_compute_core.reviewer_authority_snapshot",
                schema_version="1.0.0",
                revision="1",
            )
            snapshot = self.store.resolve(snapshot_ref, "reviewer_authority_snapshot", "1.0.0")
        receipt = ReviewerAuthorityResolutionReceipt.resolve(
            attestation_evidence=attestation,
            authority_snapshot_evidence=snapshot,
            issued_at=self.issued_at,
        )
        receipt_ref = self.store.write(
            content=receipt,
            object_type="reviewer_authority_resolution_receipt",
            schema_id="schema.reviewer_authority_resolution_receipt",
            schema_version="1.0.0",
            revision="1",
        )
        return self.store.resolve(
            receipt_ref,
            "reviewer_authority_resolution_receipt",
            "1.0.0",
        )


def _fixture() -> tuple[_FixtureContext, _RoundTripEvidenceStore]:
    replay = StructureReviewReplayDocument.model_validate_json(_FIXTURE.read_bytes())
    issued_at = replay.reducer_input.issued_at
    store = _RoundTripEvidenceStore(issued_at)

    original_snapshot = replay.authority_snapshot_evidence.content
    original_profiles = dict(original_snapshot.agent_profile_by_role)
    agent_profiles = tuple(
        (role, original_profiles[original_role]) for role, original_role in _ROLE_MAP.items()
    )
    authority_snapshot = StructureReviewAuthoritySnapshot.model_validate(
        original_snapshot.model_dump(mode="python")
        | {
            "agent_profile_by_role": agent_profiles,
            "required_reviewer_roster": tuple(_ROLE_MAP),
        }
    )
    authority_snapshot_ref = store.write(
        content=authority_snapshot,
        object_type="structure_review_authority_snapshot",
        schema_id="schema.structure_review_authority_snapshot",
        schema_version="1.0.0",
        revision="1",
    )
    authority_snapshot_evidence = store.resolve(
        authority_snapshot_ref,
        "structure_review_authority_snapshot",
        "1.0.0",
    )
    request = replay.authority_resolution_evidence.content.request
    authority_receipt = StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=authority_snapshot_evidence,
        issued_at=issued_at,
    )
    authority_receipt_ref = store.write(
        content=authority_receipt,
        object_type="structure_review_authority_resolution_receipt",
        schema_id="schema.structure_review_authority_resolution_receipt",
        schema_version="1.0.0",
        revision="1",
    )
    authority_resolution_evidence = store.resolve(
        authority_receipt_ref,
        "structure_review_authority_resolution_receipt",
        "1.0.0",
    )
    resolved_request = ResolvedStructureReviewRequest.model_validate(
        replay.resolved_request.model_dump(mode="python")
        | {
            "authority_snapshot_evidence": authority_snapshot_evidence,
            "authority_resolution_evidence": authority_resolution_evidence,
        }
    )

    original_reviews = {
        item.content.reviewer_role: item.content for item in replay.agent_review_evidence
    }
    original_authorities = {
        item.content.reviewer_role: item.content.authority_snapshot_evidence
        for item in replay.reviewer_authority_evidence
    }
    reviewer_authority_snapshots = {}
    for role, original_role in _ROLE_MAP.items():
        content = ReviewerAuthoritySnapshot.model_validate(
            original_authorities[original_role].content.model_dump(mode="python")
            | {
                "reviewer_role": role,
                "agent_profile_ref": dict(agent_profiles)[role],
            }
        )
        snapshot_ref = store.write(
            content=content,
            object_type="reviewer_authority_snapshot",
            schema_id="schema.reviewer_authority_snapshot",
            schema_version="1.0.0",
            revision="1",
        )
        reviewer_authority_snapshots[role] = store.resolve(
            snapshot_ref,
            "reviewer_authority_snapshot",
            "1.0.0",
        )

    context = _FixtureContext(
        request=request,
        authority_resolution_evidence=authority_resolution_evidence,
        resolved_request=resolved_request,
        render_receipts=tuple(item.content for item in replay.render_backend_evidence),
        image_render_receipts=(),
        neb_path_evidence=None,
        deterministic_findings=replay.reducer_input.deterministic_findings,
        review_templates={
            role: original_reviews[original_role] for role, original_role in _ROLE_MAP.items()
        },
        reviewer_authority_snapshots=reviewer_authority_snapshots,
        issued_at=issued_at,
    )
    store.write_types.clear()
    store.resolve_types.clear()
    return context, store


def _neb_fixture(
    *,
    missing_image: tuple[str, str] | None = None,
    include_path_evidence: bool = True,
) -> tuple[_FixtureContext, _RoundTripEvidenceStore]:
    context, store = _fixture()
    image_specs = (
        ("00", "initial", "1" * 64, 0.00),
        ("01", "internal", "2" * 64, 0.05),
        ("02", "final", "3" * 64, 0.10),
    )
    sources = tuple(
        StructureReviewImageSource(
            image_id=image_id,
            role=role,
            raw_source_locator=f"{image_id}/POSCAR",
            raw_source_ref=DomainRef(
                ref_id=f"structure-review-input.neb.{image_id}",
                ref_type="structure_review_input",
            ),
            expected_sha256=raw_sha256,
        )
        for image_id, role, raw_sha256, _ in image_specs
    )
    candidate_ref = DomainRef(
        ref_id="vasp-neb-candidate.service.001",
        ref_type="vasp_input_candidate",
    )
    request = StructureReviewRequest(
        request_id="structure-review-request.neb.service.001",
        engine_family=context.request.engine_family,
        invocation_kind=context.request.invocation_kind,
        review_subject_ref=candidate_ref,
        input_candidate_ref=candidate_ref,
        raw_source_locators=tuple(item.raw_source_locator for item in sources),
        image_sources=sources,
    )
    snapshot = context.resolved_request.authority_snapshot_evidence.content.model_copy(
        update={"task_family": "neb", "review_profile": "neb"}
    )
    snapshot_ref = store.write(
        content=snapshot,
        object_type="structure_review_authority_snapshot",
        schema_id="schema.structure_review_authority_snapshot",
        schema_version="1.0.0",
        revision="1",
    )
    snapshot_evidence = store.resolve(
        snapshot_ref,
        "structure_review_authority_snapshot",
        "1.0.0",
    )
    authority = StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=context.issued_at,
    )
    authority_ref = store.write(
        content=authority,
        object_type="structure_review_authority_resolution_receipt",
        schema_id="schema.structure_review_authority_resolution_receipt",
        schema_version="1.0.0",
        revision="1",
    )
    authority_evidence = store.resolve(
        authority_ref,
        "structure_review_authority_resolution_receipt",
        "1.0.0",
    )
    base_semantic = context.resolved_request.semantic
    images = []
    for (image_id, role, raw_sha256, displacement), source in zip(
        image_specs,
        sources,
        strict=True,
    ):
        coordinates = list(base_semantic.fractional_coordinates)
        first = coordinates[0]
        coordinates[0] = (first[0] + displacement, first[1], first[2])
        semantic = base_semantic.model_copy(update={"fractional_coordinates": tuple(coordinates)})
        images.append(
            ResolvedStructureReviewImage(
                image_id=image_id,
                role=role,
                source_ref=source.raw_source_ref,
                raw_source_binding=ArtifactDigestBinding(
                    role=f"neb_image:{image_id}:{role}",
                    logical_path=source.raw_source_locator,
                    media_type="text/x-vasp-poscar",
                    byte_size=128,
                    sha256=raw_sha256,
                ),
                semantic=semantic,
                semantic_sha256=canonical_structure_semantic_sha256(semantic),
            )
        )
    image_sequence = tuple(images)
    source_manifest_sha256 = canonical_structure_image_source_manifest_sha256(sources)
    resolved = ResolvedStructureReviewRequest(
        request_id=request.request_id,
        request_sha256=canonical_model_sha256(request),
        invocation_kind=request.invocation_kind,
        engine_family=request.engine_family,
        review_subject_ref=candidate_ref,
        review_subject_sha256=source_manifest_sha256,
        input_candidate_ref=candidate_ref,
        input_candidate_sha256=source_manifest_sha256,
        raw_source_bindings=tuple(item.raw_source_binding for item in image_sequence),
        image_sequence=image_sequence,
        subject_manifest_sha256="d" * 64,
        semantic=image_sequence[0].semantic,
        canonical_semantic_sha256=canonical_structure_image_sequence_sha256(image_sequence),
        authority_snapshot_evidence=snapshot_evidence,
        authority_resolution_evidence=authority_evidence,
        runtime_fingerprint_sha256=context.resolved_request.runtime_fingerprint_sha256,
    )

    def reissue(receipt: RenderBackendReceipt, **updates: object) -> RenderBackendReceipt:
        values = receipt.model_dump(
            mode="python",
            exclude={"receipt_id", "content_sha256", "render_package_sha256"},
        )
        values.update(updates)
        return RenderBackendReceipt.issue(**values)

    path_receipts = tuple(
        reissue(
            receipt,
            raw_input_sha256=resolved.review_subject_sha256,
            source_manifest_sha256=resolved.subject_manifest_sha256,
            semantic_sha256=resolved.canonical_semantic_sha256,
            covered_image_ids=tuple(item.image_id for item in image_sequence),
        )
        for receipt in context.render_receipts
    )
    image_receipts = tuple(
        reissue(
            receipt,
            raw_input_sha256=image.raw_source_binding.sha256,
            source_manifest_sha256=resolved.subject_manifest_sha256,
            semantic_sha256=image.semantic_sha256,
            image_id=image.image_id,
            image_role=image.role,
        )
        for receipt in context.render_receipts
        for image in image_sequence
        if missing_image != (receipt.backend_id, image.image_id)
    )
    path_evidence, findings = analyze_vasp_neb_image_sequence(image_sequence)
    updated = _FixtureContext(
        request=request,
        authority_resolution_evidence=authority_evidence,
        resolved_request=resolved,
        render_receipts=path_receipts,
        image_render_receipts=image_receipts,
        neb_path_evidence=path_evidence if include_path_evidence else None,
        deterministic_findings=findings,
        review_templates=context.review_templates,
        reviewer_authority_snapshots=context.reviewer_authority_snapshots,
        issued_at=context.issued_at,
    )
    store.write_types.clear()
    store.resolve_types.clear()
    return updated, store


def _service(
    context: _FixtureContext,
    store: _RoundTripEvidenceStore,
    *,
    returned_role_by_expected: Mapping[str, str] | None = None,
    trusted_authority: bool = True,
):
    reviewers = {
        role: _Reviewer(
            context.review_templates[role],
            role,
            returned_role=(returned_role_by_expected or {}).get(role),
        )
        for role in context.resolved_request.resolved_requirements.required_reviewer_roster
    }
    service = StructureReviewService(
        requirement_resolver=_RequirementResolver(context),
        request_resolver=_RequestResolver(context),
        backend=_Backend(context),
        evidence_writer=store,
        evidence_resolver=store,
        reviewers=reviewers,
        authority_resolver=_AuthorityResolver(
            context,
            store,
            trusted=trusted_authority,
        ),
        clock=lambda: context.issued_at,
    )
    return service, reviewers


def test_structure_review_service_public_api_is_lazy_exported() -> None:
    assert vasp.StructureReviewService is StructureReviewService
    assert vasp.VaspStructureReviewBackendResult is VaspStructureReviewBackendResult
    assert vasp.VaspStructureReviewPacket is VaspStructureReviewPacket


def test_structure_review_service_prepare_then_finalize_accepts_host_reviews() -> None:
    context, store = _fixture()
    service, reviewers = _service(context, store)

    prepared = service.prepare(context.request)
    profiles = dict(context.resolved_request.resolved_requirements.agent_profile_by_role)
    reviews = {
        role: reviewer.review(prepared.preparation.packet, profiles[role])
        for role, reviewer in reviewers.items()
    }
    result = service.finalize(prepared.preparation_ref, reviews)

    assert prepared.preparation_ref.ref_type == "vasp_structure_review_preparation"
    assert prepared.preparation.packet.resolved_request == context.resolved_request
    assert result.review_receipt.outcome == StructureReviewOutcome.PASS
    assert result.execution_receipt_refs == prepared.preparation.execution_receipt_refs
    assert result.artifact_refs == prepared.preparation.artifact_refs
    assert Counter(store.write_types)["vasp_structure_review_preparation"] == 1
    assert Counter(store.resolve_types)["vasp_structure_review_preparation"] == 2


def test_structure_review_service_prepares_and_finalizes_complete_neb_path() -> None:
    context, store = _neb_fixture()
    service, reviewers = _service(context, store)

    prepared = service.prepare(context.request)
    packet = prepared.preparation.packet
    profiles = dict(context.resolved_request.resolved_requirements.agent_profile_by_role)
    reviews = {
        role: reviewer.review(packet, profiles[role]) for role, reviewer in reviewers.items()
    }
    result = service.finalize(prepared.preparation_ref, reviews)

    assert packet.neb_path_evidence == context.neb_path_evidence
    assert len(packet.path_evidence_bindings) == 1
    path_binding = packet.path_evidence_bindings[0]
    assert path_binding.object_type == "vasp_neb_path_evidence"
    assert path_binding.image_ids == ("00", "01", "02")
    assert (
        path_binding.sequence_semantic_sha256 == context.resolved_request.canonical_semantic_sha256
    )
    assert len(packet.render_backend_evidence) == 2
    assert len(packet.image_render_backend_evidence) == 6
    assert result.review_receipt.outcome == StructureReviewOutcome.PASS
    assert len(result.review_receipt.image_render_backend_evidence) == 6
    assert result.review_receipt.path_evidence_bindings == packet.path_evidence_bindings
    assert Counter(store.write_types)["render_backend_receipt"] == 8
    assert Counter(store.write_types)["vasp_neb_path_evidence"] == 1
    assert Counter(store.resolve_types)["vasp_neb_path_evidence"] == 1


def test_structure_review_service_blocks_missing_neb_image_before_reviewers() -> None:
    context, store = _neb_fixture(missing_image=("pyvista", "01"))
    service, reviewers = _service(context, store)

    with pytest.raises(
        StructureReviewServiceError,
        match="missing_image_render:pyvista:01",
    ):
        service.review(context.request)

    assert all(reviewer.packet_hashes == [] for reviewer in reviewers.values())
    assert "vasp_structure_review_preparation" not in store.write_types


def test_structure_review_service_blocks_missing_neb_path_evidence_before_reviewers() -> None:
    context, store = _neb_fixture(include_path_evidence=False)
    service, reviewers = _service(context, store)

    with pytest.raises(
        StructureReviewServiceError,
        match="NEB path evidence is required",
    ):
        service.review(context.request)

    assert all(reviewer.packet_hashes == [] for reviewer in reviewers.values())
    assert "vasp_structure_review_preparation" not in store.write_types


def test_structure_review_service_runs_three_reviewers_through_store_readback() -> None:
    context, store = _fixture()
    service, reviewers = _service(context, store)

    result = service.review(context.request)

    assert result.review_receipt.outcome == StructureReviewOutcome.PASS
    assert result.execution_receipt_refs == (
        DomainRef(ref_id="render-execution.fixture", ref_type="execution_receipt"),
    )
    assert result.artifact_refs == (
        DomainRef(ref_id="render-artifact.fixture", ref_type="artifact"),
    )
    assert result.review_receipt_ref.ref_type == "structure_review_receipt"
    assert {role: len(reviewer.packet_hashes) for role, reviewer in reviewers.items()} == {
        "visual_geometry_reviewer": 1,
        "vasp_task_family_reviewer": 1,
        "adversarial_consistency_reviewer": 1,
    }
    assert len({reviewer.packet_hashes[0] for reviewer in reviewers.values()}) == 1
    assert Counter(store.write_types)["render_backend_receipt"] == 2
    assert Counter(store.write_types)["reviewer_attestation"] == 3
    assert Counter(store.write_types)["agent_review_receipt"] == 3
    assert Counter(store.write_types)["structure_review_receipt"] == 1
    assert Counter(store.resolve_types)["render_backend_receipt"] == 2
    assert Counter(store.resolve_types)["reviewer_attestation"] == 3
    assert Counter(store.resolve_types)["agent_review_receipt"] == 3
    assert Counter(store.resolve_types)["structure_review_receipt"] == 1


def test_structure_review_service_fails_closed_on_tampered_readback() -> None:
    context, store = _fixture()
    store.tamper_type = "render_backend_receipt"
    service, _ = _service(context, store)

    with pytest.raises(StructureReviewServiceError, match="render_backend_receipt"):
        service.review(context.request)


def test_structure_review_service_fails_closed_on_tampered_final_receipt() -> None:
    context, store = _fixture()
    store.tamper_type = "structure_review_receipt"
    service, _ = _service(context, store)

    with pytest.raises(StructureReviewServiceError, match="structure_review_receipt"):
        service.review(context.request)


def test_structure_review_service_rejects_reviewer_role_or_packet_mismatch() -> None:
    context, store = _fixture()
    service, _ = _service(
        context,
        store,
        returned_role_by_expected={
            "visual_geometry_reviewer": "vasp_task_family_reviewer",
        },
    )

    with pytest.raises(StructureReviewServiceError, match="reviewer role mismatch"):
        service.review(context.request)


def test_untrusted_reviewer_authority_can_never_produce_pass() -> None:
    context, store = _fixture()
    service, _ = _service(context, store, trusted_authority=False)

    result = service.review(context.request)

    assert result.review_receipt.outcome == StructureReviewOutcome.HANDOFF_INCOMPLETE
    assert any(
        blocker.startswith("untrusted_reviewer_authority:")
        for blocker in result.review_receipt.blockers
    )
