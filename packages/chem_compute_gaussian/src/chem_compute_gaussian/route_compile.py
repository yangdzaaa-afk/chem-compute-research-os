from __future__ import annotations

from enum import StrEnum

from chem_compute_core.contracts import EngineFamily
from pydantic import BaseModel, ConfigDict, Field, model_validator


class GaussianJobType(StrEnum):
    OPT = "opt"
    FREQ = "freq"
    OPT_FREQ = "opt_freq"
    SP = "sp"
    IRC = "irc"
    TS = "ts"


_JOB_KEYWORDS: dict[GaussianJobType, str] = {
    GaussianJobType.OPT: "opt",
    GaussianJobType.FREQ: "freq",
    GaussianJobType.OPT_FREQ: "opt freq",
    GaussianJobType.SP: "sp",
    GaussianJobType.IRC: "irc=(calcfc,forward,reverse)",
    GaussianJobType.TS: "opt=(ts,calcfc,noeigentest) freq",
}


class GaussianRoutePreviewRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    task_node_ref: str | None = None
    method_decision_ref: str
    method_profile_ref: str
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    method_ref: str
    basis_ref: str
    job_type: GaussianJobType
    charge_ref: str
    multiplicity_ref: str
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> GaussianRoutePreviewRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(
            self.research_decision_package_ref, "research_decision_package_ref"
        )
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty(self.method_ref, "method_ref")
        _require_non_empty(self.basis_ref, "basis_ref")
        _require_non_empty(self.charge_ref, "charge_ref")
        _require_non_empty(self.multiplicity_ref, "multiplicity_ref")
        return self


class GaussianRoutePreview(BaseModel):
    model_config = ConfigDict(frozen=True)

    preview_id: str
    request_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    method_decision_ref: str
    method_profile_ref: str
    method_profile_engine_family: EngineFamily = EngineFamily.GAUSSIAN
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    method_ref: str
    basis_ref: str
    job_type: GaussianJobType
    charge_ref: str
    multiplicity_ref: str
    route_lines: list[str] = Field(min_length=1)
    source_refs: list[str] = Field(default_factory=list)
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    remote_submit_permitted: bool = False

    @model_validator(mode="after")
    def validate_method_profile_engine(self) -> GaussianRoutePreview:
        if self.method_profile_engine_family != EngineFamily.GAUSSIAN:
            raise ValueError("Gaussian route preview requires a Gaussian method profile")
        return self


def compile_gaussian_route_preview(
    request: GaussianRoutePreviewRequest,
) -> GaussianRoutePreview:
    job_keywords = _JOB_KEYWORDS[request.job_type]
    return GaussianRoutePreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        method_decision_ref=request.method_decision_ref,
        method_profile_ref=request.method_profile_ref,
        method_profile_sha256=request.method_profile_sha256,
        method_ref=request.method_ref,
        basis_ref=request.basis_ref,
        job_type=request.job_type,
        charge_ref=request.charge_ref,
        multiplicity_ref=request.multiplicity_ref,
        route_lines=[f"# {request.method_ref}/{request.basis_ref} {job_keywords}"],
        source_refs=list(request.source_refs),
    )


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
