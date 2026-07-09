from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MdBackendPreviewRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    task_node_ref: str | None = None
    protocol_ref: str
    candidate_backends: list[str] = Field(min_length=1)
    required_features: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MdBackendPreviewRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(
            self.research_decision_package_ref, "research_decision_package_ref"
        )
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        _require_non_empty(self.protocol_ref, "protocol_ref")
        for index, backend in enumerate(self.candidate_backends):
            _require_non_empty(backend, f"candidate_backends[{index}]")
        return self


class MdBackendPreview(BaseModel):
    model_config = ConfigDict(frozen=True)

    preview_id: str
    request_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    protocol_ref: str
    selected_backend: str | None = None
    candidate_backends: list[str] = Field(min_length=1)
    required_features: list[str] = Field(default_factory=list)
    unsupported_reasons: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)
    trajectory_artifact_ref: str | None = None
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"


def preview_md_backend(request: MdBackendPreviewRequest) -> MdBackendPreview:
    selected_backend = _select_backend(request.candidate_backends)
    unsupported_reasons = [] if selected_backend is not None else ["no_supported_backend_candidate"]
    return MdBackendPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        protocol_ref=request.protocol_ref,
        selected_backend=selected_backend,
        candidate_backends=list(request.candidate_backends),
        required_features=list(request.required_features),
        unsupported_reasons=unsupported_reasons,
        source_refs=list(request.source_refs),
    )


def _select_backend(candidate_backends: list[str]) -> str | None:
    normalized = {backend.casefold(): backend for backend in candidate_backends}
    for preferred in ("openmm", "gromacs", "lammps"):
        if preferred in normalized:
            return normalized[preferred]
    return None


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
