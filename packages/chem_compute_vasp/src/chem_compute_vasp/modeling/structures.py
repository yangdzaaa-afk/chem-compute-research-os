from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AtomIdentity(BaseModel):
    """Stable identity carried with an atom through candidate transformations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_index: int = Field(ge=0)
    parent_source_index: int | None = Field(default=None, ge=0)
    element: str = Field(min_length=1)
    role: str = Field(min_length=1)
    constraint_identity: str = Field(min_length=1)


class LocalStructureSnapshot(BaseModel):
    """Deterministic, engine-neutral structure payload used by local adapters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    structure_id: str = Field(min_length=1)
    species: tuple[str, ...] = Field(min_length=1)
    lattice_angstrom: tuple[tuple[float, float, float], ...] = Field(min_length=3, max_length=3)
    fractional_coordinates: tuple[tuple[float, float, float], ...] = Field(min_length=1)
    pbc: tuple[bool, bool, bool] = (True, True, True)
    constraints: tuple[tuple[int, ...], ...] = ()
    atom_identity: tuple[AtomIdentity, ...] = Field(default=())
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    def model_copy(self, *, update: Mapping[str, Any] | None = None, deep: bool = False) -> LocalStructureSnapshot:
        updates = dict(update or {})
        payload_fields = {
            "structure_id",
            "species",
            "lattice_angstrom",
            "fractional_coordinates",
            "pbc",
            "constraints",
            "atom_identity",
        }
        if updates.keys() & payload_fields:
            payload = self.model_dump(mode="python", exclude={"content_sha256"})
            payload.update(updates)
            constraints = tuple(tuple(int(value) for value in group) for group in payload["constraints"])
            if any(
                index < 0 or index >= len(payload["species"])
                for group in constraints
                for index in group
            ):
                # Preserve BaseModel.model_copy's legacy unchecked update semantics;
                # downstream structure adapters own their range-specific errors.
                return super().model_copy(update=updates, deep=deep)
            if "constraints" in updates and "atom_identity" not in updates:
                payload["atom_identity"] = tuple(
                    item.model_copy(
                        update={
                            "constraint_identity": _constraint_identity(index, constraints)
                        }
                    )
                    if isinstance(item, AtomIdentity)
                    else AtomIdentity.model_validate(item).model_copy(
                        update={
                            "constraint_identity": _constraint_identity(index, constraints)
                        }
                    )
                    for index, item in enumerate(payload["atom_identity"])
                )
            return type(self).from_payload(**payload)
        return super().model_copy(update=updates, deep=deep)

    @model_validator(mode="before")
    @classmethod
    def upgrade_legacy_snapshot(cls, value: Any) -> Any:
        """Upgrade valid pre-identity snapshots without trusting their old digest."""

        if not isinstance(value, dict) or "atom_identity" in value:
            return value
        legacy_payload: dict[str, Any] = {
            "structure_id": value.get("structure_id"),
            "species": tuple(value.get("species", ())),
            "lattice_angstrom": tuple(
                tuple(float(item) for item in row)
                for row in value.get("lattice_angstrom", ())
            ),
            "fractional_coordinates": tuple(
                tuple(float(item) for item in row)
                for row in value.get("fractional_coordinates", ())
            ),
            "pbc": tuple(value.get("pbc", (True, True, True))),
            "constraints": tuple(
                tuple(int(item) for item in group) for group in value.get("constraints", ())
            ),
        }
        old_hash = value.get("content_sha256")
        if not isinstance(old_hash, str) or old_hash != _payload_hash(legacy_payload):
            raise ValueError("legacy content_sha256 does not match the structure payload")
        atom_identity = tuple(
            AtomIdentity(
                source_index=index,
                element=str(symbol),
                role="unspecified",
                constraint_identity=_constraint_identity(index, legacy_payload["constraints"]),
            )
            for index, symbol in enumerate(legacy_payload["species"])
        )
        upgraded = {
            **legacy_payload,
            "atom_identity": tuple(item.model_dump(mode="json") for item in atom_identity),
        }
        upgraded["content_sha256"] = _payload_hash(upgraded)
        return upgraded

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

    @model_validator(mode="after")
    def validate_identity_and_hash(self) -> LocalStructureSnapshot:
        atom_count = len(self.species)
        if len(self.fractional_coordinates) != atom_count:
            raise ValueError("fractional_coordinates must match the number of atoms")
        identity = self.atom_identity
        if len(identity) != atom_count:
            raise ValueError("atom_identity must match the number of atoms")
        if len({item.source_index for item in identity}) != atom_count:
            raise ValueError("atom_identity source_index values must be unique")
        for symbol, item in zip(self.species, identity, strict=True):
            if item.element != symbol:
                raise ValueError("atom_identity element does not match species order")
        _fixed_constraint_indices(self.constraints, atom_count)
        numeric_values = (
            value
            for row in (*self.lattice_angstrom, *self.fractional_coordinates)
            for value in row
        )
        if any(not math.isfinite(value) for value in numeric_values):
            raise ValueError("structure lattice and coordinates must be finite")
        for index, item in enumerate(identity):
            expected = _constraint_identity(index, self.constraints)
            if item.constraint_identity != expected:
                raise ValueError("atom_identity constraint identity does not match constraints")
        expected_hash = _payload_hash(self.payload())
        if self.content_sha256 != expected_hash:
            raise ValueError("content_sha256 does not match the structure payload")
        return self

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
        atom_identity: list[dict[str, Any] | AtomIdentity]
        | tuple[AtomIdentity, ...]
        | None = None,
    ) -> LocalStructureSnapshot:
        species_tuple = tuple(species)
        constraints_tuple = tuple(tuple(int(v) for v in row) for row in constraints)
        if atom_identity is None:
            identity_tuple = tuple(
                AtomIdentity(
                    source_index=index,
                    element=str(symbol),
                    role="unspecified",
                    constraint_identity=_constraint_identity(index, constraints_tuple),
                )
                for index, symbol in enumerate(species_tuple)
            )
        else:
            identity_tuple = tuple(
                item if isinstance(item, AtomIdentity) else AtomIdentity.model_validate(item)
                for item in atom_identity
            )
        payload: dict[str, Any] = {
            "structure_id": structure_id,
            "species": species_tuple,
            "lattice_angstrom": tuple(tuple(float(v) for v in row) for row in lattice_angstrom),
            "fractional_coordinates": tuple(
                tuple(float(v) for v in row) for row in fractional_coordinates
            ),
            "pbc": tuple(pbc),
            "constraints": constraints_tuple,
            "atom_identity": tuple(item.model_dump(mode="json") for item in identity_tuple),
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


def _fixed_constraint_indices(
    constraints: tuple[tuple[int, ...], ...], atom_count: int
) -> set[int]:
    fixed: set[int] = set()
    for group in constraints:
        for index in group:
            if index < 0 or index >= atom_count:
                raise ValueError(f"constraint atom index out of range: {index} for {atom_count} atoms")
            fixed.add(int(index))
    return fixed


def _constraint_identity(index: int, constraints: tuple[tuple[int, ...], ...]) -> str:
    groups = tuple(str(group_index) for group_index, group in enumerate(constraints) if index in group)
    return "free" if not groups else "fixed:" + ",".join(groups)
