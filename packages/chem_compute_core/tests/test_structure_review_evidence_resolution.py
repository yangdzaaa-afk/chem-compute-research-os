from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import get_type_hints

import pytest
from chem_compute_core.evidence_resolution import canonical_model_sha256
from pydantic import BaseModel, ConfigDict, ValidationError

from chem_compute_core import (
    DomainRef,
    ResolvedEvidenceEnvelope,
    StructureReviewEvidenceResolver,
    TypedStorageReadReceipt,
)

NOW = datetime(2026, 7, 24, 8, 0, tzinfo=UTC)


class ExampleEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    value: str


class MutableNestedEvidence(BaseModel):
    values: list[str]


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _read_receipt(
    *, content_sha256: str, manifest_sha256: str, object_ref: DomainRef | None = None
) -> TypedStorageReadReceipt:
    return TypedStorageReadReceipt.issue(
        storage_profile_ref=_ref("store.evidence.fixture.v1", "storage_profile"),
        resolver_profile_ref=_ref("resolver.evidence.fixture.v1", "resolver_profile"),
        object_ref=object_ref or _ref("evidence.example.001", "example_evidence"),
        object_type="example_evidence",
        schema_id="schema.example_evidence",
        schema_version="1.0.0",
        revision="rev-001",
        object_sha256=content_sha256,
        manifest_sha256=manifest_sha256,
        issuer_authority_ref=_ref("authority.evidence.fixture", "issuer_authority"),
        authority_snapshot_sha256="c" * 64,
        read_at=NOW,
        fresh_until=NOW + timedelta(hours=1),
    )


def _envelope() -> ResolvedEvidenceEnvelope[ExampleEvidence]:
    content = ExampleEvidence(evidence_id="example.001", value="trusted")
    digest = canonical_model_sha256(content)
    manifest_digest = "b" * 64
    return ResolvedEvidenceEnvelope[ExampleEvidence].issue(
        content=content,
        object_ref=_ref("evidence.example.001", "example_evidence"),
        object_type="example_evidence",
        schema_id="schema.example_evidence",
        schema_version="1.0.0",
        revision="rev-001",
        manifest_sha256=manifest_digest,
        resolver_profile_ref=_ref("resolver.evidence.fixture.v1", "resolver_profile"),
        issuer_id="structure-review.fixture.issuer",
        issuer_authority_ref=_ref("authority.evidence.fixture", "issuer_authority"),
        authority_snapshot_sha256="c" * 64,
        storage_read_receipt=_read_receipt(
            content_sha256=digest,
            manifest_sha256=manifest_digest,
        ),
        resolved_at=NOW,
        fresh_until=NOW + timedelta(hours=1),
    )


def test_storage_read_and_envelope_are_content_addressed_and_export_resolver_port() -> None:
    envelope = _envelope()

    assert envelope.envelope_ref.ref_id == f"resolved-evidence.{envelope.envelope_sha256}"
    assert envelope.storage_read_receipt.receipt_ref.ref_id.startswith("storage-read.")
    assert envelope == ResolvedEvidenceEnvelope[ExampleEvidence].model_validate_json(
        envelope.model_dump_json()
    )
    assert (
        get_type_hints(StructureReviewEvidenceResolver.resolve)["return"]
        == ResolvedEvidenceEnvelope[BaseModel]
    )
    with pytest.raises(ValidationError, match="extra"):
        ResolvedEvidenceEnvelope[ExampleEvidence].model_validate(
            envelope.model_dump(mode="python") | {"unexpected": True}
        )


@pytest.mark.parametrize(
    ("field_name", "replacement", "message"),
    [
        ("object_type", "wrong_type", "object type"),
        ("schema_version", "2.0.0", "schema version"),
        ("revision", "rev-002", "revision"),
        ("content_sha256", "d" * 64, "content hash"),
        ("manifest_sha256", "e" * 64, "manifest hash"),
        ("issuer_authority_ref", _ref("", "issuer_authority"), "issuer authority"),
        ("authority_snapshot_sha256", "f" * 64, "authority snapshot"),
    ],
)
def test_envelope_rejects_type_revision_digest_and_authority_drift(
    field_name: str,
    replacement: object,
    message: str,
) -> None:
    payload = _envelope().model_dump(mode="python")
    payload[field_name] = replacement

    with pytest.raises(ValidationError, match=message):
        ResolvedEvidenceEnvelope[ExampleEvidence].model_validate(payload)


def test_envelope_rejects_wrong_ref_schema_read_receipt_and_expired_freshness() -> None:
    envelope = _envelope()
    mutations = [
        ("object_ref", _ref("evidence.other", "example_evidence"), "object ref"),
        ("schema_id", "schema.other", "schema"),
        ("resolved_at", NOW + timedelta(hours=2), "freshness"),
    ]
    for field_name, replacement, message in mutations:
        payload = envelope.model_dump(mode="python")
        payload[field_name] = replacement
        with pytest.raises(ValidationError, match=message):
            ResolvedEvidenceEnvelope[ExampleEvidence].model_validate(payload)

    payload = envelope.model_dump(mode="python")
    payload["storage_read_receipt"]["object_sha256"] = "d" * 64
    with pytest.raises(ValidationError, match="content hash"):
        ResolvedEvidenceEnvelope[ExampleEvidence].model_validate(payload)


def test_nested_mutation_is_rejected_when_envelope_crosses_trust_boundary() -> None:
    content = MutableNestedEvidence(values=["trusted"])
    digest = canonical_model_sha256(content)
    envelope = ResolvedEvidenceEnvelope[MutableNestedEvidence].issue(
        content=content,
        object_ref=_ref("evidence.mutable.001", "mutable_evidence"),
        object_type="mutable_evidence",
        schema_id="schema.mutable_evidence",
        schema_version="1.0.0",
        revision="rev-001",
        manifest_sha256="b" * 64,
        resolver_profile_ref=_ref("resolver.evidence.fixture.v1", "resolver_profile"),
        issuer_id="issuer.fixture",
        issuer_authority_ref=_ref("authority.evidence.fixture", "issuer_authority"),
        authority_snapshot_sha256="c" * 64,
        storage_read_receipt=TypedStorageReadReceipt.issue(
            storage_profile_ref=_ref("store.evidence.fixture.v1", "storage_profile"),
            resolver_profile_ref=_ref("resolver.evidence.fixture.v1", "resolver_profile"),
            object_ref=_ref("evidence.mutable.001", "mutable_evidence"),
            object_type="mutable_evidence",
            schema_id="schema.mutable_evidence",
            schema_version="1.0.0",
            revision="rev-001",
            object_sha256=digest,
            manifest_sha256="b" * 64,
            issuer_authority_ref=_ref("authority.evidence.fixture", "issuer_authority"),
            authority_snapshot_sha256="c" * 64,
            read_at=NOW,
            fresh_until=NOW + timedelta(hours=1),
        ),
        resolved_at=NOW,
        fresh_until=NOW + timedelta(hours=1),
    )

    envelope.content.values.append("tampered")
    with pytest.raises(ValidationError, match="content hash"):
        ResolvedEvidenceEnvelope[MutableNestedEvidence].model_validate(
            envelope.model_dump(mode="python")
        )
