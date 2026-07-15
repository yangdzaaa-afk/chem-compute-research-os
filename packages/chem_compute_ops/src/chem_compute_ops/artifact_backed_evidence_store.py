from __future__ import annotations

from hashlib import sha256

from pydantic import ValidationError

from chem_compute_core import (
    EVIDENCE_STORE_CONTRACT_VERSION,
    ArtifactStore,
    ArtifactStoreIntegrityError,
    ArtifactStoreNotFoundError,
    EvidencePackageDocument,
    EvidencePackageReadReceipt,
    EvidencePackageReadRequest,
    EvidencePackageStorageRef,
    EvidencePackageWriteReceipt,
    EvidencePackageWriteRequest,
    EvidenceStoreIntegrityError,
    EvidenceStoreNotFoundError,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadRequest,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    ProvenanceGraphReadRequest,
    ProvenanceNodeRole,
    ProvenanceStore,
    ProvenanceStoreError,
    build_denied_object_store_write_receipt,
    canonical_evidence_package_bytes,
    evaluate_object_store_write_admission,
    evidence_package_object_key,
    project_evidence_package,
)

_EVIDENCE_MEDIA_TYPE = "application/vnd.chem-compute.evidence-package+json"
_EVIDENCE_ROLE = "evidence_package"


class ArtifactBackedEvidenceStore:
    contract_version = EVIDENCE_STORE_CONTRACT_VERSION

    def __init__(
        self,
        *,
        artifact_store: ArtifactStore,
        provenance_store: ProvenanceStore,
        profile: ObjectStoreProfile,
        namespace_policy: ObjectStoreNamespacePolicy,
    ) -> None:
        if artifact_store.profile_id != profile.profile_id:
            raise ValueError("evidence and artifact-store profile IDs must match")
        if provenance_store.profile_id != profile.profile_id:
            raise ValueError("evidence and provenance-store profile IDs must match")
        self.artifact_store = artifact_store
        self.provenance_store = provenance_store
        self.profile = profile
        self.profile_id = profile.profile_id
        self.namespace_policy = namespace_policy

    def write(
        self,
        request: EvidencePackageWriteRequest,
    ) -> EvidencePackageWriteReceipt:
        content = canonical_evidence_package_bytes(request.document)
        content_sha256 = sha256(content).hexdigest()
        object_key = evidence_package_object_key(content_sha256)
        object_store_request = ObjectStoreWriteRequest(
            profile=self.profile,
            namespace_policy=self.namespace_policy,
            object_key=object_key,
            content=content,
            media_type=_EVIDENCE_MEDIA_TYPE,
            role=_EVIDENCE_ROLE,
            producer_ref=request.producer_ref,
            producing_run_id=request.producing_run_id,
            authorization_ticket=request.authorization_ticket,
            operator=request.operator,
            purpose=request.purpose,
            idempotency_key=request.idempotency_key,
            expected_existing_manifest_sha256=(
                request.expected_existing_manifest_sha256
            ),
        )
        admission = evaluate_object_store_write_admission(
            object_store_request,
            adapter_profile=self.profile,
        )
        if not admission.allowed:
            artifact_receipt = build_denied_object_store_write_receipt(
                object_store_request,
                admission,
            )
        else:
            self._verify_provenance_binding(request.document)
            artifact_receipt = self.artifact_store.write(object_store_request)
        if artifact_receipt.profile_id != self.profile_id:
            raise EvidenceStoreIntegrityError(
                "evidence artifact write profile integrity failure"
            )
        if artifact_receipt.namespace_id != self.namespace_policy.namespace_id:
            raise EvidenceStoreIntegrityError(
                "evidence artifact write namespace integrity failure"
            )
        if artifact_receipt.object_key != object_key:
            raise EvidenceStoreIntegrityError(
                "evidence artifact write object key integrity failure"
            )
        if artifact_receipt.content_sha256 != content_sha256:
            raise EvidenceStoreIntegrityError(
                "evidence artifact write content hash integrity failure"
            )
        if artifact_receipt.byte_size != len(content):
            raise EvidenceStoreIntegrityError(
                "evidence artifact write byte-size integrity failure"
            )

        storage_ref = None
        package_id = request.document.assembly.evidence_package.evidence_package_id
        if artifact_receipt.status == ObjectStoreWriteStatus.STORED:
            if artifact_receipt.manifest_sha256 is None:
                raise EvidenceStoreIntegrityError(
                    "stored evidence is missing an artifact manifest hash"
                )
            storage_ref = EvidencePackageStorageRef(
                evidence_package_id=package_id,
                profile_id=artifact_receipt.profile_id,
                namespace_id=artifact_receipt.namespace_id,
                object_key=artifact_receipt.object_key,
                content_sha256=artifact_receipt.content_sha256,
                manifest_sha256=artifact_receipt.manifest_sha256,
            )
        return EvidencePackageWriteReceipt(
            evidence_package_id=package_id,
            evidence_package_sha256=content_sha256,
            status=artifact_receipt.status,
            storage_ref=storage_ref,
            artifact_store_receipt=artifact_receipt,
            blockers=artifact_receipt.blockers,
        )

    def read(
        self,
        request: EvidencePackageReadRequest,
    ) -> EvidencePackageReadReceipt:
        storage_ref = request.storage_ref
        if storage_ref.profile_id != self.profile_id:
            raise EvidenceStoreIntegrityError(
                "evidence storage ref profile integrity failure"
            )
        if storage_ref.namespace_id != self.namespace_policy.namespace_id:
            raise EvidenceStoreIntegrityError(
                "evidence storage ref namespace integrity failure"
            )
        if storage_ref.object_key != evidence_package_object_key(
            storage_ref.content_sha256
        ):
            raise EvidenceStoreIntegrityError(
                "evidence storage ref object key integrity failure"
            )
        try:
            artifact_receipt = self.artifact_store.read(
                ObjectStoreReadRequest(
                    profile=self.profile,
                    namespace_policy=self.namespace_policy,
                    object_key=storage_ref.object_key,
                    expected_sha256=storage_ref.content_sha256,
                    expected_manifest_sha256=storage_ref.manifest_sha256,
                )
            )
        except ArtifactStoreNotFoundError as exc:
            raise EvidenceStoreNotFoundError(
                "persisted evidence package was not found"
            ) from exc
        except ArtifactStoreIntegrityError as exc:
            raise EvidenceStoreIntegrityError(
                "persisted evidence storage integrity failure"
            ) from exc

        if artifact_receipt.profile_id != storage_ref.profile_id:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read profile integrity failure"
            )
        if artifact_receipt.namespace_id != storage_ref.namespace_id:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read namespace integrity failure"
            )
        if artifact_receipt.object_key != storage_ref.object_key:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read object key integrity failure"
            )
        if artifact_receipt.content_sha256 != storage_ref.content_sha256:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read content hash integrity failure"
            )
        if artifact_receipt.manifest_sha256 != storage_ref.manifest_sha256:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read manifest hash integrity failure"
            )
        if not artifact_receipt.integrity_verified:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read integrity was not verified"
            )
        if sha256(artifact_receipt.content).hexdigest() != storage_ref.content_sha256:
            raise EvidenceStoreIntegrityError(
                "evidence artifact read content hash integrity failure"
            )
        if artifact_receipt.media_type != _EVIDENCE_MEDIA_TYPE:
            raise EvidenceStoreIntegrityError(
                "persisted evidence media type integrity failure"
            )
        if str(artifact_receipt.role) != _EVIDENCE_ROLE:
            raise EvidenceStoreIntegrityError(
                "persisted evidence role integrity failure"
            )

        try:
            document = EvidencePackageDocument.model_validate_json(
                artifact_receipt.content
            )
        except (ValidationError, ValueError) as exc:
            raise EvidenceStoreIntegrityError(
                "persisted evidence package integrity failure"
            ) from exc
        if canonical_evidence_package_bytes(document) != artifact_receipt.content:
            raise EvidenceStoreIntegrityError(
                "persisted evidence canonical serialization integrity failure"
            )
        package_id = document.assembly.evidence_package.evidence_package_id
        if package_id != storage_ref.evidence_package_id:
            raise EvidenceStoreIntegrityError(
                "persisted evidence package identity integrity failure"
            )
        self._verify_provenance_binding(document)

        return EvidencePackageReadReceipt(
            storage_ref=storage_ref,
            document=document,
            projection=project_evidence_package(document),
            artifact_store_receipt=artifact_receipt,
        )

    def _verify_provenance_binding(self, document: EvidencePackageDocument) -> None:
        try:
            provenance_receipt = self.provenance_store.read(
                ProvenanceGraphReadRequest(
                    storage_ref=document.provenance_graph_ref
                )
            )
        except ProvenanceStoreError as exc:
            raise EvidenceStoreIntegrityError(
                "linked provenance graph integrity failure"
            ) from exc
        if not provenance_receipt.integrity_verified:
            raise EvidenceStoreIntegrityError(
                "linked provenance graph integrity was not verified"
            )
        if not provenance_receipt.artifact_store_receipt.integrity_verified:
            raise EvidenceStoreIntegrityError(
                "linked provenance artifact integrity was not verified"
            )
        if provenance_receipt.storage_ref != document.provenance_graph_ref:
            raise EvidenceStoreIntegrityError(
                "linked provenance graph storage ref integrity failure"
            )
        package = document.assembly.evidence_package
        package_ref = package.ref()
        matching_nodes = [
            node
            for node in provenance_receipt.graph.nodes
            if node.role == ProvenanceNodeRole.EVIDENCE
            and node.ref.ref_id == package_ref.ref_id
            and node.ref.ref_type == package_ref.ref_type
        ]
        if len(matching_nodes) != 1:
            raise EvidenceStoreIntegrityError(
                "linked provenance graph does not cite evidence package"
            )

        expected_refs = {
            ProvenanceNodeRole.INPUT: (
                "input artifact refs",
                document.assembly.input_refs,
            ),
            ProvenanceNodeRole.OUTPUT: (
                "output artifact refs",
                document.assembly.output_artifact_refs,
            ),
            ProvenanceNodeRole.LOG: ("log refs", document.log_refs),
            ProvenanceNodeRole.VALIDATION: (
                "validation refs",
                package.gate_refs,
            ),
            ProvenanceNodeRole.AUTHORIZATION_RECEIPT: (
                "authorization receipt refs",
                document.assembly.authorization_receipt_refs,
            ),
        }
        for role, (label, refs) in expected_refs.items():
            graph_ref_keys = {
                (node.ref.ref_id, node.ref.ref_type)
                for node in provenance_receipt.graph.nodes
                if node.role == role
            }
            document_ref_keys = {(ref.ref_id, ref.ref_type) for ref in refs}
            if graph_ref_keys != document_ref_keys:
                raise EvidenceStoreIntegrityError(
                    f"linked provenance graph {label} do not match evidence package"
                )
