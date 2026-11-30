"""Continuity acceptance uses temporary projects and never dispatches chemistry."""

# ruff: noqa: RUF001 -- User punctuation must survive the canonical round trip.
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_ops.research_plan_store import (
    MAX_GOAL_BYTES,
    ResearchPlanStore,
    ResearchPlanStoreError,
)

pytest_plugins = ["test_daily_project_flow"]

GOAL_A = (
    "证明ED-Zn-1催化剂相比对比催化剂Ni能够稳定苯乙基自由基中间体状态，"
    "使其与环己基自由基产生速率相匹配最终实现高产率的交叉偶联；"
    "检验自由基形成、供给、消耗与竞争路径，允许证据反对初始解释。"
    " Compare both catalysts under the same conditions and preserve all unanswered questions."
)
GOAL_B = "对比Zn Fe Ni Pb Cu Sn Al 的金属箔对底物的吸附以及脱卤性能，以及加入 Zn Ni的脱卤到偶联的整个路径计算"


def manifest_a():
    return {
        "comparisons": ["ED-Zn-1", "Ni"],
        "causal_relationships": [
            "苯乙基自由基稳定性 -> 环己基自由基供给/消耗 -> 交叉偶联与竞争路径 -> 高产率机理解释"
        ],
        "branches": [
            {
                "branch_ref": name,
                "research_question_ref": "question." + name,
                "question": question,
                "depth": "mechanism",
                "required": True,
            }
            for name, question in [
                ("stability", "比较苯乙基自由基稳定性"),
                ("supply", "环己基自由基形成、供给和消耗"),
                ("competition", "交叉偶联与竞争去向"),
                ("yield", "高产率机理解释"),
            ]
        ],
        "uncovered_scope": ["自由基供给/消耗的动力学与竞争路径尚未由局部能力覆盖"],
        "blocking_unknowns": ["ED-Zn-1结构、底物身份、电子态、溶剂及实验条件缺失"],
        "exclusions": [],
    }


def manifest_b():
    return {
        "branches": [
            {
                "branch_ref": "screen",
                "research_question_ref": "question.screen",
                "question": "七金属吸附和脱卤比较",
                "materials": ["Zn", "Fe", "Ni", "Pb", "Cu", "Sn", "Al"],
                "depth": "screening",
                "required": True,
            },
            {
                "branch_ref": "path",
                "research_question_ref": "question.path",
                "question": "Zn/Ni脱卤到偶联完整路径",
                "materials": ["Zn", "Ni"],
                "depth": "full_path",
                "required": True,
            },
        ],
        "uncovered_scope": ["脱卤和偶联路径不能被吸附路线替代"],
        "blocking_unknowns": ["晶面、结构、底物和条件待确认"],
    }


def capture(root, goal=GOAL_A, manifest=None):
    return load_chem_mcp_server().chem_compute_research_orchestrate(
        {
            "project_root": str(root),
            "research_question": goal,
            "available_resources": {"project_root": str(root)},
            "scope_manifest": manifest if manifest is not None else manifest_a(),
            "user_goal_summary": "比较催化剂并解释完整机理",
            "execute": False,
        }
    )


def test_long_goal_is_canonical_before_any_task(tmp_path):
    assert len(GOAL_A) > 160
    result = capture(tmp_path)
    objective_ref = result["objective_ref"]
    objective = ResearchPlanStore(tmp_path).read_objective(objective_ref)
    assert objective["user_goal_text"] == GOAL_A
    assert objective["goal_revision"] == 1
    assert objective["active_plan_id"] == result["plan"]["plan_id"]
    assert objective["scope_manifest"] == manifest_a()


@pytest.mark.parametrize("goal,manifest", [(GOAL_A, manifest_a()), (GOAL_B, manifest_b())])
def test_route_classification_never_shrinks_scope(tmp_path, goal, manifest):
    result = capture(tmp_path, goal, manifest)
    plan = result["plan"]
    assert plan["scope_manifest"] == manifest
    assert plan["uncovered_scope"] == manifest["uncovered_scope"]
    assert plan["research_question"] == goal
    assert len(
        ResearchPlanStore(tmp_path).read_objective(result["objective_ref"])["branch_states"]
    ) == len(manifest["branches"])


def test_new_session_reads_only_explicit_objective_without_dispatch(tmp_path, monkeypatch):
    first = capture(tmp_path)
    second = capture(tmp_path, GOAL_B, manifest_b())
    monkeypatch.setattr(
        load_mcp_module("mcp_research_execution"),
        "invoke_mcp_tool",
        lambda *a, **k: pytest.fail("recovery dispatched a tool"),
    )
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    result = load_chem_mcp_server().chem_compute_research_list_plans(
        {
            "project_root": str(tmp_path),
            "objective_ref": first["objective_ref"],
        }
    )
    assert result["objective"]["user_goal_text"] == GOAL_A
    assert all(p["objective_ref"] == first["objective_ref"] for p in result["plans"])
    assert second["objective_ref"] != first["objective_ref"]
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_compact_keeps_objective_and_task_identity(project, monkeypatch):
    from chem_compute_ops.project_task_store import save_task_event

    server, args, _ = project
    goal = capture(args["project_root"])
    from chem_compute_ops.project_task_store import task_integrations_scope
    from project_background import sdk_monitor_thread_binding
    from project_host import mcp_task_integrations

    with (
        sdk_monitor_thread_binding("continuity-session"),
        task_integrations_scope(mcp_task_integrations()),
    ):
        save_task_event(
            {
                **args,
                "objective_ref": goal["objective_ref"],
                "branch_ref": "stability",
                "research_question_ref": "question.stability",
            },
            action="submit",
            result={"status": "submitted", "job_id": "123"},
        )
    response = server.build_tools("compute")["chem_compute_project_tasks"].handler(
        {**args, "view": "compact", "session_id": "continuity-session"}
    )
    context = response["hookSpecificOutput"]["additionalContext"]
    assert goal["objective_ref"] in context
    assert "user_goal_summary" in context and "branch_counts" in context
    assert args["task_id"] in context and "123" in context
    assert "observe_existing_jobs" in context
    assert GOAL_A not in json.dumps(response, ensure_ascii=False)


def test_goal_limit_is_utf8_bytes_and_never_truncates(tmp_path):
    store = ResearchPlanStore(tmp_path)
    text = "中" * (MAX_GOAL_BYTES // 3)
    objective = store.capture_objective(text)
    assert store.read_objective(objective["objective_ref"])["user_goal_text"] == text
    with pytest.raises(ResearchPlanStoreError, match="research_goal_too_large"):
        store.capture_objective(text + "中")
    assert len(store.list_objectives()) == 1


def test_user_revision_and_agent_scope_have_separate_history(tmp_path):
    first = capture(tmp_path)
    store = ResearchPlanStore(tmp_path)
    ref = first["objective_ref"]
    revised = store.update_objective(
        ref, user_goal_text=GOAL_A + " 本轮暂缓高产率解释。", source="user_message:revision-2"
    )
    assert revised["goal_revision"] == 2
    assert revised["goal_history"][0]["user_goal_text"] == GOAL_A
    assert revised["goal_history"][1]["source"] == "user_message:revision-2"
    before_text = revised["user_goal_text"]
    interpreted = store.update_objective(ref, scope_manifest=manifest_a())
    assert interpreted["user_goal_text"] == before_text
    assert interpreted["goal_revision"] == 2
    assert interpreted["scope_history"]


def test_defer_one_branch_preserves_other_branches_and_original_goal(tmp_path):
    goal = capture(tmp_path, GOAL_B, manifest_b())
    store = ResearchPlanStore(tmp_path)
    before = store.read_objective(goal["objective_ref"])
    result = load_chem_mcp_server().chem_compute_research_orchestrate(
        {
            "project_root": str(tmp_path),
            "objective_ref": goal["objective_ref"],
            "research_question": GOAL_B,
            "objective_update_only": True,
            "execute": False,
            "branch_updates": [
                {
                    "branch_ref": "path",
                    "research_question_ref": "question.path",
                    "status": "deferred",
                    "source": "user",
                    "reason": "本轮暂缓深入路径",
                }
            ],
        }
    )
    assert result["status"] == "saved"
    after = store.read_objective(goal["objective_ref"])
    assert after["branch_states"]["screen"] == before["branch_states"]["screen"]
    assert after["branch_states"]["path"]["status"] == "deferred"
    assert after["user_goal_text"] == before["user_goal_text"]
    assert after["scope_manifest"] == before["scope_manifest"]


@pytest.mark.parametrize(
    "action,result",
    [
        ("status", {"status": "completed", "scheduler_terminal_confirmed": True}),
        ("collect", {"status": "collected"}),
        ("analyze", {"status": "ok", "analysis_id": "analysis." + "a" * 64}),
        ("assess", {"status": "accepted", "scientific_qualification_passed": True}),
    ],
)
def test_local_result_links_only_its_question_and_cannot_close_objective(project, action, result):
    from chem_compute_ops.project_task_store import (
        latest_task,
        read_task_authority,
        save_task_event,
    )

    _, args, _ = project
    first = capture(args["project_root"])
    bound = {
        **args,
        "objective_ref": first["objective_ref"],
        "branch_ref": "stability",
        "research_question_ref": "question.stability",
    }
    reference = save_task_event(bound, action=action, result={**result, "job_id": "123"})
    task = latest_task(args)
    assert task["objective_ref"] == first["objective_ref"]
    assert "user_goal_text" not in json.dumps(read_task_authority(args), ensure_ascii=False)
    assert GOAL_A not in json.dumps(task, ensure_ascii=False)
    objective = ResearchPlanStore(args["project_root"]).read_objective(first["objective_ref"])
    evidence = objective["branch_states"]["stability"]["task_evidence"][args["task_id"]]
    assert evidence["record_ref"] == reference
    assert evidence["research_question_ref"] == "question.stability"
    assert objective["branch_states"]["supply"]["status"] == "pending"
    assert objective["branch_states"]["stability"]["status"] != "answered"
    assert objective["objective_status"] == "active"


def test_completion_requires_answers_user_deferrals_and_covered_scope(tmp_path):
    goal = capture(tmp_path, GOAL_B, manifest_b())
    store = ResearchPlanStore(tmp_path)
    ref = goal["objective_ref"]
    with pytest.raises(ResearchPlanStoreError, match="research_objective_unanswered_scope"):
        store.update_objective(ref, complete=True)
    updates = [
        {
            "branch_ref": "screen",
            "research_question_ref": "question.screen",
            "status": "answered",
            "evidence_refs": ["fixture:evidence"],
            "conclusion": "初始假设被反驳",
            "remaining_gaps": [],
        },
        {
            "branch_ref": "path",
            "research_question_ref": "question.path",
            "status": "deferred",
            "source": "user",
            "reason": "用户本轮暂缓深入研究",
        },
    ]
    store.update_objective(ref, branch_updates=updates)
    with pytest.raises(ResearchPlanStoreError, match="research_objective_unanswered_scope"):
        store.update_objective(ref, complete=True)
    scope = manifest_b()
    scope["uncovered_scope"] = []
    scope["blocking_unknowns"] = []
    completed = store.update_objective(ref, scope_manifest=scope, complete=True)
    assert completed["objective_status"] == "completed"
    reopened = store.update_objective(
        ref, user_goal_text=GOAL_B + " 补充新的比较条件。", source="user:next"
    )
    assert reopened["objective_status"] == "active"


def test_answer_and_deferral_require_explicit_evidence_and_user_reason(tmp_path):
    first = capture(tmp_path)
    store = ResearchPlanStore(tmp_path)
    base = {"branch_ref": "stability", "research_question_ref": "question.stability"}
    for update, reason in [
        (
            {"status": "answered", "conclusion": "assumed"},
            "research_branch_answer_requires_evidence",
        ),
        (
            {"status": "deferred", "source": "agent", "reason": "unsupported"},
            "research_branch_deferral_requires_user_reason",
        ),
    ]:
        with pytest.raises(ResearchPlanStoreError, match=reason):
            store.update_objective(first["objective_ref"], branch_updates=[{**base, **update}])


def test_overview_rebuilds_goals_gaps_tasks_and_preserves_human_instructions(project):
    from chem_compute_ops.project_layout import update_overview
    from chem_compute_ops.project_task_store import save_task_event

    _, args, _ = project
    first = capture(args["project_root"], GOAL_B, manifest_b())
    save_task_event(
        {
            **args,
            "objective_ref": first["objective_ref"],
            "branch_ref": "screen",
            "research_question_ref": "question.screen",
        },
        action="submit",
        result={"status": "submitted", "job_id": "123"},
    )
    path = Path(args["project_root"]) / "00_项目概览.md"
    human = "人工新指令：本轮只观察现有作业，后续先读取本段。\n"
    path.write_text(human, encoding="utf-8")
    update_overview(args)
    first_projection = path.read_text(encoding="utf-8")
    assert first_projection.startswith(human)
    for value in (
        first["objective_ref"],
        "screening",
        "full_path",
        "吸附和脱卤",
        "Zn/Ni脱卤到偶联",
        "条件待确认",
        "123",
    ):
        assert value in first_projection
    path.write_text(human, encoding="utf-8")
    update_overview(args)
    assert path.read_text(encoding="utf-8") == first_projection


def test_uncertain_submission_recovery_is_read_only_and_recommends_reconcile(project, monkeypatch):
    from chem_compute_ops.project_task_store import save_task_event

    server, args, _ = project
    first = capture(args["project_root"])
    save_task_event(
        {
            **args,
            "objective_ref": first["objective_ref"],
            "branch_ref": "stability",
            "research_question_ref": "question.stability",
        },
        action="submit",
        result={"status": "blocked", "submission_uncertain": True},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_research_execution"),
        "invoke_mcp_tool",
        lambda *a, **k: pytest.fail("restore attempted to submit"),
    )
    recovered = server.chem_compute_research_list_plans(
        {"project_root": args["project_root"], "objective_ref": first["objective_ref"]}
    )
    assert recovered["tasks"][0]["next_action"] == "reconcile"
    assert recovered["objective"]["objective_status"] == "active"


def test_old_records_are_legacy_unbound_and_not_fabricated(tmp_path):
    from chem_compute_ops.project_task_store import task_recovery_card

    store = ResearchPlanStore(tmp_path)
    plan_id = "research-plan.legacy12345"
    store.write({"plan_id": plan_id, "research_question": "Historical plan"})
    assert store.read(plan_id)["objective_binding"] == "legacy_unbound"
    assert store.list_objectives() == []
    assert task_recovery_card({"task_id": "legacy"})["objective_binding"] == "legacy_unbound"


def test_scope_cannot_silently_drop_a_branch(tmp_path):
    first = capture(tmp_path)
    scope = deepcopy(manifest_a())
    scope["branches"].pop()
    with pytest.raises(ResearchPlanStoreError, match="branch_removal"):
        ResearchPlanStore(tmp_path).update_objective(first["objective_ref"], scope_manifest=scope)


def test_capture_original_words_then_interpret_before_first_task(tmp_path):
    store = ResearchPlanStore(tmp_path)
    first = store.capture_objective(GOAL_A)
    saved = store.update_objective(first["objective_ref"], scope_manifest=manifest_a())
    assert saved["user_goal_text"] == GOAL_A
    assert set(saved["branch_states"]) == {"stability", "supply", "competition", "yield"}


def test_task_goal_limit_fails_explicitly_and_legacy_text_still_recovers():
    from chem_compute_ops.project_task_store import _safe_task_intent, task_recovery_card

    with pytest.raises(ValueError, match="task_intent_goal_too_long_use_research_objective"):
        _safe_task_intent({"goal": GOAL_A})
    assert task_recovery_card({"task_intent": {"goal": GOAL_A}})["goal"] == GOAL_A


def test_user_edit_inside_overview_machine_block_is_never_overwritten(project):
    from chem_compute_ops.project_layout import update_overview

    _, args, _ = project
    capture(args["project_root"])
    path = Path(args["project_root"]) / "00_项目概览.md"
    edited = path.read_text(encoding="utf-8").replace(
        "## 科研目标", "用户新指令：先暂缓深入研究。\n## 科研目标"
    )
    path.write_text(edited, encoding="utf-8")
    with pytest.raises(ValueError, match="human_revision_requires_sync"):
        update_overview(args)
    assert path.read_text(encoding="utf-8") == edited


def test_installed_daily_catalog_can_discover_canonical_objectives(monkeypatch):
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")
    tools = load_chem_mcp_server().build_tools("compute")
    assert {
        "chem_compute_research_list_plans",
        "chem_compute_research_orchestrate",
        "chem_compute_research_continue",
        "chem_compute_research_replan",
    } <= tools.keys()


def test_read_only_analysis_binds_to_its_question_without_copying_goal(tmp_path):
    first = capture(tmp_path)
    bind = load_mcp_module("mcp_research_context")._research_bind_task
    plan = first["plan"]
    arguments = {"task_id": "fixture-output", "branch_ref": "stability"}
    bound = bind(plan, "chem_compute_project_analyze", arguments)
    assert bound["objective_ref"] == first["objective_ref"]
    assert bound["research_question_ref"] == "question.stability"
    assert GOAL_A not in json.dumps(bound, ensure_ascii=False)
    with pytest.raises(ValueError, match="branch_binding_required"):
        bind(plan, "chem_compute_project_prepare", {"task_id": "unbound"})


def test_replanning_scope_keeps_objective_and_plan_lineage(tmp_path):
    first = capture(tmp_path)
    scope = manifest_a()
    scope["uncovered_scope"].append("新增证据审阅待办")
    second = load_chem_mcp_server().chem_compute_research_orchestrate(
        {
            "project_root": str(tmp_path),
            "objective_ref": first["objective_ref"],
            "research_question": GOAL_A,
            "scope_manifest": scope,
            "available_resources": {"project_root": str(tmp_path)},
            "execute": False,
        }
    )
    assert second["objective_ref"] == first["objective_ref"]
    assert second["plan"]["parent_plan_id"] == first["plan"]["plan_id"]
    assert second["plan"]["plan_id"] != first["plan"]["plan_id"]
    objective = ResearchPlanStore(tmp_path).read_objective(first["objective_ref"])
    assert len(objective["plan_refs"]) == 2
    assert objective["goal_revision"] == 1


def test_compact_retains_captured_goal_before_any_task(project):
    server, args, _ = project
    app = SimpleNamespace(request_context=SimpleNamespace(meta={"threadId": "goal-only.session"}))
    first = anyio.run(
        load_mcp_module("mcp_sdk_requests")._handle_sdk_call_tool,
        app,
        "compute",
        server.build_tools("compute"),
        "chem_compute_research_orchestrate",
        {
            "project_root": args["project_root"],
            "research_question": GOAL_A,
            "available_resources": {"project_root": args["project_root"]},
            "scope_manifest": manifest_a(),
            "execute": False,
        },
    ).structuredContent
    tool = server.build_tools("compute")["chem_compute_project_tasks"]
    response = tool.handler(
        {"project_root": args["project_root"], "view": "compact", "session_id": "goal-only.session"}
    )
    assert first["objective_ref"] in response["hookSpecificOutput"]["additionalContext"]
    assert "no_current_task" in response["hookSpecificOutput"]["additionalContext"]
