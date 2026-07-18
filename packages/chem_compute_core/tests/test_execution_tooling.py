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
    assert (
        "| TEST-0481 | PROCESS-20260707 | `python tools/closeout_check.py --json` |"
        in fragments["test_evidence"]
    )
    assert "capability promotion" in fragments["task_log"]


def test_check_text_files_blocks_literal_backtick_n_in_docs(tmp_path: Path) -> None:
    checker = load_tool("check_text_files.py")
    document = tmp_path / "README.md"
    document.write_bytes(b"# Title`nBody\n")

    failures = checker.check_file(document)

    assert failures == [f"{document}: literal `n sequence in documentation text"]


def test_check_text_files_allows_markdown_code_spans_starting_with_n(tmp_path: Path) -> None:
    checker = load_tool("check_text_files.py")
    document = tmp_path / "README.md"
    document.write_bytes(
        b"Payload includes `nodes`, `node_class`, and `normal_termination=true`.\n"
    )

    failures = checker.check_file(document)

    assert failures == []


def test_check_text_files_rejects_crlf_except_windows_scripts(tmp_path: Path) -> None:
    checker = load_tool("check_text_files.py")
    python_file = tmp_path / "module.py"
    powershell_file = tmp_path / "build.ps1"
    python_file.write_bytes(b"print('ok')\r\n")
    powershell_file.write_bytes(b"Write-Host ok\r\n")

    python_failures = checker.check_file(python_file)
    powershell_failures = checker.check_file(powershell_file)

    assert python_failures == [f"{python_file}: CRLF line endings are not allowed; use LF"]
    assert powershell_failures == []


def test_closeout_check_treats_crlf_warnings_as_failure() -> None:
    closeout = load_tool("closeout_check.py")
    output = (
        "warning: in the working copy of 'docs/execution/TASK_LOG.md', "
        "CRLF will be replaced by LF the next time Git touches it\n"
    )

    summary = closeout.classify_diff_check(returncode=0, stdout="", stderr=output)

    assert summary["status"] == "fail"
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


def test_powershell_safety_rejects_statement_foreach_pipeline() -> None:
    checker = load_tool("check_powershell_safety.py")
    source = "$rows = foreach ($item in $items) { if ($item) { $item } } | ConvertTo-Json\n"

    findings = checker.find_invalid_foreach_pipelines(source)

    assert len(findings) == 1
    assert findings[0].line == 1
    assert "assign it first" in findings[0].message


def test_powershell_safety_allows_materialized_and_pipeline_native_forms() -> None:
    checker = load_tool("check_powershell_safety.py")
    source = (
        "$rows = @(foreach ($item in $items) { $item })\n"
        "$rows | ForEach-Object { $_ } | ConvertTo-Json\n"
        "# foreach ($item in $items) { $item } | ConvertTo-Json\n"
        "$text = 'foreach ($item in $items) { $item } | ConvertTo-Json'\n"
    )

    assert checker.find_invalid_foreach_pipelines(source) == []
