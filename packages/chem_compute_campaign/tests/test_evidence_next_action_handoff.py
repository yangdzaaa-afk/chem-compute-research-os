from __future__ import annotations

from chem_compute_campaign.queued_recipe import _build_next_action_handoffs
from chem_compute_campaign.workflow_recipe_registry import (
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeStage,
)
from chem_compute_core.workflow_envelope import OutputRef, StageReceipt
from chem_compute_ops.workbench_projection import (
    ResearchWorkbenchProjection,
    merge_workbench_projection,
)


def _recipe() -> WorkflowRecipe:
    return WorkflowRecipe(
        recipe_id="vasp.handoff-test.v1",
        input_names=("task_id", "task_family"),
        stages=(
            WorkflowRecipeStage(
                stage_id="parse",
                tool_name="chem_compute_project_analyze",
                backend="test.handoff",
                stage_kind="analyze",
                argument_sources={
                    "task_id": RecipeParameterSource(source="recipe_input", input_name="task_id"),
                },
            ),
            WorkflowRecipeStage(
                stage_id="qualify",
                tool_name="chem_compute_real_run_qualify",
                backend="test.handoff",
                stage_kind="qualify",
                depends_on=("parse",),
                side_effect_level="read_only",
                argument_sources={
                    "task_family": RecipeParameterSource(
                        source="recipe_input", input_name="task_family"
                    ),
                    "parsed_output": RecipeParameterSource(
                        source="output_ref", predecessor_stage="parse", output_index=0
                    ),
                    "attempt": RecipeParameterSource(
                        source="receipt_field", predecessor_stage="parse", receipt_field="attempt_id"
                    ),
                },
            ),
        ),
    )


def test_completed_parser_projects_exact_callable_next_action_and_candidate() -> None:
    recipe = _recipe()
    output = OutputRef(
        workflow_id="workflow-handoff",
        recipe_id=recipe.recipe_id,
        stage_id="parse",
        attempt_id="attempt-parse",
        ref_id="parsed-vasp-output:abc",
        sha256="a" * 64,
        media_type="application/vnd.chem-compute.vasp-parsed-output+json",
    )
    receipt = StageReceipt(
        workflow_id="workflow-handoff",
        recipe_id=recipe.recipe_id,
        stage_id="parse",
        attempt_id="attempt-parse",
        state="completed",
        output_refs=(output,),
        output_parsed=True,
        integrity_passed=True,
        output_collected=True,
        source_mode="mcp.handler",
        qualification_ceiling="engineering_validation",
    )

    actions = _build_next_action_handoffs(
        plan={
            "recipe_inputs": {"task_id": "task-1", "task_family": "static"},
            "plan_id": "research-plan.handofftest1",
            "resource_scope": {"project_root": "/tmp/project"},
        },
        recipe=recipe,
        receipts=[receipt],
        resume_token="queue:workflow-handoff:resume123",
    )

    assert actions[0]["next_tool"] == "chem_compute_research_continue"
    assert actions[0]["tool_arguments"]["plan_id"] == "research-plan.handofftest1"
    assert actions[0]["parameter_sources"]["stage_inputs"].startswith(
        "task_family<-recipe_input:task_family;parsed_output<-output_ref:parse"
    )
    assert actions[0]["input_refs"][0]["ref_id"] == output.ref_id
    assert actions[0]["input_hash"]
    assert actions[0]["preconditions"] == []
    assert actions[0]["evidence_candidate"]["status"] == "candidate"
    assert actions[0]["evidence_candidate"]["claim_release_allowed"] is False


def test_blocked_receipt_never_emits_empty_evidence_candidate_as_success() -> None:
    recipe = _recipe()
    receipt = StageReceipt(
        workflow_id="workflow-handoff",
        recipe_id=recipe.recipe_id,
        stage_id="parse",
        attempt_id="attempt-parse",
        state="blocked",
        blockers=("output_missing",),
    )

    actions = _build_next_action_handoffs(
        plan={
            "recipe_inputs": {"task_id": "task-1", "task_family": "static"},
            "plan_id": "research-plan.handofftest1",
            "resource_scope": {"project_root": "/tmp/project"},
        },
        recipe=recipe,
        receipts=[receipt],
        resume_token="queue:workflow-handoff:resume123",
    )

    assert actions[0]["next_tool"] == "chem_compute_research_continue"
    assert "predecessor_state:parse=blocked" in actions[0]["preconditions"]
    assert actions[0]["evidence_candidate"]["status"] == "blocked"
    assert "output_refs_missing" in actions[0]["evidence_candidate"]["blockers"]


def test_workbench_keeps_handoff_read_only_and_preserves_legacy_text() -> None:
    handoff = {
        "workflow_id": "workflow-handoff",
        "recipe_id": "vasp.handoff-test.v1",
        "predecessor_refs": ["stage-receipt:workflow-handoff:parse:attempt-parse"],
        "input_refs": [],
        "input_hash": None,
        "next_stage": "qualify",
        "next_tool": "chem_compute_real_run_qualify",
        "side_effect_level": "read_only",
        "parameter_sources": {"parsed_output": "output_ref:parse[0]:parsed-vasp-output:abc#" + "a" * 64},
        "tool_arguments": {"task_family": "static"},
        "preconditions": [],
        "requires_execution_authorization": False,
        "evidence_candidate": {"status": "candidate", "blockers": []},
    }
    current = ResearchWorkbenchProjection(
        workspace_id="workspace.test",
        title="test",
        next_actions=["旧 next_actions 文本仍保留"],
    )
    update = current.model_copy(update={"next_action_handoffs": [handoff]})
    projected = merge_workbench_projection(current, update)

    assert projected.next_actions == ["旧 next_actions 文本仍保留"]
    assert projected.next_action_handoffs[0]["next_tool"] == "chem_compute_real_run_qualify"
    assert projected.result_explanation.next_action_handoffs[0]["evidence_candidate"]["status"] == "candidate"
