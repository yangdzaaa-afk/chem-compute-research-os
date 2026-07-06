from __future__ import annotations

import os
import sys
import time
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[3]


def load_start_task_context() -> Any:
    script_path = ROOT / "tools" / "start_task_context.py"
    loader = SourceFileLoader("start_task_context_for_tests", str(script_path))
    module = ModuleType(loader.name)
    module.__file__ = str(script_path)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return cast(Any, module)


def test_code_graph_auto_update_uses_metadata_base(monkeypatch: Any) -> None:
    module = load_start_task_context()
    summaries = [
        {
            "db_exists": True,
            "metadata": {"git_head_sha": "abc123"},
            "matches_git_head": False,
        },
        {
            "db_exists": True,
            "metadata": {"git_head_sha": "def456"},
            "matches_git_head": True,
        },
    ]
    calls: list[list[str]] = []

    monkeypatch.setattr(module, "code_graph_summary", lambda: summaries.pop(0))
    monkeypatch.setattr(module, "code_review_graph_command", lambda: "code-review-graph")

    def fake_run(command: list[str], *, timeout: int) -> dict[str, Any]:
        calls.append(command)
        return {"command": command, "returncode": 0, "stdout_lines": ["updated"], "stderr_lines": []}

    monkeypatch.setattr(module, "run_external", fake_run)

    result = module.update_code_graph_if_needed(
        skip_update=False,
        start_watcher=False,
        timeout=5,
    )

    assert result["status"] == "updated"
    assert calls == [
        [
            "code-review-graph",
            "update",
            "--repo",
            str(module.ROOT),
            "--brief",
            "--base",
            "abc123",
        ]
    ]


def test_code_graph_update_can_be_skipped(monkeypatch: Any) -> None:
    module = load_start_task_context()
    calls: list[list[str]] = []
    monkeypatch.setattr(
        module,
        "code_graph_summary",
        lambda: {"db_exists": True, "metadata": {"git_head_sha": "abc123"}, "matches_git_head": False},
    )
    monkeypatch.setattr(module, "run_external", lambda command, *, timeout: calls.append(command))

    result = module.update_code_graph_if_needed(
        skip_update=True,
        start_watcher=False,
        timeout=5,
    )

    assert result["status"] == "skipped"
    assert calls == []


def test_code_graph_zero_update_does_not_request_full_build(monkeypatch: Any) -> None:
    module = load_start_task_context()
    summaries = [
        {
            "db_exists": True,
            "metadata": {"git_head_sha": "abc123"},
            "matches_git_head": False,
        },
        {
            "db_exists": True,
            "metadata": {"git_head_sha": "abc123"},
            "matches_git_head": False,
        },
    ]
    monkeypatch.setattr(module, "code_graph_summary", lambda: summaries.pop(0))
    monkeypatch.setattr(module, "code_review_graph_command", lambda: "code-review-graph")

    def fake_run(command: list[str], *, timeout: int) -> dict[str, Any]:
        return {
            "command": command,
            "returncode": 0,
            "stdout_lines": ["Incremental: 0 files updated, 0 nodes, 0 edges (postprocess=full)"],
            "stderr_lines": [],
        }

    monkeypatch.setattr(module, "run_external", fake_run)

    result = module.update_code_graph_if_needed(
        skip_update=False,
        start_watcher=False,
        timeout=5,
    )

    assert result["status"] == "updated_no_indexed_changes"
    assert result["graph_content_status"] == "checked_no_indexed_file_changes"
    assert result["full_rebuild_required"] is False
    assert result["metadata_matches_git_head"] is False
    assert "avoid full build" in result["recommendation"]


def test_code_graph_watcher_is_optional(monkeypatch: Any) -> None:
    module = load_start_task_context()
    calls: list[list[str]] = []
    monkeypatch.setattr(
        module,
        "code_graph_summary",
        lambda: {"db_exists": True, "metadata": {"git_head_sha": "abc123"}, "matches_git_head": True},
    )
    monkeypatch.setattr(module, "code_review_graph_command", lambda: "code-review-graph")

    def fake_run(command: list[str], *, timeout: int) -> dict[str, Any]:
        calls.append(command)
        return {"command": command, "returncode": 0, "stdout_lines": [], "stderr_lines": []}

    monkeypatch.setattr(module, "run_external", fake_run)

    result = module.update_code_graph_if_needed(
        skip_update=False,
        start_watcher=True,
        timeout=5,
    )

    assert result["status"] == "fresh"
    assert result["watcher"]["status"] == "started"
    assert calls == [
        [
            "code-review-graph",
            "daemon",
            "add",
            str(module.ROOT),
            "--alias",
            "chem_compute_codex_workspace",
        ],
        ["code-review-graph", "daemon", "start"],
    ]


def test_serena_refresh_indexes_stale_target_file(monkeypatch: Any, tmp_path: Path) -> None:
    module = load_start_task_context()
    target = tmp_path / "target.py"
    target.write_text("x = 1\n", encoding="utf-8")
    target_mtime = time.time()
    cache_mtime = target_mtime - 100.0
    calls: list[list[str]] = []
    os.utime(target, (target_mtime, target_mtime))

    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "SERENA_CACHE_DIR", tmp_path / ".serena" / "cache" / "python")
    monkeypatch.setattr(
        module,
        "serena_cache_summary",
        lambda: {
            "project_config_exists": True,
            "cache_dir_exists": True,
            "cache_files": ["document_symbols.pkl"],
            "latest_cache_mtime": cache_mtime,
        },
    )
    monkeypatch.setattr(module, "serena_command", lambda: "serena")

    def fake_run(command: list[str], *, timeout: int) -> dict[str, Any]:
        calls.append(command)
        return {"command": command, "returncode": 0, "stdout_lines": [], "stderr_lines": []}

    monkeypatch.setattr(module, "run_external", fake_run)

    result = module.refresh_serena_if_needed(
        {"target_files": ["target.py"]},
        skip_refresh=False,
        full_index=False,
        timeout=5,
    )

    assert result["status"] == "target_indexed"
    assert result["stale_targets"] == ["target.py"]
    assert calls == [["serena", "project", "index-file", "target.py", str(tmp_path)]]


def test_serena_refresh_can_be_skipped(monkeypatch: Any) -> None:
    module = load_start_task_context()
    calls: list[list[str]] = []
    monkeypatch.setattr(module, "serena_cache_summary", lambda: {"cache_dir_exists": True})
    monkeypatch.setattr(module, "run_external", lambda command, *, timeout: calls.append(command))

    result = module.refresh_serena_if_needed(
        {"target_files": ["target.py"]},
        skip_refresh=True,
        full_index=False,
        timeout=5,
    )

    assert result["status"] == "skipped"
    assert calls == []


def test_serena_full_index_is_explicit(monkeypatch: Any, tmp_path: Path) -> None:
    module = load_start_task_context()
    calls: list[list[str]] = []
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "serena_command", lambda: "serena")
    monkeypatch.setattr(
        module,
        "serena_cache_summary",
        lambda: {
            "project_config_exists": True,
            "cache_dir_exists": True,
            "cache_files": ["document_symbols.pkl"],
            "latest_cache_mtime": 100.0,
        },
    )

    def fake_run(command: list[str], *, timeout: int) -> dict[str, Any]:
        calls.append(command)
        return {"command": command, "returncode": 0, "stdout_lines": [], "stderr_lines": []}

    monkeypatch.setattr(module, "run_external", fake_run)

    result = module.refresh_serena_if_needed(
        {"target_files": []},
        skip_refresh=False,
        full_index=True,
        timeout=5,
    )

    assert result["status"] == "project_indexed"
    assert calls == [["serena", "project", "index", str(tmp_path), "--log-level", "WARNING"]]


def test_oss_reuse_gate_required_for_implementation_target() -> None:
    module = load_start_task_context()

    result = module.infer_oss_reuse_gate(
        task_id=None,
        project_task_row=None,
        design_task={"target_files": ["packages/example/src/example.py"]},
    )

    assert result["decision"] == "required"
    assert result["required"] is True
    assert result["ledger_entry_exists"] is None
    assert result["closeout_blocker"] is False
    assert "official documentation or official repositories" in result["search_scope"]


def test_oss_reuse_gate_blocks_closeout_when_task_id_has_no_ledger_entry(
    monkeypatch: Any,
) -> None:
    module = load_start_task_context()
    monkeypatch.setattr(module, "oss_ledger_has_task", lambda task_id: False)

    result = module.infer_oss_reuse_gate(
        task_id="TASK-9999",
        project_task_row=None,
        design_task={"target_files": ["packages/example/src/example.py"]},
    )

    assert result["ledger_entry_exists"] is False
    assert result["closeout_blocker"] is True


def test_oss_reuse_gate_detects_existing_ledger_entry(monkeypatch: Any) -> None:
    module = load_start_task_context()
    monkeypatch.setattr(module, "oss_ledger_has_task", lambda task_id: True)

    result = module.infer_oss_reuse_gate(
        task_id="TASK-9999",
        project_task_row=None,
        design_task={"target_files": ["packages/example/src/example.py"]},
    )

    assert result["required"] is True
    assert result["ledger_entry_exists"] is True
    assert result["closeout_blocker"] is False


def test_oss_reuse_gate_does_not_force_process_only_task() -> None:
    module = load_start_task_context()

    result = module.infer_oss_reuse_gate(
        task_id="TASK-9999",
        project_task_row="| TASK-9999 | process-only documentation cleanup | assistant | ready | P1 |",
        design_task=None,
    )

    assert result["decision"] == "not_required_process_only"
    assert result["required"] is False
    assert result["closeout_blocker"] is False


def test_oss_reuse_gate_does_not_force_audit_with_no_product_code() -> None:
    module = load_start_task_context()

    result = module.infer_oss_reuse_gate(
        task_id="TASK-0055",
        project_task_row=(
            "| TASK-0055 | Audit current completed tasks | assistant | ready | P1 | "
            "repo-governance, execution-system | no | TASK_LOG | "
            "Reclassify historical tasks; do not change product code. |"
        ),
        design_task=None,
    )

    assert result["decision"] == "not_required_process_only"
    assert result["required"] is False
    assert result["closeout_blocker"] is False
