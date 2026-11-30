"""Pure result identity, scheduler status, structure and numeric presentation values."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from chem_compute_ops.workbench_gaussian_geometry import GEOMETRY_LABELS, geometry_tables
from chem_compute_ops.workbench_projection_models import (
    ResearchWorkbenchProjection,
    WorkbenchEnergyPoint,
    WorkbenchReference,
    WorkbenchStructure,
)
from chem_compute_ops.workbench_projection_text import (
    _as_list,
    _safe_reference,
    _stable_id,
    _status_label,
)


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
