from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LocalStructureSnapshot(BaseModel):
    """Deterministic, engine-neutral structure payload used by local adapters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    structure_id: str = Field(min_length=1)
    species: tuple[str, ...] = Field(min_length=1)
    lattice_angstrom: tuple[tuple[float, float, float], ...] = Field(min_length=3, max_length=3)
    fractional_coordinates: tuple[tuple[float, float, float], ...] = Field(min_length=1)
    pbc: tuple[bool, bool, bool] = (True, True, True)
    constraints: tuple[tuple[int, ...], ...] = ()
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("lattice_angstrom")
    @classmethod
    def validate_lattice(
        cls, value: tuple[tuple[float, float, float], ...]
    ) -> tuple[tuple[float, float, float], ...]:
        if any(len(row) != 3 for row in value):
            raise ValueError("lattice rows must contain three values")
        return value

    @field_validator("fractional_coordinates")
    @classmethod
    def validate_coordinates(
        cls, value: tuple[tuple[float, float, float], ...]
    ) -> tuple[tuple[float, float, float], ...]:
        if any(len(row) != 3 for row in value):
            raise ValueError("fractional coordinates must contain three values")
        return value

    @classmethod
    def from_payload(
        cls,
        *,
        structure_id: str,
        species: list[str] | tuple[str, ...],
        lattice_angstrom: list[list[float]] | tuple[tuple[float, float, float], ...],
        fractional_coordinates: list[list[float]] | tuple[tuple[float, float, float], ...],
        pbc: tuple[bool, bool, bool] = (True, True, True),
        constraints: list[list[int]] | tuple[tuple[int, ...], ...] = (),
    ) -> LocalStructureSnapshot:
        payload: dict[str, Any] = {
            "structure_id": structure_id,
            "species": tuple(species),
            "lattice_angstrom": tuple(tuple(float(v) for v in row) for row in lattice_angstrom),
            "fractional_coordinates": tuple(
                tuple(float(v) for v in row) for row in fractional_coordinates
            ),
            "pbc": tuple(pbc),
            "constraints": tuple(tuple(int(v) for v in row) for row in constraints),
        }
        if len(payload["species"]) != len(payload["fractional_coordinates"]):
            raise ValueError("species and fractional_coordinates must have the same length")
        payload["content_sha256"] = _payload_hash(payload)
        return cls(**payload)

    def payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"content_sha256"})


def _payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
