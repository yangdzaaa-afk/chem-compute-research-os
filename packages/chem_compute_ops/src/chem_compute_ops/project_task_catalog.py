"""ToolSpec declarations for existing project task actions."""
from __future__ import annotations

from typing import Any

from chem_compute_core.runtime_support import ToolSpec, object_schema

from chem_compute_ops import project_task_store as _store
from chem_compute_ops.project_task_actions import project_task_actions


def project_task_tools(executor: Any, *, facade: Any=None) -> Any:
    handlers = project_task_actions(executor)
    common = {
        **{key: {"type": "string", "minLength": 1, "maxLength": 128}
           for key in ("objective_ref", "research_question_ref", "branch_ref")},
        "project_root": {"type": "string", "description": "Exact local root for this task's project and task history; pass it explicitly when working across multiple projects."},
        "task_id": {"type": "string"},
        "execute": {"type": "boolean"},
        "job_id": {"type": "string"},
        "project_lease_path": {"type": "string"},
        "lease_id": {"type": "string"},
        "engine": {"type": "string"},
        "backend": {"type": "string"},
        "target": {"type": "string"},
        "remote_root": {"type": "string", "description": "Exact absolute authorized root on the selected remote target; the MCP does not infer cluster paths."},
        "remote_workdir": {"type": "string", "description": "Exact task directory on the selected target, contained by remote_root."},
    }
    return [
        *_store.task_integrations().engine_tools(executor, facade=facade),
        ToolSpec(
            "chem_compute_project_tasks",
            "Read a short continuation for a named task, list recent project tasks, or restore tasks in a Codex compact hook.",
            object_schema(
                {
                    "project_root": {"type": "string"},
                    "task_id": {"type": "string", "minLength": 1},
                    "record_ref": {"type": "string"},
                    "view": {"type": "string", "enum": ["summary", "full", "history", "compact", "annotate", "export", "layout", "organize"]},
                    "execute": {"type": "boolean", "default": False},
                    "layout_moves": {"type": "array", "items": {"type": "object", "properties": {
                        "source": {"type": "string"}, "destination": {"type": "string"},
                        "reason": {"type": "string", "minLength": 1}, "archive": {"type": "boolean"},
                    }, "required": ["source", "destination", "reason"], "additionalProperties": False}},
                    "legacy_record_paths": {"type": "array", "items": {"type": "string"}},
                    "reference_files": {"type": "array", "items": {"type": "string"}, "description": "Current manifests/links to rebind. Original text is retained in the migration record; historical evidence is unchanged."},
                    "retained_root_files": {"type": "array", "items": {"type": "string", "minLength": 1}, "description": "Necessary root files kept in place and reported as a layout exception."},
                    "retained_directories": {"type": "array", "items": {"type": "string", "minLength": 1}, "description": "Historical or required directories kept in place and reported separately from data access."},
                    "remote_layout_moves": {"type": "array", "items": {"type": "object", "properties": {
                        "source": {"type": "string"}, "destination": {"type": "string"},
                        "reason": {"type": "string", "minLength": 1},
                    }, "required": ["source", "destination", "reason"], "additionalProperties": False}},
                    "remote_root": {"type": "string"}, "target": {"type": "string"},
                    "engine": {"type": "string"}, "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "note": {"type": "string", "maxLength": 100000},
                    "evidence_refs": {"type": "array", "items": {"type": "string"}, "maxItems": 100},
                    "export_path": {"type": "string", "description": "Only for an explicitly requested export."},
                    "session_id": {
                        "type": "string", "maxLength": 128,
                        "description": "Exact Codex session identity used only by view=compact.",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                    "cursor": {"type": "string", "maxLength": 2048, "description": "Opaque next_cursor from a previous list page; keep project_root and engine unchanged. Pages are ordered by latest update, then task identity, descending."},
                }
            ),
            handlers["tasks"],
        ),
        ToolSpec(
            "chem_compute_project_rebuild_projection",
            "Rebuild the derived workbench projection from current task authority; never executes a calculation.",
            object_schema(
                {
                    "project_root": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10000},
                    "title": {"type": "string"},
                },
                required=["project_root"],
            ),
            handlers["rebuild_projection"],
        ),
        ToolSpec(
            "chem_compute_project_reconcile",
            "Inspect own queue and submit lock for an uncertain task; never resubmit.",
            object_schema(common, required=["task_id"]),
            handlers["reconcile"],
        ),
        ToolSpec(
            "chem_compute_project_cancel",
            "Cancel an indexed own job or an exact task/job list with per-item results; only_pending skips running jobs. Current project lease, owner and exact workdir checks apply to every item.",
            {
                **object_schema({
                    **common,
                    "only_pending": {"type": "boolean", "default": False},
                    "tasks": {
                        "type": "array", "minItems": 1, "maxItems": 100,
                        "items": object_schema({"task_id": {"type": "string"}, "job_id": {"type": "string"}}, required=["task_id", "job_id"]),
                    },
                }),
                "oneOf": [{"required": ["task_id"]}, {"required": ["tasks"]}],
            },
            handlers["cancel"],
        ),
        ToolSpec(
            "chem_compute_project_adjust_queue",
            "Set priority, nice, or partition on an indexed pending Slurm job owned by the project user.",
            object_schema(
                {
                    **common,
                    "priority": {"type": "integer", "minimum": 1, "maximum": 4294967293},
                    "nice": {"type": "integer", "minimum": 0, "maximum": 2147483645},
                    "partition": {"type": "string"},
                },
                required=["task_id"],
            ),
            handlers["adjust_queue"],
        ),
        ToolSpec(
            "chem_compute_project_recover",
            "Recover hash-verified original inputs or collected final geometry into a new task; never submits or overwrites.",
            object_schema(
                {
                    **common,
                    "new_task_id": {"type": "string"},
                    "new_remote_workdir": {"type": "string"},
                    "recovery_mode": {
                        "type": "string",
                        "enum": ["original", "final_geometry", "electronic"],
                    },
                    "electronic_restart_mode": {
                        "type": "string",
                        "enum": ["wavefunction", "charge", "wavefunction_and_charge"],
                    },
                    "parameter_reasons": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Explicit reasons for selected INCAR settings in electronic recovery.",
                    },
                    "vasp_version": {"type": "string"},
                },
                required=["task_id", "new_task_id"],
            ),
            handlers["recover"],
        ),
    ]

