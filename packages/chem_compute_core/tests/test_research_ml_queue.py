"""Public queue control flow; domain failures are fixtures, not ML evidence."""

import pytest
import test_project_mcp_router as router_module
from chem_compute_campaign.ml_compute_workflow import _STAGES, RECIPE_ID
from test_project_mcp_router import load_chem_mcp_server


@pytest.mark.parametrize("terminal", ["failed", "cancelled", "unknown"])
def test_ml_preview_and_failure_recovery_never_replay_or_release_successors(
    tmp_path, monkeypatch, terminal
):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    calls = []

    def fresh():
        monkeypatch.setattr(router_module, "_CHEM_MCP_SERVER", None)
        server = load_chem_mcp_server()

        def invoke(group, tool, tools, arguments, **kwargs):
            assert tool == "chem_compute_call_tool"
            calls.append(arguments)
            if arguments["tool"] == "ml_data_freeze_dataset":
                return {
                    "call_status": "ok",
                    "payload": {
                        "call_status": "ok",
                        "result": {"status": "ok", "snapshot": {}, "split_spec": {}},
                    },
                }
            assert arguments["tool"] == "ml_train_prepare_inputs"
            return {
                "call_status": "ok",
                "payload": {"call_status": "ok", "result": {"status": terminal}},
            }

        monkeypatch.setattr(server, "invoke_mcp_tool", invoke)
        return server

    args = {
        "project_root": str(project),
        "research_question": "Finite ML candidate workflow",
        "available_resources": {"project_root": str(project)},
        "recipe_id": RECIPE_ID,
        "recipe_inputs": {"request": {"ranking": {"top_k": 1}, "dataset": {}, "input_request": {}}},
        "execution_backend": "queue",
    }
    server = fresh()
    preview = server.chem_compute_research_orchestrate({**args, "execute": False})
    assert preview["status"] == "planned"
    assert [stage["stage_id"] for stage in preview["stage_receipts"]] == list(_STAGES)
    assert not calls and not list(project.rglob("*.sqlite*"))
    assert not (tmp_path / "evidence" / "worker-runs").exists()

    first = server.chem_compute_research_orchestrate({**args, "execute": True})
    assert first["status"] == "waiting"
    continuation = {
        "project_root": str(project),
        "plan_id": first["plan_id"],
        "resume_token": first["resume_token"],
        "execute": True,
    }
    result = fresh().chem_compute_research_continue(continuation)
    assert result["status"] == "blocked", result
    assert len(calls) == 2
    assert all(task["state"] != "completed" for task in result["queue_tasks"][1:])
    repeated = fresh().chem_compute_research_continue(continuation)
    assert repeated["status"] == "blocked"
    assert repeated["queue_tasks"] == result["queue_tasks"]
    assert repeated["side_effects_executed"] is False
    assert len(calls) == 2


def test_ml_top_k_limit_blocks_before_domain_call(tmp_path, monkeypatch):
    from chem_compute_campaign.ml_compute_workflow import _advance
    from chem_compute_campaign.workflow_recipe_registry import (
        WorkflowStepInvocation,
        default_workflow_recipe_registry,
    )

    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    recipe = default_workflow_recipe_registry().recipe(RECIPE_ID, mode="execute")
    invocation = WorkflowStepInvocation(
        workflow_id="fixture",
        recipe_id=RECIPE_ID,
        stage=recipe.stages[0],
        attempt_id="fixture.freeze",
        project_root=str(tmp_path),
        arguments={"request": {"ranking": {"top_k": 2}}},
    )

    def forbidden(*_):
        pytest.fail("An unsupported Top-K must not call a domain tool")

    receipt = _advance(invocation, forbidden)
    assert receipt.state == "blocked" and not receipt.output_refs
