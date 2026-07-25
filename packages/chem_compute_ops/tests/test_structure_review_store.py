from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import EngineFamily
from chem_compute_ops.structure_review_store import (
    Ed25519SigningIdentity,
    PersistentReviewerAuthorityResolver,
    PersistentStructureReviewRequirementResolver,
    ReviewerAuthorityPolicy,
    SignedStructureReviewStore,
    StructureReviewAuthorityPolicy,
    StructureReviewRetentionPolicy,
)
from pydantic import BaseModel, ConfigDict

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    EvidenceInvalidError,
    EvidenceUntrustedError,
    ObjectStoreNamespacePolicy,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    ReviewerAuthoritySnapshot,
    SideEffectLevel,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthoritySnapshot,
    StructureReviewRequest,
    build_local_metadata_store_profile,
    build_local_object_store_profile,
)
from chem_compute_ops import LocalArtifactStoreAdapter

_NOW = datetime(2026, 7, 25, 10, 0, tzinfo=UTC)


class _Evidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: str


class _TestProtector:
    prefix = b"test-dpapi-current-user:"

    def __init__(self) -> None:
        self.last_plaintext: bytes | None = None

    def protect(self, plaintext: bytes) -> bytes:
        self.last_plaintext = plaintext
        return self.prefix + bytes(value ^ 0xA5 for value in plaintext)

    def unprotect(self, protected: bytes) -> bytes:
        if not protected.startswith(self.prefix):
            raise ValueError("invalid protected payload")
        return bytes(value ^ 0xA5 for value in protected.removeprefix(self.prefix))


def test_ed25519_identity_round_trip_never_serializes_plain_private_key(
    tmp_path: Path,
) -> None:
    protector = _TestProtector()
    identity_path = tmp_path / "identity.json"

    created = Ed25519SigningIdentity.create(
        identity_path,
        protector=protector,
        clock=lambda: _NOW,
    )
    loaded = Ed25519SigningIdentity.load(identity_path, protector=protector)
    payload = b"signed structure review evidence"
    signature = created.sign(payload)

    assert loaded.key_id == created.key_id
    assert loaded.authority_ref == created.authority_ref
    assert loaded.verify(payload, signature) is True
    assert protector.last_plaintext is not None
    serialized = identity_path.read_text(encoding="utf-8")
    assert base64.b64encode(protector.last_plaintext).decode("ascii") not in serialized
    assert "protected_private_key_b64" in serialized


def test_signed_store_round_trip_is_immutable_and_rejects_tamper(
    tmp_path: Path,
) -> None:
    store, profile = _store(tmp_path)
    evidence = _Evidence(value="immutable")

    ref = store.write(
        content=evidence,
        object_type="test_evidence",
        schema_id="schema.test_evidence",
        schema_version="1.0.0",
        revision="1",
    )
    repeated_ref = store.write(
        content=evidence,
        object_type="test_evidence",
        schema_id="schema.test_evidence",
        schema_version="1.0.0",
        revision="1",
    )
    resolved = store.resolve(ref, "test_evidence", "1.0.0")
    signed = store.inspect(ref)

    assert repeated_ref == ref
    assert resolved.content == evidence
    assert signed.retention_class == "permanent"
    assert signed.retain_until is None
    object_path = _object_path(profile, signed.object_key, signed.content_sha256)
    object_path.write_bytes(b"tampered")

    with pytest.raises(EvidenceInvalidError, match="integrity"):
        store.resolve(ref, "test_evidence", "1.0.0")


def test_signed_store_rejects_a_different_signing_identity(tmp_path: Path) -> None:
    store, _ = _store(tmp_path)
    ref = store.write(
        content=_Evidence(value="authority-bound"),
        object_type="test_evidence",
        schema_id="schema.test_evidence",
        schema_version="1.0.0",
        revision="1",
    )
    other_identity = Ed25519SigningIdentity.create(
        tmp_path / "other-identity.json",
        protector=_TestProtector(),
        clock=lambda: _NOW,
    )
    untrusted_store, _ = _store(
        tmp_path,
        identity=other_identity,
        initialize=False,
    )

    with pytest.raises(EvidenceUntrustedError, match="signing identity"):
        untrusted_store.resolve(ref, "test_evidence", "1.0.0")


def test_artifact_retention_and_image_hash_are_signed(tmp_path: Path) -> None:
    store, _ = _store(tmp_path)
    content = b"\x89PNG\r\n\x1a\nfixture"
    image_ref = DomainRef(
        ref_id=f"rendered-view.fixture.{sha256(content).hexdigest()}",
        ref_type="rendered_view",
    )

    stored_ref = store.write_artifact(
        content=content,
        object_type="rendered_structure_image",
        media_type="image/png",
        retention_class="one_year",
        producer_ref="review.fixture",
        logical_ref=image_ref,
    )
    signed = store.inspect(stored_ref)
    image = store.resolve_image(stored_ref)

    assert stored_ref == image_ref
    assert signed.retention_class == "one_year"
    assert signed.retain_until == _NOW + timedelta(days=365)
    assert image.content == content
    assert image.content_sha256 == sha256(content).hexdigest()


def test_content_addressed_artifact_can_be_reused_by_another_review(
    tmp_path: Path,
) -> None:
    store, _ = _store(tmp_path)
    content = b"Si\n1.0\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n"

    first_ref = store.write_artifact(
        content=content,
        object_type="structure_review_input",
        media_type="text/x-vasp-poscar",
        retention_class="one_year",
        producer_ref="review.first",
    )
    reused_ref = store.write_artifact(
        content=content,
        object_type="structure_review_input",
        media_type="text/x-vasp-poscar",
        retention_class="one_year",
        producer_ref="review.second",
    )

    assert reused_ref == first_ref
    assert store.inspect(reused_ref).producer_ref == "review.first"


def test_artifact_ref_rejects_content_drift(tmp_path: Path) -> None:
    store, _ = _store(tmp_path)
    artifact_ref = DomainRef(
        ref_id="rendered-view.fixture.stable",
        ref_type="rendered_view",
    )
    store.write_artifact(
        content=b"first image",
        object_type="rendered_structure_image",
        media_type="image/png",
        retention_class="one_year",
        producer_ref="review.first",
        logical_ref=artifact_ref,
    )

    with pytest.raises(EvidenceInvalidError, match="metadata mismatch"):
        store.write_artifact(
            content=b"different image",
            object_type="rendered_structure_image",
            media_type="image/png",
            retention_class="one_year",
            producer_ref="review.second",
            logical_ref=artifact_ref,
        )


def test_persistent_requirement_and_reviewer_authorities_are_resolved(
    tmp_path: Path,
) -> None:
    store, _ = _store(tmp_path)
    requirement_policy = _requirement_policy(store.identity.authority_ref)
    requirement_resolver = PersistentStructureReviewRequirementResolver(
        policy=requirement_policy,
        store=store,
        clock=lambda: _NOW,
    )
    request = StructureReviewRequest(
        request_id="review.authority.fixture",
        engine_family=EngineFamily.VASP,
        invocation_kind="manual",
        review_subject_locator=str(tmp_path / "POSCAR"),
        caller_claims=(("task_family", "generic"),),
    )

    requirement = requirement_resolver.resolve(request)

    assert requirement.content.blockers == ()
    assert requirement.content.resolved_requirements.task_family == "generic"
    store.resolve(
        requirement.content.authority_snapshot_evidence.object_ref,
        "structure_review_authority_snapshot",
        "1.0.0",
    )

    role = "visual_geometry_reviewer"
    profile_ref = dict(requirement_policy.agent_profile_by_role)[role]
    attestation = ReviewerAttestation.issue(
        reviewer_role=role,
        issuer_authority_ref=store.identity.authority_ref,
        orchestration_run_ref="openai-response.fixture",
        agent_profile_ref=profile_ref,
        model_id="gpt-5.6-sol",
        provider_id="openai.responses",
        output_schema_version="chem_compute_ops.openai_structure_review_output.v1",
        context_policy_ref="packet-only.v1",
        prompt_protocol_sha256="a" * 64,
        review_packet_sha256="b" * 64,
        input_scope_sha256="c" * 64,
        finding_ids=(),
        outcome="pass",
        issued_at=_NOW,
        valid_until=_NOW + timedelta(days=30),
    )
    attestation_ref = store.write(
        content=attestation,
        object_type="reviewer_attestation",
        schema_id="schema.reviewer_attestation",
        schema_version="1.0.0",
        revision="1",
    )
    attestation_evidence = store.resolve(
        attestation_ref,
        "reviewer_attestation",
        "1.0.0",
    )
    reviewer_resolver = PersistentReviewerAuthorityResolver(
        policy=_reviewer_policy(
            store.identity.authority_ref,
            requirement_policy.agent_profile_by_role,
        ),
        store=store,
        clock=lambda: _NOW,
    )

    authority = reviewer_resolver.resolve(attestation_evidence)

    assert authority.content.decision == "trusted"
    assert authority.content.blockers == ()


def test_reviewer_authority_revocation_is_persisted(tmp_path: Path) -> None:
    store, _ = _store(tmp_path)
    requirement_policy = _requirement_policy(store.identity.authority_ref)
    role = "visual_geometry_reviewer"
    profile_ref = dict(requirement_policy.agent_profile_by_role)[role]
    attestation = ReviewerAttestation.issue(
        reviewer_role=role,
        issuer_authority_ref=store.identity.authority_ref,
        orchestration_run_ref="openai-response.revoked",
        agent_profile_ref=profile_ref,
        model_id="gpt-5.6-sol",
        provider_id="openai.responses",
        output_schema_version="chem_compute_ops.openai_structure_review_output.v1",
        context_policy_ref="packet-only.v1",
        prompt_protocol_sha256="a" * 64,
        review_packet_sha256="b" * 64,
        input_scope_sha256="c" * 64,
        finding_ids=(),
        outcome="pass",
        issued_at=_NOW,
        valid_until=_NOW + timedelta(days=30),
    )
    ref = store.write(
        content=attestation,
        object_type="reviewer_attestation",
        schema_id="schema.reviewer_attestation",
        schema_version="1.0.0",
        revision="1",
    )
    evidence = store.resolve(ref, "reviewer_attestation", "1.0.0")
    policy = _reviewer_policy(
        store.identity.authority_ref,
        requirement_policy.agent_profile_by_role,
    ).model_copy(update={"revoked_roles": (role,)})
    resolver = PersistentReviewerAuthorityResolver(
        policy=policy,
        store=store,
        clock=lambda: _NOW,
    )

    authority = resolver.resolve(evidence)

    assert authority.content.decision == "revoked"
    assert authority.content.blockers == ("reviewer_authority_revoked",)


def _store(
    tmp_path: Path,
    *,
    identity: Ed25519SigningIdentity | None = None,
    initialize: bool = True,
):
    identity = identity or Ed25519SigningIdentity.create(
        tmp_path / "identity.json",
        protector=_TestProtector(),
        clock=lambda: _NOW,
    )
    profile = build_local_object_store_profile(
        profile_id="structure-review-artifacts.fixture",
        base_path=str(tmp_path / "cas"),
        authorization_ref="authorization.task-0195.fixture",
        max_storage_mb=50,
    )
    metadata_profile = build_local_metadata_store_profile(
        profile_id="structure-review-metadata.fixture",
        database_path=str(tmp_path / "metadata.sqlite3"),
        authorization_ref="authorization.task-0195.fixture",
        max_storage_mb=10,
    )
    namespace = ObjectStoreNamespacePolicy(
        namespace_id="structure-review-fixture",
        allowed_prefixes=("objects/", "signatures/"),
        max_object_bytes=20_000_000,
    )
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="authorization.task-0195.fixture",
        approval_decision_ref="approval.task-0195.fixture",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile.profile_id],
        resource_limits={"storage_bytes": 50_000_000},
        target_environment="local",
        stop_conditions=["disposable test paths only"],
        expires_at=_NOW + timedelta(days=1),
    )
    model_types = {
        "test_evidence": _Evidence,
        "structure_review_authority_policy": StructureReviewAuthorityPolicy,
        "reviewer_authority_policy": ReviewerAuthorityPolicy,
        "structure_review_authority_snapshot": StructureReviewAuthoritySnapshot,
        "structure_review_authority_resolution_receipt": (
            StructureReviewAuthorityResolutionReceipt
        ),
        "reviewer_attestation": ReviewerAttestation,
        "reviewer_authority_snapshot": ReviewerAuthoritySnapshot,
        "reviewer_authority_resolution_receipt": ReviewerAuthorityResolutionReceipt,
    }
    store = SignedStructureReviewStore(
        artifact_store=LocalArtifactStoreAdapter(profile),
        object_store_profile=profile,
        namespace_policy=namespace,
        metadata_profile=metadata_profile,
        authorization_ticket=ticket,
        identity=identity,
        model_types=model_types,
        clock=lambda: _NOW,
        operator="Codex test",
        purpose="TASK-0195 disposable signed evidence validation",
        retention_policy=StructureReviewRetentionPolicy(raw_and_image_days=365),
    )
    if initialize:
        store.initialize()
    return store, profile


def _requirement_policy(authority_ref: DomainRef) -> StructureReviewAuthorityPolicy:
    roles = (
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    )
    return StructureReviewAuthorityPolicy(
        policy_id="structure-review-policy.fixture",
        issuer_authority_ref=authority_ref,
        task_graph_ref=DomainRef(ref_id="task-graph.manual", ref_type="task_graph"),
        modeling_decision_ref=DomainRef(
            ref_id="modeling-decision.manual-generic",
            ref_type="modeling_decision",
        ),
        parent_registry_ref=DomainRef(
            ref_id="parent-registry.local",
            ref_type="parent_registry",
        ),
        profile_registry_ref=DomainRef(
            ref_id="profile-registry.structure-review-v1",
            ref_type="profile_registry",
        ),
        task_family="generic",
        task_intent="manual periodic structure engineering review",
        atom_roles=(),
        engine_rule_profile_ref=DomainRef(
            ref_id="vasp.structure-review.rules.v1",
            ref_type="engine_rule_profile",
        ),
        render_profile_by_backend=(
            (
                "ovito-tachyon",
                DomainRef(
                    ref_id="vasp.structure-review.ovito-tachyon.v1",
                    ref_type="render_profile",
                ),
            ),
            (
                "ase-pyvista-vtk",
                DomainRef(
                    ref_id="vasp.structure-review.ase-pyvista-vtk.v1",
                    ref_type="render_profile",
                ),
            ),
        ),
        review_policy_ref=DomainRef(
            ref_id="vasp.structure-review.review-policy.v1",
            ref_type="review_policy",
        ),
        agent_profile_by_role=tuple(
            (
                role,
                DomainRef(
                    ref_id=f"openai.structure-review.{role}.v1",
                    ref_type="agent_profile",
                ),
            )
            for role in roles
        ),
        required_backend_ids=("ovito-tachyon", "ase-pyvista-vtk"),
        required_view_ids=("TOP", "SIDE-U", "SIDE-V", "OBLIQUE"),
        required_reviewer_roster=roles,
        expected_hashes=(),
        allow_warnings=False,
        consumer_resolver_profile_ref=DomainRef(
            ref_id="structure-review-resolver.local.v1",
            ref_type="resolver",
        ),
        consumer_issuer_authority_ref=authority_ref,
    )


def _reviewer_policy(
    authority_ref: DomainRef,
    profiles: tuple[tuple[str, DomainRef], ...],
) -> ReviewerAuthorityPolicy:
    return ReviewerAuthorityPolicy(
        policy_id="reviewer-authority-policy.fixture",
        issuer_authority_ref=authority_ref,
        agent_profile_by_role=profiles,
        model_id="gpt-5.6-sol",
        provider_id="openai.responses",
        output_schema_version="chem_compute_ops.openai_structure_review_output.v1",
        valid_from=_NOW - timedelta(minutes=1),
        valid_until=_NOW + timedelta(days=90),
        revoked_roles=(),
    )


def _object_path(profile, object_key: str, content_sha256: str) -> Path:
    base = Path(profile.base_uri.removeprefix("file://"))
    return (
        base
        / "structure-review-fixture"
        / "sha256"
        / content_sha256[:2]
        / content_sha256
        / Path(*object_key.split("/"))
    )
