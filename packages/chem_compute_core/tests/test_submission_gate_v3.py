from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import chem_compute_core.submission_gate as submission_gate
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
        service_identity="vasp-submit-service",
        caller_identity="mcp-caller",
        scheduler_identity="slurm-runner",
    )


def _isolation_verification(
    *,
    staged_manifest: core.SubmissionInputManifest,
    staged_readback: core.TrustedSubmissionReadback,
    binding_update: dict[str, object] | None = None,
) -> core.ProductionIsolationVerificationV1:
    requirement = _isolation_requirement()
    binding = core.ProductionIsolationBindingV1(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
        manifest_sha256=staged_manifest.content_sha256,
        namespace=staged_manifest.namespace,
        staged_ref=core.DomainRef(
            ref_id="immutable-vasp-staging.fixture",
            ref_type="immutable_vasp_staging",
        ),
        staged_readback_receipt_id=staged_readback.receipt_id,
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        requirement=requirement,
    )
    if binding_update:
        binding = core.ProductionIsolationBindingV1.model_validate(
            {**binding.model_dump(mode="python"), **binding_update}
        )
    claims = core.ProductionIsolationAttestationClaimsV1(
        binding=binding,
        authority_key_id="ed25519." + "b" * 64,
        issued_at=NOW - timedelta(seconds=1),
        expires_at=NOW + timedelta(minutes=5),
    )
    attestation = core.ProductionIsolationAttestationV1.issue(
        claims=claims,
        signature_b64=base64.b64encode(b"s" * 64).decode("ascii"),
    )
    verification_request = core.ProductionIsolationVerificationRequestV1(
        request_id="production-isolation-verification.fixture",
        expected_binding=binding,
        attestation=attestation,
        verified_at=NOW,
    )
    return core.ProductionIsolationVerificationV1.issue(
        request=verification_request,
        verifier_ref=requirement.verifier_ref,
        status=core.ProductionIsolationVerificationStatus.VERIFIED,
        blockers=(),
    )


def _request(
    *,
    local_readback: core.TrustedSubmissionReadback | None = None,
    staged_readback: core.TrustedSubmissionReadback | None = None,
    production_isolation_verification: core.ProductionIsolationVerificationV1 | None | object = ...,
) -> core.SubmissionGateV3Request:
    approval = _approval_v2()
    local_manifest = _manifest("local/materialized.fixture")
    staged_manifest = _manifest("sealed/vasp.fixture")
    checked_staged_readback = staged_readback or _readback(staged_manifest)
    verification = production_isolation_verification
    if verification is ...:
        verification = _isolation_verification(
            staged_manifest=staged_manifest,
            staged_readback=checked_staged_readback,
        )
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
        expected_staged_ref=core.DomainRef(
            ref_id="immutable-vasp-staging.fixture",
            ref_type="immutable_vasp_staging",
        ),
        staged_readback=checked_staged_readback,
        production_isolation_requirement=_isolation_requirement(),
        production_isolation_verification=verification,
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


def test_submission_gate_v3_binding_reuses_the_validated_v2_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request()

    @classmethod
    def reject_revalidation(cls, value, *args, **kwargs):
        raise AssertionError("submission binding must not revalidate an approved v2 record")

    monkeypatch.setattr(
        core.FinalInputApprovalV2,
        "model_validate",
        reject_revalidation,
    )

    binding = submission_gate._submission_approval_binding(request)

    assert binding.approval_ref == request.final_input_approval.ref()


def test_submission_gate_v3_accepts_a_domain_approval_projection() -> None:
    original = _request()
    approval = core.SubmissionApprovalBindingV1(
        approval_ref=core.DomainRef(
            ref_id="vasp-neb-execution-input-approval." + "e" * 64,
            ref_type="vasp_neb_execution_input_approval",
        ),
        approved=True,
        expected_input_hashes=original.expected_input_hashes,
        structure_sha256=original.expected_staged_manifest.structure_sha256,
        evidence_refs=(
            core.DomainRef(
                ref_id="vasp-neb-input-evidence." + "f" * 64,
                ref_type="vasp_neb_input_qualification_evidence",
            ),
        ),
    )
    request = core.SubmissionGateV3Request.model_validate(
        {
            **original.model_dump(mode="python", exclude={"final_input_approval"}),
            "submission_approval": approval,
        }
    )

    decision = core.evaluate_submission_gate_v3(request)

    assert decision.status is core.SubmissionGateStatus.ADMITTED
    assert decision.final_input_approval_ref == approval.approval_ref
    assert request.final_input_approval is None
    assert request.submission_approval == approval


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


def test_submission_gate_v3_ignores_legacy_isolation_boolean_after_verification() -> None:
    staged_manifest = _manifest("sealed/vasp.fixture")
    decision = core.evaluate_submission_gate_v3(
        _request(
            staged_readback=_readback(
                staged_manifest,
                production_isolation_verified=False,
            )
        )
    )

    assert decision.status is core.SubmissionGateStatus.ADMITTED
    assert "staging_readback_untrusted" not in {blocker.value for blocker in decision.blockers}
    assert decision.can_submit is True


def test_submission_gate_v3_rejects_bare_production_isolation_boolean() -> None:
    decision = core.evaluate_submission_gate_v3(_request(production_isolation_verification=None))

    assert decision.status is core.SubmissionGateStatus.BLOCKED
    assert "production_isolation_unverified" in {blocker.value for blocker in decision.blockers}
    assert decision.can_submit is False


def test_submission_gate_v3_rejects_misbound_isolation_verification() -> None:
    staged_manifest = _manifest("sealed/vasp.fixture")
    staged_readback = _readback(staged_manifest)
    verification = _isolation_verification(
        staged_manifest=staged_manifest,
        staged_readback=staged_readback,
        binding_update={"authorization_ref": "authorization.other"},
    )

    decision = core.evaluate_submission_gate_v3(
        _request(
            staged_readback=staged_readback,
            production_isolation_verification=verification,
        )
    )

    assert decision.status is core.SubmissionGateStatus.BLOCKED
    assert "production_isolation_unverified" in {blocker.value for blocker in decision.blockers}
    assert decision.can_submit is False
