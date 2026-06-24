from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

LOCAL_EVIDENCE_CEILINGS = {"dry_run", "fixture_replay", "parser_replay", "local_preview"}


class ProvenanceEventCreate(BaseModel):
    provenance_event_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    subject_ref: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    timestamp: datetime
    input_refs: list[str] = Field(default_factory=list)
    output_refs: list[str] = Field(min_length=1)
    state_before: str | None = None
    state_after: str | None = None
    evidence_level: str = "dry_run"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evidence_level")
    @classmethod
    def validate_evidence_level(cls, evidence_level: str) -> str:
        if evidence_level not in LOCAL_EVIDENCE_CEILINGS:
            raise ValueError("evidence_level exceeds local fixture boundary")
        return evidence_level


class ProvenanceEventModel(ProvenanceEventCreate):
    pass


def build_provenance_event(request: ProvenanceEventCreate) -> ProvenanceEventModel:
    return ProvenanceEventModel(**request.model_dump())
