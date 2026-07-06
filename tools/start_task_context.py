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
CODE_GRAPH_DB = ROOT / ".code-review-graph" / "graph.db"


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
            timeout=2,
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


def next_actions(design_task: dict[str, Any] | None) -> list[str]:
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
    return actions


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    design_task = find_design_queue_task(
        args.design_root,
        task_id=args.design_task_id,
        capability_id=args.capability_id,
    )
    return {
        "repo": git_summary(include_status=args.include_git_status),
        "project_task_registry_row": find_registry_row(args.task_id),
        "design_task": compact_design_task(design_task),
        "design_index": design_index_summary(args.design_root),
        "code_graph": code_graph_summary(),
        "sync_policy": {
            "ordinary_slice": "update code/tests, focused ledgers, and the matching IMPLEMENTATION_QUEUE task status only when state changes",
            "contract_or_path_change": "also update affected acceptance matrix, model field spec, slice card, anchor map, or OSS manifest",
            "document_add_delete_rename_or_index_metadata_change": "refresh DOC_INDEX.yaml and rebuild the design KB",
            "stage_closeout": "update overview/audit summaries and rebuild the design KB once",
        },
        "next_actions": next_actions(design_task),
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
