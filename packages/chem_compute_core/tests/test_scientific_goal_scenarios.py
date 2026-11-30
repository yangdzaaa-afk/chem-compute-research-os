"""All V01-V24 cases use the public SDK and actual canonical task/plan stores."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_ops.project_task_store import (
    TaskIntegrations,
    save_task_event,
    task_integrations_scope,
)
from scientific_goal_acceptance import verify_scenario
from scientific_goal_scenarios import SCENARIOS


def test_fixtures_preserve_every_documented_original_and_followup():
    document = Path(__file__).resolve().parents[3] / "docs/SCIENTIFIC_GOAL_CONTINUITY_PLAN.md"
    text = document.read_text(encoding="utf-8")
    sections = re.split(r"\*\*(V\d{2})\uff1a(.+?)\*\*", text)
    originals = {
        sections[i]: re.findall(r"^> (.+)$", sections[i + 2], re.MULTILINE)
        for i in range(1, len(sections), 3)
    }
    assert len(SCENARIOS) == len(originals) == 24
    for case in SCENARIOS:
        assert originals[case.case_id] == [
            g for g in (case.goal, case.revision, case.second_goal) if g
        ]


@pytest.mark.parametrize("case", SCENARIOS, ids=lambda case: case.case_id)
def test_four_round_continuity_and_local_induction(case, tmp_path, monkeypatch):
    root, evidence = tmp_path / "project", tmp_path / "evidence"
    root.mkdir()
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")
    server = load_chem_mcp_server()
    tools = server.build_tools("compute")
    calls = []
    monkeypatch.setattr(
        load_mcp_module("mcp_research_execution"),
        "invoke_mcp_tool",
        lambda *a, **k: pytest.fail("continuity acceptance dispatched a scientific tool"),
    )

    async def call(name, arguments, session):
        assert name in {
            "chem_compute_research_orchestrate",
            "chem_compute_research_list_plans",
            "chem_compute_project_tasks",
            "chem_compute_project_rebuild_projection",
        }
        assert arguments.get("execute") is not True
        calls.append(name)
        app = SimpleNamespace(request_context=SimpleNamespace(meta={"threadId": session}))
        result = await load_mcp_module("mcp_sdk_requests")._handle_sdk_call_tool(
            app, "compute", tools, name, arguments
        )
        assert not result.isError, result
        return result.structuredContent

    def seed(arguments, action, result, session):
        with task_integrations_scope(TaskIntegrations(thread_identity=lambda: session)):
            return save_task_event(arguments, action=action, result=result)

    report = anyio.run(verify_scenario, case, root, evidence, call, seed)
    report["transport"] = "source_sdk"
    report["tool_calls"] = calls
    output = os.environ.get("CHEM_COMPUTE_CONTINUITY_REPORT_DIR")
    if output:
        destination = Path(output).resolve()
        assert not destination.is_relative_to(Path(__file__).resolve().parents[3])
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{case.case_id}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
