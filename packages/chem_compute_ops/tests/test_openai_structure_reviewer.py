from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from typing import Any

import pytest
from chem_compute_core.contracts import Severity
from chem_compute_ops.openai_structure_reviewer import (
    OpenAIStructureReviewer,
    OpenAIStructureReviewerError,
    OpenAIStructureReviewFinding,
    OpenAIStructureReviewOutput,
    ResolvedReviewImage,
    build_openai_client,
    build_openai_structure_reviewers,
)
from pydantic import BaseModel, ConfigDict

from chem_compute_core import (
    DomainRef,
    RenderBackendReceipt,
    RenderedViewArtifact,
)

_NOW = datetime(2026, 7, 25, 8, 0, tzinfo=UTC)
_PNG = b"\x89PNG\r\n\x1a\nreview-image"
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


@dataclass
class _ImageResolver:
    content: bytes = _PNG

    def resolve(self, artifact_ref: DomainRef) -> ResolvedReviewImage:
        return ResolvedReviewImage.from_bytes(
            artifact_ref=artifact_ref,
            content=self.content,
            media_type="image/png",
        )


class _Responses:
    def __init__(self, outputs: list[object]) -> None:
        self._outputs = list(outputs)
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> object:
        self.calls.append(kwargs)
        output = self._outputs.pop(0)
        return SimpleNamespace(
            id=f"resp_{len(self.calls)}",
            status="completed",
            output_parsed=output,
            output=(),
            incomplete_details=None,
        )


class _Client:
    def __init__(self, outputs: list[object]) -> None:
        self.responses = _Responses(outputs)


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


def _profile(role: str) -> DomainRef:
    return DomainRef(ref_id=f"profile.structure-review.{role}.v1", ref_type="agent_profile")


def _output(role: str, *, outcome: str = "pass") -> OpenAIStructureReviewOutput:
    findings = ()
    if outcome == "fail":
        findings = (
            OpenAIStructureReviewFinding(
                rule_id="model.geometry.overlap",
                rule_version="1",
                category="geometry",
                severity=Severity.HIGH,
                message="Two sites appear to overlap in the TOP view.",
                evidence_refs=("artifact.review.TOP",),
                view_ids=("TOP",),
            ),
        )
    return OpenAIStructureReviewOutput(
        reviewer_role=role,
        outcome=outcome,
        findings=findings,
        limitations=("visual evidence does not establish scientific success",),
    )


def _reviewer(
    role: str,
    output: object,
    *,
    image_resolver: _ImageResolver | None = None,
) -> tuple[OpenAIStructureReviewer, _Client]:
    client = _Client([output])
    reviewer = OpenAIStructureReviewer(
        reviewer_role=role,
        client=client,
        model_id="gpt-5.6-sol",
        provider_id="openai.responses",
        agent_profile_ref=_profile(role),
        issuer_authority_ref=DomainRef(
            ref_id="authority.structure-review.workstation.v1",
            ref_type="reviewer_authority",
        ),
        image_resolver=image_resolver or _ImageResolver(),
        clock=lambda: _NOW,
    )
    return reviewer, client


def test_openai_reviewer_uses_stateless_strict_multimodal_response() -> None:
    role = _ROLES[0]
    reviewer, client = _reviewer(role, _output(role, outcome="fail"))

    receipt = reviewer.review(_packet(), _profile(role))

    assert receipt.reviewer_role == role
    assert receipt.outcome == "fail"
    assert receipt.findings[0].severity == Severity.HIGH
    assert receipt.attestation.model_id == "gpt-5.6-sol"
    assert receipt.attestation.provider_id == "openai.responses"
    assert receipt.attestation.context_policy_ref == "packet-only.v1"
    assert receipt.attestation.review_packet_sha256 == receipt.review_packet_sha256
    assert receipt.attestation.finding_ids == (receipt.findings[0].finding_id,)

    assert len(client.responses.calls) == 1
    call = client.responses.calls[0]
    assert call["model"] == "gpt-5.6-sol"
    assert call["store"] is False
    assert call["text_format"] is OpenAIStructureReviewOutput
    assert call["reasoning"] == {"effort": "high"}
    assert "tools" not in call
    assert "previous_response_id" not in call
    image_parts = [
        part
        for message in call["input"]
        for part in message["content"]
        if part["type"] == "input_image"
    ]
    assert len(image_parts) == 1
    assert image_parts[0]["detail"] == "original"
    assert image_parts[0]["image_url"].startswith("data:image/png;base64,")


def test_three_reviewers_make_independent_role_bound_calls() -> None:
    client = _Client([_output(role) for role in _ROLES])
    profiles = {role: _profile(role) for role in _ROLES}
    reviewers = build_openai_structure_reviewers(
        client=client,
        model_id="gpt-5.6-sol",
        provider_id="openai.responses",
        agent_profile_by_role=profiles,
        issuer_authority_ref=DomainRef(
            ref_id="authority.structure-review.workstation.v1",
            ref_type="reviewer_authority",
        ),
        image_resolver=_ImageResolver(),
        clock=lambda: _NOW,
    )

    receipts = [reviewers[role].review(_packet(), profiles[role]) for role in _ROLES]

    assert tuple(reviewers) == _ROLES
    assert tuple(receipt.reviewer_role for receipt in receipts) == _ROLES
    assert len(client.responses.calls) == 3
    assert all("previous_response_id" not in call for call in client.responses.calls)
    user_texts = [call["input"][1]["content"][0]["text"] for call in client.responses.calls]
    assert all(role in text for role, text in zip(_ROLES, user_texts, strict=True))


@pytest.mark.parametrize(
    ("output", "match"),
    [
        (None, "did not return parsed output"),
        (
            {
                "reviewer_role": _ROLES[0],
                "outcome": "pass",
                "findings": [],
                "limitations": [],
                "unexpected": "not allowed",
            },
            "schema validation failed",
        ),
        (_output(_ROLES[1]), "reviewer role mismatch"),
    ],
)
def test_openai_reviewer_fails_closed_on_refusal_schema_or_role_drift(
    output: object,
    match: str,
) -> None:
    reviewer, _ = _reviewer(_ROLES[0], output)

    with pytest.raises(OpenAIStructureReviewerError, match=match):
        reviewer.review(_packet(), _profile(_ROLES[0]))


def test_openai_reviewer_fails_closed_on_resolved_image_hash_mismatch() -> None:
    reviewer, _ = _reviewer(
        _ROLES[0],
        _output(_ROLES[0]),
        image_resolver=_ImageResolver(content=b"different-image"),
    )

    with pytest.raises(OpenAIStructureReviewerError, match="image hash mismatch"):
        reviewer.review(_packet(), _profile(_ROLES[0]))


def test_openai_reviewer_rejects_unbound_finding_evidence() -> None:
    output = OpenAIStructureReviewOutput(
        reviewer_role=_ROLES[0],
        outcome="fail",
        findings=(
            OpenAIStructureReviewFinding(
                rule_id="model.geometry.unbound",
                rule_version="1",
                category="geometry",
                severity=Severity.HIGH,
                message="Unbound evidence must not enter the receipt.",
                evidence_refs=("artifact.not-in-packet",),
                view_ids=("TOP",),
            ),
        ),
    )
    reviewer, _ = _reviewer(_ROLES[0], output)

    with pytest.raises(OpenAIStructureReviewerError, match="unbound evidence ref"):
        reviewer.review(_packet(), _profile(_ROLES[0]))


def test_openai_client_requires_dedicated_api_key_before_import_or_network() -> None:
    with pytest.raises(OpenAIStructureReviewerError, match="API key is missing"):
        build_openai_client(api_key="")
