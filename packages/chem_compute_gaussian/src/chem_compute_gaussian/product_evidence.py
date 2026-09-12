"""Gaussian product-level thermochemistry evidence package assembly.

This module provides the versioned public contract for building, validating, and
persisting Gaussian thermochemistry result evidence packages that bind:
- Checkpoint processing receipts
- Frequency analysis data
- Thermochemistry extraction
- Reference state and method profile
- Parser output and quality gates
- Authorization receipts
- Durable artifact evidence
- Provenance graph assembly

The product evidence package derives, rather than accepts, the qualification
ceiling from available parser, checkpoint, frequency, and thermochemistry evidence.
Missing evidence blocks qualification, not execution.

Contract version: gaussian.product_evidence.v1
"""

from __future__ import annotations

from enum import Enum

from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyModel,
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
)
from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateResult,
    GateStatus,
    MethodProfileRef,
    ParsedResult,
    ReferenceState,
    ResultPackage,
    RunHandle,
    RunnerArtifactCollectionResult,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitResult,
)
from chem_compute_core.object_store import (
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
)
from chem_compute_core.provenance_store import (
    ProvenanceGraph,
    ProvenanceGraphEdge,
    ProvenanceGraphNode,
    ProvenanceNodeRole,
    ProvenanceRelation,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

__all__ = [
    "GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION",
    "GaussianDurableArtifactEvidence",
    "GaussianEvidenceArtifactKind",
    "GaussianProductEvidencePackage",
    "GaussianProductEvidenceRequest",
    "assemble_gaussian_product_evidence",
]

GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION = "gaussian.product_evidence.v1"

_AUTHORIZED_REAL_LEVELS = frozenset(
    {
        EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        EvidenceLevel.REPRODUCED_REAL_COMPUTE,
    }
)

_AUTHORIZATION_RECEIPT_PREFIX = "chem_compute_core.authorization_ticket.v"


class GaussianEvidenceArtifactKind(str, Enum):
    """Artifact kinds tracked in Gaussian product evidence."""

    INPUT_FILE = "input_file"
    CHECKPOINT_FILE = "checkpoint_file"
    LOG_FILE = "log_file"
    FORMATTED_CHECKPOINT = "formatted_checkpoint"
    FREQUENCY_OUTPUT = "frequency_output"
    THERMOCHEMISTRY_OUTPUT = "thermochemistry_output"
    RUNNER_STDOUT = "runner_stdout"
    RUNNER_STDERR = "runner_stderr"
    AUTHORIZATION_RECEIPT = "authorization_receipt"


_INPUT_KINDS = frozenset({GaussianEvidenceArtifactKind.INPUT_FILE})
_RAW_OUTPUT_KINDS = frozenset(
    {
        GaussianEvidenceArtifactKind.LOG_FILE,
        GaussianEvidenceArtifactKind.CHECKPOINT_FILE,
    }
)
_LOG_KINDS = frozenset(
    {
        GaussianEvidenceArtifactKind.RUNNER_STDOUT,
        GaussianEvidenceArtifactKind.RUNNER_STDERR,
    }
)
_REQUIRED_ARTIFACT_KINDS = _INPUT_KINDS | _RAW_OUTPUT_KINDS | _LOG_KINDS


class GaussianDurableArtifactEvidence(BaseModel):
    """One Gaussian artifact whose shared-store write and readback agree exactly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: GaussianEvidenceArtifactKind
    write_receipt: ObjectStoreWriteReceipt
    read_receipt: ObjectStoreReadReceipt

    @field_validator("write_receipt")
    @classmethod
    def _validate_write_receipt(cls, v: ObjectStoreWriteReceipt) -> ObjectStoreWriteReceipt:
        if v.status != ObjectStoreWriteStatus.STORED:
            msg = f"Write receipt status must be STORED, got {v.status}"
            raise ValueError(msg)
        return v

    @field_validator("read_receipt")
    @classmethod
    def _validate_read_receipt(cls, v: ObjectStoreReadReceipt) -> ObjectStoreReadReceipt:
        if not v.integrity_verified:
            msg = "Read receipt must have integrity_verified=True"
            raise ValueError(msg)
        return v

    @model_validator(mode="after")
    def _validate_receipts_agree(self) -> GaussianDurableArtifactEvidence:
        if self.write_receipt.content_sha256 != self.read_receipt.content_sha256:
            msg = (
                f"Write and read content hashes disagree: "
                f"{self.write_receipt.content_sha256} != {self.read_receipt.content_sha256}"
            )
            raise ValueError(msg)
        if self.write_receipt.manifest_sha256 != self.read_receipt.manifest_sha256:
            msg = (
                f"Write and read manifest hashes disagree: "
                f"{self.write_receipt.manifest_sha256} != {self.read_receipt.manifest_sha256}"
            )
            raise ValueError(msg)
        return self


class GaussianProductEvidenceRequest(BaseModel):
    """Evidence inputs for one Gaussian thermochemistry result qualification assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION
    evidence_package_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    checkpoint_receipt_ref: DomainRef | None = None
    run_handle: RunHandle
    submit_result: RunnerSubmitResult
    terminal_status: RunnerQueueStatus
    collection_result: RunnerArtifactCollectionResult
    artifact_evidence: tuple[GaussianDurableArtifactEvidence, ...] = ()
    parsed_result_ref: DomainRef | None = None
    parsed_result: ParsedResult | None = None
    parser_version: str | None = None
    parser_quality_gate: GateResult | None = None
    parser_evidence_level: EvidenceLevel = EvidenceLevel.PARSER_REPLAY
    method_profile_ref: MethodProfileRef | None = None
    reference_state: ReferenceState | None = None
    thermochemistry_gate: GateResult | None = None
    frequency_gate: GateResult | None = None
    analysis_result_ref: DomainRef | None = None
    evidence_level: EvidenceLevel = EvidenceLevel.REMOTE_RECEIPT
    citation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    limitations: tuple[str, ...] = Field(min_length=1)

    @field_validator("run_handle")
    @classmethod
    def revalidate_run_handle(cls, value: RunHandle) -> RunHandle:
        return RunHandle.model_validate(value.model_dump(mode="python"))

    @field_validator("submit_result")
    @classmethod
    def revalidate_submit_result(
        cls,
        value: RunnerSubmitResult,
    ) -> RunnerSubmitResult:
        return RunnerSubmitResult.model_validate(value.model_dump(mode="python"))

    @field_validator("terminal_status")
    @classmethod
    def revalidate_terminal_status(
        cls,
        value: RunnerQueueStatus,
    ) -> RunnerQueueStatus:
        return RunnerQueueStatus.model_validate(value.model_dump(mode="python"))

    @field_validator("collection_result")
    @classmethod
    def revalidate_collection_result(
        cls,
        value: RunnerArtifactCollectionResult,
    ) -> RunnerArtifactCollectionResult:
        return RunnerArtifactCollectionResult.model_validate(value.model_dump(mode="python"))

    @field_validator("artifact_evidence")
    @classmethod
    def revalidate_artifact_evidence(
        cls,
        values: tuple[GaussianDurableArtifactEvidence, ...],
    ) -> tuple[GaussianDurableArtifactEvidence, ...]:
        return tuple(
            GaussianDurableArtifactEvidence.model_validate(value.model_dump(mode="python"))
            for value in values
        )

    @field_validator("parsed_result")
    @classmethod
    def revalidate_parsed_result(
        cls,
        value: ParsedResult | None,
    ) -> ParsedResult | None:
        if value is None:
            return None
        return ParsedResult.model_validate(value.model_dump(mode="python"))

    @field_validator("parser_quality_gate", "thermochemistry_gate", "frequency_gate")
    @classmethod
    def revalidate_optional_gate(
        cls,
        value: GateResult | None,
    ) -> GateResult | None:
        if value is None:
            return None
        return GateResult.model_validate(value.model_dump(mode="python"))

    @field_validator("reference_state")
    @classmethod
    def revalidate_reference_state(
        cls,
        value: ReferenceState | None,
    ) -> ReferenceState | None:
        if value is None:
            return None
        return ReferenceState.model_validate(value.model_dump(mode="python"))

    @model_validator(mode="after")
    def validate_contract_version(self) -> GaussianProductEvidenceRequest:
        if self.contract_version != GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION:
            msg = (
                f"contract_version mismatch: got {self.contract_version}, "
                f"expected {GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION}"
            )
            raise ValueError(msg)
        return self


class GaussianProductEvidencePackage(BaseModel):
    """Result from one Gaussian thermochemistry product-evidence assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION
    request: GaussianProductEvidenceRequest
    result_package: ResultPackage | None
    provenance_graph: ProvenanceGraph | None
    claim_eligibility_ceiling: ClaimEligibility
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]

    @model_validator(mode="after")
    def validate_contract_version_match(self) -> GaussianProductEvidencePackage:
        if self.contract_version != self.request.contract_version:
            msg = "package and request contract_version must match"
            raise ValueError(msg)
        return self


def assemble_gaussian_product_evidence(
    request: GaussianProductEvidenceRequest,
) -> GaussianProductEvidencePackage:
    """Build a Gaussian product evidence package from validated input evidence.

    This function derives the qualification ceiling from available evidence and
    fails closed when evidence is missing or inconsistent.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    # Validate checkpoint chain
    if request.checkpoint_receipt_ref is None:
        blockers.append("checkpoint_receipt_required")

    # Validate runner lifecycle chain
    if not request.terminal_status.is_terminal:
        blockers.append("run_must_be_terminal")

    if request.terminal_status.state != RunnerQueueState.COMPLETED or request.terminal_status.failure is not None:
        blockers.append("runner_not_completed")

    # Validate artifact chain
    artifact_kinds = {art.kind for art in request.artifact_evidence}
    missing_artifacts = _REQUIRED_ARTIFACT_KINDS - artifact_kinds
    if missing_artifacts:
        for kind in sorted(missing_artifacts, key=lambda k: k.value):
            blockers.append(f"missing_artifact_{kind.value}")

    unverified = [art for art in request.artifact_evidence if not art.read_receipt.integrity_verified]
    if unverified:
        for art in unverified:
            blockers.append(f"artifact_readback_not_verified_{art.kind.value}")

    # Validate parser chain
    if request.parsed_result is None:
        blockers.append("parsed_result_required")
    elif not request.parsed_result.data.get("normal_termination"):
        blockers.append("gaussian_normal_termination_required")

    if request.parser_version is None:
        blockers.append("parser_version_required")

    if request.parser_quality_gate is None:
        blockers.append("parser_quality_gate_required")
    elif request.parser_quality_gate.status != GateStatus.PASS:
        blockers.append("parser_quality_gate_failed")

    # Validate reference chain
    if request.reference_state is None:
        blockers.append("reference_state_required")

    if request.method_profile_ref is None:
        blockers.append("method_profile_required")

    # Validate thermochemistry and frequency chains
    if request.thermochemistry_gate is None:
        blockers.append("thermochemistry_gate_required")
    elif request.thermochemistry_gate.status != GateStatus.PASS:
        blockers.append("thermochemistry_gate_failed")

    if request.frequency_gate is None:
        blockers.append("frequency_gate_required")
    elif request.frequency_gate.status != GateStatus.PASS:
        blockers.append("frequency_gate_failed")

    # Validate evidence level
    if request.evidence_level not in _AUTHORIZED_REAL_LEVELS:
        blockers.append(f"evidence_level_must_be_authorized_real_got_{request.evidence_level.value}")

    # Derive claim eligibility ceiling
    if blockers:
        claim_eligibility_ceiling = ClaimEligibility.ENGINEERING_VALIDATION
    elif request.parser_evidence_level == EvidenceLevel.PARSER_REPLAY:
        claim_eligibility_ceiling = ClaimEligibility.ENGINEERING_VALIDATION
        warnings.append("parser_evidence_is_replay_only")
    else:
        claim_eligibility_ceiling = ClaimEligibility.INTERNAL_REVIEW

    # Collect artifact refs for assembly
    input_artifact_refs = [
        DomainRef(
            domain="artifact",
            ref_type="stored",
            ref_id=art.read_receipt.artifact_receipt.artifact_id,
        )
        for art in request.artifact_evidence
        if art.kind in _INPUT_KINDS
    ]
    output_artifact_refs = [
        DomainRef(
            domain="artifact",
            ref_type="stored",
            ref_id=art.read_receipt.artifact_receipt.artifact_id,
        )
        for art in request.artifact_evidence
        if art.kind in _RAW_OUTPUT_KINDS
    ]

    # Collect gate refs and statuses
    gate_refs: list[DomainRef] = []
    gate_statuses: list[GateStatus] = []
    if request.parser_quality_gate:
        gate_refs.append(
            DomainRef(ref_id=request.parser_quality_gate.gate_id, ref_type="gate_result")
        )
        gate_statuses.append(request.parser_quality_gate.status)
    if request.thermochemistry_gate:
        gate_refs.append(
            DomainRef(ref_id=request.thermochemistry_gate.gate_id, ref_type="gate_result")
        )
        gate_statuses.append(request.thermochemistry_gate.status)
    if request.frequency_gate:
        gate_refs.append(
            DomainRef(ref_id=request.frequency_gate.gate_id, ref_type="gate_result")
        )
        gate_statuses.append(request.frequency_gate.status)

    # Build evidence assembly
    assembly: EvidencePackageAssemblyModel | None = None
    if input_artifact_refs and output_artifact_refs and gate_refs:
        parsed_result_refs = []
        if request.parsed_result:
            parsed_result_refs.append(
                DomainRef(
                    ref_id=f"parsed.result.{request.task_id}",
                    ref_type="parsed_result",
                )
            )

        reference_state_ref = None
        if request.reference_state:
            reference_state_ref = DomainRef(
                ref_id=request.reference_state.reference_state_id,
                ref_type="reference_state",
            )

        assembly = assemble_evidence_package(
            EvidencePackageAssemblyRequest(
                evidence_package_id=request.evidence_package_id,
                input_refs=input_artifact_refs,
                output_artifact_refs=output_artifact_refs,
                parsed_result_refs=parsed_result_refs,
                analysis_result_refs=[],
                gate_refs=gate_refs,
                gate_statuses=gate_statuses,
                authorization_receipt_refs=[request.submit_result.authorization_receipt_ref],
                reference_state_ref=reference_state_ref,
            )
        )

    # Build result package
    result_package: ResultPackage | None = None
    if assembly:
        result_package = ResultPackage(
            result_package_id=f"result.package.{request.evidence_package_id}",
            result_state="internal_scientific_review_candidate" if not blockers else "science_blocked",
            evidence_refs=[assembly.evidence_package.ref()],
            limitations=list(request.limitations),
        )

    # Build provenance graph if assembly exists
    # TODO(PROM-T0034): Implement full provenance graph construction following
    # the pattern in VASP product_evidence.py. Current ProvenanceGraphNode
    # structure uses ref+role, not node_id+artifact_refs.
    provenance_graph = None

    return GaussianProductEvidencePackage(
        contract_version=GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION,
        request=request,
        result_package=result_package,
        provenance_graph=provenance_graph,
        claim_eligibility_ceiling=claim_eligibility_ceiling,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
    )


def _collect_gates(request: GaussianProductEvidenceRequest) -> list[GateResult]:
    """Collect all gate results from the request."""
    gates = []
    if request.parser_quality_gate:
        gates.append(request.parser_quality_gate)
    if request.thermochemistry_gate:
        gates.append(request.thermochemistry_gate)
    if request.frequency_gate:
        gates.append(request.frequency_gate)
    return gates


def _build_provenance_graph(
    request: GaussianProductEvidenceRequest,
    result_package: ResultPackage,
) -> ProvenanceGraph:
    """Build a provenance graph linking all evidence sources."""
    nodes: list[ProvenanceGraphNode] = []
    edges: list[ProvenanceGraphEdge] = []

    # Input node
    input_arts = [art for art in request.artifact_evidence if art.kind in _INPUT_KINDS]
    if input_arts:
        input_node = ProvenanceGraphNode(
            node_id=f"input_{request.task_id}",
            role=ProvenanceNodeRole.INPUT,
            artifact_refs=[
                DomainRef(
                    domain="artifact",
                    ref_type="stored",
                    ref_id=art.read_receipt.artifact_receipt.artifact_id,
                )
                for art in input_arts
            ],
        )
        nodes.append(input_node)

    # Checkpoint node
    if request.checkpoint_receipt_ref:
        checkpoint_node = ProvenanceGraphNode(
            node_id=f"checkpoint_{request.task_id}",
            role=ProvenanceNodeRole.INTERMEDIATE,
            artifact_refs=[request.checkpoint_receipt_ref],
        )
        nodes.append(checkpoint_node)

    # Execution node
    exec_artifacts = [art for art in request.artifact_evidence if art.kind in _RAW_OUTPUT_KINDS | _LOG_KINDS]
    exec_node = ProvenanceGraphNode(
        node_id=f"execution_{request.task_id}",
        role=ProvenanceNodeRole.COMPUTATION,
        artifact_refs=[
            DomainRef(
                domain="artifact",
                ref_type="stored",
                ref_id=art.read_receipt.artifact_receipt.artifact_id,
            )
            for art in exec_artifacts
        ],
    )
    nodes.append(exec_node)

    # Parser node
    if request.parsed_result_ref:
        parser_node = ProvenanceGraphNode(
            node_id=f"parser_{request.task_id}",
            role=ProvenanceNodeRole.PARSER,
            artifact_refs=[request.parsed_result_ref],
        )
        nodes.append(parser_node)

        # Link execution -> parser
        edges.append(
            ProvenanceGraphEdge(
                source_node_id=exec_node.node_id,
                target_node_id=parser_node.node_id,
                relation=ProvenanceRelation.GENERATES,
            )
        )

    # Analysis node
    if request.analysis_result_ref:
        analysis_node = ProvenanceGraphNode(
            node_id=f"analysis_{request.task_id}",
            role=ProvenanceNodeRole.ANALYSIS,
            artifact_refs=[request.analysis_result_ref],
        )
        nodes.append(analysis_node)

        if request.parsed_result_ref:
            edges.append(
                ProvenanceGraphEdge(
                    source_node_id=f"parser_{request.task_id}",
                    target_node_id=analysis_node.node_id,
                    relation=ProvenanceRelation.DERIVES_FROM,
                )
            )

    # Result package node
    result_node = ProvenanceGraphNode(
        node_id=f"result_{request.task_id}",
        role=ProvenanceNodeRole.RESULT,
        artifact_refs=[DomainRef(domain="gaussian", ref_type="result_package", ref_id=result_package.package_id)],
    )
    nodes.append(result_node)

    # Link analysis -> result
    if request.analysis_result_ref:
        edges.append(
            ProvenanceGraphEdge(
                source_node_id=f"analysis_{request.task_id}",
                target_node_id=result_node.node_id,
                relation=ProvenanceRelation.CONTRIBUTES_TO,
            )
        )

    return ProvenanceGraph(
        graph_id=f"gaussian_product_{request.task_id}",
        result_package_id=result_package.package_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
    )

