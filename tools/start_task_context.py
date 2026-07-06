from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESIGN_ROOT = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树")
TASK_REGISTRY = ROOT / "docs" / "execution" / "TASK_REGISTRY.md"
OSS_REUSE_LEDGER = ROOT / "docs" / "execution" / "OSS_REUSE_LEDGER.md"
CODE_GRAPH_DB = ROOT / ".code-review-graph" / "graph.db"
GIT_TIMEOUT_SECONDS = 10
CODE_GRAPH_ALIAS = "chem_compute_codex_workspace"
CODE_GRAPH_UPDATE_TIMEOUT_SECONDS = 120
SERENA_CACHE_DIR = ROOT / ".serena" / "cache" / "python"
SERENA_INDEX_TIMEOUT_SECONDS = 120
SERENA_CODE_SUFFIXES = {".py", ".pyi"}
IMPLEMENTATION_SUFFIXES = {
    ".py",
    ".pyi",
    ".ps1",
    ".sql",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
}


def load_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def run_git(args: list[str]) -> tuple[int, str]:
    git_executable = shutil.which("git") or shutil.which("git.cmd")
    if git_executable is None:
        return 127, "git executable not found"
    try:
        result = subprocess.run(
            [git_executable, *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return 127, "git executable not found"
    except subprocess.TimeoutExpired:
        return 124, "git command timed out"
    return result.returncode, result.stdout.strip()


def read_git_head_file() -> str | None:
    head_path = ROOT / ".git" / "HEAD"
    if not head_path.exists():
        return None
    head_text = head_path.read_text(encoding="utf-8").strip()
    if head_text.startswith("ref: "):
        ref_path = ROOT / ".git" / head_text.removeprefix("ref: ").strip()
        if ref_path.exists():
            return ref_path.read_text(encoding="utf-8").strip()
        return None
    return head_text or None


def git_summary(*, include_status: bool = False) -> dict[str, Any]:
    fallback_head = read_git_head_file()
    status_code = -1
    status = ""
    head = fallback_head
    if include_status:
        head_code, git_head = run_git(["rev-parse", "HEAD"])
        if head_code == 0:
            head = git_head
        status_code, status = run_git(["status", "--short"])
    return {
        "head": head,
        "status": "clean"
        if include_status and status_code == 0 and not status
        else "unknown"
        if status_code in {124, 127}
        else "not_checked"
        if not include_status
        else "dirty",
        "status_lines": status.splitlines() if status else [],
    }


def sqlite_metadata(path: Path) -> dict[str, str]:
    with sqlite3.connect(path) as conn:
        return dict(conn.execute("select key, value from metadata").fetchall())


def compact_output(text: str, *, limit: int = 12) -> list[str]:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) <= limit:
        return lines
    return [*lines[:limit], f"... {len(lines) - limit} more lines"]


def code_review_graph_command() -> str | None:
    return shutil.which("code-review-graph") or shutil.which("code-review-graph.exe")


def serena_command() -> str | None:
    return shutil.which("serena") or shutil.which("serena.exe")


def run_external(command: list[str], *, timeout: int) -> dict[str, Any]:
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        return {
            "command": command,
            "returncode": 127,
            "stdout_lines": [],
            "stderr_lines": [str(exc)],
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        return {
            "command": command,
            "returncode": 124,
            "stdout_lines": compact_output(stdout),
            "stderr_lines": [*compact_output(stderr), f"timed out after {timeout}s"],
        }
    return {
        "command": command,
        "returncode": result.returncode,
        "stdout_lines": compact_output(result.stdout),
        "stderr_lines": compact_output(result.stderr),
    }


def command_output_text(result: dict[str, Any]) -> str:
    return "\n".join([*(result.get("stdout_lines") or []), *(result.get("stderr_lines") or [])])


def design_index_summary(design_root: Path) -> dict[str, Any]:
    doc_index_path = design_root / "DOC_INDEX.yaml"
    db_path = design_root / ".kb" / "design_kb.sqlite"
    summary: dict[str, Any] = {
        "docs_root": str(design_root),
        "doc_index_exists": doc_index_path.exists(),
        "db_exists": db_path.exists(),
    }
    if doc_index_path.exists():
        doc_index = load_yaml(doc_index_path)
        summary["coverage"] = doc_index.get("coverage", {})
    if db_path.exists():
        try:
            summary["db_metadata"] = sqlite_metadata(db_path)
        except sqlite3.DatabaseError as exc:
            summary["db_error"] = str(exc)
    return summary


def code_graph_summary() -> dict[str, Any]:
    summary: dict[str, Any] = {"db_exists": CODE_GRAPH_DB.exists()}
    if not CODE_GRAPH_DB.exists():
        return summary
    try:
        with sqlite3.connect(CODE_GRAPH_DB) as conn:
            metadata = dict(conn.execute("select key, value from metadata").fetchall())
            node_count = conn.execute("select count(*) from nodes").fetchone()[0]
            edge_count = conn.execute("select count(*) from edges").fetchone()[0]
            file_count = conn.execute("select count(distinct file_path) from nodes").fetchone()[0]
            embeddings_count = conn.execute("select count(*) from embeddings").fetchone()[0]
            kinds = dict(
                conn.execute(
                    "select kind, count(*) from nodes group by kind order by kind"
                ).fetchall()
            )
    except sqlite3.DatabaseError as exc:
        summary["db_error"] = str(exc)
        return summary

    git_info = git_summary()
    summary.update(
        {
            "metadata": metadata,
            "files": file_count,
            "nodes": node_count,
            "edges": edge_count,
            "embeddings": embeddings_count,
            "node_kinds": kinds,
            "matches_git_head": metadata.get("git_head_sha") == git_info["head"],
        }
    )
    return summary


def serena_cache_summary() -> dict[str, Any]:
    project_config = ROOT / ".serena" / "project.yml"
    cache_files = sorted(SERENA_CACHE_DIR.glob("*.pkl")) if SERENA_CACHE_DIR.exists() else []
    latest_cache_mtime = max((path.stat().st_mtime for path in cache_files), default=None)
    return {
        "project_config_exists": project_config.exists(),
        "cache_dir_exists": SERENA_CACHE_DIR.exists(),
        "cache_files": [path.name for path in cache_files],
        "latest_cache_mtime": latest_cache_mtime,
    }


def target_code_files(design_task: dict[str, Any] | None) -> dict[str, Any]:
    target_files = (design_task or {}).get("target_files") or []
    existing: list[str] = []
    missing: list[str] = []
    skipped: list[str] = []
    for raw_path in target_files:
        path = ROOT / raw_path
        if path.suffix not in SERENA_CODE_SUFFIXES:
            skipped.append(raw_path)
        elif path.exists():
            existing.append(raw_path)
        else:
            missing.append(raw_path)
    return {"existing": existing, "missing": missing, "skipped": skipped}


def refresh_serena_if_needed(
    design_task: dict[str, Any] | None,
    *,
    skip_refresh: bool,
    full_index: bool,
    timeout: int,
) -> dict[str, Any]:
    before = serena_cache_summary()
    targets = target_code_files(design_task)
    result: dict[str, Any] = {
        "status": "skipped" if skip_refresh else "not_needed",
        "cache": before,
        "target_files": targets,
    }
    if skip_refresh:
        return result

    tool = serena_command()
    if tool is None:
        result["status"] = "tool_missing"
        result["recommendation"] = "Install or expose serena on PATH."
        return result

    if full_index or not before["cache_dir_exists"] or not before["cache_files"]:
        index_result = run_external(
            [tool, "project", "index", str(ROOT), "--log-level", "WARNING"],
            timeout=timeout,
        )
        result.update(
            {
                "status": "project_indexed"
                if index_result["returncode"] == 0
                else "project_index_failed",
                "mode": "project_index",
                "commands": [index_result],
                "cache_after": serena_cache_summary(),
            }
        )
        return result

    latest_cache_mtime = before["latest_cache_mtime"]
    stale_targets = [
        relative_path
        for relative_path in targets["existing"]
        if latest_cache_mtime is None or (ROOT / relative_path).stat().st_mtime > latest_cache_mtime
    ]
    if not stale_targets:
        result["status"] = "fresh"
        return result

    commands = [
        run_external(
            [tool, "project", "index-file", relative_path, str(ROOT)],
            timeout=timeout,
        )
        for relative_path in stale_targets
    ]
    failures = [command for command in commands if command["returncode"] != 0]
    result.update(
        {
            "status": "target_index_failed" if failures else "target_indexed",
            "mode": "target_index",
            "stale_targets": stale_targets,
            "commands": commands,
            "cache_after": serena_cache_summary(),
        }
    )
    return result


def start_code_graph_watcher(*, timeout: int) -> dict[str, Any]:
    tool = code_review_graph_command()
    if tool is None:
        return {"status": "tool_missing"}
    add_result = run_external(
        [tool, "daemon", "add", str(ROOT), "--alias", CODE_GRAPH_ALIAS],
        timeout=timeout,
    )
    start_result = run_external([tool, "daemon", "start"], timeout=timeout)
    return {
        "status": "started" if start_result["returncode"] == 0 else "start_failed",
        "add": add_result,
        "start": start_result,
    }


def update_code_graph_if_needed(
    *,
    skip_update: bool,
    start_watcher: bool,
    timeout: int,
) -> dict[str, Any]:
    before = code_graph_summary()
    result: dict[str, Any] = {
        "status": "skipped" if skip_update else "not_needed",
        "before_matches_git_head": before.get("matches_git_head"),
        "metadata_matches_git_head": before.get("matches_git_head"),
        "graph_content_status": "not_checked" if skip_update else "unknown",
        "full_rebuild_required": None,
    }

    if not skip_update:
        if not before.get("db_exists"):
            result["status"] = "graph_missing"
            result["graph_content_status"] = "unavailable"
            result["full_rebuild_required"] = True
            result["recommendation"] = (
                f"Run code-review-graph build --repo {ROOT} only when a graph does not exist."
            )
        elif before.get("db_error"):
            result["status"] = "graph_unreadable"
            result["graph_content_status"] = "unavailable"
            result["full_rebuild_required"] = True
            result["db_error"] = before["db_error"]
            result["recommendation"] = (
                f"Run code-review-graph build --repo {ROOT} after inspecting the DB error."
            )
        elif before.get("matches_git_head") is True:
            result["status"] = "fresh"
            result["graph_content_status"] = "head_synced"
            result["full_rebuild_required"] = False
        else:
            tool = code_review_graph_command()
            if tool is None:
                result["status"] = "tool_missing"
                result["graph_content_status"] = "unchecked_tool_missing"
                result["recommendation"] = "Install or expose code-review-graph on PATH."
            else:
                command = [tool, "update", "--repo", str(ROOT), "--brief"]
                base = before.get("metadata", {}).get("git_head_sha")
                if base:
                    command.extend(["--base", base])
                    result["base"] = base
                update_result = run_external(command, timeout=timeout)
                after = code_graph_summary()
                result.update(
                    {
                        "command": update_result["command"],
                        "returncode": update_result["returncode"],
                        "stdout_lines": update_result["stdout_lines"],
                        "stderr_lines": update_result["stderr_lines"],
                        "after_matches_git_head": after.get("matches_git_head"),
                        "metadata_matches_git_head": after.get("matches_git_head"),
                    }
                )
                if update_result["returncode"] != 0:
                    result["status"] = "update_failed"
                    result["graph_content_status"] = "update_failed"
                elif after.get("matches_git_head") is True:
                    result["status"] = "updated"
                    result["graph_content_status"] = "head_synced"
                    result["full_rebuild_required"] = False
                elif "Incremental: 0 files updated" in command_output_text(update_result):
                    result["status"] = "updated_no_indexed_changes"
                    result["graph_content_status"] = "checked_no_indexed_file_changes"
                    result["full_rebuild_required"] = False
                    result["recommendation"] = (
                        "Incremental update checked the graph and found no indexed-file changes. "
                        "The metadata head may lag, but avoid full build unless code graph results "
                        "are missing changed code."
                    )
                else:
                    result["status"] = "update_attempted_still_stale"
                    result["graph_content_status"] = "stale_after_update"
                    result["full_rebuild_required"] = False
                    result["recommendation"] = (
                        "Use the optional watcher for ongoing work; run full build only if "
                        "code graph results are missing changed code or the graph DB is corrupt."
                    )

    if start_watcher:
        result["watcher"] = start_code_graph_watcher(timeout=timeout)
    return result


def find_registry_row(task_id: str | None) -> str | None:
    if not task_id or not TASK_REGISTRY.exists():
        return None
    prefix = f"| {task_id} |"
    for line in TASK_REGISTRY.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            return line
    return None


def find_design_queue_task(
    design_root: Path,
    *,
    task_id: str | None,
    capability_id: str | None,
) -> dict[str, Any] | None:
    queue_path = design_root / "08_实施规格" / "IMPLEMENTATION_QUEUE.yaml"
    if not queue_path.exists():
        return None
    queue = load_yaml(queue_path)
    for task in queue.get("tasks", []):
        if task_id and task.get("task_id") == task_id:
            return task
        if capability_id and task.get("capability_id") == capability_id:
            return task
    return None


def compact_design_task(task: dict[str, Any] | None) -> dict[str, Any] | None:
    if task is None:
        return None
    keys = [
        "order",
        "parallel_group",
        "task_id",
        "slice_id",
        "capability_id",
        "owner_package",
        "status",
        "dependency_gate",
        "target_files",
        "tests",
        "fixtures",
        "required_command",
        "acceptance_matrix_ref",
        "codex_prompt",
        "spec_entry_mode",
    ]
    return {key: task.get(key) for key in keys if key in task}


def oss_ledger_has_task(task_id: str | None) -> bool | None:
    if not task_id:
        return None
    if not OSS_REUSE_LEDGER.exists():
        return False
    return f"| {task_id} |" in OSS_REUSE_LEDGER.read_text(encoding="utf-8")


def infer_oss_reuse_gate(
    *,
    task_id: str | None,
    project_task_row: str | None,
    design_task: dict[str, Any] | None,
) -> dict[str, Any]:
    target_files = (design_task or {}).get("target_files") or []
    implementation_targets = [
        path for path in target_files if Path(path).suffix in IMPLEMENTATION_SUFFIXES
    ]
    row_text = project_task_row or ""
    row_lower = row_text.lower()
    process_only_markers = [
        "process-only",
        "documentation",
        "ledger hygiene",
        "prompt-only",
        "no product behavior",
        "no product code",
        "do not change product code",
    ]
    likely_process_only = bool(row_text) and any(marker in row_lower for marker in process_only_markers)

    if implementation_targets:
        decision = "required"
        required = True
        reason = "design task has implementation target files"
    elif not design_task and not project_task_row:
        decision = "unknown"
        required = None
        reason = "no task row or design task was provided"
    elif likely_process_only:
        decision = "not_required_process_only"
        required = False
        reason = "task row appears process-only or documentation-only"
    else:
        decision = "required_by_default_for_nontrivial_task"
        required = True
        reason = "non-trivial task context should prove reuse was considered"

    ledger_entry_exists = oss_ledger_has_task(task_id)
    closeout_blocker = bool(required) and task_id is not None and ledger_entry_exists is False
    return {
        "decision": decision,
        "required": required,
        "reason": reason,
        "task_id": task_id,
        "ledger_entry_exists": ledger_entry_exists,
        "closeout_blocker": closeout_blocker,
        "policy": "docs/23_OPEN_SOURCE_REUSE_POLICY.md",
        "ledger": "docs/execution/OSS_REUSE_LEDGER.md",
        "search_scope": [
            "official documentation or official repositories",
            "established scientific Python packages",
            "maintained open-source projects in the same domain",
            "package metadata, release status, and license evidence",
            "existing internal legacy tools when relevant",
        ],
        "record_fields": [
            "search terms",
            "projects considered",
            "selected option",
            "reuse mode",
            "license evidence",
            "dependency impact",
            "rejected options and reasons",
        ],
    }


def next_actions(
    design_task: dict[str, Any] | None,
    code_graph_update: dict[str, Any],
    serena_refresh: dict[str, Any],
    oss_reuse_gate: dict[str, Any],
) -> list[str]:
    actions = [
        "Use design KB for semantic design retrieval; read original files returned by query/gate.",
        "Use code-review-graph for architecture overview, impact radius, and changed-file review context.",
        "Use Serena for symbol overview, declarations, references, and precise symbol edits.",
        "Use shell/ripgrep only for filesystem checks, validation commands, and simple fixed-text search.",
    ]
    if design_task:
        target_files = design_task.get("target_files") or []
        tests = design_task.get("tests") or []
        if target_files:
            actions.append(
                "Start code navigation from target_files with code-review-graph impact checks and Serena symbol overviews."
            )
        if tests:
            actions.append("Start validation with the listed focused tests before broader checks.")
    status = code_graph_update.get("status")
    if status in {"graph_missing", "graph_unreadable"}:
        actions.append("Build the code graph once before code navigation; avoid repeated full rebuilds.")
    elif code_graph_update.get("graph_content_status") == "checked_no_indexed_file_changes":
        actions.append(
            "Code graph content was checked and no indexed-file changes were found; metadata may lag HEAD, so use full build only if graph results miss changed code."
        )
    elif status == "update_attempted_still_stale":
        actions.append(
            "Code graph incremental update ran; use full build only if graph results miss changed code."
        )
    serena_status = serena_refresh.get("status")
    if serena_status in {"project_index_failed", "target_index_failed", "tool_missing"}:
        actions.append("Refresh Serena before symbol-level edits, or fall back to direct source reads.")
    elif serena_status == "project_indexed":
        actions.append("Serena project index was rebuilt because the cache was missing or explicit full indexing was requested.")
    elif serena_status == "target_indexed":
        actions.append("Serena target-file index was refreshed for the current design task.")
    if oss_reuse_gate.get("required") is True:
        actions.append(
            "Before coding, perform official/OSS/current-library reuse research and record the decision in OSS_REUSE_LEDGER."
        )
    if oss_reuse_gate.get("closeout_blocker") is True:
        actions.append("Closeout blocker: OSS reuse ledger has no entry for this task ID.")
    actions.append(
        f"Optional long-lived watcher: code-review-graph daemon add {ROOT} --alias {CODE_GRAPH_ALIAS}; code-review-graph daemon start."
    )
    return actions


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    design_task = find_design_queue_task(
        args.design_root,
        task_id=args.design_task_id,
        capability_id=args.capability_id,
    )
    project_task_registry_row = find_registry_row(args.task_id)
    code_graph_update = update_code_graph_if_needed(
        skip_update=args.skip_code_graph_update,
        start_watcher=args.start_code_graph_watcher,
        timeout=args.code_graph_update_timeout,
    )
    serena_refresh = refresh_serena_if_needed(
        design_task,
        skip_refresh=args.skip_serena_refresh,
        full_index=args.full_serena_index,
        timeout=args.serena_index_timeout,
    )
    oss_reuse_gate = infer_oss_reuse_gate(
        task_id=args.task_id,
        project_task_row=project_task_registry_row,
        design_task=design_task,
    )
    return {
        "repo": git_summary(include_status=args.include_git_status),
        "project_task_registry_row": project_task_registry_row,
        "design_task": compact_design_task(design_task),
        "design_index": design_index_summary(args.design_root),
        "code_graph": code_graph_summary(),
        "code_graph_update": code_graph_update,
        "serena": serena_refresh,
        "oss_reuse_gate": oss_reuse_gate,
        "sync_policy": {
            "ordinary_slice": "update code/tests, focused ledgers, and the matching IMPLEMENTATION_QUEUE task status only when state changes",
            "contract_or_path_change": "also update affected acceptance matrix, model field spec, slice card, anchor map, or OSS manifest",
            "document_add_delete_rename_or_index_metadata_change": "refresh DOC_INDEX.yaml and rebuild the design KB",
            "stage_closeout": "update overview/audit summaries and rebuild the design KB once",
        },
        "next_actions": next_actions(
            design_task,
            code_graph_update,
            serena_refresh,
            oss_reuse_gate,
        ),
    }


def print_text(report: dict[str, Any]) -> None:
    repo = report["repo"]
    print(f"repo_status: {repo['status']}")
    if repo["status_lines"]:
        for line in repo["status_lines"]:
            print(f"  {line}")
    if report["project_task_registry_row"]:
        print(f"project_task: {report['project_task_registry_row']}")
    else:
        print("project_task: not_found_or_not_requested")

    design_index = report["design_index"]
    coverage = design_index.get("coverage", {})
    metadata = design_index.get("db_metadata", {})
    print(
        "design_index: "
        f"documents={coverage.get('documents_indexed')} "
        f"capabilities={coverage.get('capabilities_known')} "
        f"c2_inline={coverage.get('c2_inline_queue_entries_indexed')} "
        f"chunks={metadata.get('chunk_count')} "
        f"provider={metadata.get('provider')}"
    )

    code_graph = report["code_graph"]
    print(
        "code_graph: "
        f"db_exists={code_graph.get('db_exists')} "
        f"files={code_graph.get('files')} "
        f"nodes={code_graph.get('nodes')} "
        f"edges={code_graph.get('edges')} "
        f"embeddings={code_graph.get('embeddings')} "
        f"matches_git_head={code_graph.get('matches_git_head')}"
    )
    code_graph_update = report["code_graph_update"]
    print(
        "code_graph_update: "
        f"status={code_graph_update.get('status')} "
        f"content={code_graph_update.get('graph_content_status')} "
        f"metadata_matches_head={code_graph_update.get('metadata_matches_git_head')} "
        f"full_rebuild_required={code_graph_update.get('full_rebuild_required')} "
        f"returncode={code_graph_update.get('returncode')} "
        f"base={code_graph_update.get('base')}"
    )
    for line in code_graph_update.get("stdout_lines") or []:
        print(f"  stdout: {line}")
    for line in code_graph_update.get("stderr_lines") or []:
        print(f"  stderr: {line}")
    watcher = code_graph_update.get("watcher")
    if watcher:
        print(f"code_graph_watcher: status={watcher.get('status')}")

    serena = report["serena"]
    print(
        "serena: "
        f"status={serena.get('status')} "
        f"mode={serena.get('mode')} "
        f"targets={len((serena.get('target_files') or {}).get('existing') or [])}"
    )
    for command in serena.get("commands") or []:
        command_line = " ".join(str(part) for part in command.get("command") or [])
        print(f"  command: {command_line} -> {command.get('returncode')}")
        for line in command.get("stdout_lines") or []:
            print(f"  stdout: {line}")
        for line in command.get("stderr_lines") or []:
            print(f"  stderr: {line}")

    oss_reuse_gate = report["oss_reuse_gate"]
    print(
        "oss_reuse_gate: "
        f"decision={oss_reuse_gate.get('decision')} "
        f"required={oss_reuse_gate.get('required')} "
        f"ledger_entry_exists={oss_reuse_gate.get('ledger_entry_exists')} "
        f"closeout_blocker={oss_reuse_gate.get('closeout_blocker')}"
    )
    print(f"  reason: {oss_reuse_gate.get('reason')}")
    print(f"  policy: {oss_reuse_gate.get('policy')}")
    print(f"  ledger: {oss_reuse_gate.get('ledger')}")

    if report["design_task"]:
        print("design_task:")
        for key, value in report["design_task"].items():
            print(f"  {key}: {value}")
    else:
        print("design_task: not_found_or_not_requested")

    print("next_actions:")
    for action in report["next_actions"]:
        print(f"- {action}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Print the minimal fast-start context for a Chem Compute task."
    )
    parser.add_argument("--task-id", help="Project TASK_REGISTRY task ID to locate.")
    parser.add_argument("--design-task-id", help="Design-tree IMPLEMENTATION_QUEUE task ID.")
    parser.add_argument("--capability-id", help="Design-tree capability ID.")
    parser.add_argument("--design-root", type=Path, default=DEFAULT_DESIGN_ROOT)
    parser.add_argument("--include-git-status", action="store_true")
    parser.add_argument(
        "--skip-code-graph-update",
        action="store_true",
        help="Do not run the default incremental code-review-graph update.",
    )
    parser.add_argument(
        "--start-code-graph-watcher",
        action="store_true",
        help="Add this repo to the code-review-graph daemon and start the watcher.",
    )
    parser.add_argument(
        "--code-graph-update-timeout",
        type=int,
        default=CODE_GRAPH_UPDATE_TIMEOUT_SECONDS,
        help="Seconds to wait for code-review-graph update or watcher commands.",
    )
    parser.add_argument(
        "--skip-serena-refresh",
        action="store_true",
        help="Do not run the default targeted Serena index refresh.",
    )
    parser.add_argument(
        "--full-serena-index",
        action="store_true",
        help="Run full Serena project indexing; default is target-file indexing only.",
    )
    parser.add_argument(
        "--serena-index-timeout",
        type=int,
        default=SERENA_INDEX_TIMEOUT_SECONDS,
        help="Seconds to wait for Serena indexing commands.",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = build_report(args)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_text(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
