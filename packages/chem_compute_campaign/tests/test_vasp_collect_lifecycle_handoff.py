from __future__ import annotations

from pathlib import Path

from chem_compute_campaign.workflow_recipe_registry import (
    VASP_CANDIDATE_LIFECYCLE_RECIPE_ID,
    WorkflowStepInvocation,
    _collect_vasp_outputs,
    default_workflow_recipe_registry,
)
from chem_compute_core.workflow_envelope import StageReceipt


def test_lifecycle_collect_requires_scheduler_observation_handoff(tmp_path: Path) -> None:
    recipe = default_workflow_recipe_registry().recipe(
        VASP_CANDIDATE_LIFECYCLE_RECIPE_ID, mode="execute"
    )
    stage = next(item for item in recipe.stages if item.stage_id == "collect")
    invocation = WorkflowStepInvocation(
        workflow_id="workflow-lifecycle",
        recipe_id=recipe.recipe_id,
        stage=stage,
        attempt_id="attempt-collect",
        arguments={
            "task_id": "task-lifecycle",
            "workdir": str(tmp_path / "workdir"),
            "target": "fixture-target",
            "remote_workdir": "/scratch/task-lifecycle",
            "artifact_names": ["OUTCAR"],
            "local_dir": str(tmp_path / "collected"),
            "analysis_kind": "output",
        },
    )
    invoked = []

    receipt = _collect_vasp_outputs(
        invocation, lambda name, arguments: invoked.append((name, arguments))
    )

    assert isinstance(receipt, StageReceipt)
    assert receipt.state == "blocked"
    assert receipt.blockers == ("workflow_vasp_predecessor_handoff_invalid",)
    assert invoked == []
