from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
)
from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateStatus,
)
from pydantic import ValidationError

from chem_compute_core import (
    AuthorizationTicketModel,
    EvidencePackageDocument,
    EvidencePackageReadReceipt,
    EvidencePackageReadRequest,
    EvidencePackageWriteReceipt,
    EvidencePackageWriteRequest,
    EvidenceStore,
    EvidenceStoreIntegrityError,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    ProvenanceGraph,
    ProvenanceGraphEdge,
    ProvenanceGraphNode,
    ProvenanceGraphReadReceipt,
    ProvenanceGraphReadRequest,
    ProvenanceGraphWriteRequest,
    ProvenanceNodeRole,
    ProvenanceRelation,
    ProvenanceStoreError,
    SideEffectLevel,
    build_local_object_store_profile,
    canonical_evidence_package_bytes,
)
from chem_compute_ops import (
    ArtifactBackedEvidenceStore,
    ArtifactBackedProvenanceStore,
    LocalArtifactStoreAdapter,
)


def test_artifact_backed_evidence_store_round_trip_projects_read_only_package(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)

    stored = context.store.write(context.write_request)

    assert isinstance(context.store, EvidenceStore)
    assert stored.status == ObjectStoreWriteStatus.STORED
    assert stored.storage_ref is not None
    assert stored.storage_ref.evidence_package_id == (
        context.document.assembly.evidence_package.evidence_package_id
    )
    assert stored.storage_ref.content_sha256 == stored.evidence_package_sha256
    assert stored.artifact_store_receipt.shared_infrastructure_touched is False

    secure_retry = context.store.write(
        context.write_request.model_copy(
            update={
                "expected_existing_manifest_sha256": (
                    stored.storage_ref.manifest_sha256
                )
            }
        )
    )
    loaded = context.store.read(
        EvidencePackageReadRequest(storage_ref=stored.storage_ref)
    )

    assert secure_retry.storage_ref == stored.storage_ref
    assert canonical_evidence_package_bytes(loaded.document) == (
        canonical_evidence_package_bytes(context.document)
    )
    assert loaded.projection.evidence_package_id == "evidence.package.ops.001"
    assert loaded.projection.read_only is True
    assert loaded.projection.claim_release_performed is False
    assert loaded.integrity_verified is True
    assert loaded.artifact_store_receipt.integrity_verified is True
    assert loaded.artifact_store_receipt.shared_infrastructure_touched is False


def test_artifact_backed_evidence_store_denies_unauthorized_write(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    request = context.write_request.model_copy(update={"authorization_ticket": None})

    denied = context.store.write(request)

    assert denied.status == ObjectStoreWriteStatus.DENIED
    assert denied.storage_ref is None
    assert "missing_authorization_ticket" in denied.blockers
    evidence_root = tmp_path / "evidence-artifacts"
    assert not any(
        "evidence" in path.relative_to(evidence_root).parts
        for path in evidence_root.rglob("*")
    )


def test_artifact_backed_evidence_store_denies_before_provenance_read(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    provenance_store = _FailIfReadProvenanceStore(context.profile.profile_id)
    store = ArtifactBackedEvidenceStore(
        artifact_store=context.artifact_store,
        provenance_store=provenance_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )

    denied = store.write(
        context.write_request.model_copy(update={"authorization_ticket": None})
    )

    assert denied.status == ObjectStoreWriteStatus.DENIED
    assert provenance_store.read_calls == 0


def test_artifact_backed_evidence_store_rejects_unverified_provenance_receipt(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    provenance_store = _ProvenanceReadReceiptMutatingStore(
        context.store.provenance_store,
        field_name="integrity_verified",
        forged_value=False,
    )
    store = ArtifactBackedEvidenceStore(
        artifact_store=context.artifact_store,
        provenance_store=provenance_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )

    with pytest.raises(EvidenceStoreIntegrityError, match="integrity was not verified"):
        store.write(context.write_request)


def test_artifact_backed_evidence_store_rejects_misbound_provenance_receipt(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    forged_ref = context.document.provenance_graph_ref.model_copy(
        update={"manifest_sha256": "f" * 64}
    )
    provenance_store = _ProvenanceReadReceiptMutatingStore(
        context.store.provenance_store,
        field_name="storage_ref",
        forged_value=forged_ref,
    )
    store = ArtifactBackedEvidenceStore(
        artifact_store=context.artifact_store,
        provenance_store=provenance_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )

    with pytest.raises(EvidenceStoreIntegrityError, match="storage ref integrity"):
        store.write(context.write_request)


def test_artifact_backed_evidence_store_rejects_provenance_package_mismatch(
    tmp_path: Path,
) -> None:
    context = _context(
        tmp_path,
        graph_evidence_package_id="evidence.package.other",
    )

    with pytest.raises(EvidenceStoreIntegrityError, match="does not cite evidence package"):
        context.store.write(context.write_request)


@pytest.mark.parametrize(
    ("field_name", "forged_value", "message"),
    [
        ("profile_id", "artifact.local.forged", "profile"),
        ("namespace_id", "mission-forged", "namespace"),
        ("object_key", "evidence/forged.json", "object key"),
        ("content_sha256", "e" * 64, "content hash"),
        ("manifest_sha256", "f" * 64, "manifest hash"),
    ],
)
def test_evidence_write_receipt_rejects_misbound_artifact_receipt(
    tmp_path: Path,
    field_name: str,
    forged_value: object,
    message: str,
) -> None:
    context = _context(tmp_path)
    stored = context.store.write(context.write_request)
    forged_artifact_receipt = stored.artifact_store_receipt.model_copy(
        update={field_name: forged_value}
    )

    with pytest.raises(ValidationError, match=message):
        EvidencePackageWriteReceipt(
            evidence_package_id=stored.evidence_package_id,
            evidence_package_sha256=stored.evidence_package_sha256,
            status=stored.status,
            storage_ref=stored.storage_ref,
            artifact_store_receipt=forged_artifact_receipt,
            blockers=stored.blockers,
        )


@pytest.mark.parametrize(
    ("role", "forged_ref", "message"),
    [
        (
            ProvenanceNodeRole.INPUT,
            DomainRef(ref_id="artifact.input.other", ref_type="artifact"),
            "input artifact refs",
        ),
        (
            ProvenanceNodeRole.OUTPUT,
            DomainRef(ref_id="artifact.output.other", ref_type="artifact"),
            "output artifact refs",
        ),
        (
            ProvenanceNodeRole.LOG,
            DomainRef(ref_id="artifact.log.other", ref_type="artifact"),
            "log refs",
        ),
        (
            ProvenanceNodeRole.VALIDATION,
            DomainRef(ref_id="gate.output.other", ref_type="gate_result"),
            "validation refs",
        ),
        (
            ProvenanceNodeRole.AUTHORIZATION_RECEIPT,
            DomainRef(
                ref_id="authorization.receipt.v1." + "d" * 64,
                ref_type="authorization_receipt",
            ),
            "authorization receipt refs",
        ),
    ],
)
def test_artifact_backed_evidence_store_rejects_provenance_lineage_mismatch(
    tmp_path: Path,
    role: ProvenanceNodeRole,
    forged_ref: DomainRef,
    message: str,
) -> None:
    context = _context(
        tmp_path,
        graph_role_ref_overrides={role: forged_ref},
    )

    with pytest.raises(EvidenceStoreIntegrityError, match=message):
        context.store.write(context.write_request)


@pytest.mark.parametrize("tamper_target", ["object_uri", "manifest_uri"])
def test_artifact_backed_evidence_store_rejects_tampered_storage(
    tmp_path: Path,
    tamper_target: str,
) -> None:
    context = _context(tmp_path)
    stored = context.store.write(context.write_request)
    assert stored.storage_ref is not None
    uri = getattr(stored.artifact_store_receipt, tamper_target)
    assert uri is not None
    _path_from_uri(uri).write_bytes(b"tampered\n")

    with pytest.raises(EvidenceStoreIntegrityError, match="integrity"):
        context.store.read(
            EvidencePackageReadRequest(storage_ref=stored.storage_ref)
        )


def test_artifact_backed_evidence_store_rejects_forged_storage_ref(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    stored = context.store.write(context.write_request)
    assert stored.storage_ref is not None
    forged_ref = stored.storage_ref.model_copy(
        update={"object_key": "evidence/forged.json"}
    )
    forged_request = EvidencePackageReadRequest(
        storage_ref=stored.storage_ref
    ).model_copy(update={"storage_ref": forged_ref})

    with pytest.raises(EvidenceStoreIntegrityError, match="object key integrity"):
        context.store.read(forged_request)


@pytest.mark.parametrize(
    ("field_name", "forged_value", "message"),
    [
        ("profile_id", "artifact.local.forged", "read profile integrity"),
        ("namespace_id", "mission-forged", "read namespace integrity"),
        ("object_key", "evidence/forged-receipt.json", "read object key integrity"),
        ("content_sha256", "e" * 64, "read content hash integrity"),
        ("manifest_sha256", "f" * 64, "read manifest hash integrity"),
        ("integrity_verified", False, "read integrity was not verified"),
        ("media_type", "application/json", "media type integrity"),
        ("role", "other", "role integrity"),
    ],
)
def test_artifact_backed_evidence_store_rejects_misbound_read_receipt(
    tmp_path: Path,
    field_name: str,
    forged_value: object,
    message: str,
) -> None:
    context = _context(tmp_path)
    stored = context.store.write(context.write_request)
    assert stored.storage_ref is not None
    mutating_artifact_store = _EvidenceReadReceiptMutatingArtifactStore(
        context.artifact_store,
        field_name=field_name,
        forged_value=forged_value,
    )
    provenance_store = ArtifactBackedProvenanceStore(
        artifact_store=mutating_artifact_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )
    reader = ArtifactBackedEvidenceStore(
        artifact_store=mutating_artifact_store,
        provenance_store=provenance_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )

    with pytest.raises(EvidenceStoreIntegrityError, match=message):
        reader.read(EvidencePackageReadRequest(storage_ref=stored.storage_ref))


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("read_only", "read_only"),
        ("claim_release", "claim_release_performed"),
        ("side_effects", "side effects must be empty"),
        ("ceiling", r"fixture.*external_release"),
        ("artifact_integrity", "artifact read integrity was not verified"),
    ],
)
def test_evidence_read_receipt_rejects_forged_projection_or_integrity(
    tmp_path: Path,
    mutation: str,
    message: str,
) -> None:
    context = _context(tmp_path)
    stored = context.store.write(context.write_request)
    assert stored.storage_ref is not None
    loaded = context.store.read(
        EvidencePackageReadRequest(storage_ref=stored.storage_ref)
    )
    projection = loaded.projection
    artifact_receipt = loaded.artifact_store_receipt

    if mutation == "read_only":
        projection = projection.model_copy(update={"read_only": False})
    elif mutation == "claim_release":
        projection = projection.model_copy(update={"claim_release_performed": True})
    elif mutation == "side_effects":
        projection = projection.model_copy(update={"side_effects": ("claim.release",)})
    elif mutation == "ceiling":
        projection = projection.model_copy(
            update={"claim_eligibility_ceiling": ClaimEligibility.EXTERNAL_RELEASE}
        )
    else:
        artifact_receipt = artifact_receipt.model_copy(
            update={"integrity_verified": False}
        )

    with pytest.raises(ValidationError, match=message):
        EvidencePackageReadReceipt(
            storage_ref=loaded.storage_ref,
            document=loaded.document,
            projection=projection,
            artifact_store_receipt=artifact_receipt,
        )


def test_artifact_backed_evidence_store_rejects_tampered_provenance_binding(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    _path_from_uri(context.provenance_object_uri).write_bytes(b"tampered\n")

    with pytest.raises(EvidenceStoreIntegrityError, match="provenance graph integrity"):
        context.store.write(context.write_request)


class _Context:
    def __init__(
        self,
        *,
        store: ArtifactBackedEvidenceStore,
        document: EvidencePackageDocument,
        write_request: EvidencePackageWriteRequest,
        artifact_store: LocalArtifactStoreAdapter,
        profile: ObjectStoreProfile,
        policy: ObjectStoreNamespacePolicy,
        provenance_object_uri: str,
    ) -> None:
        self.store = store
        self.document = document
        self.write_request = write_request
        self.artifact_store = artifact_store
        self.profile = profile
        self.policy = policy
        self.provenance_object_uri = provenance_object_uri


def _context(
    tmp_path: Path,
    *,
    graph_evidence_package_id: str = "evidence.package.ops.001",
    graph_role_ref_overrides: dict[ProvenanceNodeRole, DomainRef] | None = None,
) -> _Context:
    profile = build_local_object_store_profile(
        profile_id="artifact.local.prom-t0007",
        base_path=str(tmp_path / "evidence-artifacts"),
        authorization_ref="auth.prom-t0007-local-evidence-store-20260715",
        max_storage_mb=1,
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="mission-prom-t0007",
        allowed_prefixes=("provenance/", "evidence/"),
        max_object_bytes=32768,
    )
    ticket = _ticket(profile.profile_id)
    artifact_store = LocalArtifactStoreAdapter(profile)
    provenance_store = ArtifactBackedProvenanceStore(
        artifact_store=artifact_store,
        profile=profile,
        namespace_policy=policy,
    )
    graph = _graph(
        graph_evidence_package_id,
        role_ref_overrides=graph_role_ref_overrides,
    )
    graph_write = provenance_store.write(
        ProvenanceGraphWriteRequest(
            graph=graph,
            authorization_ticket=ticket,
            operator="codex",
            purpose="PROM-T0007 provenance binding",
            producer_ref="test.prom-t0007.provenance",
            producing_run_id="run.prom-t0007.local-evidence",
            idempotency_key=f"prom-t0007-provenance:{graph_evidence_package_id}",
        )
    )
    assert graph_write.storage_ref is not None
    assert graph_write.artifact_store_receipt.object_uri is not None
    document = _document(graph_write.storage_ref)
    store = ArtifactBackedEvidenceStore(
        artifact_store=artifact_store,
        provenance_store=provenance_store,
        profile=profile,
        namespace_policy=policy,
    )
    write_request = EvidencePackageWriteRequest(
        document=document,
        authorization_ticket=ticket,
        operator="codex",
        purpose="PROM-T0007 persisted evidence round trip",
        producer_ref="chem_compute_ops.ArtifactBackedEvidenceStore",
        producing_run_id="run.prom-t0007.local-evidence",
        idempotency_key="prom-t0007-evidence-package-001",
    )
    return _Context(
        store=store,
        document=document,
        write_request=write_request,
        artifact_store=artifact_store,
        profile=profile,
        policy=policy,
        provenance_object_uri=graph_write.artifact_store_receipt.object_uri,
    )


def _ticket(profile_id: str) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0007.local-evidence-store",
        approval_decision_ref="approval.prom-t0007.local-evidence-store",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"storage_bytes": 32768},
        target_environment="local",
        stop_conditions=["declared local evidence artifact root only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _graph(
    evidence_package_id: str,
    *,
    role_ref_overrides: dict[ProvenanceNodeRole, DomainRef] | None = None,
) -> ProvenanceGraph:
    result_ref = _ref("result.pkg.prom-t0007.001", "result_package")
    role_refs = [
        (ProvenanceNodeRole.INPUT, _ref("artifact.input.prom-t0007", "artifact")),
        (ProvenanceNodeRole.OUTPUT, _ref("artifact.output.prom-t0007", "artifact")),
        (ProvenanceNodeRole.LOG, _ref("artifact.log.prom-t0007", "artifact")),
        (
            ProvenanceNodeRole.VALIDATION,
            _ref("gate.output.prom-t0007", "gate_result"),
        ),
        (
            ProvenanceNodeRole.AUTHORIZATION_RECEIPT,
            _ref("authorization.receipt.v1." + "b" * 64, "authorization_receipt"),
        ),
        (
            ProvenanceNodeRole.PRODUCING_NODE,
            _ref("task_node.prom-t0007", "task_node"),
        ),
        (
            ProvenanceNodeRole.EVIDENCE,
            _ref(evidence_package_id, "evidence_package"),
        ),
    ]
    overrides = role_ref_overrides or {}
    role_refs = [(role, overrides.get(role, ref)) for role, ref in role_refs]
    return ProvenanceGraph(
        graph_id=f"provenance.graph.{evidence_package_id}",
        result_package_id=result_ref.ref_id,
        result_state="completed",
        limitations=["local persisted evidence candidate only"],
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


def _document(provenance_graph_ref) -> EvidencePackageDocument:
    assembly = assemble_evidence_package(
        EvidencePackageAssemblyRequest(
            evidence_package_id="evidence.package.ops.001",
            input_refs=[_ref("artifact.input.prom-t0007", "artifact")],
            output_artifact_refs=[
                _ref("artifact.output.prom-t0007", "artifact")
            ],
            parsed_result_refs=[
                _ref("parsed.result.prom-t0007", "parsed_result")
            ],
            analysis_result_refs=[
                _ref("analysis.result.prom-t0007", "analysis_result")
            ],
            gate_refs=[_ref("gate.output.prom-t0007", "gate_result")],
            gate_statuses=[GateStatus.PASS],
            authorization_receipt_refs=[
                _ref(
                    "authorization.receipt.v1." + "b" * 64,
                    "authorization_receipt",
                )
            ],
            reference_state_ref=_ref(
                "reference.state.prom-t0007",
                "reference_state",
            ),
            source_quality_refs=[
                _ref("source.quality.prom-t0007", "source_quality")
            ],
            evidence_level=EvidenceLevel.FIXTURE,
            claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
            limitations=["local storage validation only"],
        )
    )
    return EvidencePackageDocument(
        assembly=assembly,
        log_refs=[_ref("artifact.log.prom-t0007", "artifact")],
        citation_refs=[_ref("source.record.prom-t0007", "source_record")],
        provenance_graph_ref=provenance_graph_ref,
    )


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _path_from_uri(uri: str) -> Path:
    return Path(uri.removeprefix("file://"))


class _EvidenceReadReceiptMutatingArtifactStore:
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
        receipt = self._delegate.read(request)
        if request.object_key.startswith("evidence/"):
            return receipt.model_copy(
                update={self._field_name: self._forged_value}
            )
        return receipt


class _FailIfReadProvenanceStore:
    contract_version = "chem_compute_core.provenance_store.v1"

    def __init__(self, profile_id: str) -> None:
        self.profile_id = profile_id
        self.read_calls = 0

    def read(self, request) -> None:
        self.read_calls += 1
        raise ProvenanceStoreError("provenance read must not occur")


class _ProvenanceReadReceiptMutatingStore:
    contract_version = "chem_compute_core.provenance_store.v1"

    def __init__(
        self,
        delegate,
        *,
        field_name: str,
        forged_value: object,
    ) -> None:
        self._delegate = delegate
        self._field_name = field_name
        self._forged_value = forged_value
        self.profile_id = delegate.profile_id

    def write(self, request):
        return self._delegate.write(request)

    def read(self, request: ProvenanceGraphReadRequest) -> ProvenanceGraphReadReceipt:
        receipt = self._delegate.read(request)
        return receipt.model_copy(
            update={self._field_name: self._forged_value}
        )
