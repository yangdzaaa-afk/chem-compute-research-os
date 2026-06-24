from __future__ import annotations

import pytest
from chem_compute_campaign.research_decision import (
    ResearchQuestionModel,
    build_research_question_from_mission,
)


@pytest.mark.parametrize(
    ("mission_ref", "goal", "expected_kind", "expected_properties"),
    [
        (
            "mission.adsorption.co2.ni111",
            "Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
            "surface_adsorption",
            ["adsorption_energy", "adsorption_sites"],
        ),
        (
            "mission.diffusion.li",
            "Estimate Li diffusion barrier through a layered oxide cathode.",
            "diffusion",
            ["diffusion_barrier"],
        ),
        (
            "mission.thermochemistry.methanol",
            "Compare gas phase methanol formation thermochemistry for candidate mechanisms.",
            "thermochemistry",
            ["reaction_energy"],
        ),
        (
            "mission.defect.vo",
            "Evaluate oxygen vacancy defect stability in rutile TiO2.",
            "defect_stability",
            ["defect_formation_energy"],
        ),
        (
            "mission.ml.screening",
            "Screen catalyst candidates with an ML surrogate before expensive validation.",
            "ml_screening",
            ["candidate_ranking"],
        ),
    ],
)
def test_build_research_question_from_mission_normalizes_supported_goal_fixtures(
    mission_ref: str,
    goal: str,
    expected_kind: str,
    expected_properties: list[str],
) -> None:
    question = build_research_question_from_mission(
        {
            "mission_id": mission_ref,
            "user_goal_text": goal,
            "accuracy_expectation": "engineering_validation",
            "budget_constraints": {"max_walltime_minutes": 30},
            "required_outputs": ["table", "report"],
        }
    )

    assert isinstance(question, ResearchQuestionModel)
    assert question.research_question_id == f"rq.{mission_ref}"
    assert question.mission_ref == mission_ref
    assert question.user_goal_text == goal
    assert expected_kind in question.normalized_question
    assert question.target_system["research_task_kind"] == expected_kind
    assert question.target_properties == expected_properties
    assert question.accuracy_expectation == "engineering_validation"
    assert question.budget_constraints == {"max_walltime_minutes": 30}
    assert question.required_outputs == ["table", "report"]
    assert question.ambiguity_flags == []
    assert question.blocks_taskgraph_compilation is False
    assert question.forbidden_outputs == [
        "TaskGraphModel",
        "final_domain_input",
        "RunHandle",
        "remote_submit_receipt",
        "accepted_claim",
        "scientific_conclusion",
        "capability_promoted",
    ]


def test_ambiguous_research_question_blocks_taskgraph_compilation() -> None:
    question = build_research_question_from_mission(
        {
            "mission_id": "mission.ambiguous",
            "user_goal_text": "Run the usual calculation for my system.",
        }
    )

    assert question.target_system["research_task_kind"] == "ambiguous"
    assert question.target_properties == []
    assert question.ambiguity_flags == [
        "target_system_missing",
        "target_property_missing",
        "research_task_kind_unclear",
    ]
    assert question.blocks_taskgraph_compilation is True
    assert question.clarification_required is True


def test_research_question_model_rejects_missing_required_scientific_fields() -> None:
    with pytest.raises(ValueError, match="target_system must be a non-empty mapping"):
        ResearchQuestionModel(
            research_question_id="rq.invalid",
            mission_ref="mission.invalid",
            user_goal_text="Calculate adsorption energy.",
            normalized_question="surface_adsorption question",
            target_system={},
            target_properties=["adsorption_energy"],
        )

    with pytest.raises(ValueError, match="target_properties must be non-empty"):
        ResearchQuestionModel(
            research_question_id="rq.invalid",
            mission_ref="mission.invalid",
            user_goal_text="Calculate adsorption energy.",
            normalized_question="surface_adsorption question",
            target_system={"research_task_kind": "surface_adsorption"},
            target_properties=[],
        )
