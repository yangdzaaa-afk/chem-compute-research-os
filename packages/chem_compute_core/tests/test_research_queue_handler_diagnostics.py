from __future__ import annotations

import json

from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.workflow_recipe_registry import (
    WorkflowRecipe,
    WorkflowRecipeRegistry,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
)
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_core.workflow_envelope import OutputRef, StageReceipt
from chem_compute_ops.research_plan_store import ResearchPlanStore
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore


def test_public_queue_preserves_mcp_handler_exception_and_replays_no_side_effects(
    tmp_path, monkeypatch
):
    """Exercise the actual MCP error envelope through the saved queue adapter."""
    import chem_compute_campaign.workflow_recipe_registry as registry_module

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    tool_name = "chem_compute_project_submit"
    recipe = WorkflowRecipe(
        recipe_id="vasp.handler-diagnostics.v1",
        stages=(
            WorkflowRecipeStage(
                stage_id="review",
                tool_name="chem_compute_project_workflow",
                backend="fixture.handler-diagnostics.v1",
            ),
            WorkflowRecipeStage(
                stage_id="submit",
                tool_name=tool_name,
                backend="fixture.handler-diagnostics.v1",
                stage_kind="submit",
                side_effect_level="remote_write",
                depends_on=("review",),
            ),
        ),
    )

    def review(invocation, _invoke_tool):
        return StageReceipt(
            workflow_id=invocation.workflow_id,
            recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id,
            attempt_id=invocation.attempt_id,
            state="completed",
            source_mode="mcp.handler",
            backend="local",
            output_collected=True,
            output_refs=(
                OutputRef(
                    workflow_id=invocation.workflow_id,
                    recipe_id=invocation.recipe_id,
                    stage_id=invocation.stage.stage_id,
                    attempt_id=invocation.attempt_id,
                    ref_id="fixture:reviewed-input",
                    sha256="a" * 64,
                ),
            ),
        )

    def submit(_invocation, invoke_tool):
        return invoke_tool(tool_name, {})

    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(
            WorkflowStepAdapter(
                "chem_compute_project_workflow", "fixture.handler-diagnostics.v1", review
            ),
            WorkflowStepAdapter(tool_name, "fixture.handler-diagnostics.v1", submit),
        ),
    )
    monkeypatch.setattr(registry_module, "get_default_workflow_recipe_registry", lambda: registry)
    calls = []
    marker = project / "handler-side-effect.txt"

    def handler(_arguments):
        calls.append("handler")
        marker.write_text("one task-owned write\n", encoding="utf-8")
        raise ValueError(
            "NEB image 01/POSCAR is missing after staging; secret-token=must-not-leak"
        )

    def fresh_server():

        server = load_chem_mcp_server()
        tool = server.ToolSpec(
            name=tool_name,
            description="Queue diagnostic fixture; never contacts a scheduler",
            input_schema=server.object_schema(
                properties={
                    name: {"type": "string"}
                    for name in (
                        "project_root", "objective_ref", "branch_ref", "research_question_ref"
                    )
                }
            ),
            handler=handler,
        )
        monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "build_tools", lambda _group: {tool_name: tool})
        return server

    first = fresh_server().chem_compute_research_orchestrate({
        "project_root": str(project),
        "research_question": "Preserve a queued handler failure for diagnosis",
        "available_resources": {"project_root": str(project)},
        "recipe_id": recipe.recipe_id,
        "recipe_inputs": {},
        "execution_backend": "queue",
        "execute": True,
    })
    assert first["status"] == "waiting", first
    assert calls == []
    continuation = {
        "project_root": str(project),
        "plan_id": first["plan_id"],
        "resume_token": first["resume_token"],
        "execute": True,
    }
    failed = fresh_server().chem_compute_research_continue(continuation)

    assert failed["status"] == "blocked", failed
    assert calls == ["handler"]
    assert failed["needs_user_intervention"] is True
    assert len(failed["failure_observations"]) == 1
    observation = failed["failure_observations"][0]
    task = failed["queue_tasks"][1]
    assert observation["exception_type"] == "ValueError"
    assert "NEB image 01/POSCAR is missing after staging" in observation["exception_message"]
    assert observation["error_code"] == "handler_exception"
    assert observation["stage_id"] == "submit"
    assert observation["task_id"] == task["spec"]["task_id"]
    assert observation["run_id"] == task["run_id"]
    assert observation["queue_attempt_id"] == task["attempt_id"]
    assert observation["stage_attempt_id"] == observation["attempt_id"]
    assert observation["side_effect_boundary_crossed"] is True
    assert observation["file_side_effect_possible"] is True
    assert observation["scheduler_side_effect_possible"] is True
    assert observation["retryable"] is False
    assert observation["continuation_allowed"] is False
    assert observation["manual_reconciliation_required"] is True
    assert task["state"] != "completed"
    assert "must-not-leak" not in json.dumps(failed)
    assert "secret-token" not in json.dumps(failed)
    assert not any(receipt["scheduler_accepted"] for receipt in failed["stage_receipts"])
    assert not any(receipt["execution_completed"] for receipt in failed["stage_receipts"])

    store = SqliteDurableStateStore(
        database_path=project / ".chem-compute" / "workbench" / "research-dispatch.sqlite3",
        initialize=False,
    )
    key = DurableStateKey(scope="campaign.recipe_stage", entity_id=task["run_id"])
    saved = store.read(key)
    assert saved.payload["failure_observation"] == observation
    latest = ResearchPlanStore(project).read(first["plan_id"])["latest_receipt"]
    assert latest["failure_observations"] == [observation]
    marker_bytes = marker.read_bytes()
    marker_mtime = marker.stat().st_mtime_ns

    repeated = fresh_server().chem_compute_research_continue(continuation)

    assert repeated["status"] == "blocked"
    assert repeated["failure_observations"] == [observation]
    assert repeated["side_effects_executed"] is False
    assert calls == ["handler"]
    assert marker.read_bytes() == marker_bytes
    assert marker.stat().st_mtime_ns == marker_mtime
    assert store.read(key) == saved
