import pytest
from chem_compute_core.contracts import (
    ArtifactRole,
    ClaimEligibility,
    CollectionPackage,
    DomainRef,
    EvidenceLevel,
    EvidencePackage,
    ExecutionPackage,
    GateResult,
    GateStatus,
    HandoffKind,
    HandoffPackage,
    NegativeResultKind,
    NegativeResultPackage,
    ReportLevel,
    ReportPackage,
    ReviewKind,
    ReviewPackage,
    Severity,
)
from chem_compute_core.plugin import PluginRegistry
from pydantic import ValidationError

import chem_compute_core as core


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def test_gate_result_contract() -> None:
    gate = GateResult(
        gate_id="gate.test",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="ok",
    )
    assert gate.status == GateStatus.PASS


def test_plugin_registry_empty() -> None:
    registry = PluginRegistry()
    assert registry.list_ids() == []


def test_execution_and_collection_packages_preserve_minimum_field_contracts() -> None:
    execution = ExecutionPackage(
        execution_package_id="exec.pkg.local.preview.001",
        mission_ref=_ref("mission.preview.001", "mission"),
        task_graph_ref=_ref("taskgraph.preview.001", "task_graph"),
        node_ref=_ref("node.preview.001", "task_node"),
        capability_ref=_ref("capability.vasp.preview", "capability"),
        engine_or_provider_ref=_ref("engine.vasp", "engine"),
        authorization_ticket_ref=_ref("auth.ticket.preview.001", "authorization_ticket"),
        materialized_input_refs=[_ref("input.bundle.preview.001", "materialized_input")],
        runner_profile_ref="local.noop",
        command_or_submission_descriptor="noop: preview execution package only",
        expected_artifact_roles=[ArtifactRole.LOG, "evidence_packet"],
        collect_policy="collect planned local preview artifacts only",
        failure_policy="return negative-result package instead of claim release",
    )
    collection = CollectionPackage(
        collection_package_id="collect.pkg.local.preview.001",
        execution_attempt_ref=execution.ref(),
        source_locations=["work/local-preview"],
        artifact_role_plan={"preview.log": ArtifactRole.LOG},
        sensitive_scan_required=True,
        max_transfer_bytes=4096,
        expected_required_files=["preview.log"],
        missing_file_policy="block report and emit negative-result package",
    )

    assert execution.authorization_ticket_ref.ref_type == "authorization_ticket"
    assert execution.ref().ref_type == "execution_package"
    assert collection.execution_attempt_ref == execution.ref()
    assert collection.ref().ref_type == "collection_package"


def test_evidence_package_enforces_claim_eligibility_ceiling() -> None:
    evidence = EvidencePackage(
        evidence_package_id="evidence.pkg.dry-run.001",
        artifact_refs=[_ref("artifact.preview.log", "artifact")],
        gate_refs=[_ref("gate.preview", "gate_result")],
        evidence_level=EvidenceLevel.DRY_RUN,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        limitations=["dry-run evidence cannot support accepted or external claims"],
    )

    assert evidence.ref().ref_type == "evidence_package"

    with pytest.raises(ValidationError, match="dry_run evidence cannot support"):
        EvidencePackage(
            evidence_package_id="evidence.pkg.invalid.001",
            artifact_refs=[_ref("artifact.preview.log", "artifact")],
            evidence_level=EvidenceLevel.DRY_RUN,
            claim_eligibility_ceiling=ClaimEligibility.EXTERNAL_RELEASE,
            limitations=["invalid ceiling should be rejected"],
        )


def test_report_handoff_review_and_negative_result_packages_keep_claim_boundaries() -> None:
    evidence_ref = _ref("evidence.pkg.dry-run.001", "evidence_package")
    report = ReportPackage(
        report_package_id="report.pkg.dry-run.001",
        mission_ref=_ref("mission.preview.001", "mission"),
        report_level=ReportLevel.DRY_RUN,
        evidence_package_refs=[evidence_ref],
        qualification_summary="Engineering-only dry-run report.",
        blocked_reasons=["no authorized real compute evidence"],
        next_actions=["request authorization before remote execution"],
    )
    handoff = HandoffPackage(
        handoff_package_id="handoff.pkg.repair.001",
        handoff_kind=HandoffKind.REPAIR,
        source_object_ref=report.ref(),
        target_context_ref=_ref("repair.context.preview.001", "repair_context"),
        state_snapshot_ref=_ref("state.snapshot.preview.001", "state_snapshot"),
        evidence_refs=[evidence_ref],
        limitations=["handoff is not authoritative state"],
        required_next_actions=["reproduce failure before patching"],
    )
    review = ReviewPackage(
        review_package_id="review.pkg.method.001",
        review_kind=ReviewKind.METHOD,
        subject_ref=report.ref(),
        evidence_refs=[evidence_ref],
        allowed_decisions=["request_more_evidence", "reject_claim_release"],
    )
    negative = NegativeResultPackage(
        negative_result_package_id="negative.pkg.preview.001",
        trigger_ref=report.ref(),
        negative_result_kind=NegativeResultKind.INSUFFICIENT_EVIDENCE,
        artifact_refs=[_ref("artifact.preview.log", "artifact")],
        what_is_still_usable=["local command wiring evidence"],
        what_is_forbidden_to_claim=["scientific success", "external release"],
    )

    assert report.ref().ref_type == "report_package"
    assert handoff.ref().ref_type == "handoff_package"
    assert review.ref().ref_type == "review_package"
    assert negative.ref().ref_type == "negative_result_package"

    with pytest.raises(ValidationError, match="what_is_forbidden_to_claim"):
        NegativeResultPackage(
            negative_result_package_id="negative.pkg.invalid.001",
            trigger_ref=report.ref(),
            negative_result_kind=NegativeResultKind.INCONCLUSIVE,
            what_is_forbidden_to_claim=[],
        )


def test_package_contracts_are_exported_from_core_package() -> None:
    assert core.ExecutionPackage is ExecutionPackage
    assert core.CollectionPackage is CollectionPackage
    assert core.EvidencePackage is EvidencePackage
    assert core.ReportPackage is ReportPackage
    assert core.HandoffPackage is HandoffPackage
    assert core.ReviewPackage is ReviewPackage
    assert core.NegativeResultPackage is NegativeResultPackage
