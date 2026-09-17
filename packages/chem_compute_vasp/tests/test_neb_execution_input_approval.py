from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ArtifactRole,
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    Severity,
)
from chem_compute_core.structure_review import StructureReviewOutcome
from chem_compute_core.submission_gate import SubmissionHashBinding, SubmissionInputManifest
from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebInputQualificationEvidence,
    VaspNebStructureReviewQualificationBinding,
)
from chem_compute_vasp.neb_execution_input_approval import (
    VaspNebExecutionInputApprovalV1,
    evaluate_vasp_neb_execution_input_approval,
)
from chem_compute_vasp.scientific_gates import VaspMethodProfileBinding
from chem_compute_vasp.submission_service import VaspResolvedSubmission
from pydantic import ValidationError

NOW = datetime(2026, 7, 27, 12, 0, tzinfo=UTC)
IMAGE_IDS = ("00", "01", "02")
INCAR_SHA256 = "1" * 64
KPOINTS_SHA256 = "2" * 64
POTCAR_SHA256 = "3" * 64
POTCAR_MANIFEST_SHA256 = "4" * 64
IMAGE_MANIFEST_SHA256 = "5" * 64
SUBMIT_SHA256 = "6" * 64
IMAGE_HASHES = ("7" * 64, "8" * 64, "9" * 64)
METHOD_PROFILE = VaspMethodProfileBinding(
    profile_id="vasp.test.neb",
    profile_version="1",
    profile_sha256="a" * 64,
)


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _gate(gate_id: str, status: GateStatus = GateStatus.PASS) -> GateResult:
    blockers = [] if status is GateStatus.PASS else [f"{gate_id}_blocked"]
    return GateResult(
        gate_id=gate_id,
        status=status,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message="fixture gate",
        evidence_refs=[f"evidence:{gate_id}"],
        blockers=blockers,
    )


def _manifest(
    *,
    files: tuple[SubmissionHashBinding, ...] | None = None,
) -> SubmissionInputManifest:
    bindings = files or (
        SubmissionHashBinding(label="INCAR", sha256=INCAR_SHA256),
        SubmissionHashBinding(label="KPOINTS", sha256=KPOINTS_SHA256),
        SubmissionHashBinding(label="POTCAR", sha256=POTCAR_SHA256),
        SubmissionHashBinding(
            label="POTCAR.manifest.json",
            sha256=POTCAR_MANIFEST_SHA256,
        ),
        SubmissionHashBinding(
            label="NEB_IMAGES.manifest.json",
            sha256=IMAGE_MANIFEST_SHA256,
        ),
        *tuple(
            SubmissionHashBinding(label=f"{image_id}/POSCAR", sha256=digest)
            for image_id, digest in zip(IMAGE_IDS, IMAGE_HASHES, strict=True)
        ),
        SubmissionHashBinding(label="submit.sh", sha256=SUBMIT_SHA256),
    )
    return SubmissionInputManifest.issue(
        namespace="neb/task-0206-fixture",
        files=bindings,
        structure_sha256=IMAGE_MANIFEST_SHA256,
        script_sha256=SUBMIT_SHA256,
    )


def _input_evidence(
    manifest: SubmissionInputManifest,
    *,
    gate_status: GateStatus = GateStatus.PASS,
) -> VaspNebInputQualificationEvidence:
    return VaspNebInputQualificationEvidence.issue(
        input_set_ref=_ref("materialized-neb.fixture", "materialized_input_bundle"),
        input_set_sha256=manifest.content_sha256,
        incar_sha256=INCAR_SHA256,
        method_profile=METHOD_PROFILE,
        image_ids=IMAGE_IDS,
        neb_images=1,
        isif=2,
        ibrion=3,
        iopt=3,
        lclimb=True,
        spring=-5.0,
        potim=0.0,
        lwave=False,
        lcharg=False,
        input_consistency_gate=_gate("vasp.neb.input", gate_status),
        parameter_reason_gate=_gate("vasp.neb.parameter-reasons", gate_status),
    )


def _review_binding(
    *,
    outcome: StructureReviewOutcome = StructureReviewOutcome.PASS,
    valid_until: datetime | None = None,
) -> VaspNebStructureReviewQualificationBinding:
    return VaspNebStructureReviewQualificationBinding.issue(
        receipt_ref=_ref("structure-review.fixture", "structure_review_receipt"),
        receipt_sha256="b" * 64,
        outcome=outcome,
        issued_at=NOW - timedelta(minutes=5),
        valid_until=valid_until or NOW + timedelta(days=1),
        path_evidence_ref=_ref("neb-path.fixture", "vasp_neb_path_evidence"),
        path_evidence_sha256="c" * 64,
        image_ids=IMAGE_IDS,
        sequence_semantic_sha256="d" * 64,
    )


def _approval(
    manifest: SubmissionInputManifest,
    *,
    input_evidence: VaspNebInputQualificationEvidence | None = None,
    structure_review: VaspNebStructureReviewQualificationBinding | None = None,
) -> VaspNebExecutionInputApprovalV1:
    return VaspNebExecutionInputApprovalV1.issue(
        task_ref=_ref("task-0206-neb.fixture", "calculation_task"),
        expected_manifest=manifest,
        input_evidence=input_evidence or _input_evidence(manifest),
        structure_review=structure_review or _review_binding(),
        image_manifest_sha256=IMAGE_MANIFEST_SHA256,
        potcar_policy_ref=_ref("potcar-policy.fixture", "potcar_policy"),
        potcar_sha256=POTCAR_SHA256,
        potcar_size_bytes=1024,
        approved_at=NOW - timedelta(minutes=1),
        valid_until=NOW + timedelta(hours=1),
    )


def test_neb_execution_approval_binds_the_complete_input_tree() -> None:
    manifest = _manifest()

    approval = _approval(manifest)
    gate = evaluate_vasp_neb_execution_input_approval(
        manifest,
        approval,
        evaluated_at=NOW,
    )

    assert gate.status is GateStatus.PASS
    assert gate.blockers == []
    assert approval.expected_manifest == manifest
    assert approval.input_evidence.input_set_sha256 == manifest.content_sha256
    assert approval.image_ids == IMAGE_IDS
    assert approval.can_submit is True
    assert approval.potcar_content_exposed is False
    assert approval.scientific_success is False
    assert approval.capability_promotion_performed is False


def test_resolved_vasp_neb_submission_uses_neb_approval_authority(
    tmp_path: Path,
) -> None:
    source = tmp_path / "neb-input"
    source.mkdir()
    manifest = _manifest()
    approval = _approval(manifest)
    source_ref = approval.input_evidence.input_set_ref
    authorization = ComputeAuthorization(
        authorization_id="authorization.neb.fixture",
        operator="assistant.fixture",
        purpose="Exercise a typed NEB submission contract without side effects.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["runner.vasp.neb.fixture"],
        max_walltime_minutes=10,
        expires_at=NOW + timedelta(hours=1),
        allowed_commands=["sbatch submit.sh"],
        max_nodes=1,
        max_cpus=8,
        max_gpus=0,
        max_storage_gb=1.0,
        stop_conditions=["pytest contract only"],
        authorization_ticket_ref="authorization.neb.fixture",
        approval_decision_ref="approval.neb.fixture",
        side_effect_level="P5",
        allowed_actions=["run.submit"],
        target_environment="cluster",
    )

    resolved = VaspResolvedSubmission(
        request_locator=str(source),
        request_ref=source_ref,
        source_locator=source,
        source_ref=source_ref,
        campaign_id="campaign.neb.fixture",
        task_key="task.neb.fixture",
        purpose="Submit one fully bound NEB fixture.",
        task_family="neb",
        final_input_approval=None,
        neb_input_approval=approval,
        expected_local_manifest=manifest,
        authorization=authorization,
        runner_profile_ref="runner.vasp.neb.fixture",
        ticket_runner_profile_ref="runner.vasp.neb.fixture",
        remote_namespace="campaign.neb.fixture/task.neb.fixture",
        fencing_token=7,
        highest_fencing_token=7,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=4,
        budget_cpus=8,
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
        execution_package=ExecutionPackage(
            execution_package_id="execution-package.neb.fixture",
            mission_ref=_ref("mission.neb.fixture", "mission"),
            task_graph_ref=_ref("task-graph.neb.fixture", "task_graph"),
            node_ref=approval.task_ref,
            capability_ref=_ref(
                "capability.vasp.submission_control_v3",
                "capability",
            ),
            engine_or_provider_ref=_ref("vasp.default", "engine_plugin"),
            authorization_ticket_ref=authorization.ref(),
            materialized_input_refs=[source_ref],
            runner_profile_ref="runner.vasp.neb.fixture",
            command_or_submission_descriptor="sbatch submit.sh",
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect_vasp_neb_required_outputs",
            failure_policy="route_vasp_neb_failures_to_recovery_policy",
        ),
        input_bundle=MaterializedInputBundle(
            task_id="task.neb.fixture",
            workdir=source,
            file_manifest=[
                MaterializedInputFile(
                    relative_path=binding.label,
                    role="vasp_neb_input",
                    description="Input bound by NEB execution approval.",
                    write_mode="already_materialized",
                    would_write=False,
                )
                for binding in manifest.files
            ],
        ),
    )

    assert resolved.task_family == "neb"
    assert resolved.final_input_approval is None
    assert resolved.neb_input_approval == approval
    assert resolved.expected_local_manifest == approval.expected_manifest


@pytest.mark.parametrize(
    ("mutate", "expected_blocker"),
    [
        (
            lambda files: tuple(item for item in files if item.label != "01/POSCAR"),
            "neb_execution_image_file_set_mismatch",
        ),
        (
            lambda files: (
                *files,
                SubmissionHashBinding(label="01/OUTCAR", sha256="e" * 64),
            ),
            "neb_execution_unapproved_file",
        ),
        (
            lambda files: tuple(
                item.model_copy(update={"sha256": "f" * 64}) if item.label == "POTCAR" else item
                for item in files
            ),
            "neb_execution_potcar_hash_mismatch",
        ),
    ],
)
def test_neb_execution_approval_rejects_incomplete_or_unbound_inputs(
    mutate,
    expected_blocker: str,
) -> None:
    original = _manifest()
    changed = _manifest(files=mutate(original.files))

    gate = evaluate_vasp_neb_execution_input_approval(
        changed,
        _approval(original),
        evaluated_at=NOW,
    )

    assert gate.status is GateStatus.FAIL
    assert expected_blocker in gate.blockers


def test_neb_execution_approval_rejects_unsafe_manifest_paths() -> None:
    with pytest.raises(ValidationError, match="submission hash label"):
        SubmissionHashBinding(label="../POTCAR", sha256=POTCAR_SHA256)

    with pytest.raises(ValidationError, match="submission hash label"):
        SubmissionHashBinding(label="01\\POSCAR", sha256=IMAGE_HASHES[1])


@pytest.mark.parametrize(
    ("input_status", "review_outcome", "review_valid_until", "expected_blocker"),
    [
        (
            GateStatus.FAIL,
            StructureReviewOutcome.PASS,
            NOW + timedelta(days=1),
            "neb_execution_input_consistency_not_passed",
        ),
        (
            GateStatus.PASS,
            StructureReviewOutcome.FAIL,
            NOW + timedelta(days=1),
            "neb_execution_structure_review_not_passed",
        ),
        (
            GateStatus.PASS,
            StructureReviewOutcome.PASS,
            NOW - timedelta(seconds=1),
            "neb_execution_structure_review_expired",
        ),
    ],
)
def test_neb_execution_approval_fails_closed_on_upstream_gate_or_review_drift(
    input_status: GateStatus,
    review_outcome: StructureReviewOutcome,
    review_valid_until: datetime,
    expected_blocker: str,
) -> None:
    manifest = _manifest()
    approval = _approval(
        manifest,
        input_evidence=_input_evidence(manifest, gate_status=input_status),
        structure_review=_review_binding(
            outcome=review_outcome,
            valid_until=review_valid_until,
        ),
    )

    gate = evaluate_vasp_neb_execution_input_approval(
        manifest,
        approval,
        evaluated_at=NOW,
    )

    assert gate.status is GateStatus.FAIL
    assert expected_blocker in gate.blockers
