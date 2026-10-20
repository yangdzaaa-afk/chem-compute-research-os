from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import JsonDict, ToolSpec, object_schema


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "qc_workflow_profile",
            "Return QC workflow workbench boundaries.",
            object_schema({}),
            qc_workflow_profile,
        ),
        ToolSpec(
            "qc_workflow_manifest_create",
            "Create a development QC workflow manifest JSON.",
            object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "tasks": {"type": "array", "items": {"type": "object"}},
                    "campaign_id": {"type": "string"},
                },
                required=["manifest_path", "tasks"],
            ),
            qc_workflow_manifest_create,
        ),
        ToolSpec(
            "qc_workflow_manifest_validate",
            "Validate QC workflow manifest shape and lineage refs.",
            object_schema({"manifest_path": {"type": "string"}}, required=["manifest_path"]),
            qc_workflow_manifest_validate,
        ),
        ToolSpec(
            "qc_workflow_next_batch",
            "Select pending QC tasks up to a batch size.",
            object_schema(
                {"manifest_path": {"type": "string"}, "batch_size": {"type": "integer"}},
                required=["manifest_path"],
            ),
            qc_workflow_next_batch,
        ),
        ToolSpec(
            "qc_workflow_lineage_export",
            "Export parent/child lineage from a QC workflow manifest.",
            object_schema(
                {"manifest_path": {"type": "string"}, "output_path": {"type": "string"}},
                required=["manifest_path", "output_path"],
            ),
            qc_workflow_lineage_export,
        ),
    ]


def qc_workflow_profile(_arguments: JsonDict) -> JsonDict:
    return boundary(
        {
            "role": "development QC workbench",
            "not_owner": "product TaskCenter",
            "tools": [tool.name for tool in tools()],
        },
        status="ok",
        side_effect_level="P0_readonly",
    )


def qc_workflow_manifest_create(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["manifest_path"])).absolute()
    tasks = [normalize_task(row) for row in arguments.get("tasks") or []]
    manifest = {
        "campaign_id": str(arguments.get("campaign_id") or path.stem),
        "schema": "chem_compute.qc_workflow_manifest.v1",
        "tasks": tasks,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(path, json.dumps(manifest, indent=2), encoding="utf-8")
    return boundary(
        {"manifest_path": str(path), "task_count": len(tasks), "output_refs": [str(path)]},
        status="ok",
        side_effect_level="P1_local_file_write",
    )


def qc_workflow_manifest_validate(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["manifest_path"])).resolve()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    blockers = []
    tasks = manifest.get("tasks")
    if not isinstance(tasks, list):
        blockers.append("tasks_not_list")
        tasks = []
    for index, task in enumerate(tasks):
        if not task.get("task_id"):
            blockers.append(f"task_{index}_missing_task_id")
        if not task.get("workdir"):
            blockers.append(f"task_{index}_missing_workdir")
    return boundary(
        {
            "manifest_path": str(path),
            "task_count": len(tasks),
            "blockers": blockers,
            "input_refs": [str(path)],
        },
        status="PASS" if not blockers else "BLOCK",
        side_effect_level="P0_readonly",
    )


def qc_workflow_next_batch(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["manifest_path"])).resolve()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    batch_size = int(arguments.get("batch_size") or 10)
    tasks = [
        task
        for task in manifest.get("tasks", [])
        if str(task.get("status") or "pending").lower() in {"pending", "ready", "continuable"}
    ][:batch_size]
    return boundary(
        {
            "manifest_path": str(path),
            "batch_size": batch_size,
            "tasks": tasks,
            "input_refs": [str(path)],
        },
        status="ok",
        side_effect_level="P0_readonly",
    )


def qc_workflow_lineage_export(arguments: JsonDict) -> JsonDict:
    manifest_path = Path(str(arguments["manifest_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    edges = []
    for task in manifest.get("tasks", []):
        child = task.get("task_id")
        for parent in task.get("parents") or []:
            edges.append({"parent": parent, "child": child})
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(output_path, json.dumps({"edges": edges}, indent=2), encoding="utf-8")
    return boundary(
        {
            "manifest_path": str(manifest_path),
            "output_path": str(output_path),
            "edge_count": len(edges),
            "output_refs": [str(output_path)],
        },
        status="ok",
        side_effect_level="P1_local_file_write",
    )


def normalize_task(row: dict[str, Any]) -> JsonDict:
    return {
        "task_id": str(row.get("task_id") or row.get("id") or ""),
        "engine": str(row.get("engine") or "gaussian"),
        "workdir": str(row.get("workdir") or ""),
        "input_file": row.get("input_file"),
        "status": str(row.get("status") or "pending"),
        "parents": list(row.get("parents") or []),
        "metadata": dict(row.get("metadata") or {}),
    }


def boundary(payload: JsonDict, *, status: str, side_effect_level: str) -> JsonDict:
    return {
        "status": status,
        "scheduler_completed": None,
        "gaussian_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "side_effect_level": side_effect_level,
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "provenance": {"engine": "chem-qc-workflow", "boundary": "development workbench only"},
        **payload,
    }
