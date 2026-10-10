"""Execution-mode contracts shared by user-facing compute entrypoints."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from enum import StrEnum


class ExecutionMode(StrEnum):
    """Controls how much durable governance a call must carry."""

    ASSIST = "assist"
    REPRODUCIBLE = "reproducible"
    CONTROLLED = "controlled"


_MODE_ALIASES = {
    "explore": ExecutionMode.ASSIST,
    "exploration": ExecutionMode.ASSIST,
    "repro": ExecutionMode.REPRODUCIBLE,
    "reproducibility": ExecutionMode.REPRODUCIBLE,
    "strict": ExecutionMode.CONTROLLED,
    "control": ExecutionMode.CONTROLLED,
}
_ACTIVE_EXECUTION_MODE: ContextVar[ExecutionMode | None] = ContextVar(
    "chem_compute_active_execution_mode", default=None
)


def normalize_execution_mode(
    value: object, *, default: ExecutionMode | str | None = None
) -> ExecutionMode:
    """Normalize a request or environment value and reject unknown modes."""

    if value is None or (isinstance(value, str) and not value.strip()):
        value = default if default is not None else os.environ.get("CHEM_COMPUTE_EXECUTION_MODE")
    if value is None or (isinstance(value, str) and not value.strip()):
        return ExecutionMode.ASSIST
    if isinstance(value, ExecutionMode):
        return value
    text = str(value).strip().lower().replace("_", "-")
    try:
        return ExecutionMode(text)
    except ValueError:
        try:
            return _MODE_ALIASES[text]
        except KeyError as exc:
            allowed = ", ".join(item.value for item in ExecutionMode)
            raise ValueError(
                f"unknown execution mode {value!r}; expected one of: {allowed}"
            ) from exc


def configured_execution_mode() -> ExecutionMode:
    """Resolve the process default, failing safe to controlled on bad config."""

    raw = os.environ.get("CHEM_COMPUTE_EXECUTION_MODE")
    if raw is None or not raw.strip():
        return ExecutionMode.ASSIST
    try:
        return normalize_execution_mode(raw)
    except ValueError:
        return ExecutionMode.CONTROLLED


def active_execution_mode() -> ExecutionMode | None:
    return _ACTIVE_EXECUTION_MODE.get()


@contextmanager
def execution_mode_scope(mode: ExecutionMode | str) -> Iterator[None]:
    token = _ACTIVE_EXECUTION_MODE.set(normalize_execution_mode(mode))
    try:
        yield
    finally:
        _ACTIVE_EXECUTION_MODE.reset(token)


__all__ = [
    "ExecutionMode",
    "active_execution_mode",
    "configured_execution_mode",
    "execution_mode_scope",
    "normalize_execution_mode",
]
