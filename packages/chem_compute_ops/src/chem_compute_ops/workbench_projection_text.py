"""Pure compact text, reference and identifier values for workbench projections."""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from chem_compute_ops.workbench_projection_models import (
    _MAX_LIST_ITEMS,
    _MAX_TEXT_LENGTH,
    WorkbenchReference,
)


def _analysis_warnings(value: Any) -> list[Any]:
    if not isinstance(value, Mapping):
        return []
    return _as_list(value.get("scientific_warnings")) + _as_list(value.get("warnings"))


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _safe_messages(values: Sequence[Any]) -> list[str]:
    messages = (_safe_text(value) for value in values if isinstance(value, str) and value.strip())
    return list(dict.fromkeys(message for message in messages if message))[:_MAX_LIST_ITEMS]


def _safe_action_handoffs(value: Any) -> list[dict[str, Any]]:
    """Keep callable handoff metadata bounded and read-only in the projection."""
    if not isinstance(value, list):
        return []
    result: list[dict[str, Any]] = []
    for item in value[:_MAX_LIST_ITEMS]:
        if not isinstance(item, Mapping):
            continue
        action = dict(item)
        for key in ("parameter_sources", "tool_arguments", "preconditions", "evidence_candidate"):
            if key == "preconditions":
                action[key] = _safe_messages(_as_list(action.get(key)))
            elif key == "parameter_sources":
                action[key] = {
                    str(name)[:96]: _safe_text(source)
                    for name, source in dict(action.get(key) or {}).items()
                    if isinstance(source, str)
                }
            elif key == "tool_arguments":
                action[key] = dict(action.get(key) or {})
            elif key == "evidence_candidate" and isinstance(action.get(key), Mapping):
                action[key] = dict(action[key])
        result.append(action)
    return result


def _merge_action_handoffs(
    current: Sequence[Mapping[str, Any]], update: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    values: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in [*current, *update]:
        if not isinstance(item, Mapping):
            continue
        key = (str(item.get("workflow_id")), str(item.get("next_stage")), str(item.get("next_tool")))
        values[key] = dict(item)
    return _safe_action_handoffs(list(values.values()))


def _merge_messages(current: Sequence[str], update: Sequence[str]) -> list[str]:
    return list(dict.fromkeys([*_safe_messages(current), *_safe_messages(update)]))[
        :_MAX_LIST_ITEMS
    ]


def _next_actions(status: str, blockers: Sequence[str]) -> list[str]:
    if blockers or status in {"blocked", "failed"}:
        return ["先处理当前项目操作阻塞原因再继续后续步骤"]
    if status in {"submitted", "running", "planned"}:
        return ["继续观察任务状态 结果到达后会增量更新工作台"]
    return ["检查结果来源和科学警告再决定是否进入后续分析"]


def _replace_by_id(current: Sequence[Any], update: Any, field_name: str) -> list[Any]:
    values = list(current)
    update_id = getattr(update, field_name)
    for index, item in enumerate(values):
        if getattr(item, field_name) == update_id:
            values[index] = update
            return values
    values.append(update)
    return values


def _stable_id(value: str) -> str:
    return "wb." + hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def _identifier(value: str) -> str:
    identifier = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-._")
    if not identifier:
        return _stable_id(value)
    if len(identifier) > 80:
        suffix = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
        return f"{identifier[:67]}-{suffix}"
    return identifier


def _safe_text(value: Any, *, fallback: str = "") -> str:
    text = value.strip() if isinstance(value, str) else ""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(
        r"(?i)\b(password|secret|token|api[_ -]?key|authorization)\b\s*[:=]\s*[^,;\s]+",
        r"\1=[redacted]",
        text,
    )
    text = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [redacted]", text)
    text = re.sub(
        r"(?i)\b([a-z][a-z0-9+.-]*://)[^/@\s:]+:[^/@\s]+@",
        r"\1[redacted]@",
        text,
    )
    text = re.sub(r"(?<![\w])(?:[A-Za-z]:\\|/)[^,;\s]+", "[path]", text)
    return text[:_MAX_TEXT_LENGTH] or fallback


def _safe_reference(value: Any) -> str:
    safe = _safe_text(value, fallback="reference")
    if safe == "[path]" or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", safe):
        return _stable_id(safe)
    return safe


def _real_evidence_reference(value: Any) -> bool:
    """Keep only ordinary evidence IDs; simulation URIs are never evidence."""

    if not isinstance(value, str) or not value.strip():
        return False
    return not value.strip().lower().startswith(("memory://", "fake://"))


def _merge_refs(
    current: Sequence[WorkbenchReference], update: Sequence[WorkbenchReference]
) -> list[WorkbenchReference]:
    values = list(current)
    for item in update:
        values = _replace_by_id(values, item, "ref_id")
    return values


def _status_label(status: str) -> str:
    return {
        "ok": "已返回",
        "completed": "已完成",
        "collected": "已收回",
        "submitted": "已提交",
        "running": "进行中",
        "pending": "排队中",
        "waiting": "等待中",
        "planned": "已规划",
        "blocked": "受阻",
        "cancelled": "已取消",
        "failed": "失败",
        "review": "需复核",
        "unknown": "状态未知",
    }.get(status, "状态未知")


def _result_status(status: str) -> str:
    if status in {"blocked", "failed"}:
        return "failed"
    return "preliminary"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
