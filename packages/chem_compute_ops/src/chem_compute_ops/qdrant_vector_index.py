from __future__ import annotations

import hashlib
import json
import math
import os
from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, Severity
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import (
    ApiException,
    ResponseHandlingException,
    UnexpectedResponse,
)

from chem_compute_core import (
    VECTOR_INDEX_CONTRACT_VERSION,
    VectorIndexBackend,
    VectorIndexDistance,
    VectorIndexProfile,
    VectorIndexRebuildReceipt,
    VectorIndexRebuildRequest,
    VectorIndexRebuildStatus,
    VectorIndexRecord,
    VectorIndexRollbackPlan,
    VectorIndexRollbackReceipt,
    VectorIndexRollbackRequest,
    VectorIndexRollbackStatus,
    VectorIndexSnapshotMetadata,
    vector_index_rebuild_sha256,
)

_ClientFactory = Callable[[VectorIndexProfile, str | None], Any]


class _QdrantOperationError(RuntimeError):
    pass


_QDRANT_ERRORS = (
    ApiException,
    ResponseHandlingException,
    UnexpectedResponse,
    _QdrantOperationError,
)


class _SecretResolutionError(ValueError):
    pass


class QdrantVectorIndexAdapter:
    contract_version = VECTOR_INDEX_CONTRACT_VERSION

    def __init__(
        self,
        profile: VectorIndexProfile,
        *,
        ticket: AuthorizationTicketModel | None,
        operator: str,
        purpose: str,
        client_factory: _ClientFactory | None = None,
        secret_resolver: Callable[[Any], str | None] | None = None,
    ) -> None:
        if profile.backend != VectorIndexBackend.QDRANT:
            raise ValueError("Qdrant vector adapter requires a Qdrant profile")
        self.profile = profile
        self.ticket = ticket
        self.operator = operator
        self.purpose = purpose
        self._client_factory = client_factory or _build_qdrant_client
        self._secret_resolver = secret_resolver
        self._authorization_receipts = AuthorizationReceiptJournal()

    def get_authorization_receipt(
        self, receipt_ref: DomainRef | str
    ) -> AuthorizationEvidenceReceiptModel:
        return self._authorization_receipts.get(receipt_ref)

    def authorization_receipt_refs(self) -> tuple[DomainRef, ...]:
        return tuple(self._authorization_receipts.refs())

    def rebuild(self, request: VectorIndexRebuildRequest) -> VectorIndexRebuildReceipt:
        record_set_sha256 = vector_index_rebuild_sha256(request)
        command = _rebuild_command(self.profile, request)
        blockers: list[str] = []
        if request.profile != self.profile:
            blockers.append("adapter_profile_mismatch")
        authorized, authorization_ref = self._authorize(
            action="vector_index.rebuild",
            command=command,
            authoritative_refs=[
                request.authoritative_source_ref,
                record_set_sha256,
                *(record.source_ref for record in request.records),
                *(
                    artifact_ref
                    for record in request.records
                    for artifact_ref in record.artifact_receipt_refs
                ),
            ],
            requested_resources={"vector_count": len(request.records)},
        )
        authorization_receipt = self.get_authorization_receipt(authorization_ref)
        blockers.extend(authorization_receipt.blockers)
        unique_blockers = tuple(dict.fromkeys(blockers))
        gate = _vector_gate(
            gate_id="core.vector_index.rebuild",
            authorization_receipt=authorization_receipt,
            blockers=unique_blockers,
            pass_message="Qdrant vector-index rebuild authorized.",
            fail_message="Qdrant vector-index rebuild denied.",
        )
        if not authorized or unique_blockers:
            return self._rebuild_receipt(
                request=request,
                status=VectorIndexRebuildStatus.DENIED,
                record_set_sha256=record_set_sha256,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                blockers=unique_blockers,
            )

        target_collection = _physical_collection_name(
            self.profile.collection_name,
            record_set_sha256,
        )
        try:
            client = self._client()
            active_collection = _active_collection(client, self.profile.collection_name)
            if active_collection == target_collection:
                verification_blockers = _collection_blockers(
                    client,
                    collection_name=target_collection,
                    request=request,
                    record_set_sha256=record_set_sha256,
                )
                if verification_blockers:
                    return self._rebuild_receipt(
                        request=request,
                        status=VectorIndexRebuildStatus.FAILED,
                        record_set_sha256=record_set_sha256,
                        authorization_gate=gate,
                        authorization_receipt_ref=authorization_ref,
                        active_collection_name=active_collection,
                        previous_collection_name=active_collection,
                        blockers=verification_blockers,
                        failure_class="active_collection_drift",
                    )
                return self._rebuild_receipt(
                    request=request,
                    status=VectorIndexRebuildStatus.UNCHANGED,
                    record_set_sha256=record_set_sha256,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    active_collection_name=active_collection,
                    previous_collection_name=active_collection,
                    idempotent_replay=True,
                )

            collection_created = False
            if _collection_exists(client, target_collection):
                verification_blockers = _collection_blockers(
                    client,
                    collection_name=target_collection,
                    request=request,
                    record_set_sha256=record_set_sha256,
                )
                if verification_blockers:
                    return self._rebuild_receipt(
                        request=request,
                        status=VectorIndexRebuildStatus.FAILED,
                        record_set_sha256=record_set_sha256,
                        authorization_gate=gate,
                        authorization_receipt_ref=authorization_ref,
                        active_collection_name=active_collection,
                        previous_collection_name=active_collection,
                        blockers=verification_blockers,
                        failure_class="staging_collection_conflict",
                    )
            else:
                created = client.create_collection(
                    collection_name=target_collection,
                    vectors_config=models.VectorParams(
                        size=self.profile.dimension,
                        distance=_qdrant_distance(self.profile.distance),
                    ),
                    metadata={
                        "chem_compute_contract": VECTOR_INDEX_CONTRACT_VERSION,
                        "record_set_sha256": record_set_sha256,
                        "authoritative_source_ref": request.authoritative_source_ref,
                    },
                    timeout=self.profile.timeout_seconds,
                )
                if not created:
                    return self._rebuild_receipt(
                        request=request,
                        status=VectorIndexRebuildStatus.FAILED,
                        record_set_sha256=record_set_sha256,
                        authorization_gate=gate,
                        authorization_receipt_ref=authorization_ref,
                        active_collection_name=active_collection,
                        previous_collection_name=active_collection,
                        blockers=("qdrant_collection_create_failed",),
                        failure_class="qdrant_collection_create_failed",
                    )
                collection_created = True
                client.upsert(
                    collection_name=target_collection,
                    points=_qdrant_points(request, record_set_sha256),
                    wait=True,
                    timeout=self.profile.timeout_seconds,
                )
                verification_blockers = _collection_blockers(
                    client,
                    collection_name=target_collection,
                    request=request,
                    record_set_sha256=record_set_sha256,
                )
                if verification_blockers:
                    return self._rebuild_receipt(
                        request=request,
                        status=VectorIndexRebuildStatus.FAILED,
                        record_set_sha256=record_set_sha256,
                        authorization_gate=gate,
                        authorization_receipt_ref=authorization_ref,
                        active_collection_name=active_collection,
                        previous_collection_name=active_collection,
                        blockers=verification_blockers,
                        failure_class="staging_collection_readback_failed",
                        rebuild_performed=True,
                    )

            snapshot = None
            if active_collection is not None:
                snapshot_description = client.create_snapshot(
                    collection_name=active_collection,
                    wait=True,
                )
                if snapshot_description is None:
                    return self._rebuild_receipt(
                        request=request,
                        status=VectorIndexRebuildStatus.FAILED,
                        record_set_sha256=record_set_sha256,
                        authorization_gate=gate,
                        authorization_receipt_ref=authorization_ref,
                        active_collection_name=active_collection,
                        previous_collection_name=active_collection,
                        blockers=("qdrant_snapshot_create_failed",),
                        failure_class="qdrant_snapshot_create_failed",
                        rebuild_performed=collection_created,
                    )
                snapshot = _snapshot_metadata(active_collection, snapshot_description)
                if not _snapshot_exists(client, snapshot):
                    return self._rebuild_receipt(
                        request=request,
                        status=VectorIndexRebuildStatus.FAILED,
                        record_set_sha256=record_set_sha256,
                        authorization_gate=gate,
                        authorization_receipt_ref=authorization_ref,
                        active_collection_name=active_collection,
                        previous_collection_name=active_collection,
                        snapshot=snapshot,
                        blockers=("qdrant_snapshot_readback_failed",),
                        failure_class="qdrant_snapshot_readback_failed",
                        rebuild_performed=collection_created,
                        snapshot_created=True,
                    )

            _switch_alias(
                client,
                alias_name=self.profile.collection_name,
                active_collection_name=active_collection,
                target_collection_name=target_collection,
                timeout_seconds=self.profile.timeout_seconds,
            )
            if _active_collection(client, self.profile.collection_name) != target_collection:
                return self._rebuild_receipt(
                    request=request,
                    status=VectorIndexRebuildStatus.FAILED,
                    record_set_sha256=record_set_sha256,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    active_collection_name=active_collection,
                    previous_collection_name=active_collection,
                    snapshot=snapshot,
                    blockers=("qdrant_alias_switch_readback_failed",),
                    failure_class="qdrant_alias_switch_readback_failed",
                    rebuild_performed=collection_created,
                    snapshot_created=snapshot is not None,
                )

            plan = _rollback_plan(
                request=request,
                record_set_sha256=record_set_sha256,
                replacement_collection_name=target_collection,
                previous_collection_name=active_collection,
                snapshot=snapshot,
            )
            return self._rebuild_receipt(
                request=request,
                status=VectorIndexRebuildStatus.REBUILT,
                record_set_sha256=record_set_sha256,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                active_collection_name=target_collection,
                previous_collection_name=active_collection,
                snapshot=snapshot,
                rollback_plan=plan,
                rebuild_performed=True,
                snapshot_created=snapshot is not None,
                alias_switched=True,
            )
        except _SecretResolutionError:
            return self._rebuild_receipt(
                request=request,
                status=VectorIndexRebuildStatus.FAILED,
                record_set_sha256=record_set_sha256,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                blockers=("qdrant_secret_resolution_failed",),
                failure_class="qdrant_secret_resolution_failed",
            )
        except _QDRANT_ERRORS as exc:
            return self._rebuild_receipt(
                request=request,
                status=VectorIndexRebuildStatus.FAILED,
                record_set_sha256=record_set_sha256,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                blockers=("qdrant_operational_error",),
                failure_class=type(exc).__name__,
            )

    def rollback(self, request: VectorIndexRollbackRequest) -> VectorIndexRollbackReceipt:
        command = _rollback_command(self.profile, request.plan)
        blockers: list[str] = []
        if request.profile != self.profile:
            blockers.append("adapter_profile_mismatch")
        authorized, authorization_ref = self._authorize(
            action="vector_index.rollback",
            command=command,
            authoritative_refs=[
                request.plan.record_set_sha256,
                request.plan.authoritative_source_ref,
                request.plan.replacement_collection_name,
                request.plan.previous_collection_name or "qdrant.collection.absent",
                (
                    request.plan.snapshot.snapshot_name
                    if request.plan.snapshot is not None
                    else "qdrant.snapshot.not-required"
                ),
            ],
            requested_resources=None,
        )
        authorization_receipt = self.get_authorization_receipt(authorization_ref)
        blockers.extend(authorization_receipt.blockers)
        unique_blockers = tuple(dict.fromkeys(blockers))
        gate = _vector_gate(
            gate_id="core.vector_index.rollback",
            authorization_receipt=authorization_receipt,
            blockers=unique_blockers,
            pass_message="Exact Qdrant alias rollback authorized.",
            fail_message="Qdrant alias rollback denied.",
        )
        if not authorized or unique_blockers:
            return self._rollback_receipt(
                request=request,
                status=VectorIndexRollbackStatus.DENIED,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                blockers=unique_blockers,
            )

        try:
            client = self._client()
            active_collection = _active_collection(client, self.profile.collection_name)
            previous_collection = request.plan.previous_collection_name
            replacement_collection = request.plan.replacement_collection_name
            replacement_exists = _collection_exists(client, replacement_collection)
            if active_collection == previous_collection and not replacement_exists:
                return self._rollback_receipt(
                    request=request,
                    status=VectorIndexRollbackStatus.ROLLED_BACK,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    rollback_performed=False,
                    idempotent_replay=True,
                    replacement_collection_deleted=True,
                )
            if active_collection != replacement_collection:
                return self._rollback_receipt(
                    request=request,
                    status=VectorIndexRollbackStatus.FAILED,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    blockers=("qdrant_active_alias_drift",),
                    failure_class="qdrant_active_alias_drift",
                )
            if previous_collection is not None and not _collection_exists(
                client, previous_collection
            ):
                return self._rollback_receipt(
                    request=request,
                    status=VectorIndexRollbackStatus.FAILED,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    blockers=("qdrant_previous_collection_missing",),
                    failure_class="qdrant_previous_collection_missing",
                )
            if request.plan.snapshot is not None and not _snapshot_exists(
                client, request.plan.snapshot
            ):
                return self._rollback_receipt(
                    request=request,
                    status=VectorIndexRollbackStatus.FAILED,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    blockers=("qdrant_rollback_snapshot_missing",),
                    failure_class="qdrant_rollback_snapshot_missing",
                )

            _switch_alias(
                client,
                alias_name=self.profile.collection_name,
                active_collection_name=replacement_collection,
                target_collection_name=previous_collection,
                timeout_seconds=self.profile.timeout_seconds,
            )
            if _active_collection(client, self.profile.collection_name) != previous_collection:
                return self._rollback_receipt(
                    request=request,
                    status=VectorIndexRollbackStatus.FAILED,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    blockers=("qdrant_rollback_alias_readback_failed",),
                    failure_class="qdrant_rollback_alias_readback_failed",
                    rollback_performed=True,
                    alias_switched=True,
                )

            deleted = client.delete_collection(
                collection_name=replacement_collection,
                timeout=self.profile.timeout_seconds,
            )
            replacement_deleted = deleted and not _collection_exists(client, replacement_collection)
            if not replacement_deleted:
                return self._rollback_receipt(
                    request=request,
                    status=VectorIndexRollbackStatus.FAILED,
                    authorization_gate=gate,
                    authorization_receipt_ref=authorization_ref,
                    blockers=("qdrant_replacement_delete_failed",),
                    failure_class="qdrant_replacement_delete_failed",
                    rollback_performed=True,
                    alias_switched=True,
                )
            return self._rollback_receipt(
                request=request,
                status=VectorIndexRollbackStatus.ROLLED_BACK,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                rollback_performed=True,
                alias_switched=True,
                replacement_collection_deleted=True,
            )
        except _SecretResolutionError:
            return self._rollback_receipt(
                request=request,
                status=VectorIndexRollbackStatus.FAILED,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                blockers=("qdrant_secret_resolution_failed",),
                failure_class="qdrant_secret_resolution_failed",
            )
        except _QDRANT_ERRORS as exc:
            return self._rollback_receipt(
                request=request,
                status=VectorIndexRollbackStatus.FAILED,
                authorization_gate=gate,
                authorization_receipt_ref=authorization_ref,
                blockers=("qdrant_operational_error",),
                failure_class=type(exc).__name__,
            )

    def _authorize(
        self,
        *,
        action: str,
        command: str,
        authoritative_refs: list[str],
        requested_resources: dict[str, int | float] | None,
    ) -> tuple[bool, DomainRef]:
        ticket = self.ticket
        if ticket is not None and ticket.authorization_ticket_id != self.profile.authorization_ref:
            ticket = None
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action=action,
            target_environment=self.profile.target_environment,
            operator=self.operator,
            purpose=self.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile.profile_id,
            command=command,
            requested_resources=requested_resources,
        )
        receipt_ref = self._authorization_receipts.record(evaluation.receipt)
        return evaluation.gate.status == GateStatus.PASS, receipt_ref

    def _client(self) -> Any:
        api_key = None
        secret_ref = self.profile.api_key_secret_ref
        if secret_ref is not None:
            api_key = (self._secret_resolver(secret_ref) if self._secret_resolver is not None
                       else os.getenv(secret_ref.env_var))
            if api_key is None or not api_key.strip():
                raise _SecretResolutionError("Qdrant API-key SecretRef could not be resolved")
        return self._client_factory(self.profile, api_key)

    def _rebuild_receipt(
        self,
        *,
        request: VectorIndexRebuildRequest,
        status: VectorIndexRebuildStatus,
        record_set_sha256: str,
        authorization_gate: GateResult,
        authorization_receipt_ref: DomainRef,
        active_collection_name: str | None = None,
        previous_collection_name: str | None = None,
        snapshot: VectorIndexSnapshotMetadata | None = None,
        rollback_plan: VectorIndexRollbackPlan | None = None,
        blockers: tuple[str, ...] = (),
        failure_class: str | None = None,
        rebuild_performed: bool = False,
        snapshot_created: bool = False,
        alias_switched: bool = False,
        idempotent_replay: bool = False,
    ) -> VectorIndexRebuildReceipt:
        return VectorIndexRebuildReceipt(
            status=status,
            profile_id=self.profile.profile_id,
            collection_name=self.profile.collection_name,
            active_collection_name=active_collection_name,
            previous_collection_name=previous_collection_name,
            record_set_sha256=record_set_sha256,
            record_ids=tuple(record.vector_id for record in request.records),
            vector_count=len(request.records),
            dimension=self.profile.dimension,
            source_refs=tuple(sorted({record.source_ref for record in request.records})),
            artifact_receipt_refs=tuple(
                sorted(
                    {
                        artifact_ref
                        for record in request.records
                        for artifact_ref in record.artifact_receipt_refs
                    }
                )
            ),
            authoritative_source_ref=request.authoritative_source_ref,
            snapshot=snapshot,
            rollback_plan=rollback_plan,
            authorization_gate=authorization_gate,
            authorization_receipt_ref=authorization_receipt_ref,
            blockers=blockers,
            failure_class=failure_class,
            rebuild_performed=rebuild_performed,
            snapshot_created=snapshot_created,
            alias_switched=alias_switched,
            idempotent_replay=idempotent_replay,
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            persistent_write_scope=self.profile.persistent_write_scope,
        )

    def _rollback_receipt(
        self,
        *,
        request: VectorIndexRollbackRequest,
        status: VectorIndexRollbackStatus,
        authorization_gate: GateResult,
        authorization_receipt_ref: DomainRef,
        blockers: tuple[str, ...] = (),
        failure_class: str | None = None,
        rollback_performed: bool = False,
        alias_switched: bool = False,
        replacement_collection_deleted: bool = False,
        idempotent_replay: bool = False,
    ) -> VectorIndexRollbackReceipt:
        return VectorIndexRollbackReceipt(
            status=status,
            profile_id=self.profile.profile_id,
            collection_name=self.profile.collection_name,
            restored_collection_name=request.plan.previous_collection_name,
            removed_collection_name=request.plan.replacement_collection_name,
            snapshot=request.plan.snapshot,
            authorization_gate=authorization_gate,
            authorization_receipt_ref=authorization_receipt_ref,
            blockers=blockers,
            failure_class=failure_class,
            rollback_performed=rollback_performed,
            alias_switched=alias_switched,
            replacement_collection_deleted=replacement_collection_deleted,
            idempotent_replay=idempotent_replay,
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            persistent_write_scope=self.profile.persistent_write_scope,
        )


def _build_qdrant_client(profile: VectorIndexProfile, api_key: str | None) -> QdrantClient:
    return QdrantClient(
        url=profile.index_uri,
        api_key=api_key,
        timeout=profile.timeout_seconds,
        prefer_grpc=False,
        check_compatibility=True,
        verify=profile.verify_tls,
    )


def _qdrant_distance(distance: VectorIndexDistance | None) -> models.Distance:
    mapping = {
        VectorIndexDistance.COSINE: models.Distance.COSINE,
        VectorIndexDistance.DOT: models.Distance.DOT,
        VectorIndexDistance.EUCLID: models.Distance.EUCLID,
        VectorIndexDistance.MANHATTAN: models.Distance.MANHATTAN,
    }
    if distance not in mapping:
        raise ValueError("Qdrant distance is not configured")
    return mapping[distance]


def _physical_collection_name(alias_name: str, record_set_sha256: str) -> str:
    return f"{alias_name[:106]}__cc_{record_set_sha256[:16]}"


def _point_id(profile_id: str, vector_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{profile_id}:{vector_id}"))


def _qdrant_points(
    request: VectorIndexRebuildRequest,
    record_set_sha256: str,
) -> list[models.PointStruct]:
    return [
        models.PointStruct(
            id=_point_id(request.profile.profile_id, record.vector_id),
            vector=list(record.embedding),
            payload=_point_payload(request, record, record_set_sha256),
        )
        for record in request.records
    ]


def _point_payload(
    request: VectorIndexRebuildRequest,
    record: VectorIndexRecord,
    record_set_sha256: str,
) -> dict[str, Any]:
    return {
        "contract_version": VECTOR_INDEX_CONTRACT_VERSION,
        "vector_id": record.vector_id,
        "source_ref": record.source_ref,
        "artifact_receipt_refs": list(record.artifact_receipt_refs),
        "authoritative_source_ref": request.authoritative_source_ref,
        "record_set_sha256": record_set_sha256,
        "record_sha256": _record_sha256(record),
        "metadata": dict(record.metadata),
    }


def _record_sha256(record: VectorIndexRecord) -> str:
    canonical = json.dumps(
        record.model_dump(mode="json"),
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _collection_blockers(
    client: Any,
    *,
    collection_name: str,
    request: VectorIndexRebuildRequest,
    record_set_sha256: str,
) -> tuple[str, ...]:
    count = client.count(collection_name=collection_name, exact=True).count
    if count != len(request.records):
        return ("qdrant_vector_count_mismatch",)
    expected = {
        _point_id(request.profile.profile_id, record.vector_id): record
        for record in request.records
    }
    points = client.retrieve(
        collection_name=collection_name,
        ids=list(expected),
        with_payload=True,
        with_vectors=True,
    )
    if len(points) != len(expected):
        return ("qdrant_point_readback_count_mismatch",)
    blockers: list[str] = []
    for point in points:
        point_id = str(point.id)
        record = expected.get(point_id)
        if record is None:
            blockers.append(f"qdrant_unexpected_point:{point_id}")
            continue
        if point.payload != _point_payload(request, record, record_set_sha256):
            blockers.append(f"qdrant_payload_mismatch:{record.vector_id}")
        vector = point.vector
        if not isinstance(vector, list) or len(vector) != len(record.embedding):
            blockers.append(f"qdrant_vector_shape_mismatch:{record.vector_id}")
        else:
            expected_vector = _expected_stored_vector(
                request.profile.distance,
                record.embedding,
            )
            if any(
                not math.isclose(float(actual), expected_value, rel_tol=1e-6, abs_tol=1e-7)
                for actual, expected_value in zip(vector, expected_vector, strict=True)
            ):
                blockers.append(f"qdrant_vector_value_mismatch:{record.vector_id}")
    return tuple(blockers)


def _expected_stored_vector(
    distance: VectorIndexDistance | None,
    embedding: tuple[float, ...],
) -> tuple[float, ...]:
    if distance != VectorIndexDistance.COSINE:
        return embedding
    norm = math.sqrt(sum(value * value for value in embedding))
    if norm == 0:
        return embedding
    return tuple(value / norm for value in embedding)


def _active_collection(client: Any, alias_name: str) -> str | None:
    matches = [
        alias.collection_name
        for alias in client.get_aliases().aliases
        if alias.alias_name == alias_name
    ]
    if len(matches) > 1:
        raise _QdrantOperationError("Qdrant alias resolves to multiple collections")
    return matches[0] if matches else None


def _collection_exists(client: Any, collection_name: str) -> bool:
    return collection_name in {
        collection.name for collection in client.get_collections().collections
    }


def _switch_alias(
    client: Any,
    *,
    alias_name: str,
    active_collection_name: str | None,
    target_collection_name: str | None,
    timeout_seconds: int,
) -> None:
    operations: list[Any] = []
    if active_collection_name is not None:
        operations.append(
            models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias_name))
        )
    if target_collection_name is not None:
        operations.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    collection_name=target_collection_name,
                    alias_name=alias_name,
                )
            )
        )
    changed = client.update_collection_aliases(
        change_aliases_operations=operations,
        timeout=timeout_seconds,
    )
    if not changed:
        raise _QdrantOperationError("Qdrant alias update returned false")


def _snapshot_metadata(
    collection_name: str,
    description: Any,
) -> VectorIndexSnapshotMetadata:
    created_at = description.creation_time
    if isinstance(created_at, str):
        created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    return VectorIndexSnapshotMetadata(
        collection_name=collection_name,
        snapshot_name=description.name,
        checksum=description.checksum,
        size_bytes=description.size,
        created_at=created_at,
    )


def _snapshot_exists(client: Any, snapshot: VectorIndexSnapshotMetadata) -> bool:
    return any(
        description.name == snapshot.snapshot_name
        and description.checksum == snapshot.checksum
        and description.size == snapshot.size_bytes
        for description in client.list_snapshots(snapshot.collection_name)
    )


def _rollback_plan(
    *,
    request: VectorIndexRebuildRequest,
    record_set_sha256: str,
    replacement_collection_name: str,
    previous_collection_name: str | None,
    snapshot: VectorIndexSnapshotMetadata | None,
) -> VectorIndexRollbackPlan:
    return VectorIndexRollbackPlan(
        profile_id=request.profile.profile_id,
        alias_name=request.profile.collection_name,
        replacement_collection_name=replacement_collection_name,
        previous_collection_name=previous_collection_name,
        record_set_sha256=record_set_sha256,
        authoritative_source_ref=request.authoritative_source_ref,
        snapshot=snapshot,
    )


def _rebuild_command(
    profile: VectorIndexProfile,
    request: VectorIndexRebuildRequest,
) -> str:
    return f"vector_index.rebuild:{profile.profile_id}:{request.idempotency_key}"


def _rollback_command(
    profile: VectorIndexProfile,
    plan: VectorIndexRollbackPlan,
) -> str:
    return f"vector_index.rollback:{profile.profile_id}:{plan.replacement_collection_name}"


def _vector_gate(
    *,
    gate_id: str,
    authorization_receipt: AuthorizationEvidenceReceiptModel,
    blockers: tuple[str, ...],
    pass_message: str,
    fail_message: str,
) -> GateResult:
    if authorization_receipt.gate_status == GateStatus.PASS and not blockers:
        return GateResult(
            gate_id=gate_id,
            status=GateStatus.PASS,
            severity=Severity.HIGH,
            message=pass_message,
            evidence_refs=[authorization_receipt.ref().ref_id],
        )
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.FAIL,
        severity=Severity.HIGH,
        message=fail_message,
        evidence_refs=[authorization_receipt.ref().ref_id],
        blockers=list(blockers),
        recommendations=["Use the exact authorized Qdrant profile and namespace."],
    )
