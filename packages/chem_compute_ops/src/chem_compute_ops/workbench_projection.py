"""Stable, read-only projection models for the local research workbench.

The workbench consumes this projection rather than engine-specific objects.  A
projection may be refreshed with partial results while preserving prior points,
task summaries, and source references.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WorkbenchReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref_id: str = Field(min_length=1)
    ref_type: str = Field(min_length=1)


class WorkbenchEnergyPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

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

    series_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    color: str | None = None
    points: list[WorkbenchEnergyPoint] = Field(default_factory=list)


class WorkbenchStage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    status: str = "pending"
    completed: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)


class WorkbenchTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    status: str = "pending"
    completed: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    needs_attention: bool = False
    stages: list[WorkbenchStage] = Field(default_factory=list)


class WorkbenchStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    tasks: list[WorkbenchTask] = Field(default_factory=list)
    structures: list[WorkbenchStructure] = Field(default_factory=list)
    energy_path: list[WorkbenchEnergyPoint] = Field(default_factory=list)
    energy_series: list[WorkbenchEnergySeries] = Field(default_factory=list)
    raw_results: list[dict[str, Any]] = Field(default_factory=list)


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
    merged.tasks = _merge_by_id(current_model.tasks, update_model.tasks, "task_id")
    merged.structures = _merge_by_id(
        current_model.structures,
        update_model.structures,
        "structure_id",
    )
    merged.energy_path = _merge_by_id(
        current_model.energy_path,
        update_model.energy_path,
        "point_id",
    )
    merged.energy_path.sort(key=lambda point: (point.order, point.point_id))
    merged.energy_series = _merge_energy_series(
        current_model.energy_series, update_model.energy_series
    )
    merged.raw_results = _merge_raw_results(current_model.raw_results, update_model.raw_results)
    return merged


def _coerce_projection(
    value: ResearchWorkbenchProjection | Mapping[str, Any],
) -> ResearchWorkbenchProjection:
    if isinstance(value, ResearchWorkbenchProjection):
        return value
    return ResearchWorkbenchProjection.model_validate(value)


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
        if result_id not in by_id:
            order.append(result_id)
        by_id[result_id] = dict(result)
    return [by_id[result_id] for result_id in order]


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
                update={"points": _merge_by_id(prior.points, series.points, "point_id")}
            )
        else:
            order.append(series.series_id)
        series.points.sort(key=lambda point: (point.order, point.point_id))
        by_id[series.series_id] = series
    return [by_id[series_id] for series_id in order]


__all__ = [
    "ResearchWorkbenchProjection",
    "WorkbenchEnergyPoint",
    "WorkbenchEnergySeries",
    "WorkbenchReference",
    "WorkbenchStage",
    "WorkbenchStructure",
    "WorkbenchTask",
    "merge_workbench_projection",
]
