"""Stable, read-only projection models for the local research workbench.

The workbench consumes this projection rather than engine-specific objects.  A
projection may be refreshed with partial results while preserving prior points,
task summaries, and source references.
"""

# ruff: noqa: RUF001 -- Chinese punctuation in user-facing projection text.

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from chem_compute_core.stage_response import stage_response_from_payload
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import QueueTaskState
from chem_compute_ops.workbench_gaussian_geometry import (
    GEOMETRY_LABELS,
    geometry_tables,
)
from chem_compute_ops.workbench_result_notes import (
    WorkbenchResultNote,
)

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
        self.stage_response = stage_response_from_payload(
            {"stage_response": self.stage_response},
            default_source_mode="workbench.projection",
        )
        self.result_explanation = _derive_result_explanation(self)
        return self


def workbench_projection_path(*args, **kwargs):
    from chem_compute_ops.workbench_projection_store import (
        workbench_projection_path as implementation,
    )

    return implementation(*args, **kwargs)


def record_project_operation_result(*args, **kwargs):
    from chem_compute_ops.workbench_projection_store import (
        record_project_operation_result as implementation,
    )

    return implementation(*args, **kwargs)


def rebuild_project_projection_from_authority(*args, **kwargs):
    from chem_compute_ops.workbench_projection_store import (
        rebuild_project_projection_from_authority as implementation,
    )

    return implementation(*args, **kwargs)


def build_campaign_workbench_observer(
    project_root: str | Path,
    *,
    title: str = "科研工作区",
) -> Any:
    """Build a fail-closed sink for versioned campaign queue observations."""

    def observe(payload: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, Mapping) or payload.get("schema_version") != (
            "chem_compute.campaign_queue_observation.v1"
        ):
            raise ValueError("queue_observation_schema_invalid")
        campaign_id = payload.get("campaign_id")
        graph_id = payload.get("graph_id")
        if not _observation_identifier(campaign_id) or not _observation_identifier(graph_id):
            raise ValueError("queue_observation_identity_invalid")
        tasks = payload.get("tasks")
        if not isinstance(tasks, list) or len(tasks) > 10_000:
            raise ValueError("queue_observation_tasks_invalid")
        records: list[dict[str, Any]] = []
        allowed_states = {item.value for item in QueueTaskState}
        for task in tasks:
            if not isinstance(task, Mapping):
                raise ValueError("queue_observation_task_invalid")
            task_id = task.get("task_id")
            node_id = task.get("node_id")
            state = task.get("state")
            if state not in allowed_states:
                raise ValueError("queue_observation_state_invalid")
            if not _observation_identifier(task_id) or not _observation_identifier(node_id):
                raise ValueError("queue_observation_identity_invalid")
            if task.get("campaign_id") != campaign_id or task.get("graph_id") != graph_id:
                raise ValueError("queue_observation_identity_invalid")
            evidence_refs = task.get("produced_evidence_refs", [])
            if not isinstance(evidence_refs, list) or len(evidence_refs) > _MAX_LIST_ITEMS:
                raise ValueError("queue_observation_reference_invalid")
            if any(not _observation_reference(ref) for ref in evidence_refs):
                raise ValueError("queue_observation_reference_invalid")
            blockers = task.get("blockers", [])
            warnings = task.get("warnings", [])
            next_actions = task.get("next_actions", [])
            if (
                not isinstance(blockers, list)
                or not isinstance(warnings, list)
                or not isinstance(next_actions, list)
            ):
                raise ValueError("queue_observation_message_invalid")
            if not all(
                isinstance(item, str) and _safe_text(item)
                for item in [*blockers, *warnings, *next_actions]
            ):
                raise ValueError("queue_observation_message_invalid")
            run_id = task.get("run_id")
            records.append(
                {
                    "task_id": task_id,
                    "engine": task.get("engine_family") or "unknown",
                    "action": "status",
                    "current_status": state,
                    "status": state,
                    "run_id": run_id,
                    "job_ids": [run_id] if isinstance(run_id, str) else [],
                    "scheduler_terminal_confirmed": state in {"completed", "failed", "cancelled"},
                    "task_blockers": list(blockers)[:_MAX_LIST_ITEMS],
                    "task_warnings": list(warnings)[:_MAX_LIST_ITEMS],
                    "next_actions": list(next_actions)[:_MAX_LIST_ITEMS],
                    "evidence_refs": list(evidence_refs),
                    "qualification_ceiling": "engineering_validation",
                    "event_recorded_at_ns": 0,
                    "source_mode": "campaign_queue_observation",
                    "engineering_only_observation": True,
                }
            )
        path = rebuild_project_projection_from_authority(
            project_root=project_root,
            authority_records=records,
            title=title,
        )
        return {"status": "written", "path": str(path), "task_count": len(records)}

    return observe


def _observation_identifier(value: Any) -> bool:
    return isinstance(value, str) and bool(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", value)
    )


def _observation_reference(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", value))
        and not any(token in value.lower() for token in ("password", "secret", "token=", "api_key"))
    )




def _operation_structures(
    *,
    result: Mapping[str, Any],
    action: str,
    task_key: str,
    calculation_id: str | None,
) -> list[WorkbenchStructure]:
    """Accept bounded inline geometry only when its original file is identified."""
    if action not in {"prepare", "analyze"} and not (
        action == "status" and result.get("intermediate_observation") is True
    ):
        return []
    binding = _output_binding(result)
    sources = binding["input_identity"] if action == "prepare" else binding["output_identity"]
    structures: list[WorkbenchStructure] = []
    for item in _as_list(result.get("visualization_structures"))[:8]:
        if not isinstance(item, Mapping):
            continue
        role: Literal["initial", "observed"] = "initial" if action == "prepare" else "observed"
        name, data, fmt = item.get("source_name"), item.get("data"), item.get("format")
        if (
            item.get("role") != role
            or not isinstance(name, str)
            or name not in sources
            or not isinstance(fmt, str)
            or fmt not in {"xyz", "vasp"}
            or not isinstance(data, str)
            or not 0 < len(data.encode("utf-8")) <= 2_000_000
            or "\x00" in data
        ):
            continue
        lines = data.splitlines()
        if fmt == "xyz":
            try:
                count = int(lines[0])
                if not 0 < count <= 10_000 or len(lines) != count + 2:
                    continue
                for line in lines[2:]:
                    parts = line.split()
                    if len(parts) != 4 or not re.fullmatch(r"[A-Z][a-z]?", parts[0]):
                        raise ValueError("invalid_xyz_atom")
                    if not all(math.isfinite(float(value)) for value in parts[1:]):
                        raise ValueError("invalid_xyz_coordinate")
                lines[1] = (
                    "Initial geometry (angstrom)"
                    if role == "initial"
                    else "Observed geometry (angstrom)"
                )
            except (ValueError, IndexError):
                continue
        elif len(lines) < 8:
            continue
        else:
            lines[0] = "Observed periodic geometry"
        data = "\n".join(lines) + "\n"
        source_hash = sources[name]["sha256"]
        key = json.dumps([task_key, calculation_id, role, source_hash, data], ensure_ascii=False)
        structures.append(
            WorkbenchStructure(
                task_ids=[task_key],
                calculation_id=calculation_id,
                **binding,
                geometry_role=role,
                structure_id="structure." + hashlib.sha256(key.encode()).hexdigest(),
                label=f"{task_key} · {name} · "
                + (
                    "初始模型 · 未经量化优化"
                    if role == "initial"
                    else "输出中最后观察的结构 · 收敛需核查"
                ),
                format=fmt,
                data=data,
                source_ref=WorkbenchReference(ref_id="sha256:" + source_hash, ref_type="artifact"),
            )
        )
    return structures










def _numeric_figures(
    *,
    engine: str,
    task_id: str,
    action: str,
    source_id: str,
    result: Mapping[str, Any],
    previous_figures: Sequence[WorkbenchFigure] = (),
) -> list[WorkbenchFigure]:
    analysis = result.get("analysis_result")
    if not isinstance(analysis, Mapping):
        return []
    candidates = {
        "energy_ev": ("计算能量", "计算能量", "eV", "custom_xy"),
        "last_scf_energy_hartree": ("SCF 总能量", "SCF 总能量", "Hartree", "custom_xy"),
        "diffusion_coefficient": ("扩散系数", "扩散系数", None, "custom_xy"),
    }
    if engine.lower() == "vasp":
        outcar_summary = analysis.get("outcar_summary")
        energy_summary = analysis.get("energy_summary")
        sigma0 = outcar_summary.get("energy_sigma0_ev") if isinstance(outcar_summary, Mapping) else None
        if sigma0 is None and isinstance(energy_summary, Mapping):
            sigma0 = energy_summary.get("energy_sigma0_ev")
        if isinstance(sigma0, (int, float)) and not isinstance(sigma0, bool) and math.isfinite(sigma0):
            candidates["energy_sigma0_ev"] = ("E(sigma→0)", "E(sigma→0)", "eV", "custom_xy")
    figures: list[WorkbenchFigure] = []
    for key, (title, y_label, unit, figure_type) in candidates.items():
        value = analysis.get(key)
        if key == "energy_sigma0_ev":
            outcar_summary = analysis.get("outcar_summary")
            energy_summary = analysis.get("energy_summary")
            value = outcar_summary.get(key) if isinstance(outcar_summary, Mapping) else None
            if value is None and isinstance(energy_summary, Mapping):
                value = energy_summary.get(key)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            continue
        task_key = f"{_identifier(engine)}:{_identifier(task_id)}"
        figure_id = _stable_id(f"figure:{engine}:{task_id}:{key}")
        point = WorkbenchFigurePoint(
            task_ids=[task_key],
            point_id=_stable_id(f"point:{engine}:{task_id}:{action}:{key}"),
            x=f"{task_id} · {'中途观察' if result.get('intermediate_observation') is True else _action_label(action)}",
            y=float(value),
            label=task_id,
            status="preliminary",
            source_ref=WorkbenchReference(ref_id=source_id, ref_type="run") if source_id else None,
        )
        figures.append(
            WorkbenchFigure(
                task_ids=[task_key],
                figure_id=figure_id,
                figure_type=figure_type,
                chart_type="scatter",
                title=f"{engine.upper()} · {task_id} · {title}",
                x_axis_label="任务操作",
                y_axis_label=y_label,
                y_axis_unit=unit,
                data_note=(
                    "VASP OUTCAR TOTEN（电子自由能 F）；E(sigma→0) 在单独图表列出，"
                    "本值是结果观察，不代表科学资格或论文结论。"
                    if engine.lower() == "vasp" and key == "energy_ev"
                    else "VASP OUTCAR E(sigma→0)，与 TOTEN 分开显示；结果观察，不代表科学资格或论文结论。"
                    if engine.lower() == "vasp" and key == "energy_sigma0_ev"
                    else "计算结果观察值 暂不代表科学资格或论文结论"
                ),
                parser_contract=(result.get("parser_contract") if isinstance(result.get("parser_contract"), str) else None),
                point_update="replace",
                series=[
                    WorkbenchFigureSeries(
                        task_ids=[task_key],
                        series_id=_stable_id(f"series:{engine}:{task_id}:{key}"),
                        label=engine.upper(),
                        points=[point],
                    )
                ],
            )
        )
        if result.get("intermediate_observation") is True:
            figures[-1].data_note = "计算运行中的临时能量观察, 不代表最终收敛或自由能结果"
    figures.extend(_xvg_plot_figures(analysis, engine=engine, task_id=task_id))
    figures.extend(_md_sampling_figures(analysis, engine=engine, task_id=task_id))
    figures.extend(_dos_plot_figures(analysis, engine=engine, task_id=task_id))
    if engine == "vasp":
        figures.extend(_vasp_ionic_figures(result, task_id=task_id))
        figures.extend(
            _vasp_force_figures(result, task_id=task_id, previous_figures=previous_figures)
        )
        figures.extend(
            _vasp_temperature_figures(result, task_id=task_id, previous_figures=previous_figures)
        )
        figures.extend(
            _vasp_electronic_figures(result, task_id=task_id, previous_figures=previous_figures)
        )
    if engine == "gaussian":
        figures.extend(_gaussian_geometry_figures(analysis, task_id=task_id, source_id=source_id))
    return figures


def _vasp_force_figures(
    result: Mapping[str, Any],
    *,
    task_id: str,
    previous_figures: Sequence[WorkbenchFigure] = (),
) -> list[WorkbenchFigure]:
    """Plot complete OUTCAR force-block maxima as source-bound observations."""
    analysis = result.get("analysis_result")
    summary = analysis.get("outcar_summary") if isinstance(analysis, Mapping) else None
    identity = _output_binding(result)["output_identity"].get("OUTCAR")
    figure_ids = {
        _stable_id(f"figure:vasp:{task_id}:force:{key}") for key in ("cartesian", "active")
    }
    if not isinstance(summary, Mapping):
        if not any(figure.figure_id in figure_ids for figure in previous_figures):
            return []
        summary = {}
    history = summary.get("force_history")
    history = (
        history
        if identity
        and summary.get("force_history_schema_version")
        == "chem.compute.vasp.outcar-force-history.v1"
        and isinstance(history, list)
        else []
    )
    task_key = f"vasp:{_identifier(task_id)}"
    source = (
        WorkbenchReference(ref_id="sha256:" + identity["sha256"], ref_type="artifact")
        if identity
        else None
    )
    segments: list[list[tuple[int, int, Any]]] = []
    current: list[tuple[int, int, Any]] = []
    previous = None
    for index, row in enumerate(history):
        step = row.get("step") if isinstance(row, Mapping) else None
        if type(step) is not int or step <= 0:
            if current:
                segments.append(current)
                current = []
            previous = None
            continue
        if previous is not None and step <= previous:
            segments.append(current)
            current = []
        current.append((index, step, row))
        previous = step
    if current:
        segments.append(current)

    def finite(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            return float(value) if math.isfinite(value) else None
        except OverflowError:
            return None

    note = (
        "OUTCAR完整TOTAL-FORCE块的逐步力观察（解析版本 chem.compute.vasp.outcar-force-history.v1）；"
        "不代表收敛合格、科学资格或论文结论\uff1b"
        "仅保留已完成力块的最大力\uff0c活动自由度最大力按解析器提供的约束摘要记录。"
        "缺失值留空\uff0c步号不递增或无效处断段\uff0c不排序、不补值、不自动判定失败。"
    )
    if not segments:
        note += "本次快照未获得已绑定来源的有效完整力块\uff0c不能沿用旧曲线。"
    figures = []
    for key, title, label, field in (
        ("cartesian", "逐离子步最大笛卡尔力", "最大笛卡尔力", "max_force_ev_per_ang"),
        ("active", "逐离子步最大活动力", "最大活动力", "active_max_force_ev_per_ang"),
    ):
        figures.append(
            WorkbenchFigure(
                task_ids=[task_key],
                figure_id=_stable_id(f"figure:vasp:{task_id}:force:{key}"),
                figure_type="convergence_curve",
                chart_type="line",
                title=f"VASP · {task_id} · {title}",
                x_axis_label="完整力块顺序号",
                y_axis_label=label,
                y_axis_unit="eV/Å",
                data_note=note,
                source_ref=source,
                data_status="preliminary" if segments else "unavailable",
                point_update="replace",
                series=[
                    WorkbenchFigureSeries(
                        task_ids=[task_key],
                        series_id=_stable_id(f"force:{task_id}:{key}:segment:{order}"),
                        label=f"OUTCAR · 观察段 {order + 1}",
                        points=[
                            WorkbenchFigurePoint(
                                task_ids=[task_key],
                                point_id=_stable_id(f"force:{task_id}:{key}:{index}"),
                                x=step,
                                y=finite(row.get(field)),
                                label=f"完整力块 {index + 1} · 序号 {step}",
                                source_ref=source,
                            )
                            for index, step, row in segment
                        ],
                    )
                    for order, segment in enumerate(segments)
                ],
            )
        )
    return figures


def _vasp_temperature_figures(
    result: Mapping[str, Any],
    *,
    task_id: str,
    previous_figures: Sequence[WorkbenchFigure] = (),
) -> list[WorkbenchFigure]:
    """Plot explicit OUTCAR AIMD temperature observations bound to OUTCAR."""
    analysis = result.get("analysis_result")
    summary = analysis.get("outcar_summary") if isinstance(analysis, Mapping) else None
    identity = _output_binding(result)["output_identity"].get("OUTCAR")
    figure_id = _stable_id(f"figure:vasp:{task_id}:aimd_temperature")
    if not isinstance(summary, Mapping):
        if not any(figure.figure_id == figure_id for figure in previous_figures):
            return []
        summary = {}
    history = summary.get("aimd_temperature_history")
    bound = (
        identity
        and summary.get("source_sha256") == identity["sha256"]
        and summary.get("aimd_temperature_history_schema_version")
        == "chem.compute.vasp.outcar-aimd-temperature.v1"
        and isinstance(history, list)
    )
    history = history if bound and isinstance(history, list) else []
    task_key = f"vasp:{_identifier(task_id)}"
    source = (
        WorkbenchReference(ref_id="sha256:" + identity["sha256"], ref_type="artifact")
        if identity
        else None
    )

    def finite_kelvin(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            value = float(value)
        except OverflowError:
            return None
        return value if math.isfinite(value) and value >= 0 else None

    points = []
    for index, row in enumerate(history):
        if not isinstance(row, Mapping):
            continue
        value = finite_kelvin(row.get("temperature_k"))
        if value is None:
            continue
        points.append(
            WorkbenchFigurePoint(
                task_ids=[task_key],
                point_id=_stable_id(f"aimd-temperature:{task_id}:{index}"),
                x=index + 1,
                y=value,
                label=f"温度观察 {index + 1}",
                source_ref=source,
            )
        )
    note = (
        "OUTCAR中明确标记T=或temperature T=的瞬时温度观察\uff1b横轴是记录出现顺序\uff0c"
        "不代表恒温器设置正确、热平衡完成、采样充分、热力学收敛或科学资格。"
        "仅保留已绑定来源的有限非负Kelvin值\uff0c不从动能、目标温度或平均值反推。"
        "本曲线属于preliminary观察\uff0c不代表AIMD结果或论文结论。"
    )
    if not points:
        note += "本次快照未获得已绑定来源的有效温度观察\uff0c不能沿用旧曲线。"
    return [
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=figure_id,
            figure_type="convergence_curve",
            chart_type="line",
            title=f"VASP · {task_id} · AIMD瞬时温度观察",
            x_axis_label="温度记录出现顺序",
            y_axis_label="瞬时温度",
            y_axis_unit="K",
            data_note=note,
            source_ref=source,
            data_status="preliminary" if points else "unavailable",
            point_update="replace",
            series=(
                [
                    WorkbenchFigureSeries(
                        task_ids=[task_key],
                        series_id=_stable_id(f"aimd-temperature:{task_id}:series"),
                        label="OUTCAR · 温度观察",
                        points=points,
                    )
                ]
                if points
                else []
            ),
        )
    ]


def _vasp_ionic_figures(result: Mapping[str, Any], *, task_id: str) -> list[WorkbenchFigure]:
    """Plot observed OSZICAR ionic values, without inferring convergence."""
    analysis = result.get("analysis_result")
    summary = analysis.get("oszicar_summary") if isinstance(analysis, Mapping) else None
    rows = summary.get("ionic_steps") if isinstance(summary, Mapping) else None
    identity = _output_binding(result)["output_identity"].get("OSZICAR")
    files = analysis.get("files") if isinstance(analysis, Mapping) else None
    observed_files = isinstance(files, Mapping) and "OSZICAR" in files
    if not isinstance(summary, Mapping) or (not identity and not observed_files):
        return []
    rows = rows if isinstance(rows, list) and identity else []
    source = (
        WorkbenchReference(ref_id="sha256:" + identity["sha256"], ref_type="artifact")
        if identity
        else None
    )
    task_key = f"vasp:{_identifier(task_id)}"
    segments: list[list[tuple[int, int, Any]]] = []
    current: list[tuple[int, int, Any]] = []
    previous = None
    for index, row in enumerate(rows[-128:], start=max(0, len(rows) - 128)):
        step = row.get("step") if isinstance(row, Mapping) else None
        if type(step) is not int or step <= 0:
            if current:
                segments.append(current)
                current = []
            previous = None
            continue
        if previous is not None and step <= previous:
            segments.append(current)
            current = []
        current.append((index, step, row))
        previous = step
    if current:
        segments.append(current)

    def finite(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            return float(value) if math.isfinite(value) else None
        except OverflowError:
            return None

    note = (
        "OSZICAR离子步观察；F是电子自由能，不是热化学自由能；"
        "汇总行d E保留原值、含义依计算模式\uff0c不能一概作为相邻离子能量差\uff0c"
        "也不是电子步dE或几何力阈值。缺失值留空\uff0c步号不递增或无效处断段\uff1b"
        "曲线非单调不自动判失败。"
    )
    if not segments:
        note += "本次快照未获得已绑定来源的有效OSZICAR离子步记录\uff0c不能沿用旧曲线。"
    if len(rows) > 128:
        note += f"已截断\uff1a共{len(rows)}条记录\uff0c仅显示末128条\uff0c保留原步号。"
    figures = []
    for field, title, label in (
        ("free_energy", "离子步电子自由能", "电子自由能 F"),
        ("delta_e", "离子步汇总 d E", "离子步汇总 d E\uff08原值\uff09"),
    ):
        figures.append(
            WorkbenchFigure(
                task_ids=[task_key],
                figure_id=_stable_id(f"figure:vasp:{task_id}:ionic:{field}"),
                figure_type="convergence_curve",
                chart_type="line",
                title=f"VASP · {task_id} · {title}",
                x_axis_label="原始离子步序号",
                y_axis_label=label,
                y_axis_unit="eV",
                data_note=note,
                source_ref=source,
                data_status="preliminary" if segments else "unavailable",
                point_update="replace",
                series=[
                    WorkbenchFigureSeries(
                        task_ids=[task_key],
                        series_id=_stable_id(f"ionic:{task_id}:{field}:segment:{order}"),
                        label=f"OSZICAR · 观察段 {order + 1}",
                        points=[
                            WorkbenchFigurePoint(
                                task_ids=[task_key],
                                point_id=_stable_id(f"ionic:{task_id}:{field}:{index}"),
                                x=step,
                                y=finite(row.get(field)),
                                label=f"记录 {index + 1} · 离子步 {step}",
                                source_ref=source,
                            )
                            for index, step, row in segment
                        ],
                    )
                    for order, segment in enumerate(segments)
                ],
            )
        )
    return figures


def _vasp_electronic_figures(
    result: Mapping[str, Any],
    *,
    task_id: str,
    previous_figures: Sequence[WorkbenchFigure] = (),
) -> list[WorkbenchFigure]:
    analysis = result.get("analysis_result")
    summary = analysis.get("oszicar_summary") if isinstance(analysis, Mapping) else None
    history = summary.get("electronic_history") if isinstance(summary, Mapping) else None
    if not isinstance(history, Mapping):
        ids = {
            _stable_id(f"figure:vasp:{task_id}:electronic:{key}") for key in ("energy", "changes")
        }
        if not any(figure.figure_id in ids for figure in previous_figures):
            return []
        history = {}
    identity = _output_binding(result)["output_identity"].get("OSZICAR")
    bound = (
        identity
        and history.get("source_sha256") == identity["sha256"]
        and history.get("schema_version") == "chem.compute.vasp.oszicar-electronic.v1"
        and history.get("status") == "available"
    )
    cycles = history.get("cycles")
    cycles = cycles if bound and isinstance(cycles, list) else []
    segments: list[tuple[Any, list[tuple[int, int, Any]]]] = []
    truncated = len(cycles) > 8
    for cycle in cycles[-8:]:
        if not isinstance(cycle, Mapping) or type(cycle.get("record_index")) is not int:
            continue
        rows = cycle.get("steps")
        if not isinstance(rows, list):
            continue
        truncated |= len(rows) > 128
        current: list[tuple[int, int, Any]] = []
        previous = None
        for index, row in enumerate(rows[-128:], start=max(0, len(rows) - 128)):
            step = row.get("N") if isinstance(row, Mapping) else None
            if type(step) is not int or step <= 0 or (previous is not None and step <= previous):
                if current:
                    segments.append((cycle["record_index"], current))
                    current = []
                previous = None
            if type(step) is not int or step <= 0:
                continue
            current.append((index, step, row))
            previous = step
        if current:
            segments.append((cycle["record_index"], current))
    truncated |= len(segments) > 8
    segments = segments[-8:]

    def finite(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            return float(value) if math.isfinite(value) else None
        except OverflowError:
            return None

    valid = any(
        finite(row.get(field)) is not None
        for _, segment in segments
        for _, _, row in segment
        for field in ("E", "dE", "deps")
    )
    note = (
        "OSZICAR电子自洽观察, 不代表收敛合格; E/dE/d eps均保留带符号原值, "
        "不是离子步汇总d E或热化学自由能。循环记录按解析顺序编号, 不推断真实离子步; "
        "缺失值留空, 循环边界及无效或非递增N处断段, 不平滑/补值或自动判定失败。"
    )
    if truncated:
        note += "已截断: 最近8个循环内至多显示末8个连续段, 每循环末128条; 保留原电子N。"
    if not valid:
        note += "本次无已绑定来源的有效电子观察, 不能沿用旧曲线。"
        segments = []
    source = (
        WorkbenchReference(ref_id="sha256:" + identity["sha256"], ref_type="artifact")
        if identity
        else None
    )
    task_key = f"vasp:{_identifier(task_id)}"

    def figure(key: str, title: str, label: str, fields: tuple[str, ...]) -> WorkbenchFigure:
        field_valid = any(
            finite(row.get(field)) is not None
            for _, segment in segments
            for _, _, row in segment
            for field in fields
        )
        return WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"figure:vasp:{task_id}:electronic:{key}"),
            figure_type="convergence_curve",
            chart_type="line",
            title=f"VASP · {task_id} · 电子自洽{title}",
            x_axis_label="原始电子迭代 N",
            y_axis_label=label,
            y_axis_unit="eV",
            data_note=note if field_valid else note + "本图缺少有效值, 不能沿用旧曲线。",
            source_ref=source,
            data_status="preliminary" if field_valid else "unavailable",
            point_update="replace",
            series=[
                WorkbenchFigureSeries(
                    task_ids=[task_key],
                    series_id=_stable_id(f"scf:{task_id}:{field}:{cycle}:{order}"),
                    label=f"循环记录 {cycle} · 段 {order + 1} · {field}",
                    points=[
                        WorkbenchFigurePoint(
                            task_ids=[task_key],
                            point_id=_stable_id(f"scf:{task_id}:{field}:{cycle}:{index}"),
                            x=step,
                            y=finite(row.get(field)),
                            label=f"循环记录 {cycle} · 记录 {index + 1} · N={step}",
                            source_ref=source,
                        )
                        for index, step, row in segment
                    ],
                )
                for order, (cycle, segment) in enumerate(segments if field_valid else [])
                for field in fields
            ],
        )

    return [
        figure(key, title, label, fields)
        for key, title, label, fields in (
            ("energy", "电子能量", "电子步自由能 E", ("E",)),
            ("changes", "能量变化", "电子步 dE / d eps", ("dE", "deps")),
        )
    ]


def _gaussian_geometry_figures(
    analysis: Any, *, task_id: str, source_id: str
) -> list[WorkbenchFigure]:
    tables = geometry_tables(analysis)
    if tables is None:
        return []
    task_key = f"gaussian:{_identifier(task_id)}"
    series = []
    for key, label in GEOMETRY_LABELS.items():
        points = [
            WorkbenchFigurePoint(
                task_ids=[task_key],
                point_id=_stable_id(f"geometry:{task_id}:{key}:{table['table_index']}"),
                x=table["table_index"] + 1,
                y=table["rows"].get(key, {}).get("ratio"),
                label=f"检查表 {table['table_index'] + 1} · {label}",
                status="preliminary" if key in table["rows"] else "pending",
                source_ref=WorkbenchReference(ref_id=source_id, ref_type="run")
                if source_id
                else None,
            )
            for table in tables
        ]
        if points:
            series.append(
                WorkbenchFigureSeries(
                    task_ids=[task_key],
                    series_id=_stable_id(f"geometry:{task_id}:{key}"),
                    label=label,
                    points=points,
                )
            )
    if tables:
        series.append(
            WorkbenchFigureSeries(
                task_ids=[task_key],
                series_id=_stable_id(f"geometry:{task_id}:threshold"),
                label="本次阈值",
                color="#555555",
                points=[
                    WorkbenchFigurePoint(
                        task_ids=[task_key],
                        point_id=_stable_id(f"geometry:{task_id}:threshold:{table['table_index']}"),
                        x=table["table_index"] + 1,
                        y=1.0,
                        label="本次阈值",
                        status="preliminary",
                        source_ref=WorkbenchReference(ref_id=source_id, ref_type="run")
                        if source_id
                        else None,
                    )
                    for table in tables
                ],
            )
        )
    return [
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"figure:gaussian:{task_id}:geometry_convergence"),
            figure_type="convergence_curve",
            chart_type="line",
            title=f"Gaussian · {task_id} · 几何判据观察",
            x_axis_label="当前阶段的几何检查表序号",
            y_axis_label="原表值 / 本次阈值",
            y_axis_unit="1",
            point_update="replace",
            series=series,
            data_note="仅当前日志段; 使用打印值与各自阈值的比值, 1 为阈值; 缺项不补值。YES/NO 与优化完成分别查看, 不作为科学合格结论。"
            + (
                " 仅保留最近 128 张检查表。"
                if analysis.get("geometry_convergence", {}).get("history_truncated")
                else ""
            ),
        )
    ]


def _dos_plot_figures(
    analysis: Mapping[str, Any], *, engine: str, task_id: str
) -> list[WorkbenchFigure]:
    plot = analysis.get("plot_data")
    if (
        engine != "vasp"
        or not isinstance(plot, Mapping)
        or plot.get("schema_version") != "chem.compute.vasp.dos-plot.v1"
    ):
        return []
    digest = plot.get("source_sha256")
    fermi = plot.get("fermi_energy_ev")
    projection = plot.get("projection")
    elements = plot.get("elements", [])
    candidates = plot.get("series")
    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
        or plot.get("energy_reference") != "E-E_F"
        or plot.get("x_axis_unit") != "eV"
        or plot.get("y_axis_unit") != "states/eV/cell"
        or isinstance(fermi, bool)
        or not isinstance(fermi, (float, int))
        or not math.isfinite(fermi)
        or not isinstance(projection, str)
        or projection not in {"total", "spd", "element_spd"}
        or not isinstance(elements, list)
        or len(elements) > 4
        or (projection == "element_spd" and not elements)
        or (projection != "element_spd" and bool(elements))
        or any(not isinstance(el, str) or not re.fullmatch(r"[A-Z][a-z]?", el) for el in elements)
        or len(set(elements)) != len(elements)
        or not isinstance(candidates, list)
        or not 1 <= len(candidates) <= 32
    ):
        return []
    source = WorkbenchReference(ref_id=f"sha256:{digest}", ref_type="artifact")
    task_key = f"{_identifier(engine)}:{_identifier(task_id)}"
    slot = json.dumps([engine, task_id, projection, sorted(elements)], ensure_ascii=False)
    series = []
    total_points = 0
    for index, candidate in enumerate(candidates):
        values = candidate.get("points") if isinstance(candidate, Mapping) else None
        if not isinstance(values, list) or not 2 <= len(values) <= 10000:
            return []
        total_points += len(values)
        if total_points > 50000:
            return []
        points = []
        previous = None
        for order, pair in enumerate(values):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v)
                    for v in pair
                )
            ):
                return []
            if previous is not None and pair[0] <= previous:
                return []
            previous = pair[0]
            points.append(
                WorkbenchFigurePoint(
                    task_ids=[task_key],
                    point_id=_stable_id(f"dos:{slot}:{index}:{order}"),
                    x=pair[0],
                    y=pair[1],
                    source_ref=source,
                )
            )
        series.append(
            WorkbenchFigureSeries(
                task_ids=[task_key],
                series_id=_stable_id(f"dos-series:{slot}:{index}"),
                label=_safe_text(candidate.get("label"), fallback=f"DOS {index + 1}"),
                points=points,
            )
        )
    label = {
        "total": "总态密度",
        "spd": "轨道投影态密度",
        "element_spd": f"{' / '.join(elements)} 轨道投影态密度",
    }[projection]
    return [
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"dos-figure:{slot}"),
            figure_type="dos",
            chart_type="line",
            title=f"{task_id} · {label}",
            x_axis_label="E - E_F",
            x_axis_unit="eV",
            y_axis_label="DOS",
            y_axis_unit="states/eV/cell",
            series=series,
            source_ref=source,
            point_update="replace",
            data_note=f"E_F = {fermi:.6g} eV; 原始自旋通道, 未镜像、平滑或归一化; 投影为所选原子在计算晶胞内的总和, 不保证补足总 DOS。方法、收敛与科学用途需另行核查。",
        )
    ]


def _xvg_plot_figures(
    analysis: Mapping[str, Any], *, engine: str, task_id: str
) -> list[WorkbenchFigure]:
    plot = analysis.get("plot_data")
    if not isinstance(plot, Mapping) or plot.get("schema_version") != "chem.compute.md.xvg-plot.v1":
        return []
    digest = plot.get("source_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return []
    source = WorkbenchReference(ref_id=f"sha256:{digest}", ref_type="artifact")
    task_key = f"{_identifier(engine)}:{_identifier(task_id)}"
    candidates = plot.get("series")
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 32:
        return []
    # Keep unlike observables and units separate, including older results without selection.
    identity = {
        "selection": analysis.get("selection"),
        **(
            {"analysis_inputs": _portable_file_identity(analysis.get("analysis_input_identity"))}
            if analysis.get("analysis_input_identity")
            else {}
        ),
        **(
            {"rdf_parameters": analysis.get("rdf_parameters")}
            if analysis.get("analysis_kind") == "rdf"
            else {}
        ),
        **(
            {
                "msd_parameters": analysis.get("msd_parameters"),
                "gromacs_version": analysis.get("gromacs_version"),
                "msd_fit_method": (
                    analysis["parser_parameters"].get("msd_fit_diagnostics")
                    if isinstance(analysis.get("parser_parameters"), Mapping)
                    else None
                ),
            }
            if analysis.get("analysis_kind") == "msd"
            else {}
        ),
        **(
            {"sampling_profile": analysis["sampling_diagnostics"].get("profile_id")}
            if isinstance(analysis.get("sampling_diagnostics"), Mapping)
            else {}
        ),
        "x_axis_label": plot.get("x_axis_label"),
        "y_axis_label": plot.get("y_axis_label"),
        "labels": [item.get("label") for item in candidates if isinstance(item, Mapping)],
    }
    if not identity["selection"]:
        identity["title"] = plot.get("title")
    slot = f"{engine}:{task_id}:{analysis.get('analysis_kind')}:{json.dumps(identity, sort_keys=True, ensure_ascii=False)}"
    series = []
    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, Mapping):
            return []
        values = candidate.get("points")
        if not isinstance(values, list) or not 1 <= len(values) <= 10000:
            return []
        points = []
        for order, pair in enumerate(values):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in pair
                )
            ):
                return []
            points.append(
                WorkbenchFigurePoint(
                    task_ids=[task_key],
                    point_id=_stable_id(f"xvg:{slot}:{index}:{order}"),
                    x=pair[0],
                    y=pair[1],
                    source_ref=source,
                )
            )
        series.append(
            WorkbenchFigureSeries(
                task_ids=[task_key],
                series_id=_stable_id(f"xvg-series:{slot}:{index}"),
                label=_safe_text(candidate.get("label"), fallback=f"数据列 {index + 2}"),
                points=points,
            )
        )
    note = "原文件数据, 统计收敛与科学资格尚未评估"
    parameters = analysis.get("parser_parameters")
    files = parameters.get("input_files") if isinstance(parameters, Mapping) else None
    if analysis.get("analysis_input_identity") and isinstance(files, Mapping):
        labels = {"source": "分析源", "tpr": "TPR", "index": "索引"}
        names = [
            f"{label}: {_safe_text(files[role], fallback='文件名未提供')}"
            for role, label in labels.items()
            if isinstance(files.get(role), str)
        ]
        if names:
            note += "; " + ", ".join(names)
    if plot.get("sampled"):
        note += f"; 原文件 {plot.get('row_count')} 点, 显示最多 {max(len(s.points) for s in series)} 个原始代表点, 保留极值, 未平滑"
    if plot.get("warnings"):
        note += "; 坐标或单位未完整标注"
    title = _safe_text(plot.get("title"), fallback="分析曲线")
    if len(series) == 1 and series[0].label not in title:
        title += f" · {series[0].label}"
    from chem_compute_ops.workbench_msd import msd_fit_figures

    return msd_fit_figures(
        analysis,
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"xvg-figure:{slot}"),
            figure_type="rdf" if analysis.get("analysis_kind") == "rdf" else "md_timeseries",
            chart_type="line",
            title=f"{engine.upper()} · {task_id} · {title}",
            x_axis_label=_safe_text(plot.get("x_axis_label"), fallback="X (单位未标注)"),
            y_axis_label=_safe_text(plot.get("y_axis_label"), fallback="Y (单位未标注)"),
            series=series,
            source_ref=source,
            data_note=note,
            point_update="replace",
        ),
    )


def _numeric_result_rows(
    *,
    analysis: Any,
    source_id: str,
    engine: str,
    task_id: str,
    action: str,
) -> list[dict[str, Any]]:
    if not isinstance(analysis, Mapping):
        return []
    values = {
        "energy_ev": ("计算能量", "eV"),
        "last_scf_energy_hartree": ("SCF 总能量", "Hartree"),
        "max_force_ev_per_ang": ("最大受力", "eV/Å"),
        "diffusion_coefficient": ("扩散系数", ""),
    }
    rows: list[dict[str, Any]] = []
    for key, (label, unit) in values.items():
        value = analysis.get(key)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            continue
        rows.append(
            {
                "result_id": _stable_id(f"metric:{engine}:{task_id}:{action}:{key}"),
                "label": f"{task_id} · {'中途观察 · ' if action == 'status' else ''}{label}",
                "type": key,
                "status": "preliminary",
                "value": f"{value:.8g} {unit}".strip(),
                "source": source_id,
            }
        )
    if engine == "gaussian":
        tables = geometry_tables(analysis)
        if tables is not None:
            latest = tables[-1]["rows"] if tables else {}
            for key, label in GEOMETRY_LABELS.items():
                item = latest.get(key)
                rows.append(
                    {
                        "result_id": _stable_id(f"geometry-metric:{engine}:{task_id}:{key}"),
                        "label": f"{task_id} · {label} / 本次阈值",
                        "type": f"gaussian_geometry_{key}",
                        "status": "preliminary" if item else "pending",
                        "value": f"{item['value']:.6g} / {item['threshold']:.6g} · {'YES' if item['reported_converged'] else 'NO'}"
                        if item
                        else "当前检查表未提供有效值",
                        "source": source_id,
                    }
                )
    return rows


def _free_energy_points(
    *,
    current: ResearchWorkbenchProjection,
    task_id: str,
    task_key: str,
    source_id: str,
    result: Mapping[str, Any],
) -> list[WorkbenchEnergyPoint]:
    analysis = result.get("analysis_result")
    if not isinstance(analysis, Mapping):
        return []
    relative = analysis.get("relative_free_energy_ev")
    reference = analysis.get("reference_state_ref")
    if (
        not isinstance(relative, (int, float))
        or isinstance(relative, bool)
        or not math.isfinite(relative)
    ):
        return []
    if not isinstance(reference, str) or not reference.strip():
        return []
    point_id = _stable_id(f"free-energy:{task_id}:{reference}")
    prior = next((point for point in current.energy_path if point.point_id == point_id), None)
    order = (
        prior.order
        if prior
        else max((point.order for point in current.energy_path), default=-1) + 1
    )
    return [
        WorkbenchEnergyPoint(
            task_ids=[task_key],
            point_id=point_id,
            label=task_id,
            order=order,
            relative_energy=float(relative),
            energy_kind="free_energy",
            unit="eV",
            status="preliminary",
            calculation_ref=WorkbenchReference(ref_id=source_id, ref_type="run")
            if source_id
            else None,
            warnings=["reference_state_bound:" + _safe_reference(reference)],
        )
    ]


def _qualification_ceiling(
    current: str,
    result: Mapping[str, Any],
    *,
    action: str | None = None,
    engine: str | None = None,
) -> str:
    requested = result.get("qualification_ceiling")
    analysis = result.get("analysis_result")
    if isinstance(analysis, Mapping) and isinstance(analysis.get("qualification_ceiling"), str):
        requested = analysis["qualification_ceiling"]
    assessment = result.get("assessment")
    if (
        action == "assess"
        and isinstance(assessment, Mapping)
        and isinstance(assessment.get("qualification_ceiling"), str)
    ):
        requested = assessment["qualification_ceiling"]
    if not isinstance(requested, str) or requested not in _QUALIFICATION_RANK:
        return current if current in _QUALIFICATION_RANK else "not_qualified"
    if (
        action == "status"
        and result.get("source_mode") == "campaign_queue_observation"
        and result.get("engineering_only_observation") is True
    ):
        return requested if requested == "engineering_validation" else current
    if action != "assess" or not _trusted_engineering_assessment(result, engine=engine):
        return current if current in _QUALIFICATION_RANK else "not_qualified"
    return requested if _ceiling_rank(requested) > _ceiling_rank(current) else current


_QUALIFICATION_RANK = {
    "not_qualified": 0,
    "engineering_validation": 1,
    "internal_review": 2,
    "publication_ready": 3,
}


def _ceiling_rank(value: str) -> int:
    return _QUALIFICATION_RANK.get(value, 0)


def _trusted_engineering_assessment(
    result: Mapping[str, Any], *, engine: str | None = None
) -> bool:
    """Require a durable, real VASP assessment before promoting the projection."""
    assessment = result.get("assessment")
    source = assessment if isinstance(assessment, Mapping) else result
    status = source.get("status")
    analysis = source.get("analysis_result")
    if isinstance(analysis, Mapping) and status is None:
        status = analysis.get("status")
    source_mode = source.get("source_mode") or result.get("source_mode")
    assessment_engine = source.get("engine") or result.get("engine") or engine
    event_id = source.get("event_id") or result.get("event_id")
    recorded_at = source.get("event_recorded_at_ns")
    if recorded_at is None:
        recorded_at = result.get("task_event_recorded_at_ns")
    if type(recorded_at) is not int:
        recorded_at = source.get("recorded_at_ns")
    qualification_ceiling = source.get("qualification_ceiling")
    scientific_qualification_passed = source.get("scientific_qualification_passed")
    publication_ready = source.get("publication_ready")
    blockers = source.get("blockers")
    if not isinstance(blockers, list):
        blockers = result.get("blockers")
    return (
        assessment_engine == "vasp"
        and status == "accepted"
        and scientific_qualification_passed is True
        and qualification_ceiling == "engineering_validation"
        and publication_ready is False
        and not _as_list(blockers)
        and not _as_list(result.get("task_blockers"))
        and type(recorded_at) is int
        and recorded_at > 0
        and isinstance(event_id, str)
        and re.fullmatch(r"[a-f0-9]{32}", event_id)
        and isinstance(result.get("calculation_id"), str)
        and re.fullmatch(r"calculation\.[a-f0-9]{64}", result["calculation_id"])
        and result.get("simulation_only") is not True
        and source_mode not in {"fixture", "mock", "local.fake", "local.fake_runner"}
    )


def _derive_result_state(
    *,
    status: str,
    qualification: str,
    blockers: Sequence[str],
    warnings: Sequence[str],
    intermediate: bool = False,
    stale: bool = False,
    has_result: bool = True,
) -> ResultState:
    """Map operation facts to the shared, non-claim result-state vocabulary."""

    if status == "failed":
        return "failed"
    if status == "cancelled":
        return "cancelled"
    diagnostic_codes = [*blockers, *warnings]
    if any(
        "not_converged" in code or code in {"vasp_not_converged", "vasp_electronic_not_converged"}
        for code in diagnostic_codes
        if isinstance(code, str)
    ):
        return "not_converged"
    if stale or blockers or status in {"blocked", "review", "unknown"}:
        return "needs_review"
    if intermediate or status in {"planned", "pending", "waiting", "submitted", "running"}:
        return "running_observation"
    if not has_result:
        return "unavailable"
    if qualification == "publication_ready":
        return "publication_ready"
    if qualification == "internal_review":
        return "internal_review"
    if qualification == "engineering_validation":
        return "engineering_only"
    return "observed"


_RESULT_EXPLANATION_TEXT: dict[str, tuple[str, str]] = {
    "unavailable": (
        "尚未得到可展示的真实结果。",
        "当前内容不能支持科学比较、科学结论或对外发布。",
    ),
    "running_observation": (
        "计算仍在运行，当前数据只是中间观察。",
        "中间数据不代表最终收敛、采样充分或科学资格。",
    ),
    "observed": (
        "已有输出可查看，但科学适用性和证据条件仍需核查。",
        "图形和数值不自动证明收敛、化学合理性或论文可用性。",
    ),
    "needs_review": (
        "已有结果或任务状态需复核。",
        "在阻塞、来源或诊断问题解决前，不应把结果作为科学结论使用。",
    ),
    "not_converged": (
        "当前输出未达到已声明的收敛条件。",
        "未收敛结果只能用于诊断和后续修复，不能作为科学资格或已收敛科学结果。",
    ),
    "failed": (
        "计算任务已失败，已保留可用状态和诊断。",
        "失败记录不等于科学结果，也不应在原因未核实前自动重投。",
    ),
    "cancelled": (
        "计算任务已取消，停止原因和已有输出仍需核对。",
        "取消状态不等于成功完成或科学结果合格。",
    ),
    "engineering_only": (
        "操作和解析链已到达工程验证边界。",
        "工程验证不等于科学资格、论文结论或对外发布许可。",
    ),
    "internal_review": (
        "结果可供内部审查，但仍受内部资格边界限制。",
        "内部审查不等于已接受科学结论或外部发布许可。",
    ),
    "publication_ready": (
        "结果达到发布前核查边界，仍需完成正式发布审查。",
        "该状态不执行 claim release，也不替代人工审查和完整证据包。",
    ),
}


def _qualification_basis_status(
    state: str,
    qualification: str,
    blockers: Sequence[str],
    diagnostics: Sequence[str],
) -> str:
    if blockers or state in {"needs_review", "not_converged", "failed", "cancelled"}:
        return "blocked"
    if diagnostics:
        return "partial"
    if qualification == "not_qualified":
        return "not_evaluated"
    if qualification == "engineering_validation":
        return "engineering_validation"
    if qualification == "internal_review":
        return "internal_review"
    if qualification == "publication_ready":
        return "publication_review"
    return "observed"


def _qualification_basis_summary(status: str) -> str:
    return {
        "blocked": "存在阻塞、失败、未收敛或需复核事实，科学资格不能向上解释。",
        "partial": "已有部分诊断或结果观察，但尚未形成完整的科学资格依据。",
        "not_evaluated": "当前只有结果观察，尚未形成可核验的科学资格依据。",
        "engineering_validation": "当前依据最多支持工程验证，科学门禁仍需按任务目的核查。",
        "internal_review": "当前依据最多支持内部审查，不能作为外部发布批准。",
        "publication_review": "当前仍需正式发布审查，依据对象不等于发布批准。",
        "observed": "当前依据来自已记录的结果观察，科学适用性仍需核查。",
    }.get(status, "资格依据状态未知，按保守边界处理。")


def _qualification_missing_checks(*, state: str, qualification: str, status: str) -> list[str]:
    checks: list[str] = []
    if state in {"unavailable", "running_observation"}:
        checks.append("等待完整结果和来源后再评估科学用途")
    if state in {"needs_review", "not_converged", "failed", "cancelled"}:
        checks.append("处理当前状态和诊断后重新核对科学门禁")
    if state in {"observed", "engineering_only", "internal_review", "publication_ready"}:
        checks.append("按任务目的核对方法适用性、收敛或采样和参考态")
    if qualification == "not_qualified":
        checks.append("尚未提供科学资格评估和完整证据包")
    elif qualification == "engineering_validation":
        checks.append("工程验证上限不能替代任务特定的科学资格核查")
    elif qualification == "internal_review":
        checks.append("内部审查上限不能替代正式发布审查")
    elif qualification == "publication_ready":
        checks.append("仍需完成正式发布审查和 claim release 门禁")
    if status == "blocked" and "处理当前状态和诊断后重新核对科学门禁" not in checks:
        checks.append("先处理已记录的阻塞或诊断")
    return list(dict.fromkeys(checks))


def _build_qualification_basis(
    *,
    state: str,
    qualification: str,
    evidence_refs: Sequence[str],
    authoritative_refs: Sequence[str],
    blockers: Sequence[str],
    diagnostics: Sequence[str],
    diagnostic_details: Sequence[WorkbenchQualificationDiagnostic] = (),
) -> WorkbenchQualificationBasis:
    clean_diagnostics = _safe_messages(diagnostics)
    status = _qualification_basis_status(state, qualification, blockers, clean_diagnostics)
    return WorkbenchQualificationBasis(
        status=status,
        qualification_ceiling=qualification,
        summary=_qualification_basis_summary(status),
        evidence_refs=list(dict.fromkeys(_safe_reference(ref) for ref in evidence_refs if ref)),
        authoritative_refs=list(
            dict.fromkeys(_safe_reference(ref) for ref in authoritative_refs if ref)
        ),
        diagnostics=clean_diagnostics,
        diagnostic_details=list(diagnostic_details),
        missing_checks=_qualification_missing_checks(
            state=state,
            qualification=qualification,
            status=status,
        ),
    )


def _build_result_explanation(
    *,
    state: str,
    qualification: str,
    next_actions: Sequence[str],
    next_action_handoffs: Sequence[Mapping[str, Any]] = (),
    evidence_refs: Sequence[str] = (),
    authoritative_refs: Sequence[str] = (),
    blockers: Sequence[str] = (),
    diagnostics: Sequence[str] = (),
    diagnostic_details: Sequence[WorkbenchQualificationDiagnostic] = (),
) -> WorkbenchResultExplanation:
    summary, boundary = _RESULT_EXPLANATION_TEXT.get(
        state,
        (
            "结果状态未能可靠分类，已按保守边界处理。",
            "未知状态不能支持科学结论、claim release 或对外发布。",
        ),
    )
    qualification_text = {
        "not_qualified": "当前没有已确认的科学资格上限。",
        "engineering_validation": "当前最多用于工程验证和内部诊断。",
        "internal_review": "当前最多用于内部审查。",
        "publication_ready": "当前仍需正式发布审查。",
    }.get(qualification, "资格上限未能核实，按更保守边界处理。")
    actions = _safe_messages(next_actions)
    if not actions:
        actions = ["核对来源、诊断和科学门禁后再决定下一步"]
    return WorkbenchResultExplanation(
        state=state if state in _RESULT_EXPLANATION_TEXT else "unavailable",
        qualification_ceiling=qualification,
        summary=summary,
        allowed_use=qualification_text,
        scientific_boundary=boundary,
        next_actions=actions,
        next_action_handoffs=_safe_action_handoffs(next_action_handoffs),
        qualification_basis=_build_qualification_basis(
            state=state,
            qualification=qualification,
            evidence_refs=evidence_refs,
            authoritative_refs=authoritative_refs,
            blockers=blockers,
            diagnostics=diagnostics,
            diagnostic_details=diagnostic_details,
        ),
    )


def _qualification_diagnostic(
    *,
    severity: Literal["blocker", "warning", "diagnostic"],
    scope: Literal["project", "task", "stage", "result_note"],
    code: object,
    message: object,
    task_id: str | None = None,
    stage_id: str | None = None,
    source_id: str | None = None,
) -> WorkbenchQualificationDiagnostic | None:
    safe_code = _safe_text(code, fallback="unknown_diagnostic")
    safe_message = _safe_text(message, fallback=safe_code)
    safe_task = _safe_text(task_id, fallback="") if task_id else None
    safe_stage = _safe_text(stage_id, fallback="") if stage_id else None
    safe_source = _safe_text(source_id, fallback="") if source_id else None
    return WorkbenchQualificationDiagnostic(
        diagnostic_id=_stable_id(
            "qualification-diagnostic:"
            + "|".join(
                [
                    scope,
                    severity,
                    safe_task or "",
                    safe_stage or "",
                    safe_source or "",
                    safe_code,
                    safe_message,
                ]
            )
        ),
        severity=severity,
        scope=scope,
        code=safe_code,
        message=safe_message,
        task_id=safe_task,
        stage_id=safe_stage,
        source_id=safe_source,
    )


def _projection_diagnostic_details(
    projection: ResearchWorkbenchProjection,
) -> list[WorkbenchQualificationDiagnostic]:
    details: list[WorkbenchQualificationDiagnostic] = []

    def add(
        *,
        severity: Literal["blocker", "warning", "diagnostic"],
        scope: Literal["project", "task", "stage", "result_note"],
        code: object,
        message: object,
        task_id: str | None = None,
        stage_id: str | None = None,
        source_id: str | None = None,
    ) -> None:
        detail = _qualification_diagnostic(
            severity=severity,
            scope=scope,
            code=code,
            message=message,
            task_id=task_id,
            stage_id=stage_id,
            source_id=source_id,
        )
        if detail is not None and detail.diagnostic_id not in {
            item.diagnostic_id for item in details
        }:
            details.append(detail)

    for blocker in projection.blockers:
        add(severity="blocker", scope="project", code=blocker, message=blocker)
    for warning in projection.warnings:
        add(severity="warning", scope="project", code=warning, message=warning)
    for task in projection.tasks:
        for blocker in task.blockers:
            add(
                severity="blocker",
                scope="task",
                code=blocker,
                message=blocker,
                task_id=task.task_id,
            )
        for warning in task.warnings:
            add(
                severity="warning",
                scope="task",
                code=warning,
                message=warning,
                task_id=task.task_id,
            )
        for stage in task.stages:
            for blocker in stage.blockers:
                add(
                    severity="blocker",
                    scope="stage",
                    code=blocker,
                    message=blocker,
                    task_id=task.task_id,
                    stage_id=stage.stage_id,
                )
            for warning in stage.warnings:
                add(
                    severity="warning",
                    scope="stage",
                    code=warning,
                    message=warning,
                    task_id=task.task_id,
                    stage_id=stage.stage_id,
                )
            if stage.result_note:
                for diagnostic in stage.result_note.diagnostics:
                    add(
                        severity="diagnostic" if diagnostic.level == "info" else "warning",
                        scope="result_note",
                        code=diagnostic.code,
                        message=diagnostic.message,
                        task_id=task.task_id,
                        stage_id=stage.stage_id,
                        source_id=stage.result_note.source_id,
                    )
    return details


def _projection_diagnostics(projection: ResearchWorkbenchProjection) -> list[str]:
    return _safe_messages([item.code for item in _projection_diagnostic_details(projection)])


def _projection_blockers(projection: ResearchWorkbenchProjection) -> list[str]:
    blockers = list(projection.blockers)
    for task in projection.tasks:
        blockers.extend(task.blockers)
        for stage in task.stages:
            blockers.extend(stage.blockers)
    return _safe_messages(blockers)


def _derive_result_explanation(
    projection: ResearchWorkbenchProjection,
) -> WorkbenchResultExplanation:
    return _build_result_explanation(
        state=projection.result_state,
        qualification=projection.qualification_ceiling,
        next_actions=projection.next_actions,
        next_action_handoffs=projection.next_action_handoffs,
        evidence_refs=[ref.ref_id for ref in projection.evidence_refs],
        authoritative_refs=[ref.ref_id for ref in projection.authoritative_refs],
        blockers=_projection_blockers(projection),
        diagnostics=_projection_diagnostics(projection),
        diagnostic_details=_projection_diagnostic_details(projection),
    )


def _projection_result_state(projection: ResearchWorkbenchProjection) -> ResultState:
    """Derive one aggregate state from task evidence without upgrading claims."""

    has_result = bool(
        projection.tasks
        or projection.raw_results
        or projection.figures
        or projection.energy_path
        or projection.energy_series
        or projection.structures
    )
    statuses = [task.status for task in projection.tasks]
    stage_items = [stage for task in projection.tasks for stage in task.stages]
    codes = [
        *projection.blockers,
        *projection.warnings,
        *(warning for task in projection.tasks for warning in task.warnings),
        *(blocker for task in projection.tasks for blocker in task.blockers),
        *(warning for stage in stage_items for warning in stage.warnings),
        *(blocker for stage in stage_items for blocker in stage.blockers),
    ]
    if any(status == "failed" for status in statuses) or any(
        stage.status == "failed" for stage in stage_items
    ):
        status = "failed"
    elif any(status == "cancelled" for status in statuses) or any(
        stage.status == "cancelled" for stage in stage_items
    ):
        status = "cancelled"
    elif any(
        "not_converged" in code or code in {"vasp_not_converged", "vasp_electronic_not_converged"}
        for code in codes
        if isinstance(code, str)
    ):
        status = "completed"
        return _derive_result_state(
            status=status,
            qualification=projection.qualification_ceiling,
            blockers=[],
            warnings=["not_converged"],
            stale=projection.stale,
            has_result=has_result,
        )
    elif (
        projection.stale
        or projection.blockers
        or any(
            task.needs_attention or stage.status in {"review", "unknown", "blocked"}
            for task in projection.tasks
            for stage in task.stages
        )
    ):
        status = "review"
    elif any(
        status in {"planned", "pending", "waiting", "submitted", "running"} for status in statuses
    ):
        status = "running"
    else:
        status = "completed" if has_result else "unknown"
    return _derive_result_state(
        status=status,
        qualification=projection.qualification_ceiling,
        blockers=projection.blockers,
        warnings=projection.warnings,
        stale=projection.stale,
        has_result=has_result,
    )


def coerce_workbench_projection(
    value: ResearchWorkbenchProjection | Mapping[str, Any],
) -> ResearchWorkbenchProjection:
    """Validate a projection and derive the state only for legacy payloads."""

    model = (
        value
        if isinstance(value, ResearchWorkbenchProjection)
        else ResearchWorkbenchProjection.model_validate(value)
    )
    if "result_state" not in model.model_fields_set:
        model.result_state = _projection_result_state(model)
    model.result_explanation = _derive_result_explanation(model)
    return model


def _project_status(value: Any) -> str:
    status = value.strip().lower() if isinstance(value, str) else "unknown"
    normalized = {
        "pass": "ok",
        "passed": "ok",
        "success": "ok",
        "ok": "ok",
        "started": "running",
        "partial": "review",
        "created": "planned",
        "prepared": "completed",
        "stage_inputs_prepared": "completed",
        "inputs_recovered": "completed",
        "adopted": "completed",
        "observed": "completed",
        "analyzed": "analyzed",
        "cancel_requested": "running",
        "completed": "completed",
        "collected": "collected",
        "submitted": "submitted",
        "running": "running",
        "planned": "planned",
        "block": "blocked",
        "denied": "blocked",
        "error": "failed",
        "failed": "failed",
        "review": "review",
        "pending": "pending",
        "waiting": "waiting",
        "cancelled": "cancelled",
        "unknown": "unknown",
    }.get(status)
    return normalized or "review"


def _result_scheduler_details(result: Mapping[str, Any]) -> Mapping[str, Any]:
    details = result.get("details")
    return details if isinstance(details, Mapping) else result


def _scheduler_result_rows(
    result: Mapping[str, Any], *, task_id: str, engine: str
) -> list[dict[str, Any]]:
    observation = _result_scheduler_details(result).get("scheduler_observation")
    if (
        not isinstance(observation, Mapping)
        or observation.get("schema_version") != "chem.compute.scheduler-observation.v1"
    ):
        return []
    job_ids = result.get("job_ids") or ([result["job_id"]] if result.get("job_id") else [])
    rows = observation.get("jobs")
    if (
        not job_ids
        or observation.get("job_ids") != job_ids
        or not isinstance(rows, list)
        or len(rows) != len(job_ids)
        or [r.get("job_id") for r in rows if isinstance(r, Mapping)] != job_ids
    ):
        return []
    return [
        {
            "result_id": _stable_id(f"scheduler:{engine}:{task_id}:{row['job_id']}"),
            "label": f"{engine.upper()} 作业 {_safe_reference(row['job_id'])}",
            "type": "scheduler_job_status",
            "status": row.get("status", "unknown"),
            "value": _status_label(row.get("status", "unknown")),
            "source": _safe_reference(row["job_id"]),
        }
        for row in rows
    ]


def _operation_status(result: Mapping[str, Any], *, action: str) -> str:
    status = _project_status(result.get("status"))
    if action != "status":
        return status
    observation = _result_scheduler_details(result).get("scheduler_observation")
    if isinstance(observation, Mapping):
        job_ids = result.get("job_ids") or ([result["job_id"]] if result.get("job_id") else [])
        rows = observation.get("jobs")
        if (
            observation.get("schema_version") != "chem.compute.scheduler-observation.v1"
            or not job_ids
            or observation.get("job_ids") != job_ids
            or not isinstance(rows, list)
            or len(rows) != len(job_ids)
            or [row.get("job_id") for row in rows if isinstance(row, Mapping)] != job_ids
        ):
            return "unknown"
        observed = observation.get("status")
        if observed in {"failed", "cancelled", "completed"}:
            return (
                observed
                if (
                    result.get("scheduler_terminal_confirmed") is True
                    and observation.get("terminal_confirmed") is True
                    and all(row.get("terminal_confirmed") is True for row in rows)
                )
                else "unknown"
            )
        return observed if observed in {"running", "pending", "waiting"} else "unknown"
    scheduler = _result_scheduler_details(result).get("scheduler")
    if not isinstance(scheduler, Mapping):
        return status
    job_id = result.get("job_id")
    if not isinstance(job_id, str) or not job_id or scheduler.get("job_id") != job_id:
        return "unknown"
    observed = _project_status(scheduler.get("status"))
    if observed in {"failed", "cancelled", "completed"}:
        return observed if result.get("scheduler_terminal_confirmed") is True else "unknown"
    if status in {"blocked", "failed"}:
        return status
    return observed if observed in {"running", "pending", "waiting"} else "unknown"


def _stage_status(status: str) -> str:
    if status in {"ok", "completed", "collected"}:
        return "completed"
    return status


def _action_label(action: str) -> str:
    return {
        "prepare": "准备",
        "status": "状态",
        "submit": "提交",
        "collect": "收回结果",
        "analyze": "结果分析",
        "recover": "恢复",
        "cancel": "取消",
    }.get(action, action)


def _source_id(result: Mapping[str, Any], engine: str, task_id: str, action: str) -> str:
    binding = _output_binding(result)
    if action == "analyze" and binding["analysis_id"]:
        return str(binding["analysis_id"])
    for key in ("run_id", "job_id"):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return _safe_reference(value)
    return _stable_id(f"operation:{engine}:{task_id}:{action}")


def _portable_file_identity(value: object) -> dict[str, dict[str, Any]]:
    outputs = {}
    raw = value
    for name, item in list(raw.items())[:32] if isinstance(raw, Mapping) else []:
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name):
            continue
        if name in {".", ".."}:
            continue
        if not isinstance(item, Mapping):
            continue
        digest, size = item.get("sha256"), item.get("bytes")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            continue
        outputs[name] = {
            "sha256": digest.lower(),
            "bytes": size if type(size) is int and size >= 0 else None,
        }
    return outputs


def _output_binding(result: Mapping[str, Any]) -> dict[str, Any]:
    """Project portable byte facts only; local paths and arbitrary metadata stay out."""
    outputs = _portable_file_identity(result.get("output_identity"))
    analysis_id = result.get("analysis_id")
    if not isinstance(analysis_id, str) or not re.fullmatch(r"analysis\.[a-f0-9]{64}", analysis_id):
        analysis_id = None
    return {
        "input_identity": _portable_file_identity(result.get("input_identity")),
        "analysis_input_identity": _portable_file_identity(result.get("analysis_input_identity")),
        "output_identity": outputs,
        "analysis_id": analysis_id,
        "output_origin": result.get("output_origin")
        if result.get("output_origin") in {"collected", "local_import"}
        else None,
    }


def _identity_binding_drift(
    current_rows: Sequence[Mapping[str, Any]],
    calculation_id: str | None,
    binding: Mapping[str, Any],
) -> bool:
    """Detect changed bound inputs for one calculation identity.

    Output bytes can legitimately grow while a calculation is collected. Input
    and analysis-input identities are different: reusing the same calculation
    identity for different bytes makes an existing figure ambiguous, so the
    projection must stay visibly stale until a new analysis binds the current
    identity.
    """

    if not calculation_id:
        return False
    for row in current_rows:
        if not isinstance(row, Mapping) or row.get("calculation_id") != calculation_id:
            continue
        # Versioned rows are retained for audit/history but must not make a
        # fresh analysis appear stale after it has rebound the current identity.
        if ".history." in str(row.get("result_id", "")):
            continue
        if row.get("type") in {"operation_status", "scheduler_job_status", "warning", "blocker"}:
            continue
        for field in ("input_identity", "analysis_input_identity"):
            previous_raw = row.get(field)
            current_raw = binding.get(field)
            previous: Mapping[str, Any] = previous_raw if isinstance(previous_raw, Mapping) else {}
            current: Mapping[str, Any] = current_raw if isinstance(current_raw, Mapping) else {}
            if (previous or current) and dict(previous) != dict(current):
                return True
    return False


def _analysis_warnings(value: Any) -> list[Any]:
    if not isinstance(value, Mapping):
        return []
    return _as_list(value.get("scientific_warnings")) + _as_list(value.get("warnings"))


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _safe_messages(values: Sequence[Any]) -> list[str]:
    messages = (_safe_text(value) for value in values if isinstance(value, str) and value.strip())
    return list(dict.fromkeys(message for message in messages if message))[:_MAX_LIST_ITEMS]


def _safe_action_handoffs(value: Any) -> list[dict[str, Any]]:
    """Keep callable handoff metadata bounded and read-only in the projection."""
    if not isinstance(value, list):
        return []
    result: list[dict[str, Any]] = []
    for item in value[:_MAX_LIST_ITEMS]:
        if not isinstance(item, Mapping):
            continue
        action = dict(item)
        for key in ("parameter_sources", "tool_arguments", "preconditions", "evidence_candidate"):
            if key == "preconditions":
                action[key] = _safe_messages(_as_list(action.get(key)))
            elif key == "parameter_sources":
                action[key] = {
                    str(name)[:96]: _safe_text(source)
                    for name, source in dict(action.get(key) or {}).items()
                    if isinstance(source, str)
                }
            elif key == "tool_arguments":
                action[key] = dict(action.get(key) or {})
            elif key == "evidence_candidate" and isinstance(action.get(key), Mapping):
                action[key] = dict(action[key])
        result.append(action)
    return result


def _merge_action_handoffs(
    current: Sequence[Mapping[str, Any]], update: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    values: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in [*current, *update]:
        if not isinstance(item, Mapping):
            continue
        key = (str(item.get("workflow_id")), str(item.get("next_stage")), str(item.get("next_tool")))
        values[key] = dict(item)
    return _safe_action_handoffs(list(values.values()))


def _merge_messages(current: Sequence[str], update: Sequence[str]) -> list[str]:
    return list(dict.fromkeys([*_safe_messages(current), *_safe_messages(update)]))[
        :_MAX_LIST_ITEMS
    ]


def _next_actions(status: str, blockers: Sequence[str]) -> list[str]:
    if blockers or status in {"blocked", "failed"}:
        return ["先处理当前项目操作阻塞原因再继续后续步骤"]
    if status in {"submitted", "running", "planned"}:
        return ["继续观察任务状态 结果到达后会增量更新工作台"]
    return ["检查结果来源和科学警告再决定是否进入后续分析"]


def _replace_by_id(current: Sequence[Any], update: Any, field_name: str) -> list[Any]:
    values = list(current)
    update_id = getattr(update, field_name)
    for index, item in enumerate(values):
        if getattr(item, field_name) == update_id:
            values[index] = update
            return values
    values.append(update)
    return values


def _stable_id(value: str) -> str:
    return "wb." + hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def _identifier(value: str) -> str:
    identifier = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-._")
    if not identifier:
        return _stable_id(value)
    if len(identifier) > 80:
        suffix = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
        return f"{identifier[:67]}-{suffix}"
    return identifier


def _safe_text(value: Any, *, fallback: str = "") -> str:
    text = value.strip() if isinstance(value, str) else ""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(
        r"(?i)\b(password|secret|token|api[_ -]?key|authorization)\b\s*[:=]\s*[^,;\s]+",
        r"\1=[redacted]",
        text,
    )
    text = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [redacted]", text)
    text = re.sub(
        r"(?i)\b([a-z][a-z0-9+.-]*://)[^/@\s:]+:[^/@\s]+@",
        r"\1[redacted]@",
        text,
    )
    text = re.sub(r"(?<![\w])(?:[A-Za-z]:\\|/)[^,;\s]+", "[path]", text)
    return text[:_MAX_TEXT_LENGTH] or fallback


def _safe_reference(value: Any) -> str:
    safe = _safe_text(value, fallback="reference")
    if safe == "[path]" or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", safe):
        return _stable_id(safe)
    return safe


def _real_evidence_reference(value: Any) -> bool:
    """Keep only ordinary evidence IDs; simulation URIs are never evidence."""

    if not isinstance(value, str) or not value.strip():
        return False
    return not value.strip().lower().startswith(("memory://", "fake://"))


def _merge_refs(
    current: Sequence[WorkbenchReference], update: Sequence[WorkbenchReference]
) -> list[WorkbenchReference]:
    values = list(current)
    for item in update:
        values = _replace_by_id(values, item, "ref_id")
    return values


def _status_label(status: str) -> str:
    return {
        "ok": "已返回",
        "completed": "已完成",
        "collected": "已收回",
        "submitted": "已提交",
        "running": "进行中",
        "pending": "排队中",
        "waiting": "等待中",
        "planned": "已规划",
        "blocked": "受阻",
        "cancelled": "已取消",
        "failed": "失败",
        "review": "需复核",
        "unknown": "状态未知",
    }.get(status, "状态未知")


def _result_status(status: str) -> str:
    if status in {"blocked", "failed"}:
        return "failed"
    return "preliminary"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def merge_workbench_projection(
    current: ResearchWorkbenchProjection | Mapping[str, Any],
    update: ResearchWorkbenchProjection | Mapping[str, Any],
) -> ResearchWorkbenchProjection:
    """Merge partial task, structure, and energy updates by their stable IDs."""

    current_model = _coerce_projection(current)
    update_model = _coerce_projection(update)
    merged = current_model.model_copy(deep=True)
    merged.updated_at = update_model.updated_at or current_model.updated_at
    merged.title = update_model.title or current_model.title
    for field_name in (
        "projection_state",
        "stale",
        "stale_reason",
        "qualification_ceiling",
        "stage_response",
        "result_state",
        "blockers",
        "warnings",
        "next_actions",
        "next_action_handoffs",
        "notice_task_ids",
        "evidence_refs",
        "authoritative_refs",
    ):
        if field_name in update_model.model_fields_set:
            if field_name == "qualification_ceiling":
                current_ceiling = current_model.qualification_ceiling
                update_ceiling = update_model.qualification_ceiling
                setattr(
                    merged,
                    field_name,
                    update_ceiling
                    if _ceiling_rank(update_ceiling) > _ceiling_rank(current_ceiling)
                    else current_ceiling,
                )
            else:
                setattr(merged, field_name, getattr(update_model, field_name))
    tasks = {task.task_id: task for task in current_model.tasks}
    for task in update_model.tasks:
        prior = tasks.get(task.task_id)
        if prior and task.current_event_recorded_at_ns < prior.current_event_recorded_at_ns:
            continue
        tasks[task.task_id] = task
    merged.tasks = list(tasks.values())
    merged.structures = _merge_versioned(
        current_model.structures,
        update_model.structures,
        "structure_id",
    )
    merged.energy_path = _merge_versioned(
        current_model.energy_path,
        update_model.energy_path,
        "point_id",
    )
    merged.energy_path.sort(key=lambda point: (point.order, point.point_id))
    merged.energy_series = _merge_energy_series(
        current_model.energy_series, update_model.energy_series
    )
    merged.figures = _merge_figures(current_model.figures, update_model.figures)
    merged.raw_results = _merge_raw_results(current_model.raw_results, update_model.raw_results)
    merged.result_state = _projection_result_state(merged)
    merged.result_explanation = _derive_result_explanation(merged)
    return merged


def _coerce_projection(
    value: ResearchWorkbenchProjection | Mapping[str, Any],
) -> ResearchWorkbenchProjection:
    return coerce_workbench_projection(value)


def _merge_by_id(
    current: Sequence[BaseModel],
    update: Sequence[BaseModel],
    field_name: str,
) -> list[Any]:
    by_id = {getattr(item, field_name): item for item in current}
    order = [getattr(item, field_name) for item in current]
    for item in update:
        item_id = getattr(item, field_name)
        if item_id not in by_id:
            order.append(item_id)
        by_id[item_id] = item
    return [by_id[item_id] for item_id in order]


def _merge_raw_results(
    current: Sequence[Mapping[str, Any]],
    update: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for result in [*current, *update]:
        result_id = result.get("result_id")
        if not isinstance(result_id, str) or not result_id:
            continue
        prior = by_id.get(result_id)
        if (
            prior
            and prior.get("calculation_id") != result.get("calculation_id")
            and result.get("type")
            not in {"operation_status", "scheduler_job_status", "warning", "blocker"}
        ):
            archive_id = _versioned_id(result_id, prior.get("calculation_id"))
            by_id[archive_id] = {**prior, "result_id": archive_id}
            if archive_id not in order:
                order.append(archive_id)
        if result_id not in by_id:
            order.append(result_id)
        by_id[result_id] = dict(result)
        duplicate = _versioned_id(result_id, result.get("calculation_id"))
        by_id.pop(duplicate, None)
    return [by_id[result_id] for result_id in order if result_id in by_id][-_MAX_RAW_RESULTS:]


def _merge_energy_series(
    current: Sequence[WorkbenchEnergySeries],
    update: Sequence[WorkbenchEnergySeries],
) -> list[WorkbenchEnergySeries]:
    by_id = {series.series_id: series for series in current}
    order = [series.series_id for series in current]
    for series in update:
        if series.series_id in by_id:
            prior = by_id[series.series_id]
            series = series.model_copy(
                update={"points": _merge_versioned(prior.points, series.points, "point_id")}
            )
        else:
            order.append(series.series_id)
        series.points.sort(key=lambda point: (point.order, point.point_id))
        by_id[series.series_id] = series
    return [by_id[series_id] for series_id in order]


def _merge_figures(
    current: Sequence[WorkbenchFigure], update: Sequence[WorkbenchFigure]
) -> list[WorkbenchFigure]:
    by_id = {figure.figure_id: figure for figure in current}
    order = [figure.figure_id for figure in current]
    for figure in update:
        prior = by_id.get(figure.figure_id)
        changed = prior is not None and prior.calculation_id != figure.calculation_id
        if changed and prior is not None:
            archive_id = _versioned_id(figure.figure_id, prior.calculation_id)
            by_id[archive_id] = prior.model_copy(update={"figure_id": archive_id})
            if archive_id not in order:
                order.append(archive_id)
        if figure.figure_id not in by_id:
            order.append(figure.figure_id)
        elif not changed and figure.point_update != "replace":
            prior = by_id[figure.figure_id]
            figure = figure.model_copy(
                update={"series": _merge_figure_series(prior.series, figure.series)}
            )
        by_id[figure.figure_id] = figure
        by_id.pop(_versioned_id(figure.figure_id, figure.calculation_id), None)
    return [by_id[figure_id] for figure_id in order if figure_id in by_id]


def _versioned_id(item_id: str, calculation_id: str | None) -> str:
    return item_id + ".history." + hashlib.sha256(str(calculation_id).encode()).hexdigest()[:16]


def _merge_versioned[T: (WorkbenchStructure, WorkbenchEnergyPoint, WorkbenchFigurePoint)](
    current: Sequence[T], update: Sequence[T], field_name: str
) -> list[T]:
    """Retain a displaced data version without assigning it the new identity."""
    by_id = {getattr(item, field_name): item for item in current}
    for item in update:
        key = getattr(item, field_name)
        prior = by_id.get(key)
        if prior is not None and prior.calculation_id != item.calculation_id:
            archived = _versioned_id(key, prior.calculation_id)
            by_id[archived] = prior.model_copy(update={field_name: archived})
        by_id[key] = item
        by_id.pop(_versioned_id(key, item.calculation_id), None)
    return list(by_id.values())


def _merge_figure_series(
    current: Sequence[WorkbenchFigureSeries], update: Sequence[WorkbenchFigureSeries]
) -> list[WorkbenchFigureSeries]:
    by_id = {series.series_id: series for series in current}
    order = [series.series_id for series in current]
    for series in update:
        if series.series_id in by_id:
            prior = by_id[series.series_id]
            series = series.model_copy(
                update={"points": _merge_versioned(prior.points, series.points, "point_id")}
            )
        else:
            order.append(series.series_id)
        by_id[series.series_id] = series
    return [by_id[series_id] for series_id in order]


__all__ = [
    "ResearchWorkbenchProjection",
    "WorkbenchEnergyPoint",
    "WorkbenchEnergySeries",
    "WorkbenchFigure",
    "WorkbenchFigurePoint",
    "WorkbenchFigureSeries",
    "WorkbenchReference",
    "WorkbenchStage",
    "WorkbenchStructure",
    "WorkbenchTask",
    "build_campaign_workbench_observer",
    "coerce_workbench_projection",
    "merge_workbench_projection",
]


def _md_sampling_figures(analysis: Any, *, engine: str, task_id: str) -> list[WorkbenchFigure]:
    if not isinstance(analysis, Mapping) or analysis.get("analysis_kind") != "energy":
        return []
    diagnostic = analysis.get("sampling_diagnostics")
    plot = analysis.get("plot_data")
    if not isinstance(diagnostic, Mapping) or not isinstance(plot, Mapping):
        return []
    digest = diagnostic.get("source_sha256")
    if (
        diagnostic.get("schema_version") != "chem.compute.md.sampling-diagnostics.v1"
        or not isinstance(digest, str)
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
        or plot.get("source_sha256") != digest
    ):
        return []
    # Share the curve's version slot, source and input-file explanation.
    originals = _xvg_plot_figures(analysis, engine=engine, task_id=task_id)
    if not originals:
        return []
    original = originals[0]
    figures: list[WorkbenchFigure] = []
    for index, item in enumerate(diagnostic.get("series", [])[:32]):
        if not isinstance(item, Mapping) or item.get("status") != "estimated":
            continue
        blocks = item.get("blocks")
        if not isinstance(blocks, list) or not 1 <= len(blocks) <= 32:
            continue
        error_points, mean_points = [], []
        slot = f"sampling:{original.figure_id}:{index}"
        for block in blocks:
            if not isinstance(block, Mapping):
                break
            block_values: list[Any] = [block.get(k) for k in ("block_size", "mean", "sem")]
            size, mean, sem = block_values
            ci = block.get("conditional_ci95")
            if (
                any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in (size, mean, sem)
                )
                or size < 1
                or sem < 0
                or not isinstance(ci, list)
                or len(ci) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in ci
                )
                or not ci[0] <= mean <= ci[1]
            ):
                break
            common: dict[str, Any] = {
                "task_ids": original.task_ids,
                "x": math.log2(size),
                "source_ref": original.source_ref,
                "label": f"每块 {size:g} 点; {block.get('block_count')} 块; 舍弃尾点 {block.get('discarded_tail_count')}",
            }
            error_points.append(
                WorkbenchFigurePoint(**common, point_id=_stable_id(f"{slot}:sem:{size}"), y=sem)
            )
            mean_points.append(
                WorkbenchFigurePoint(
                    **common,
                    point_id=_stable_id(f"{slot}:mean:{size}"),
                    y=mean,
                    error_low=mean - ci[0],
                    error_high=ci[1] - mean,
                )
            )
        else:
            label = _safe_text(item.get("label"), fallback="数据列")
            for suffix, title, points in (
                ("sem", "分块均值标准误", error_points),
                ("mean", "分块均值与条件95%区间", mean_points),
            ):
                figures.append(
                    WorkbenchFigure(
                        task_ids=original.task_ids,
                        figure_id=_stable_id(f"{slot}:{suffix}"),
                        figure_type="sampling_diagnostics",
                        chart_type="line",
                        title=f"{engine.upper()} · {task_id} · {label} · {title}",
                        x_axis_label="log₂(每块原始样本数)",
                        y_axis_label=_safe_text(
                            diagnostic.get("value_axis_label"), fallback="原始单位未标注"
                        ),
                        source_ref=original.source_ref,
                        point_update="replace",
                        data_note=f"全部原始 {diagnostic.get('sample_count')} 点; 未删除平衡段; 各分块不足整块的尾点不参与该级分块, 数量见各点提示。区间以平稳且块近似独立为条件, 未自动选择平台, 不证明收敛。方法 {diagnostic.get('profile_id')}; "
                        + (original.data_note or ""),
                        series=[
                            WorkbenchFigureSeries(
                                task_ids=original.task_ids,
                                series_id=_stable_id(f"{slot}:{suffix}:series"),
                                label=label,
                                points=points,
                            )
                        ],
                    )
                )
    return figures
