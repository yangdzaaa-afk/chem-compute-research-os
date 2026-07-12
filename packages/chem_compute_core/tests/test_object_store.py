from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from chem_compute_core.contracts import ArtifactRole

from chem_compute_core import (
    AuthorizationTicketModel,
    ObjectStoreBackend,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    SideEffectLevel,
    build_local_object_store_profile,
    write_local_object_store_bytes,
)


def test_local_object_store_writes_content_addressed_receipt(tmp_path: Path) -> None:
    content = b"rendered gaussian input\n"
    digest = sha256(content).hexdigest()
    profile = build_local_object_store_profile(
        profile_id="object.local.sys-t0064",
        base_path=str(tmp_path / "objects"),
        authorization_ref="auth.sys-t0064-local-object-store-20260712",
        max_storage_mb=1,
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="mission-alpha",
        allowed_prefixes=("raw/",),
        max_object_bytes=1024,
    )

    receipt = write_local_object_store_bytes(
        ObjectStoreWriteRequest(
            profile=profile,
            namespace_policy=policy,
            object_key="raw/gaussian.com",
            content=content,
            media_type="chemical/x-gaussian-input",
            role=ArtifactRole.RENDERED_INPUT,
            producing_run_id="run.gaussian.alpha",
            authorization_ticket=_ticket(profile.profile_id, storage_bytes=1024),
            operator="yangz / Codex",
            purpose="SYS-T0064 local object store validation",
            idempotency_key="mission-alpha:raw/gaussian.com",
        )
    )

    assert receipt.status == ObjectStoreWriteStatus.STORED
    assert receipt.content_sha256 == digest
    assert receipt.artifact_receipt is not None
    assert receipt.artifact_receipt.artifact_id == f"artifact.sha256.{digest}"
    assert receipt.artifact_receipt.sha256 == digest
    assert receipt.artifact_receipt.byte_size == len(content)
    assert receipt.object_uri is not None
    assert Path(receipt.object_uri.removeprefix("file://")).read_bytes() == content
    assert receipt.shared_infrastructure_touched is False


def test_local_object_store_denies_namespace_escape(tmp_path: Path) -> None:
    profile = build_local_object_store_profile(
        profile_id="object.local.sys-t0064",
        base_path=str(tmp_path / "objects"),
        authorization_ref="auth.sys-t0064-local-object-store-20260712",
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="mission-alpha",
        allowed_prefixes=("raw/",),
        max_object_bytes=1024,
    )

    receipt = write_local_object_store_bytes(
        ObjectStoreWriteRequest(
            profile=profile,
            namespace_policy=policy,
            object_key="private/secret.out",
            content=b"not allowed",
            media_type="text/plain",
            role=ArtifactRole.RAW_OUTPUT,
            authorization_ticket=_ticket(profile.profile_id, storage_bytes=1024),
            operator="yangz / Codex",
            purpose="SYS-T0064 local object store validation",
            idempotency_key="mission-alpha:private/secret.out",
        )
    )

    assert receipt.status == ObjectStoreWriteStatus.DENIED
    assert receipt.artifact_receipt is None
    assert "object_key_prefix_not_allowed" in receipt.blockers
    assert not (tmp_path / "objects").exists()


def test_s3_object_store_write_is_denied_without_implementation_or_ticket() -> None:
    profile = ObjectStoreProfile(
        profile_id="object.local.sys-t0064",
        backend=ObjectStoreBackend.S3,
        base_uri="s3://chem-compute-prod/artifacts",
        authorization_ref="auth.sys-t0064-local-object-store-20260712",
        local_only=False,
        shared_infrastructure_allowed=True,
        persistent_write_scope="s3_object_store",
    )

    receipt = write_local_object_store_bytes(
        ObjectStoreWriteRequest(
            profile=profile,
            namespace_policy=ObjectStoreNamespacePolicy(
                namespace_id="mission-alpha",
                allowed_prefixes=("raw/",),
                max_object_bytes=1024,
            ),
            object_key="raw/OUTCAR",
            content=b"remote object store is not wired in SYS-T0064",
            media_type="text/plain",
            role=ArtifactRole.RAW_OUTPUT,
            authorization_ticket=None,
            operator="yangz / Codex",
            purpose="SYS-T0064 shared object store denial check",
            idempotency_key="mission-alpha:raw/OUTCAR",
        )
    )

    assert receipt.status == ObjectStoreWriteStatus.DENIED
    assert receipt.artifact_receipt is None
    assert "missing_authorization_ticket" in receipt.blockers
    assert "s3_adapter_not_implemented" in receipt.blockers
    assert receipt.shared_infrastructure_touched is False


def _ticket(profile_id: str, *, storage_bytes: int) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.sys-t0064.local-object-store",
        approval_decision_ref="approval.sys-t0064.local-object-store",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"storage_bytes": storage_bytes},
        target_environment="local",
        stop_conditions=["pytest temp object writes only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
