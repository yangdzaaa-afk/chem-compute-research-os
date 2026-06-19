from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK_REGISTRY = ROOT / "docs/execution/TASK_REGISTRY.md"


def main() -> int:
    parser = argparse.ArgumentParser(description="Append a task row to the Task Registry.")
    parser.add_argument("task_id")
    parser.add_argument("title")
    parser.add_argument("--owner", default="codex")
    parser.add_argument("--area", default="unspecified")
    parser.add_argument("--real-compute", action="store_true")
    args = parser.parse_args()

    row = f"| {args.task_id} | {args.title} | {args.owner} | proposed | {args.area} | {str(args.real_compute).lower()} | TASK_LOG, PR_LEDGER, TEST_EVIDENCE | created {date.today().isoformat()} |\n"
    with TASK_REGISTRY.open("a", encoding="utf-8") as fh:
        fh.write(row)
    print(f"added {args.task_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
