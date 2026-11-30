"""Existing VASP and Gaussian real-run operator plans."""
from __future__ import annotations

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name


def chem_compute_real_run_plan(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    task_family = optional_string(arguments.get("task_family")) or "default"
    mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    if mode is not ExecutionMode.CONTROLLED:
        if engine not in {"vasp", "gaussian", "md", "ml", "structure"}:
            return {
                "status": "BLOCK",
                "blockers": ["unsupported_engine"],
                "engine": engine,
                "side_effects_executed": False,
            }
        return {
            "status": "ok",
            "schema_version": "chem_compute_real_run_plan.v1",
            "execution_mode": mode.value,
            "engine": engine,
            "task_family": task_family,
            "steps": [
                {"step": action, "server": "compute", "tool": f"chem_compute_project_{action}"}
                for action in ("prepare", "submit", "status", "collect", "analyze")
            ],
            "authorization": "Reuse the project lease for remote writes; internal tickets and records are automatic.",
            **(
                {
                    "daily_project_tools": {
                        "route": "chem_compute_project_route",
                        "existing_job": "chem_compute_project_adopt",
                        "independent_tasks": "chem_compute_project_batch",
                        "scientific_check": "chem_compute_project_vasp_assess",
                        "next_stage": "chem_compute_project_advance",
                        "free_energy_ev": "chem_compute_project_free_energy",
                    }
                }
                if engine == "vasp"
                else {}
            ),
            "warnings": [
                "Plan describes available project entrypoints; backend and task-family checks still determine which operations are implemented."
            ],
            "side_effects_executed": False,
            "scheduler_completed_is_scientific_success": False,
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    if engine == "vasp":
        steps = [
            {
                "step": "decision_source",
                "server": "campaign_or_method_advisor",
                "purpose": "confirm research decision refs or manual reproduction source",
                "side_effect": "none",
            },
            {
                "step": "structure_package",
                "server": "structure",
                "tool": "structure_prepare_canonical_package",
                "purpose": "check source, canonical structure, conversion receipt, and structure gate",
                "side_effect": "none",
            },
            {
                "step": "input_bundle",
                "server": "vasp",
                "tool": "vasp_input_bundle_compile",
                "purpose": "compile or verify INCAR, KPOINTS, POSCAR, and POTCAR safe summary",
                "side_effect": "local_write_only_when_explicitly_authorized",
            },
            {
                "step": "parameter_reasons",
                "server": "vasp",
                "tool": "vasp_parameter_reason_coverage",
                "purpose": "make critical INCAR choices explainable before submit",
                "side_effect": "none",
            },
            {
                "step": "authorization",
                "server": "authorization",
                "tool": "authorization_create_ticket",
                "purpose": "authorize allowed commands, resources, target, and stop conditions",
                "side_effect": "authorization_record_only",
            },
            {
                "step": "submit",
                "server": "vasp",
                "tool": "submit_canonical_vasp_task",
                "requires_ticket": True,
                "purpose": "submit only after preflight and authorization gates pass",
                "side_effect": "remote_scheduler_write",
            },
            {
                "step": "status",
                "server": "remote-cluster",
                "tool": "remote_job_detail",
                "purpose": "read scheduler state without treating it as scientific success",
                "side_effect": "read_only",
            },
            {
                "step": "progress",
                "server": "remote-cluster",
                "tool": "remote_vasp_progress",
                "purpose": "read OUTCAR/OSZICAR progress separately from scheduler state",
                "side_effect": "read_only",
            },
            {
                "step": "collect",
                "server": "remote-transfer",
                "tool": "remote_collect_vasp_artifacts",
                "purpose": "collect bounded artifacts with checksums",
                "side_effect": "authorized_transfer",
            },
            {
                "step": "parse",
                "server": "vasp",
                "tool": "vasp_parse_vasprun",
                "purpose": "parse outputs without claiming scientific success",
                "side_effect": "none",
            },
            {
                "step": "result_qualification",
                "server": "vasp",
                "tool": "vasp_acceptance_check",
                "purpose": "separate parser success from result qualification",
                "side_effect": "none",
            },
            {
                "step": "execution_record",
                "server": "authorization",
                "tool": "authorization_record_execution",
                "purpose": "record command/job/artifact outcome after execution",
                "side_effect": "record_only",
            },
            {
                "step": "cancel_if_needed",
                "server": "chem-compute",
                "tool": "chem_compute_real_run_cancel",
                "requires_ticket": True,
                "purpose": "stop an authorized job only when operator requests cancellation",
                "side_effect": "remote_scheduler_write_when_authorized",
            },
        ]
    elif engine == "gaussian":
        steps = [
            {
                "step": "molecule_readiness",
                "server": "gaussian",
                "tool": "gaussian_submit_ready_task",
                "purpose": "confirm molecule source plus charge and spin readiness",
                "side_effect": "none",
            },
            {
                "step": "route_and_parameter_reasons",
                "server": "gaussian",
                "tool": "gaussian_parameter_reason_coverage",
                "purpose": "make method, basis, route, charge, spin, and resources explainable",
                "side_effect": "none",
            },
            {
                "step": "authorization",
                "server": "authorization",
                "tool": "authorization_create_ticket",
                "purpose": "authorize allowed commands, resources, target, and stop conditions",
                "side_effect": "authorization_record_only",
            },
            {
                "step": "remote_environment",
                "server": "remote-cluster",
                "tool": "remote_gaussian_module_probe",
                "purpose": "check module and scratch readiness before submit",
                "side_effect": "read_only",
            },
            {
                "step": "submit",
                "server": "remote-cluster",
                "tool": "remote_submit_canonical_gaussian_task",
                "requires_ticket": True,
                "purpose": "submit only after readiness and authorization gates pass",
                "side_effect": "remote_scheduler_write",
            },
            {
                "step": "status",
                "server": "remote-cluster",
                "tool": "remote_gaussian_status",
                "purpose": "read scheduler state without treating it as scientific success",
                "side_effect": "read_only",
            },
            {
                "step": "progress",
                "server": "remote-cluster",
                "tool": "remote_gaussian_progress",
                "purpose": "read log progress separately from scheduler state",
                "side_effect": "read_only",
            },
            {
                "step": "collect",
                "server": "remote-transfer",
                "tool": "remote_collect_gaussian_outputs",
                "purpose": "collect bounded Gaussian outputs with hashes",
                "side_effect": "authorized_transfer",
            },
            {
                "step": "parse",
                "server": "gaussian",
                "tool": "gaussian_parse_log_summary",
                "purpose": "parse logs without treating normal termination as final science",
                "side_effect": "none",
            },
            {
                "step": "result_qualification",
                "server": "gaussian",
                "tool": "gaussian_gate_minimum",
                "purpose": "separate normal termination and parser success from scientific gate status",
                "side_effect": "none",
            },
            {
                "step": "execution_record",
                "server": "authorization",
                "tool": "authorization_record_execution",
                "purpose": "record command/job/artifact outcome after execution",
                "side_effect": "record_only",
            },
            {
                "step": "cancel_if_needed",
                "server": "remote-cluster",
                "tool": "remote_cancel_own_gaussian_job",
                "requires_ticket": True,
                "purpose": "stop an authorized job only when operator requests cancellation",
                "side_effect": "remote_scheduler_write_when_authorized",
            },
        ]
    else:
        return {
            "status": "BLOCK",
            "engine": engine,
            "task_family": task_family,
            "blockers": ["unsupported_engine"],
            "supported_engines": ["vasp", "gaussian"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    return {
        "status": "ok",
        "schema_version": "chem_compute_real_run_plan.v1",
        "engine": engine,
        "task_family": task_family,
        "steps": steps,
        "side_effects_executed": False,
        "scheduler_completed_is_scientific_success": False,
        "parser_success_is_scientific_success": False,
        "publication_ready": False,
        "can_promote_to_success": False,
        "qualification_boundary": (
            "This is an operator plan only. It does not submit jobs, approve final inputs, "
            "collect evidence packets, or release scientific claims."
        ),
    }
