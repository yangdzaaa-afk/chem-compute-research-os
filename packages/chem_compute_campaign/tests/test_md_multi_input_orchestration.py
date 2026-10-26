from __future__ import annotations

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    build_autonomous_research_plan,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)


def md_request(**overrides):
    return AutonomousResearchRequest(
        research_question="Run classical molecular dynamics with GROMACS",
        materials=["a/short.tpr", "b/short.tpr", "c/other.tpr"],
        available_resources={
            "project_root": "/project",
            "task_id": "replicas",
            "target": "test-cluster",
            "remote_workdir": "/remote/md",
            "run_id": "declared-run",
            "deffnm": "short",
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
            "analysis_kind": "energy",
            "analysis_source_path": "short.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            **overrides,
        },
        execute_requested=True,
    )


def test_multiple_inputs_use_distinct_directories_and_stable_run_identities():
    request = md_request(max_concurrent_tasks=2)
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 15
    by_id = {step.step_id: step for step in plan.steps}
    assert by_id["prepare-1"].depends_on == []
    assert by_id["prepare-2"].depends_on == []
    assert by_id["prepare-3"].depends_on == []
    assert by_id["submit-1"].depends_on == ["prepare-1"]
    assert by_id["submit-3"].depends_on == ["prepare-3"]
    assert by_id["submit-3"].after_terminal == ["monitor-1"]
    assert [step.step_id for step in plan.steps[:3]] == ["prepare-1", "prepare-2", "prepare-3"]
    for index, (directory, tpr) in enumerate(
        (("a", "short.tpr"), ("b", "short.tpr"), ("c", "other.tpr")), 1
    ):
        for stage in ("prepare", "submit", "monitor", "collect", "analyze"):
            args = by_id[f"{stage}-{index}"].arguments
            assert args["task_id"] == f"replicas-{index}"
            assert args["run_id"] == f"declared-run-{index}"
            assert args["tpr_path"] == tpr
            if stage == "prepare":
                assert args["remote_workdir"] == f"/remote/md/{directory}"
            else:
                assert "remote_workdir" not in args
        assert by_id[f"analyze-{index}"].arguments["analysis_source_path"] == "short.edr"
    assert build_autonomous_research_plan(request) == plan


@pytest.mark.parametrize("concurrency", [None, 1, 2, 3, 10])
def test_concurrency_slots_do_not_repeat_submissions_or_completed_analysis(concurrency):
    request = md_request(**({} if concurrency is None else {"max_concurrent_tasks": concurrency}))
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready", plan.needs_information
    request = request.model_copy(update={"steps": plan.steps})
    calls, active, done = [], set(), set()
    limit = concurrency or 1

    def invoke(tool, args):
        stage = tool.rsplit("_", 1)[-1]
        task = args["task_id"]
        calls.append((stage, task))
        if stage == "submit":
            assert (stage, task) not in calls[:-1]
            active.add(task)
            assert len(active) <= limit
            return {"status": "submitted", "job_id": f"job-{task}"}
        if stage == "status":
            return {
                "status": "completed" if task in done else "running",
                "job_id": f"job-{task}",
                "scheduler_terminal_confirmed": task in done,
            }
        return {"status": "collected" if stage == "collect" else "ok"}

    receipt = orchestrate_autonomous_research(request, invoke, plan_id=plan.plan_id)
    assert receipt.status == "waiting"
    assert len(active) == min(limit, 3)
    while receipt.status == "waiting":
        task = sorted(active)[-1]  # Complete out of input order when concurrency allows.
        active.remove(task)
        done.add(task)
        receipt = continue_autonomous_research(request, receipt, invoke)
    assert receipt.status == "completed"
    assert len([call for call in calls if call[0] == "submit"]) == 3
    assert len([call for call in calls if call[0] == "analyze"]) == 3


@pytest.mark.parametrize(
    ("materials", "overrides", "blocker"),
    [
        (["a.tpr", "b.tpr"], {}, "md_independent_workdirs_required"),
        (["a/x.tpr", "a/y.tpr"], {}, "md_independent_workdirs_required"),
        (["a/x.tpr", "/remote/md/a/x.tpr"], {}, "md_independent_workdirs_required"),
        (["../a/x.tpr", "b/x.tpr"], {}, "md_input_path_invalid"),
        (["/outside/a.tpr", "b/x.tpr"], {}, "md_input_path_outside_workdir"),
        (["a/x.tpr", "b/x.gro"], {}, "md_prepared_tpr_required"),
        (["a/x.tpr", "b\\x.tpr"], {}, "md_input_path_invalid"),
        (["a/x.tpr", "b/\nx.tpr"], {}, "md_input_path_invalid"),
        (["a/x.tpr", "b/x.tpr"], {"remote_workdir": "relative"}, "md_remote_workdir_invalid"),
        (
            ["a/x.tpr", "b/x.tpr"],
            {"analysis_source_path": "/remote/md/a/short.edr"},
            "md_branch_analysis_path_invalid",
        ),
        (
            ["a/x.tpr", "b/x.tpr"],
            {"analysis_source_path": "../short.edr"},
            "md_branch_analysis_path_invalid",
        ),
        (
            ["a/x.tpr", "b/x.tpr"],
            {"analysis_index_path": "/shared/index.ndx"},
            "md_branch_analysis_path_invalid",
        ),
        (["a/x.tpr", "b/x.tpr"], {"max_concurrent_tasks": 0}, "md_max_concurrent_tasks_invalid"),
        (["a/x.tpr", "b/x.tpr"], {"max_concurrent_tasks": True}, "md_max_concurrent_tasks_invalid"),
        (["a/x.tpr", "b/x.tpr"], {"max_concurrent_tasks": "2"}, "md_max_concurrent_tasks_invalid"),
    ],
)
def test_unsafe_or_ambiguous_multi_input_plan_has_no_executable_steps(
    materials, overrides, blocker
):
    request = md_request(**overrides).model_copy(update={"materials": materials})
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "needs_information"
    assert blocker in plan.needs_information
    assert plan.steps == []


def test_absolute_and_relative_handles_resolve_without_local_path_semantics():
    request = md_request().model_copy(update={"materials": ["/remote/md/a/x.tpr", "b/x.tpr"]})
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready", plan.needs_information
    assert plan.steps[0].arguments["remote_workdir"] == "/remote/md/a"
    assert (
        next(step for step in plan.steps if step.step_id == "prepare-2").arguments["remote_workdir"]
        == "/remote/md/b"
    )


def test_multiple_prepared_inputs_without_analysis_do_not_invent_an_observable():
    request = md_request()
    scope = {k: v for k, v in request.available_resources.items() if not k.startswith("analysis_")}
    plan = build_autonomous_research_plan(request.model_copy(update={"available_resources": scope}))
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 12
    assert not any(step.stage_kind == "analyze" for step in plan.steps)
    assert "单个" not in plan.automatic_boundary
