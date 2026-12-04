"""Bind declared VASP surface models to hashes from the prepared input manifest."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

MODEL_IDENTITY_SCHEMA = "chem.compute.vasp.surface-model-identity.v1"
MODEL_REQUIRED_INPUT_NAMES = ("POSCAR", "INCAR", "KPOINTS")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_LABEL = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
_FINITE = Annotated[float, Field(allow_inf_nan=False)]
_CELL_VECTOR = Annotated[list[_FINITE], Field(min_length=3, max_length=3)]


class _ModelDeclaration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    adsorbate_name: _LABEL | None
    coverage_monolayers: Annotated[_FINITE, Field(ge=0)]
    slab_layers: Annotated[int, Field(gt=0)]
    fixed_bottom_layers: Annotated[int, Field(ge=0)]
    lattice_angstrom: Annotated[list[_CELL_VECTOR], Field(min_length=3, max_length=3)]
    vacuum_angstrom: Annotated[_FINITE, Field(ge=0)]

    @model_validator(mode="after")
    def validate_surface(self) -> _ModelDeclaration:
        if self.fixed_bottom_layers > self.slab_layers:
            raise ValueError("fixed bottom layers exceed slab layers")
        if (self.adsorbate_name is None) != (self.coverage_monolayers == 0):
            raise ValueError("adsorbate name and coverage must both identify a clean or covered slab")
        a, b, c = self.lattice_angstrom
        normal = (
            b[1] * c[2] - b[2] * c[1],
            b[2] * c[0] - b[0] * c[2],
            b[0] * c[1] - b[1] * c[0],
        )
        volume = sum(x * y for x, y in zip(a, normal, strict=True))
        if not math.isfinite(volume) or abs(volume) < 1e-12:
            raise ValueError("lattice is singular or nonfinite")
        return self


def normalize_model_identity_spec(scientific_spec: object) -> dict[str, Any] | None:
    """Validate the optional declaration before preparation can write inputs."""
    if not isinstance(scientific_spec, Mapping) or "model_identity" not in scientific_spec:
        return None
    try:
        model = _ModelDeclaration.model_validate(scientific_spec["model_identity"])
    except ValidationError as exc:
        raise ValueError("vasp_model_identity_declaration_invalid") from exc
    profile = {}
    for key in ("method_profile", "method_version"):
        value = scientific_spec.get(key)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 160:
            raise ValueError("vasp_model_identity_method_profile_required")
        profile[key] = value.strip()
    return {**model.model_dump(mode="json"), **profile}


def bind_model_identity(scientific_spec: object, input_identity: object) -> dict[str, Any] | None:
    """Use the trusted per-file prepare hashes and a canonical declaration digest."""
    declared = normalize_model_identity_spec(scientific_spec)
    if declared is None:
        return None
    if not isinstance(input_identity, Mapping):
        raise ValueError("vasp_model_identity_input_hashes_missing")
    hashes = {}
    for name, entry in input_identity.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            continue
        digest = entry.get("sha256") if isinstance(entry, Mapping) else None
        if isinstance(digest, str) and _SHA256.fullmatch(digest):
            hashes[name] = digest.lower()
    if not set(MODEL_REQUIRED_INPUT_NAMES).issubset(hashes):
        raise ValueError("vasp_model_identity_input_hashes_missing")
    identity = {"schema_version": MODEL_IDENTITY_SCHEMA, **declared, "input_sha256": hashes}
    canonical = json.dumps(
        identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return {**identity, "model_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest()}
