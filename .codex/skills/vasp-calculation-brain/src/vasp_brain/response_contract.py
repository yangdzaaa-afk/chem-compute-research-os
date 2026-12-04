"""Validate the structured response envelope emitted by the VASP skill.

This is intentionally a structural gate.  It does not try to decide whether
free-form prose is scientifically true; it checks that claims which need
provenance cannot be returned without their scope, basis, version and evidence.
"""

from __future__ import annotations

import re
from typing import Any

_MODES = {"teaching", "compact", "profile"}
_EVIDENCE_BASED = {"official_default", "official_example", "paper", "case", "validated_here"}
_BASES = _EVIDENCE_BASED | {"proposed"}
_EMPTY_VALUES = {"", "-", "none", "null", "tbd", "todo"}
_VERSIONLESS_SCOPES = {
    "unknown", "not_applicable", "not applicable", "n/a", "na",
    "version_independent", "version-independent", "version independent",
    "all versions", "all supported versions",
}


def _has_explicit_version_scope(value: str) -> bool:
    normalized = value.strip().strip("` ").casefold()
    return (
        normalized in _VERSIONLESS_SCOPES
        or any(normalized.startswith(scope + suffix) for scope in _VERSIONLESS_SCOPES for suffix in (" ", ":", "-"))
        or bool(re.search(r"\d", normalized))
    )


def validate_response(response: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(response, dict):
        return ["response must be an object"]
    mode = response.get("mode", "profile")
    if not isinstance(mode, str) or mode not in _MODES:
        errors.append(f"unsupported mode: {mode}")
        mode = "profile"
    sections = response.get("sections", {})
    if not isinstance(sections, dict):
        errors.append("sections must be an object")
        sections = {}
    if not str(sections.get("answer", "")).strip():
        errors.append("sections.answer is required")
    if mode == "teaching":
        if not str(sections.get("why", "")).strip():
            errors.append("teaching mode requires sections.why")
        if not str(sections.get("evidence_check", "")).strip():
            errors.append("teaching mode requires sections.evidence_check")
    if mode in {"profile", "compact"} and "blocking_unknowns" not in sections:
        errors.append(f"{mode} mode requires sections.blocking_unknowns")
    recommendations = response.get("recommendations", [])
    if not isinstance(recommendations, list):
        errors.append("recommendations must be a list")
        recommendations = []
    answer_text = sections.get("answer", "")
    if not recommendations and isinstance(answer_text, str) and _ACTIONABLE_ADVICE.search(answer_text):
        errors.append("actionable guidance in sections.answer must also be represented as structured recommendations")
    for index, item in enumerate(recommendations):
        if not isinstance(item, dict):
            errors.append(f"recommendations[{index}] must be an object")
            continue
        for field in ("name", "value", "role", "basis", "conditions", "vasp_versions", "evidence_ids"):
            if field not in item:
                errors.append(f"recommendations[{index}] missing {field}")
        for field in ("name", "role", "basis"):
            if field in item and (not isinstance(item[field], str) or not item[field].strip()):
                errors.append(f"recommendations[{index}].{field} must be non-empty text")
        if "value" in item and (item["value"] is None or (isinstance(item["value"], str) and not item["value"].strip())):
            errors.append(f"recommendations[{index}].value must be explicit")
        if "basis" in item and (not isinstance(item["basis"], str) or item["basis"] not in _BASES):
            errors.append(f"recommendations[{index}].basis must be one of {sorted(_BASES)}")
        if "conditions" in item and (
            not isinstance(item["conditions"], list)
            or not item["conditions"]
            or not all(isinstance(value, str) and value.strip() for value in item["conditions"])
        ):
            errors.append(f"recommendations[{index}].conditions must be a non-empty list of explicit conditions")
        elif isinstance(item.get("conditions"), list) and any(
            value.strip().casefold() in _EMPTY_VALUES | {"unknown", "n/a", "not_applicable"}
            for value in item["conditions"] if isinstance(value, str)
        ):
            errors.append(f"recommendations[{index}].conditions cannot be blank or unknown")
        if isinstance(item.get("basis"), str) and item.get("basis") in _EVIDENCE_BASED and not item.get("evidence_ids"):
            errors.append(f"recommendations[{index}] evidence-based basis requires evidence_ids")
        for field in ("vasp_versions", "evidence_ids"):
            if field in item and not isinstance(item[field], list):
                errors.append(f"recommendations[{index}].{field} must be a list")
        if "vasp_versions" in item and isinstance(item["vasp_versions"], list) and (
            not item["vasp_versions"]
            or not all(isinstance(value, str) and _has_explicit_version_scope(value) for value in item["vasp_versions"])
        ):
            errors.append(f"recommendations[{index}].vasp_versions must contain a version or explicit version-independent/unknown/not_applicable scope")
        if (isinstance(item.get("basis"), str) and item.get("basis") in _EVIDENCE_BASED
                and isinstance(item.get("evidence_ids"), list)
                and (not item["evidence_ids"] or not all(
                    isinstance(value, str) and value.strip().casefold() not in _EMPTY_VALUES | {"unknown", "n/a", "not_applicable"}
                    for value in item["evidence_ids"]
                ))):
            errors.append(f"recommendations[{index}].evidence_ids must contain traceable identifiers")
    # These labels are deliberately explicit so callers can surface them in a
    # UI and so a retrieval candidate cannot be mistaken for acceptance.
    forbidden = str(sections.get("answer", "")).casefold()
    if "retrieval candidate" in forbidden and "scientific acceptance" in forbidden:
        errors.append("retrieval candidate must not be presented as scientific acceptance")
    return errors


def check_response(response: dict[str, Any]) -> dict[str, Any]:
    errors = validate_response(response)
    return {"status": "passed" if not errors else "failed", "errors": errors}


_MARKDOWN_FIELDS = ("basis", "conditions", "vasp_versions", "evidence_ids")
_ACTIONABLE_ADVICE = re.compile(
    r"\b(?:recommend(?:ed|ation)?|should|must|set|use|increase|decrease|raise|lower|choose|select|run|relax|calculate|perform|enable|disable|add|remove|replace)\b"
    r"|建议(?:值|采用|设置|使用|先|把)?|应当|需要(?:设置|采用|运行|计算)|设为|设成|改为|提高|降低|采用|设置\s*[:=]"
    r"|\b(?:ENCUT|EDIFFG?|ISMEAR|SIGMA|IBRION|ISIF|NSW|KPOINTS|LREAL|LASPH|ISPIN|LSORBIT)\s*=",
    re.IGNORECASE,
)


def validate_markdown_response(markdown: str) -> list[str]:
    """Check the provenance fields in a rendered recommendation table.

    This remains a structural check: it verifies that the response carries
    declared provenance fields, not that the scientific claims are true.
    Answers without a calculation recommendation need no recommendation table.
    """
    if not isinstance(markdown, str):
        return ["markdown response must be text"]
    lines = markdown.splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.match(r"^#{1,6}\s*(recommendations?|建议|计算建议)\s*$", line.strip(), re.IGNORECASE):
            start = index + 1
            break
    if start is None:
        if _ACTIONABLE_ADVICE.search(markdown):
            return ["actionable calculation advice must be placed under a Recommendations/建议 heading with provenance columns"]
        return []
    section = []
    for line in lines[start:]:
        if re.match(r"^#{1,6}\s+", line):
            break
        section.append(line)
    table_lines = [line for line in section if line.strip().startswith("|")]
    if len(table_lines) < 2:
        return ["recommendations section must use a Markdown table with basis, conditions, vasp_versions, and evidence_ids columns"]
    header = [cell.strip().strip("` ").casefold() for cell in table_lines[0].strip().strip("|").split("|")]
    if not any(field in header for field in ("recommendation", "建议", "parameter", "tag", "step")):
        return ["recommendations table requires a recommendation, parameter, tag, or step column"]
    missing = [field for field in _MARKDOWN_FIELDS if field not in header]
    if missing:
        return ["recommendations table missing columns: " + ", ".join(missing)]
    positions = {field: header.index(field) for field in _MARKDOWN_FIELDS}
    records = []
    recommendation_table_lines = {
        start + offset for offset, line in enumerate(section)
        if line.strip().startswith("|")
    }
    for line in table_lines[1:]:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells):
            continue
        if len(cells) <= max(positions.values()):
            return ["recommendations table row has fewer cells than its header"]
        records.append(cells)
    if not records:
        return ["recommendations table must contain at least one recommendation row"]
    errors = []
    for row_number, cells in enumerate(records, 1):
        for field, position in positions.items():
            value = cells[position].strip().casefold()
            if value in _EMPTY_VALUES:
                errors.append(f"recommendations row {row_number} has no usable {field}")
        basis = cells[positions["basis"]].strip().casefold()
        if basis not in _BASES:
            errors.append(f"recommendations row {row_number} has unsupported basis: {basis}")
        conditions = cells[positions["conditions"]].strip().casefold()
        if conditions in {"unknown", "not_applicable", "n/a"}:
            errors.append(f"recommendations row {row_number} must state applicable conditions or explain why they are not applicable")
        if basis in _EVIDENCE_BASED and cells[positions["evidence_ids"]].strip().casefold() in _EMPTY_VALUES | {"unknown", "n/a", "not_applicable"}:
            errors.append(f"recommendations row {row_number} has evidence basis without a traceable evidence_id")
        if not _has_explicit_version_scope(cells[positions["vasp_versions"]]):
            errors.append(f"recommendations row {row_number} must state a VASP version or explicit version-independent/unknown/not_applicable scope")
    # A valid table does not cover actionable prose elsewhere in the answer.
    # Keep the scan active across later headings and tables. This conservative
    # wording heuristic is only a structural aid for saved text, not a truth
    # detector or an interceptor for unsaved chat responses.
    for index, line in enumerate(lines):
        if index in recommendation_table_lines:
            continue
        if re.match(r"^\s*#{1,6}\s+", line):
            continue
        if _ACTIONABLE_ADVICE.search(line):
            errors.append(f"actionable prose outside the recommendations table at line {index + 1}")
    return errors


def check_markdown_response(markdown: str) -> dict[str, Any]:
    errors = validate_markdown_response(markdown)
    return {"status": "passed" if not errors else "failed", "errors": errors}
