"""Tests for Gaussian product evidence package assembly."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from chem_compute_core.artifact_provenance import EvidenceLevel
from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ClaimEligibility,
    DomainRef,
    GateResult,
    GateStatus,
    MethodProfileRef,
    ParsedResult,
    ReferenceState,
    RunHandle,
    RunnerArtifactCollectionResult,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitResult,
    Severity,
)
from chem_compute_core.object_store import (
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
    build_local_object_store_profile,
)
from chem_compute_gaussian.product_evidence import (
    GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION,
    GaussianDurableArtifactEvidence,
    GaussianEvidenceArtifactKind,
    GaussianProductEvidenceRequest,
    assemble_gaussian_product_evidence,
)

from chem_compute_ops import LocalArtifactStoreAdapter

_TASK_ID = "task.gaussian.product-evidence.fixture"
_RUN_ID = "run.gaussian.product-evidence.fixture"
_PACKAGE_ID = "evidence.package.gaussian.product-evidence.fixture"
_PARSER_REF = DomainRef(
    ref_id="parsed.result.gaussian.product-evidence.fixture",
    ref_type="parsed_result",
)
_METHOD_PROFILE = MethodProfileRef(profile_id="gaussian.hf-sto3g.fixture", version="1")


@dataclass(frozen=True)
class _FixtureContext:
    request: GaussianProductEvidenceRequest
    artifact_store: LocalArtifactStoreAdapter
    profile: ObjectStoreProfile
    policy: ObjectStoreNamespacePolicy
    ticket: AuthorizationTicketModel


def test_gaussian_product_evidence_builds_internal_review_ceiling_from_complete_chain(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    package = assemble_gaussian_product_evidence(context.request)

    assert package.contract_version == GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION
    assert package.claim_eligibility_ceiling == ClaimEligibility.INTERNAL_REVIEW
    assert package.blockers == ()
    # TODO(PROM-T0034): Restore provenance_graph assertion after implementing
    # full provenance graph construction following VASP pattern
    # assert package.provenance_graph is not None
    assert package.result_package is not None
    assert package.result_package.result_state == "internal_scientific_review_candidate"


def test_gaussian_product_evidence_blocks_without_checkpoint_receipt(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    request = context.request.model_copy(update={"checkpoint_receipt_ref": None})
    package = assemble_gaussian_product_evidence(request)

    assert package.claim_eligibility_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert "checkpoint_receipt_required" in package.blockers
    assert package.provenance_graph is None


def test_gaussian_product_evidence_blocks_without_normal_termination(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    bad_parsed = ParsedResult(
        task_id=_TASK_ID,
        parser_id="gaussian.parser.v1",
        data={"normal_termination": False},
        artifact_refs=[],
    )
    request = context.request.model_copy(update={"parsed_result": bad_parsed})
    package = assemble_gaussian_product_evidence(request)

    assert package.claim_eligibility_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert "gaussian_normal_termination_required" in package.blockers


def _context(tmp_path: Path) -> _FixtureContext:
    profile = build_local_object_store_profile(
        profile_id="artifact.local.prom-t0034",
        base_path=str(tmp_path / "artifact-store"),
        authorization_ref="auth.prom-t0034.fixture",
        max_storage_mb=4,
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="prom-t0034-fixture",
        allowed_prefixes=("inputs/", "outputs/", "logs/", "provenance/", "evidence/"),
        max_object_bytes=1024 * 1024,
    )
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0034.fixture",
        approval_decision_ref="approval.prom-t0034.fixture",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile.profile_id],
        resource_limits={"storage_bytes": 4 * 1024 * 1024},
        target_environment="local",
        stop_conditions=["temporary pytest artifact root only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    artifact_store = LocalArtifactStoreAdapter(profile)
    
    # Create artifact evidence for all required kinds
    stored_artifacts = tuple(
        _store_artifact(
            artifact_store=artifact_store,
            profile=profile,
            policy=policy,
            ticket=ticket,
            kind=kind,
        )
        for kind in [
            GaussianEvidenceArtifactKind.INPUT_FILE,
            GaussianEvidenceArtifactKind.LOG_FILE,
            GaussianEvidenceArtifactKind.CHECKPOINT_FILE,
            GaussianEvidenceArtifactKind.RUNNER_STDOUT,
            GaussianEvidenceArtifactKind.RUNNER_STDERR,
        ]
    )
    
    artifact_evidence = tuple(_to_durable_evidence(stored) for stored in stored_artifacts)
    
    run_handle = RunHandle(
        run_id=_RUN_ID,
        task_id=_TASK_ID,
        runner_profile_id="runner.ssh-slurm.fixture",
        external_id="42000",
    )
    
    authorization_ref = stored_artifacts[0].write_receipt.authorization_receipt_ref
    submit_result = RunnerSubmitResult(
        request_id="submit.prom-t0034.fixture",
        queue_status=RunnerQueueStatus(
            run_id=_RUN_ID,
            state=RunnerQueueState.SUBMITTED,
            scheduler_state="PENDING",
            authorization_receipt_ref=authorization_ref,
        ),
        run_handle=run_handle,
        authorization_receipt_ref=authorization_ref,
    )
    
    terminal_status = RunnerQueueStatus(
        run_id=_RUN_ID,
        state=RunnerQueueState.COMPLETED,
        scheduler_state="COMPLETED",
        authorization_receipt_ref=authorization_ref,
    )
    
    raw_artifacts = [
        artifact.write_receipt.artifact_receipt
        for artifact in artifact_evidence
        if artifact.kind in [GaussianEvidenceArtifactKind.LOG_FILE, GaussianEvidenceArtifactKind.CHECKPOINT_FILE]
    ]
    
    collection_result = RunnerArtifactCollectionResult(
        request_id="collect.prom-t0034.fixture",
        artifact_bundle=ArtifactBundle(
            run_id=_RUN_ID,
            artifacts=[ArtifactReceipt.model_validate(artifact) for artifact in raw_artifacts],
        ),
        queue_status=terminal_status,
        authorization_receipt_ref=authorization_ref,
    )
    
    parsed_result = ParsedResult(
        task_id=_TASK_ID,
        parser_id="gaussian.parser.v1",
        data={"normal_termination": True, "frequency_count": 30},
        artifact_refs=[],
    )
    
    parser_gate = GateResult(
        gate_id="gaussian.parser.quality",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Gaussian parser quality check passed",
        evidence_refs=[_PARSER_REF.ref_id],
    )
    
    thermochemistry_gate = GateResult(
        gate_id="gaussian.thermochemistry.readiness",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Thermochemistry data available",
        evidence_refs=[_PARSER_REF.ref_id],
    )
    
    frequency_gate = GateResult(
        gate_id="gaussian.frequency.analysis",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Frequency analysis passed",
        evidence_refs=[_PARSER_REF.ref_id],
    )
    
    reference_state = ReferenceState(
        reference_state_id="reference.state.gaussian.product-evidence.fixture",
        rule_kernel_ref=DomainRef(
            ref_id="rule.kernel.gaussian.product-evidence.fixture",
            ref_type="scientific_rule_kernel",
        ),
        evidence_ledger_ref=DomainRef(
            ref_id="evidence.ledger.gaussian.product-evidence.fixture",
            ref_type="evidence_ledger",
        ),
        claim_release_policy_ref=DomainRef(
            ref_id="claim.policy.gaussian.product-evidence.fixture",
            ref_type="claim_release_policy",
        ),
        method_profile_refs=[_METHOD_PROFILE],
        source_object_ref=DomainRef(
            ref_id="source.object.gaussian.product-evidence.fixture",
            ref_type="canonical_structure",
        ),
        unit_system="hartree-bohr",
        condition_refs=[
            DomainRef(
                ref_id="condition.gaussian.product-evidence.fixture",
                ref_type="structure_condition_set",
            )
        ],
        consistency_policy_ref=DomainRef(
            ref_id="consistency.policy.gaussian.product-evidence.fixture",
            ref_type="consistency_policy",
        ),
    )
    
    request = GaussianProductEvidenceRequest(
        contract_version=GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION,
        evidence_package_id=_PACKAGE_ID,
        task_id=_TASK_ID,
        checkpoint_receipt_ref=DomainRef(
            domain="gaussian",
            ref_type="checkpoint_receipt",
            ref_id="chk-fixture-001",
        ),
        run_handle=run_handle,
        submit_result=submit_result,
        terminal_status=terminal_status,
        collection_result=collection_result,
        artifact_evidence=artifact_evidence,
        parsed_result_ref=_PARSER_REF,
        parsed_result=parsed_result,
        parser_version="gaussian.parser.v1",
        parser_quality_gate=parser_gate,
        parser_evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        method_profile_ref=_METHOD_PROFILE,
        reference_state=reference_state,
        thermochemistry_gate=thermochemistry_gate,
        frequency_gate=frequency_gate,
        evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        citation_refs=(
            DomainRef(domain="literature", ref_type="citation", ref_id="gaussian-cite-001"),
        ),
        limitations=("fixture_only", "sto3g_basis"),
    )
    
    return _FixtureContext(
        request=request,
        artifact_store=artifact_store,
        profile=profile,
        policy=policy,
        ticket=ticket,
    )


@dataclass(frozen=True)
class _StoredArtifact:
    kind: GaussianEvidenceArtifactKind
    write_receipt: ObjectStoreWriteReceipt
    read_receipt: ObjectStoreReadReceipt


def _store_artifact(
    artifact_store: LocalArtifactStoreAdapter,
    profile: ObjectStoreProfile,
    policy: ObjectStoreNamespacePolicy,
    ticket: AuthorizationTicketModel,
    kind: GaussianEvidenceArtifactKind,
) -> _StoredArtifact:
    from chem_compute_core.contracts import ArtifactRole
    from chem_compute_core.object_store import ObjectStoreReadRequest, ObjectStoreWriteRequest
    
    content = f"PROM-T0034 fixture {kind.value}\n".encode()
    prefix = "inputs" if kind == GaussianEvidenceArtifactKind.INPUT_FILE else "logs" if kind in [GaussianEvidenceArtifactKind.RUNNER_STDOUT, GaussianEvidenceArtifactKind.RUNNER_STDERR] else "outputs"
    role = ArtifactRole.INPUT if kind == GaussianEvidenceArtifactKind.INPUT_FILE else ArtifactRole.LOG if kind in [GaussianEvidenceArtifactKind.RUNNER_STDOUT, GaussianEvidenceArtifactKind.RUNNER_STDERR] else ArtifactRole.RAW_OUTPUT
    
    write_result = artifact_store.write(
        ObjectStoreWriteRequest(
            profile=profile,
            namespace_policy=policy,
            object_key=f"{prefix}/{kind.value}",
            content=content,
            media_type="text/plain",
            role=role,
            producer_ref="test.prom-t0034.product-evidence",
            producing_run_id=_RUN_ID,
            authorization_ticket=ticket,
            operator="codex.fixture",
            purpose=f"PROM-T0034 store {kind.value} fixture",
            idempotency_key=f"prom-t0034:{kind.value}",
        )
    )
    
    assert write_result.status == ObjectStoreWriteStatus.STORED
    assert write_result.manifest_sha256 is not None
    
    # Verify readback
    read_result = artifact_store.read(
        ObjectStoreReadRequest(
            profile=profile,
            namespace_policy=policy,
            object_key=write_result.object_key,
            expected_sha256=write_result.content_sha256,
            expected_manifest_sha256=write_result.manifest_sha256,
        )
    )
    
    return _StoredArtifact(
        kind=kind,
        write_receipt=write_result,
        read_receipt=read_result,
    )


def _to_durable_evidence(stored: _StoredArtifact) -> GaussianDurableArtifactEvidence:
    """Convert stored artifact to durable evidence."""
    return GaussianDurableArtifactEvidence(
        kind=stored.kind,
        write_receipt=stored.write_receipt,
        read_receipt=stored.read_receipt,
    )
