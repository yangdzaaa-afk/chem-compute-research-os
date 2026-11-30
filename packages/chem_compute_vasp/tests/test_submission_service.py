from __future__ import annotations

import base64
import importlib
import inspect
import json
import sys
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from tempfile import gettempdir

import pytest
from chem_compute_core.contracts import (
    ArtifactRole,
    ComputeAuthorization,
    ExecutionPackage,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    RunHandle,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
    Severity,
)
from chem_compute_core.structure_review import StructureReviewOutcome
from chem_compute_vasp.final_input_approval import (
    validate_vasp_submission_approval_v2,
)
from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebInputQualificationEvidence,
    VaspNebStructureReviewQualificationBinding,
)
from chem_compute_vasp.neb_execution_input_approval import (
    VaspNebExecutionInputApprovalV1,
)
from chem_compute_vasp.scientific_gates import VaspMethodProfileBinding
from chem_compute_vasp.submission_service import (
    VaspResolvedSubmission,
    VaspStagingResult,
    VaspSubmissionLocatorRequest,
    VaspSubmissionService,
    VaspSubmissionStatus,
)
from pydantic import ValidationError

import chem_compute_core as core

NOW = datetime(2026, 7, 25, 10, 0, tzinfo=UTC)
FIXTURE_ROOT = Path(__file__).resolve().parents[3] / "fixtures" / "core"


def _approved_vasp_base(
    replay: core.StructureReviewReplayDocument,
) -> core.FinalInputApprovalDecision:
    payload = json.loads(
        (FIXTURE_ROOT / "final_input_approval_complete_request.json").read_text(encoding="utf-8")
    )
    resolved = replay.resolved_request
    payload["request_id"] = "final-input-approval-request.vasp.service.fixture"
    payload["engine_family"] = "vasp"
    payload["input_candidate_ref"] = resolved.input_candidate_ref.model_dump(mode="json")
    payload["input_candidate_sha256"] = resolved.input_candidate_sha256
    payload["method_profile_ref"] = {
        "ref_id": "vasp.fixture.relax.v1@1.0.0",
        "ref_type": "method_profile",
    }
    payload["method_profile_engine_family"] = "vasp"
    method_gate = next(
        gate
        for gate in payload["structure_gates"]
        if gate["gate_id"] == "core.structure.method_profile.v1"
    )
    method_gate["evidence_refs"] = [
        "method_profile:vasp.fixture.relax.v1@1.0.0",
        "method_profile_engine_family:vasp",
        f"method_profile_sha256:{payload['method_profile_sha256']}",
    ]
    return core.evaluate_final_input_approval(
        core.FinalInputApprovalRequest.model_validate(payload)
    )


@lru_cache(maxsize=2)
def _approval_v2(*, full_bindings: bool = True) -> core.FinalInputApprovalV2:
    replay = core.StructureReviewReplayDocument.model_validate_json(
        (FIXTURE_ROOT / "structure_review" / "complete_pass.json").read_text(encoding="utf-8")
    )
    receipt = core.reduce_structure_review(replay.reduction_request())

    class Resolver:
        def resolve(self, ref, expected_type, expected_version):
            assert ref == replay.consumer_current_evidence.object_ref
            assert expected_type == "structure_review_current_evidence"
            assert expected_version == "1.0.0"
            return replay.consumer_current_evidence

    class CandidateResolver:
        def resolve(self, ref, expected_sha256):
            assert ref == replay.resolved_request.input_candidate_ref
            assert expected_sha256 == replay.resolved_request.input_candidate_sha256
            poscar = replay.resolved_request.raw_source_bindings[0]
            if not full_bindings:
                return (poscar,)
            return (
                core.ArtifactDigestBinding(
                    role="parameter_input",
                    logical_path="INCAR",
                    media_type="text/plain",
                    byte_size=1,
                    sha256="a" * 64,
                ),
                core.ArtifactDigestBinding(
                    role="kpoint_input",
                    logical_path="KPOINTS",
                    media_type="text/plain",
                    byte_size=1,
                    sha256="b" * 64,
                ),
                poscar,
                core.ArtifactDigestBinding(
                    role="pseudopotential_manifest",
                    logical_path="POTCAR.manifest.json",
                    media_type="application/json",
                    byte_size=1,
                    sha256="c" * 64,
                ),
            )

    return core.evaluate_final_input_approval_v2(
        core.FinalInputApprovalV2Request(
            request_id="final-input-approval-v2.service.fixture",
            base_approval=_approved_vasp_base(replay),
            structure_review_receipt=receipt,
            structure_review_consumption_request=replay.consumption_request,
        ),
        structure_review_resolver=Resolver(),
        input_candidate_resolver=CandidateResolver(),
    )


def test_vasp_submission_approval_rejects_partial_candidate_bindings() -> None:
    gate = validate_vasp_submission_approval_v2(
        _manifest("local/partial-approval.fixture"),
        _approval_v2(full_bindings=False),
    )

    assert gate.status is GateStatus.FAIL
    assert "vasp_final_input_approval_v2_input_set_mismatch" in gate.blockers


@pytest.mark.parametrize("logical_path", ["INCAR", "KPOINTS", "POTCAR.manifest.json"])
def test_vasp_submission_approval_rejects_nonstructure_input_drift(
    logical_path: str,
) -> None:
    original = _manifest(f"local/{logical_path.lower()}.fixture")
    changed = core.SubmissionInputManifest.issue(
        namespace=original.namespace,
        files=tuple(
            item.model_copy(update={"sha256": "e" * 64}) if item.label == logical_path else item
            for item in original.files
        ),
        structure_sha256=original.structure_sha256,
        script_sha256=original.script_sha256,
        restart_sha256=original.restart_sha256,
    )

    gate = validate_vasp_submission_approval_v2(changed, _approval_v2())

    assert gate.status is GateStatus.FAIL
    assert "vasp_final_input_approval_v2_manifest_mismatch" in gate.blockers


def _manifest(namespace: str) -> core.SubmissionInputManifest:
    # The approval is an explicit test port and may change within a process.
    # Caching only by namespace retains hashes from a restored monkeypatch.
    poscar_sha = next(
        item.sha256
        for item in _approval_v2().expected_input_bindings
        if item.logical_path == "POSCAR"
    )
    return core.SubmissionInputManifest.issue(
        namespace=namespace,
        files=(
            core.SubmissionHashBinding(label="INCAR", sha256="a" * 64),
            core.SubmissionHashBinding(label="KPOINTS", sha256="b" * 64),
            core.SubmissionHashBinding(label="POSCAR", sha256=poscar_sha),
            core.SubmissionHashBinding(
                label="POTCAR.manifest.json",
                sha256="c" * 64,
            ),
            core.SubmissionHashBinding(label="submit.sh", sha256="d" * 64),
        ),
        structure_sha256=poscar_sha,
        script_sha256="d" * 64,
    )


def test_fixture_manifest_follows_approval_and_restores_original_hash(monkeypatch):
    namespace = "local/restored-approval.fixture"
    original = _manifest(namespace)
    approval = _approval_v2()
    changed = approval.model_copy(
        update={
            "expected_input_bindings": tuple(
                item.model_copy(update={"sha256": "e" * 64})
                if item.logical_path == "POSCAR"
                else item
                for item in approval.expected_input_bindings
            )
        }
    )
    with monkeypatch.context() as temporary:
        temporary.setattr(sys.modules[__name__], "_approval_v2", lambda: changed)
        assert _manifest(namespace).structure_sha256 == "e" * 64
    assert _manifest(namespace) == original


def _readback(
    manifest: core.SubmissionInputManifest,
    *,
    read_at: datetime,
    production_isolation_verified: bool = True,
) -> core.TrustedSubmissionReadback:
    return core.TrustedSubmissionReadback.issue(
        manifest=manifest,
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        service_identity="vasp-submission-service",
        caller_identity="mcp-caller",
        scheduler_identity="slurm-runner",
        isolation_authority_ref=core.DomainRef(
            ref_id="staging-isolation.fixture",
            ref_type="staging_isolation_authority",
        ),
        read_at=read_at,
        content_addressed=True,
        immutable=True,
        path_safety_verified=True,
        overwrite_allowed=False,
        production_isolation_verified=production_isolation_verified,
    )


def _isolation_requirement() -> core.ProductionIsolationRequirementV1:
    return core.ProductionIsolationRequirementV1(
        verifier_ref=core.DomainRef(
            ref_id="production-isolation-verifier.fixture",
            ref_type="production_isolation_verifier",
        ),
        authority_ref=core.DomainRef(
            ref_id="staging-isolation.fixture",
            ref_type="staging_isolation_authority",
        ),
        enforcement_profile_ref=core.DomainRef(
            ref_id="object-lock-compliance.fixture",
            ref_type="production_isolation_enforcement_profile",
        ),
        service_identity="vasp-submission-service",
        caller_identity="mcp-caller",
        scheduler_identity="slurm-runner",
    )


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization.fixture",
        operator="assistant.fixture",
        purpose="Exercise the VASP submission service with typed fakes only.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["runner.vasp.fixture"],
        max_walltime_minutes=10,
        expires_at=NOW + timedelta(hours=1),
        allowed_commands=["sbatch submit.sh"],
        max_nodes=1,
        max_cpus=8,
        max_gpus=0,
        max_storage_gb=1.0,
        stop_conditions=["pytest fake runner only"],
        authorization_ticket_ref="authorization.fixture",
        approval_decision_ref="approval.fixture",
        side_effect_level="P4",
        allowed_actions=["run.submit"],
        target_environment="cluster",
    )


def _resolved(source: Path) -> VaspResolvedSubmission:
    source_ref = core.DomainRef(
        ref_id="materialized-input.fixture",
        ref_type="materialized_input_bundle",
    )
    authorization = _authorization()
    return VaspResolvedSubmission(
        request_locator=str(source),
        request_ref=source_ref,
        source_locator=source,
        source_ref=source_ref,
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
        purpose="Submit one fixture through the V3 control chain.",
        final_input_approval=_approval_v2(),
        expected_local_manifest=_manifest("local/materialized.fixture"),
        authorization=authorization,
        runner_profile_ref="runner.vasp.fixture",
        ticket_runner_profile_ref="runner.vasp.fixture",
        remote_namespace="campaign.fixture/task.vasp.fixture",
        fencing_token=7,
        highest_fencing_token=7,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=4,
        budget_cpus=8,
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
        production_isolation_requirement=_isolation_requirement(),
        execution_package=ExecutionPackage(
            execution_package_id="execution-package.vasp.fixture",
            mission_ref=core.DomainRef(ref_id="mission.fixture", ref_type="mission"),
            task_graph_ref=core.DomainRef(
                ref_id="task-graph.fixture",
                ref_type="task_graph",
            ),
            node_ref=core.DomainRef(
                ref_id="task.vasp.fixture",
                ref_type="task_node",
            ),
            capability_ref=core.DomainRef(
                ref_id="capability.vasp.submission_control_v3",
                ref_type="capability",
            ),
            engine_or_provider_ref=core.DomainRef(
                ref_id="vasp.default",
                ref_type="engine_plugin",
            ),
            authorization_ticket_ref=authorization.ref(),
            materialized_input_refs=[source_ref],
            runner_profile_ref="runner.vasp.fixture",
            command_or_submission_descriptor="sbatch submit.sh",
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect_vasp_required_outputs",
            failure_policy="route_vasp_failures_to_recovery_policy",
        ),
        input_bundle=MaterializedInputBundle(
            task_id="task.vasp.fixture",
            workdir=source,
            file_manifest=[
                MaterializedInputFile(
                    relative_path=binding.label,
                    role="vasp_input",
                    description="Fixture input bound by SubmissionInputManifest.",
                    write_mode="already_materialized",
                    would_write=False,
                )
                for binding in _manifest("local/materialized.fixture").files
            ],
        ),
    )


def _neb_manifest(namespace: str) -> core.SubmissionInputManifest:
    bindings = (
        core.SubmissionHashBinding(label="INCAR", sha256="1" * 64),
        core.SubmissionHashBinding(label="KPOINTS", sha256="2" * 64),
        core.SubmissionHashBinding(label="POTCAR", sha256="3" * 64),
        core.SubmissionHashBinding(label="POTCAR.manifest.json", sha256="4" * 64),
        core.SubmissionHashBinding(
            label="NEB_IMAGES.manifest.json",
            sha256="5" * 64,
        ),
        core.SubmissionHashBinding(label="00/POSCAR", sha256="6" * 64),
        core.SubmissionHashBinding(label="01/POSCAR", sha256="7" * 64),
        core.SubmissionHashBinding(label="02/POSCAR", sha256="8" * 64),
        core.SubmissionHashBinding(label="submit.sh", sha256="9" * 64),
    )
    return core.SubmissionInputManifest.issue(
        namespace=namespace,
        files=bindings,
        structure_sha256="5" * 64,
        script_sha256="9" * 64,
    )


def _neb_approval(manifest: core.SubmissionInputManifest) -> VaspNebExecutionInputApprovalV1:
    method_profile = VaspMethodProfileBinding(
        profile_id="vasp.test.neb",
        profile_version="1",
        profile_sha256="a" * 64,
    )

    def passing_gate(gate_id: str) -> GateResult:
        return GateResult(
            gate_id=gate_id,
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="fixture gate",
            evidence_refs=[f"evidence:{gate_id}"],
        )

    input_evidence = VaspNebInputQualificationEvidence.issue(
        input_set_ref=core.DomainRef(
            ref_id="materialized-input.fixture",
            ref_type="materialized_input_bundle",
        ),
        input_set_sha256=manifest.content_sha256,
        incar_sha256="1" * 64,
        method_profile=method_profile,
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
        input_consistency_gate=passing_gate("vasp.neb.input"),
        parameter_reason_gate=passing_gate("vasp.neb.parameter-reasons"),
    )
    review = VaspNebStructureReviewQualificationBinding.issue(
        receipt_ref=core.DomainRef(
            ref_id="structure-review.neb.fixture",
            ref_type="structure_review_receipt",
        ),
        receipt_sha256="b" * 64,
        outcome=StructureReviewOutcome.PASS,
        issued_at=NOW - timedelta(minutes=5),
        valid_until=NOW + timedelta(hours=1),
        path_evidence_ref=core.DomainRef(
            ref_id="neb-path.fixture",
            ref_type="vasp_neb_path_evidence",
        ),
        path_evidence_sha256="c" * 64,
        image_ids=("00", "01", "02"),
        sequence_semantic_sha256="d" * 64,
    )
    return VaspNebExecutionInputApprovalV1.issue(
        task_ref=core.DomainRef(
            ref_id="task.vasp.fixture",
            ref_type="calculation_task",
        ),
        expected_manifest=manifest,
        input_evidence=input_evidence,
        structure_review=review,
        image_manifest_sha256="5" * 64,
        potcar_policy_ref=core.DomainRef(
            ref_id="potcar-policy.fixture",
            ref_type="potcar_policy",
        ),
        potcar_sha256="3" * 64,
        potcar_size_bytes=1024,
        approved_at=NOW - timedelta(minutes=1),
        valid_until=NOW + timedelta(minutes=30),
    )


def _resolved_neb(source: Path) -> VaspResolvedSubmission:
    source_ref = core.DomainRef(
        ref_id="materialized-input.fixture",
        ref_type="materialized_input_bundle",
    )
    authorization = _authorization()
    manifest = _neb_manifest("local/neb-materialized.fixture")
    approval = _neb_approval(manifest)
    return VaspResolvedSubmission(
        request_locator=str(source),
        request_ref=source_ref,
        source_locator=source,
        source_ref=source_ref,
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
        purpose="Submit one complete NEB fixture through the V3 control chain.",
        task_family="neb",
        neb_input_approval=approval,
        expected_local_manifest=manifest,
        authorization=authorization,
        runner_profile_ref="runner.vasp.fixture",
        ticket_runner_profile_ref="runner.vasp.fixture",
        remote_namespace="campaign.fixture/task.vasp.fixture",
        fencing_token=7,
        highest_fencing_token=7,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=4,
        budget_cpus=8,
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
        production_isolation_requirement=_isolation_requirement(),
        execution_package=ExecutionPackage(
            execution_package_id="execution-package.vasp.neb.fixture",
            mission_ref=core.DomainRef(ref_id="mission.fixture", ref_type="mission"),
            task_graph_ref=core.DomainRef(
                ref_id="task-graph.fixture",
                ref_type="task_graph",
            ),
            node_ref=approval.task_ref,
            capability_ref=core.DomainRef(
                ref_id="capability.vasp.submission_control_v3",
                ref_type="capability",
            ),
            engine_or_provider_ref=core.DomainRef(
                ref_id="vasp.default",
                ref_type="engine_plugin",
            ),
            authorization_ticket_ref=authorization.ref(),
            materialized_input_refs=[source_ref],
            runner_profile_ref="runner.vasp.fixture",
            command_or_submission_descriptor="sbatch submit.sh",
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect_vasp_neb_required_outputs",
            failure_policy="route_vasp_neb_failures_to_recovery_policy",
        ),
        input_bundle=MaterializedInputBundle(
            task_id="task.vasp.fixture",
            workdir=source,
            file_manifest=[
                MaterializedInputFile(
                    relative_path=binding.label,
                    role="vasp_neb_input",
                    description="Fixture NEB input bound by SubmissionInputManifest.",
                    write_mode="already_materialized",
                    would_write=False,
                )
                for binding in manifest.files
            ],
        ),
    )


class _Resolver:
    def __init__(self, resolved: VaspResolvedSubmission) -> None:
        self.resolved = resolved

    def resolve(
        self,
        request: VaspSubmissionLocatorRequest,
    ) -> VaspResolvedSubmission:
        assert request.submission_locator == self.resolved.request_locator
        assert request.submission_ref == self.resolved.request_ref
        return self.resolved


class _Staging:
    def __init__(
        self,
        order: list[str],
        *,
        tamper_staged: bool = False,
        production_isolation_verified: bool = True,
        include_attestation: bool = True,
        include_remote_binding: bool = True,
        source_manifest: core.SubmissionInputManifest | None = None,
        staged_manifest: core.SubmissionInputManifest | None = None,
    ) -> None:
        self.order = order
        self.tamper_staged = tamper_staged
        self.production_isolation_verified = production_isolation_verified
        self.include_attestation = include_attestation
        self.include_remote_binding = include_remote_binding
        self.source_manifest = source_manifest or _manifest("local/materialized.fixture")
        self.expected_staged_manifest = staged_manifest or _manifest("sealed/vasp.fixture")
        self.staged_locator = Path(gettempdir()).resolve() / "sealed" / "vasp.fixture"
        self.staged_ref = core.DomainRef(
            ref_id="immutable-vasp-staging.fixture",
            ref_type="immutable_vasp_staging",
        )

    def read_local(self, *, source_locator: Path, source_ref: core.DomainRef):
        self.order.append("local_readback")
        return _readback(
            self.source_manifest,
            read_at=NOW,
            production_isolation_verified=self.production_isolation_verified,
        )

    def stage(self, *, source_locator: Path, source_ref: core.DomainRef):
        self.order.append("stage")
        return VaspStagingResult(
            staged_locator=self.staged_locator,
            staged_ref=self.staged_ref,
            manifest=self.expected_staged_manifest,
            production_isolation_attestation=(
                self._attestation() if self.include_attestation else None
            ),
            remote_execution_binding=(
                self._remote_execution_binding()
                if self.include_attestation and self.include_remote_binding
                else None
            ),
        )

    def readback(self, *, staged_locator: Path):
        self.order.append("staged_readback")
        manifest = self.expected_staged_manifest
        if self.tamper_staged:
            manifest = core.SubmissionInputManifest.issue(
                namespace=manifest.namespace,
                files=tuple(
                    item.model_copy(update={"sha256": "e" * 64}) if item.label == "INCAR" else item
                    for item in manifest.files
                ),
                structure_sha256=manifest.structure_sha256,
                script_sha256=manifest.script_sha256,
            )
        return _readback(
            manifest,
            read_at=NOW + timedelta(seconds=1),
            production_isolation_verified=self.production_isolation_verified,
        )

    def _attestation(self) -> core.ProductionIsolationAttestationV1:
        readback = _readback(
            self.expected_staged_manifest,
            read_at=NOW + timedelta(seconds=1),
            production_isolation_verified=self.production_isolation_verified,
        )
        claims = core.ProductionIsolationAttestationClaimsV1(
            binding=core.ProductionIsolationBindingV1(
                campaign_id="campaign.fixture",
                task_key="task.vasp.fixture",
                manifest_sha256=self.expected_staged_manifest.content_sha256,
                namespace=self.expected_staged_manifest.namespace,
                staged_ref=self.staged_ref,
                staged_readback_receipt_id=readback.receipt_id,
                authorization_ref="authorization.fixture",
                runner_profile_ref="runner.vasp.fixture",
                requirement=_isolation_requirement(),
            ),
            authority_key_id="ed25519." + "b" * 64,
            issued_at=NOW,
            expires_at=NOW + timedelta(minutes=5),
        )
        return core.ProductionIsolationAttestationV1.issue(
            claims=claims,
            signature_b64=base64.b64encode(b"s" * 64).decode("ascii"),
        )

    def _remote_execution_binding(self) -> core.RemoteExecutionBindingV1:
        staged_readback = _readback(
            self.expected_staged_manifest,
            read_at=NOW + timedelta(seconds=1),
            production_isolation_verified=self.production_isolation_verified,
        )
        return core.RemoteExecutionBindingV1.issue(
            runner_profile_ref="runner.vasp.fixture",
            transport_target="cluster.fixture",
            namespace=self.expected_staged_manifest.namespace,
            remote_workdir="/remote/vasp/" + self.expected_staged_manifest.namespace,
            staged_ref=self.staged_ref,
            staged_manifest_sha256=self.expected_staged_manifest.content_sha256,
            staged_readback_receipt_id=staged_readback.receipt_id,
            authorization_ref="authorization.fixture",
            service_identity="vasp-submission-service",
            scheduler_identity="slurm-runner",
            job_start_verifier_ref=core.DomainRef(
                ref_id="job-start-verifier.fixture",
                ref_type="job_start_manifest_verifier",
            ),
        )


class _Runner:
    profile_id = "runner.vasp.fixture"

    def __init__(self, order: list[str], *, outcome: str = "submitted") -> None:
        self.order = order
        self.outcome = outcome
        self.calls: list[RunnerSubmitRequest] = []

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        self.order.append("runner_submit")
        self.calls.append(request)
        if self.outcome == "interrupt":
            raise KeyboardInterrupt("simulated process interruption after durable intent")
        if self.outcome == "raise":
            raise TimeoutError("scheduler response timed out")
        if self.outcome == "missing_handle":
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=RunnerQueueStatus(
                    run_id="run-193-unknown",
                    state=RunnerQueueState.OBSERVED,
                ),
            )
        if self.outcome == "misbound_handle":
            handle = RunHandle(
                run_id="run-193-misbound",
                task_id=request.input_bundle.task_id,
                runner_profile_id=self.profile_id,
                external_id="job-193-misbound",
                remote_execution_binding=None,
            )
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=RunnerQueueStatus(
                    run_id=handle.run_id,
                    state=RunnerQueueState.SUBMITTED,
                ),
                run_handle=handle,
            )
        if self.outcome == "malformed_with_handle":
            handle = RunHandle(
                run_id="run-193-malformed",
                task_id=request.input_bundle.task_id,
                runner_profile_id=self.profile_id,
                external_id="job-193-malformed",
                remote_execution_binding=request.remote_execution_binding,
            )

            class MalformedRunnerResult:
                run_handle = handle

                def model_dump(self, mode="python"):
                    return {
                        "request_id": request.request_id,
                        "queue_status": {
                            "run_id": "different-run-id",
                            "state": RunnerQueueState.SUBMITTED,
                        },
                        "run_handle": handle.model_dump(mode=mode),
                    }

            return MalformedRunnerResult()
        handle = RunHandle(
            run_id="run-193-fixture",
            task_id=request.input_bundle.task_id,
            runner_profile_id=self.profile_id,
            external_id="job-193-fixture",
            remote_execution_binding=request.remote_execution_binding,
        )
        return RunnerSubmitResult(
            request_id=request.request_id,
            queue_status=RunnerQueueStatus(
                run_id=handle.run_id,
                state=RunnerQueueState.SUBMITTED,
            ),
            run_handle=handle,
        )


class _IsolationVerifier:
    def __init__(self, order: list[str], *, outcome: str = "verified") -> None:
        self.order = order
        self.outcome = outcome
        self.calls: list[core.ProductionIsolationVerificationRequestV1] = []

    def verify(
        self,
        request: core.ProductionIsolationVerificationRequestV1,
    ) -> core.ProductionIsolationVerificationV1:
        self.order.append("verify_isolation")
        self.calls.append(request)
        if self.outcome == "raise":
            raise TimeoutError("production-isolation verifier unavailable")
        if self.outcome == "malformed":
            return object()
        checked_request = request
        if self.outcome == "misbound":
            checked_request = request.model_copy(
                update={
                    "expected_binding": request.expected_binding.model_copy(
                        update={"authorization_ref": "authorization.other"}
                    )
                }
            )
        status = (
            core.ProductionIsolationVerificationStatus.REJECTED
            if self.outcome == "rejected"
            else core.ProductionIsolationVerificationStatus.VERIFIED
        )
        blockers = (
            (core.ProductionIsolationVerificationBlockerCode.SIGNATURE_INVALID,)
            if status is core.ProductionIsolationVerificationStatus.REJECTED
            else ()
        )
        return core.ProductionIsolationVerificationV1.issue(
            request=checked_request,
            verifier_ref=_isolation_requirement().verifier_ref,
            status=status,
            blockers=blockers,
        )


class _EvidenceWriter:
    def __init__(
        self,
        order: list[str],
        *,
        fail: bool = False,
        evidence_ref: str = "evidence://submission/run-193-fixture",
    ) -> None:
        self.order = order
        self.fail = fail
        self.evidence_ref = evidence_ref
        self.calls = 0

    def record(self, evidence) -> str:
        self.order.append("evidence_record")
        self.calls += 1
        if self.fail:
            raise RuntimeError("provenance store unavailable")
        return self.evidence_ref


class _MemoryStateStore:
    def __init__(self) -> None:
        self.records: dict[tuple[str, str], core.DurableStateRecord] = {}

    @staticmethod
    def _key(key: core.DurableStateKey) -> tuple[str, str]:
        return key.scope, key.entity_id

    def read(self, key: core.DurableStateKey) -> core.DurableStateRecord | None:
        return self.records.get(self._key(key))

    def compare_and_set(
        self,
        request: core.DurableStateWriteRequest,
    ) -> core.DurableStateWriteReceipt:
        key = self._key(request.key)
        current = self.records.get(key)
        requested_hash = core.durable_state_payload_sha256(request.payload)
        if (
            current is not None
            and current.schema_ref == request.schema_ref
            and current.payload_sha256 == requested_hash
        ):
            return core.DurableStateWriteReceipt(
                status=core.DurableStateWriteStatus.IDEMPOTENT_REPLAY,
                current_revision=current.revision,
                record=current,
            )
        current_revision = 0 if current is None else current.revision
        if current_revision != request.expected_revision:
            return core.DurableStateWriteReceipt(
                status=core.DurableStateWriteStatus.CONFLICT,
                current_revision=current_revision,
                record=current,
                blockers=("revision_conflict",),
            )
        record = core.DurableStateRecord.issue(
            key=request.key,
            schema_ref=request.schema_ref,
            revision=current_revision + 1,
            payload=request.payload,
            recorded_at=request.recorded_at,
        )
        self.records[key] = record
        return core.DurableStateWriteReceipt(
            status=(
                core.DurableStateWriteStatus.CREATED
                if current is None
                else core.DurableStateWriteStatus.UPDATED
            ),
            current_revision=record.revision,
            record=record,
        )


class _JobStartVerifier:
    def __init__(self, *, outcome: str = "verified") -> None:
        self.verifier_ref = core.DomainRef(
            ref_id="job-start-verifier.fixture",
            ref_type="job_start_manifest_verifier",
        )
        self.outcome = outcome
        self.calls: list[core.JobStartManifestVerificationRequestV1] = []

    def verify(self, request):
        self.calls.append(request)
        rejected = self.outcome == "rejected"
        issued_request = request
        if self.outcome == "misbound_request":
            issued_request = request.model_copy(
                update={"request_id": f"{request.request_id}.other"}
            )
        return core.JobStartManifestVerificationV1.issue(
            request=issued_request,
            verifier_ref=self.verifier_ref,
            observed_manifest_sha256=(
                "f" * 64 if rejected else request.expected_binding.staged_manifest_sha256
            ),
            observed_at=NOW + timedelta(seconds=3),
            status=(
                core.JobStartManifestVerificationStatus.REJECTED
                if rejected
                else core.JobStartManifestVerificationStatus.VERIFIED
            ),
            blockers=(
                (core.JobStartManifestVerificationBlockerCode.MANIFEST_DRIFT,) if rejected else ()
            ),
        )


def _request(source: Path) -> VaspSubmissionLocatorRequest:
    return VaspSubmissionLocatorRequest(
        request_id="vasp-submission.fixture",
        submission_locator=str(source),
        submission_ref=core.DomainRef(
            ref_id="materialized-input.fixture",
            ref_type="materialized_input_bundle",
        ),
    )


def _service(
    source: Path,
    *,
    staging: _Staging,
    runner: _Runner,
    evidence_writer: _EvidenceWriter,
    production_isolation_verifier: core.ProductionIsolationVerifierPort | None | object = ...,
    state_store: core.DurableStateStorePort | None = None,
    job_start_verifier: core.JobStartManifestVerifierPort | None = None,
    resolved: VaspResolvedSubmission | None = None,
) -> VaspSubmissionService:
    verifier = production_isolation_verifier
    if verifier is ...:
        verifier = _IsolationVerifier(staging.order)
    return VaspSubmissionService(
        resolver=_Resolver(resolved or _resolved(source)),
        staging=staging,
        runner=runner,
        evidence_writer=evidence_writer,
        production_isolation_verifier=verifier,
        state_store=state_store or _MemoryStateStore(),
        job_start_verifier=job_start_verifier or _JobStartVerifier(),
        clock=lambda: NOW + timedelta(seconds=2),
    )


def test_submission_service_accepts_complete_neb_approval_without_single_poscar(
    tmp_path: Path,
) -> None:
    source = tmp_path / "neb-source"
    source.mkdir()
    order: list[str] = []
    staging = _Staging(
        order,
        source_manifest=_neb_manifest("local/neb-materialized.fixture"),
        staged_manifest=_neb_manifest("sealed/neb.fixture"),
    )
    runner = _Runner(order)
    service = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=_EvidenceWriter(order),
        production_isolation_verifier=_IsolationVerifier(order),
        state_store=_MemoryStateStore(),
        job_start_verifier=_JobStartVerifier(),
        resolved=_resolved_neb(source),
    )

    result = service.submit(_request(source))

    assert result.status is VaspSubmissionStatus.EVIDENCE_RECORDED
    assert result.gate is not None
    assert result.gate.request.final_input_approval is None
    assert result.gate.request.submission_approval is not None
    assert result.gate.request.submission_approval.approval_ref == (
        _resolved_neb(source).neb_input_approval.ref()
    )
    assert len(runner.calls) == 1
    assert {item.relative_path for item in runner.calls[0].input_bundle.file_manifest} == {
        item.label for item in staging.expected_staged_manifest.files
    }


def test_submission_service_owns_stage_gate_runner_and_evidence_order(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.EVIDENCE_RECORDED
    assert result.gate is not None
    assert result.gate.status is core.SubmissionGateStatus.ADMITTED
    assert result.saga.state is core.SubmissionSagaV3State.EVIDENCE_RECORDED
    assert result.scheduler_job_id == "job-193-fixture"
    assert result.submission_performed is True
    assert result.resubmission_permitted is False
    assert result.can_promote_to_success is False
    assert result.can_release_claim is False
    assert order == [
        "local_readback",
        "stage",
        "staged_readback",
        "verify_isolation",
        "runner_submit",
        "evidence_record",
    ]
    assert len(runner.calls) == 1
    assert runner.calls[0].input_bundle.workdir == staging.staged_locator
    assert runner.calls[0].execution_package.materialized_input_refs == [
        core.DomainRef(
            ref_id="immutable-vasp-staging.fixture",
            ref_type="immutable_vasp_staging",
        )
    ]
    assert runner.calls[0].remote_execution_binding == staging._remote_execution_binding()


def test_submission_service_replays_terminal_result_after_service_reconstruction(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order)
    state_store = _MemoryStateStore()

    first = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        state_store=state_store,
    ).submit(_request(source))
    second = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        state_store=state_store,
    ).submit(_request(source))

    assert first.status is VaspSubmissionStatus.EVIDENCE_RECORDED
    assert second == first
    assert len(runner.calls) == 1
    assert writer.calls == 1


def test_submission_service_recovers_durable_intent_without_second_submit(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    interrupted_runner = _Runner(order, outcome="interrupt")
    writer = _EvidenceWriter(order)
    state_store = _MemoryStateStore()

    with pytest.raises(KeyboardInterrupt):
        _service(
            source,
            staging=staging,
            runner=interrupted_runner,
            evidence_writer=writer,
            state_store=state_store,
        ).submit(_request(source))

    recovery_runner = _Runner(order)
    recovered = _service(
        source,
        staging=staging,
        runner=recovery_runner,
        evidence_writer=writer,
        state_store=state_store,
    ).submit(_request(source))

    assert recovered.status is VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN
    assert recovered.failure_reason == "durable_submit_intent_recovered_without_result"
    assert recovered.resubmission_permitted is False
    assert len(interrupted_runner.calls) == 1
    assert recovery_runner.calls == []
    assert writer.calls == 0


def test_submission_service_blocks_missing_remote_execution_binding_before_runner(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order, include_remote_binding=False)
    runner = _Runner(order)
    writer = _EvidenceWriter(order)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.BLOCKED
    assert "remote_execution_binding_required" in result.blockers
    assert runner.calls == []
    assert writer.calls == 0


def test_submission_service_persists_job_start_verification_across_reconstruction(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order)
    state_store = _MemoryStateStore()
    job_start_verifier = _JobStartVerifier()
    service = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        state_store=state_store,
        job_start_verifier=job_start_verifier,
    )
    submitted = service.submit(_request(source))

    verified = service.verify_job_start(_request(source))
    replayed = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        state_store=state_store,
        job_start_verifier=job_start_verifier,
    ).verify_job_start(_request(source))

    assert submitted.status is VaspSubmissionStatus.EVIDENCE_RECORDED
    assert verified.status is VaspSubmissionStatus.JOB_START_VERIFIED
    assert verified.saga.state is core.SubmissionSagaV3State.JOB_START_VERIFIED
    assert verified.job_start_verification is not None
    assert replayed == verified
    assert len(job_start_verifier.calls) == 1
    assert len(runner.calls) == 1


def test_submission_service_blocks_job_start_manifest_drift_and_preserves_job(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order)
    verifier = _JobStartVerifier(outcome="rejected")
    service = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        job_start_verifier=verifier,
    )
    service.submit(_request(source))

    result = service.verify_job_start(_request(source))

    assert result.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT
    assert result.scheduler_job_id == "job-193-fixture"
    assert result.failure_reason == "job_start_manifest_verification_rejected"
    assert result.job_start_verification is not None
    assert result.job_start_verification.status is (
        core.JobStartManifestVerificationStatus.REJECTED
    )
    assert result.resubmission_permitted is False
    assert result.can_promote_to_success is False
    assert result.can_release_claim is False


def test_submission_service_rejects_job_start_result_for_another_request(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order)
    verifier = _JobStartVerifier(outcome="misbound_request")
    service = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        job_start_verifier=verifier,
    )
    service.submit(_request(source))

    result = service.verify_job_start(_request(source))

    assert result.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT
    assert result.scheduler_job_id == "job-193-fixture"
    assert result.failure_reason == ("job_start_verification_failed:QualificationBoundaryError")
    assert result.job_start_verification is None
    assert result.resubmission_permitted is False
    assert len(verifier.calls) == 1
    assert len(runner.calls) == 1


def test_submission_service_blocks_drift_before_runner_call(tmp_path: Path) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(
        order,
        tamper_staged=True,
    )
    runner = _Runner(order)
    writer = _EvidenceWriter(order)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.BLOCKED
    assert result.gate is None
    assert "remote_execution_readback_mismatch" in result.blockers
    assert result.saga.state is core.SubmissionSagaV3State.COMPENSATED
    assert runner.calls == []
    assert writer.calls == 0
    assert "runner_submit" not in order


@pytest.mark.parametrize(
    ("include_attestation", "verifier_outcome", "inject_verifier"),
    [
        (False, "verified", True),
        (True, "verified", False),
        (True, "raise", True),
        (True, "malformed", True),
        (True, "rejected", True),
        (True, "misbound", True),
    ],
)
def test_submission_service_fails_closed_before_runner_without_trusted_isolation(
    tmp_path: Path,
    include_attestation: bool,
    verifier_outcome: str,
    inject_verifier: bool,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(
        order,
        include_attestation=include_attestation,
        production_isolation_verified=True,
    )
    runner = _Runner(order)
    writer = _EvidenceWriter(order)
    verifier = _IsolationVerifier(order, outcome=verifier_outcome)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
        production_isolation_verifier=verifier if inject_verifier else None,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.BLOCKED
    if include_attestation:
        assert result.gate is not None
        assert result.gate.status is core.SubmissionGateStatus.BLOCKED
        assert "production_isolation_unverified" in {
            blocker.value for blocker in result.gate.blockers
        }
    else:
        assert result.gate is None
        assert "remote_execution_binding_required" in result.blockers
    assert result.saga.state is core.SubmissionSagaV3State.COMPENSATED
    assert runner.calls == []
    assert writer.calls == 0
    assert "runner_submit" not in order


def test_submission_service_preserves_job_after_provenance_failure(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order, fail=True)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT
    assert result.saga.state is core.SubmissionSagaV3State.FAILED_AFTER_SUBMIT
    assert result.scheduler_job_id == "job-193-fixture"
    assert result.submission_performed is True
    assert result.resubmission_permitted is False
    assert len(runner.calls) == 1
    assert writer.calls == 1


def test_submission_service_preserves_job_when_evidence_ref_is_empty(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order)
    writer = _EvidenceWriter(order, evidence_ref="")

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT
    assert result.saga.state is core.SubmissionSagaV3State.FAILED_AFTER_SUBMIT
    assert result.scheduler_job_id == "job-193-fixture"
    assert result.submission_performed is True
    assert result.resubmission_permitted is False
    assert result.failure_reason == "provenance_record_failed:ValueError"
    assert len(runner.calls) == 1
    assert writer.calls == 1


@pytest.mark.parametrize(
    ("outcome", "failure_reason", "runner_result_present"),
    [
        ("raise", "runner_submit_failed:TimeoutError", False),
        ("missing_handle", "runner_submit_missing_run_handle", True),
    ],
)
def test_submission_service_marks_unknown_runner_outcome_as_non_retryable(
    tmp_path: Path,
    outcome: str,
    failure_reason: str,
    runner_result_present: bool,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order, outcome=outcome)
    writer = _EvidenceWriter(order)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN
    assert result.saga.state is core.SubmissionSagaV3State.SUBMISSION_RESULT_UNKNOWN
    assert result.failure_reason == failure_reason
    assert result.submission_attempted is True
    assert result.submission_performed is False
    assert result.resubmission_permitted is False
    assert (result.runner_result is not None) is runner_result_present
    assert result.scheduler_job_id is None
    assert len(runner.calls) == 1
    assert writer.calls == 0


def test_submission_service_does_not_repeat_unknown_submit_in_same_service(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order, outcome="raise")
    writer = _EvidenceWriter(order)
    service = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    )

    first = service.submit(_request(source))
    second = service.submit(_request(source))

    assert first.status is VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN
    assert second == first
    assert len(runner.calls) == 1
    assert writer.calls == 0


def test_submission_service_preserves_job_id_from_malformed_runner_result(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order, outcome="malformed_with_handle")
    writer = _EvidenceWriter(order)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT
    assert result.scheduler_job_id == "job-193-malformed"
    assert result.runner_result is None
    assert result.submission_performed is True
    assert result.resubmission_permitted is False
    assert result.failure_reason == "runner_submit_result_invalid:ValidationError"
    assert len(runner.calls) == 1
    assert writer.calls == 0


def test_submission_service_preserves_job_and_blocks_misbound_runner_handle(
    tmp_path: Path,
) -> None:
    source = (tmp_path / "source").absolute()
    order: list[str] = []
    staging = _Staging(order)
    runner = _Runner(order, outcome="misbound_handle")
    writer = _EvidenceWriter(order)

    result = _service(
        source,
        staging=staging,
        runner=runner,
        evidence_writer=writer,
    ).submit(_request(source))

    assert result.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT
    assert result.scheduler_job_id == "job-193-misbound"
    assert result.failure_reason == "runner_submit_handle_binding_mismatch"
    assert result.submission_performed is True
    assert result.resubmission_permitted is False
    assert len(runner.calls) == 1
    assert writer.calls == 0


def test_submission_request_and_resolved_contract_reject_caller_v1_and_actuals(
    tmp_path: Path,
) -> None:
    forbidden_request_fields = {
        "final_input_approval",
        "actual_structure_hash",
        "actual_staged_manifest_sha256",
        "trusted_manifest",
        "service_identity",
        "production_isolation_verified",
    }
    assert forbidden_request_fields.isdisjoint(VaspSubmissionLocatorRequest.model_fields)

    payload = _resolved((tmp_path / "source").absolute()).model_dump(mode="python")
    payload["final_input_approval"] = _approval_v2().request.base_approval.model_dump(mode="python")
    with pytest.raises(ValidationError):
        VaspResolvedSubmission.model_validate(payload)


def test_vasp_package_exports_submission_v3_contracts() -> None:
    import chem_compute_vasp as vasp

    current_submission = importlib.import_module("chem_compute_vasp.submission_service")
    current_materialization = importlib.import_module("chem_compute_vasp.materialization")
    current_approval = importlib.import_module("chem_compute_vasp.final_input_approval")

    assert vasp.VaspSubmissionService is current_submission.VaspSubmissionService
    assert vasp.VaspSubmissionLocatorRequest is current_submission.VaspSubmissionLocatorRequest
    assert vasp.ImmutableVaspStagingService is current_materialization.ImmutableVaspStagingService
    assert (
        vasp.validate_vasp_submission_approval_v2
        is current_approval.validate_vasp_submission_approval_v2
    )


def test_production_submission_composition_requires_durable_and_remote_authority() -> None:
    parameters = inspect.signature(VaspSubmissionService.__init__).parameters

    assert "state_store" in parameters
    assert "job_start_verifier" in parameters
    assert "remote_execution_binding" in VaspStagingResult.model_fields

    import chem_compute_vasp as vasp

    assert vasp.build_production_vasp_submission_service is not None
