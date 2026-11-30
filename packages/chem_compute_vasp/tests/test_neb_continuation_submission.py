from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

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
from chem_compute_vasp.neb_continuation_submission import (
    VaspNebContinuationSubmissionError,
    VaspNebContinuationSubmissionIssuer,
    VaspNebContinuationSubmissionPreparation,
    VaspNebContinuationSubmissionPreparer,
)
from chem_compute_vasp.neb_execution_input_approval import VaspNebExecutionInputApprovalV1
from chem_compute_vasp.scientific_gates import VaspMethodProfileBinding
from chem_compute_vasp.submission_service import VaspResolvedSubmission
from tools.mcp import vasp_neb_submission_factory, vasp_submission_factory


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _gate(gate_id: str) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="fixture gate",
        evidence_refs=[f"evidence:{gate_id}"],
        blockers=[],
    )


def _write_source(source: Path) -> SubmissionInputManifest:
    files = {
        "INCAR": b"IMAGES = 1\n",
        "KPOINTS": b"Gamma\n",
        "POTCAR": b"POTCAR fixture bytes",
        "POTCAR.manifest.json": b'{"policy_ref":"fixture"}\n',
        "NEB_IMAGES.manifest.json": b'{"images":["00","01","02"]}\n',
        "00/POSCAR": b"initial\n",
        "01/POSCAR": b"internal\n",
        "02/POSCAR": b"final\n",
        "submit.sh": b"#!/bin/sh\nvasp_std\n",
    }
    for relative_path, content in files.items():
        path = source.joinpath(*relative_path.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    bindings = tuple(
        SubmissionHashBinding(label=label, sha256=sha256(content).hexdigest())
        for label, content in sorted(files.items())
    )
    return SubmissionInputManifest.issue(
        namespace="vasp-neb-continuation/fixture",
        files=bindings,
        structure_sha256=sha256(files["NEB_IMAGES.manifest.json"]).hexdigest(),
        script_sha256=sha256(files["submit.sh"]).hexdigest(),
    )


def _preparation(source: Path) -> VaspNebContinuationSubmissionPreparation:
    manifest = _write_source(source)
    now = datetime.now(UTC)
    source_ref = _ref("materialized-input.neb.fixture", "materialized_input_bundle")
    task_ref = _ref("task.neb.fixture", "calculation_task")
    input_evidence = VaspNebInputQualificationEvidence.issue(
        input_set_ref=source_ref,
        input_set_sha256=manifest.content_sha256,
        incar_sha256=dict((item.label, item.sha256) for item in manifest.files)["INCAR"],
        method_profile=VaspMethodProfileBinding(
            profile_id="vasp.neb.fixture",
            profile_version="1",
            profile_sha256="a" * 64,
        ),
        image_ids=("00", "01", "02"),
        neb_images=1,
        isif=2,
        ibrion=3,
        iopt=3,
        lclimb=True,
        spring=-5.0,
        potim=0.0,
        lwave=False,
        lcharg=False,
        input_consistency_gate=_gate("input"),
        parameter_reason_gate=_gate("parameter-reasons"),
    )
    review = VaspNebStructureReviewQualificationBinding.issue(
        receipt_ref=_ref("review.fixture", "structure_review_receipt"),
        receipt_sha256="b" * 64,
        outcome=StructureReviewOutcome.PASS,
        issued_at=now - timedelta(minutes=1),
        valid_until=now + timedelta(hours=1),
        path_evidence_ref=_ref("path.fixture", "vasp_neb_path_evidence"),
        path_evidence_sha256="c" * 64,
        image_ids=("00", "01", "02"),
        sequence_semantic_sha256="d" * 64,
    )
    approval = VaspNebExecutionInputApprovalV1.issue(
        task_ref=task_ref,
        expected_manifest=manifest,
        input_evidence=input_evidence,
        structure_review=review,
        image_manifest_sha256=manifest.structure_sha256,
        potcar_policy_ref=_ref("potcar.fixture", "potcar_policy"),
        potcar_sha256=dict((item.label, item.sha256) for item in manifest.files)["POTCAR"],
        potcar_size_bytes=(source / "POTCAR").stat().st_size,
        approved_at=now - timedelta(minutes=1),
        valid_until=now + timedelta(hours=1),
    )
    authorization = ComputeAuthorization(
        authorization_id="authorization.neb.fixture",
        operator="pytest",
        purpose="Fixture-only continuation authority issuance.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["runner.neb.fixture"],
        max_walltime_minutes=10,
        expires_at=now + timedelta(hours=1),
        allowed_commands=["sbatch submit.sh"],
        max_nodes=1,
        max_cpus=8,
        max_gpus=0,
        max_storage_gb=1.0,
        stop_conditions=["fixture only"],
        authorization_ticket_ref="ticket.neb.fixture",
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
        runner_profile_ref="runner.neb.fixture",
        ticket_runner_profile_ref="runner.neb.fixture",
        remote_namespace="campaign.neb.fixture/task.neb.fixture",
        fencing_token=1,
        highest_fencing_token=1,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=4,
        budget_cpus=8,
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
        execution_package=ExecutionPackage(
            execution_package_id="execution.neb.fixture",
            mission_ref=_ref("mission.neb.fixture", "mission"),
            task_graph_ref=_ref("graph.neb.fixture", "task_graph"),
            node_ref=task_ref,
            capability_ref=_ref("capability.vasp.submission", "capability"),
            engine_or_provider_ref=_ref("vasp.default", "engine_plugin"),
            authorization_ticket_ref=authorization.ref(),
            materialized_input_refs=[source_ref],
            runner_profile_ref="runner.neb.fixture",
            command_or_submission_descriptor="sbatch submit.sh",
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect_vasp_neb_outputs",
            failure_policy="fail_closed",
        ),
        input_bundle=MaterializedInputBundle(
            task_id="task.neb.fixture",
            workdir=source,
            file_manifest=[
                MaterializedInputFile(
                    relative_path=item.label,
                    role="vasp_neb_input",
                    description="Input bound by the signed continuation approval.",
                    write_mode="already_materialized",
                )
                for item in manifest.files
            ],
        ),
    )
    return VaspNebContinuationSubmissionPreparation(
        approval_ref=approval.ref(),
        resolved_submission=resolved,
    )


class _SignedStore:
    def __init__(
        self, preparation_ref: DomainRef, preparation: VaspNebContinuationSubmissionPreparation
    ) -> None:
        self.records = {
            _ref_key(preparation_ref): preparation,
            _ref_key(preparation.approval_ref): preparation.resolved_submission.neb_input_approval,
        }
        self.write_calls = 0
        self.binding: tuple[str, DomainRef, DomainRef] | None = None

    def resolve(self, ref: DomainRef, expected_type: str, expected_version: str):
        assert ref.ref_type == expected_type
        assert expected_version == "1.0.0"
        return SimpleNamespace(content=self.records[_ref_key(ref)])

    def write(self, *, content, object_type: str, **_: object) -> DomainRef:
        self.write_calls += 1
        ref = _ref(f"stored.{object_type}.{self.write_calls}", object_type)
        self.records[_ref_key(ref)] = content
        return ref

    def bind_vasp_submission(
        self,
        *,
        request_locator: str,
        request_ref: DomainRef,
        resolved_submission_ref: DomainRef,
    ) -> None:
        self.binding = (request_locator, request_ref, resolved_submission_ref)


def _ref_key(ref: DomainRef) -> tuple[str, str]:
    return ref.ref_type, ref.ref_id


def test_issuer_binds_only_a_signed_approved_continuation_tree(tmp_path: Path) -> None:
    source = tmp_path / "project" / "staged"
    preparation = _preparation(source)
    preparation_ref = _ref("preparation.fixture", "vasp_neb_continuation_submission_preparation")
    store = _SignedStore(preparation_ref, preparation)

    receipt = VaspNebContinuationSubmissionIssuer(store=store).issue(preparation_ref)

    assert receipt.submission_locator == str(source)
    assert receipt.submission_ref == preparation.resolved_submission.request_ref
    assert store.write_calls == 1
    assert store.binding == (
        str(source),
        preparation.resolved_submission.request_ref,
        receipt.resolved_submission_ref,
    )


def test_preparer_persists_only_a_verified_signed_continuation_preparation(
    tmp_path: Path,
) -> None:
    source = tmp_path / "project" / "staged"
    preparation = _preparation(source)
    approval_ref = preparation.approval_ref
    store = _SignedStore(
        _ref("unused.preparation.fixture", "vasp_neb_continuation_submission_preparation"),
        preparation,
    )

    receipt = VaspNebContinuationSubmissionPreparer(store=store).prepare(
        approval_ref=approval_ref,
        resolved_submission=preparation.resolved_submission,
    )

    assert receipt.preparation_ref.ref_type == "vasp_neb_continuation_submission_preparation"
    assert receipt.submission_locator == str(source)
    assert receipt.submission_ref == preparation.resolved_submission.request_ref
    assert store.write_calls == 1
    stored = store.records[_ref_key(receipt.preparation_ref)]
    assert stored.approval_ref == approval_ref
    assert stored.resolved_submission == preparation.resolved_submission


def test_factory_prepares_then_issues_from_root_bound_formal_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "project" / "staged"
    preparation = _preparation(source)
    project_root = source.parent
    authority_database = (
        project_root / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
    )
    authority_database.parent.mkdir(parents=True)
    authority_database.write_bytes(b"fixture authority database")
    store = _SignedStore(
        _ref("unused.preparation.fixture", "vasp_neb_continuation_submission_preparation"),
        preparation,
    )
    settings = SimpleNamespace(
        source_commit="a" * 40,
        transport_profile=SimpleNamespace(
            profile_id="runner.neb.fixture",
            ssh_target="fixture-cluster",
            remote_root="/srv/chem-compute",
        ),
        production_isolation_verifier_ref=_ref(
            "isolation-verifier.fixture", "production_isolation_verifier"
        ),
        production_isolation_authority_ref=_ref(
            "isolation-authority.fixture", "staging_isolation_authority"
        ),
        production_isolation_trust_profile=SimpleNamespace(
            enforcement_profile_ref=_ref(
                "isolation-enforcement.fixture",
                "production_isolation_enforcement_profile",
            ),
            key_id="ed25519." + "e" * 64,
        ),
    )
    ticket_root = tmp_path / "approved" / "project" / "workfiles"
    ticket_root.mkdir(parents=True)
    approved_root = ticket_root.parents[1]
    policy_digest = sha256(os.path.normcase(str(approved_root)).encode("utf-8")).hexdigest()[:16]
    ticket = {
        "schema_version": "chem_compute.real_compute_authorization.v1",
        "status": "authorized",
        "authorization_id": "auth.neb.fixture",
        "approval_decision_ref": "approval.neb.fixture",
        "operator": "pytest",
        "purpose": "Prepare one signed NEB continuation fixture.",
        "source_commit": settings.source_commit,
        "input_manifest_sha256": preparation.resolved_submission.expected_local_manifest.content_sha256,
        "target": settings.transport_profile.ssh_target,
        "runner_profile": settings.transport_profile.profile_id,
        "project_root": str(project_root),
        "remote_workdir": "/srv/chem-compute/campaign/neb-fixture",
        "max_nodes": 1,
        "max_cpus": 8,
        "resource_budget": "max_nodes=1 max_cpus=8 max_remote_storage=1048576",
        "walltime_budget": "max_walltime=00:10:00",
        "allowed_actions": ["run.stage", "run.submit"],
        "allowed_commands": ["sbatch submit.sh"],
        "stop_condition": "Stop on any authority mismatch.",
        "ticket_root": str(ticket_root),
        "ticket_root_policy_id": "authorization-ticket-root.v1:" + policy_digest,
        "created_at": "2026-08-01T00:00:00Z",
        "expires_at": "2099-01-01T00:00:00Z",
    }
    ticket_path = ticket_root / "auth.neb.fixture.yaml"
    ticket_path.write_text(json.dumps(ticket), encoding="utf-8")

    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(approved_root))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(approved_root))
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))
    monkeypatch.setattr(
        vasp_neb_submission_factory,
        "_load_structure_review_runtime",
        lambda: (SimpleNamespace(), SimpleNamespace()),
    )
    monkeypatch.setattr(
        vasp_neb_submission_factory,
        "load_signed_runtime_config",
        lambda *_args: SimpleNamespace(settings=settings),
    )
    monkeypatch.setattr(
        vasp_neb_submission_factory,
        "_validate_installed_runtime",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        vasp_neb_submission_factory.structure_review_factory,
        "build_structure_review_store",
        lambda *_args, **_kwargs: store,
    )

    prepared = vasp_submission_factory.prepare_vasp_neb_continuation_submission(
        submission_locator=str(source),
        approval_ref=preparation.approval_ref,
        authorization_ticket_path=str(ticket_path),
        ticket_root=str(ticket_root),
    )
    issued = vasp_submission_factory.issue_vasp_neb_continuation_submission(
        submission_locator=str(source),
        preparation_ref=prepared.preparation_ref,
    )

    assert prepared.submission_ref == preparation.resolved_submission.request_ref
    assert issued.submission_locator == str(source)
    assert issued.submission_ref == preparation.resolved_submission.request_ref


def test_issuer_blocks_staged_hash_drift_before_writing_or_binding(tmp_path: Path) -> None:
    source = tmp_path / "project" / "staged"
    preparation = _preparation(source)
    preparation_ref = _ref("preparation.fixture", "vasp_neb_continuation_submission_preparation")
    store = _SignedStore(preparation_ref, preparation)
    (source / "INCAR").write_text("IMAGES = 99\n", encoding="utf-8")

    with pytest.raises(
        VaspNebContinuationSubmissionError, match="continuation_submission_hash_mismatch:INCAR"
    ):
        VaspNebContinuationSubmissionIssuer(store=store).issue(preparation_ref)

    assert store.write_calls == 0
    assert store.binding is None
