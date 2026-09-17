from __future__ import annotations

from hashlib import sha256

from chem_compute_core import (
    DomainRef,
    EvidencePackageDocument,
    EvidencePackageReadReceipt,
    EvidencePackageWriteReceipt,
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
    ProvenanceGraph,
    ProvenanceGraphReadReceipt,
    ProvenanceGraphWriteReceipt,
    canonical_evidence_package_bytes,
    canonical_provenance_graph_bytes,
)


class RecordedSmokeReceiptValidationError(ValueError):
    pass


def validate_provenance_write_receipt(
    receipt: ProvenanceGraphWriteReceipt,
    *,
    graph: ProvenanceGraph,
    profile_id: str,
    namespace_id: str,
    producer_ref: str,
    producing_run_id: str,
) -> ProvenanceGraphWriteReceipt:
    receipt = _revalidate_provenance_write(receipt)
    if receipt.status != ObjectStoreWriteStatus.STORED or receipt.storage_ref is None:
        raise RecordedSmokeReceiptValidationError(
            "provenance write did not return a stored object"
        )
    content = canonical_provenance_graph_bytes(graph)
    content_sha256 = sha256(content).hexdigest()
    storage_ref = receipt.storage_ref
    _require(
        receipt.graph_id == graph.graph_id and storage_ref.graph_id == graph.graph_id,
        "provenance write graph identity check failed",
    )
    _require(
        receipt.graph_sha256 == content_sha256
        and storage_ref.content_sha256 == content_sha256,
        "provenance write content hash check failed",
    )
    _validate_write_artifact_receipt(
        receipt.artifact_store_receipt,
        profile_id=profile_id,
        namespace_id=namespace_id,
        object_key=storage_ref.object_key,
        manifest_sha256=storage_ref.manifest_sha256,
        content=content,
        producer_ref=producer_ref,
        producing_run_id=producing_run_id,
        label="provenance write",
    )
    return receipt


def validate_provenance_read_receipt(
    receipt: ProvenanceGraphReadReceipt,
    *,
    write_receipt: ProvenanceGraphWriteReceipt,
    graph: ProvenanceGraph,
    producer_ref: str,
    producing_run_id: str,
) -> ProvenanceGraphReadReceipt:
    receipt = _revalidate_provenance_read(receipt)
    storage_ref = write_receipt.storage_ref
    if storage_ref is None:
        raise RecordedSmokeReceiptValidationError(
            "provenance readback is missing the write storage identity"
        )
    content = canonical_provenance_graph_bytes(graph)
    _require(
        receipt.storage_ref == storage_ref,
        "provenance readback storage identity check failed",
    )
    _require(
        canonical_provenance_graph_bytes(receipt.graph) == content,
        "provenance readback graph content check failed",
    )
    _validate_read_artifact_receipt(
        receipt.artifact_store_receipt,
        profile_id=storage_ref.profile_id,
        namespace_id=storage_ref.namespace_id,
        object_key=storage_ref.object_key,
        manifest_sha256=storage_ref.manifest_sha256,
        content=content,
        producer_ref=producer_ref,
        producing_run_id=producing_run_id,
        authorization_receipt_ref=(
            write_receipt.artifact_store_receipt.authorization_receipt_ref
        ),
        label="provenance readback",
    )
    return receipt


def validate_evidence_write_receipt(
    receipt: EvidencePackageWriteReceipt,
    *,
    document: EvidencePackageDocument,
    evidence_package_id: str,
    profile_id: str,
    namespace_id: str,
    producer_ref: str,
    producing_run_id: str,
) -> EvidencePackageWriteReceipt:
    receipt = _revalidate_evidence_write(receipt)
    if receipt.status != ObjectStoreWriteStatus.STORED or receipt.storage_ref is None:
        raise RecordedSmokeReceiptValidationError(
            "evidence write did not return a stored object"
        )
    content = canonical_evidence_package_bytes(document)
    content_sha256 = sha256(content).hexdigest()
    storage_ref = receipt.storage_ref
    _require(
        receipt.evidence_package_id == evidence_package_id
        and storage_ref.evidence_package_id == evidence_package_id,
        "evidence write package identity check failed",
    )
    _require(
        receipt.evidence_package_sha256 == content_sha256
        and storage_ref.content_sha256 == content_sha256,
        "evidence write content hash check failed",
    )
    _validate_write_artifact_receipt(
        receipt.artifact_store_receipt,
        profile_id=profile_id,
        namespace_id=namespace_id,
        object_key=storage_ref.object_key,
        manifest_sha256=storage_ref.manifest_sha256,
        content=content,
        producer_ref=producer_ref,
        producing_run_id=producing_run_id,
        label="evidence write",
    )
    return receipt


def validate_evidence_read_receipt(
    receipt: EvidencePackageReadReceipt,
    *,
    write_receipt: EvidencePackageWriteReceipt,
    document: EvidencePackageDocument,
    producer_ref: str,
    producing_run_id: str,
) -> EvidencePackageReadReceipt:
    receipt = _revalidate_evidence_read(receipt)
    storage_ref = write_receipt.storage_ref
    if storage_ref is None:
        raise RecordedSmokeReceiptValidationError(
            "evidence readback is missing the write storage identity"
        )
    content = canonical_evidence_package_bytes(document)
    _require(
        receipt.storage_ref == storage_ref,
        "evidence readback storage identity check failed",
    )
    _require(
        canonical_evidence_package_bytes(receipt.document) == content,
        "evidence readback document content check failed",
    )
    _validate_read_artifact_receipt(
        receipt.artifact_store_receipt,
        profile_id=storage_ref.profile_id,
        namespace_id=storage_ref.namespace_id,
        object_key=storage_ref.object_key,
        manifest_sha256=storage_ref.manifest_sha256,
        content=content,
        producer_ref=producer_ref,
        producing_run_id=producing_run_id,
        authorization_receipt_ref=(
            write_receipt.artifact_store_receipt.authorization_receipt_ref
        ),
        label="evidence readback",
    )
    return receipt


def _validate_write_artifact_receipt(
    receipt: ObjectStoreWriteReceipt,
    *,
    profile_id: str,
    namespace_id: str,
    object_key: str,
    manifest_sha256: str,
    content: bytes,
    producer_ref: str,
    producing_run_id: str,
    label: str,
) -> None:
    content_sha256 = sha256(content).hexdigest()
    _require(receipt.status == ObjectStoreWriteStatus.STORED, f"{label} was denied")
    _require(
        receipt.profile_id == profile_id and receipt.namespace_id == namespace_id,
        f"{label} storage identity check failed",
    )
    _require(receipt.object_key == object_key, f"{label} object identity check failed")
    _require(
        receipt.content_sha256 == content_sha256
        and receipt.manifest_sha256 == manifest_sha256
        and receipt.byte_size == len(content),
        f"{label} artifact digest check failed",
    )
    _require(receipt.producer_ref == producer_ref, f"{label} producer identity check failed")
    _validate_authorization_ref(receipt.authorization_receipt_ref, label=label)
    _require(
        not receipt.shared_infrastructure_touched,
        f"{label} touched shared infrastructure",
    )
    _require(
        receipt.persistent_write_scope == "local_object_store_only",
        f"{label} persistent write scope check failed",
    )
    artifact_receipt = receipt.artifact_receipt
    _require(artifact_receipt is not None, f"{label} artifact identity is missing")
    assert artifact_receipt is not None
    _require(
        artifact_receipt.sha256 == content_sha256
        and artifact_receipt.byte_size == len(content)
        and artifact_receipt.producer_ref == producer_ref
        and artifact_receipt.producing_run_id == producing_run_id,
        f"{label} nested artifact identity check failed",
    )


def _validate_read_artifact_receipt(
    receipt: ObjectStoreReadReceipt,
    *,
    profile_id: str,
    namespace_id: str,
    object_key: str,
    manifest_sha256: str,
    content: bytes,
    producer_ref: str,
    producing_run_id: str,
    authorization_receipt_ref: DomainRef,
    label: str,
) -> None:
    content_sha256 = sha256(content).hexdigest()
    _require(
        receipt.profile_id == profile_id and receipt.namespace_id == namespace_id,
        f"{label} storage identity check failed",
    )
    _require(receipt.object_key == object_key, f"{label} object identity check failed")
    _require(
        receipt.content_sha256 == content_sha256
        and receipt.manifest_sha256 == manifest_sha256
        and receipt.content == content,
        f"{label} artifact digest check failed",
    )
    _require(
        receipt.producer_ref == producer_ref
        and receipt.producing_run_id == producing_run_id,
        f"{label} producer identity check failed",
    )
    _require(
        receipt.authorization_receipt_ref == authorization_receipt_ref,
        f"{label} authorization identity check failed",
    )
    _require(receipt.integrity_verified, f"{label} integrity flag is false")
    _require(
        not receipt.shared_infrastructure_touched,
        f"{label} touched shared infrastructure",
    )
    artifact_receipt = receipt.artifact_receipt
    _require(
        artifact_receipt.sha256 == content_sha256
        and artifact_receipt.byte_size == len(content)
        and artifact_receipt.producer_ref == producer_ref
        and artifact_receipt.producing_run_id == producing_run_id,
        f"{label} nested artifact identity check failed",
    )


def _revalidate_provenance_write(
    receipt: ProvenanceGraphWriteReceipt,
) -> ProvenanceGraphWriteReceipt:
    try:
        return ProvenanceGraphWriteReceipt.model_validate(
            receipt.model_dump(mode="python")
        )
    except ValueError as exc:
        raise RecordedSmokeReceiptValidationError(
            "provenance write receipt integrity check failed"
        ) from exc


def _revalidate_provenance_read(
    receipt: ProvenanceGraphReadReceipt,
) -> ProvenanceGraphReadReceipt:
    try:
        return ProvenanceGraphReadReceipt.model_validate(
            receipt.model_dump(mode="python")
        )
    except ValueError as exc:
        raise RecordedSmokeReceiptValidationError(
            "provenance readback receipt integrity check failed"
        ) from exc


def _revalidate_evidence_write(
    receipt: EvidencePackageWriteReceipt,
) -> EvidencePackageWriteReceipt:
    try:
        return EvidencePackageWriteReceipt.model_validate(
            receipt.model_dump(mode="python")
        )
    except ValueError as exc:
        raise RecordedSmokeReceiptValidationError(
            "evidence write receipt integrity check failed"
        ) from exc


def _revalidate_evidence_read(
    receipt: EvidencePackageReadReceipt,
) -> EvidencePackageReadReceipt:
    try:
        return EvidencePackageReadReceipt.model_validate(
            receipt.model_dump(mode="python")
        )
    except ValueError as exc:
        raise RecordedSmokeReceiptValidationError(
            "evidence readback receipt integrity check failed"
        ) from exc


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RecordedSmokeReceiptValidationError(message)


def _validate_authorization_ref(ref: DomainRef, *, label: str) -> None:
    _require(
        ref.ref_type == "authorization_receipt"
        and ref.ref_id.startswith("authorization.receipt."),
        f"{label} authorization identity check failed",
    )
