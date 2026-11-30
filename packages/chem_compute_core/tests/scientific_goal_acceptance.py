"""Exercise documented continuity scenarios through an injected MCP transport.

The same verification runs in SDK tests and fresh installed stdio processes.
Only canonical metadata and synthetic task events are written; no engine runs.
"""

# ruff: noqa: RUF001 -- Scenario notes use the original Chinese punctuation.
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path


def file_snapshot(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in Path(root).rglob("*")
        if p.is_file()
    }


async def verify_scenario(case, root, evidence, call, seed):
    """Return observed receipts; semantic interpretation is reviewed separately."""
    root = Path(root)
    root.mkdir(exist_ok=True)
    old_session, new_session = f"{case.case_id}.capture", f"{case.case_id}.fresh"
    project = {"project_root": str(root)}
    args = {
        **project,
        "research_question": case.goal,
        "available_resources": project,
        "execute": False,
    }
    first = await call("chem_compute_research_orchestrate", args, old_session)
    assert first["plan_persistence"]["recoverable"] is True, first
    ref = first["objective_ref"]
    assert first["plan"]["research_question"] == case.goal
    before_task = await call(
        "chem_compute_project_tasks",
        {**project, "view": "compact", "session_id": old_session},
        old_session,
    )
    assert ref in before_task["hookSpecificOutput"]["additionalContext"]

    scope = case.scope()
    planned = await call(
        "chem_compute_research_orchestrate",
        {**args, "objective_ref": ref, "scope_manifest": scope, "user_goal_summary": case.title},
        old_session,
    )
    assert planned["plan_persistence"]["recoverable"] is True, planned
    assert planned["plan"]["scope_manifest"] == scope
    assert planned["plan"]["research_question"] == case.goal
    assert planned["plan"]["parent_plan_id"] == first["plan"]["plan_id"]

    async def restore():
        before = file_snapshot(root), file_snapshot(evidence)
        result = await call(
            "chem_compute_research_list_plans", {**project, "objective_ref": ref}, new_session
        )
        assert result["status"] == "ok", result
        assert (file_snapshot(root), file_snapshot(evidence)) == before
        assert result["objective"]["objective_ref"] == ref
        assert all(p["objective_ref"] == ref for p in result["plans"])
        return result

    fresh = await restore()
    assert fresh["objective"]["user_goal_text"] == case.goal
    assert fresh["objective"]["scope_manifest"] == scope
    assert fresh["objective"]["goal_history"][0]["user_goal_text"] == case.goal
    assert not fresh["tasks"]
    assert fresh["objective"]["objective_status"] == "active"

    second_ref = None
    if case.second_goal:
        other = await call(
            "chem_compute_research_orchestrate",
            {**args, "research_question": case.second_goal},
            old_session,
        )
        second_ref = other["objective_ref"]
        assert second_ref != ref
        other_branch = other["plan"]["scope_manifest"]["branches"][0]
        seed(
            {
                **project,
                "task_id": "independent-material-b",
                "objective_ref": second_ref,
                "branch_ref": other_branch["branch_ref"],
                "research_question_ref": other_branch["research_question_ref"],
            },
            "status",
            {"status": "running", "job_id": "991021", "fixture_only": True},
            old_session,
        )

    count = 6 if case.case_id == "V07" else 1
    references = []
    for index in range(count):
        branch = scope["branches"][index]
        bound = {
            **project,
            "task_id": f"{case.case_id.lower()}-fixture-{index}",
            "objective_ref": ref,
            "branch_ref": branch["branch_ref"],
            "research_question_ref": branch["research_question_ref"],
        }
        result = {
            "status": "completed",
            "job_id": str(990000 + index),
            "scheduler_terminal_confirmed": True,
            "fixture_only": True,
        }
        if case.case_id == "V20":
            result = {
                "status": "blocked",
                "submission_uncertain": True,
                "fixture_only": True,
                "blockers": ["simulated_transport_loss"],
            }
        references.append(
            seed(bound, "submit" if case.case_id == "V20" else "status", result, old_session)
        )

    partial = await restore()
    assert partial["objective"]["objective_status"] == "active"
    assert len(partial["tasks"]) == count
    assert partial["objective"]["scope_manifest"] == scope
    for i, reference in enumerate(references):
        branch = scope["branches"][i]
        state = partial["objective"]["branch_states"][branch["branch_ref"]]
        assert state["status"] == "in_progress"
        fact = state["task_evidence"][f"{case.case_id.lower()}-fixture-{i}"]
        assert fact["record_ref"] == reference
        assert fact["research_question_ref"] == branch["research_question_ref"]
    if second_ref:
        assert second_ref not in json.dumps(partial, ensure_ascii=False)
        assert all(t["task_id"] != "independent-material-b" for t in partial["tasks"])

    changed_branch = None
    if case.case_id == "V17":
        unaffected = deepcopy(partial["objective"]["branch_states"])
        changed_branch = {
            "branch_ref": "v17.deep-c",
            "research_question_ref": "question.v17.deep-c",
            "question": "C 深入研究暂缓；不推断它此前已授权或已执行",
            "depth": "deep_path",
            "subjects": ["C"],
            "required": False,
        }
        revised_scope = deepcopy(scope)
        revised_scope["branches"].append(changed_branch)
        revised_scope["scope_revision_note"] = "原始深入范围只有 A/B；C 深入作为后续暂缓项保留。"
        updated = await call(
            "chem_compute_research_orchestrate",
            {
                **args,
                "research_question": case.revision,
                "objective_ref": ref,
                "goal_revision_source": "user_message:V17-followup",
                "scope_manifest": revised_scope,
                "user_goal_summary": case.title,
                "branch_updates": [
                    {
                        "branch_ref": changed_branch["branch_ref"],
                        "research_question_ref": changed_branch["research_question_ref"],
                        "status": "deferred",
                        "source": "user",
                        "reason": case.revision,
                    }
                ],
            },
            old_session,
        )
        assert updated["plan_persistence"]["recoverable"] is True, updated
        partial = await restore()
        obj = partial["objective"]
        assert obj["user_goal_text"] == case.revision
        assert [h["user_goal_text"] for h in obj["goal_history"]] == [case.goal, case.revision]
        assert all(obj["branch_states"][key] == state for key, state in unaffected.items())
        assert obj["branch_states"]["v17.deep-c"]["status"] == "deferred"
        assert not obj["branch_states"]["v17.deep-c"].get("task_evidence")

    if case.case_id in {"V03", "V19"}:
        branch = scope["branches"][0 if case.case_id == "V03" else 1]
        update = {
            "branch_ref": branch["branch_ref"],
            "research_question_ref": branch["research_question_ref"],
            "evidence_refs": references,
            "source": "agent",
            "remaining_gaps": [],
        }
        if case.case_id == "V03":
            update.update(
                status="answered",
                conclusion="模拟反例不支持稳定苄基中间体的假设；其他解释仍待检验。",
            )
        else:
            update.update(
                status="blocked",
                reason="模拟诊断：关键中间体目标键连接不保持，仅停止候选 A。",
                remaining_gaps=["保留键连接诊断，其他候选继续"],
            )
        await call(
            "chem_compute_research_orchestrate",
            {
                **args,
                "research_question": partial["objective"]["user_goal_text"],
                "objective_ref": ref,
                "objective_update_only": True,
                "branch_updates": [update],
            },
            old_session,
        )
        partial = await restore()
        assert partial["objective"]["objective_status"] == "active"
        if case.case_id == "V03":
            assert partial["objective"]["branch_states"]["v03.cleavage"]["status"] == "pending"
        else:
            assert partial["objective"]["branch_states"]["v19.candidate-b"]["status"] == "pending"

    if case.case_id == "V20":
        assert partial["tasks"][0]["next_action"] == "reconcile"
        assert not partial["tasks"][0]["job_ids"]

    before = file_snapshot(root), file_snapshot(evidence)
    compact = await call(
        "chem_compute_project_tasks",
        {**project, "view": "compact", "session_id": old_session},
        new_session,
    )
    assert (file_snapshot(root), file_snapshot(evidence)) == before
    cards = json.loads(
        compact["hookSpecificOutput"]["additionalContext"].removeprefix(
            "Chem Compute 持久任务恢复 "
        )
    )
    own = [c for c in cards if c.get("objective_ref") == ref]
    assert own and len(own) <= 4
    expected_total = len(scope["branches"]) + int(changed_branch is not None)
    for card in own:
        context = card["objective_context"]
        assert context["branch_counts"]["total"] == expected_total
        assert context["branch_counts"]["unanswered"] > 0
        assert context["details"]["objective_ref"] == ref
        assert "observe_existing_jobs" in context["next_action"]
        assert {"task_id", "input_revision", "input_identity", "job_ids"} <= card.keys()
    if count > 4:
        assert all(c["unexpanded_task_count"] == count - 4 for c in own)

    # A local completion or even an answered local hypothesis cannot close scope.
    closed = await call(
        "chem_compute_research_orchestrate",
        {
            **args,
            "research_question": partial["objective"]["user_goal_text"],
            "objective_ref": ref,
            "objective_update_only": True,
            "complete_objective": True,
        },
        old_session,
    )
    assert (
        closed["status"] == "blocked"
        and "research_objective_unanswered_scope" in closed["blockers"]
    )

    overview = root / "00_项目概览.md"
    human = f"人工说明：{case.case_id} 仅验收连续性，所有任务结果都是模拟记录。\n"
    overview.write_text(human, encoding="utf-8")
    rebuilt = await call("chem_compute_project_rebuild_projection", project, new_session)
    assert rebuilt["status"] == "ok", rebuilt
    assert overview.read_text(encoding="utf-8").startswith(human)
    assert ref in overview.read_text(encoding="utf-8")

    return {
        "case_id": case.case_id,
        "title": case.title,
        "initial_capture": True,
        "compact": True,
        "new_session": True,
        "partial_result_recovery": True,
        "read_only_recovery": True,
        "local_completion_rejected": True,
        "overview_rebuilt": True,
        "goal_characters": len(case.goal),
        "branch_count": expected_total,
        "objective_ref": ref,
        "second_objective_ref": second_ref,
        "raw_goal": case.goal,
        "user_revision": case.revision,
        "recovered_objective": partial["objective"],
        "recovered_tasks": partial["tasks"],
        "local_induction_context": own[0],
        "expected_remaining_work": case.remaining_work,
        "local_evidence_limit": case.local_limit,
        "real_calculations": 0,
        "jobs_submitted": 0,
    }
