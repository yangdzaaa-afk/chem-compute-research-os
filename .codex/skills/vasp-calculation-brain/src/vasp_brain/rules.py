"""Load and validate structured workflow rules without external YAML packages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REQUIRED_RULE_FIELDS = ("rule_id", "claim", "status", "source_type", "evidence_ids", "applies_to", "conditions")
REQUIRED_WORKFLOW_FIELDS = ("workflow_id", "objective", "prerequisites", "steps", "acceptance")


def load_json_records(path: str | Path, key: str) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    records = data.get(key)
    if not isinstance(records, list):
        raise ValueError(f"{path}: expected list at {key}")
    return [record for record in records if isinstance(record, dict)]


def validate_rules(records: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records):
        missing = [field for field in REQUIRED_RULE_FIELDS if field not in record]
        if missing:
            errors.append(f"rule {index} missing: {', '.join(missing)}")
        rule_id = str(record.get("rule_id", ""))
        if rule_id in seen:
            errors.append(f"duplicate rule_id: {rule_id}")
        seen.add(rule_id)
        if not record.get("evidence_ids"):
            errors.append(f"rule {rule_id} has no evidence_ids")
        if record.get("status") in {"confirmed", "confirmed_scope"} and record.get("source_type") in {"community_case", "author_observation"}:
            errors.append(f"community/author rule {rule_id} cannot be confirmed without an explicit scope status")
    return errors


def validate_workflows(records: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records):
        missing = [field for field in REQUIRED_WORKFLOW_FIELDS if field not in record]
        if missing:
            errors.append(f"workflow {index} missing: {', '.join(missing)}")
        workflow_id = str(record.get("workflow_id", ""))
        if not workflow_id.strip():
            errors.append(f"workflow {index} has an empty workflow_id")
        if workflow_id in seen:
            errors.append(f"duplicate workflow_id: {workflow_id}")
        seen.add(workflow_id)
        objective = record.get("objective")
        if not isinstance(objective, str) or not objective.strip():
            errors.append(f"workflow {workflow_id or index} objective must be non-empty text")
        for field in ("prerequisites", "steps", "acceptance"):
            value = record.get(field)
            if not isinstance(value, list) or not value or not all(isinstance(item, str) and item.strip() for item in value):
                errors.append(f"workflow {workflow_id or index} {field} must be a non-empty list of non-empty text")
        if "evidence_ids" in record:
            evidence_ids = record.get("evidence_ids")
            if not isinstance(evidence_ids, list) or not evidence_ids or not all(isinstance(item, str) and item.strip() for item in evidence_ids):
                errors.append(f"workflow {workflow_id or index} evidence_ids must be a non-empty list of non-empty text when declared")
    return errors


def select_rules(records: list[dict[str, Any]], *, topic: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    selected = records
    if topic:
        selected = [record for record in selected if topic in record.get("applies_to", []) or topic == "all"]
    if status:
        selected = [record for record in selected if record.get("status") == status]
    return selected
