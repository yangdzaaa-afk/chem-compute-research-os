from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from chem_compute_core.evidence_resolution import (
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
)
from pydantic import ValidationError

import chem_compute_core as core

FIXTURE_ROOT = Path(__file__).resolve().parents[3] / "fixtures" / "core"


def _approved_vasp_base(
    replay: core.StructureReviewReplayDocument,
) -> core.FinalInputApprovalDecision:
    payload = json.loads(
        (FIXTURE_ROOT / "final_input_approval_complete_request.json").read_text(encoding="utf-8")
    )
    resolved = replay.resolved_request
    payload["request_id"] = "final-input-approval-request.vasp.v2.fixture"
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


def _review(
    fixture_name: str = "complete_pass.json",
) -> tuple[core.StructureReviewReplayDocument, core.StructureReviewReceipt]:
    replay = core.StructureReviewReplayDocument.model_validate_json(
        (FIXTURE_ROOT / "structure_review" / fixture_name).read_text(encoding="utf-8")
    )
    receipt = core.reduce_structure_review(replay.reduction_request())
    return replay, receipt


class _ReviewResolver:
    def __init__(self, replay: core.StructureReviewReplayDocument) -> None:
        self.replay = replay

    def resolve(self, ref, expected_type, expected_version):
        assert ref == self.replay.consumer_current_evidence.object_ref
        assert expected_type == "structure_review_current_evidence"
        assert expected_version == "1.0.0"
        return self.replay.consumer_current_evidence


class _CandidateResolver:
    def __init__(self, replay: core.StructureReviewReplayDocument) -> None:
        self.replay = replay

    def resolve(self, ref, expected_sha256):
        assert ref == self.replay.resolved_request.input_candidate_ref
        assert expected_sha256 == self.replay.resolved_request.input_candidate_sha256
        return self.replay.resolved_request.raw_source_bindings


def _evaluate_v2(
    replay: core.StructureReviewReplayDocument,
    receipt: core.StructureReviewReceipt,
    *,
    review_resolver=None,
    consumption_request=None,
) -> core.FinalInputApprovalV2:
    return core.evaluate_final_input_approval_v2(
        core.FinalInputApprovalV2Request(
            request_id="final-input-approval-v2.fixture",
            base_approval=_approved_vasp_base(replay),
            structure_review_receipt=receipt,
            structure_review_consumption_request=(
                consumption_request or replay.consumption_request
            ),
        ),
        structure_review_resolver=review_resolver or _ReviewResolver(replay),
        input_candidate_resolver=_CandidateResolver(replay),
    )


def test_final_input_approval_v2_derives_review_bindings_from_typed_evidence() -> None:
    replay, receipt = _review()
    decision = _evaluate_v2(replay, receipt)

    requirements = receipt.resolved_request.resolved_requirements
    assert decision.contract_version == "chem_compute_core.final_input_approval.v2"
    assert decision.approved is True
    assert decision.blockers == ()
    assert decision.input_candidate_ref == receipt.resolved_request.input_candidate_ref
    assert decision.expected_input_candidate_sha256 == (
        receipt.resolved_request.input_candidate_sha256
    )
    expected_poscar = next(
        binding.sha256
        for binding in receipt.resolved_request.raw_source_bindings
        if binding.role == "poscar" and binding.logical_path == "POSCAR"
    )
    assert decision.expected_input_bindings == receipt.resolved_request.raw_source_bindings
    assert (
        next(
            binding.sha256
            for binding in decision.expected_input_bindings
            if binding.role == "poscar" and binding.logical_path == "POSCAR"
        )
        == expected_poscar
    )
    assert decision.review_subject_sha256 == receipt.resolved_request.review_subject_sha256
    assert decision.subject_manifest_sha256 == (receipt.resolved_request.subject_manifest_sha256)
    assert decision.task_family == requirements.task_family
    assert decision.review_policy_ref == requirements.review_policy_ref
    assert decision.structure_review_receipt_ref == core.DomainRef(
        ref_id=receipt.receipt_id,
        ref_type="structure_review_receipt",
    )
    assert decision.execution_authorized is False
    assert decision.materialization_permitted is False
    assert decision.runner_dispatch_permitted is False
    assert decision.side_effect_level == "P0"


def test_final_input_approval_v2_ref_reuses_the_validated_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replay, receipt = _review()
    decision = _evaluate_v2(replay, receipt)

    @classmethod
    def reject_revalidation(cls, value, *args, **kwargs):
        raise AssertionError("ref must not revalidate an already validated approval")

    monkeypatch.setattr(
        core.FinalInputApprovalV2,
        "model_validate",
        reject_revalidation,
    )

    assert decision.ref() == core.DomainRef(
        ref_id=decision.approval_id,
        ref_type="final_input_approval_v2",
    )


def test_final_input_approval_v2_recomputes_review_consumption_through_resolver() -> None:
    replay, receipt = _review()

    class MissingReviewResolver:
        def resolve(self, ref, expected_type, expected_version):
            raise EvidenceNotFoundError(ref.ref_id)

    decision = _evaluate_v2(
        replay,
        receipt,
        review_resolver=MissingReviewResolver(),
    )

    assert decision.approved is False
    assert "structure_review_not_accepted" in decision.blockers
    assert "current_evidence_missing" in decision.blockers


@pytest.mark.parametrize(
    ("error_type", "expected_blocker"),
    [
        (EvidenceNotFoundError, "current_evidence_missing"),
        (EvidenceInvalidError, "current_evidence_invalid"),
        (EvidenceUntrustedError, "current_evidence_untrusted"),
    ],
)
def test_final_input_approval_v2_rejects_unresolved_review_evidence(
    error_type: type[Exception],
    expected_blocker: str,
) -> None:
    replay, receipt = _review()

    class RejectingResolver:
        def resolve(self, ref, expected_type, expected_version):
            raise error_type(ref.ref_id)

    decision = _evaluate_v2(replay, receipt, review_resolver=RejectingResolver())

    assert decision.approved is False
    assert "structure_review_not_accepted" in decision.blockers
    assert expected_blocker in decision.blockers


def test_final_input_approval_v2_rejects_stale_review_evidence() -> None:
    replay, receipt = _review()
    stale_request = replay.consumption_request.model_copy(
        update={"checked_at": replay.consumption_request.checked_at + timedelta(days=3650)}
    )

    decision = _evaluate_v2(
        replay,
        receipt,
        consumption_request=stale_request,
    )

    assert decision.approved is False
    assert "structure_review_not_accepted" in decision.blockers
    assert any("expired" in blocker for blocker in decision.blockers)


def test_final_input_approval_v2_rejects_failed_review_gate() -> None:
    replay, receipt = _review("high_finding_fail.json")
    decision = _evaluate_v2(replay, receipt)

    assert decision.approved is False
    assert "structure_review_not_accepted" in decision.blockers
    assert decision.structure_review_consumption.gate.status.value == "fail"


@pytest.mark.parametrize("receipt_payload", [None, {"receipt_id": "invalid"}])
def test_final_input_approval_v2_request_rejects_missing_or_invalid_review_receipt(
    receipt_payload: object,
) -> None:
    replay, _receipt = _review()
    payload = {
        "request_id": "final-input-approval-v2.invalid-receipt.fixture",
        "base_approval": _approved_vasp_base(replay).model_dump(mode="python"),
        "structure_review_receipt": receipt_payload,
        "structure_review_consumption_request": replay.consumption_request.model_dump(
            mode="python"
        ),
    }

    with pytest.raises(ValidationError):
        core.FinalInputApprovalV2Request.model_validate(payload)
