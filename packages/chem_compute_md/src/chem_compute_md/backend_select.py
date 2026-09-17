from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

_BACKEND_CAPABILITY_PROFILES: dict[str, dict[str, Any]] = {
    "openmm": {
        "backend_profile_ref": "md.backend.openmm.local.v1",
        "runner_profile_ref": "runner.md.openmm.local.v1",
        "supported_features": [
            "periodic_boundary_conditions",
            "diffusion_analysis",
            "bond_constraints",
            "state_data_reporter",
        ],
        "supported_ensembles": ["NVE", "NVT", "NPT"],
        "trajectory_formats": ["dcd", "pdbx", "xtc"],
    },
    "gromacs": {
        "backend_profile_ref": "md.backend.gromacs.local.v1",
        "runner_profile_ref": "runner.md.gromacs.local.v1",
        "supported_features": [
            "periodic_boundary_conditions",
            "diffusion_analysis",
            "bond_constraints",
            "energy_log",
        ],
        "supported_ensembles": ["NVE", "NVT", "NPT"],
        "trajectory_formats": ["xtc", "trr", "gro"],
    },
    "lammps": {
        "backend_profile_ref": "md.backend.lammps.local.v1",
        "runner_profile_ref": "runner.md.lammps.local.v1",
        "supported_features": [
            "periodic_boundary_conditions",
            "energy_log",
        ],
        "supported_ensembles": ["NVE", "NVT"],
        "trajectory_formats": ["lammpstrj"],
    },
}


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
        for index, feature in enumerate(self.required_features):
            _require_non_empty(feature, f"required_features[{index}]")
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
    backend_profile_ref: str | None = None
    runner_profile_ref: str | None = None
    supported_features: list[str] = Field(default_factory=list)
    unsupported_required_features: list[str] = Field(default_factory=list)
    supported_ensembles: list[str] = Field(default_factory=list)
    trajectory_formats: list[str] = Field(default_factory=list)
    unsupported_reasons: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)
    trajectory_artifact_ref: str | None = None
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"


def preview_md_backend(request: MdBackendPreviewRequest) -> MdBackendPreview:
    selected_backend = _select_backend(
        request.candidate_backends,
        request.required_features,
    )
    profile = _profile_for_backend(selected_backend)
    unsupported_required_features = _unsupported_required_features(
        request.candidate_backends,
        request.required_features,
    )
    unsupported_reasons = _unsupported_reasons(
        selected_backend,
        unsupported_required_features,
    )
    return MdBackendPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        protocol_ref=request.protocol_ref,
        selected_backend=selected_backend,
        candidate_backends=list(request.candidate_backends),
        required_features=list(request.required_features),
        backend_profile_ref=_profile_value(profile, "backend_profile_ref"),
        runner_profile_ref=_profile_value(profile, "runner_profile_ref"),
        supported_features=_profile_list(profile, "supported_features"),
        unsupported_required_features=unsupported_required_features,
        supported_ensembles=_profile_list(profile, "supported_ensembles"),
        trajectory_formats=_profile_list(profile, "trajectory_formats"),
        unsupported_reasons=unsupported_reasons,
        source_refs=list(request.source_refs),
    )


def _select_backend(
    candidate_backends: list[str],
    required_features: list[str],
) -> str | None:
    normalized = {backend.casefold(): backend for backend in candidate_backends}
    for preferred in ("openmm", "gromacs", "lammps"):
        if preferred in normalized and not _missing_features(preferred, required_features):
            return normalized[preferred]
    return None


def _unsupported_required_features(
    candidate_backends: list[str],
    required_features: list[str],
) -> list[str]:
    if not required_features:
        return []
    known_candidates = [
        backend.casefold()
        for backend in candidate_backends
        if backend.casefold() in _BACKEND_CAPABILITY_PROFILES
    ]
    if not known_candidates:
        return list(dict.fromkeys(required_features))
    unsupported = [
        feature
        for feature in required_features
        if all(feature in _missing_features(backend, [feature]) for backend in known_candidates)
    ]
    return list(dict.fromkeys(unsupported))


def _missing_features(backend: str, required_features: list[str]) -> list[str]:
    supported = set(_profile_list(_profile_for_backend(backend), "supported_features"))
    return [feature for feature in required_features if feature not in supported]


def _profile_for_backend(backend: str | None) -> dict[str, Any] | None:
    if backend is None:
        return None
    return _BACKEND_CAPABILITY_PROFILES.get(backend.casefold())


def _profile_value(profile: dict[str, Any] | None, field_name: str) -> str | None:
    value = profile.get(field_name) if profile else None
    return str(value) if value else None


def _profile_list(profile: dict[str, Any] | None, field_name: str) -> list[str]:
    values = profile.get(field_name) if profile else []
    if not isinstance(values, list):
        return []
    return [str(value) for value in values]


def _unsupported_reasons(
    selected_backend: str | None,
    unsupported_required_features: list[str],
) -> list[str]:
    if selected_backend is not None:
        return []
    if unsupported_required_features:
        return [
            "required_features_not_supported:"
            + ",".join(unsupported_required_features)
        ]
    return ["no_supported_backend_candidate"]


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
