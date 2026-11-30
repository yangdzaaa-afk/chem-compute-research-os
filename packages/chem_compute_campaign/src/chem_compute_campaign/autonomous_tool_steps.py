"""Construct existing project-tool steps from explicitly supplied scope."""

from __future__ import annotations

import posixpath
from collections.abc import Sequence
from copy import deepcopy
from typing import Any

from chem_compute_campaign.autonomous_analysis_scope import (
    _MD_ANALYSIS_FIELDS,
    _MD_MSD_FIELDS,
    _MD_RDF_FIELDS,
    _QUANTUM_OUTPUT_FIELDS,
    _md_existing_analysis_needs_information,
    _md_input_locations,
    _quantum_material_scopes,
    _quantum_stage_arguments,
)
from chem_compute_campaign.autonomous_models import AutonomousResearchRequest, AutonomousToolStep
from chem_compute_campaign.autonomous_values import _scope_string, _unique_strings

_EXECUTABLE_TASK_FAMILIES = frozenset(
    {
        "surface_adsorption",
        "diffusion",
        "thermochemistry",
        "single_point_energy",
        "defect_stability",
        "ml_screening",
        "molecular_dynamics",
        "md_trajectory_analysis",
        "quantum_output_analysis",
    }
)


def _default_tool_steps(
    request: AutonomousResearchRequest,
    *,
    research_task_kind: str,
    plan_id: str,
    materials: Sequence[str] | None = None,
) -> list[AutonomousToolStep]:
    """Build a conservative project-tool chain when Codex did not spell it out.

    The generated chain uses the existing project facade for preparation, submission,
    observation, collection, and analysis. It supplies only caller-declared scope and
    identifiers; engine methods and resource parameters remain the responsibility of
    the existing project facade. A running job is represented as a resumable wait,
    never as permission to enter collection or analysis early.
    """

    if research_task_kind == "ambiguous" or research_task_kind not in _EXECUTABLE_TASK_FAMILIES:
        return []
    scope = request.available_resources
    base_task_id = _scope_string(scope, "task_id", "logical_task_id") or (
        "research-" + plan_id.rsplit(".", 1)[-1][:12]
    )
    project_root = _scope_string(scope, "project_root", "workspace_root")
    arguments: dict[str, Any]
    if research_task_kind == "quantum_output_analysis":
        return _quantum_output_analysis_steps(
            request, base_task_id=base_task_id, project_root=project_root, plan_id=plan_id
        )
    if research_task_kind == "md_trajectory_analysis":
        return _md_trajectory_analysis_steps(
            request, base_task_id=base_task_id, project_root=project_root, plan_id=plan_id
        )
    engine = {
        "surface_adsorption": "vasp",
        "diffusion": "vasp",
        "thermochemistry": "gaussian",
        "single_point_energy": "gaussian",
        "defect_stability": "vasp",
        "ml_screening": "ml",
        "molecular_dynamics": "md",
    }[research_task_kind]
    target = _scope_string(scope, "target", "cluster")
    backend = _scope_string(scope, "backend")
    steps: list[AutonomousToolStep] = []
    materials = [
        material.strip() for material in (materials or request.materials) if material.strip()
    ]
    md_locations = (
        _md_input_locations(scope, materials)[0] if engine == "md" and len(materials) > 1 else []
    )
    quantum_scopes = (
        _quantum_material_scopes(request, materials, engine=engine)[0]
        if engine in {"vasp", "gaussian"}
        else []
    )
    for index, material in enumerate(materials):
        branch_scope = quantum_scopes[index] if quantum_scopes else scope
        task_id = f"{base_task_id}-{index + 1}" if len(materials) > 1 else base_task_id
        suffix = f"-{index + 1}" if len(materials) > 1 else ""
        prepare_id = f"prepare{suffix}"
        submit_id = f"submit{suffix}"
        monitor_id = f"monitor{suffix}"
        collect_id = f"collect{suffix}"
        analyze_id = f"analyze{suffix}"
        arguments = {
            "task_id": task_id,
            "engine": engine,
            "task_family": research_task_kind,
            "execute": request.execute_requested,
        }
        for key, value in (
            ("project_root", project_root),
            ("target", target),
            ("backend", backend),
        ):
            if value:
                arguments[key] = value
        branch_workdir = _scope_string(branch_scope, "workdir", "task_workdir")
        if branch_workdir and (len(materials) == 1 or quantum_scopes):
            arguments["workdir"] = branch_workdir
        branch_resources = branch_scope.get("resources")
        if isinstance(branch_resources, dict):
            arguments["resources"] = dict(branch_resources)
        if engine == "md":
            arguments["backend"] = backend or "remote"
            declared_run_id = _scope_string(scope, "run_id")
            arguments["run_id"] = (
                declared_run_id + suffix
                if declared_run_id
                else f"{task_id}-{plan_id.rsplit('.', 1)[-1][:12]}"
            )
            for key in (
                "remote_workdir",
                "deffnm",
                "module",
                "executable",
                "job_name",
                "execution_mode",
                "timeout_seconds",
            ):
                if scope.get(key) is not None:
                    arguments[key] = scope[key]
        material_field = {
            "vasp": "structure_path",
            "gaussian": "input_file",
            "ml": "structure",
            "md": "tpr_path",
        }.get(engine)
        if material_field:
            arguments[material_field] = (
                posixpath.basename(material)
                if engine == "gaussian" and quantum_scopes
                else material
            )
        if engine == "gaussian" and (
            material.startswith("smiles:")
            or posixpath.splitext(material)[1].lower() in {".xyz", ".mol", ".sdf"}
        ):
            arguments["input_file"] = "input.gjf"
            arguments["input_bundle_arguments"] = {
                "smiles" if material.startswith("smiles:") else "structure_path": material[
                    len("smiles:") :
                ]
                if material.startswith("smiles:")
                else material
            }
        if md_locations:
            arguments["remote_workdir"], arguments["tpr_path"] = md_locations[index]
        submit_arguments = {**arguments, "execute": request.execute_requested}
        submit_dependencies = [prepare_id]
        resource_dependencies = []
        if md_locations or quantum_scopes:
            # Prepare every task authority before the first wait. Pending submits
            # hydrate their directory there, never from a redacted derived plan.
            submit_arguments.pop("remote_workdir", None)
            concurrency = scope.get("max_concurrent_tasks", 1)
            if index >= concurrency:
                resource_dependencies.append(f"monitor-{index + 1 - concurrency}")
        arguments, submit_arguments, status_arguments, collect_arguments, analyze_arguments = (
            _project_stage_arguments(
                request,
                arguments,
                submit_arguments,
                engine=engine,
                branch_scope=branch_scope,
                quantum_scopes=quantum_scopes,
                material_count=len(materials),
                suffix=suffix,
            )
        )
        branch_steps = _material_project_steps(
            prepare_id=prepare_id,
            submit_id=submit_id,
            monitor_id=monitor_id,
            collect_id=collect_id,
            analyze_id=analyze_id,
            arguments=arguments,
            submit_arguments=submit_arguments,
            status_arguments=status_arguments,
            collect_arguments=collect_arguments,
            analyze_arguments=analyze_arguments,
            submit_dependencies=submit_dependencies,
            resource_dependencies=resource_dependencies,
        )
        steps.extend(
            branch_steps[:-1] if engine == "md" and not scope.get("analysis_kind") else branch_steps
        )
    if md_locations or quantum_scopes:
        # Persist every independent task context before the first remote wait;
        # a failed preparation must not become another branch's data dependency.
        return [step for step in steps if step.stage_kind == "prepare"] + [
            step for step in steps if step.stage_kind != "prepare"
        ]
    return steps


def _resolve_materials(request: AutonomousResearchRequest) -> list[str]:
    """Resolve explicitly supplied material handles without scanning or guessing paths."""

    candidates: list[Any] = list(request.materials)
    for key in ("materials", "material_sources", "structure_sources"):
        value = request.available_resources.get(key)
        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            candidates.extend(value)
    for key in ("structure_path", "input_file", "structure", "material", "tpr_path"):
        value = request.available_resources.get(key)
        if isinstance(value, str):
            candidates.append(value)
    return _unique_strings(candidates)


def _quantum_output_analysis_steps(
    request: AutonomousResearchRequest, *, base_task_id: str, project_root: str | None, plan_id: str
) -> list[AutonomousToolStep]:
    scope = request.available_resources
    arguments = {
        key: deepcopy(scope[key]) for key in _QUANTUM_OUTPUT_FIELDS if scope.get(key) is not None
    }
    arguments.update(
        task_id=base_task_id,
        project_root=project_root,
        execute=request.execute_requested,
        run_id=_scope_string(scope, "run_id")
        or f"{base_task_id}-{plan_id.rsplit('.', 1)[-1][:12]}",
    )
    target = _scope_string(scope, "target", "cluster")
    if target:
        arguments["target"] = target
    return [
        AutonomousToolStep(
            step_id="analyze",
            tool_name="chem_compute_project_analyze",
            arguments=arguments,
            stage_kind="analyze",
            terminal_statuses=["planned", "ok", "completed", "review", "blocked", "failed"],
            result_requirements=["parsed_result_or_scientific_review"],
        )
    ]


def _md_trajectory_analysis_steps(
    request: AutonomousResearchRequest, *, base_task_id: str, project_root: str | None, plan_id: str
) -> list[AutonomousToolStep]:
    scope = request.available_resources
    if _md_existing_analysis_needs_information(request):
        return []
    arguments = {
        key: deepcopy(scope[key])
        for key in (
            "remote_workdir",
            "tpr_path",
            "module",
            "executable",
            "runtime_prefix",
            "resources",
            "timeout_seconds",
            "execution_mode",
            "local_dir",
            "analysis_index_path",
            *_MD_ANALYSIS_FIELDS,
            *_MD_RDF_FIELDS,
            *_MD_MSD_FIELDS,
        )
        if scope.get(key) is not None
    }
    arguments.update(
        task_id=base_task_id,
        engine="md",
        backend=_scope_string(scope, "backend") or "remote",
        target=_scope_string(scope, "target", "cluster"),
        execute=request.execute_requested,
        run_id=_scope_string(scope, "run_id")
        or f"{base_task_id}-{plan_id.rsplit('.', 1)[-1][:12]}",
    )
    if project_root:
        arguments["project_root"] = project_root
    return [
        AutonomousToolStep(
            step_id="analyze",
            tool_name="chem_compute_project_analyze",
            arguments=arguments,
            stage_kind="analyze",
            terminal_statuses=["planned", "ok", "completed", "review", "blocked", "failed"],
            result_requirements=["parsed_result_or_scientific_review"],
        )
    ]


def _project_stage_arguments(
    request: AutonomousResearchRequest,
    arguments: dict[str, Any],
    submit_arguments: dict[str, Any],
    *,
    engine: str,
    branch_scope: dict[str, Any],
    quantum_scopes: list[dict[str, Any]],
    material_count: int,
    suffix: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    scope = request.available_resources
    status_arguments = {
        key: arguments[key]
        for key in ("project_root", "task_id", "engine", "workdir", "target", "backend")
        if key in arguments
    }
    status_arguments["execute"] = request.execute_requested
    if engine == "md":
        # Later stages resolve the remote directory from the existing external
        # task authority. The derived research plan never stores that path.
        for key in (
            "tpr_path",
            "deffnm",
            "module",
            "executable",
            "job_name",
            "run_id",
            "timeout_seconds",
            "execution_mode",
        ):
            if key in arguments:
                status_arguments[key] = arguments[key]
    collect_arguments = dict(status_arguments)
    if engine == "md" and scope.get("artifact_names") is not None:
        collect_arguments["artifact_names"] = scope["artifact_names"]
    analyze_arguments = dict(status_arguments)
    if engine == "md":
        analyze_arguments.pop("deffnm", None)
        analyze_arguments.pop("job_name", None)
        for key in (
            *_MD_ANALYSIS_FIELDS,
            *_MD_RDF_FIELDS,
            *_MD_MSD_FIELDS,
            "analysis_index_path",
        ):
            if scope.get(key) is not None:
                analyze_arguments[key] = scope[key]
    if engine in {"vasp", "gaussian"}:
        (
            arguments,
            submit_arguments,
            status_arguments,
            collect_arguments,
            analyze_arguments,
        ) = _quantum_stage_arguments(branch_scope, arguments)
        if quantum_scopes and material_count > 1 and scope.get("run_id"):
            for stage_arguments in (
                arguments,
                submit_arguments,
                status_arguments,
                collect_arguments,
                analyze_arguments,
            ):
                stage_arguments["run_id"] = str(scope["run_id"]) + suffix
    return arguments, submit_arguments, status_arguments, collect_arguments, analyze_arguments


def _material_project_steps(
    *,
    prepare_id: str,
    submit_id: str,
    monitor_id: str,
    collect_id: str,
    analyze_id: str,
    arguments: dict[str, Any],
    submit_arguments: dict[str, Any],
    status_arguments: dict[str, Any],
    collect_arguments: dict[str, Any],
    analyze_arguments: dict[str, Any],
    submit_dependencies: list[str],
    resource_dependencies: list[str],
) -> list[AutonomousToolStep]:
    return [
        AutonomousToolStep(
            step_id=prepare_id,
            tool_name="chem_compute_project_prepare",
            arguments=arguments,
            stage_kind="prepare",
            terminal_statuses=["planned", "ok", "completed", "blocked", "failed"],
            result_requirements=["input_ready_or_explicit_blocker"],
        ),
        AutonomousToolStep(
            step_id=submit_id,
            tool_name="chem_compute_project_submit",
            arguments=submit_arguments,
            depends_on=submit_dependencies,
            after_terminal=resource_dependencies,
            stage_kind="submit",
            terminal_statuses=[
                "planned",
                "submitted",
                "ok",
                "completed",
                "blocked",
                "failed",
            ],
            result_requirements=["submission_or_explicit_blocker"],
        ),
        AutonomousToolStep(
            step_id=monitor_id,
            tool_name="chem_compute_project_status",
            arguments=status_arguments,
            depends_on=[submit_id],
            stage_kind="monitor",
            resume_policy="continue_until_terminal",
            terminal_statuses=[
                "completed",
                "collected",
                "failed",
                "blocked",
                "cancelled",
                "review",
            ],
            poll_after_seconds=30,
            result_requirements=["scheduler_or_engine_terminal_observation"],
        ),
        AutonomousToolStep(
            step_id=collect_id,
            tool_name="chem_compute_project_collect",
            arguments=collect_arguments,
            depends_on=[monitor_id],
            stage_kind="collect",
            terminal_statuses=[
                "planned",
                "collected",
                "ok",
                "completed",
                "blocked",
                "failed",
            ],
            result_requirements=["declared_artifacts_collected_or_explicit_blocker"],
        ),
        AutonomousToolStep(
            step_id=analyze_id,
            tool_name="chem_compute_project_analyze",
            arguments=analyze_arguments,
            depends_on=[collect_id],
            stage_kind="analyze",
            terminal_statuses=["planned", "ok", "completed", "review", "blocked", "failed"],
            result_requirements=["parsed_result_or_scientific_review"],
        ),
    ]
