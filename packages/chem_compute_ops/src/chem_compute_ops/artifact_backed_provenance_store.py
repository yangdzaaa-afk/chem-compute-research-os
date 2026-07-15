from __future__ import annotations

from hashlib import sha256

from pydantic import ValidationError

from chem_compute_core import (
    PROVENANCE_STORE_CONTRACT_VERSION,
    ArtifactStore,
    ArtifactStoreIntegrityError,
    ArtifactStoreNotFoundError,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadRequest,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    ProvenanceGraph,
    ProvenanceGraphReadReceipt,
    ProvenanceGraphReadRequest,
    ProvenanceGraphStorageRef,
    ProvenanceGraphWriteReceipt,
    ProvenanceGraphWriteRequest,
    ProvenanceStoreIntegrityError,
    ProvenanceStoreNotFoundError,
    canonical_provenance_graph_bytes,
    provenance_graph_object_key,
    reconstruct_result_package,
)

_PROVENANCE_MEDIA_TYPE = "application/vnd.chem-compute.provenance-graph+json"
_PROVENANCE_ROLE = "provenance_graph"


class ArtifactBackedProvenanceStore:
    contract_version = PROVENANCE_STORE_CONTRACT_VERSION

    def __init__(
        self,
        *,
        artifact_store: ArtifactStore,
        profile: ObjectStoreProfile,
        namespace_policy: ObjectStoreNamespacePolicy,
    ) -> None:
        if artifact_store.profile_id != profile.profile_id:
            raise ValueError("provenance and artifact-store profile IDs must match")
        self.artifact_store = artifact_store
        self.profile = profile
        self.profile_id = profile.profile_id
        self.namespace_policy = namespace_policy

    def write(self, request: ProvenanceGraphWriteRequest) -> ProvenanceGraphWriteReceipt:
        content = canonical_provenance_graph_bytes(request.graph)
        graph_sha256 = sha256(content).hexdigest()
        object_key = provenance_graph_object_key(graph_sha256)
        artifact_receipt = self.artifact_store.write(
            ObjectStoreWriteRequest(
                profile=self.profile,
                namespace_policy=self.namespace_policy,
                object_key=object_key,
                content=content,
                media_type=_PROVENANCE_MEDIA_TYPE,
                role=_PROVENANCE_ROLE,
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
        )
        if artifact_receipt.profile_id != self.profile_id:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact write profile integrity failure"
            )
        if artifact_receipt.namespace_id != self.namespace_policy.namespace_id:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact write namespace integrity failure"
            )
        if artifact_receipt.object_key != object_key:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact write object key integrity failure"
            )
        if artifact_receipt.content_sha256 != graph_sha256:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact write content hash integrity failure"
            )
        if artifact_receipt.byte_size != len(content):
            raise ProvenanceStoreIntegrityError(
                "provenance artifact write byte-size integrity failure"
            )
        storage_ref = None
        if artifact_receipt.status == ObjectStoreWriteStatus.STORED:
            if artifact_receipt.manifest_sha256 is None:
                raise ProvenanceStoreIntegrityError(
                    "stored provenance is missing an artifact manifest hash"
                )
            storage_ref = ProvenanceGraphStorageRef(
                graph_id=request.graph.graph_id,
                profile_id=artifact_receipt.profile_id,
                namespace_id=artifact_receipt.namespace_id,
                object_key=artifact_receipt.object_key,
                content_sha256=artifact_receipt.content_sha256,
                manifest_sha256=artifact_receipt.manifest_sha256,
            )
        return ProvenanceGraphWriteReceipt(
            graph_id=request.graph.graph_id,
            graph_sha256=graph_sha256,
            status=artifact_receipt.status,
            storage_ref=storage_ref,
            artifact_store_receipt=artifact_receipt,
            blockers=artifact_receipt.blockers,
        )

    def read(self, request: ProvenanceGraphReadRequest) -> ProvenanceGraphReadReceipt:
        storage_ref = request.storage_ref
        if storage_ref.profile_id != self.profile_id:
            raise ProvenanceStoreIntegrityError(
                "provenance storage ref profile integrity failure"
            )
        if storage_ref.namespace_id != self.namespace_policy.namespace_id:
            raise ProvenanceStoreIntegrityError(
                "provenance storage ref namespace integrity failure"
            )
        if storage_ref.object_key != provenance_graph_object_key(
            storage_ref.content_sha256
        ):
            raise ProvenanceStoreIntegrityError(
                "provenance storage ref object key integrity failure"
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
            raise ProvenanceStoreNotFoundError(
                "persisted provenance graph was not found"
            ) from exc
        except ArtifactStoreIntegrityError as exc:
            raise ProvenanceStoreIntegrityError(
                "persisted provenance storage integrity failure"
            ) from exc
        if artifact_receipt.profile_id != storage_ref.profile_id:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact read profile integrity failure"
            )
        if artifact_receipt.namespace_id != storage_ref.namespace_id:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact read namespace integrity failure"
            )
        if artifact_receipt.object_key != storage_ref.object_key:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact read object key integrity failure"
            )
        if not artifact_receipt.integrity_verified:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact read integrity was not verified"
            )
        if sha256(artifact_receipt.content).hexdigest() != storage_ref.content_sha256:
            raise ProvenanceStoreIntegrityError(
                "provenance artifact read content hash integrity failure"
            )
        if artifact_receipt.media_type != _PROVENANCE_MEDIA_TYPE:
            raise ProvenanceStoreIntegrityError(
                "persisted provenance media type integrity failure"
            )
        if str(artifact_receipt.role) != _PROVENANCE_ROLE:
            raise ProvenanceStoreIntegrityError(
                "persisted provenance role integrity failure"
            )

        try:
            graph = ProvenanceGraph.model_validate_json(artifact_receipt.content)
        except (ValidationError, ValueError) as exc:
            raise ProvenanceStoreIntegrityError(
                "persisted provenance graph integrity failure"
            ) from exc
        if canonical_provenance_graph_bytes(graph) != artifact_receipt.content:
            raise ProvenanceStoreIntegrityError(
                "persisted provenance canonical serialization integrity failure"
            )
        if graph.graph_id != storage_ref.graph_id:
            raise ProvenanceStoreIntegrityError(
                "persisted provenance graph identity integrity failure"
            )

        return ProvenanceGraphReadReceipt(
            storage_ref=storage_ref,
            graph=graph,
            result_lineage=reconstruct_result_package(graph),
            artifact_store_receipt=artifact_receipt,
        )
