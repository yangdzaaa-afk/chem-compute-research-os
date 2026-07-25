from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache

import pytest
from test_final_input_approval_v2 import _approved_vasp_base, _review, _ReviewResolver

import chem_compute_core as core

NOW = datetime(2026, 7, 25, 9, 0, tzinfo=UTC)


@lru_cache(maxsize=1)
def _approval_v2() -> core.FinalInputApprovalV2:
    replay, receipt = _review()

    class CandidateResolver:
        def resolve(self, ref, expected_sha256):
            assert ref == replay.resolved_request.input_candidate_ref
            assert expected_sha256 == replay.resolved_request.input_candidate_sha256
            poscar = replay.resolved_request.raw_source_bindings[0]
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
            request_id="final-input-approval-v2.submission-gate.fixture",
            base_approval=_approved_vasp_base(replay),
            structure_review_receipt=receipt,
            structure_review_consumption_request=replay.consumption_request,
        ),
        structure_review_resolver=_ReviewResolver(replay),
        input_candidate_resolver=CandidateResolver(),
    )


@lru_cache(maxsize=4)
def _manifest(namespace: str) -> core.SubmissionInputManifest:
    approval = _approval_v2()
    poscar_sha = next(
        item.sha256 for item in approval.expected_input_bindings if item.logical_path == "POSCAR"
    )
    return core.SubmissionInputManifest.issue(
        namespace=namespace,
        files=(
            core.SubmissionHashBinding(label="INCAR", sha256="a" * 64),
            core.SubmissionHashBinding(label="KPOINTS", sha256="b" * 64),
            core.SubmissionHashBinding(label="POSCAR", sha256=poscar_sha),
            core.SubmissionHashBinding(label="POTCAR.manifest.json", sha256="c" * 64),
            core.SubmissionHashBinding(label="submit.sh", sha256="d" * 64),
        ),
        structure_sha256=poscar_sha,
        script_sha256="d" * 64,
    )


@pytest.mark.parametrize(
    "namespace",
    [
        "..\\escaped",
        "sealed\\..\\escaped",
        "C:\\sealed\\vasp",
        "C:sealed\\vasp",
        "sealed//vasp",
        "sealed/",
        "sealed\\\\vasp",
    ],
)
def test_submission_manifest_rejects_unbounded_windows_namespaces(namespace: str) -> None:
    with pytest.raises(ValueError, match="namespace must be relative and bounded"):
        _manifest(namespace)


def _readback(
    manifest: core.SubmissionInputManifest,
    *,
    production_isolation_verified: bool = True,
    content_addressed: bool = True,
    immutable: bool = True,
    overwrite_allowed: bool = False,
) -> core.TrustedSubmissionReadback:
    return core.TrustedSubmissionReadback.issue(
        manifest=manifest,
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        service_identity="vasp-submit-service",
        caller_identity="mcp-caller",
        scheduler_identity="slurm-runner",
        isolation_authority_ref=core.DomainRef(
            ref_id="staging-isolation.fixture",
            ref_type="staging_isolation_authority",
        ),
        read_at=NOW,
        content_addressed=content_addressed,
        immutable=immutable,
        path_safety_verified=True,
        overwrite_allowed=overwrite_allowed,
        production_isolation_verified=production_isolation_verified,
    )


def _request(
    *,
    local_readback: core.TrustedSubmissionReadback | None = None,
    staged_readback: core.TrustedSubmissionReadback | None = None,
) -> core.SubmissionGateV3Request:
    approval = _approval_v2()
    local_manifest = _manifest("local/materialized.fixture")
    staged_manifest = _manifest("sealed/vasp.fixture")
    return core.SubmissionGateV3Request(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
        requested_at=NOW,
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        ticket_runner_profile_ref="runner.vasp.fixture",
        fencing_token=7,
        highest_fencing_token=7,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=4,
        budget_cpus=8,
        expected_restart_hash=None,
        expected_script_hash="d" * 64,
        expected_input_hashes=tuple(
            item for item in staged_manifest.files if item.label != "submit.sh"
        ),
        purpose="Validate post-stage VASP admission without real submission.",
        final_input_approval=approval,
        expected_local_manifest=local_manifest,
        local_readback=local_readback or _readback(local_manifest),
        expected_staged_manifest=staged_manifest,
        staged_readback=staged_readback or _readback(staged_manifest),
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
    )


def test_submission_gate_v3_admits_only_trusted_post_stage_readback() -> None:
    request = _request()
    decision = core.evaluate_submission_gate_v3(request)

    assert decision.contract_version == "chem_compute_core.submission_gate.v3"
    assert decision.status is core.SubmissionGateStatus.ADMITTED
    assert decision.can_submit is True
    assert decision.staged_manifest_sha256 == (request.staged_readback.manifest.content_sha256)
    assert decision.final_input_approval_ref == request.final_input_approval.ref()
    assert "actual_structure_hash" not in core.SubmissionGateV3Request.model_fields
    assert "actual_staged_manifest_sha256" not in core.SubmissionGateV3Request.model_fields
    assert decision.can_promote_to_success is False
    assert decision.can_release_claim is False


def test_submission_gate_v3_allows_mutable_local_source_before_isolated_staging() -> None:
    local_manifest = _manifest("local/materialized.fixture")
    decision = core.evaluate_submission_gate_v3(
        _request(
            local_readback=_readback(
                local_manifest,
                production_isolation_verified=False,
                content_addressed=False,
                immutable=False,
                overwrite_allowed=True,
            )
        )
    )

    assert decision.status is core.SubmissionGateStatus.ADMITTED
    assert "staging_readback_untrusted" not in {blocker.value for blocker in decision.blockers}


def test_submission_gate_v3_rejects_readback_recorded_after_admission_time() -> None:
    staged_manifest = _manifest("sealed/vasp.fixture")
    original = _readback(staged_manifest)
    late_readback = core.TrustedSubmissionReadback.issue(
        manifest=original.manifest,
        authorization_ref=original.authorization_ref,
        runner_profile_ref=original.runner_profile_ref,
        service_identity=original.service_identity,
        caller_identity=original.caller_identity,
        scheduler_identity=original.scheduler_identity,
        isolation_authority_ref=original.isolation_authority_ref,
        read_at=NOW + timedelta(seconds=1),
        content_addressed=original.content_addressed,
        immutable=original.immutable,
        path_safety_verified=original.path_safety_verified,
        overwrite_allowed=original.overwrite_allowed,
        production_isolation_verified=original.production_isolation_verified,
    )

    decision = core.evaluate_submission_gate_v3(_request(staged_readback=late_readback))

    assert decision.status is core.SubmissionGateStatus.BLOCKED
    assert "readback_order_invalid" in {blocker.value for blocker in decision.blockers}
    assert decision.can_submit is False


def test_submission_gate_v3_rejects_local_only_isolation_claim() -> None:
    staged_manifest = _manifest("sealed/vasp.fixture")
    decision = core.evaluate_submission_gate_v3(
        _request(
            staged_readback=_readback(
                staged_manifest,
                production_isolation_verified=False,
            )
        )
    )

    assert decision.status is core.SubmissionGateStatus.BLOCKED
    assert "staging_readback_untrusted" in {blocker.value for blocker in decision.blockers}
    assert decision.can_submit is False
