from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256

import pytest
from chem_compute_core.contracts import Severity
from chem_compute_ops.codex_host_structure_reviewer import (
    CODEX_HOST_PROVIDER_ID,
    CodexHostStructureReviewAssembler,
    CodexHostStructureReviewerError,
    CodexHostStructureReviewFinding,
    CodexHostStructureReviewOutput,
)
from pydantic import BaseModel, ConfigDict

from chem_compute_core import (
    DomainRef,
    RenderBackendReceipt,
    RenderedViewArtifact,
    canonical_model_sha256,
)

_NOW = datetime(2026, 7, 25, 8, 0, tzinfo=UTC)
_PNG = b"\x89PNG\r\n\x1a\ncodex-host-review-image"
_PNG_SHA256 = sha256(_PNG).hexdigest()
_ROLES = (
    "visual_geometry_reviewer",
    "vasp_task_family_reviewer",
    "adversarial_consistency_reviewer",
)


class _Envelope(BaseModel):
    model_config = ConfigDict(frozen=True)

    content: RenderBackendReceipt


class _Packet(BaseModel):
    model_config = ConfigDict(frozen=True)

    resolved_request: dict[str, str]
    render_backend_evidence: tuple[_Envelope, ...]
    deterministic_findings: tuple[object, ...] = ()


def test_codex_host_assembler_binds_three_role_outputs_to_packet_and_images() -> None:
    packet = _packet()
    assembler = _assembler()

    bundle = assembler.build_bundle(packet)
    reviews = assembler.assemble(
        packet,
        tuple(
            CodexHostStructureReviewOutput(reviewer_role=role, outcome="pass", findings=())
            for role in _ROLES
        ),
    )

    assert bundle.review_packet_sha256 == canonical_model_sha256(packet)
    assert bundle.model_id == "gpt-5.6-sol"
    assert bundle.provider_id == CODEX_HOST_PROVIDER_ID
    assert tuple(prompt.reviewer_role for prompt in bundle.reviewer_prompts) == _ROLES
    assert bundle.image_bindings[0].artifact_ref.ref_id == "artifact.review.TOP"
    assert bundle.image_bindings[0].artifact_sha256 == _PNG_SHA256
    assert set(reviews) == set(_ROLES)
    for role, receipt in reviews.items():
        assert receipt.reviewer_role == role
        assert receipt.review_packet_sha256 == bundle.review_packet_sha256
        assert receipt.attestation.model_id == "gpt-5.6-sol"
        assert receipt.attestation.provider_id == CODEX_HOST_PROVIDER_ID
        assert receipt.attestation.input_scope_sha256
        assert receipt.attestation.limitations


def test_codex_host_assembler_rejects_unbound_finding_evidence() -> None:
    packet = _packet()
    outputs = [
        CodexHostStructureReviewOutput(reviewer_role=role, outcome="pass", findings=())
        for role in _ROLES
    ]
    outputs[0] = CodexHostStructureReviewOutput(
        reviewer_role=_ROLES[0],
        outcome="fail",
        findings=(
            CodexHostStructureReviewFinding(
                rule_id="model.geometry.unbound",
                rule_version="1",
                category="geometry",
                severity=Severity.HIGH,
                message="The cited image is not in the prepared review packet.",
                evidence_refs=("artifact.not-in-packet",),
                view_ids=("TOP",),
            ),
        ),
    )

    with pytest.raises(CodexHostStructureReviewerError, match="unbound evidence ref"):
        _assembler().assemble(packet, tuple(outputs))


def _packet() -> _Packet:
    view = RenderedViewArtifact(
        view_id="TOP",
        artifact_ref=DomainRef(
            ref_id="artifact.review.TOP",
            ref_type="rendered_view_manifest",
        ),
        artifact_sha256=_PNG_SHA256,
        canonical_png_sha256="b" * 64,
        pixel_sha256="c" * 64,
        width=256,
        height=256,
        color_mode="RGBA",
        non_background_fraction=0.5,
    )
    receipt = RenderBackendReceipt.issue(
        backend_id="ovito-tachyon",
        backend_version="1.0.0",
        parser_path_id="ovito.vasp.raw",
        parser_version="3.15.5",
        renderer_id="ovito.tachyon",
        renderer_version="3.15.5",
        raw_input_sha256="d" * 64,
        source_manifest_sha256="e" * 64,
        semantic_sha256="f" * 64,
        render_profile_ref=DomainRef(
            ref_id="vasp.structure-review.ovito-tachyon.v1",
            ref_type="render_profile",
        ),
        render_config_sha256="1" * 64,
        camera_manifest_sha256="2" * 64,
        scene_manifest_sha256="3" * 64,
        required_view_ids=("TOP",),
        produced_views=(view,),
        started_at=_NOW,
        completed_at=_NOW,
        exit_status="completed",
    )
    return _Packet(
        resolved_request={"request_id": "review.test", "task_family": "generic"},
        render_backend_evidence=(_Envelope(content=receipt),),
    )


def _assembler() -> CodexHostStructureReviewAssembler:
    return CodexHostStructureReviewAssembler(
        model_id="gpt-5.6-sol",
        provider_id=CODEX_HOST_PROVIDER_ID,
        agent_profile_by_role={
            role: DomainRef(
                ref_id=f"codex-host.structure-review.{role}.v1",
                ref_type="agent_profile",
            )
            for role in _ROLES
        },
        issuer_authority_ref=DomainRef(
            ref_id="authority.structure-review.workstation.v1",
            ref_type="reviewer_authority",
        ),
        clock=lambda: _NOW,
    )
