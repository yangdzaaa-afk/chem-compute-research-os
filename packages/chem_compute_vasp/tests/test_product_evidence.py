from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.artifact_provenance import EvidencePackageAssemblyModel
from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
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
from chem_compute_core.evidence_store import (
    EvidencePackageReadRequest,
    EvidencePackageWriteRequest,
    canonical_evidence_package_bytes,
)
from chem_compute_core.object_store import (
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadRequest,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    build_local_object_store_profile,
)
from chem_compute_core.provenance_store import ProvenanceGraphWriteRequest

from chem_compute_ops import (
    ArtifactBackedEvidenceStore,
    ArtifactBackedProvenanceStore,
    LocalArtifactStoreAdapter,
)
from chem_compute_vasp import (
    VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION,
    VaspDurableArtifactEvidence,
    VaspEvidenceArtifactKind,
    VaspFinalInputMaterializationReceipt,
    VaspMaterializedInputFile,
    VaspProductEvidencePackage,
    VaspProductEvidenceRequest,
    assemble_vasp_product_evidence,
    finalize_vasp_product_evidence_document,
)

_TASK_ID = "task.vasp.product-evidence.fixture"
_RUN_ID = "run.vasp.product-evidence.fixture"
_MATERIALIZATION_ID = "materialization.vasp.product-evidence.fixture"
_POTCAR_BYTES = b"PROM-T0030 synthetic POTCAR fixture\n"
_PACKAGE_ID = "evidence.package.vasp.product-evidence.fixture"
_PARSER_REF = DomainRef(
    ref_id="parsed.result.vasp.product-evidence.fixture",
    ref_type="parsed_result",
)
_ANALYSIS_REF = DomainRef(
    ref_id="analysis.result.vasp.product-evidence.fixture",
    ref_type="analysis_result",
)
_METHOD_PROFILE = MethodProfileRef(profile_id="vasp.pbe.fixture", version="1")


@dataclass(frozen=True)
class _FixtureContext:
    request: VaspProductEvidenceRequest
    artifact_store: LocalArtifactStoreAdapter
    profile: ObjectStoreProfile
    policy: ObjectStoreNamespacePolicy
    ticket: AuthorizationTicketModel


def test_vasp_product_evidence_builds_internal_review_ceiling_from_complete_chain(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)

    package = assemble_vasp_product_evidence(context.request)

    assert isinstance(package, VaspProductEvidencePackage)
    assert package.contract_version == VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION
    assert package.qualification_gate.status == GateStatus.PASS
    assert package.blockers == ()
    assert package.internal_scientific_report_eligible is True
    assert package.claim_eligibility_ceiling == ClaimEligibility.INTERNAL_REVIEW
    assert package.document_ready is True
    assert isinstance(package.assembly, EvidencePackageAssemblyModel)
    assert package.provenance_graph is not None
    assert package.result_package is not None
    assert package.scientific_success is False
    assert package.accepted_claim_permitted is False
    assert package.external_release_permitted is False
    assert package.claim_release_performed is False
    assert package.capability_promotion_performed is False


@pytest.mark.parametrize(
    ("mutator", "expected_blocker"),
    [
        (
            lambda request: request.model_copy(
                update={
                    "parsed_result_ref": None,
                    "parsed_result": None,
                    "parser_quality_gate": None,
                    "parser_version": None,
                }
            ),
            "parser_evidence_missing",
        ),
        (
            lambda request: request.model_copy(update={"reference_state": None}),
            "reference_state_missing",
        ),
        (
            lambda request: request.model_copy(
                update={
                    "convergence_gate": request.convergence_gate.model_copy(
                        update={
                            "status": GateStatus.FAIL,
                            "blockers": ["ionic_convergence_failed"],
                        }
                    )
                }
            ),
            "convergence_gate_not_passed",
        ),
        (
            lambda request: request.model_copy(
                update={
                    "artifact_evidence": tuple(
                        artifact
                        for artifact in request.artifact_evidence
                        if artifact.kind != VaspEvidenceArtifactKind.CONTCAR
                    )
                }
            ),
            "missing_artifact:contcar",
        ),
        (
            lambda request: request.model_copy(
                update={
                    "run_handle": request.run_handle.model_copy(
                        update={"task_id": "task.vasp.other"}
                    )
                }
            ),
            "run_handle_task_mismatch",
        ),
        (
            lambda request: request.model_copy(
                update={
                    "parsed_result": request.parsed_result.model_copy(
                        update={"artifact_refs": request.parsed_result.artifact_refs[:-1]}
                    )
                }
            ),
            "parser_artifact_chain_incomplete",
        ),
    ],
)
def test_vasp_product_evidence_caps_incomplete_or_inconsistent_chains(
    tmp_path: Path,
    mutator,
    expected_blocker: str,
) -> None:
    request = mutator(_context(tmp_path).request)

    package = assemble_vasp_product_evidence(request)

    assert package.qualification_gate.status == GateStatus.BLOCKED
    assert expected_blocker in package.blockers
    assert package.internal_scientific_report_eligible is False
    assert package.claim_eligibility_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert package.accepted_claim_permitted is False
    assert package.external_release_permitted is False


def test_vasp_product_evidence_caps_parser_replay_even_when_other_gates_pass(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    request = context.request.model_copy(
        update={"parser_evidence_level": EvidenceLevel.PARSER_REPLAY}
    )

    package = assemble_vasp_product_evidence(request)

    assert package.qualification_gate.status == GateStatus.BLOCKED
    assert "parser_evidence_not_authorized_real_compute" in package.blockers
    assert package.claim_eligibility_ceiling == ClaimEligibility.ENGINEERING_VALIDATION


def test_vasp_product_evidence_round_trips_through_shared_ops_stores(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    package = assemble_vasp_product_evidence(context.request)
    assert package.provenance_graph is not None

    provenance_store = ArtifactBackedProvenanceStore(
        artifact_store=context.artifact_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )
    provenance_write = provenance_store.write(
        ProvenanceGraphWriteRequest(
            graph=package.provenance_graph,
            authorization_ticket=context.ticket,
            operator="codex.fixture",
            purpose="PROM-T0030 product-evidence provenance fixture",
            producer_ref="chem_compute_vasp.product_evidence",
            producing_run_id=_RUN_ID,
            idempotency_key="prom-t0030:provenance",
        )
    )
    assert provenance_write.status == ObjectStoreWriteStatus.STORED
    assert provenance_write.storage_ref is not None

    document = finalize_vasp_product_evidence_document(
        package,
        provenance_graph_ref=provenance_write.storage_ref,
    )
    evidence_store = ArtifactBackedEvidenceStore(
        artifact_store=context.artifact_store,
        provenance_store=provenance_store,
        profile=context.profile,
        namespace_policy=context.policy,
    )
    evidence_write = evidence_store.write(
        EvidencePackageWriteRequest(
            document=document,
            authorization_ticket=context.ticket,
            operator="codex.fixture",
            purpose="PROM-T0030 product-evidence package fixture",
            producer_ref="chem_compute_vasp.product_evidence",
            producing_run_id=_RUN_ID,
            idempotency_key="prom-t0030:evidence",
        )
    )
    assert evidence_write.status == ObjectStoreWriteStatus.STORED
    assert evidence_write.storage_ref is not None

    loaded = evidence_store.read(EvidencePackageReadRequest(storage_ref=evidence_write.storage_ref))

    assert loaded.integrity_verified is True
    assert canonical_evidence_package_bytes(loaded.document) == (
        canonical_evidence_package_bytes(document)
    )
    assert loaded.projection.evidence_package_id == _PACKAGE_ID
    assert loaded.projection.claim_eligibility_ceiling == ClaimEligibility.INTERNAL_REVIEW
    assert loaded.projection.claim_release_performed is False


def _context(tmp_path: Path) -> _FixtureContext:
    profile = build_local_object_store_profile(
        profile_id="artifact.local.prom-t0030",
        base_path=str(tmp_path / "artifact-store"),
        authorization_ref="auth.prom-t0030.fixture",
        max_storage_mb=4,
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="prom-t0030-fixture",
        allowed_prefixes=("inputs/", "outputs/", "logs/", "provenance/", "evidence/"),
        max_object_bytes=1024 * 1024,
    )
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0030.fixture",
        approval_decision_ref="approval.prom-t0030.fixture",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile.profile_id],
        resource_limits={"storage_bytes": 4 * 1024 * 1024},
        target_environment="local",
        stop_conditions=["temporary pytest artifact root only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    artifact_store = LocalArtifactStoreAdapter(profile)
    artifact_evidence = tuple(
        _store_artifact(
            artifact_store=artifact_store,
            profile=profile,
            policy=policy,
            ticket=ticket,
            kind=kind,
        )
        for kind in VaspEvidenceArtifactKind
    )
    materialization = _materialization_receipt(tmp_path, artifact_evidence)
    run_handle = RunHandle(
        run_id=_RUN_ID,
        task_id=_TASK_ID,
        runner_profile_id="runner.ssh-slurm.fixture",
        external_id="41500",
    )
    authorization_ref = artifact_evidence[0].write_receipt.authorization_receipt_ref
    submit_result = RunnerSubmitResult(
        request_id="submit.prom-t0030.fixture",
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
        if artifact.kind in _raw_output_kinds()
    ]
    assert all(artifact is not None for artifact in raw_artifacts)
    collection_result = RunnerArtifactCollectionResult(
        request_id="collect.prom-t0030.fixture",
        artifact_bundle=ArtifactBundle(
            run_id=_RUN_ID,
            artifacts=[ArtifactReceipt.model_validate(artifact) for artifact in raw_artifacts],
        ),
        queue_status=terminal_status,
        authorization_receipt_ref=authorization_ref,
    )
    raw_refs = [
        artifact.artifact_ref()
        for artifact in artifact_evidence
        if artifact.kind in _raw_output_kinds()
    ]
    parsed_result = ParsedResult(
        task_id=_TASK_ID,
        parser_id="vasp.output.product.v1",
        data={
            "convergence_summary": {"ionic_converged": True},
            "energy_summary": {"selected_total_energy_ev": -10.5},
            "force_summary": {"selected_max_force_ev_per_ang": 0.01},
        },
        artifact_refs=[ref.ref_id for ref in raw_refs],
    )
    parser_gate = GateResult(
        gate_id="vasp.parser.product.fixture",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Product parser fixture covers all required output artifacts.",
        evidence_refs=[_PARSER_REF.ref_id, *(ref.ref_id for ref in raw_refs)],
    )
    convergence_gate = GateResult(
        gate_id="vasp.convergence.product.fixture",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Fixture convergence fields pass the product contract.",
        evidence_refs=[_PARSER_REF.ref_id, *(ref.ref_id for ref in raw_refs)],
    )
    reference_state = ReferenceState(
        reference_state_id="reference.state.vasp.product-evidence.fixture",
        rule_kernel_ref=DomainRef(
            ref_id="rule.kernel.vasp.product-evidence.fixture",
            ref_type="scientific_rule_kernel",
        ),
        evidence_ledger_ref=DomainRef(
            ref_id="evidence.ledger.vasp.product-evidence.fixture",
            ref_type="evidence_ledger",
        ),
        claim_release_policy_ref=DomainRef(
            ref_id="claim.policy.vasp.product-evidence.fixture",
            ref_type="claim_release_policy",
        ),
        method_profile_refs=[_METHOD_PROFILE],
        source_object_ref=DomainRef(
            ref_id="source.object.vasp.product-evidence.fixture",
            ref_type="canonical_structure",
        ),
        unit_system="eV-Angstrom",
        condition_refs=[
            DomainRef(
                ref_id="condition.vasp.product-evidence.fixture",
                ref_type="structure_condition_set",
            )
        ],
        consistency_policy_ref=DomainRef(
            ref_id="consistency.policy.vasp.product-evidence.fixture",
            ref_type="consistency_policy",
        ),
    )
    analysis_gate = GateResult(
        gate_id="vasp.analysis.product.fixture",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Fixture analysis bindings pass for contract validation.",
        evidence_refs=[
            _PARSER_REF.ref_id,
            reference_state.reference_state_id,
            convergence_gate.gate_id,
        ],
    )
    analysis_result = AnalysisResult(
        task_id=_TASK_ID,
        analyzer_id="vasp.analysis.product.v1",
        summary={
            "run_id": _RUN_ID,
            "parsed_result_ref": _PARSER_REF.ref_id,
            "reference_state_ref": reference_state.reference_state_id,
            "method_profile_id": _METHOD_PROFILE.profile_id,
            "method_profile_version": _METHOD_PROFILE.version,
            "qualification_scope": "internal_scientific_report",
        },
        gate_results=[analysis_gate],
    )
    request = VaspProductEvidenceRequest(
        evidence_package_id=_PACKAGE_ID,
        task_id=_TASK_ID,
        materialization_receipt=materialization,
        run_handle=run_handle,
        submit_result=submit_result,
        terminal_status=terminal_status,
        collection_result=collection_result,
        artifact_evidence=artifact_evidence,
        parsed_result_ref=_PARSER_REF,
        parsed_result=parsed_result,
        parser_version="vasp.output.product.v1",
        parser_quality_gate=parser_gate,
        parser_evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        method_profile_ref=_METHOD_PROFILE,
        reference_state=reference_state,
        convergence_gate=convergence_gate,
        analysis_result_ref=_ANALYSIS_REF,
        analysis_result=analysis_result,
        evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        citation_refs=(
            DomainRef(ref_id="PROM-T0030", ref_type="task"),
            DomainRef(ref_id="source.vasp.product.fixture", ref_type="source_record"),
        ),
        limitations=("Synthetic unit contract fixture; not real VASP qualification evidence.",),
    )
    return _FixtureContext(
        request=request,
        artifact_store=artifact_store,
        profile=profile,
        policy=policy,
        ticket=ticket,
    )


def _store_artifact(
    *,
    artifact_store: LocalArtifactStoreAdapter,
    profile: ObjectStoreProfile,
    policy: ObjectStoreNamespacePolicy,
    ticket: AuthorizationTicketModel,
    kind: VaspEvidenceArtifactKind,
) -> VaspDurableArtifactEvidence:
    role = _artifact_role(kind)
    prefix = "inputs" if kind in _input_kinds() else "logs" if kind in _log_kinds() else "outputs"
    content = f"PROM-T0030 fixture {kind.value}\n".encode()
    write = artifact_store.write(
        ObjectStoreWriteRequest(
            profile=profile,
            namespace_policy=policy,
            object_key=f"{prefix}/{kind.value}",
            content=content,
            media_type="application/json"
            if kind == VaspEvidenceArtifactKind.POTCAR_MANIFEST
            else "text/plain",
            role=role,
            producer_ref="test.prom-t0030.product-evidence",
            producing_run_id=(_MATERIALIZATION_ID if kind in _input_kinds() else _RUN_ID),
            authorization_ticket=ticket,
            operator="codex.fixture",
            purpose=f"PROM-T0030 store {kind.value} fixture",
            idempotency_key=f"prom-t0030:{kind.value}",
        )
    )
    assert write.status == ObjectStoreWriteStatus.STORED
    assert write.manifest_sha256 is not None
    read = artifact_store.read(
        ObjectStoreReadRequest(
            profile=profile,
            namespace_policy=policy,
            object_key=write.object_key,
            expected_sha256=write.content_sha256,
            expected_manifest_sha256=write.manifest_sha256,
        )
    )
    return VaspDurableArtifactEvidence(
        kind=kind,
        write_receipt=write,
        read_receipt=read,
    )


def _materialization_receipt(
    tmp_path: Path,
    artifacts: tuple[VaspDurableArtifactEvidence, ...],
) -> VaspFinalInputMaterializationReceipt:
    by_kind = {artifact.kind: artifact for artifact in artifacts}
    workdir = (tmp_path / "materialized-input").resolve()
    file_specs = (
        ("POSCAR", VaspEvidenceArtifactKind.POSCAR, "structure_input"),
        ("INCAR", VaspEvidenceArtifactKind.INCAR, "method_input"),
        ("KPOINTS", VaspEvidenceArtifactKind.KPOINTS, "sampling_input"),
        (
            "POTCAR.manifest.json",
            VaspEvidenceArtifactKind.POTCAR_MANIFEST,
            "pseudopotential_manifest",
        ),
    )
    files = [
        VaspMaterializedInputFile(
            relative_path=relative_path,
            absolute_path=workdir / relative_path,
            role=role,
            content_sha256=by_kind[kind].write_receipt.content_sha256,
            byte_size=by_kind[kind].write_receipt.byte_size,
        )
        for relative_path, kind, role in file_specs
    ]
    files.append(
        VaspMaterializedInputFile(
            relative_path="POTCAR",
            absolute_path=workdir / "POTCAR",
            role="pseudopotential_input",
            content_sha256=sha256(_POTCAR_BYTES).hexdigest(),
            byte_size=len(_POTCAR_BYTES),
        )
    )
    bundle = MaterializedInputBundle(
        task_id=_TASK_ID,
        workdir=workdir,
        artifact_refs=[],
        file_manifest=[
            MaterializedInputFile(
                relative_path=relative_path,
                role=role,
                description=f"Fixture {relative_path}",
                write_mode="exclusive_create",
                would_write=True,
                limitations=["PROM-T0030 unit fixture"],
            )
            for relative_path, role in (
                *((path, role) for path, _, role in file_specs),
                ("POTCAR", "pseudopotential_input"),
            )
        ],
    )

    def gate(gate_id: str) -> GateResult:
        return GateResult(
            gate_id=gate_id,
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="Fixture gate passed.",
            evidence_refs=[_MATERIALIZATION_ID],
        )

    authorization_ref = artifacts[0].write_receipt.authorization_receipt_ref
    return VaspFinalInputMaterializationReceipt(
        receipt_id="receipt.vasp.product-evidence.fixture",
        materialization_id=_MATERIALIZATION_ID,
        task_id=_TASK_ID,
        workdir=workdir,
        rendered_input_ref="rendered.input.vasp.product-evidence.fixture",
        final_input_approval_ref=DomainRef(
            ref_id="final.input.approval.vasp.product-evidence.fixture",
            ref_type="final_input_approval",
        ),
        potcar_policy_ref="potcar.policy.vasp.product-evidence.fixture",
        potcar_content_sha256=sha256(_POTCAR_BYTES).hexdigest(),
        potcar_byte_length=len(_POTCAR_BYTES),
        authorization_ref=DomainRef(
            ref_id="compute.authorization.vasp.product-evidence.fixture",
            ref_type="compute_authorization",
        ),
        authorization_receipt_ref=authorization_ref,
        files=files,
        materialized_input_bundle=bundle,
        final_input_gate=gate("vasp.input_materialization.final_input_approval"),
        potcar_policy_gate=gate("vasp.input_materialization.potcar_policy"),
        authorization_gate=gate("vasp.input_materialization.authorization"),
        filesystem_authorization_gate=gate("vasp.input_materialization.filesystem"),
        authorized_at=datetime.now(UTC),
    )


def _artifact_role(kind: VaspEvidenceArtifactKind) -> ArtifactRole:
    if kind in _input_kinds():
        return ArtifactRole.RENDERED_INPUT
    if kind in _log_kinds():
        return ArtifactRole.LOG
    return ArtifactRole.RAW_OUTPUT


def _input_kinds() -> frozenset[VaspEvidenceArtifactKind]:
    return frozenset(
        {
            VaspEvidenceArtifactKind.POSCAR,
            VaspEvidenceArtifactKind.INCAR,
            VaspEvidenceArtifactKind.KPOINTS,
            VaspEvidenceArtifactKind.POTCAR_MANIFEST,
        }
    )


def _raw_output_kinds() -> frozenset[VaspEvidenceArtifactKind]:
    return frozenset(
        {
            VaspEvidenceArtifactKind.OUTCAR,
            VaspEvidenceArtifactKind.OSZICAR,
            VaspEvidenceArtifactKind.VASPRUN_XML,
            VaspEvidenceArtifactKind.CONTCAR,
        }
    )


def _log_kinds() -> frozenset[VaspEvidenceArtifactKind]:
    return frozenset(
        {
            VaspEvidenceArtifactKind.STDOUT_LOG,
            VaspEvidenceArtifactKind.STDERR_LOG,
        }
    )
