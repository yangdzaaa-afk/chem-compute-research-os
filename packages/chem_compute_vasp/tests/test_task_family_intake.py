import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from chem_compute_vasp import (
    VaspTaskFamily,
    VaspTaskFamilyDecision,
    VaspTaskFamilyIntakeRequest,
    classify_vasp_task_family,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "vasp"
    / "task_family_intake_minimal.json"
)
FORBIDDEN_OUTPUTS = {
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}
FORBIDDEN_SIDE_EFFECTS = {
    "network_call",
    "remote_scheduler_submit",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "claim_release",
    "capability_registry_promotion",
}


def test_classify_vasp_task_family_returns_adsorption_decision_from_fixture() -> None:
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    request = VaspTaskFamilyIntakeRequest.model_validate(payload)
    decision = classify_vasp_task_family(request)
    dumped = decision.model_dump(mode="json")

    assert isinstance(decision, VaspTaskFamilyDecision)
    assert decision.decision_id == "vasp-task-family.adsorption.fixture.decision"
    assert decision.task_family == VaspTaskFamily.ADSORPTION
    assert decision.candidate_families == [VaspTaskFamily.ADSORPTION]
    assert decision.required_inputs == [
        "task_family",
        "periodic_structure",
        "method_profile",
        "surface_or_adsorbate_spec",
    ]
    assert decision.unsupported_reasons == []
    assert decision.rejected_remote_execution is True
    assert decision.review_required is False
    assert decision.qualification_ceiling == "fixture_validated_only"
    assert decision.side_effect_level == "P0"
    assert decision.forbidden_outputs == sorted(FORBIDDEN_OUTPUTS)
    assert decision.forbidden_side_effects == sorted(FORBIDDEN_SIDE_EFFECTS)
    assert "RunHandle" not in dumped
    assert "remote_submit_receipt" not in dumped
    assert "accepted_claim" not in dumped
    assert "scientific_conclusion" not in dumped
    assert "capability_promoted" not in dumped
    assert "final_success" not in dumped


def test_classify_vasp_task_family_blocks_ambiguous_multi_family_text() -> None:
    request = VaspTaskFamilyIntakeRequest(
        request_id="vasp-task-family.ambiguous.fixture",
        mission_ref="mission.ambiguous.fixture",
        goal_summary="Compare adsorption sites and a NEB diffusion barrier in one VASP plan.",
    )

    decision = classify_vasp_task_family(request)

    assert decision.task_family == VaspTaskFamily.REVIEW_REQUIRED
    assert decision.candidate_families == [VaspTaskFamily.ADSORPTION, VaspTaskFamily.NEB]
    assert decision.unsupported_reasons == ["multiple_vasp_task_family_candidates"]
    assert decision.review_required is True
    assert decision.rejected_remote_execution is True
    assert "return_to_research_decision_scope" in decision.next_actions


def test_vasp_task_family_decision_rejects_unknown_enum_value() -> None:
    with pytest.raises(ValidationError, match="task_family"):
        VaspTaskFamilyDecision(
            decision_id="vasp-task-family.invalid.decision",
            request_id="vasp-task-family.invalid",
            task_family="unsupported-new-family",
            candidate_families=[],
            required_inputs=[],
            unsupported_reasons=["unknown_family"],
            rejected_remote_execution=True,
            review_required=True,
        )


def test_vasp_task_family_request_requires_goal_summary() -> None:
    with pytest.raises(ValidationError, match="goal_summary"):
        VaspTaskFamilyIntakeRequest(
            request_id="vasp-task-family.empty.fixture",
            goal_summary=" ",
        )
