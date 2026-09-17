from __future__ import annotations

import json
from collections.abc import Iterable
from hashlib import sha256
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.artifact_provenance import EvidencePackageAssemblyModel
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.contracts import (
    ELIGIBILITY_RANK,
    EVIDENCE_LEVEL_CEILING,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateStatus,
)
from chem_compute_core.object_store import (
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
)
from chem_compute_core.provenance_store import ProvenanceGraphStorageRef

EVIDENCE_STORE_CONTRACT_VERSION = "chem_compute_core.evidence_store.v1"
_EVIDENCE_STORE_CONTRACT_VERSION_PATTERN = "^chem_compute_core\\.evidence_store\\.v1$"
_AUTHORIZATION_RECEIPT_PREFIX = "authorization.receipt.v1."
_EVIDENCE_OBJECT_PREFIX = "evidence/"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class EvidenceStoreError(RuntimeError):
    """Base error for persisted evidence reads and integrity failures."""


class EvidenceStoreNotFoundError(EvidenceStoreError):
    """Raised when a persisted evidence package cannot be found."""


class EvidenceStoreIntegrityError(EvidenceStoreError):
    """Raised when persisted evidence or its provenance binding is invalid."""


class EvidencePackageDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=EVIDENCE_STORE_CONTRACT_VERSION,
        pattern=_EVIDENCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    assembly: EvidencePackageAssemblyModel
    log_refs: tuple[DomainRef, ...] = Field(min_length=1)
    citation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    provenance_graph_ref: ProvenanceGraphStorageRef

    @field_validator("assembly")
    @classmethod
    def revalidate_assembly(
        cls,
        value: EvidencePackageAssemblyModel,
    ) -> EvidencePackageAssemblyModel:
        return EvidencePackageAssemblyModel.model_validate(
            value.model_dump(mode="python")
        )

    @field_validator("log_refs", "citation_refs")
    @classmethod
    def detach_refs(cls, values: tuple[DomainRef, ...]) -> tuple[DomainRef, ...]:
        return tuple(
            DomainRef.model_validate(value.model_dump(mode="python"))
            for value in values
        )

    @field_validator("provenance_graph_ref")
    @classmethod
    def revalidate_provenance_ref(
        cls,
        value: ProvenanceGraphStorageRef,
    ) -> ProvenanceGraphStorageRef:
        return ProvenanceGraphStorageRef.model_validate(
            value.model_dump(mode="python")
        )

    @model_validator(mode="after")
    def validate_bindings(self) -> EvidencePackageDocument:
        assembly = self.assembly
        package = assembly.evidence_package
        if not package.gate_refs:
            raise ValueError("persisted evidence requires validation gate refs")
        if len(assembly.gate_statuses) != len(package.gate_refs):
            raise ValueError("gate status count must match gate refs")
        if not assembly.authorization_receipt_refs:
            raise ValueError("persisted evidence requires authorization receipt refs")

        package_artifacts = {_ref_key(ref) for ref in package.artifact_refs}
        output_artifacts = {_ref_key(ref) for ref in assembly.output_artifact_refs}
        if package_artifacts != output_artifacts:
            raise ValueError(
                "evidence package artifact refs and output artifact refs must match"
            )
        if any(ref.ref_type != "artifact" for ref in package.artifact_refs):
            raise ValueError("evidence package output artifact refs must reference artifacts")
        if any(ref.ref_type != "artifact" for ref in self.log_refs):
            raise ValueError("evidence package log refs must reference artifacts")
        if any(
            ref.ref_type not in {"gate_result", "validation_gate"}
            for ref in package.gate_refs
        ):
            raise ValueError("evidence package gate refs must reference validation gates")
        for ref in assembly.authorization_receipt_refs:
            _validate_authorization_receipt_ref(ref)

        ref_groups = {
            "input refs": assembly.input_refs,
            "output artifact refs": assembly.output_artifact_refs,
            "parsed result refs": package.parsed_result_refs,
            "analysis result refs": package.analysis_result_refs,
            "gate refs": package.gate_refs,
            "authorization receipt refs": assembly.authorization_receipt_refs,
            "source quality refs": package.source_quality_refs,
            "log refs": self.log_refs,
            "citation refs": self.citation_refs,
        }
        if package.reference_state_ref is not None:
            ref_groups["reference state ref"] = (package.reference_state_ref,)
        for label, refs in ref_groups.items():
            _validate_unique_refs(label, refs)
        return self


class EvidencePackageProjection(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=EVIDENCE_STORE_CONTRACT_VERSION,
        pattern=_EVIDENCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    evidence_package_id: str = Field(min_length=1)
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility
    artifact_refs: tuple[DomainRef, ...] = Field(min_length=1)
    log_refs: tuple[DomainRef, ...] = Field(min_length=1)
    validation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    validation_statuses: tuple[GateStatus, ...] = Field(min_length=1)
    authorization_receipt_refs: tuple[DomainRef, ...] = Field(min_length=1)
    citation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    provenance_graph_id: str = Field(min_length=1)
    provenance_graph_sha256: str
    limitations: tuple[str, ...] = Field(min_length=1)
    read_only: Literal[True] = True
    claim_release_performed: Literal[False] = False
    side_effects: tuple[str, ...] = ()

    @field_validator("provenance_graph_sha256")
    @classmethod
    def validate_provenance_digest(cls, value: str) -> str:
        return _validated_sha256(value)

    @model_validator(mode="after")
    def validate_read_only_projection(self) -> EvidencePackageProjection:
        ceiling = EVIDENCE_LEVEL_CEILING[self.evidence_level]
        if (
            ELIGIBILITY_RANK[self.claim_eligibility_ceiling]
            > ELIGIBILITY_RANK[ceiling]
        ):
            raise ValueError(
                f"{self.evidence_level} evidence cannot support "
                f"{self.claim_eligibility_ceiling} claims"
            )
        if self.side_effects:
            raise ValueError("evidence projection side effects must be empty")
        return self


class EvidencePackageWriteRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    document: EvidencePackageDocument
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    producer_ref: str = Field(min_length=1)
    producing_run_id: str | None = None
    idempotency_key: str = Field(min_length=1)
    expected_existing_manifest_sha256: str | None = None

    @field_validator("document")
    @classmethod
    def revalidate_document(
        cls,
        value: EvidencePackageDocument,
    ) -> EvidencePackageDocument:
        return _revalidated_document(value)

    @field_validator("expected_existing_manifest_sha256")
    @classmethod
    def validate_existing_manifest_digest(cls, value: str | None) -> str | None:
        return _validated_sha256(value) if value is not None else None


class EvidencePackageStorageRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=EVIDENCE_STORE_CONTRACT_VERSION,
        pattern=_EVIDENCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    evidence_package_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    content_sha256: str
    manifest_sha256: str

    @field_validator("content_sha256", "manifest_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validated_sha256(value)

    @model_validator(mode="after")
    def validate_object_key(self) -> EvidencePackageStorageRef:
        if self.object_key != evidence_package_object_key(self.content_sha256):
            raise ValueError("evidence storage object key must match content hash")
        return self


class EvidencePackageWriteReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=EVIDENCE_STORE_CONTRACT_VERSION,
        pattern=_EVIDENCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    evidence_package_id: str = Field(min_length=1)
    evidence_package_sha256: str
    status: ObjectStoreWriteStatus
    storage_ref: EvidencePackageStorageRef | None = None
    artifact_store_receipt: ObjectStoreWriteReceipt
    blockers: tuple[str, ...] = ()

    @field_validator("evidence_package_sha256")
    @classmethod
    def validate_package_digest(cls, value: str) -> str:
        return _validated_sha256(value)

    @model_validator(mode="after")
    def validate_write_receipt(self) -> EvidencePackageWriteReceipt:
        artifact_receipt = ObjectStoreWriteReceipt.model_validate(
            self.artifact_store_receipt.model_dump(mode="python")
        )
        if self.status != artifact_receipt.status:
            raise ValueError("evidence and artifact-store write status must match")
        if self.blockers != artifact_receipt.blockers:
            raise ValueError("evidence and artifact-store blockers must match")
        if artifact_receipt.content_sha256 != self.evidence_package_sha256:
            raise ValueError(
                "artifact-store content hash must match evidence package hash"
            )
        if artifact_receipt.object_key != evidence_package_object_key(
            self.evidence_package_sha256
        ):
            raise ValueError(
                "artifact-store object key must match evidence package hash"
            )
        if self.status == ObjectStoreWriteStatus.STORED:
            if self.storage_ref is None:
                raise ValueError("stored evidence requires a storage ref")
            storage_ref = EvidencePackageStorageRef.model_validate(
                self.storage_ref.model_dump(mode="python")
            )
            if storage_ref.evidence_package_id != self.evidence_package_id:
                raise ValueError("stored evidence package IDs must match")
            if storage_ref.content_sha256 != self.evidence_package_sha256:
                raise ValueError("stored evidence content hash must match package hash")
            if artifact_receipt.profile_id != storage_ref.profile_id:
                raise ValueError("artifact-store profile must match evidence storage ref")
            if artifact_receipt.namespace_id != storage_ref.namespace_id:
                raise ValueError(
                    "artifact-store namespace must match evidence storage ref"
                )
            if artifact_receipt.object_key != storage_ref.object_key:
                raise ValueError(
                    "artifact-store object key must match evidence storage ref"
                )
            if artifact_receipt.content_sha256 != storage_ref.content_sha256:
                raise ValueError(
                    "artifact-store content hash must match evidence storage ref"
                )
            if artifact_receipt.manifest_sha256 != storage_ref.manifest_sha256:
                raise ValueError(
                    "artifact-store manifest hash must match evidence storage ref"
                )
        elif self.storage_ref is not None:
            raise ValueError("denied evidence writes cannot expose a storage ref")
        return self


class EvidencePackageReadRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    storage_ref: EvidencePackageStorageRef


class EvidencePackageReadReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=EVIDENCE_STORE_CONTRACT_VERSION,
        pattern=_EVIDENCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    storage_ref: EvidencePackageStorageRef
    document: EvidencePackageDocument
    projection: EvidencePackageProjection
    artifact_store_receipt: ObjectStoreReadReceipt
    integrity_verified: Literal[True] = True

    @model_validator(mode="after")
    def validate_read_receipt(self) -> EvidencePackageReadReceipt:
        storage_ref = EvidencePackageStorageRef.model_validate(
            self.storage_ref.model_dump(mode="python")
        )
        document = _revalidated_document(self.document)
        projection = EvidencePackageProjection.model_validate(
            self.projection.model_dump(mode="python")
        )
        artifact_receipt = ObjectStoreReadReceipt.model_validate(
            self.artifact_store_receipt.model_dump(mode="python")
        )
        package_id = document.assembly.evidence_package.evidence_package_id
        if package_id != storage_ref.evidence_package_id:
            raise ValueError("read evidence package ID must match storage ref")
        if projection.evidence_package_id != package_id:
            raise ValueError("read evidence projection ID must match document")
        if projection != project_evidence_package(document):
            raise ValueError("read evidence projection must match document")
        if not artifact_receipt.integrity_verified:
            raise ValueError("artifact read integrity was not verified")
        if artifact_receipt.profile_id != storage_ref.profile_id:
            raise ValueError("artifact read profile must match evidence storage ref")
        if artifact_receipt.namespace_id != storage_ref.namespace_id:
            raise ValueError("artifact read namespace must match evidence storage ref")
        if artifact_receipt.object_key != storage_ref.object_key:
            raise ValueError("artifact read object key must match evidence storage ref")
        if artifact_receipt.content_sha256 != storage_ref.content_sha256:
            raise ValueError("artifact read content hash must match evidence storage ref")
        if artifact_receipt.manifest_sha256 != storage_ref.manifest_sha256:
            raise ValueError("artifact read manifest hash must match evidence storage ref")
        if sha256(artifact_receipt.content).hexdigest() != storage_ref.content_sha256:
            raise ValueError("artifact read bytes must match evidence content hash")
        if artifact_receipt.content != canonical_evidence_package_bytes(document):
            raise ValueError("artifact read bytes must match evidence document")
        return self


@runtime_checkable
class EvidenceStore(Protocol):
    contract_version: str
    profile_id: str

    def write(self, request: EvidencePackageWriteRequest) -> EvidencePackageWriteReceipt: ...

    def read(self, request: EvidencePackageReadRequest) -> EvidencePackageReadReceipt: ...


def canonical_evidence_package_bytes(document: EvidencePackageDocument) -> bytes:
    document = _revalidated_document(document)
    payload = document.model_dump(mode="json")
    assembly = payload["assembly"]
    package = assembly["evidence_package"]

    for field_name in (
        "artifact_refs",
        "parsed_result_refs",
        "analysis_result_refs",
        "source_quality_refs",
    ):
        package[field_name] = _sorted_ref_payloads(package[field_name])
    for field_name in (
        "input_refs",
        "output_artifact_refs",
        "authorization_receipt_refs",
    ):
        assembly[field_name] = _sorted_ref_payloads(assembly[field_name])
    payload["log_refs"] = _sorted_ref_payloads(payload["log_refs"])
    payload["citation_refs"] = _sorted_ref_payloads(payload["citation_refs"])

    gate_pairs = sorted(
        zip(package["gate_refs"], assembly["gate_statuses"], strict=True),
        key=lambda pair: (pair[0]["ref_type"], pair[0]["ref_id"]),
    )
    package["gate_refs"] = [ref for ref, _ in gate_pairs]
    assembly["gate_statuses"] = [status for _, status in gate_pairs]

    serialized = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return f"{serialized}\n".encode()


def evidence_package_sha256(document: EvidencePackageDocument) -> str:
    return sha256(canonical_evidence_package_bytes(document)).hexdigest()


def evidence_package_object_key(content_sha256: str) -> str:
    return f"{_EVIDENCE_OBJECT_PREFIX}{_validated_sha256(content_sha256)}.json"


def project_evidence_package(
    document: EvidencePackageDocument,
) -> EvidencePackageProjection:
    document = _revalidated_document(document)
    assembly = document.assembly
    package = assembly.evidence_package
    gate_pairs = sorted(
        zip(package.gate_refs, assembly.gate_statuses, strict=True),
        key=lambda pair: (pair[0].ref_type, pair[0].ref_id),
    )
    return EvidencePackageProjection(
        evidence_package_id=package.evidence_package_id,
        evidence_level=package.evidence_level,
        claim_eligibility_ceiling=package.claim_eligibility_ceiling,
        artifact_refs=_sorted_refs(package.artifact_refs),
        log_refs=_sorted_refs(document.log_refs),
        validation_refs=tuple(ref.model_copy(deep=True) for ref, _ in gate_pairs),
        validation_statuses=tuple(status for _, status in gate_pairs),
        authorization_receipt_refs=_sorted_refs(
            assembly.authorization_receipt_refs
        ),
        citation_refs=_sorted_refs(document.citation_refs),
        provenance_graph_id=document.provenance_graph_ref.graph_id,
        provenance_graph_sha256=document.provenance_graph_ref.content_sha256,
        limitations=tuple(package.limitations),
    )


def _revalidated_document(document: EvidencePackageDocument) -> EvidencePackageDocument:
    return EvidencePackageDocument.model_validate(document.model_dump(mode="python"))


def _sorted_refs(refs: Iterable[DomainRef]) -> tuple[DomainRef, ...]:
    return tuple(
        sorted(
            (ref.model_copy(deep=True) for ref in refs),
            key=lambda ref: (ref.ref_type, ref.ref_id),
        )
    )


def _sorted_ref_payloads(refs: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(refs, key=lambda ref: (ref["ref_type"], ref["ref_id"]))


def _validate_unique_refs(label: str, refs: Iterable[DomainRef]) -> None:
    try:
        keys = [_ref_key(ref) for ref in refs]
    except ValueError as exc:
        raise ValueError(f"{label} must contain non-empty refs") from exc
    if len(keys) != len(set(keys)):
        raise ValueError(f"{label} must be unique")


def _validate_authorization_receipt_ref(ref: DomainRef) -> None:
    if ref.ref_type != "authorization_receipt":
        raise ValueError("authorization receipt refs must reference receipts")
    if not ref.ref_id.startswith(_AUTHORIZATION_RECEIPT_PREFIX):
        raise ValueError("authorization receipt ref_id must use the v1 prefix")
    _validated_sha256(ref.ref_id.removeprefix(_AUTHORIZATION_RECEIPT_PREFIX))


def _ref_key(ref: DomainRef) -> tuple[str, str]:
    if not ref.ref_id or not ref.ref_type:
        raise ValueError("evidence refs must be non-empty")
    return (ref.ref_type, ref.ref_id)


def _validated_sha256(value: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"value must match {_SHA256_PATTERN}")
    return value
