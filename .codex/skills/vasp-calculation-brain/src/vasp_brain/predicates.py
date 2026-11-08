"""Small three-valued predicates for evidence-linked compatibility rules."""
from __future__ import annotations

from .incar import parse_value


def normalize_settings(settings: dict | None) -> dict:
    return {str(key).upper(): parse_value(value) if isinstance(value, str) else value
            for key, value in (settings or {}).items()}


def evaluate(condition: dict, settings: dict) -> bool | None:
    key = condition["tag"]
    if key not in settings:
        return None
    actual, expected = settings[key], condition.get("value")
    operation = condition["op"]
    if operation == "eq":
        return actual == expected
    if operation == "contains":
        return expected in (actual if isinstance(actual, list) else [actual])
    if operation == "lt":
        return actual < expected if type(actual) in (int, float) else None
    if operation == "present":
        return actual is not None
    raise ValueError("unsupported conflict predicate: " + operation)
