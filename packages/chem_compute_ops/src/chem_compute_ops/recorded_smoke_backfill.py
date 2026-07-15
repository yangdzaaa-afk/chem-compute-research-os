from __future__ import annotations

import json
import mimetypes
from hashlib import sha256
from pathlib import Path
from typing import Literal

from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
)
from chem_compute_core.contracts import (
    ClaimEligibility,
    EvidenceLevel,
    GateStatus,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core import (
    ArtifactStore,
    AuthorizationTicketModel,
    DomainRef,
    EvidencePackageDocument,
    EvidencePackageReadReceipt,
    EvidencePackageReadRequest,
    EvidencePackageWriteReceipt,
    EvidencePackageWriteRequest,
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
    ProvenanceGraphReadRequest,
    ProvenanceGraphWriteReceipt,
    ProvenanceGraphWriteRequest,
    ProvenanceNodeRole,
    ProvenanceRelation,
    build_denied_object_store_write_receipt,
    canonical_evidence_package_bytes,
    canonical_provenance_graph_bytes,
    evaluate_authorization_ticket_for_side_effect,
    evaluate_object_store_write_admission,
)
from chem_compute_ops.artifact_backed_evidence_store import (
    ArtifactBackedEvidenceStore,
)
from chem_compute_ops.artifact_backed_provenance_store import (
    ArtifactBackedProvenanceStore,
)
from chem_compute_ops.recorded_smoke_receipt_validation import (
    RecordedSmokeReceiptValidationError,
    validate_evidence_read_receipt,
    validate_evidence_write_receipt,
    validate_provenance_read_receipt,
    validate_provenance_write_receipt,
)
from chem_compute_ops.recorded_smoke_source_reading import (
    BoundedRecordedSmokeSourceReader,
    RecordedSmokeSourceReadError,
    RecordedSmokeSourceReadPlan,
    source_read_budget,
)
from chem_compute_ops.recorded_smoke_validation import (
    RecordedSmokeEngine,
    RecordedSmokeSourceBinding,
    RecordedSmokeSourceRegistry,
    RecordedSmokeValidationError,
    validate_engine_boundary,
    validate_source_authorization_record,
    validate_source_execution_record,
)

_BACKFILL_ARTIFACT_PREFIX = "backfill-artifacts/"
_BACKFILL_ACTION = "recorded_smoke.backfill"
_OBJECT_STORE_ACTION = "object_store.write"
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_DERIVED_OBJECT_BUDGET_BYTES = 1024 * 1024
_PRODUCER_REF = "chem_compute_ops.RecordedSmokeBackfillService"


class RecordedSmokeBackfillError(RuntimeError):
    """Base failure for recorded-smoke source validation or persistence."""


class RecordedSmokeBackfillIntegrityError(RecordedSmokeBackfillError):
    """Raised before writes when a recorded source cannot be trusted."""


class RecordedSmokeBackfillDeniedError(RecordedSmokeBackfillError):
    """Raised before writes when authorization or store admission is denied."""

    def __init__(self, blockers: tuple[str, ...]) -> None:
        self.blockers = blockers
        super().__init__("recorded smoke backfill denied: " + ", ".join(blockers))


class RecordedSmokeEvidencePolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    engine_family: RecordedSmokeEngine
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility = (
        ClaimEligibility.ENGINEERING_VALIDATION
    )
    validation_statuses: tuple[GateStatus, GateStatus] = (
        GateStatus.PASS,
        GateStatus.BLOCKED,
    )
    limitations: tuple[str, ...] = Field(min_length=1)
    claim_release_performed: Literal[False] = False
    capability_promotion_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_fixed_ceiling(self) -> RecordedSmokeEvidencePolicy:
        if self.claim_eligibility_ceiling != ClaimEligibility.ENGINEERING_VALIDATION:
            raise ValueError("recorded smoke evidence must remain engineering-only")
        if self.validation_statuses != (GateStatus.PASS, GateStatus.BLOCKED):
            raise ValueError("recorded smoke validation must remain pass then blocked")
        return self


class RecordedSmokeBackfillRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    engine_family: RecordedSmokeEngine
    source_task_id: str = Field(min_length=1)
    source_run_id: str = Field(min_length=1)
    source_authorization_id: str = Field(min_length=1)
    source_manifest_path: Path
    expected_manifest_sha256: str
    input_artifact_names: tuple[str, ...] = ()
    log_artifact_names: tuple[str, ...] = Field(min_length=1)
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    backfill_run_id: str = Field(min_length=1)

    @field_validator("expected_manifest_sha256")
    @classmethod
    def validate_manifest_digest(cls, value: str) -> str:
        return _validated_sha256(value)

    @field_validator("input_artifact_names", "log_artifact_names")
    @classmethod
    def validate_unique_artifact_names(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if any(not value for value in values):
            raise ValueError("recorded artifact names must be non-empty")
        if len(values) != len(set(values)):
            raise ValueError("recorded artifact names must be unique")
        return values

    @model_validator(mode="after")
    def validate_artifact_classes(self) -> RecordedSmokeBackfillRequest:
        overlap = set(self.input_artifact_names) & set(self.log_artifact_names)
        if overlap:
            raise ValueError("input and log artifact names must be disjoint")
        return self


class SkippedRecordedSmokeArtifact(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    reason: Literal["empty_artifact", "duplicate_sha256"]
    sha256: str

    @field_validator("sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validated_sha256(value)


class RecordedSmokeBackfillReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    engine_family: RecordedSmokeEngine
    source_task_id: str = Field(min_length=1)
    source_run_id: str = Field(min_length=1)
    source_authorization_id: str = Field(min_length=1)
    source_manifest_ref: DomainRef
    source_registry_ref: DomainRef
    source_authorization_ref: DomainRef
    source_execution_ref: DomainRef
    input_refs: tuple[DomainRef, ...] = Field(min_length=1)
    output_refs: tuple[DomainRef, ...] = Field(min_length=1)
    log_refs: tuple[DomainRef, ...] = Field(min_length=1)
    artifact_store_receipts: tuple[ObjectStoreWriteReceipt, ...] = Field(min_length=1)
    artifact_store_read_receipts: tuple[ObjectStoreReadReceipt, ...] = Field(
        min_length=1
    )
    skipped_artifacts: tuple[SkippedRecordedSmokeArtifact, ...] = ()
    provenance_write_receipt: ProvenanceGraphWriteReceipt
    evidence_write_receipt: EvidencePackageWriteReceipt
    evidence_read_receipt: EvidencePackageReadReceipt
    authorization_receipt_ref: DomainRef
    integrity_verified: Literal[True] = True
    shared_infrastructure_touched: Literal[False] = False
    claim_release_performed: Literal[False] = False
    capability_promotion_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_policy_and_receipts(self) -> RecordedSmokeBackfillReceipt:
        policy = recorded_smoke_evidence_policy(self.engine_family)
        projection = self.evidence_read_receipt.projection
        if projection.evidence_level != policy.evidence_level:
            raise ValueError("backfilled evidence level must match engine policy")
        if projection.claim_eligibility_ceiling != policy.claim_eligibility_ceiling:
            raise ValueError("backfilled claim ceiling must match engine policy")
        if projection.validation_statuses != policy.validation_statuses:
            raise ValueError("backfilled validation statuses must match engine policy")
        if any(
            receipt.status != ObjectStoreWriteStatus.STORED
            for receipt in self.artifact_store_receipts
        ):
            raise ValueError("backfilled artifact receipts must all be stored")
        if len(self.artifact_store_receipts) != len(
            self.artifact_store_read_receipts
        ):
            raise ValueError("backfilled artifact write/read receipt counts must match")
        if any(
            not receipt.integrity_verified
            or receipt.shared_infrastructure_touched
            for receipt in self.artifact_store_read_receipts
        ):
            raise ValueError("backfilled artifact readbacks must verify locally")
        if self.provenance_write_receipt.status != ObjectStoreWriteStatus.STORED:
            raise ValueError("backfilled provenance must be stored")
        if self.evidence_write_receipt.status != ObjectStoreWriteStatus.STORED:
            raise ValueError("backfilled evidence must be stored")
        return self


class _PreparedArtifact(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    name: str
    content: bytes
    sha256: str
    media_type: str
    role: str
    lineage_role: Literal["input", "output", "log"]


class _ResolvedSourceBinding(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    binding: RecordedSmokeSourceBinding
    manifest_path: Path
    authorization_record_path: Path
    execution_record_path: Path


class _PreparedBackfill(BaseModel):
    model_config = ConfigDict(frozen=True)

    manifest: dict[str, object]
    source_binding: RecordedSmokeSourceBinding
    source_registry_sha256: str
    source_authorization_sha256: str
    source_execution_sha256: str
    artifacts: tuple[_PreparedArtifact, ...]
    skipped_artifacts: tuple[SkippedRecordedSmokeArtifact, ...]
    total_bytes: int = Field(gt=0)


def recorded_smoke_evidence_policy(
    engine_family: RecordedSmokeEngine,
) -> RecordedSmokeEvidencePolicy:
    evidence_level = (
        EvidenceLevel.MODEL_PREDICTION
        if engine_family == RecordedSmokeEngine.ML
        else EvidenceLevel.AUTHORIZED_REAL_COMPUTE
    )
    return RecordedSmokeEvidencePolicy(
        engine_family=engine_family,
        evidence_level=evidence_level,
        limitations=(
            "recorded operator smoke backfill only",
            "production qualification remains blocked",
            "no scientific claim release or capability promotion",
        ),
    )


class RecordedSmokeBackfillService:
    def __init__(
        self,
        *,
        artifact_store: ArtifactStore,
        profile: ObjectStoreProfile,
        namespace_policy: ObjectStoreNamespacePolicy,
        allowed_source_roots: tuple[Path, ...],
        source_registry_path: Path,
        expected_source_registry_sha256: str,
    ) -> None:
        if artifact_store.profile_id != profile.profile_id:
            raise ValueError("backfill and artifact-store profile IDs must match")
        if not allowed_source_roots:
            raise ValueError("recorded smoke backfill requires source roots")
        resolved_roots = tuple(
            root.resolve(strict=True) for root in allowed_source_roots
        )
        if any(not root.is_dir() for root in resolved_roots):
            raise ValueError("recorded smoke source roots must be directories")
        self.artifact_store = artifact_store
        self.profile = profile
        self.profile_id = profile.profile_id
        self.namespace_policy = namespace_policy
        self.allowed_source_roots = resolved_roots
        self.source_registry_path = self._authorized_file(source_registry_path)
        self.source_registry_sha256 = _validated_sha256(
            expected_source_registry_sha256
        )
        source_registry_bytes = self.source_registry_path.read_bytes()
        if sha256(source_registry_bytes).hexdigest() != self.source_registry_sha256:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source registry hash mismatch"
            )
        try:
            source_registry = RecordedSmokeSourceRegistry.model_validate_json(
                source_registry_bytes
            )
        except ValueError as exc:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source registry is invalid"
            ) from exc
        self.source_registry = source_registry
        resolved_bindings: dict[Path, _ResolvedSourceBinding] = {}
        for binding in source_registry.bindings:
            manifest_path = self._resolve_registry_path(binding.source_manifest_path)
            resolved = _ResolvedSourceBinding(
                binding=binding,
                manifest_path=manifest_path,
                authorization_record_path=self._resolve_registry_path(
                    binding.source_authorization_record_path
                ),
                execution_record_path=self._resolve_registry_path(
                    binding.source_execution_record_path
                ),
            )
            if manifest_path in resolved_bindings:
                raise RecordedSmokeBackfillIntegrityError(
                    "trusted source registry has duplicate manifest paths"
                )
            resolved_bindings[manifest_path] = resolved
        self._source_bindings_by_manifest = resolved_bindings
        self.provenance_store = ArtifactBackedProvenanceStore(
            artifact_store=artifact_store,
            profile=profile,
            namespace_policy=namespace_policy,
        )
        self.evidence_store = ArtifactBackedEvidenceStore(
            artifact_store=artifact_store,
            provenance_store=self.provenance_store,
            profile=profile,
            namespace_policy=namespace_policy,
        )

    def backfill(
        self,
        request: RecordedSmokeBackfillRequest,
    ) -> RecordedSmokeBackfillReceipt:
        return self.backfill_batch((request,))[0]

    def backfill_batch(
        self,
        requests: tuple[RecordedSmokeBackfillRequest, ...],
    ) -> tuple[RecordedSmokeBackfillReceipt, ...]:
        if not requests:
            raise ValueError("recorded smoke backfill batch cannot be empty")
        baseline = requests[0]
        if any(
            request.authorization_ticket != baseline.authorization_ticket
            or request.operator != baseline.operator
            or request.purpose != baseline.purpose
            or request.backfill_run_id != baseline.backfill_run_id
            for request in requests[1:]
        ):
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke batch authorization context must be identical"
            )
        identities = [
            (
                request.engine_family,
                request.source_task_id,
                request.source_run_id,
            )
            for request in requests
        ]
        if len(identities) != len(set(identities)):
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke batch source identities must be unique"
            )
        authoritative_refs = [
            self.profile.authorization_ref,
            self.source_registry.registry_id,
            *(
                ref
                for request in requests
                for ref in (
                    request.source_task_id,
                    request.source_run_id,
                    request.source_authorization_id,
                    request.backfill_run_id,
                )
            ),
        ]
        preliminary_authorization = evaluate_authorization_ticket_for_side_effect(
            baseline.authorization_ticket,
            action=_BACKFILL_ACTION,
            target_environment="local",
            operator=baseline.operator,
            purpose=baseline.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile_id,
        )
        if preliminary_authorization.gate.status != GateStatus.PASS:
            raise RecordedSmokeBackfillDeniedError(
                tuple(preliminary_authorization.gate.blockers)
            )

        try:
            source_read_plan = self._known_source_read_plan(requests)
        except RecordedSmokeSourceReadError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc
        known_source_read_bytes = source_read_plan.planned_bytes
        known_source_authorization = evaluate_authorization_ticket_for_side_effect(
            baseline.authorization_ticket,
            action=_BACKFILL_ACTION,
            target_environment="local",
            operator=baseline.operator,
            purpose=baseline.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile_id,
            requested_resources={"source_read_bytes": known_source_read_bytes},
        )
        if known_source_authorization.gate.status != GateStatus.PASS:
            raise RecordedSmokeBackfillDeniedError(
                tuple(known_source_authorization.gate.blockers)
            )
        ticket = baseline.authorization_ticket
        if ticket is None:
            raise RecordedSmokeBackfillDeniedError(("missing_authorization_ticket",))
        try:
            source_read_limit = source_read_budget(ticket.resource_limits)
        except RecordedSmokeSourceReadError as exc:
            raise RecordedSmokeBackfillDeniedError(
                ("invalid_resource_budget:source_read_bytes",)
            ) from exc
        source_reader = BoundedRecordedSmokeSourceReader(max_bytes=source_read_limit)
        try:
            planned_source_read_bytes = self._planned_source_read_bytes(
                requests,
                source_read_plan=source_read_plan,
                source_reader=source_reader,
            )
        except RecordedSmokeSourceReadError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc
        source_authorization = evaluate_authorization_ticket_for_side_effect(
            baseline.authorization_ticket,
            action=_BACKFILL_ACTION,
            target_environment="local",
            operator=baseline.operator,
            purpose=baseline.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile_id,
            requested_resources={"source_read_bytes": planned_source_read_bytes},
        )
        if source_authorization.gate.status != GateStatus.PASS:
            raise RecordedSmokeBackfillDeniedError(
                tuple(source_authorization.gate.blockers)
            )

        try:
            prepared_items = tuple(
                self._prepare_backfill(
                    request,
                    source_read_plan=source_read_plan,
                    source_reader=source_reader,
                )
                for request in requests
            )
        except RecordedSmokeSourceReadError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc
        if source_reader.bytes_read != planned_source_read_bytes:
            raise RecordedSmokeBackfillIntegrityError(
                "actual source reads do not match the authorized plan"
            )
        object_request_groups = tuple(
            tuple(
                self._object_store_request(request, artifact)
                for artifact in prepared.artifacts
            )
            for request, prepared in zip(requests, prepared_items, strict=True)
        )
        unique_object_requests: dict[str, ObjectStoreWriteRequest] = {}
        for object_request in (
            item for group in object_request_groups for item in group
        ):
            existing = unique_object_requests.get(object_request.object_key)
            if existing is not None and existing != object_request:
                raise RecordedSmokeBackfillIntegrityError(
                    "recorded smoke batch has conflicting content-addressed objects"
                )
            unique_object_requests[object_request.object_key] = object_request
        planned_object_count = len(unique_object_requests) + (2 * len(requests))
        planned_storage_bytes = sum(
            len(object_request.content)
            for object_request in unique_object_requests.values()
        ) + (2 * len(requests) * _DERIVED_OBJECT_BUDGET_BYTES)
        authorization = evaluate_authorization_ticket_for_side_effect(
            baseline.authorization_ticket,
            action=_BACKFILL_ACTION,
            target_environment="local",
            operator=baseline.operator,
            purpose=baseline.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile_id,
            requested_resources={
                "source_read_bytes": planned_source_read_bytes,
                "storage_bytes": planned_storage_bytes,
                "object_count": planned_object_count,
            },
        )
        if authorization.gate.status != GateStatus.PASS:
            raise RecordedSmokeBackfillDeniedError(tuple(authorization.gate.blockers))

        for object_request in unique_object_requests.values():
            admission = evaluate_object_store_write_admission(
                object_request,
                adapter_profile=self.profile,
            )
            if not admission.allowed:
                denied = build_denied_object_store_write_receipt(
                    object_request,
                    admission,
                )
                raise RecordedSmokeBackfillDeniedError(denied.blockers)

        authorization_ref = authorization.receipt.ref()
        artifact_pair_cache: dict[
            str, tuple[ObjectStoreWriteReceipt, ObjectStoreReadReceipt]
        ] = {}
        return tuple(
            self._persist_prepared(
                request=request,
                prepared=prepared,
                authorization_ref=authorization_ref,
                object_requests=object_requests,
                artifact_pair_cache=artifact_pair_cache,
            )
            for request, prepared, object_requests in zip(
                requests,
                prepared_items,
                object_request_groups,
                strict=True,
            )
        )

    def _persist_prepared(
        self,
        *,
        request: RecordedSmokeBackfillRequest,
        prepared: _PreparedBackfill,
        authorization_ref: DomainRef,
        object_requests: tuple[ObjectStoreWriteRequest, ...],
        artifact_pair_cache: dict[
            str, tuple[ObjectStoreWriteReceipt, ObjectStoreReadReceipt]
        ],
        ) -> RecordedSmokeBackfillReceipt:
        artifact_write_read_pairs_list: list[
            tuple[ObjectStoreWriteReceipt, ObjectStoreReadReceipt]
        ] = []
        for object_request in object_requests:
            pair = artifact_pair_cache.get(object_request.object_key)
            if pair is None:
                pair = self._write_artifact(object_request)
                artifact_pair_cache[object_request.object_key] = pair
            artifact_write_read_pairs_list.append(pair)
        artifact_write_read_pairs = tuple(artifact_write_read_pairs_list)
        artifact_receipts = tuple(pair[0] for pair in artifact_write_read_pairs)
        artifact_read_receipts = tuple(pair[1] for pair in artifact_write_read_pairs)
        input_refs = tuple(
            _artifact_ref(artifact.sha256)
            for artifact in prepared.artifacts
            if artifact.lineage_role == "input"
        )
        output_refs = tuple(
            _artifact_ref(artifact.sha256)
            for artifact in prepared.artifacts
            if artifact.lineage_role == "output"
        )
        log_refs = tuple(
            _artifact_ref(artifact.sha256)
            for artifact in prepared.artifacts
            if artifact.lineage_role == "log"
        )
        if not output_refs:
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke backfill requires non-empty output artifacts"
            )
        if not log_refs:
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke backfill requires non-empty log artifacts"
            )

        policy = recorded_smoke_evidence_policy(request.engine_family)
        validation_refs = (
            DomainRef(
                ref_id=(
                    "gate.source_manifest.sha256."
                    f"{request.expected_manifest_sha256}.execution_smoke"
                ),
                ref_type="gate_result",
            ),
            DomainRef(
                ref_id=(
                    "gate.source_manifest.sha256."
                    f"{request.expected_manifest_sha256}.production_qualification"
                ),
                ref_type="gate_result",
            ),
        )
        evidence_package_id = (
            f"evidence.package.backfill.{request.engine_family.value}."
            f"{request.source_task_id.lower()}"
        )
        evidence_ref = DomainRef(
            ref_id=evidence_package_id,
            ref_type="evidence_package",
        )
        result_ref = DomainRef(
            ref_id=(
                f"result.package.backfill.{request.engine_family.value}."
                f"{request.source_task_id.lower()}"
            ),
            ref_type="result_package",
        )
        producing_node_ref = DomainRef(
            ref_id=f"task_node.{request.backfill_run_id}",
            ref_type="task_node",
        )
        graph = _build_provenance_graph(
            graph_id=(
                f"provenance.graph.backfill.{request.engine_family.value}."
                f"{request.source_task_id.lower()}"
            ),
            result_ref=result_ref,
            input_refs=input_refs,
            output_refs=output_refs,
            log_refs=log_refs,
            validation_refs=validation_refs,
            authorization_ref=authorization_ref,
            producing_node_ref=producing_node_ref,
            evidence_ref=evidence_ref,
            limitations=policy.limitations,
        )
        if len(canonical_provenance_graph_bytes(graph)) > _DERIVED_OBJECT_BUDGET_BYTES:
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke provenance graph exceeds authorized object budget"
            )
        provenance_write = self.provenance_store.write(
            ProvenanceGraphWriteRequest(
                graph=graph,
                authorization_ticket=request.authorization_ticket,
                operator=request.operator,
                purpose=f"{request.purpose}: provenance graph",
                producer_ref="chem_compute_ops.RecordedSmokeBackfillService",
                producing_run_id=request.backfill_run_id,
                idempotency_key=f"{request.backfill_run_id}:provenance",
            )
        )
        if (
            provenance_write.status != ObjectStoreWriteStatus.STORED
            or provenance_write.storage_ref is None
        ):
            raise RecordedSmokeBackfillDeniedError(provenance_write.blockers)
        try:
            provenance_write = validate_provenance_write_receipt(
                provenance_write,
                graph=graph,
                profile_id=self.profile_id,
                namespace_id=self.namespace_policy.namespace_id,
                producer_ref=_PRODUCER_REF,
                producing_run_id=request.backfill_run_id,
            )
            provenance_read = self.provenance_store.read(
                ProvenanceGraphReadRequest(storage_ref=provenance_write.storage_ref)
            )
            validate_provenance_read_receipt(
                provenance_read,
                write_receipt=provenance_write,
                graph=graph,
                producer_ref=_PRODUCER_REF,
                producing_run_id=request.backfill_run_id,
            )
        except RecordedSmokeReceiptValidationError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc

        assembly = assemble_evidence_package(
            EvidencePackageAssemblyRequest(
                evidence_package_id=evidence_package_id,
                input_refs=list(input_refs),
                output_artifact_refs=list(output_refs),
                gate_refs=list(validation_refs),
                gate_statuses=list(policy.validation_statuses),
                authorization_receipt_refs=[authorization_ref],
                source_quality_refs=[
                    DomainRef(
                        ref_id=f"source.manifest.sha256.{request.expected_manifest_sha256}",
                        ref_type="source_quality",
                    ),
                    DomainRef(
                        ref_id=(
                            "source.registry.sha256."
                            f"{prepared.source_registry_sha256}"
                        ),
                        ref_type="source_quality",
                    ),
                    DomainRef(
                        ref_id=(
                            "source.authorization.sha256."
                            f"{prepared.source_authorization_sha256}"
                        ),
                        ref_type="source_quality",
                    ),
                    DomainRef(
                        ref_id=(
                            "source.execution.sha256."
                            f"{prepared.source_execution_sha256}"
                        ),
                        ref_type="source_quality",
                    ),
                ],
                evidence_level=policy.evidence_level,
                claim_eligibility_ceiling=policy.claim_eligibility_ceiling,
                limitations=[
                    *policy.limitations,
                    f"source task: {request.source_task_id}",
                    f"source run: {request.source_run_id}",
                ],
            )
        )
        document = EvidencePackageDocument(
            assembly=assembly,
            log_refs=log_refs,
            citation_refs=(
                DomainRef(ref_id=request.source_task_id, ref_type="task"),
                DomainRef(ref_id=request.source_run_id, ref_type="compute_run"),
                DomainRef(
                    ref_id=request.source_authorization_id,
                    ref_type="compute_authorization",
                ),
                _artifact_ref(prepared.source_registry_sha256),
                _artifact_ref(prepared.source_authorization_sha256),
                _artifact_ref(prepared.source_execution_sha256),
            ),
            provenance_graph_ref=provenance_write.storage_ref,
        )
        if len(canonical_evidence_package_bytes(document)) > _DERIVED_OBJECT_BUDGET_BYTES:
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke evidence package exceeds authorized object budget"
            )
        evidence_write = self.evidence_store.write(
            EvidencePackageWriteRequest(
                document=document,
                authorization_ticket=request.authorization_ticket,
                operator=request.operator,
                purpose=f"{request.purpose}: evidence package",
                producer_ref=_PRODUCER_REF,
                producing_run_id=request.backfill_run_id,
                idempotency_key=f"{request.backfill_run_id}:evidence",
            )
        )
        if (
            evidence_write.status != ObjectStoreWriteStatus.STORED
            or evidence_write.storage_ref is None
        ):
            raise RecordedSmokeBackfillDeniedError(evidence_write.blockers)
        try:
            evidence_write = validate_evidence_write_receipt(
                evidence_write,
                document=document,
                evidence_package_id=evidence_package_id,
                profile_id=self.profile_id,
                namespace_id=self.namespace_policy.namespace_id,
                producer_ref=_PRODUCER_REF,
                producing_run_id=request.backfill_run_id,
            )
            evidence_read = self.evidence_store.read(
                EvidencePackageReadRequest(storage_ref=evidence_write.storage_ref)
            )
            evidence_read = validate_evidence_read_receipt(
                evidence_read,
                write_receipt=evidence_write,
                document=document,
                producer_ref=_PRODUCER_REF,
                producing_run_id=request.backfill_run_id,
            )
        except RecordedSmokeReceiptValidationError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc

        return RecordedSmokeBackfillReceipt(
            engine_family=request.engine_family,
            source_task_id=request.source_task_id,
            source_run_id=request.source_run_id,
            source_authorization_id=request.source_authorization_id,
            source_manifest_ref=_artifact_ref(request.expected_manifest_sha256),
            source_registry_ref=_artifact_ref(prepared.source_registry_sha256),
            source_authorization_ref=_artifact_ref(
                prepared.source_authorization_sha256
            ),
            source_execution_ref=_artifact_ref(prepared.source_execution_sha256),
            input_refs=input_refs,
            output_refs=output_refs,
            log_refs=log_refs,
            artifact_store_receipts=artifact_receipts,
            artifact_store_read_receipts=artifact_read_receipts,
            skipped_artifacts=prepared.skipped_artifacts,
            provenance_write_receipt=provenance_write,
            evidence_write_receipt=evidence_write,
            evidence_read_receipt=evidence_read,
            authorization_receipt_ref=authorization_ref,
        )

    def _known_source_read_plan(
        self,
        requests: tuple[RecordedSmokeBackfillRequest, ...],
    ) -> RecordedSmokeSourceReadPlan:
        plan = RecordedSmokeSourceReadPlan()
        for request in requests:
            manifest_path, resolved_binding, _ = self._resolved_binding_for_request(
                request
            )
            plan.add(self.source_registry_path)
            plan.add(resolved_binding.authorization_record_path)
            plan.add(resolved_binding.execution_record_path)
            plan.add(manifest_path, reads=2)
        return plan

    def _planned_source_read_bytes(
        self,
        requests: tuple[RecordedSmokeBackfillRequest, ...],
        *,
        source_read_plan: RecordedSmokeSourceReadPlan,
        source_reader: BoundedRecordedSmokeSourceReader,
    ) -> int:
        for request in requests:
            manifest_path, _, binding = self._resolved_binding_for_request(request)
            manifest_bytes = source_reader.read_exact(
                manifest_path,
                expected_size=source_read_plan.expected_size(manifest_path),
            )
            manifest_sha256 = sha256(manifest_bytes).hexdigest()
            if manifest_sha256 != request.expected_manifest_sha256:
                raise RecordedSmokeBackfillIntegrityError(
                    "source manifest hash mismatch"
                )
            if manifest_sha256 != binding.manifest_sha256:
                raise RecordedSmokeBackfillIntegrityError(
                    "trusted source manifest hash mismatch"
                )
            try:
                manifest = json.loads(manifest_bytes)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RecordedSmokeBackfillIntegrityError(
                    "source manifest is not valid JSON"
                ) from exc
            if not isinstance(manifest, dict):
                raise RecordedSmokeBackfillIntegrityError(
                    "source manifest must be a JSON object"
                )
            rows = manifest.get("artifacts")
            if not isinstance(rows, list) or not rows:
                raise RecordedSmokeBackfillIntegrityError(
                    "source manifest requires artifact rows"
                )
            for row in rows:
                if not isinstance(row, dict):
                    raise RecordedSmokeBackfillIntegrityError(
                        "source manifest artifact rows must be objects"
                    )
                path_value = row.get("path")
                if not isinstance(path_value, str) or not path_value:
                    raise RecordedSmokeBackfillIntegrityError(
                        "source manifest artifact path is required"
                    )
                path = self._authorized_file(Path(path_value))
                size_value = row.get("size_bytes", row.get("size"))
                if type(size_value) is not int or size_value < 0:
                    raise RecordedSmokeBackfillIntegrityError(
                        f"source artifact size is invalid: {path.name}"
                    )
                actual_size = source_read_plan.add(path)
                if actual_size != size_value:
                    raise RecordedSmokeBackfillIntegrityError(
                        f"artifact size mismatch: {path.name}"
                    )
        return source_read_plan.planned_bytes

    def _resolved_binding_for_request(
        self,
        request: RecordedSmokeBackfillRequest,
    ) -> tuple[Path, _ResolvedSourceBinding, RecordedSmokeSourceBinding]:
        manifest_path = self._authorized_file(request.source_manifest_path)
        resolved_binding = self._source_bindings_by_manifest.get(manifest_path)
        if resolved_binding is None:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest is not present in the trusted source registry"
            )
        binding = resolved_binding.binding
        if request.engine_family != binding.engine_family:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source engine binding mismatch"
            )
        if request.source_task_id != binding.source_task_id:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source task binding mismatch"
            )
        if request.source_run_id != binding.source_run_id:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source run binding mismatch"
            )
        if request.source_authorization_id != binding.source_authorization_id:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source authorization binding mismatch"
            )
        return manifest_path, resolved_binding, binding

    def _prepare_backfill(
        self,
        request: RecordedSmokeBackfillRequest,
        *,
        source_read_plan: RecordedSmokeSourceReadPlan,
        source_reader: BoundedRecordedSmokeSourceReader,
    ) -> _PreparedBackfill:
        manifest_path, resolved_binding, binding = (
            self._resolved_binding_for_request(request)
        )
        manifest_bytes = source_reader.read_exact(
            manifest_path,
            expected_size=source_read_plan.expected_size(manifest_path),
        )
        actual_manifest_sha256 = sha256(manifest_bytes).hexdigest()
        if actual_manifest_sha256 != request.expected_manifest_sha256:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest hash mismatch"
            )
        if actual_manifest_sha256 != binding.manifest_sha256:
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source manifest hash mismatch"
            )
        source_registry_bytes = self._read_trusted_record(
            self.source_registry_path,
            self.source_registry_sha256,
            "source registry",
            source_read_plan=source_read_plan,
            source_reader=source_reader,
        )
        source_authorization_bytes = self._read_trusted_record(
            resolved_binding.authorization_record_path,
            binding.authorization_record_sha256,
            "authorization record",
            source_read_plan=source_read_plan,
            source_reader=source_reader,
        )
        source_execution_bytes = self._read_trusted_record(
            resolved_binding.execution_record_path,
            binding.execution_record_sha256,
            "execution record",
            source_read_plan=source_read_plan,
            source_reader=source_reader,
        )
        self._verify_execution_record(
            binding=binding,
            resolved_binding=resolved_binding,
            authorization_record_bytes=source_authorization_bytes,
            execution_record_bytes=source_execution_bytes,
        )
        try:
            manifest = json.loads(manifest_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest is not valid JSON"
            ) from exc
        if not isinstance(manifest, dict):
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest must be a JSON object"
            )
        self._verify_manifest_identity(request, manifest)

        rows = manifest.get("artifacts")
        if not isinstance(rows, list) or not rows:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest requires artifact rows"
            )
        input_names = set(request.input_artifact_names)
        log_names = set(request.log_artifact_names)
        seen_names: set[str] = set()
        prepared: list[_PreparedArtifact] = [
            _PreparedArtifact(
                name="trusted-source-registry.json",
                content=source_registry_bytes,
                sha256=self.source_registry_sha256,
                media_type="application/json",
                role="source_binding_registry",
                lineage_role="input",
            ),
            _PreparedArtifact(
                name=f"trusted-source-authorization-{resolved_binding.authorization_record_path.name}",
                content=source_authorization_bytes,
                sha256=binding.authorization_record_sha256,
                media_type="application/octet-stream",
                role="source_compute_authorization",
                lineage_role="input",
            ),
            _PreparedArtifact(
                name=f"trusted-source-execution-{resolved_binding.execution_record_path.name}",
                content=source_execution_bytes,
                sha256=binding.execution_record_sha256,
                media_type="application/x-ndjson",
                role="source_compute_execution_record",
                lineage_role="log",
            ),
            _PreparedArtifact(
                name=manifest_path.name,
                content=manifest_bytes,
                sha256=actual_manifest_sha256,
                media_type="application/json",
                role="source_artifact_manifest",
                lineage_role="input",
            )
        ]
        prepared_hashes = [artifact.sha256 for artifact in prepared]
        if len(prepared_hashes) != len(set(prepared_hashes)):
            raise RecordedSmokeBackfillIntegrityError(
                "trusted source evidence hashes must be unique"
            )
        prepared_by_sha256 = {artifact.sha256: artifact for artifact in prepared}
        skipped: list[SkippedRecordedSmokeArtifact] = []

        for row in rows:
            artifact = self._prepare_artifact_row(
                row,
                input_names=input_names,
                log_names=log_names,
                source_read_plan=source_read_plan,
                source_reader=source_reader,
            )
            if artifact.name in seen_names:
                raise RecordedSmokeBackfillIntegrityError(
                    f"source manifest artifact name is duplicated: {artifact.name}"
                )
            seen_names.add(artifact.name)
            if not artifact.content:
                skipped.append(
                    SkippedRecordedSmokeArtifact(
                        name=artifact.name,
                        reason="empty_artifact",
                        sha256=artifact.sha256,
                    )
                )
                continue
            existing = prepared_by_sha256.get(artifact.sha256)
            if existing is not None:
                if existing.lineage_role != artifact.lineage_role:
                    raise RecordedSmokeBackfillIntegrityError(
                        "duplicate source hash has conflicting lineage roles"
                    )
                skipped.append(
                    SkippedRecordedSmokeArtifact(
                        name=artifact.name,
                        reason="duplicate_sha256",
                        sha256=artifact.sha256,
                    )
                )
                continue
            prepared.append(artifact)
            prepared_by_sha256[artifact.sha256] = artifact

        missing_inputs = sorted(input_names - seen_names)
        missing_logs = sorted(log_names - seen_names)
        if missing_inputs:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest is missing input artifacts: "
                + ", ".join(missing_inputs)
            )
        if missing_logs:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest is missing log artifacts: " + ", ".join(missing_logs)
            )
        self._verify_engine_boundary(request, manifest, tuple(prepared))
        if not any(item.lineage_role == "output" for item in prepared):
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke backfill requires non-empty output artifacts"
            )
        if not any(item.lineage_role == "log" for item in prepared):
            raise RecordedSmokeBackfillIntegrityError(
                "recorded smoke backfill requires non-empty log artifacts"
            )
        return _PreparedBackfill(
            manifest=manifest,
            source_binding=binding,
            source_registry_sha256=self.source_registry_sha256,
            source_authorization_sha256=binding.authorization_record_sha256,
            source_execution_sha256=binding.execution_record_sha256,
            artifacts=tuple(prepared),
            skipped_artifacts=tuple(skipped),
            total_bytes=sum(len(item.content) for item in prepared),
        )

    def _prepare_artifact_row(
        self,
        row: object,
        *,
        input_names: set[str],
        log_names: set[str],
        source_read_plan: RecordedSmokeSourceReadPlan,
        source_reader: BoundedRecordedSmokeSourceReader,
    ) -> _PreparedArtifact:
        if not isinstance(row, dict):
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest artifact rows must be objects"
            )
        path_value = row.get("path")
        if not isinstance(path_value, str) or not path_value:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest artifact path is required"
            )
        path = self._authorized_file(Path(path_value))
        name_value = row.get("name", row.get("relative_path", path.name))
        if not isinstance(name_value, str) or not name_value:
            raise RecordedSmokeBackfillIntegrityError(
                "source manifest artifact name is required"
            )
        expected_sha256 = row.get("sha256")
        if not isinstance(expected_sha256, str):
            raise RecordedSmokeBackfillIntegrityError(
                f"source artifact hash is required: {name_value}"
            )
        try:
            expected_sha256 = _validated_sha256(expected_sha256)
        except ValueError as exc:
            raise RecordedSmokeBackfillIntegrityError(
                f"source artifact hash is invalid: {name_value}"
            ) from exc
        size_value = row.get("size_bytes", row.get("size"))
        if not isinstance(size_value, int) or size_value < 0:
            raise RecordedSmokeBackfillIntegrityError(
                f"source artifact size is invalid: {name_value}"
            )
        content = source_reader.read_exact(
            path,
            expected_size=source_read_plan.expected_size(path),
        )
        if len(content) != size_value:
            raise RecordedSmokeBackfillIntegrityError(
                f"artifact size mismatch: {name_value}"
            )
        actual_sha256 = sha256(content).hexdigest()
        if actual_sha256 != expected_sha256:
            raise RecordedSmokeBackfillIntegrityError(
                f"artifact hash mismatch: {name_value}"
            )
        role_value = row.get("role", "recorded_smoke_artifact")
        if not isinstance(role_value, str) or not role_value:
            raise RecordedSmokeBackfillIntegrityError(
                f"source artifact role is invalid: {name_value}"
            )
        lineage_role: Literal["input", "output", "log"] = "output"
        if name_value in input_names:
            lineage_role = "input"
        elif name_value in log_names:
            lineage_role = "log"
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return _PreparedArtifact(
            name=name_value,
            content=content,
            sha256=actual_sha256,
            media_type=media_type,
            role=role_value,
            lineage_role=lineage_role,
        )

    def _verify_manifest_identity(
        self,
        request: RecordedSmokeBackfillRequest,
        manifest: dict[str, object],
    ) -> None:
        if manifest.get("task_id") != request.source_task_id:
            raise RecordedSmokeBackfillIntegrityError("source task ID mismatch")
        if manifest.get("run_id") != request.source_run_id:
            raise RecordedSmokeBackfillIntegrityError("source run ID mismatch")
        manifest_authorization_id = manifest.get("authorization_id")
        if (
            manifest_authorization_id is not None
            and manifest_authorization_id != request.source_authorization_id
        ):
            raise RecordedSmokeBackfillIntegrityError(
                "source authorization ID mismatch"
            )

    def _read_trusted_record(
        self,
        path: Path,
        expected_sha256: str,
        label: str,
        *,
        source_read_plan: RecordedSmokeSourceReadPlan,
        source_reader: BoundedRecordedSmokeSourceReader,
    ) -> bytes:
        trusted_path = self._authorized_file(path)
        content = source_reader.read_exact(
            trusted_path,
            expected_size=source_read_plan.expected_size(trusted_path),
        )
        if sha256(content).hexdigest() != expected_sha256:
            raise RecordedSmokeBackfillIntegrityError(
                f"trusted {label} hash mismatch"
            )
        return content

    def _verify_execution_record(
        self,
        *,
        binding: RecordedSmokeSourceBinding,
        resolved_binding: _ResolvedSourceBinding,
        authorization_record_bytes: bytes,
        execution_record_bytes: bytes,
    ) -> None:
        try:
            validate_source_authorization_record(
                binding,
                authorization_record_bytes,
            )
            validate_source_execution_record(
                binding=binding,
                authorization_record_path=resolved_binding.authorization_record_path,
                manifest_path=resolved_binding.manifest_path,
                execution_record_bytes=execution_record_bytes,
            )
        except RecordedSmokeValidationError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc

    def _verify_engine_boundary(
        self,
        request: RecordedSmokeBackfillRequest,
        manifest: dict[str, object],
        artifacts: tuple[_PreparedArtifact, ...],
    ) -> None:
        try:
            validate_engine_boundary(
                engine_family=request.engine_family,
                source_run_id=request.source_run_id,
                manifest=manifest,
                artifact_roles_and_content=tuple(
                    (artifact.role, artifact.content) for artifact in artifacts
                ),
            )
        except RecordedSmokeValidationError as exc:
            raise RecordedSmokeBackfillIntegrityError(str(exc)) from exc

    def _authorized_file(self, path: Path) -> Path:
        try:
            resolved = path.resolve(strict=True)
        except OSError as exc:
            raise RecordedSmokeBackfillIntegrityError(
                f"recorded source file is missing: {path}"
            ) from exc
        if not resolved.is_file():
            raise RecordedSmokeBackfillIntegrityError(
                f"recorded source path is not a file: {path}"
            )
        if not any(_is_relative_to(resolved, root) for root in self.allowed_source_roots):
            raise RecordedSmokeBackfillIntegrityError(
                f"recorded source file is outside authorized source roots: {path}"
            )
        return resolved

    def _resolve_registry_path(self, path: Path) -> Path:
        candidate = path if path.is_absolute() else self.source_registry_path.parent / path
        return self._authorized_file(candidate)

    def _object_store_request(
        self,
        request: RecordedSmokeBackfillRequest,
        artifact: _PreparedArtifact,
    ) -> ObjectStoreWriteRequest:
        return ObjectStoreWriteRequest(
            profile=self.profile,
            namespace_policy=self.namespace_policy,
            object_key=f"{_BACKFILL_ARTIFACT_PREFIX}{artifact.sha256}.blob",
            content=artifact.content,
            media_type=artifact.media_type,
            role=artifact.role,
            producer_ref="chem_compute_ops.RecordedSmokeBackfillService",
            producing_run_id=request.backfill_run_id,
            authorization_ticket=request.authorization_ticket,
            operator=request.operator,
            purpose=f"{request.purpose}: {artifact.name}",
            idempotency_key=f"{request.backfill_run_id}:{artifact.sha256}",
        )

    def _write_artifact(
        self,
        request: ObjectStoreWriteRequest,
    ) -> tuple[ObjectStoreWriteReceipt, ObjectStoreReadReceipt]:
        receipt = self.artifact_store.write(request)
        if receipt.status != ObjectStoreWriteStatus.STORED:
            raise RecordedSmokeBackfillDeniedError(receipt.blockers)
        expected_content_sha256 = sha256(request.content).hexdigest()
        integrity_checks = (
            (
                receipt.profile_id == request.profile.profile_id,
                "artifact receipt profile integrity check failed",
            ),
            (
                receipt.namespace_id == request.namespace_policy.namespace_id,
                "artifact receipt namespace integrity check failed",
            ),
            (
                receipt.object_key == request.object_key,
                "artifact receipt object key integrity check failed",
            ),
            (
                receipt.content_sha256 == expected_content_sha256,
                "artifact receipt content hash integrity check failed",
            ),
            (
                receipt.byte_size == len(request.content),
                "artifact receipt byte-size integrity check failed",
            ),
            (
                bool(receipt.manifest_sha256),
                "artifact receipt manifest hash integrity check failed",
            ),
            (
                not receipt.shared_infrastructure_touched,
                "artifact receipt unexpectedly touched shared infrastructure",
            ),
        )
        for valid, message in integrity_checks:
            if not valid:
                raise RecordedSmokeBackfillIntegrityError(message)
        manifest_sha256 = receipt.manifest_sha256
        if manifest_sha256 is None:
            raise RecordedSmokeBackfillIntegrityError(
                "artifact receipt manifest hash integrity check failed"
            )
        readback = self.artifact_store.read(
            ObjectStoreReadRequest(
                profile=request.profile,
                namespace_policy=request.namespace_policy,
                object_key=request.object_key,
                expected_sha256=expected_content_sha256,
                expected_manifest_sha256=manifest_sha256,
            )
        )
        readback_checks = (
            (
                readback.profile_id == request.profile.profile_id,
                "artifact readback profile integrity check failed",
            ),
            (
                readback.namespace_id == request.namespace_policy.namespace_id,
                "artifact readback namespace integrity check failed",
            ),
            (
                readback.object_key == request.object_key,
                "artifact readback object key integrity check failed",
            ),
            (
                readback.content_sha256 == expected_content_sha256,
                "artifact readback content hash integrity check failed",
            ),
            (
                readback.manifest_sha256 == manifest_sha256,
                "artifact readback manifest hash integrity check failed",
            ),
            (
                readback.content == request.content,
                "artifact readback content integrity check failed",
            ),
            (
                readback.media_type == request.media_type,
                "artifact readback media-type integrity check failed",
            ),
            (
                readback.role == request.role,
                "artifact readback role integrity check failed",
            ),
            (
                readback.producer_ref == request.producer_ref,
                "artifact readback producer integrity check failed",
            ),
            (
                readback.producing_run_id == request.producing_run_id,
                "artifact readback run integrity check failed",
            ),
            (
                readback.authorization_receipt_ref
                == receipt.authorization_receipt_ref,
                "artifact readback authorization integrity check failed",
            ),
            (
                readback.integrity_verified,
                "artifact readback integrity flag is false",
            ),
            (
                not readback.shared_infrastructure_touched,
                "artifact readback unexpectedly touched shared infrastructure",
            ),
        )
        for valid, message in readback_checks:
            if not valid:
                raise RecordedSmokeBackfillIntegrityError(message)
        return receipt, readback


def _build_provenance_graph(
    *,
    graph_id: str,
    result_ref: DomainRef,
    input_refs: tuple[DomainRef, ...],
    output_refs: tuple[DomainRef, ...],
    log_refs: tuple[DomainRef, ...],
    validation_refs: tuple[DomainRef, ...],
    authorization_ref: DomainRef,
    producing_node_ref: DomainRef,
    evidence_ref: DomainRef,
    limitations: tuple[str, ...],
) -> ProvenanceGraph:
    role_refs = (
        *((ProvenanceNodeRole.INPUT, ref) for ref in input_refs),
        *((ProvenanceNodeRole.OUTPUT, ref) for ref in output_refs),
        *((ProvenanceNodeRole.LOG, ref) for ref in log_refs),
        *((ProvenanceNodeRole.VALIDATION, ref) for ref in validation_refs),
        (ProvenanceNodeRole.AUTHORIZATION_RECEIPT, authorization_ref),
        (ProvenanceNodeRole.PRODUCING_NODE, producing_node_ref),
        (ProvenanceNodeRole.EVIDENCE, evidence_ref),
    )
    return ProvenanceGraph(
        graph_id=graph_id,
        result_package_id=result_ref.ref_id,
        result_state="recorded_smoke_backfilled_without_promotion",
        limitations=list(limitations),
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


def _artifact_ref(content_sha256: str) -> DomainRef:
    return DomainRef(
        ref_id=f"artifact.sha256.{_validated_sha256(content_sha256)}",
        ref_type="artifact",
    )


def _validated_sha256(value: str) -> str:
    lowered = value.lower()
    if len(lowered) != 64 or any(char not in "0123456789abcdef" for char in lowered):
        raise ValueError(f"value must match {_SHA256_PATTERN}")
    return lowered


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True
