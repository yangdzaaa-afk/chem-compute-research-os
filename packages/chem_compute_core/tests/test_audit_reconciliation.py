from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLAN_PATH = REPO_ROOT / "docs" / "execution" / "AGENT_EXECUTION_PLAN.json"
RECONCILIATION_PATH = REPO_ROOT / "docs" / "execution" / "AUDIT_RECONCILIATION.md"

BOUNDARY_PHRASES = (
    "not current-environment proof",
    "no dependency adoption",
    "no provider call",
    "no live source download",
    "no real compute",
    "no SSH",
    "no SLURM",
    "no remote mutation",
    "no public contract change",
    "no scientific default change",
    "no final success",
    "no claim release",
    "no capability promotion",
)


def _plan_b016() -> dict[str, object]:
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    return next(
        batch for batch in plan["batches"] if batch["batch_id"] == "PLAN-B016"
    )


def test_audit_reconciliation_covers_plan_b016_indexed_missing_sources() -> None:
    text = RECONCILIATION_PATH.read_text(encoding="utf-8")
    batch = _plan_b016()

    indexed_missing_refs = [
        ref
        for ref in batch["evidence_refs"]  # type: ignore[index]
        if ref["source_state"] == "indexed_missing"
    ]

    assert indexed_missing_refs
    for source_ref in indexed_missing_refs:
        assert source_ref["document_task_id"] in text
        assert source_ref["source_path"] in text


def test_audit_reconciliation_records_scope_boundaries() -> None:
    text = RECONCILIATION_PATH.read_text(encoding="utf-8")

    for batch_id in ("PLAN-B001", "PLAN-B014", "PLAN-B015", "PLAN-B016"):
        assert batch_id in text

    for phrase in BOUNDARY_PHRASES:
        assert phrase in text

    assert "historical audit input" in text
    assert "implementation-context evidence" in text
