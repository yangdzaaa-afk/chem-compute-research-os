from __future__ import annotations

import argparse
from collections.abc import Mapping


def _clean(value: str) -> str:
    return " ".join(value.split())


def build_ledger_fragments(
    *,
    task_id: str,
    change_id: str,
    evidence_id: str,
    summary: str,
    status: str,
    operator: str,
    selected_reuse_path: str,
    scope_boundary: str,
    validation: str,
    command: str,
    environment: str,
    result: str,
    failures: str,
    notes: str,
    files_changed: str,
    real_compute_impact: str,
    scientific_default_impact: str,
    ledger_updates: str,
) -> dict[str, str]:
    """Build reviewable ledger snippets without editing ledger files."""

    safe_summary = _clean(summary)
    task_log = "\n".join(
        [
            "<!-- DRAFT - review before pasting into docs/execution/TASK_LOG.md -->",
            f"## {task_id} {safe_summary}",
            "",
            f"- Status: {_clean(status)}",
            f"- Operator: {_clean(operator)}",
            f"- Summary: {safe_summary}",
            f"- Selected reuse path: {_clean(selected_reuse_path)}",
            f"- Scope boundary: {_clean(scope_boundary)}",
            f"- Validation: {_clean(validation)}",
            "- Process delta: slow point: fill after review; repeated work: fill after review; "
            "reusable automation: fill after review; proposed rule/script change: fill after review; "
            "apply now: yes/no.",
        ]
    )
    pr_ledger = (
        f"| {change_id} | {task_id} | {safe_summary} | {_clean(files_changed)} | "
        f"{_clean(real_compute_impact)} | {_clean(scientific_default_impact)} | "
        f"{_clean(validation)} | {_clean(ledger_updates)} |"
    )
    test_evidence = (
        f"| {evidence_id} | {task_id} | `{_clean(command)}` | {_clean(environment)} | "
        f"{_clean(result)} | {_clean(failures)} | {_clean(notes)} |"
    )
    return {
        "task_log": task_log,
        "pr_ledger": pr_ledger,
        "test_evidence": test_evidence,
    }


def _print_fragments(fragments: Mapping[str, str]) -> None:
    for name in ("task_log", "pr_ledger", "test_evidence"):
        print(f"## {name}")
        print(fragments[name])
        print()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate reviewable TASK_LOG, PR_LEDGER, and TEST_EVIDENCE snippets."
    )
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--change-id", required=True)
    parser.add_argument("--evidence-id", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--status", default="completed")
    parser.add_argument("--operator", default="assistant")
    parser.add_argument("--selected-reuse-path", required=True)
    parser.add_argument("--scope-boundary", required=True)
    parser.add_argument("--validation", required=True)
    parser.add_argument("--command", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--failures", default="none")
    parser.add_argument("--notes", required=True)
    parser.add_argument("--files-changed", required=True)
    parser.add_argument("--real-compute-impact", default="none")
    parser.add_argument("--scientific-default-impact", default="none")
    parser.add_argument("--ledger-updates", required=True)
    args = parser.parse_args()

    fragments = build_ledger_fragments(
        task_id=args.task_id,
        change_id=args.change_id,
        evidence_id=args.evidence_id,
        summary=args.summary,
        status=args.status,
        operator=args.operator,
        selected_reuse_path=args.selected_reuse_path,
        scope_boundary=args.scope_boundary,
        validation=args.validation,
        command=args.command,
        environment=args.environment,
        result=args.result,
        failures=args.failures,
        notes=args.notes,
        files_changed=args.files_changed,
        real_compute_impact=args.real_compute_impact,
        scientific_default_impact=args.scientific_default_impact,
        ledger_updates=args.ledger_updates,
    )
    _print_fragments(fragments)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
