from __future__ import annotations

import json
from collections.abc import Iterable
from enum import StrEnum
from hashlib import sha256
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.contracts import DomainRef, ResultPackage
from chem_compute_core.object_store import (
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
)

PROVENANCE_STORE_CONTRACT_VERSION = "chem_compute_core.provenance_store.v1"
_PROVENANCE_STORE_CONTRACT_VERSION_PATTERN = (
    "^chem_compute_core\\.provenance_store\\.v1$"
)
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_AUTHORIZATION_RECEIPT_PREFIX = "authorization.receipt.v1."
_PROVENANCE_OBJECT_PREFIX = "provenance/"


class ProvenanceStoreError(RuntimeError):
    """Base error for persisted provenance reads and integrity failures."""


class ProvenanceStoreNotFoundError(ProvenanceStoreError):
    """Raised when a persisted provenance graph cannot be found."""


class ProvenanceStoreIntegrityError(ProvenanceStoreError):
    """Raised when persisted provenance bytes or lineage fail verification."""


class ProvenanceNodeRole(StrEnum):
    RESULT_PACKAGE = "result_package"
    INPUT = "input"
    OUTPUT = "output"
    LOG = "log"
    VALIDATION = "validation"
    AUTHORIZATION_RECEIPT = "authorization_receipt"
    PRODUCING_NODE = "producing_node"
    EVIDENCE = "evidence"
    CLAIM = "claim"


class ProvenanceRelation(StrEnum):
    INPUT = "input"
    OUTPUT = "output"
    LOG = "log"
    VALIDATION = "validation"
    AUTHORIZATION_RECEIPT = "authorization_receipt"
    PRODUCING_NODE = "producing_node"
    EVIDENCE = "evidence"
    CLAIM = "claim"


_REQUIRED_LINEAGE_ROLES = frozenset(
    {
        ProvenanceNodeRole.INPUT,
        ProvenanceNodeRole.OUTPUT,
        ProvenanceNodeRole.LOG,
        ProvenanceNodeRole.VALIDATION,
        ProvenanceNodeRole.AUTHORIZATION_RECEIPT,
        ProvenanceNodeRole.PRODUCING_NODE,
        ProvenanceNodeRole.EVIDENCE,
    }
)

_ROLE_REF_TYPES: dict[ProvenanceNodeRole, frozenset[str]] = {
    ProvenanceNodeRole.RESULT_PACKAGE: frozenset({"result_package"}),
    ProvenanceNodeRole.INPUT: frozenset({"artifact"}),
    ProvenanceNodeRole.OUTPUT: frozenset({"artifact"}),
    ProvenanceNodeRole.LOG: frozenset({"artifact"}),
    ProvenanceNodeRole.VALIDATION: frozenset({"gate_result"}),
    ProvenanceNodeRole.AUTHORIZATION_RECEIPT: frozenset(
        {"authorization_receipt"}
    ),
    ProvenanceNodeRole.PRODUCING_NODE: frozenset(
        {"node", "task_node", "execution_attempt", "run"}
    ),
    ProvenanceNodeRole.EVIDENCE: frozenset(
        {"evidence_package", "evidence_record"}
    ),
    ProvenanceNodeRole.CLAIM: frozenset({"claim"}),
}


class ProvenanceGraphNode(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: DomainRef
    role: ProvenanceNodeRole

    @field_validator("ref")
    @classmethod
    def detach_ref(cls, value: DomainRef) -> DomainRef:
        return value.model_copy(deep=True)

    @model_validator(mode="after")
    def validate_role_ref_type(self) -> ProvenanceGraphNode:
        if not self.ref.ref_id or not self.ref.ref_type:
            raise ValueError("provenance node refs must be non-empty")
        if self.ref.ref_type not in _ROLE_REF_TYPES[self.role]:
            raise ValueError(
                f"{self.role.value} provenance nodes cannot reference "
                f"{self.ref.ref_type}"
            )
        if self.role == ProvenanceNodeRole.AUTHORIZATION_RECEIPT:
            if not self.ref.ref_id.startswith(_AUTHORIZATION_RECEIPT_PREFIX):
                raise ValueError("authorization receipt ref_id must use the v1 prefix")
            _validated_sha256(
                self.ref.ref_id.removeprefix(_AUTHORIZATION_RECEIPT_PREFIX)
            )
        return self


class ProvenanceGraphEdge(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_ref: DomainRef
    target_ref: DomainRef
    relation: ProvenanceRelation

    @field_validator("source_ref", "target_ref")
    @classmethod
    def detach_ref(cls, value: DomainRef) -> DomainRef:
        return value.model_copy(deep=True)


class ProvenanceGraph(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=PROVENANCE_STORE_CONTRACT_VERSION,
        pattern=_PROVENANCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    graph_id: str = Field(min_length=1)
    result_package_id: str = Field(min_length=1)
    result_state: str = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)
    nodes: list[ProvenanceGraphNode] = Field(min_length=1)
    edges: list[ProvenanceGraphEdge] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_lineage(self) -> ProvenanceGraph:
        node_by_key: dict[tuple[str, str], ProvenanceGraphNode] = {}
        for node in self.nodes:
            key = _ref_key(node.ref)
            if key in node_by_key:
                raise ValueError("provenance graph nodes must be unique")
            node_by_key[key] = node

        roots = [
            node for node in self.nodes if node.role == ProvenanceNodeRole.RESULT_PACKAGE
        ]
        if len(roots) != 1:
            raise ValueError("provenance graph requires one result package root")
        root = roots[0]
        if root.ref.ref_id != self.result_package_id:
            raise ValueError("result package root must match result_package_id")
        root_key = _ref_key(root.ref)

        edge_keys: set[tuple[tuple[str, str], tuple[str, str], str]] = set()
        adjacency: dict[tuple[str, str], list[tuple[str, str]]] = {
            key: [] for key in node_by_key
        }
        edges_by_source: dict[tuple[str, str], list[ProvenanceGraphEdge]] = {
            key: [] for key in node_by_key
        }
        for edge in self.edges:
            source_key = _ref_key(edge.source_ref)
            target_key = _ref_key(edge.target_ref)
            edge_key = (source_key, target_key, edge.relation.value)
            if edge_key in edge_keys:
                raise ValueError("provenance graph edges must be unique")
            edge_keys.add(edge_key)
            if source_key not in node_by_key:
                raise ValueError(f"orphan provenance source: {_format_ref(source_key)}")
            if target_key not in node_by_key:
                raise ValueError(f"orphan provenance target: {_format_ref(target_key)}")
            adjacency[source_key].append(target_key)
            edges_by_source[source_key].append(edge)

        _reject_cycles(adjacency)

        for node_key, node in node_by_key.items():
            node_edges = edges_by_source[node_key]
            if node_key == root_key:
                if node_edges:
                    raise ValueError("result package root cannot be a provenance source")
                continue
            if len(node_edges) != 1:
                raise ValueError("each provenance node must have one result package edge")
            edge = node_edges[0]
            if _ref_key(edge.target_ref) != root_key:
                raise ValueError("provenance edges must target the result package root")
            if edge.relation.value != node.role.value:
                raise ValueError("provenance relation must match the source node role")

        present_roles = {node.role for node in self.nodes}
        missing_roles = sorted(
            role.value for role in _REQUIRED_LINEAGE_ROLES - present_roles
        )
        if missing_roles:
            raise ValueError(
                "provenance graph is missing required roles: " + ", ".join(missing_roles)
            )
        return self


class ResultPackageLineage(BaseModel):
    model_config = ConfigDict(frozen=True)

    graph_id: str = Field(min_length=1)
    result_package: ResultPackage
    input_refs: tuple[DomainRef, ...] = Field(min_length=1)
    output_refs: tuple[DomainRef, ...] = Field(min_length=1)
    log_refs: tuple[DomainRef, ...] = Field(min_length=1)
    validation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    authorization_receipt_refs: tuple[DomainRef, ...] = Field(min_length=1)
    producing_node_refs: tuple[DomainRef, ...] = Field(min_length=1)


class ProvenanceGraphWriteRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    graph: ProvenanceGraph
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    producer_ref: str = Field(min_length=1)
    producing_run_id: str | None = None
    idempotency_key: str = Field(min_length=1)
    expected_existing_manifest_sha256: str | None = None

    @field_validator("expected_existing_manifest_sha256")
    @classmethod
    def validate_existing_manifest_digest(cls, value: str | None) -> str | None:
        return _validated_sha256(value) if value is not None else None


class ProvenanceGraphStorageRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=PROVENANCE_STORE_CONTRACT_VERSION,
        pattern=_PROVENANCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    graph_id: str = Field(min_length=1)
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
    def validate_object_key(self) -> ProvenanceGraphStorageRef:
        if self.object_key != provenance_graph_object_key(self.content_sha256):
            raise ValueError("provenance storage object key must match content hash")
        return self


class ProvenanceGraphWriteReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=PROVENANCE_STORE_CONTRACT_VERSION,
        pattern=_PROVENANCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    graph_id: str = Field(min_length=1)
    graph_sha256: str
    status: ObjectStoreWriteStatus
    storage_ref: ProvenanceGraphStorageRef | None = None
    artifact_store_receipt: ObjectStoreWriteReceipt
    blockers: tuple[str, ...] = ()

    @field_validator("graph_sha256")
    @classmethod
    def validate_graph_digest(cls, value: str) -> str:
        return _validated_sha256(value)

    @model_validator(mode="after")
    def validate_write_receipt(self) -> ProvenanceGraphWriteReceipt:
        if self.status != self.artifact_store_receipt.status:
            raise ValueError("provenance and artifact-store write status must match")
        if self.blockers != self.artifact_store_receipt.blockers:
            raise ValueError("provenance and artifact-store blockers must match")
        if self.status == ObjectStoreWriteStatus.STORED:
            if self.storage_ref is None:
                raise ValueError("stored provenance requires a storage ref")
            if self.storage_ref.graph_id != self.graph_id:
                raise ValueError("stored provenance graph IDs must match")
            if self.storage_ref.content_sha256 != self.graph_sha256:
                raise ValueError("stored provenance content hash must match graph hash")
        elif self.storage_ref is not None:
            raise ValueError("denied provenance writes cannot expose a storage ref")
        return self


class ProvenanceGraphReadRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    storage_ref: ProvenanceGraphStorageRef


class ProvenanceGraphReadReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=PROVENANCE_STORE_CONTRACT_VERSION,
        pattern=_PROVENANCE_STORE_CONTRACT_VERSION_PATTERN,
    )
    storage_ref: ProvenanceGraphStorageRef
    graph: ProvenanceGraph
    result_lineage: ResultPackageLineage
    artifact_store_receipt: ObjectStoreReadReceipt
    integrity_verified: bool = True

    @model_validator(mode="after")
    def validate_read_receipt(self) -> ProvenanceGraphReadReceipt:
        if self.graph.graph_id != self.storage_ref.graph_id:
            raise ValueError("read provenance graph ID must match storage ref")
        if self.result_lineage.graph_id != self.graph.graph_id:
            raise ValueError("result lineage graph ID must match provenance graph")
        if self.artifact_store_receipt.content_sha256 != self.storage_ref.content_sha256:
            raise ValueError("artifact read content hash must match storage ref")
        if self.artifact_store_receipt.manifest_sha256 != self.storage_ref.manifest_sha256:
            raise ValueError("artifact read manifest hash must match storage ref")
        return self


@runtime_checkable
class ProvenanceStore(Protocol):
    contract_version: str
    profile_id: str

    def write(self, request: ProvenanceGraphWriteRequest) -> ProvenanceGraphWriteReceipt: ...

    def read(self, request: ProvenanceGraphReadRequest) -> ProvenanceGraphReadReceipt: ...


def canonical_provenance_graph_bytes(graph: ProvenanceGraph) -> bytes:
    validated_graph = _revalidated_graph(graph)
    payload = validated_graph.model_dump(mode="json")
    payload["nodes"] = sorted(
        payload["nodes"],
        key=lambda node: (
            node["role"],
            node["ref"]["ref_type"],
            node["ref"]["ref_id"],
        ),
    )
    payload["edges"] = sorted(
        payload["edges"],
        key=lambda edge: (
            edge["relation"],
            edge["source_ref"]["ref_type"],
            edge["source_ref"]["ref_id"],
            edge["target_ref"]["ref_type"],
            edge["target_ref"]["ref_id"],
        ),
    )
    serialized = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return f"{serialized}\n".encode()


def reconstruct_result_package(graph: ProvenanceGraph) -> ResultPackageLineage:
    graph = _revalidated_graph(graph)
    refs_by_role = {
        role: _sorted_refs(node.ref for node in graph.nodes if node.role == role)
        for role in ProvenanceNodeRole
    }
    result_package = ResultPackage(
        result_package_id=graph.result_package_id,
        result_state=graph.result_state,
        evidence_refs=list(refs_by_role[ProvenanceNodeRole.EVIDENCE]),
        claim_refs=list(refs_by_role[ProvenanceNodeRole.CLAIM]),
        limitations=list(graph.limitations),
    )
    return ResultPackageLineage(
        graph_id=graph.graph_id,
        result_package=result_package,
        input_refs=refs_by_role[ProvenanceNodeRole.INPUT],
        output_refs=refs_by_role[ProvenanceNodeRole.OUTPUT],
        log_refs=refs_by_role[ProvenanceNodeRole.LOG],
        validation_refs=refs_by_role[ProvenanceNodeRole.VALIDATION],
        authorization_receipt_refs=refs_by_role[
            ProvenanceNodeRole.AUTHORIZATION_RECEIPT
        ],
        producing_node_refs=refs_by_role[ProvenanceNodeRole.PRODUCING_NODE],
    )


def provenance_graph_sha256(graph: ProvenanceGraph) -> str:
    return sha256(canonical_provenance_graph_bytes(graph)).hexdigest()


def provenance_graph_object_key(content_sha256: str) -> str:
    return f"{_PROVENANCE_OBJECT_PREFIX}{_validated_sha256(content_sha256)}.json"


def _revalidated_graph(graph: ProvenanceGraph) -> ProvenanceGraph:
    return ProvenanceGraph.model_validate(graph.model_dump(mode="python"))


def _sorted_refs(refs: Iterable[DomainRef]) -> tuple[DomainRef, ...]:
    return tuple(
        sorted(
            refs,
            key=lambda ref: (ref.ref_type, ref.ref_id),
        )
    )


def _ref_key(ref: DomainRef) -> tuple[str, str]:
    return (ref.ref_type, ref.ref_id)


def _format_ref(ref_key: tuple[str, str]) -> str:
    return f"{ref_key[0]}:{ref_key[1]}"


def _reject_cycles(
    adjacency: dict[tuple[str, str], list[tuple[str, str]]],
) -> None:
    visiting: set[tuple[str, str]] = set()
    visited: set[tuple[str, str]] = set()

    def visit(ref_key: tuple[str, str], trail: list[tuple[str, str]]) -> None:
        if ref_key in visited:
            return
        if ref_key in visiting:
            cycle = " -> ".join(_format_ref(item) for item in [*trail, ref_key])
            raise ValueError(f"cyclic provenance graph: {cycle}")
        visiting.add(ref_key)
        for target_key in adjacency.get(ref_key, []):
            visit(target_key, [*trail, ref_key])
        visiting.remove(ref_key)
        visited.add(ref_key)

    for ref_key in adjacency:
        visit(ref_key, [])


def _validated_sha256(value: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"value must match {_SHA256_PATTERN}")
    return value
