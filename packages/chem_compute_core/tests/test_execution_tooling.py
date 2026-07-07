from __future__ import annotations

from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[3]


def load_tool(script_name: str) -> Any:
    script_path = ROOT / "tools" / script_name
    assert script_path.exists(), f"{script_name} should exist"
    loader = SourceFileLoader(f"{script_name.replace('.', '_')}_for_tests", str(script_path))
    module = ModuleType(loader.name)
    module.__file__ = str(script_path)
    loader.exec_module(module)
    return cast(Any, module)


def test_ledger_generator_builds_reviewable_fragments() -> None:
    ledger = load_tool("update_execution_ledger.py")

    fragments = ledger.build_ledger_fragments(
        task_id="PROCESS-20260707",
        change_id="INIT-0133",
        evidence_id="TEST-0481",
        summary="Add closeout tooling",
        status="completed as process-only workflow hardening",
        operator="assistant",
        selected_reuse_path="Reuse existing tools and official Python/Git command behavior.",
        scope_boundary="No product behavior, real compute, remote mutation, or capability promotion.",
        validation="Focused tooling tests plus repository contracts.",
        command="python tools/closeout_check.py --json",
        environment="local Windows workspace + B-drive managed Python",
        result="pass",
        failures="none",
        notes="Draft fragments only; no ledger files were edited by the generator.",
        files_changed="tools/update_execution_ledger.py; tools/closeout_check.py",
        real_compute_impact="none",
        scientific_default_impact="none",
        ledger_updates="task/test/pr ledgers updated after review",
    )

    assert "DRAFT - review before pasting" in fragments["task_log"]
    assert "## PROCESS-20260707 Add closeout tooling" in fragments["task_log"]
    assert "| INIT-0133 | PROCESS-20260707 | Add closeout tooling |" in fragments["pr_ledger"]
    assert "| TEST-0481 | PROCESS-20260707 | `python tools/closeout_check.py --json` |" in fragments[
        "test_evidence"
    ]
    assert "capability promotion" in fragments["task_log"]


def test_closeout_check_summarizes_crlf_warnings_without_failure() -> None:
    closeout = load_tool("closeout_check.py")
    output = (
        "warning: in the working copy of 'docs/execution/TASK_LOG.md', "
        "CRLF will be replaced by LF the next time Git touches it\n"
    )

    summary = closeout.classify_diff_check(returncode=0, stdout="", stderr=output)

    assert summary["status"] == "pass_with_line_ending_warnings"
    assert summary["line_ending_warning_count"] == 1
    assert summary["error_lines"] == []


def test_closeout_check_keeps_real_diff_check_errors_actionable() -> None:
    closeout = load_tool("closeout_check.py")

    summary = closeout.classify_diff_check(
        returncode=2,
        stdout="packages/example.py:10: trailing whitespace.\n",
        stderr=(
            "warning: in the working copy of 'docs/execution/TASK_LOG.md', "
            "CRLF will be replaced by LF the next time Git touches it\n"
        ),
    )

    assert summary["status"] == "fail"
    assert summary["line_ending_warning_count"] == 1
    assert summary["error_lines"] == ["packages/example.py:10: trailing whitespace."]


def test_closeout_summary_marks_code_graph_metadata_lag_non_blocking() -> None:
    closeout = load_tool("closeout_check.py")

    summary = closeout.summarize_code_graph_update(
        {
            "status": "updated_no_indexed_changes",
            "graph_content_status": "checked_no_indexed_file_changes",
            "metadata_matches_git_head": False,
            "full_rebuild_required": False,
        }
    )

    assert summary["status"] == "metadata_lag_non_blocking"
    assert summary["blocking"] is False
    assert "full rebuild" in summary["message"]
