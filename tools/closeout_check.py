from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANAGED_PYTHON = Path(r"B:\Chem_Compute\.venv-main\Scripts\python.exe")
LINE_ENDING_MARKERS = (
    "CRLF will be replaced by LF",
    "LF will be replaced by CRLF",
)


def compact_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def classify_diff_check(*, returncode: int, stdout: str, stderr: str) -> dict[str, Any]:
    lines = [*compact_lines(stdout), *compact_lines(stderr)]
    warning_lines = [line for line in lines if any(marker in line for marker in LINE_ENDING_MARKERS)]
    error_lines = [line for line in lines if line not in warning_lines]
    if returncode == 0 and warning_lines:
        status = "pass_with_line_ending_warnings"
    elif returncode == 0:
        status = "pass"
    else:
        status = "fail"
    return {
        "status": status,
        "returncode": returncode,
        "line_ending_warning_count": len(warning_lines),
        "line_ending_warnings": warning_lines,
        "error_lines": error_lines,
    }


def summarize_code_graph_update(update: Mapping[str, Any]) -> dict[str, Any]:
    if (
        update.get("status") == "updated_no_indexed_changes"
        and update.get("graph_content_status") == "checked_no_indexed_file_changes"
        and update.get("metadata_matches_git_head") is False
        and update.get("full_rebuild_required") is False
    ):
        return {
            "status": "metadata_lag_non_blocking",
            "blocking": False,
            "message": (
                "Code graph content was checked and no indexed-file changes were found; "
                "metadata may lag HEAD, so avoid full rebuild unless graph results miss changed code."
            ),
        }
    blocking = update.get("status") in {"graph_missing", "graph_unreadable", "update_failed"}
    return {
        "status": str(update.get("status") or "unknown"),
        "blocking": bool(blocking),
        "message": str(update.get("recommendation") or update.get("graph_content_status") or "no summary"),
    }


def run_command(command: Sequence[str], *, timeout: int) -> dict[str, Any]:
    try:
        result = subprocess.run(
            list(command),
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        return {"command": list(command), "returncode": 127, "stdout": "", "stderr": str(exc)}
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        return {
            "command": list(command),
            "returncode": 124,
            "stdout": stdout,
            "stderr": f"{stderr}\ntimed out after {timeout}s".strip(),
        }
    return {
        "command": list(command),
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def command_summary(result: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "command": result.get("command"),
        "returncode": result.get("returncode"),
        "stdout_lines": compact_lines(str(result.get("stdout") or "")),
        "stderr_lines": compact_lines(str(result.get("stderr") or "")),
    }


def load_start_context(stdout: str) -> dict[str, Any]:
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        return {"parse_error": str(exc)}
    update = data.get("code_graph_update") or {}
    data["code_graph_summary"] = summarize_code_graph_update(update)
    return data


def build_closeout_report(*, timeout: int, include_start_context: bool) -> dict[str, Any]:
    git = shutil.which("git") or "git"
    python = str(MANAGED_PYTHON if MANAGED_PYTHON.exists() else Path("python"))
    status_result = run_command([git, "status", "--short"], timeout=timeout)
    diff_result = run_command([git, "diff", "--check"], timeout=timeout)
    verify_result = run_command([python, "tools/verify_repo_contracts.py"], timeout=timeout)
    report: dict[str, Any] = {
        "git_status": command_summary(status_result),
        "diff_check": classify_diff_check(
            returncode=int(diff_result["returncode"]),
            stdout=str(diff_result["stdout"]),
            stderr=str(diff_result["stderr"]),
        ),
        "repo_contracts": command_summary(verify_result),
    }
    if include_start_context:
        context_result = run_command(
            [python, "tools/start_task_context.py", "--include-git-status", "--json"],
            timeout=timeout,
        )
        report["start_task_context"] = command_summary(context_result)
        report["start_task_context_data"] = load_start_context(str(context_result["stdout"]))
    report["overall_status"] = "pass" if closeout_passed(report) else "fail"
    return report


def closeout_passed(report: Mapping[str, Any]) -> bool:
    diff_status = (report.get("diff_check") or {}).get("status")
    contracts_code = (report.get("repo_contracts") or {}).get("returncode")
    start_context = report.get("start_task_context")
    start_context_ok = start_context is None or start_context.get("returncode") == 0
    return diff_status in {"pass", "pass_with_line_ending_warnings"} and contracts_code == 0 and start_context_ok


def print_text(report: Mapping[str, Any]) -> None:
    print(f"overall_status: {report.get('overall_status')}")
    print(f"git_status_lines: {len((report.get('git_status') or {}).get('stdout_lines') or [])}")
    diff = report.get("diff_check") or {}
    print(
        "diff_check: "
        f"{diff.get('status')} line_ending_warnings={diff.get('line_ending_warning_count')} "
        f"errors={len(diff.get('error_lines') or [])}"
    )
    contracts = report.get("repo_contracts") or {}
    print(f"repo_contracts: returncode={contracts.get('returncode')}")
    context_data = report.get("start_task_context_data") or {}
    code_graph = context_data.get("code_graph_summary")
    if code_graph:
        print(f"code_graph: {code_graph.get('status')} blocking={code_graph.get('blocking')}")
        print(f"  {code_graph.get('message')}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a read-only closeout summary for this repo.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--skip-start-context", action="store_true")
    args = parser.parse_args()
    report = build_closeout_report(
        timeout=args.timeout,
        include_start_context=not args.skip_start_context,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_text(report)
    return 0 if report["overall_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
