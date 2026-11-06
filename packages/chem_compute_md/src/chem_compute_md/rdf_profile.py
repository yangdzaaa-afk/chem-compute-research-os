"""Explicit GROMACS atom-pair RDF choices, without statistical qualification."""

from __future__ import annotations

import math
import re
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class GromacsRdfParameters(BaseModel):
    """Three-dimensional, periodic atom-group RDF with full density normalization."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    profile_id: ClassVar[str] = "gromacs.rdf.atom-pair.v1"

    analysis_reference: str = Field(min_length=1, max_length=120)
    analysis_selection: str = Field(min_length=1, max_length=120)
    rdf_bin_width_nm: float = Field(gt=0, allow_inf_nan=False)
    rdf_max_radius_nm: float = Field(gt=0, allow_inf_nan=False)
    analysis_start_ps: float = Field(ge=0, allow_inf_nan=False)
    analysis_end_ps: float = Field(gt=0, allow_inf_nan=False)
    rdf_use_exclusions: bool

    @field_validator("analysis_reference", "analysis_selection")
    @classmethod
    def atom_group(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _+().:-]{0,119}", value):
            raise ValueError("static_atom_group_name_or_id_required")
        return value

    @model_validator(mode="after")
    def validate_window(self) -> GromacsRdfParameters:
        bins = self.rdf_max_radius_nm / self.rdf_bin_width_nm
        if not math.isfinite(bins) or not 1 <= bins <= 100_000:
            raise ValueError("rdf_bin_count_must_be_between_1_and_100000")
        if self.analysis_end_ps <= self.analysis_start_ps:
            raise ValueError("rdf_time_window_must_increase")
        return self

    @staticmethod
    def group_expression(value: str) -> str:
        return f"group {value}" if value.isdecimal() else f'group "{value}"'

    def observation(self) -> dict[str, Any]:
        return {
            **self.model_dump(),
            "profile_id": self.profile_id,
            "normalization": "rdf",
            "position_type": "atom",
            "periodic": True,
            "dimensions": 3,
            "distance_unit": "nm",
            "time_unit": "ps",
            "qualification": "observable_not_statistical_acceptance",
        }
