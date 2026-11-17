from __future__ import annotations

import json
import subprocess
import sys

import pytest
from chem_compute_campaign.queued_recipe import PROFILE, RegisteredRecipeRunner
from chem_compute_campaign.workflow_recipe_registry import (
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeRegistry,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
)
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import RunnerDispatchRequest, RunnerQueueState


@pytest.mark.parametrize(
    ("cross_tool_boundary", "expected_manual_reconciliation"),
    [(False, False), (True, True)],
)
@pytest.mark.parametrize("stage_kind", ["prepare", "submit"])
def test_handler_exception_is_durable_and_never_replayed_after_restart(
    tmp_path, cross_tool_boundary, expected_manual_reconciliation, stage_kind
):
    plan_id = "plan.exception-recovery"
    tool_name = f"chem_compute_project_{stage_kind}"
    recipe = WorkflowRecipe(
        recipe_id="vasp.exception-recovery.v1",
        input_names=("value",),
        stages=(
            WorkflowRecipeStage(
                stage_id=stage_kind,
                tool_name=tool_name,
                backend="fixture.exception.v1",
                stage_kind=stage_kind,
                side_effect_level="remote_write",
                argument_sources={
                    "value": RecipeParameterSource(source="recipe_input", input_name="value")
                },
            ),
        ),
    )
    calls = {"handler": 0, "tool": 0}

    def failing_handler(_invocation, invoke_tool):
        calls["handler"] += 1
        if cross_tool_boundary:
            invoke_tool(tool_name, {"value": "fixture"})
        raise RuntimeError(f"{stage_kind} exploded after dispatch")

    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(
            WorkflowStepAdapter(
                tool_name, "fixture.exception.v1", failing_handler
            ),
        ),
    )
    plan = {
        "plan_id": plan_id,
        "recipe_id": recipe.recipe_id,
        "recipe_inputs": {"value": "fixture"},
        "plan_content_sha256": "a" * 64,
        "resource_scope": {"project_root": str(tmp_path)},
    }
    store_path = tmp_path / "durable.sqlite3"
    store = SqliteDurableStateStore(database_path=store_path)

    def invoke_tool(_tool, _arguments):
        calls["tool"] += 1
        return {"status": "completed"}

    runner = RegisteredRecipeRunner(
        plan=plan,
        registry=registry,
        queue=None,
        state_store=store,
        invoke_tool=invoke_tool,
    )
    request = RunnerDispatchRequest(
        task_id=f"{plan_id}.{stage_kind}",
        campaign_id=plan_id,
        engine_family="vasp",
        runner_profile_ref=PROFILE,
        task_payload={"stage_id": stage_kind},
    )

    run_id = runner.submit_dispatch(request)
    runner.bind_queue_attempt(run_id, "queue.attempt.exception-recovery")

    key = DurableStateKey(scope="campaign.recipe_stage", entity_id=run_id)
    failure = store.read(key).payload["failure_observation"]
    assert failure["exception_type"] == "RuntimeError"
    assert failure["exception_message"] == f"{stage_kind} exploded after dispatch"
    assert failure["stage_id"] == stage_kind
    assert failure["task_id"] == request.task_id
    assert failure["run_id"] == run_id
    assert failure["attempt_id"]
    assert failure["stage_attempt_id"] == failure["attempt_id"]
    assert failure["queue_attempt_id"] == "queue.attempt.exception-recovery"
    assert failure["side_effect_boundary_crossed"] is cross_tool_boundary
    assert failure["file_side_effect_possible"] is cross_tool_boundary
    assert failure["scheduler_side_effect_possible"] is (
        cross_tool_boundary and stage_kind == "submit"
    )
    assert failure["retryable"] is False
    assert failure["continuation_allowed"] is False
    assert failure["manual_reconciliation_required"] is expected_manual_reconciliation
    assert runner.get_status(run_id).state != RunnerQueueState.COMPLETED
    assert calls == {"handler": 1, "tool": int(cross_tool_boundary)}

    restarted = RegisteredRecipeRunner(
        plan=plan,
        registry=registry,
        queue=None,
        state_store=SqliteDurableStateStore(database_path=store_path, initialize=False),
        invoke_tool=invoke_tool,
    )
    recovered = restarted.recover_accepted_submission(request)

    assert recovered is not None and recovered.run_id == run_id
    assert recovered.initial_state != RunnerQueueState.COMPLETED
    assert restarted.get_status(run_id).state != RunnerQueueState.COMPLETED
    with pytest.raises(ValueError, match="workflow_queue_stage_already_reserved"):
        restarted.submit_dispatch(request)
    assert calls == {"handler": 1, "tool": int(cross_tool_boundary)}

    process = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json
import sys
from pathlib import Path
from chem_compute_campaign.queued_recipe import RegisteredRecipeRunner
from chem_compute_campaign.workflow_recipe_registry import (
    WorkflowRecipe, WorkflowRecipeRegistry, WorkflowStepAdapter,
)
from chem_compute_core import RunnerDispatchRequest, RunnerQueueState
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

values = json.load(sys.stdin)
recipe = WorkflowRecipe.model_validate(values["recipe"])
def forbidden(*args):
    raise AssertionError("Restart recovery must not execute the adapter or tool")
registry = WorkflowRecipeRegistry(
    recipes=(recipe,),
    adapters=(WorkflowStepAdapter(
        recipe.stages[0].tool_name, "fixture.exception.v1", forbidden,
    ),),
)
runner = RegisteredRecipeRunner(
    plan=values["plan"], registry=registry, queue=None,
    state_store=SqliteDurableStateStore(
        database_path=Path(values["store_path"]), initialize=False,
    ), invoke_tool=forbidden,
)
request = RunnerDispatchRequest.model_validate(values["request"])
recovered = runner.recover_accepted_submission(request)
assert recovered is not None and recovered.run_id == values["run_id"]
assert recovered.initial_state != RunnerQueueState.COMPLETED
assert runner.get_status(values["run_id"]).state != RunnerQueueState.COMPLETED
try:
    runner.submit_dispatch(request)
except ValueError as exc:
    assert str(exc) == "workflow_queue_stage_already_reserved"
else:
    raise AssertionError("A saved failed stage must not be submitted again")
print(json.dumps(runner.result(values["run_id"])["failure_observation"]))
""",
        ],
        input=json.dumps({
            "recipe": recipe.model_dump(mode="json"),
            "plan": plan,
            "request": request.model_dump(mode="json"),
            "store_path": str(store_path),
            "run_id": run_id,
        }),
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert json.loads(process.stdout) == failure
