"""Pure JSON, identity, graph and scalar operations for research plans."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from chem_compute_campaign.autonomous_models import (
        AutonomousResearchRequest,
        AutonomousToolStep,
    )


def _validate_json_value(value: Any, *, _path: str = "value") -> None:
    """Reject non-JSON answer objects before they can affect plan identity."""

    import math

    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{_path} must contain finite JSON numbers")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, _path=f"{_path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{_path} object keys must be strings")
            _validate_json_value(item, _path=f"{_path}.{key}")
        return
    raise ValueError(f"{_path} must be JSON-compatible")


def _md_path_invalid(value: str) -> bool:
    return (
        not value
        or "\\" in value
        or ".." in value.split("/")
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or value.startswith("//")
    )


def _optional_unit(value: Mapping[str, Any]) -> str | None:
    for key in ("unit", "units"):
        unit = value.get(key)
        if isinstance(unit, str) and unit.strip():
            return unit.strip()
    return None


def _safe_observation_key(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "_", value.strip())
    return normalized.strip("_")[:96] or "observation"


def _unique_strings(values: Sequence[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        item = value.strip()
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _scope_string(scope: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = scope.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _plan_id_for_request(request: AutonomousResearchRequest) -> str:
    """Hash logical intent; preview/execution switches are runtime controls."""

    import hashlib
    import json

    if request.recipe_id is not None:
        # Persisted recipe identity uses only inputs that the MCP plan stores
        # and that the registered recipe consumes.
        logical: dict[str, Any] = {
            "research_question": request.research_question,
            "available_resources": request.available_resources,
            "recipe_id": request.recipe_id,
            "recipe_inputs": request.recipe_inputs,
        }
        if request.planning_context:
            logical["planning_context"] = request.planning_context
    else:
        logical = request.model_dump(mode="json")
        logical.pop("execute_requested", None)
        logical.pop("recipe_id", None)
        logical.pop("recipe_inputs", None)
        for step in logical["steps"]:
            step["arguments"].pop("execute", None)
            if not step["after_terminal"]:
                step.pop("after_terminal")
    canonical = json.dumps(logical, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "research-plan." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def _validate_acyclic(steps: Sequence[AutonomousToolStep]) -> None:
    state: dict[str, int] = {}
    by_id = {step.step_id: step for step in steps}

    def visit(step_id: str) -> None:
        marker = state.get(step_id, 0)
        if marker == 1:
            raise ValueError("tool steps contain a dependency cycle")
        if marker == 2:
            return
        state[step_id] = 1
        for dependency in by_id[step_id].depends_on + by_id[step_id].after_terminal:
            visit(dependency)
        state[step_id] = 2

    for step_id in by_id:
        visit(step_id)


def _topological_order(steps: Sequence[AutonomousToolStep]) -> list[AutonomousToolStep]:
    by_id = {step.step_id: step for step in steps}
    ordered: list[AutonomousToolStep] = []
    seen: set[str] = set()

    def visit(step_id: str) -> None:
        if step_id in seen:
            return
        for dependency in by_id[step_id].depends_on + by_id[step_id].after_terminal:
            visit(dependency)
        seen.add(step_id)
        ordered.append(by_id[step_id])

    for step in steps:
        visit(step.step_id)
    return ordered
