"""Stable projection schemas shared by presentation reducers and persistence."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from chem_compute_core.stage_response import stage_response_from_payload
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ops.workbench_result_notes import WorkbenchResultNote

ResultState = Literal[
    "unavailable",
    "running_observation",
    "observed",
    "needs_review",
    "not_converged",
    "failed",
    "cancelled",
    "engineering_only",
    "internal_review",
    "publication_ready",
]


WORKBENCH_PROJECTION_RELATIVE_PATH = Path(".chem-compute") / "workbench" / "projection.json"


_MAX_TEXT_LENGTH = 160


_MAX_LIST_ITEMS = 32


_MAX_RAW_RESULTS = 256


_IDENTITY_DRIFT_WARNING = "workbench_result_identity_changed"


_IDENTITY_DRIFT_REASON = "当前结果来源身份发生变化; 请重新核对输入和分析版本。"


FIGURE_CAPABILITY_REGISTRY_VERSION = "chem_compute.ops.figure_capabilities.v1"


RESULT_EXPLANATION_SCHEMA_VERSION = "chem_compute.ops.workbench-result-explanation.v1"


QUALIFICATION_BASIS_SCHEMA_VERSION = "chem_compute.ops.workbench-qualification-basis.v2"


FIGURE_CAPABILITY_REGISTRY: tuple[dict[str, object], ...] = (
    {"figure_type": "energy_profile", "chart_type": "step", "domain": "DFT/reaction"},
    {"figure_type": "energy_comparison", "chart_type": "bar", "domain": "DFT"},
    {"figure_type": "adsorption_energy", "chart_type": "bar", "domain": "DFT"},
    {"figure_type": "activation_barrier", "chart_type": "bar", "domain": "DFT/NEB"},
    {"figure_type": "convergence_curve", "chart_type": "line", "domain": "SCF/geometry"},
    {"figure_type": "dos", "chart_type": "line", "domain": "electronic_structure"},
    {"figure_type": "band_structure", "chart_type": "line", "domain": "electronic_structure"},
    {"figure_type": "phonon_dispersion", "chart_type": "line", "domain": "phonon"},
    {"figure_type": "rdf", "chart_type": "line", "domain": "MD"},
    {"figure_type": "coordination_number", "chart_type": "line", "domain": "MD"},
    {"figure_type": "md_timeseries", "chart_type": "line", "domain": "MD"},
    {"figure_type": "ml_parity", "chart_type": "scatter", "domain": "ML"},
    {"figure_type": "spectrum", "chart_type": "line", "domain": "spectroscopy"},
    {"figure_type": "custom_xy", "chart_type": "scatter", "domain": "generic"},
)


def figure_capability_registry() -> dict[str, object]:
    """Return a JSON-safe snapshot of registered scientific figure capabilities."""

    return {
        "schema_version": FIGURE_CAPABILITY_REGISTRY_VERSION,
        "capabilities": [dict(item) for item in FIGURE_CAPABILITY_REGISTRY],
        "extensible": True,
        "scientific_qualification": "caller_and_engine_gates_required",
    }


class WorkbenchReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref_id: str = Field(min_length=1)
    ref_type: str = Field(min_length=1)


class WorkbenchEnergyPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] = Field(default_factory=list)
    calculation_id: str | None = None
    analysis_id: str | None = None
    input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    analysis_input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    output_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    output_origin: str | None = None
    point_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    order: int = Field(ge=0)
    energy: float | None = None
    relative_energy: float | None = None
    energy_kind: str = "free_energy"
    unit: str = "eV"
    status: str = "pending"
    structure_ref: WorkbenchReference | None = None
    calculation_ref: WorkbenchReference | None = None
    warnings: list[str] = Field(default_factory=list)


class WorkbenchEnergySeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] = Field(default_factory=list)
    series_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    color: str | None = None
    points: list[WorkbenchEnergyPoint] = Field(default_factory=list)


class WorkbenchFigurePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] = Field(default_factory=list)
    calculation_id: str | None = None
    point_id: str = Field(min_length=1)
    x: float | str
    y: float | None = None
    error: float | None = None
    error_low: float | None = None
    error_high: float | None = None
    label: str | None = None
    status: str = "preliminary"
    source_ref: WorkbenchReference | None = None


class WorkbenchFigureSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] = Field(default_factory=list)
    calculation_id: str | None = None
    series_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    color: str | None = None
    points: list[WorkbenchFigurePoint] = Field(default_factory=list)


class WorkbenchFigure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] = Field(default_factory=list)
    calculation_id: str | None = None
    analysis_id: str | None = None
    input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    analysis_input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    output_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    output_origin: str | None = None
    parser_contract: str | None = None
    figure_id: str = Field(min_length=1)
    figure_type: str = Field(min_length=1)
    chart_type: str = Field(min_length=1)
    title: str = Field(min_length=1)
    x_axis_label: str = Field(min_length=1)
    x_axis_unit: str | None = None
    y_axis_label: str = Field(min_length=1)
    y_axis_unit: str | None = None
    series: list[WorkbenchFigureSeries] = Field(default_factory=list)
    data_note: str | None = None
    source_ref: WorkbenchReference | None = None
    capability_version: str = FIGURE_CAPABILITY_REGISTRY_VERSION
    data_status: str = "preliminary"
    export_formats: list[str] = Field(default_factory=lambda: ["svg", "png", "json"])
    point_update: Literal["merge", "replace"] = "merge"


class WorkbenchStage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    status: str = "pending"
    completed: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    result_note: WorkbenchResultNote | None = None


class WorkbenchTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    status: str = "pending"
    completed: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    needs_attention: bool = False
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    current_run_id: str | None = None
    current_calculation_id: str | None = None
    current_event_recorded_at_ns: int = 0
    result_history: list[WorkbenchResultNote] = Field(default_factory=list)
    stages: list[WorkbenchStage] = Field(default_factory=list)


class WorkbenchQualificationDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diagnostic_id: str = Field(min_length=1)
    severity: Literal["blocker", "warning", "diagnostic"]
    scope: Literal["project", "task", "stage", "result_note"]
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    task_id: str | None = None
    stage_id: str | None = None
    source_id: str | None = None


class WorkbenchQualificationBasis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = QUALIFICATION_BASIS_SCHEMA_VERSION
    status: str = Field(min_length=1)
    qualification_ceiling: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    authoritative_refs: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
    diagnostic_details: list[WorkbenchQualificationDiagnostic] = Field(default_factory=list)
    missing_checks: list[str] = Field(default_factory=list)


class WorkbenchResultExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = RESULT_EXPLANATION_SCHEMA_VERSION
    state: str = Field(min_length=1)
    qualification_ceiling: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    allowed_use: str = Field(min_length=1)
    scientific_boundary: str = Field(min_length=1)
    next_actions: list[str] = Field(default_factory=list)
    next_action_handoffs: list[dict[str, Any]] = Field(default_factory=list)
    qualification_basis: WorkbenchQualificationBasis


class WorkbenchStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] = Field(default_factory=list)
    calculation_id: str | None = None
    analysis_id: str | None = None
    input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    analysis_input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    output_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    output_origin: str | None = None
    geometry_role: Literal["initial", "observed", "unspecified"] = "unspecified"
    structure_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    format: str = Field(min_length=1)
    data: str | None = None
    source_ref: WorkbenchReference | None = None


class ResearchWorkbenchProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "chem_compute.ops.research_workbench.v1"
    workspace_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    updated_at: str | None = None
    projection_state: Literal["live", "stale", "demo", "unavailable", "unspecified"] = "unspecified"
    stale: bool = False
    stale_reason: str | None = None
    qualification_ceiling: str = "not_qualified"
    stage_response: dict[str, Any] = Field(
        default_factory=lambda: stage_response_from_payload(
            {}, default_source_mode="workbench.projection"
        )
    )
    result_state: ResultState = "unavailable"
    result_explanation: WorkbenchResultExplanation | None = None
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    next_action_handoffs: list[dict[str, Any]] = Field(default_factory=list)
    notice_task_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[WorkbenchReference] = Field(default_factory=list)
    authoritative_refs: list[WorkbenchReference] = Field(default_factory=list)
    tasks: list[WorkbenchTask] = Field(default_factory=list)
    structures: list[WorkbenchStructure] = Field(default_factory=list)
    energy_path: list[WorkbenchEnergyPoint] = Field(default_factory=list)
    energy_series: list[WorkbenchEnergySeries] = Field(default_factory=list)
    figures: list[WorkbenchFigure] = Field(default_factory=list)
    raw_results: list[dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="after")
    def derive_result_explanation(self) -> ResearchWorkbenchProjection:
        from chem_compute_ops.workbench_result_qualification import _derive_result_explanation

        self.stage_response = stage_response_from_payload(
            {"stage_response": self.stage_response},
            default_source_mode="workbench.projection",
        )
        self.result_explanation = _derive_result_explanation(self)
        return self
