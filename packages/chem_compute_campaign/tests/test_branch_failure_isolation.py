from __future__ import annotations

import copy

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    AutonomousRunReceipt,
    AutonomousToolStep,
    build_autonomous_research_plan,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)


def request():
    req = AutonomousResearchRequest(
        research_question="Run classical molecular dynamics with GROMACS",
        materials=[f"case-{i}/short.tpr" for i in range(1, 4)],
        available_resources={
            "project_root": "/project",
            "target": "test",
            "task_id": "replicas",
            "remote_workdir": "/remote/md",
            "max_concurrent_tasks": 2,
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
            "analysis_kind": "energy",
            "analysis_source_path": "short.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
        },
        execute_requested=True,
    )
    return req.model_copy(update={"steps": build_autonomous_research_plan(req).steps})


def observation(task, state, *, confirmed=True, job_id=None):
    return {
        "status": "ok",
        "details": {
            "scheduler_terminal_confirmed": confirmed,
            "scheduler": {"status": state, "job_id": job_id or f"job-{task}"},
        },
    }


def runner(states, calls):
    def invoke(tool, args):
        stage = tool.rsplit("_", 1)[-1]
        task = args["task_id"]
        calls.append((stage, task))
        if stage == "status":
            return states[task]
        if stage == "submit":
            return {"status": "submitted", "job_id": f"job-{task}"}
        return {"status": "collected" if stage == "collect" else "ok"}

    return invoke


def test_failed_branch_keeps_other_wait_and_releases_only_its_resource_lane():
    req = request()
    calls = []
    states = {
        "replicas-1": observation("replicas-1", "failed"),
        "replicas-2": observation("replicas-2", "running", confirmed=False),
        "replicas-3": observation("replicas-3", "running", confirmed=False),
    }
    invoke = runner(states, calls)
    first = orchestrate_autonomous_research(req, invoke)
    assert first.status == "waiting"
    assert first.failed_steps == ["monitor-1"]
    assert first.skipped_steps == ["collect-1", "analyze-1"]
    assert first.waiting_stages == ["monitor-2", "monitor-3"]
    assert first.needs_user_intervention and first.needs_continuation
    assert ("submit", "replicas-3") in calls
    assert ("collect", "replicas-1") not in calls
    calls.clear()
    states.update({task: observation(task, "completed") for task in states})
    # Serialization simulates a newly started process using a saved receipt.
    saved = AutonomousRunReceipt.model_validate_json(first.model_dump_json())
    final = continue_autonomous_research(req, saved, invoke)
    assert final.status == "partial_failed"
    assert final.failed_steps == ["monitor-1"]
    assert not final.needs_continuation and final.resume_token is None
    assert all(task != "replicas-1" and stage != "submit" for stage, task in calls)
    assert len([stage for stage, _ in calls if stage == "analyze"]) == 2
    assert "step_failed" in final.blockers


def test_failed_preparation_does_not_block_other_preparations_or_resource_lane():
    req = request()
    calls = []
    base = runner(
        {f"replicas-{i}": observation(f"replicas-{i}", "completed") for i in range(1, 4)}, calls
    )

    def invoke(tool, args):
        if tool.endswith("prepare") and args["task_id"] == "replicas-1":
            calls.append(("prepare", "replicas-1"))
            return {"status": "blocked", "blockers": ["input_invalid"]}
        return base(tool, args)

    final = orchestrate_autonomous_research(req, invoke)
    assert final.status == "partial_failed"
    assert final.failed_steps == ["prepare-1"]
    assert ("submit", "replicas-1") not in calls
    assert {("analyze", "replicas-2"), ("analyze", "replicas-3")} <= set(calls)
    assert "input_invalid" in final.blockers


@pytest.mark.parametrize("confirmed", [False, True])
def test_skipped_middle_branch_preserves_prior_resource_condition(confirmed):
    req = request()
    req = req.model_copy(
        update={"materials": [f"case-{i}/short.tpr" for i in range(1, 6)], "steps": []}
    )
    req = req.model_copy(update={"steps": build_autonomous_research_plan(req).steps})
    calls = []
    states = {f"replicas-{i}": observation(f"replicas-{i}", "completed") for i in range(1, 6)}
    states["replicas-1"] = observation("replicas-1", "failed", confirmed=confirmed)
    base = runner(states, calls)

    def invoke(tool, args):
        if tool.endswith("prepare") and args["task_id"] == "replicas-3":
            calls.append(("prepare", "replicas-3"))
            return {"status": "blocked", "blockers": ["input_invalid"]}
        return base(tool, args)

    final = orchestrate_autonomous_research(req, invoke)
    assert final.status == "partial_failed"
    assert ("submit", "replicas-3") not in calls
    assert (("submit", "replicas-5") in calls) is confirmed


@pytest.mark.parametrize(
    "failure", ["submit_exception", "query_exception", "unconfirmed", "wrong_job", "missing_job"]
)
def test_uncertain_remote_outcome_does_not_release_slot_or_retry_submit(failure):
    req = request()
    calls = []
    states = {
        f"replicas-{i}": observation(f"replicas-{i}", "running", confirmed=False)
        for i in range(1, 4)
    }
    states["replicas-1"] = observation("replicas-1", "failed", confirmed=failure != "unconfirmed")
    if failure == "wrong_job":
        states["replicas-1"]["details"]["scheduler"]["job_id"] = "different-job"
    elif failure == "missing_job":
        del states["replicas-1"]["details"]["scheduler"]["job_id"]
    base = runner(states, calls)

    def invoke(tool, args):
        if args["task_id"] == "replicas-1" and (
            (tool.endswith("submit") and failure == "submit_exception")
            or (tool.endswith("status") and failure == "query_exception")
        ):
            calls.append((tool.rsplit("_", 1)[-1], args["task_id"]))
            raise ConnectionError("response lost")
        return base(tool, args)

    first = orchestrate_autonomous_research(req, invoke)
    assert first.status == "waiting"
    assert first.waiting_stages == ["monitor-2"]
    assert ("submit", "replicas-3") not in calls
    calls.clear()
    states["replicas-2"] = observation("replicas-2", "completed")
    final = continue_autonomous_research(req, first, invoke)
    assert final.status == "partial_failed"
    assert ("submit", "replicas-3") not in calls
    assert all(stage != "submit" for stage, _ in calls)
    assert "submit-3" in final.skipped_steps


@pytest.mark.parametrize(
    "mutation", ["unknown", "cycle", "self", "duplicate", "not_monitor", "not_submit_parent"]
)
def test_terminal_resource_edges_are_validated(mutation):
    rows = [
        {"step_id": "submit", "tool_name": "chem_compute_project_submit", "stage_kind": "submit"},
        {
            "step_id": "monitor",
            "tool_name": "chem_compute_project_status",
            "stage_kind": "monitor",
            "depends_on": ["submit"],
        },
        {
            "step_id": "next",
            "tool_name": "chem_compute_project_submit",
            "stage_kind": "submit",
            "after_terminal": ["monitor"],
        },
    ]
    if mutation == "unknown":
        rows[-1]["after_terminal"] = ["absent"]
    elif mutation == "cycle":
        rows[0]["depends_on"] = ["next"]
    elif mutation == "self":
        rows[-1]["after_terminal"] = ["next"]
    elif mutation == "duplicate":
        rows[-1]["after_terminal"] *= 2
    elif mutation == "not_monitor":
        rows[-1]["after_terminal"] = ["submit"]
    else:
        rows[0]["stage_kind"] = "prepare"
    with pytest.raises(ValueError):
        AutonomousResearchRequest(
            research_question="test",
            available_resources={"target": "test"},
            steps=[AutonomousToolStep(**row) for row in rows],
        )


@pytest.mark.parametrize(
    "corruption",
    ["fake_skip", "failed_as_success", "resource_proof", "omit_failure", "skip_reason"],
)
def test_continuation_rejects_inconsistent_failure_or_resource_history(corruption):
    req = request()
    states = {
        f"replicas-{i}": observation(f"replicas-{i}", "running", confirmed=False)
        for i in range(1, 4)
    }
    states["replicas-1"] = observation("replicas-1", "failed")
    first = orchestrate_autonomous_research(req, runner(states, []))
    raw = copy.deepcopy(first.model_dump())
    by_id = {step["step_id"]: step for step in raw["completed_steps"]}
    if corruption == "fake_skip":
        by_id["submit-3"]["status"] = "skipped"
        by_id["submit-3"]["result"] = {
            "status": "skipped",
            "blocked_by": ["prepare-3"],
            "reason": "upstream_unsuccessful",
        }
    elif corruption == "failed_as_success":
        by_id["monitor-1"]["status"] = "ok"
    elif corruption == "resource_proof":
        by_id["monitor-1"]["result"]["details"]["scheduler"]["job_id"] = "wrong-job"
    elif corruption == "omit_failure":
        raw["failed_steps"] = []
    else:
        by_id["collect-1"]["result"]["blocked_by"] = ["submit-1"]
    calls = []
    final = continue_autonomous_research(
        req, AutonomousRunReceipt.model_validate(raw), runner(states, calls)
    )
    assert final.status == "blocked"
    assert "research_receipt_not_resumable" in final.blockers
    assert calls == []


def test_later_parent_failure_does_not_invalidate_an_already_skipped_join():
    steps = [
        AutonomousToolStep(
            step_id=key,
            tool_name="chem_compute_project_status",
            stage_kind="monitor",
            arguments={"key": key},
        )
        for key in ("a", "b", "c")
    ]
    steps.append(
        AutonomousToolStep(
            step_id="join", tool_name="chem_compute_project_analyze", depends_on=["a", "b"]
        )
    )
    req = AutonomousResearchRequest(
        research_question="test",
        available_resources={"target": "test"},
        steps=steps,
        execute_requested=True,
    )
    states = {"a": "failed", "b": "running", "c": "running"}

    def invoke(tool, args):
        assert tool.endswith("status"), "failed join must never execute"
        return {"status": states[args["key"]]}

    first = orchestrate_autonomous_research(req, invoke)
    assert first.status == "waiting" and first.skipped_steps == ["join"]
    states["b"] = "failed"
    second = continue_autonomous_research(req, first, invoke)
    assert second.status == "waiting" and second.failed_steps == ["a", "b"]
    states["c"] = "completed"
    final = continue_autonomous_research(req, second, invoke)
    assert final.status == "partial_failed"
    assert final.skipped_steps == ["join"]
