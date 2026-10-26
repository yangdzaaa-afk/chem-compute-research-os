from __future__ import annotations

import json

import pytest
from chem_compute_ops.research_plan_store import ResearchPlanStore, ResearchPlanStoreError


def _plan() -> dict[str, object]:
    return {
        "plan_id": "research-plan.12345678abcdef12",
        "normalized_question": "surface_adsorption question",
        "resource_scope": {"project_root": "/tmp/project", "cluster": "short"},
        "steps": [
            {
                "step_id": "monitor",
                "tool_name": "chem_compute_project_status",
                "arguments": {
                    "task_id": "task-1",
                    "remote_workdir": "/cluster/private/task-1",
                    "resume_token": "safe-token",
                    "password": "secret",
                },
            }
        ],
    }


def test_plan_store_round_trips_and_redacts_sensitive_fields(tmp_path) -> None:
    store = ResearchPlanStore(tmp_path)
    path = store.write(_plan())

    assert path.is_file()
    payload = store.read("research-plan.12345678abcdef12")
    assert payload is not None
    arguments = payload["steps"][0]["arguments"]
    assert arguments["remote_workdir"] == "[redacted]"
    assert "password" not in arguments
    assert arguments["resume_token"] == "safe-token"
    assert payload["redacted_step_ids"] == ["monitor"]


def test_store_records_only_steps_whose_execution_context_was_redacted(tmp_path) -> None:
    plan = _plan()
    plan["steps"].append(
        {
            "step_id": "collect",
            "tool_name": "chem_compute_project_collect",
            "arguments": {"task_id": "task-1"},
        }
    )
    store = ResearchPlanStore(tmp_path)
    store.write(plan)
    saved = store.read(plan["plan_id"])
    assert saved["execution_context_redacted"] is True
    assert saved["redacted_step_ids"] == ["monitor"]


def test_plan_store_rejects_symlinked_plan(tmp_path) -> None:
    store = ResearchPlanStore(tmp_path)
    store.directory.mkdir(parents=True)
    target = store.directory / "target.json"
    target.write_text(json.dumps(_plan()), encoding="utf-8")
    link = store.path("research-plan.12345678abcdef12")
    link.symlink_to(target)

    with pytest.raises(ResearchPlanStoreError, match="research_plan_path_symlink"):
        store.read("research-plan.12345678abcdef12")


def test_plan_store_validates_resume_receipt_identity(tmp_path) -> None:
    store = ResearchPlanStore(tmp_path)
    store.write(_plan())
    receipt = {
        "status": "waiting",
        "plan_id": "research-plan.12345678abcdef12",
        "resume_token": "resume.abcdef1234567890",
    }
    store.write_receipt("research-plan.12345678abcdef12", receipt)

    payload = store.read("research-plan.12345678abcdef12")
    assert payload is not None
    assert payload["latest_receipt"]["resume_token"] == "resume.abcdef1234567890"

    with pytest.raises(ResearchPlanStoreError, match="research_plan_missing"):
        store.write_receipt(
            "research-plan.abcdef12345678", {**receipt, "plan_id": "research-plan.abcdef12345678"}
        )

    with pytest.raises(ResearchPlanStoreError, match="research_receipt_identity_mismatch"):
        store.write_receipt(
            "research-plan.12345678abcdef12", {**receipt, "plan_id": "research-plan.other123"}
        )


@pytest.mark.parametrize("parent", [".chem-compute", ".chem-compute/workbench"])
@pytest.mark.parametrize("broken", [False, True])
def test_parent_symlink_is_rejected_before_creating_directories(tmp_path, parent, broken):
    target = tmp_path / "outside"
    if not broken:
        target.mkdir()
    link = tmp_path / parent
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ResearchPlanStoreError, match="symlink"):
        ResearchPlanStore(tmp_path).write(_plan())
    assert not (target / "research-plans").exists()


def test_different_redacted_path_cannot_hide_content_conflict(tmp_path):
    store = ResearchPlanStore(tmp_path)
    store.write(_plan())
    changed = _plan()
    changed["steps"][0]["arguments"]["remote_workdir"] = "/different/job"
    with pytest.raises(ResearchPlanStoreError, match="research_plan_content_conflict"):
        store.write(changed)


@pytest.mark.parametrize(
    "data,error", [("{", "research_plan_invalid"), ("x" * 2_000_001, "research_plan_too_large")]
)
def test_invalid_or_oversized_record_is_rejected(tmp_path, data, error):
    store = ResearchPlanStore(tmp_path)
    path = store.write(_plan())
    path.write_text(data)
    with pytest.raises(ResearchPlanStoreError, match=error):
        store.read(_plan()["plan_id"])
