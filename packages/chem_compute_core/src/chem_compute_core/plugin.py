from __future__ import annotations

from dataclasses import dataclass, field

from chem_compute_core.contracts import CalculationEngine


@dataclass
class PluginRegistry:
    """In-memory plugin registry.

    Production persistence belongs to a repository adapter; this class is deliberately small.
    """

    _engines: dict[str, CalculationEngine] = field(default_factory=dict)

    def register(self, engine: CalculationEngine) -> None:
        if engine.engine_id in self._engines:
            raise ValueError(f"engine already registered: {engine.engine_id}")
        self._engines[engine.engine_id] = engine

    def get(self, engine_id: str) -> CalculationEngine:
        try:
            return self._engines[engine_id]
        except KeyError as exc:
            raise KeyError(f"unknown engine: {engine_id}") from exc

    def list_ids(self) -> list[str]:
        return sorted(self._engines)
