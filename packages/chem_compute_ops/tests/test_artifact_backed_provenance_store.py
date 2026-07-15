from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    ObjectStoreNamespacePolicy,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    ProvenanceGraph,
    ProvenanceGraphEdge,
    ProvenanceGraphNode,
    ProvenanceGraphReadRequest,
    ProvenanceGraphStorageRef,
    ProvenanceGraphWriteRequest,
    ProvenanceNodeRole,
    ProvenanceRelation,
    ProvenanceStore,
    ProvenanceStoreIntegrityError,
    SideEffectLevel,
    build_local_object_store_profile,
    canonical_provenance_graph_bytes,
)
from chem_compute_ops import (
    ArtifactBackedProvenanceStore,
    LocalArtifactStoreAdapter,
)


def test_artifact_backed_provenance_store_round_trip_reconstructs_result_package(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = ArtifactBackedProvenanceStore(
        artifact_store=LocalArtifactStoreAdapter(profile),
        profile=profile,
        namespace_policy=_policy(),
    )
    request = _write_request(profile.profile_id)

    stored = adapter.write(request)

    assert isinstance(adapter, ProvenanceStore)
    assert stored.status == ObjectStoreWriteStatus.STORED
    assert stored.storage_ref is not None
    assert stored.storage_ref.graph_id == request.graph.graph_id
    assert stored.storage_ref.content_sha256 == stored.graph_sha256
    assert stored.artifact_store_receipt.shared_infrastructure_touched is False

    secure_retry = adapter.write(
        request.model_copy(
            update={
                "expected_existing_manifest_sha256": (
                    stored.storage_ref.manifest_sha256
                )
            }
        )
    )
    loaded = adapter.read(
        ProvenanceGraphReadRequest(storage_ref=stored.storage_ref)
    )

    assert secure_retry.storage_ref == stored.storage_ref
    assert canonical_provenance_graph_bytes(loaded.graph) == (
        canonical_provenance_graph_bytes(request.graph)
    )
    assert loaded.result_lineage.result_package.result_package_id == "result.pkg.ops.001"
    assert loaded.result_lineage.output_refs == (
        _ref("artifact.output.ops.001", "artifact"),
    )
    assert loaded.integrity_verified is True
    assert loaded.artifact_store_receipt.integrity_verified is True
    assert loaded.artifact_store_receipt.shared_infrastructure_touched is False


def test_artifact_backed_provenance_store_denies_unauthorized_write(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = ArtifactBackedProvenanceStore(
        artifact_store=LocalArtifactStoreAdapter(profile),
        profile=profile,
        namespace_policy=_policy(),
    )
    request = _write_request(profile.profile_id).model_copy(
        update={"authorization_ticket": None}
    )

    denied = adapter.write(request)

    assert denied.status == ObjectStoreWriteStatus.DENIED
    assert denied.storage_ref is None
    assert "missing_authorization_ticket" in denied.blockers
    assert not (tmp_path / "provenance-artifacts").exists()


def test_artifact_backed_provenance_store_rejects_forged_object_key(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    adapter = ArtifactBackedProvenanceStore(
        artifact_store=LocalArtifactStoreAdapter(profile),
        profile=profile,
        namespace_policy=_policy(),
    )
    stored = adapter.write(_write_request(profile.profile_id))
    assert stored.storage_ref is not None
    forged_ref = stored.storage_ref.model_copy(
        update={"object_key": "provenance/forged.json"}
    )
    forged_request = ProvenanceGraphReadRequest(
        storage_ref=stored.storage_ref
    ).model_copy(update={"storage_ref": forged_ref})

    with pytest.raises(ProvenanceStoreIntegrityError, match="object key integrity"):
        adapter.read(forged_request)


@pytest.mark.parametrize(
    ("media_type", "role", "message"),
    [
        ("application/json", "provenance_graph", "media type integrity"),
        (
            "application/vnd.chem-compute.provenance-graph+json",
            "other",
            "role integrity",
        ),
    ],
)
def test_artifact_backed_provenance_store_rejects_wrong_artifact_identity(
    tmp_path: Path,
    media_type: str,
    role: str,
    message: str,
) -> None:
    profile = _profile(tmp_path)
    policy = _policy()
    artifact_store = LocalArtifactStoreAdapter(profile)
    content = canonical_provenance_graph_bytes(_graph())
    content_sha256 = sha256(content).hexdigest()
    artifact_receipt = artifact_store.write(
        ObjectStoreWriteRequest(
            profile=profile,
            namespace_policy=policy,
            object_key=f"provenance/{content_sha256}.json",
            content=content,
            media_type=media_type,
            role=role,
            producer_ref="test.direct-artifact-write",
            producing_run_id="run.prom-t0006.direct-artifact-write",
            authorization_ticket=_ticket(profile.profile_id),
            operator="codex",
            purpose="prove provenance artifact identity checks",
            idempotency_key=f"wrong-artifact-identity:{media_type}:{role}",
        )
    )
    assert artifact_receipt.manifest_sha256 is not None
    storage_ref = ProvenanceGraphStorageRef(
        graph_id="provenance.graph.ops.001",
        profile_id=profile.profile_id,
        namespace_id=policy.namespace_id,
        object_key=artifact_receipt.object_key,
        content_sha256=artifact_receipt.content_sha256,
        manifest_sha256=artifact_receipt.manifest_sha256,
    )
    adapter = ArtifactBackedProvenanceStore(
        artifact_store=artifact_store,
        profile=profile,
        namespace_policy=policy,
    )

    with pytest.raises(ProvenanceStoreIntegrityError, match=message):
        adapter.read(ProvenanceGraphReadRequest(storage_ref=storage_ref))


@pytest.mark.parametrize(
    ("field_name", "forged_value", "message"),
    [
        ("profile_id", "artifact.local.forged", "read profile integrity"),
        ("namespace_id", "mission-forged", "read namespace integrity"),
        (
            "object_key",
            "provenance/forged-receipt.json",
            "read object key integrity",
        ),
        ("integrity_verified", False, "read integrity was not verified"),
    ],
)
def test_artifact_backed_provenance_store_rejects_misbound_read_receipt(
    tmp_path: Path,
    field_name: str,
    forged_value: object,
    message: str,
) -> None:
    profile = _profile(tmp_path)
    policy = _policy()
    artifact_store = LocalArtifactStoreAdapter(profile)
    writer = ArtifactBackedProvenanceStore(
        artifact_store=artifact_store,
        profile=profile,
        namespace_policy=policy,
    )
    stored = writer.write(_write_request(profile.profile_id))
    assert stored.storage_ref is not None
    reader = ArtifactBackedProvenanceStore(
        artifact_store=_ReadReceiptMutatingArtifactStore(
            artifact_store,
            field_name=field_name,
            forged_value=forged_value,
        ),
        profile=profile,
        namespace_policy=policy,
    )

    with pytest.raises(ProvenanceStoreIntegrityError, match=message):
        reader.read(ProvenanceGraphReadRequest(storage_ref=stored.storage_ref))


@pytest.mark.parametrize("tamper_target", ["object_uri", "manifest_uri"])
def test_artifact_backed_provenance_store_rejects_tampered_storage(
    tmp_path: Path,
    tamper_target: str,
) -> None:
    profile = _profile(tmp_path)
    adapter = ArtifactBackedProvenanceStore(
        artifact_store=LocalArtifactStoreAdapter(profile),
        profile=profile,
        namespace_policy=_policy(),
    )
    stored = adapter.write(_write_request(profile.profile_id))
    assert stored.storage_ref is not None
    uri = getattr(stored.artifact_store_receipt, tamper_target)
    assert uri is not None
    _path_from_uri(uri).write_bytes(b"tampered\n")

    with pytest.raises(ProvenanceStoreIntegrityError, match="integrity"):
        adapter.read(ProvenanceGraphReadRequest(storage_ref=stored.storage_ref))


def _profile(tmp_path: Path):
    return build_local_object_store_profile(
        profile_id="artifact.local.prom-t0006",
        base_path=str(tmp_path / "provenance-artifacts"),
        authorization_ref="auth.prom-t0006-local-provenance-store-20260715",
        max_storage_mb=1,
    )


def _policy() -> ObjectStoreNamespacePolicy:
    return ObjectStoreNamespacePolicy(
        namespace_id="mission-prom-t0006",
        allowed_prefixes=("provenance/",),
        max_object_bytes=16384,
    )


def _write_request(profile_id: str) -> ProvenanceGraphWriteRequest:
    return ProvenanceGraphWriteRequest(
        graph=_graph(),
        authorization_ticket=_ticket(profile_id),
        operator="codex",
        purpose="PROM-T0006 persisted provenance round trip",
        producer_ref="chem_compute_ops.ArtifactBackedProvenanceStore",
        producing_run_id="run.prom-t0006.local-provenance",
        idempotency_key="prom-t0006-provenance-graph-001",
    )


def _ticket(profile_id: str) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0006.local-provenance-store",
        approval_decision_ref="approval.prom-t0006.local-provenance-store",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"storage_bytes": 16384},
        target_environment="local",
        stop_conditions=["declared local provenance artifact root only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _graph() -> ProvenanceGraph:
    result_ref = _ref("result.pkg.ops.001", "result_package")
    role_refs = (
        (ProvenanceNodeRole.INPUT, _ref("artifact.input.ops.001", "artifact")),
        (ProvenanceNodeRole.OUTPUT, _ref("artifact.output.ops.001", "artifact")),
        (ProvenanceNodeRole.LOG, _ref("artifact.log.ops.001", "artifact")),
        (ProvenanceNodeRole.VALIDATION, _ref("gate.output.ops.001", "gate_result")),
        (
            ProvenanceNodeRole.AUTHORIZATION_RECEIPT,
            _ref("authorization.receipt.v1." + "b" * 64, "authorization_receipt"),
        ),
        (
            ProvenanceNodeRole.PRODUCING_NODE,
            _ref("task_node.compute.ops.001", "task_node"),
        ),
        (
            ProvenanceNodeRole.EVIDENCE,
            _ref("evidence.pkg.ops.001", "evidence_package"),
        ),
    )
    return ProvenanceGraph(
        graph_id="provenance.graph.ops.001",
        result_package_id=result_ref.ref_id,
        result_state="completed",
        limitations=["authorized local persistence candidate only"],
        nodes=[
            ProvenanceGraphNode(
                ref=result_ref,
                role=ProvenanceNodeRole.RESULT_PACKAGE,
            ),
            *(ProvenanceGraphNode(ref=ref, role=role) for role, ref in role_refs),
        ],
        edges=[
            ProvenanceGraphEdge(
                source_ref=ref,
                target_ref=result_ref,
                relation=ProvenanceRelation(role.value),
            )
            for role, ref in role_refs
        ],
    )


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _path_from_uri(uri: str) -> Path:
    return Path(uri.removeprefix("file://"))


class _ReadReceiptMutatingArtifactStore:
    contract_version = LocalArtifactStoreAdapter.contract_version

    def __init__(
        self,
        delegate: LocalArtifactStoreAdapter,
        *,
        field_name: str,
        forged_value: object,
    ) -> None:
        self._delegate = delegate
        self._field_name = field_name
        self._forged_value = forged_value
        self.profile_id = delegate.profile_id

    def write(self, request: ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt:
        return self._delegate.write(request)

    def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt:
        return self._delegate.read(request).model_copy(
            update={self._field_name: self._forged_value}
        )
