from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

import chem_compute_core as core

NOW = datetime(2026, 7, 27, 12, 0, tzinfo=UTC)


def _binding():
    return core.RemoteExecutionBindingV1.issue(
        runner_profile_ref="yzw-cluster.slurm",
        transport_target="yzw-cluster",
        namespace="sealed/vasp.fixture",
        remote_workdir="/home/gengzi/yzw/sealed/vasp.fixture",
        staged_ref=core.DomainRef(
            ref_id="immutable-vasp-staging.fixture",
            ref_type="immutable_vasp_staging",
        ),
        staged_manifest_sha256="a" * 64,
        staged_readback_receipt_id="readback.vasp.fixture",
        authorization_ref="ticket.vasp.fixture",
        service_identity="vasp-staging-service",
        scheduler_identity="slurm-runner",
        job_start_verifier_ref=core.DomainRef(
            ref_id="job-start-verifier.fixture",
            ref_type="job_start_manifest_verifier",
        ),
    )


def _request():
    binding = _binding()
    return core.JobStartManifestVerificationRequestV1(
        request_id="job-start-verification.fixture",
        run_handle=core.RunHandle(
            run_id="run.vasp.fixture",
            task_id="task.vasp.fixture",
            runner_profile_id=binding.runner_profile_ref,
            external_id="job-123",
            remote_execution_binding=binding,
        ),
        expected_binding=binding,
        requested_at=NOW,
    )


def test_job_start_manifest_verification_exact_binds_observation() -> None:
    result_type = getattr(core, "JobStartManifestVerificationV1", None)
    status_type = getattr(core, "JobStartManifestVerificationStatus", None)
    assert result_type is not None
    assert status_type is not None
    request = _request()

    result = result_type.issue(
        request=request,
        verifier_ref=request.expected_binding.job_start_verifier_ref,
        observed_manifest_sha256=request.expected_binding.staged_manifest_sha256,
        observed_at=NOW + timedelta(seconds=1),
        status=status_type.VERIFIED,
    )

    assert result.status is status_type.VERIFIED
    assert result.scheduler_job_id == "job-123"
    assert result.remote_workdir == request.expected_binding.remote_workdir
    assert result.request_sha256 == core.job_start_manifest_verification_request_sha256(request)

    with pytest.raises(ValidationError, match="manifest"):
        result_type.issue(
            request=request,
            verifier_ref=request.expected_binding.job_start_verifier_ref,
            observed_manifest_sha256="b" * 64,
            observed_at=NOW + timedelta(seconds=1),
            status=status_type.VERIFIED,
        )


def test_job_start_verifier_port_is_runtime_checkable() -> None:
    port_type = getattr(core, "JobStartManifestVerifierPort", None)
    assert port_type is not None

    class Verifier:
        verifier_ref = _binding().job_start_verifier_ref

        def verify(self, request):
            return core.JobStartManifestVerificationV1.issue(
                request=request,
                verifier_ref=self.verifier_ref,
                observed_manifest_sha256=request.expected_binding.staged_manifest_sha256,
                observed_at=NOW + timedelta(seconds=1),
                status=core.JobStartManifestVerificationStatus.VERIFIED,
            )

    assert isinstance(Verifier(), port_type)
