from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import EngineFamily, GateStatus, Severity
from chem_compute_core.evidence_resolution import canonical_model_sha256
from pydantic import ValidationError

import chem_compute_core as core

FIXTURE_ROOT = Path(__file__).resolve().parents[3] / "fixtures" / "core" / "structure_review"
NOW = datetime(2026, 7, 24, 8, 0, tzinfo=UTC)


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))


def _ref(ref_id: str, ref_type: str) -> core.DomainRef:
    return core.DomainRef(ref_id=ref_id, ref_type=ref_type)


def _canonical_hash(payload: dict[str, object]) -> str:
    return sha256(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def _envelope(
    content: core.BaseModel,
    *,
    object_type: str,
    object_ref: str,
    schema_id: str | None = None,
) -> core.ResolvedEvidenceEnvelope:
    digest = canonical_model_sha256(content)
    manifest = sha256(f"manifest:{object_ref}:{digest}".encode()).hexdigest()
    ref = _ref(object_ref, object_type)
    resolver = _ref("resolver.structure-review.fixture.v1", "resolver_profile")
    issuer_authority = _ref("authority.structure-review.fixture.v1", "issuer_authority")
    read = core.TypedStorageReadReceipt.issue(
        storage_profile_ref=_ref("store.structure-review.fixture.v1", "storage_profile"),
        resolver_profile_ref=resolver,
        object_ref=ref,
        object_type=object_type,
        schema_id=schema_id or f"schema.{object_type}",
        schema_version="1.0.0",
        revision="rev-001",
        object_sha256=digest,
        manifest_sha256=manifest,
        issuer_authority_ref=issuer_authority,
        authority_snapshot_sha256="a" * 64,
        read_at=NOW,
        fresh_until=NOW + timedelta(days=1),
    )
    return core.ResolvedEvidenceEnvelope.issue(
        content=content,
        object_ref=ref,
        object_type=object_type,
        schema_id=schema_id or f"schema.{object_type}",
        schema_version="1.0.0",
        revision="rev-001",
        manifest_sha256=manifest,
        resolver_profile_ref=resolver,
        issuer_id="fixture.structure-review.issuer",
        issuer_authority_ref=issuer_authority,
        authority_snapshot_sha256="a" * 64,
        storage_read_receipt=read,
        resolved_at=NOW,
        fresh_until=NOW + timedelta(days=1),
    )


def _semantic() -> core.StructureSemantic:
    return core.StructureSemantic(
        periodic=True,
        pbc=(True, True, True),
        lattice=((2.0, -0.0, 0.0), (0.0, 2.0, 0.0), (0.0, 0.0, 12.0)),
        atom_order=("Ni", "O"),
        fractional_coordinates=((0.0, 0.0, 0.0), (0.5, 0.5, 1.2)),
        constraints=(("fixed", (0,)),),
        properties=(("charge", "0"), ("spin", "1")),
    )


def _request(*, caller_task_family: str = "adsorption") -> core.StructureReviewRequest:
    return core.StructureReviewRequest(
        request_id="structure-review-request.fixture.001",
        engine_family=EngineFamily.VASP,
        invocation_kind=core.StructureReviewInvocationKind.PRE_SUBMIT,
        review_subject_ref=_ref("structure.subject.001", "canonical_structure"),
        input_candidate_ref=_ref("vasp.input.001", "vasp_rendered_input"),
        raw_source_locators=("POSCAR",),
        caller_claims=(("task_family", caller_task_family),),
    )


def test_structure_review_request_accepts_only_a_complete_ordered_image_sequence() -> None:
    assert hasattr(core, "StructureReviewImageSource")
    image_sources = tuple(
        core.StructureReviewImageSource(
            image_id=image_id,
            role=role,
            raw_source_locator=f"{image_id}/POSCAR",
        )
        for image_id, role in (
            ("00", "initial"),
            ("01", "internal"),
            ("02", "final"),
        )
    )

    request = core.StructureReviewRequest(
        request_id="structure-review-request.neb.001",
        engine_family=EngineFamily.VASP,
        invocation_kind=core.StructureReviewInvocationKind.PRE_SUBMIT,
        review_subject_ref=_ref("vasp-neb-candidate.001", "vasp_input_candidate"),
        input_candidate_ref=_ref("vasp-neb-candidate.001", "vasp_input_candidate"),
        raw_source_locators=tuple(item.raw_source_locator for item in image_sources),
        image_sources=image_sources,
    )

    assert tuple(item.image_id for item in request.image_sources) == ("00", "01", "02")
    assert tuple(item.role.value for item in request.image_sources) == (
        "initial",
        "internal",
        "final",
    )

    with pytest.raises(ValidationError, match="continuous"):
        core.StructureReviewRequest(
            request_id="structure-review-request.neb.gap",
            engine_family=EngineFamily.VASP,
            invocation_kind=core.StructureReviewInvocationKind.MANUAL,
            image_sources=(
                image_sources[0],
                image_sources[1].model_copy(update={"image_id": "02"}),
                image_sources[2].model_copy(update={"image_id": "03"}),
            ),
        )

    with pytest.raises(ValidationError, match="role order"):
        core.StructureReviewRequest(
            request_id="structure-review-request.neb.roles",
            engine_family=EngineFamily.VASP,
            invocation_kind=core.StructureReviewInvocationKind.MANUAL,
            image_sources=(
                image_sources[0],
                image_sources[1].model_copy(update={"role": "final"}),
                image_sources[2].model_copy(update={"role": "internal"}),
            ),
        )

    with pytest.raises(ValidationError, match="raw source locator order"):
        core.StructureReviewRequest(
            request_id="structure-review-request.neb.locators",
            engine_family=EngineFamily.VASP,
            invocation_kind=core.StructureReviewInvocationKind.MANUAL,
            raw_source_locators=("00/POSCAR", "02/POSCAR", "01/POSCAR"),
            image_sources=image_sources,
        )


def _authority_snapshot() -> core.StructureReviewAuthoritySnapshot:
    fixture = _fixture("complete_pass.json")
    return core.StructureReviewAuthoritySnapshot(
        task_graph_ref=_ref("taskgraph.snapshot.001", "task_graph_snapshot"),
        modeling_decision_ref=_ref("modeling.snapshot.001", "modeling_decision_snapshot"),
        parent_registry_ref=_ref("parent.snapshot.001", "parent_structure_registry_snapshot"),
        profile_registry_ref=_ref("profile.snapshot.001", "profile_registry_snapshot"),
        task_family=str(fixture["task_family"]),
        task_intent=str(fixture["task_intent"]),
        parent_structure_ref=_ref("structure.parent.ni111", "canonical_structure"),
        atom_roles=(("adsorbate", (1,)), ("slab", (0,))),
        engine_rule_profile_ref=_ref("profile.rules.adsorption.v1", "structure_rule_profile"),
        render_profile_by_backend=(
            ("ovito", _ref("profile.render.ovito.v1", "structure_render_profile")),
            ("pyvista", _ref("profile.render.pyvista.v1", "structure_render_profile")),
        ),
        review_policy_ref=_ref("profile.review.strict.v1", "structure_review_policy"),
        agent_profile_by_role=(
            ("geometry", _ref("agent.geometry.v1", "agent_profile")),
            ("chemistry", _ref("agent.chemistry.v1", "agent_profile")),
            ("intent", _ref("agent.intent.v1", "agent_profile")),
        ),
        required_backend_ids=tuple(fixture["required_backend_ids"]),
        required_view_ids=tuple(fixture["required_view_ids"]),
        required_reviewer_roster=tuple(fixture["required_reviewer_roster"]),
        expected_hashes=(),
        allow_warnings=True,
        consumer_resolver_profile_ref=_ref(
            "resolver.structure-review.fixture.v1", "resolver_profile"
        ),
        consumer_issuer_authority_ref=_ref(
            "authority.structure-review.fixture.v1", "issuer_authority"
        ),
    )


def _authority(
    *, caller_task_family: str = "adsorption"
) -> tuple[
    core.StructureReviewRequest, core.ResolvedEvidenceEnvelope, core.ResolvedEvidenceEnvelope
]:
    request = _request(caller_task_family=caller_task_family)
    snapshot_evidence = _envelope(
        _authority_snapshot(),
        object_type="structure_review_authority_snapshot",
        object_ref="authority-snapshot.structure-review.001",
    )
    receipt = core.StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=NOW,
    )
    return (
        request,
        snapshot_evidence,
        _envelope(
            receipt,
            object_type="structure_review_authority_resolution_receipt",
            object_ref=receipt.receipt_id,
        ),
    )


def _resolved_request() -> core.ResolvedStructureReviewRequest:
    request, snapshot_evidence, authority_evidence = _authority()
    semantic = _semantic()
    return core.ResolvedStructureReviewRequest(
        request_id=request.request_id,
        request_sha256=canonical_model_sha256(request),
        invocation_kind=request.invocation_kind,
        engine_family=request.engine_family,
        review_subject_ref=_ref("structure.subject.001", "canonical_structure"),
        review_subject_sha256="2" * 64,
        input_candidate_ref=_ref("vasp.input.001", "vasp_rendered_input"),
        input_candidate_sha256="3" * 64,
        raw_source_bindings=(
            core.ArtifactDigestBinding(
                role="poscar",
                logical_path="POSCAR",
                media_type="text/plain",
                byte_size=128,
                sha256=str(_fixture("complete_pass.json")["raw_source_sha256"]),
            ),
        ),
        subject_manifest_sha256=str(_fixture("complete_pass.json")["subject_manifest_sha256"]),
        semantic=semantic,
        canonical_semantic_sha256=core.canonical_structure_semantic_sha256(semantic),
        authority_snapshot_evidence=snapshot_evidence,
        authority_resolution_evidence=authority_evidence,
        runtime_fingerprint_sha256="6" * 64,
    )


def _backend(backend_id: str, *, raw_hash: str | None = None) -> core.RenderBackendReceipt:
    requirements = _resolved_request().resolved_requirements
    profile = dict(requirements.render_profile_by_backend).get(
        backend_id,
        _ref(f"render-profile.{backend_id}.unexpected", "render_profile"),
    )
    views = tuple(
        core.RenderedViewArtifact(
            view_id=view_id,
            artifact_ref=_ref(f"artifact.{backend_id}.{view_id}", "artifact"),
            artifact_sha256="a" * 64,
            canonical_png_sha256="b" * 64,
            pixel_sha256="c" * 64,
            width=800,
            height=600,
            color_mode="RGBA",
            non_background_fraction=0.4,
        )
        for view_id in requirements.required_view_ids
    )
    return core.RenderBackendReceipt.issue(
        backend_id=backend_id,
        backend_version="1.0.0",
        parser_path_id=f"{backend_id}.vasp.raw",
        parser_version="1.0.0",
        renderer_id=f"{backend_id}.renderer",
        renderer_version="1.0.0",
        raw_input_sha256=raw_hash or "4" * 64,
        source_manifest_sha256="5" * 64,
        semantic_sha256=core.canonical_structure_semantic_sha256(_semantic()),
        render_profile_ref=profile,
        render_config_sha256="7" * 64,
        camera_manifest_sha256="8" * 64,
        scene_manifest_sha256="9" * 64,
        required_view_ids=requirements.required_view_ids,
        produced_views=views,
        started_at=NOW,
        completed_at=NOW + timedelta(seconds=1),
        exit_status="completed",
    )


def _backend_evidence(backend_id: str, **kwargs: object) -> core.ResolvedEvidenceEnvelope:
    backend = _backend(backend_id, **kwargs)
    return _envelope(
        backend,
        object_type="render_backend_receipt",
        object_ref=f"render-backend.{backend_id}.001",
    )


def _resolved_neb_request() -> core.ResolvedStructureReviewRequest:
    image_specs = (
        ("00", "initial", "1" * 64, 0.00),
        ("01", "internal", "2" * 64, 0.05),
        ("02", "final", "3" * 64, 0.10),
    )
    sources = tuple(
        core.StructureReviewImageSource(
            image_id=image_id,
            role=role,
            raw_source_locator=f"{image_id}/POSCAR",
            raw_source_ref=_ref(f"structure.neb.{image_id}", "structure_review_input"),
            expected_sha256=raw_sha256,
        )
        for image_id, role, raw_sha256, _ in image_specs
    )
    candidate_ref = _ref("vasp-neb-candidate.fixture.001", "vasp_input_candidate")
    request = core.StructureReviewRequest(
        request_id="structure-review-request.neb.fixture.001",
        engine_family=EngineFamily.VASP,
        invocation_kind=core.StructureReviewInvocationKind.PRE_SUBMIT,
        review_subject_ref=candidate_ref,
        input_candidate_ref=candidate_ref,
        raw_source_locators=tuple(item.raw_source_locator for item in sources),
        image_sources=sources,
    )
    snapshot = _authority_snapshot().model_copy(
        update={"task_family": "neb", "review_profile": "neb"}
    )
    snapshot_evidence = _envelope(
        snapshot,
        object_type="structure_review_authority_snapshot",
        object_ref="authority-snapshot.structure-review.neb.001",
    )
    authority = core.StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=NOW,
    )
    authority_evidence = _envelope(
        authority,
        object_type="structure_review_authority_resolution_receipt",
        object_ref=authority.receipt_id,
    )
    images = tuple(
        core.ResolvedStructureReviewImage(
            image_id=image_id,
            role=role,
            source_ref=source.raw_source_ref,
            raw_source_binding=core.ArtifactDigestBinding(
                role=f"neb_image:{image_id}:{role}",
                logical_path=source.raw_source_locator,
                media_type="text/x-vasp-poscar",
                byte_size=128,
                sha256=raw_sha256,
            ),
            semantic=_semantic().model_copy(
                update={
                    "fractional_coordinates": (
                        (0.0, 0.0, 0.0),
                        (0.5 + displacement, 0.5, 0.2),
                    )
                }
            ),
            semantic_sha256=core.canonical_structure_semantic_sha256(
                _semantic().model_copy(
                    update={
                        "fractional_coordinates": (
                            (0.0, 0.0, 0.0),
                            (0.5 + displacement, 0.5, 0.2),
                        )
                    }
                )
            ),
        )
        for (image_id, role, raw_sha256, displacement), source in zip(
            image_specs, sources, strict=True
        )
    )
    source_manifest_sha256 = core.canonical_structure_image_source_manifest_sha256(sources)
    return core.ResolvedStructureReviewRequest(
        request_id=request.request_id,
        request_sha256=canonical_model_sha256(request),
        invocation_kind=request.invocation_kind,
        engine_family=request.engine_family,
        review_subject_ref=candidate_ref,
        review_subject_sha256=source_manifest_sha256,
        input_candidate_ref=candidate_ref,
        input_candidate_sha256=source_manifest_sha256,
        raw_source_bindings=tuple(item.raw_source_binding for item in images),
        image_sequence=images,
        subject_manifest_sha256="d" * 64,
        semantic=images[0].semantic,
        canonical_semantic_sha256=core.canonical_structure_image_sequence_sha256(images),
        authority_snapshot_evidence=snapshot_evidence,
        authority_resolution_evidence=authority_evidence,
        runtime_fingerprint_sha256="6" * 64,
    )


def _neb_backend_receipt(
    backend_id: str,
    request: core.ResolvedStructureReviewRequest,
    *,
    image: core.ResolvedStructureReviewImage | None = None,
) -> core.RenderBackendReceipt:
    requirements = request.resolved_requirements
    image_label = "path" if image is None else image.image_id
    views = tuple(
        core.RenderedViewArtifact(
            view_id=view_id,
            artifact_ref=_ref(
                f"artifact.neb.{backend_id}.{image_label}.{view_id}",
                "artifact",
            ),
            artifact_sha256="a" * 64,
            canonical_png_sha256="b" * 64,
            pixel_sha256="c" * 64,
            width=1024,
            height=1024,
            color_mode="RGBA",
            non_background_fraction=0.4,
        )
        for view_id in requirements.required_view_ids
    )
    values: dict[str, object] = {
        "backend_id": backend_id,
        "backend_version": "1.0.0",
        "parser_path_id": f"{backend_id}.vasp.raw",
        "parser_version": "1.0.0",
        "renderer_id": f"{backend_id}.renderer",
        "renderer_version": "1.0.0",
        "raw_input_sha256": (
            request.review_subject_sha256 if image is None else image.raw_source_binding.sha256
        ),
        "source_manifest_sha256": request.subject_manifest_sha256,
        "semantic_sha256": (
            request.canonical_semantic_sha256 if image is None else image.semantic_sha256
        ),
        "render_profile_ref": dict(requirements.render_profile_by_backend)[backend_id],
        "render_config_sha256": "7" * 64,
        "camera_manifest_sha256": "8" * 64,
        "scene_manifest_sha256": "9" * 64,
        "required_view_ids": requirements.required_view_ids,
        "produced_views": views,
        "started_at": NOW,
        "completed_at": NOW + timedelta(seconds=1),
        "exit_status": "completed",
    }
    if image is None:
        values["covered_image_ids"] = tuple(item.image_id for item in request.image_sequence)
    else:
        values.update(image_id=image.image_id, image_role=image.role)
    return core.RenderBackendReceipt.issue(**values)


def _neb_path_evidence_binding(
    request: core.ResolvedStructureReviewRequest,
) -> core.StructureReviewPathEvidenceBinding:
    return core.StructureReviewPathEvidenceBinding(
        evidence_envelope_ref=_ref(
            f"resolved-evidence.{'9' * 64}",
            "resolved_evidence",
        ),
        evidence_envelope_sha256="9" * 64,
        object_ref=_ref(
            "vasp-neb-path-evidence.fixture.001",
            "vasp_neb_path_evidence",
        ),
        object_type="vasp_neb_path_evidence",
        schema_id="schema.vasp_neb_path_evidence",
        schema_version="1.0.0",
        content_sha256="8" * 64,
        image_ids=tuple(image.image_id for image in request.image_sequence),
        sequence_semantic_sha256=request.canonical_semantic_sha256,
        fresh_until=NOW + timedelta(hours=1),
    )


def _neb_reduction() -> core.StructureReviewReductionRequest:
    resolved = _resolved_neb_request()
    return _reduction().model_copy(
        update={
            "resolved_request": resolved,
            "render_backend_evidence": tuple(
                _envelope(
                    _neb_backend_receipt(backend_id, resolved),
                    object_type="render_backend_receipt",
                    object_ref=f"render-backend.neb.{backend_id}.path",
                )
                for backend_id in resolved.resolved_requirements.required_backend_ids
            ),
            "image_render_backend_evidence": tuple(
                _envelope(
                    _neb_backend_receipt(backend_id, resolved, image=image),
                    object_type="render_backend_receipt",
                    object_ref=f"render-backend.neb.{backend_id}.{image.image_id}",
                )
                for backend_id in resolved.resolved_requirements.required_backend_ids
                for image in resolved.image_sequence
            ),
            "path_evidence_bindings": (_neb_path_evidence_binding(resolved),),
        }
    )


def _reissue_backend_receipt(
    receipt: core.RenderBackendReceipt,
    **updates: object,
) -> core.RenderBackendReceipt:
    values = receipt.model_dump(
        mode="python",
        exclude={"receipt_id", "content_sha256", "render_package_sha256"},
    )
    values.update(updates)
    return core.RenderBackendReceipt.issue(**values)


def _finding(severity: Severity = Severity.HIGH) -> core.StructureReviewFinding:
    payload = dict(_fixture("high_finding_fail.json")["finding"])
    payload["severity"] = severity
    return core.StructureReviewFinding.issue(**payload)


def _reviewer(
    role: str,
    *,
    outcome: str = "pass",
    finding: core.StructureReviewFinding | None = None,
    snapshot_offset_hours: int = 0,
) -> tuple[core.ResolvedEvidenceEnvelope, core.ResolvedEvidenceEnvelope]:
    attestation = core.ReviewerAttestation.issue(
        reviewer_role=role,
        issuer_authority_ref=_ref("authority.reviewers.fixture", "issuer_authority"),
        orchestration_run_ref="orchestration.structure-review.001",
        agent_profile_ref=_ref(f"agent.{role}.v1", "agent_profile"),
        model_id="fixture-model",
        provider_id="fixture-provider",
        output_schema_version="1.0.0",
        context_policy_ref="packet-only-isolation.v1",
        prompt_protocol_sha256="e" * 64,
        review_packet_sha256="f" * 64,
        input_scope_sha256="0" * 64,
        finding_ids=(finding.finding_id,) if finding else (),
        outcome=outcome,
        issued_at=NOW,
    )
    review = core.AgentReviewReceipt(
        reviewer_role=role,
        review_packet_sha256="f" * 64,
        findings=(finding,) if finding else (),
        outcome=outcome,
        attestation=attestation,
    )
    attestation_evidence = _envelope(
        attestation,
        object_type="reviewer_attestation",
        object_ref=attestation.attestation_id,
    )
    snapshot_timezone = timezone(timedelta(hours=snapshot_offset_hours))
    authority_snapshot = core.ReviewerAuthoritySnapshot(
        issuer_authority_ref=attestation.issuer_authority_ref,
        orchestration_run_ref=attestation.orchestration_run_ref,
        reviewer_role=role,
        agent_profile_ref=attestation.agent_profile_ref,
        model_id=attestation.model_id,
        provider_id=attestation.provider_id,
        output_schema_version=attestation.output_schema_version,
        trusted=True,
        revoked=False,
        valid_from=(NOW - timedelta(minutes=1)).astimezone(snapshot_timezone),
        valid_until=(NOW + timedelta(hours=1)).astimezone(snapshot_timezone),
    )
    snapshot_evidence = _envelope(
        authority_snapshot,
        object_type="reviewer_authority_snapshot",
        object_ref=f"reviewer-authority-snapshot.{role}.001",
    )
    authority = core.ReviewerAuthorityResolutionReceipt.resolve(
        attestation_evidence=attestation_evidence,
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=NOW,
    )
    return (
        _envelope(review, object_type="agent_review_receipt", object_ref=f"review.{role}.001"),
        _envelope(
            authority,
            object_type="reviewer_authority_resolution_receipt",
            object_ref=authority.receipt_id,
        ),
    )


def _reduction(
    *,
    backend_ids: tuple[str, ...] = ("ovito", "pyvista"),
    reviewer_roles: tuple[str, ...] = ("geometry", "chemistry", "intent"),
    agent_outcome: tuple[str, str] | None = None,
    finding: core.StructureReviewFinding | None = None,
) -> core.StructureReviewReductionRequest:
    reviews = []
    authorities = []
    for role in reviewer_roles:
        outcome = agent_outcome[1] if agent_outcome and agent_outcome[0] == role else "pass"
        review, authority = _reviewer(
            role,
            outcome=outcome,
            finding=finding if role == "geometry" else None,
        )
        reviews.append(review)
        authorities.append(authority)
    return core.StructureReviewReductionRequest(
        resolved_request=_resolved_request(),
        render_backend_evidence=tuple(_backend_evidence(item) for item in backend_ids),
        deterministic_findings=(),
        agent_review_evidence=tuple(reviews),
        reviewer_authority_evidence=tuple(authorities),
        issued_at=NOW,
        valid_until=NOW + timedelta(days=7),
    )


def _context(receipt: core.StructureReviewReceipt) -> core.StructureReviewConsumptionContext:
    request = receipt.resolved_request
    return core.StructureReviewConsumptionContext(
        review_subject_sha256=request.review_subject_sha256,
        input_candidate_sha256=request.input_candidate_sha256,
        raw_source_bindings=request.raw_source_bindings,
        subject_manifest_sha256=request.subject_manifest_sha256,
        canonical_semantic_sha256=request.canonical_semantic_sha256,
        runtime_fingerprint_sha256=request.runtime_fingerprint_sha256,
        materialization_manifest_sha256=None,
        authority_resolution_evidence=request.authority_resolution_evidence,
        render_backend_evidence=receipt.render_backend_evidence,
        agent_review_evidence=receipt.agent_review_evidence,
        reviewer_authority_evidence=receipt.reviewer_authority_evidence,
        checked_at=NOW,
        allow_warnings=True,
    )


def _current_evidence(
    receipt: core.StructureReviewReceipt,
) -> core.StructureReviewCurrentEvidence:
    request = receipt.resolved_request
    return core.StructureReviewCurrentEvidence(
        review_subject_ref=request.review_subject_ref,
        review_subject_sha256=request.review_subject_sha256,
        input_candidate_ref=request.input_candidate_ref,
        input_candidate_sha256=request.input_candidate_sha256,
        raw_source_bindings=request.raw_source_bindings,
        subject_manifest_sha256=request.subject_manifest_sha256,
        canonical_semantic_sha256=request.canonical_semantic_sha256,
        runtime_fingerprint_sha256=request.runtime_fingerprint_sha256,
        materialization_manifest_sha256=request.materialization_manifest_sha256,
        authority_snapshot_evidence=request.authority_snapshot_evidence,
        authority_resolution_evidence=request.authority_resolution_evidence,
        render_backend_evidence=receipt.render_backend_evidence,
        image_render_backend_evidence=receipt.image_render_backend_evidence,
        path_evidence_bindings=receipt.path_evidence_bindings,
        agent_review_evidence=receipt.agent_review_evidence,
        reviewer_authority_evidence=receipt.reviewer_authority_evidence,
    )


def _consume(
    receipt: core.StructureReviewReceipt,
    current: core.StructureReviewCurrentEvidence,
    *,
    checked_at: datetime = NOW,
) -> core.StructureReviewConsumptionResult:
    envelope = _envelope(
        current,
        object_type="structure_review_current_evidence",
        object_ref="current-evidence.fixture.001",
    )

    class Resolver:
        def resolve(self, ref: core.DomainRef, expected_type: str, expected_version: str):
            assert ref == envelope.object_ref
            assert expected_type == "structure_review_current_evidence"
            return envelope

    request = core.StructureReviewConsumptionRequest(
        current_evidence_ref=envelope.object_ref,
        checked_at=checked_at,
    )
    return core.validate_structure_review_receipt(receipt, request, Resolver())


def test_fixtures_are_loaded_and_drive_complete_missing_high_and_stale_scenarios() -> None:
    complete = _fixture("complete_pass.json")
    missing = _fixture("missing_backend_blocked.json")
    high = _fixture("high_finding_fail.json")
    stale_fixture = _fixture("stale_receipt.json")

    passed = core.reduce_structure_review(_reduction())
    blocked = core.reduce_structure_review(
        _reduction(backend_ids=tuple(missing["provided_backend_ids"]))
    )
    failed = core.reduce_structure_review(_reduction(finding=_finding()))
    stale_current = _current_evidence(passed).model_copy(
        update={str(stale_fixture["changed_field"]): stale_fixture["replacement_sha256"]}
    )

    assert passed.outcome.value == complete["expected_outcome"]
    assert blocked.outcome.value == missing["expected_outcome"]
    assert missing["expected_blocker"] in blocked.blockers
    assert failed.outcome.value == high["expected_outcome"]
    assert (
        _consume(passed, stale_current).status.value
        == (stale_fixture["expected_consumption_status"])
    )


def test_requirement_authority_is_derived_from_typed_snapshot_and_claims_are_comparison_only() -> (
    None
):
    request, snapshot_evidence, authority_evidence = _authority(caller_task_family="bulk")
    authority = authority_evidence.content

    assert authority.resolved_requirements.task_family == "adsorption"
    assert "caller claim mismatch:task_family" in authority.blockers
    assert authority.authority_snapshot_evidence_ref == snapshot_evidence.envelope_ref
    with pytest.raises(TypeError):
        core.StructureReviewAuthorityResolutionReceipt.resolve(
            request=request,
            requirements=authority.resolved_requirements,
            resolver_id="caller",
            blockers=(),
            issued_at=NOW,
        )


def test_reviewer_authority_cannot_accept_caller_trust_decision_or_revocation_flags() -> None:
    review_evidence, authority_evidence = _reviewer("geometry")
    authority = authority_evidence.content

    assert authority.decision == "trusted"
    assert authority.reviewer_role == "geometry"
    with pytest.raises(TypeError):
        core.ReviewerAuthorityResolutionReceipt.resolve(
            attestation=review_evidence.content.attestation,
            decision="trusted",
            revoked=False,
            issued_at=NOW,
        )


def test_reviewer_authority_accepts_equivalent_nested_timezone_offsets() -> None:
    _review_evidence, authority_evidence = _reviewer(
        "geometry",
        snapshot_offset_hours=8,
    )

    assert authority_evidence.content.decision == "trusted"


def test_reducer_hash_normalizes_equivalent_nested_timezone_offsets() -> None:
    reduction = _reduction()
    reviews = []
    authorities = []
    for role in ("geometry", "chemistry", "intent"):
        review, authority = _reviewer(role, snapshot_offset_hours=8)
        reviews.append(review)
        authorities.append(authority)
    reduction = reduction.model_copy(
        update={
            "agent_review_evidence": tuple(reviews),
            "reviewer_authority_evidence": tuple(authorities),
        }
    )

    receipt = core.reduce_structure_review(reduction)

    assert receipt.outcome == core.StructureReviewOutcome.PASS
    assert core.StructureReviewReceipt.model_validate(receipt.model_dump(mode="python")) == receipt


def test_reducer_requires_typed_envelopes_and_rejects_raw_self_signed_receipts() -> None:
    payload = _reduction().model_dump(mode="python")
    payload["render_backend_evidence"] = (_backend("ovito"), _backend("pyvista"))
    with pytest.raises(ValidationError, match=r"ResolvedEvidenceEnvelope|evidence"):
        core.StructureReviewReductionRequest.model_validate(payload)


@pytest.mark.parametrize("severity", [Severity.HIGH, Severity.CRITICAL])
def test_high_or_critical_is_permanent_fail_and_has_no_closed_or_waiver_state(
    severity: Severity,
) -> None:
    finding = _finding(severity)
    receipt = core.reduce_structure_review(_reduction(finding=finding))

    assert finding.status_at_issue == "open"
    assert receipt.outcome == core.StructureReviewOutcome.FAIL
    with pytest.raises(ValidationError, match="extra"):
        core.StructureReviewFinding.model_validate(
            finding.model_dump(mode="python") | {"open": False}
        )


@pytest.mark.parametrize("outcome", ["fail", "block"])
def test_agent_fail_or_block_outcome_blocks_even_without_findings(outcome: str) -> None:
    receipt = core.reduce_structure_review(_reduction(agent_outcome=("geometry", outcome)))
    assert receipt.outcome == core.StructureReviewOutcome.FAIL
    assert f"agent_outcome:{outcome}:geometry" in receipt.blockers


@pytest.mark.parametrize(
    ("backend_ids", "reviewer_roles", "blocker"),
    [
        (("ovito",), ("geometry", "chemistry", "intent"), "missing_required_backend:pyvista"),
        (
            ("ovito", "pyvista", "pyvista"),
            ("geometry", "chemistry", "intent"),
            "duplicate_backend:pyvista",
        ),
        (
            ("ovito", "pyvista", "extra"),
            ("geometry", "chemistry", "intent"),
            "unexpected_backend:extra",
        ),
        (("ovito", "pyvista"), ("geometry", "chemistry"), "missing_required_reviewer:intent"),
        (
            ("ovito", "pyvista"),
            ("geometry", "chemistry", "intent", "intent"),
            "duplicate_reviewer:intent",
        ),
        (
            ("ovito", "pyvista"),
            ("geometry", "chemistry", "intent", "extra"),
            "unexpected_reviewer:extra",
        ),
    ],
)
def test_backend_and_reviewer_sets_are_exact(
    backend_ids: tuple[str, ...], reviewer_roles: tuple[str, ...], blocker: str
) -> None:
    receipt = core.reduce_structure_review(
        _reduction(backend_ids=backend_ids, reviewer_roles=reviewer_roles)
    )
    assert receipt.outcome == core.StructureReviewOutcome.HANDOFF_INCOMPLETE
    assert blocker in receipt.blockers


def test_neb_reducer_accepts_complete_ordered_per_image_dual_render_evidence() -> None:
    reduction = _neb_reduction()

    receipt = core.reduce_structure_review(reduction)

    assert receipt.outcome == core.StructureReviewOutcome.PASS
    assert receipt.path_evidence_bindings == reduction.path_evidence_bindings
    assert tuple(
        (item.content.backend_id, item.content.image_id)
        for item in receipt.image_render_backend_evidence
    ) == (
        ("ovito", "00"),
        ("ovito", "01"),
        ("ovito", "02"),
        ("pyvista", "00"),
        ("pyvista", "01"),
        ("pyvista", "02"),
    )


@pytest.mark.parametrize(
    ("mutation", "blocker"),
    [
        ("missing", "missing_path_evidence"),
        (
            "reordered",
            "path_evidence_image_order_mismatch:vasp_neb_path_evidence",
        ),
        (
            "semantic_drift",
            "path_evidence_semantic_mismatch:vasp_neb_path_evidence",
        ),
    ],
)
def test_neb_reducer_blocks_missing_or_drifting_path_evidence(
    mutation: str,
    blocker: str,
) -> None:
    reduction = _neb_reduction()
    binding = reduction.path_evidence_bindings[0]
    if mutation == "missing":
        bindings = ()
    elif mutation == "reordered":
        bindings = (binding.model_copy(update={"image_ids": ("00", "02", "01")}),)
    else:
        bindings = (binding.model_copy(update={"sequence_semantic_sha256": "7" * 64}),)

    receipt = core.reduce_structure_review(
        reduction.model_copy(update={"path_evidence_bindings": bindings})
    )

    assert receipt.outcome == core.StructureReviewOutcome.HANDOFF_INCOMPLETE
    assert blocker in receipt.blockers


@pytest.mark.parametrize(
    ("mutation", "blocker"),
    [
        ("missing", "missing_image_render:pyvista:01"),
        ("reordered", "image_render_order_mismatch:pyvista"),
        ("raw_drift", "image_render_raw_input_mismatch:pyvista:01"),
        ("semantic_drift", "image_render_semantic_mismatch:pyvista:01"),
    ],
)
def test_neb_reducer_blocks_incomplete_or_drifting_per_image_evidence(
    mutation: str,
    blocker: str,
) -> None:
    reduction = _neb_reduction()
    evidence = list(reduction.image_render_backend_evidence)
    if mutation == "missing":
        evidence.pop(4)
    elif mutation == "reordered":
        evidence[3], evidence[4] = evidence[4], evidence[3]
    else:
        original = evidence[4].content
        replacement = _reissue_backend_receipt(
            original,
            **(
                {"raw_input_sha256": "f" * 64}
                if mutation == "raw_drift"
                else {"semantic_sha256": "f" * 64}
            ),
        )
        evidence[4] = _envelope(
            replacement,
            object_type="render_backend_receipt",
            object_ref=f"render-backend.neb.pyvista.01.{mutation}",
        )

    receipt = core.reduce_structure_review(
        reduction.model_copy(update={"image_render_backend_evidence": tuple(evidence)})
    )

    assert receipt.outcome == core.StructureReviewOutcome.HANDOFF_INCOMPLETE
    assert blocker in receipt.blockers


def test_neb_consumer_binds_current_per_image_render_evidence() -> None:
    receipt = core.reduce_structure_review(_neb_reduction())
    current = _current_evidence(receipt)

    accepted = _consume(receipt, current)
    stale = _consume(
        receipt,
        current.model_copy(
            update={"image_render_backend_evidence": current.image_render_backend_evidence[:-1]}
        ),
    )

    assert accepted.status == core.StructureReviewConsumptionStatus.ACCEPTED
    assert stale.status == core.StructureReviewConsumptionStatus.STALE
    assert "image_render_backend_evidence_changed" in stale.blockers

    stale_path = _consume(
        receipt,
        current.model_copy(update={"path_evidence_bindings": ()}),
    )
    assert stale_path.status == core.StructureReviewConsumptionStatus.STALE
    assert "path_evidence_bindings_changed" in stale_path.blockers


@pytest.mark.parametrize(
    ("mode", "blocker"),
    [
        ("missing", "missing_required_reviewer_authority:intent"),
        ("duplicate", "duplicate_reviewer_authority:geometry"),
        ("extra", "unexpected_reviewer_authority:extra"),
    ],
)
def test_reviewer_authority_evidence_roster_is_exact(mode: str, blocker: str) -> None:
    reduction = _reduction()
    authorities = list(reduction.reviewer_authority_evidence)
    if mode == "missing":
        authorities = [item for item in authorities if item.content.reviewer_role != "intent"]
    elif mode == "duplicate":
        geometry = next(item for item in authorities if item.content.reviewer_role == "geometry")
        authorities.append(geometry)
    else:
        _, extra = _reviewer("extra")
        authorities.append(extra)

    receipt = core.reduce_structure_review(
        reduction.model_copy(update={"reviewer_authority_evidence": tuple(authorities)})
    )
    assert receipt.outcome == core.StructureReviewOutcome.HANDOFF_INCOMPLETE
    assert blocker in receipt.blockers


@pytest.mark.parametrize(
    ("mutation", "blocker"),
    [
        ("raw", "backend_raw_input_mismatch:ovito"),
        ("manifest", "backend_source_manifest_mismatch:ovito"),
        ("profile", "backend_render_profile_mismatch:ovito"),
    ],
)
def test_backend_raw_manifest_and_profile_drift_fail_closed(mutation: str, blocker: str) -> None:
    request = _resolved_request()
    backend = _backend("ovito")
    if mutation == "raw":
        backend = _backend("ovito", raw_hash="f" * 64)
    elif mutation == "manifest":
        values = backend.model_dump(
            mode="python", exclude={"receipt_id", "content_sha256", "render_package_sha256"}
        )
        values["source_manifest_sha256"] = "f" * 64
        backend = core.RenderBackendReceipt.issue(**values)
    else:
        values = backend.model_dump(
            mode="python", exclude={"receipt_id", "content_sha256", "render_package_sha256"}
        )
        values["render_profile_ref"] = _ref("profile.render.wrong.v1", "structure_render_profile")
        backend = core.RenderBackendReceipt.issue(**values)
    reduction = _reduction().model_copy(
        update={
            "resolved_request": request,
            "render_backend_evidence": (
                _envelope(
                    backend, object_type="render_backend_receipt", object_ref="render.ovito.drift"
                ),
                _backend_evidence("pyvista"),
            ),
        }
    )
    receipt = core.reduce_structure_review(reduction)
    assert receipt.outcome == core.StructureReviewOutcome.HANDOFF_INCOMPLETE
    assert blocker in receipt.blockers


def test_backend_package_hash_is_recomputed_and_tamper_rejected() -> None:
    backend = _backend("ovito")
    payload = backend.model_dump(mode="python")
    payload["render_package_sha256"] = "0" * 64
    payload["content_sha256"] = "0" * 64
    with pytest.raises(ValidationError, match="package hash"):
        core.RenderBackendReceipt.model_validate(payload)


def test_semantic_hash_quantizes_wraps_negative_zero_and_binds_pbc_constraints() -> None:
    base = _semantic()
    numerically_equivalent = base.model_copy(
        update={
            "lattice": ((2.0 + 4e-11, 0.0, 0.0), (0.0, 2.0, 0.0), (0.0, 0.0, 12.0)),
            "fractional_coordinates": ((1.0, -0.0, 0.0), (0.5, 0.5, 0.2 + 4e-11)),
        }
    )
    changed_pbc = base.model_copy(update={"pbc": (True, True, False)})
    changed_constraints = base.model_copy(update={"constraints": (("fixed", (1,)),)})

    assert core.canonical_structure_semantic_sha256(base) == (
        core.canonical_structure_semantic_sha256(numerically_equivalent)
    )
    assert core.canonical_structure_semantic_sha256(base) != (
        core.canonical_structure_semantic_sha256(changed_pbc)
    )
    assert core.canonical_structure_semantic_sha256(base) != (
        core.canonical_structure_semantic_sha256(changed_constraints)
    )
    for invalid in [
        {"lattice": ((1.0, 0.0),) * 3},
        {"fractional_coordinates": ((0.0, 0.0), (0.5, 0.5))},
        {"lattice": ((float("nan"), 0.0, 0.0),) * 3},
        {"fractional_coordinates": ((0.0, 0.0, 0.0), (float("inf"), 0.5, 0.2))},
    ]:
        with pytest.raises(ValidationError):
            core.StructureSemantic.model_validate(base.model_dump(mode="python") | invalid)


def test_finding_id_is_self_validating_and_conflicting_same_id_fails_closed() -> None:
    finding = _finding(Severity.LOW)
    with pytest.raises(ValidationError, match="finding ID"):
        core.StructureReviewFinding.model_validate(
            finding.model_dump(mode="python") | {"finding_id": "finding.forged"}
        )
    conflicting = core.StructureReviewFinding.issue(
        **(
            dict(_fixture("high_finding_fail.json")["finding"])
            | {"severity": Severity.LOW, "message": "Different content."}
        )
    )
    with pytest.raises(ValidationError, match="finding_id"):
        core.StructureReviewFinding.model_validate(
            conflicting.model_dump() | {"finding_id": finding.finding_id}
        )


@pytest.mark.parametrize(
    "field_name",
    [
        "raw_source_bindings",
        "subject_manifest_sha256",
        "runtime_fingerprint_sha256",
        "authority_resolution_evidence",
        "render_backend_evidence",
        "agent_review_evidence",
        "reviewer_authority_evidence",
    ],
)
def test_consumer_derives_stale_for_current_binding_or_evidence_drift(
    field_name: str,
) -> None:
    receipt = core.reduce_structure_review(_reduction())
    current = _current_evidence(receipt)
    if field_name == "raw_source_bindings":
        replacement: object = (
            current.raw_source_bindings[0].model_copy(update={"sha256": "f" * 64}),
        )
    elif field_name in {"subject_manifest_sha256", "runtime_fingerprint_sha256"}:
        replacement = "f" * 64
    else:
        values = getattr(current, field_name)
        if field_name in {
            "render_backend_evidence",
            "agent_review_evidence",
            "reviewer_authority_evidence",
        }:
            replacement = tuple(reversed(values))
        else:
            replacement = _envelope(
                values.content,
                object_type=values.object_type,
                object_ref=f"{values.object_ref.ref_id}.drift",
            )
    stale = _consume(receipt, current.model_copy(update={field_name: replacement}))
    assert stale.status == core.StructureReviewConsumptionStatus.STALE
    assert stale.gate.status == GateStatus.BLOCKED


def test_receipt_validator_recomputes_reducer_semantics_not_only_content_hash() -> None:
    receipt = core.reduce_structure_review(_reduction(finding=_finding()))
    payload = receipt.model_dump(mode="json")
    payload["outcome"] = "pass"
    payload["blockers"] = []
    hash_payload = dict(payload)
    hash_payload.pop("receipt_id")
    hash_payload.pop("content_sha256")
    digest = _canonical_hash(hash_payload)
    payload["content_sha256"] = digest
    payload["receipt_id"] = f"structure-review.{digest}"

    with pytest.raises(ValidationError, match="reducer semantics"):
        core.StructureReviewReceipt.model_validate(payload)


def test_p0_engineering_boundary_remains_mandatory() -> None:
    receipt = core.reduce_structure_review(_reduction())
    assert receipt.side_effect_level == core.SideEffectLevel.P0
    assert receipt.qualification_ceiling == core.ClaimEligibility.ENGINEERING_VALIDATION
    for field_name in (
        "execution_authorized",
        "materialization_permitted",
        "runner_dispatch_permitted",
        "scientific_success",
        "claim_release_performed",
        "capability_promotion_performed",
    ):
        payload = receipt.model_dump(mode="python") | {field_name: True}
        with pytest.raises(ValidationError):
            core.StructureReviewReceipt.model_validate(payload)


def test_authority_receipt_cannot_be_resigned_with_snapshot_contradicting_requirements() -> None:
    request, _, authority_evidence = _authority(caller_task_family="bulk")
    payload = authority_evidence.content.model_dump(mode="json")
    requirements = dict(payload["resolved_requirements"])
    requirements["task_family"] = "bulk"
    requirements_hash_payload = dict(requirements)
    requirements_hash_payload.pop("requirements_id")
    requirements_digest = _canonical_hash(requirements_hash_payload)
    requirements["requirements_id"] = f"structure-review-requirements.{requirements_digest}"
    payload["resolved_requirements"] = requirements
    payload["resolved_requirements_sha256"] = _canonical_hash(requirements)
    payload["blockers"] = []
    receipt_hash_payload = dict(payload)
    receipt_hash_payload.pop("receipt_id")
    receipt_hash_payload.pop("content_sha256")
    receipt_digest = _canonical_hash(receipt_hash_payload)
    payload["receipt_id"] = f"structure-review-authority.{receipt_digest}"
    payload["content_sha256"] = receipt_digest

    assert request.caller_claims == (("task_family", "bulk"),)
    with pytest.raises(ValidationError, match="snapshot-derived"):
        core.StructureReviewAuthorityResolutionReceipt.model_validate(payload)


def test_authority_resolution_derives_expected_hash_blockers_from_snapshot() -> None:
    snapshot_payload = _authority_snapshot().model_dump(mode="python")
    snapshot_payload["expected_hashes"] = (("raw_source_sha256", "4" * 64),)
    snapshot_payload["allow_warnings"] = True
    snapshot_payload["consumer_resolver_profile_ref"] = _ref(
        "resolver.structure-review.fixture.v1", "resolver_profile"
    )
    snapshot_payload["consumer_issuer_authority_ref"] = _ref(
        "authority.structure-review.fixture.v1", "issuer_authority"
    )
    snapshot = core.StructureReviewAuthoritySnapshot.model_validate(snapshot_payload)
    snapshot_evidence = _envelope(
        snapshot,
        object_type="structure_review_authority_snapshot",
        object_ref="authority-snapshot.expected-hashes.001",
    )
    request_payload = _request().model_dump(mode="python")
    request_payload["expected_hashes"] = (("raw_source_sha256", "f" * 64),)
    receipt = core.StructureReviewAuthorityResolutionReceipt.resolve(
        request=core.StructureReviewRequest.model_validate(request_payload),
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=NOW,
    )

    assert "caller expected hash mismatch:raw_source_sha256" in receipt.blockers
    assert receipt.resolved_requirements.expected_hashes == snapshot.expected_hashes


@pytest.mark.parametrize(
    ("field_name", "replacement"),
    [
        ("request_id", "structure-review-request.drift"),
        ("engine_family", EngineFamily.GAUSSIAN),
        ("invocation_kind", core.StructureReviewInvocationKind.MANUAL),
        ("review_subject_ref", _ref("structure.subject.drift", "canonical_structure")),
        ("input_candidate_ref", _ref("vasp.input.drift", "vasp_rendered_input")),
    ],
)
def test_resolved_request_rejects_authority_request_identity_drift(
    field_name: str, replacement: object
) -> None:
    payload = _resolved_request().model_dump(mode="python")
    payload[field_name] = replacement

    with pytest.raises(ValidationError, match=r"authority request .* binding mismatch"):
        core.ResolvedStructureReviewRequest.model_validate(payload)


def test_reviewer_authority_receipt_cannot_be_resigned_with_forged_decision() -> None:
    _, authority_evidence = _reviewer("geometry")
    payload = authority_evidence.content.model_dump(mode="json")
    payload["decision"] = "revoked"
    hash_payload = dict(payload)
    hash_payload.pop("receipt_id")
    hash_payload.pop("content_sha256")
    digest = _canonical_hash(hash_payload)
    payload["receipt_id"] = f"reviewer-authority.{digest}"
    payload["content_sha256"] = digest

    with pytest.raises(ValidationError, match="snapshot-derived"):
        core.ReviewerAuthorityResolutionReceipt.model_validate(payload)


@pytest.mark.parametrize("resolution", ["missing", "invalid", "untrusted"])
def test_consumer_classifies_independent_resolver_failures(resolution: str) -> None:
    receipt = core.reduce_structure_review(_reduction())
    request = core.StructureReviewConsumptionRequest(
        current_evidence_ref=_ref(
            "current-evidence.fixture.001", "structure_review_current_evidence"
        ),
        checked_at=NOW,
    )
    errors = {
        "missing": core.EvidenceNotFoundError("not found"),
        "invalid": core.EvidenceInvalidError("invalid"),
        "untrusted": core.EvidenceUntrustedError("untrusted"),
    }

    class FailingResolver:
        def resolve(self, ref: core.DomainRef, expected_type: str, expected_version: str):
            raise errors[resolution]

    result = core.validate_structure_review_receipt(receipt, request, FailingResolver())
    assert result.status.value == resolution
    assert result.gate.status == GateStatus.BLOCKED


def test_consumer_rejects_legacy_self_proving_context_without_resolver() -> None:
    receipt = core.reduce_structure_review(_reduction())
    with pytest.raises(TypeError):
        core.validate_structure_review_receipt(receipt, _context(receipt))


def test_receipt_validity_is_clamped_to_earliest_nested_evidence_expiry() -> None:
    reduction = _reduction()
    receipt = core.reduce_structure_review(reduction)
    reviewer_expiries = tuple(
        evidence.content.authority_snapshot_evidence.content.valid_until
        for evidence in receipt.reviewer_authority_evidence
    )
    all_expiries = (
        reduction.resolved_request.authority_snapshot_evidence.fresh_until,
        reduction.resolved_request.authority_resolution_evidence.fresh_until,
        *(item.fresh_until for item in reduction.render_backend_evidence),
        *(item.fresh_until for item in reduction.agent_review_evidence),
        *(item.fresh_until for item in reduction.reviewer_authority_evidence),
        *reviewer_expiries,
    )
    assert receipt.valid_until == min(all_expiries)


@pytest.mark.parametrize("mode", ["extra", "duplicate"])
def test_backend_produced_views_are_exact_set(mode: str) -> None:
    backend = _backend("ovito")
    values = backend.model_dump(
        mode="python", exclude={"receipt_id", "content_sha256", "render_package_sha256"}
    )
    produced = list(backend.produced_views)
    produced.append(
        produced[0]
        if mode == "duplicate"
        else produced[0].model_copy(update={"view_id": "unexpected"})
    )
    values["produced_views"] = tuple(produced)
    with pytest.raises(
        ValidationError,
        match=r"produced render view.*unique|produced view.*exact|required view",
    ):
        core.RenderBackendReceipt.issue(**values)


def test_wrapped_negative_sub_quantum_coordinate_normalizes_to_zero() -> None:
    zero = _semantic().model_copy(
        update={"fractional_coordinates": ((0.0, 0.0, 0.0), (0.5, 0.5, 0.2))}
    )
    negative_sub_quantum = zero.model_copy(
        update={"fractional_coordinates": ((-1e-12, -0.0, 0.0), (0.5, 0.5, 0.2))}
    )
    assert core.canonical_structure_semantic_sha256(negative_sub_quantum) == (
        core.canonical_structure_semantic_sha256(zero)
    )


@pytest.mark.parametrize(
    "fixture_name",
    [
        "complete_pass.json",
        "missing_backend_blocked.json",
        "high_finding_fail.json",
        "stale_receipt.json",
    ],
)
def test_fixture_is_full_model_validated_contract_replay(fixture_name: str) -> None:
    payload = _fixture(fixture_name)
    required_fields = {
        "schema_version",
        "authority_snapshot_evidence",
        "authority_resolution_evidence",
        "resolved_request",
        "render_backend_evidence",
        "agent_review_evidence",
        "reviewer_authority_evidence",
        "reducer_input",
        "consumer_current_evidence",
        "consumption_request",
        "expected",
    }
    assert required_fields <= payload.keys()
    replay = core.StructureReviewReplayDocument.model_validate(payload)
    receipt = core.reduce_structure_review(replay.reduction_request())

    class FixtureResolver:
        def resolve(self, ref: core.DomainRef, expected_type: str, expected_version: str):
            assert ref == replay.consumption_request.current_evidence_ref
            return replay.consumer_current_evidence

    result = core.validate_structure_review_receipt(
        receipt, replay.consumption_request, FixtureResolver()
    )
    assert receipt.outcome == replay.expected.outcome
    assert set(replay.expected.blockers) <= set(receipt.blockers)
    assert result.status == replay.expected.consumption_status


@pytest.mark.parametrize(
    ("field_name", "replacement", "message"),
    [
        ("outcome", "fail", "replay expected outcome mismatch"),
        (
            "consumption_status",
            "stale",
            "replay expected consumption status mismatch",
        ),
    ],
)
def test_replay_document_rejects_expected_result_drift(
    field_name: str, replacement: str, message: str
) -> None:
    payload = _fixture("complete_pass.json")
    payload["expected"][field_name] = replacement
    if field_name == "outcome":
        payload["expected_outcome"] = replacement
    else:
        payload["expected_consumption_status"] = replacement

    with pytest.raises(ValidationError, match=message):
        core.StructureReviewReplayDocument.model_validate(payload)
