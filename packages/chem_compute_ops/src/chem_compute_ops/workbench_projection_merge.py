"""Pure identity-aware merging and legacy projection coercion."""
from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from chem_compute_ops.workbench_projection_models import (
    _MAX_RAW_RESULTS,
    ResearchWorkbenchProjection,
    WorkbenchEnergyPoint,
    WorkbenchEnergySeries,
    WorkbenchFigure,
    WorkbenchFigurePoint,
    WorkbenchFigureSeries,
    WorkbenchStructure,
)
from chem_compute_ops.workbench_result_qualification import (
    _ceiling_rank,
    _derive_result_explanation,
    _projection_result_state,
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
