from __future__ import annotations

from pathlib import Path

import pytest
from chem_compute_campaign.workflow_recipe_registry import (
    VASP_CANDIDATE_LIFECYCLE_RECIPE_ID,
    VASP_COLLECT_ANALYZE_RECIPE_ID,
    WorkflowStepInvocation,
    _analyze_vasp_outputs,
    _collect_vasp_outputs,
    default_workflow_recipe_registry,
)
from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    OutputRef,
    StageReceipt,
    output_refs_sha256,
)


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


@pytest.mark.parametrize(
    ("recipe_id", "backend", "output_origin", "expected_state"),
    [
        (VASP_CANDIDATE_LIFECYCLE_RECIPE_ID, None, "collected", "completed"),
        (VASP_CANDIDATE_LIFECYCLE_RECIPE_ID, None, "local_import", "blocked"),
        (VASP_COLLECT_ANALYZE_RECIPE_ID, None, "local_import", "completed"),
        (VASP_COLLECT_ANALYZE_RECIPE_ID, "remote", "collected", "completed"),
        (VASP_COLLECT_ANALYZE_RECIPE_ID, "remote", "local_import", "blocked"),
    ],
)
def test_parse_keeps_lifecycle_collection_origin_without_changing_legacy_import(
    tmp_path: Path,
    recipe_id: str,
    backend: str | None,
    output_origin: str,
    expected_state: str,
) -> None:
    recipe = default_workflow_recipe_registry().recipe(recipe_id, mode="execute")
    stage = next(item for item in recipe.stages if item.stage_kind == "analyze")
    artifact_ref = OutputRef(
        workflow_id="workflow-lineage",
        recipe_id=recipe_id,
        stage_id="collect",
        attempt_id="attempt-collect",
        ref_id="artifact:OUTCAR",
        sha256="a" * 64,
    )
    collected = StageReceipt(
        workflow_id=artifact_ref.workflow_id,
        recipe_id=recipe_id,
        stage_id="collect",
        attempt_id=artifact_ref.attempt_id,
        state="completed",
        output_refs=(artifact_ref,),
    )
    handoff = NextStageHandoff(
        workflow_id=artifact_ref.workflow_id,
        recipe_id=recipe_id,
        predecessor_refs=(collected.receipt_ref,),
        input_refs=(artifact_ref,),
        input_hash=output_refs_sha256((artifact_ref,)),
        next_stage=stage.stage_id,
        next_tool=stage.tool_name,
    )
    local_dir = str(tmp_path / "collected")
    invocation = WorkflowStepInvocation(
        workflow_id=artifact_ref.workflow_id,
        recipe_id=recipe_id,
        stage=stage,
        attempt_id="attempt-parse",
        project_root=str(tmp_path),
        handoffs=(handoff,),
        arguments={
            "task_id": "task-lineage",
            "workdir": str(tmp_path / "workdir"),
            "target": "fixture-target",
            "remote_root": "/scratch",
            "remote_workdir": "/scratch/task-lineage",
            "local_dir": local_dir,
            "analysis_kind": "output",
            "timeout_seconds": 120,
            "project_lease_path": str(tmp_path / "lease.json"),
            "lease_id": "fixture-lease",
            "collected_output": artifact_ref.model_dump(mode="json"),
            **({"backend": backend} if backend is not None else {}),
        },
    )

    def invoke(name, arguments):
        assert name == "chem_compute_project_analyze"
        if recipe_id == VASP_CANDIDATE_LIFECYCLE_RECIPE_ID or backend == "remote":
            assert arguments["backend"] == "remote"
            assert arguments["remote_workdir"] == "/scratch/task-lineage"
            assert arguments["target"] == "fixture-target"
            assert arguments["local_dir"] == local_dir
            assert "vasp_output_dir" not in arguments
            assert "remote_root" not in arguments
            assert arguments["timeout_seconds"] == 120
            assert arguments["project_lease_path"] == str(tmp_path / "lease.json")
            assert arguments["lease_id"] == "fixture-lease"
        else:
            assert arguments["backend"] == "local"
            assert arguments["vasp_output_dir"] == local_dir
        return {
            "status": "ok",
            "analysis_result": {"free_energy_ev": -1.0},
            "output_identity": {"OUTCAR": {"sha256": artifact_ref.sha256}},
            "output_origin": output_origin,
        }

    receipt = _analyze_vasp_outputs(invocation, invoke)
    assert receipt.state == expected_state
    assert receipt.output_parsed is (expected_state == "completed")
    if expected_state == "blocked":
        assert receipt.output_refs == ()
        assert receipt.blockers == ("workflow_vasp_analysis_collection_origin_unverified",)
