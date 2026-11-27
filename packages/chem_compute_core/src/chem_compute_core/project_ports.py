"""Ports for ordinary project actions shared by HTTP and MCP adapters."""

from __future__ import annotations

from typing import Any, Protocol


class ProjectEnginePort(Protocol):
    """Execute an existing engine operation without a transport protocol."""

    engine_id: str

    def call(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class ProjectApplicationPort(Protocol):
    """The local workbench and MCP use the same project and task identity."""

    def call(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]: ...

    def is_protected(self, relative_path: str) -> bool: ...
