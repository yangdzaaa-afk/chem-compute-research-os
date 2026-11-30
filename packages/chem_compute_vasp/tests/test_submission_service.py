from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    GateStatus,
)
from chem_compute_vasp.final_input_approval import (
    validate_vasp_submission_approval_v2,
)
from chem_compute_vasp.submission_service import (
    VaspResolvedSubmission,
    VaspStagingResult,
    VaspSubmissionLocatorRequest,
    VaspSubmissionService,
    VaspSubmissionStatus,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    FIXTURE_ROOT as FIXTURE_ROOT,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    NOW as NOW,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _approval_v2 as _approval_v2,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _approved_vasp_base as _approved_vasp_base,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _authorization as _authorization,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _EvidenceWriter as _EvidenceWriter,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _isolation_requirement as _isolation_requirement,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _IsolationVerifier as _IsolationVerifier,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _JobStartVerifier as _JobStartVerifier,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _manifest as _manifest,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _MemoryStateStore as _MemoryStateStore,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _neb_approval as _neb_approval,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _neb_manifest as _neb_manifest,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _readback as _readback,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _request as _request,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _resolved as _resolved,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _resolved_neb as _resolved_neb,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _Resolver as _Resolver,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _Runner as _Runner,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _service as _service,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _Staging as _Staging,
)
from pydantic import ValidationError

import chem_compute_core as core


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
        temporary.setattr(sys.modules[_manifest.__module__], "_approval_v2", lambda: changed)
        assert _manifest(namespace).structure_sha256 == "e" * 64
    assert _manifest(namespace) == original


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
