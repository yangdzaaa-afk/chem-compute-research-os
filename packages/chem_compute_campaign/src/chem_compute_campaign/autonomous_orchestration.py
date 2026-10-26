from __future__ import annotations

import posixpath
import re
import secrets
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.research_decision import (
    ResearchQuestionModel,
    build_research_question_from_mission,
    route_specs_for_question,
)


class AutonomousToolStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    stage_kind: str = "operation"
    resume_policy: str = "continue_in_active_session"
    terminal_statuses: list[str] = Field(default_factory=list)
    poll_after_seconds: int | None = Field(default=None, ge=0)
    result_requirements: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_step(self) -> AutonomousToolStep:
        if not self.step_id.strip() or not self.tool_name.strip():
            raise ValueError("step_id and tool_name must be non-empty")
        if self.step_id in self.depends_on:
            raise ValueError("a tool step cannot depend on itself")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("depends_on must be unique")
        return self


class AutonomousResearchRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_question: str
    characterization: str | list[str] | dict[str, Any] = ""
    materials: list[str] = Field(default_factory=list)
    available_resources: dict[str, Any] = Field(default_factory=dict)
    steps: list[AutonomousToolStep] = Field(default_factory=list)
    execute_requested: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> AutonomousResearchRequest:
        if not self.research_question.strip():
            raise ValueError("research_question must be non-empty")
        if not self.available_resources:
            raise ValueError("available_resources must describe the allowed resource scope")
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("step_id values must be unique")
        known = set(step_ids)
        for step in self.steps:
            missing = set(step.depends_on) - known
            if missing:
                raise ValueError(f"step {step.step_id} has unknown dependencies: {sorted(missing)}")
        _validate_acyclic(self.steps)
        return self


class ScientificObservation(BaseModel):
    """A bounded, source-labelled observation extracted from characterization input."""

    model_config = ConfigDict(frozen=True)

    observation_id: str
    key: str
    value: str | float | int | bool
    unit: str | None = None
    source: str = "user_characterization"
    raw: str | None = None


class CandidateMethod(BaseModel):
    """A route hint, never a scientific approval or final parameter decision."""

    model_config = ConfigDict(frozen=True)

    method_id: str
    engine: str
    task_family: str
    rationale: str
    evidence_level: str = "route_candidate"


class RouteCandidate(BaseModel):
    """A route preview that carries its execution boundary explicitly."""

    model_config = ConfigDict(frozen=True)

    workflow_type: str
    task_family: str
    engine: str
    rationale: str
    modeling_assumptions: list[str] = Field(default_factory=list)
    method_profile_candidates: list[str] = Field(default_factory=list)
    parameter_decision_candidates: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    required_authorizations: list[str] = Field(default_factory=list)
    expected_artifacts: list[str] = Field(default_factory=list)
    expected_evidence_level: str
    execution_available: bool = False
    execution_availability_scope: str = (
        "project_tool_chain_only_not_backend_or_scientific_readiness"
    )


class AutonomousResearchPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    plan_id: str
    research_task_kind: str
    research_task_kinds: list[str] = Field(default_factory=list)
    route_catalog_version: str = "chem_compute.research_routes.v1"
    normalized_question: str
    resource_scope: dict[str, Any]
    steps: list[AutonomousToolStep] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    needs_information: list[str] = Field(default_factory=list)
    observations: list[ScientificObservation] = Field(default_factory=list)
    candidate_methods: list[CandidateMethod] = Field(default_factory=list)
    route_candidates: list[RouteCandidate] = Field(default_factory=list)
    planning_status: Literal["ready", "needs_information", "blocked"] = "ready"
    automatic_boundary: str = "Run ordinary project operations within the supplied resource scope; pause on scientific or destructive ambiguity."


def build_autonomous_research_plan(
    request: AutonomousResearchRequest,
) -> AutonomousResearchPlan:
    """Translate a user request into an internal, deterministic project-tool chain."""
    plan_id = _plan_id_for_request(request)
    mission_id = "mission." + plan_id.rsplit(".", 1)[-1]
    question = build_research_question_from_mission(
        {
            "mission_id": mission_id,
            "user_goal_text": request.research_question,
            "source_refs": ["source:user-research-question"],
            "operator_ref": "operator:codex",
            "method_refs": ["method:autonomous-orchestration.v1"],
            "evidence_refs": ["evidence:user-characterization"],
        }
    )
    observations = _extract_characterization_observations(request.characterization)
    candidate_methods = _candidate_methods_for_question(
        str(question.target_system.get("research_task_kind") or "ambiguous")
    )
    research_task_kind = str(question.target_system.get("research_task_kind") or "ambiguous")
    task_kinds = list(question.target_system.get("requested_task_kinds") or [research_task_kind])
    route_candidates = [
        candidate
        for task_kind in task_kinds
        for candidate in _route_candidates_for_question(
            question, research_task_kind=task_kind, composite=len(task_kinds) > 1
        )
    ]
    if not candidate_methods:
        candidate_methods = [
            CandidateMethod(
                method_id=profile,
                engine=candidate.engine,
                task_family=candidate.task_family,
                rationale=candidate.rationale,
            )
            for candidate in route_candidates
            for profile in candidate.method_profile_candidates
        ]
    needs_information = list(question.ambiguity_flags)
    resolved_materials = _resolve_materials(request)
    if not resolved_materials:
        needs_information.append("materials_or_structure_source")
    blockers: list[str] = []
    md_missing = (
        _md_scope_needs_information(request, resolved_materials)
        if research_task_kind == "molecular_dynamics" and not request.steps
        else []
    )
    needs_information.extend(md_missing)
    steps = list(request.steps) or (
        []
        if len(task_kinds) > 1 or md_missing
        else _default_tool_steps(
            request,
            research_task_kind=research_task_kind,
            plan_id=plan_id,
            materials=resolved_materials,
        )
    )
    if not request.steps:
        for task_kind in task_kinds:
            if task_kind not in _EXECUTABLE_TASK_FAMILIES and task_kind != "ambiguous":
                needs_information.append(f"execution_route_unavailable:{task_kind}")
        if len(task_kinds) > 1:
            needs_information.append("composite_execution_route_unavailable")
    planning_status: Literal["ready", "needs_information", "blocked"] = (
        "needs_information" if needs_information else "ready"
    )
    return AutonomousResearchPlan(
        plan_id=plan_id,
        research_task_kind=str(question.target_system.get("research_task_kind") or "ambiguous"),
        research_task_kinds=task_kinds,
        normalized_question=question.normalized_question,
        resource_scope=dict(request.available_resources),
        steps=steps,
        blockers=blockers,
        needs_information=_unique_strings(needs_information),
        observations=observations,
        candidate_methods=candidate_methods,
        route_candidates=route_candidates,
        planning_status=planning_status,
        **(
            {
                "automatic_boundary": "已准备的 GROMACS 输入:只推进到结果收回;未声明分析,不自动选择分析项或判断科学合格。"
            }
            if research_task_kind == "molecular_dynamics"
            and not request.available_resources.get("analysis_kind")
            and not request.steps
            else {}
        ),
    )


_EXECUTABLE_TASK_FAMILIES = frozenset(
    {
        "surface_adsorption",
        "diffusion",
        "thermochemistry",
        "defect_stability",
        "ml_screening",
        "molecular_dynamics",
    }
)


def _route_engine(route_spec: Mapping[str, Any]) -> str:
    """Derive engine ownership from method families, not arbitrary route prefixes."""
    engines = set()
    for profile in route_spec.get("method_profile_candidates", []):
        parts = str(profile).split(".")
        if len(parts) > 1:
            engines.add(
                {"structure_preview": "structure", "literature": "literature"}.get(
                    parts[1], parts[1]
                )
            )
    return next(iter(engines)) if len(engines) == 1 else "multi_engine" if engines else "unknown"


def _route_candidates_for_question(
    question: ResearchQuestionModel,
    *,
    research_task_kind: str,
    composite: bool = False,
) -> list[RouteCandidate]:
    if research_task_kind == "ambiguous":
        return []
    routed_question = question.model_copy(
        update={
            "target_system": {**question.target_system, "research_task_kind": research_task_kind}
        }
    )
    # Only these exact routes correspond to the existing default project chain.
    # A catalogue entry or a tool name alone never proves a runner is available.
    connected_routes = {
        "surface_adsorption": "vasp_surface_adsorption",
        "diffusion": "vasp_neb",
        "thermochemistry": "gaussian_sp_opt_freq",
        "defect_stability": "vasp_defect_formation_energy",
        "ml_screening": "ml_screening",
        "molecular_dynamics": "md_molecular_dynamics",
    }
    candidates = []
    for spec in route_specs_for_question(routed_question):
        workflow_type = str(spec["workflow_type"])
        connected = not composite and connected_routes.get(research_task_kind) == workflow_type
        candidates.append(
            RouteCandidate(
                **spec,
                task_family=research_task_kind,
                engine=_route_engine(spec),
                rationale=(
                    "现有项目工具可编排此任务族;执行前仍须核验输入、方法、软件和资源。"
                    if connected
                    else "候选方法与产物用于路线预览;该路线尚未接通自动执行链。"
                ),
                execution_available=connected,
            )
        )
    return candidates


_MD_ANALYSIS_FIELDS = (
    "analysis_kind",
    "analysis_source_path",
    "analysis_output_name",
    "analysis_selection",
)


def _md_path_invalid(value: str) -> bool:
    return (
        not value
        or "\\" in value
        or ".." in value.split("/")
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or value.startswith("//")
    )


def _md_input_locations(
    scope: Mapping[str, Any], materials: Sequence[str]
) -> tuple[list[tuple[str, str]], list[str]]:
    """Resolve prepared inputs on the remote POSIX filesystem, without staging."""
    root = _scope_string(scope, "remote_workdir") or ""
    if _md_path_invalid(root) or not root.startswith("/"):
        return [], ["md_remote_workdir_invalid"]
    root = posixpath.normpath(root)
    locations: list[tuple[str, str]] = []
    missing: list[str] = []
    directories: set[str] = set()
    for material in materials:
        if _md_path_invalid(material):
            missing.append("md_input_path_invalid")
            continue
        path = posixpath.normpath(posixpath.join(root, material))
        if not path.startswith(root.rstrip("/") + "/"):
            missing.append("md_input_path_outside_workdir")
            continue
        directory, filename = posixpath.split(path)
        if directory == root or directory in directories:
            missing.append("md_independent_workdirs_required")
        directories.add(directory)
        locations.append((directory, filename))
    return locations, missing


def _md_scope_needs_information(
    request: AutonomousResearchRequest,
    materials: Sequence[str],
) -> list[str]:
    """Admit only the prepared-input route, without inventing MD scientific choices."""
    scope = request.available_resources
    missing = []
    if len(materials) > 1:
        _, path_missing = _md_input_locations(scope, materials)
        missing.extend(path_missing)
        for key in ("analysis_source_path", "analysis_index_path"):
            value = scope.get(key)
            if value is not None and (
                not isinstance(value, str) or _md_path_invalid(value) or value.startswith("/")
            ):
                missing.append("md_branch_analysis_path_invalid")
    if not materials or any(not item.lower().endswith(".tpr") for item in materials):
        missing.append("md_prepared_tpr_required")
    concurrency = scope.get("max_concurrent_tasks", 1)
    if type(concurrency) is not int or concurrency <= 0:
        missing.append("md_max_concurrent_tasks_invalid")
    for key, aliases in (
        ("target", ("target", "cluster")),
        ("remote_workdir", ("remote_workdir",)),
    ):
        if not _scope_string(scope, *aliases):
            missing.append(f"{key}_required")
    if not isinstance(scope.get("resources"), dict) or not scope["resources"]:
        missing.append("md_resources_required")
    if str(scope.get("backend") or "remote").strip().lower() not in {
        "remote",
        "gromacs",
        "gromacs-slurm",
        "gromacs_slurm",
    }:
        missing.append("md_gromacs_remote_backend_required")
    if any(scope.get(key) is not None for key in (*_MD_ANALYSIS_FIELDS, "analysis_index_path")):
        missing.extend(
            f"gromacs_{key}_required"
            for key in _MD_ANALYSIS_FIELDS
            if not _scope_string(scope, key)
        )
        kind = _scope_string(scope, "analysis_kind")
        if kind and kind not in {"energy", "msd"}:
            missing.append("gromacs_analysis_kind_unsupported")
    return missing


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
    workdir = _scope_string(scope, "workdir", "task_workdir")
    engine = {
        "surface_adsorption": "vasp",
        "diffusion": "vasp",
        "thermochemistry": "gaussian",
        "defect_stability": "vasp",
        "ml_screening": "ml",
        "molecular_dynamics": "md",
    }[research_task_kind]
    target = _scope_string(scope, "target", "cluster")
    backend = _scope_string(scope, "backend")
    declared_resources = scope.get("resources")
    steps: list[AutonomousToolStep] = []
    materials = [
        material.strip() for material in (materials or request.materials) if material.strip()
    ]
    md_locations = (
        _md_input_locations(scope, materials)[0] if engine == "md" and len(materials) > 1 else []
    )
    for index, material in enumerate(materials):
        task_id = f"{base_task_id}-{index + 1}" if len(materials) > 1 else base_task_id
        suffix = f"-{index + 1}" if len(materials) > 1 else ""
        prepare_id = f"prepare{suffix}"
        submit_id = f"submit{suffix}"
        monitor_id = f"monitor{suffix}"
        collect_id = f"collect{suffix}"
        analyze_id = f"analyze{suffix}"
        arguments: dict[str, Any] = {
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
        if workdir and len(materials) == 1:
            arguments["workdir"] = workdir
        if isinstance(declared_resources, dict):
            arguments["resources"] = dict(declared_resources)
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
            arguments[material_field] = material
        if md_locations:
            arguments["remote_workdir"], arguments["tpr_path"] = md_locations[index]
        submit_arguments = {**arguments, "execute": request.execute_requested}
        submit_dependencies = [prepare_id]
        if md_locations:
            # Prepare every task authority before the first wait. Pending submits
            # hydrate their directory there, never from a redacted derived plan.
            submit_arguments.pop("remote_workdir", None)
            submit_dependencies = [f"prepare-{i + 1}" for i in range(len(materials))]
            concurrency = scope.get("max_concurrent_tasks", 1)
            if index >= concurrency:
                submit_dependencies.append(f"monitor-{index + 1 - concurrency}")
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
            for key in (*_MD_ANALYSIS_FIELDS, "analysis_index_path"):
                if scope.get(key) is not None:
                    analyze_arguments[key] = scope[key]
        branch_steps = [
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
        steps.extend(
            branch_steps[:-1] if engine == "md" and not scope.get("analysis_kind") else branch_steps
        )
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


def _extract_characterization_observations(
    characterization: str | list[str] | dict[str, Any],
) -> list[ScientificObservation]:
    """Extract small, typed observations while preserving the original source text.

    This deliberately does not interpret observations as method parameters. It only
    makes user-provided evidence searchable and visible to later scientific routing.
    """

    import hashlib

    rows: list[tuple[str, Any, str | None, str]] = []
    if isinstance(characterization, Mapping):
        for key, value in characterization.items():
            if isinstance(value, Mapping) and "value" in value:
                rows.append((str(key), value.get("value"), _optional_unit(value), str(value)))
            elif isinstance(value, (str, int, float, bool)):
                rows.append((str(key), value, None, str(value)))
    else:
        pieces = characterization if isinstance(characterization, list) else [characterization]
        for piece in pieces:
            if not isinstance(piece, str) or not piece.strip():
                continue
            text = piece.strip()
            match = re.match(
                r"^\s*([^:=]{1,64})\s*[:=]\s*([-+]?\d+(?:\.\d+)?)\s*([A-Za-zµÅ/%^0-9.-]+)?\s*$",
                text,
            )
            if match:
                number = float(match.group(2))
                value: int | float = int(number) if number.is_integer() else number
                rows.append((match.group(1).strip(), value, match.group(3), text))
            else:
                rows.append(("observation", text, None, text))
    observations: list[ScientificObservation] = []
    for key, value, unit, raw in rows:
        if not isinstance(value, (str, int, float, bool)) or isinstance(value, bytes):
            continue
        canonical = f"{key}|{value}|{unit or ''}|{raw}"
        observation_id = "obs." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
        observations.append(
            ScientificObservation(
                observation_id=observation_id,
                key=_safe_observation_key(key),
                value=value,
                unit=unit,
                raw=raw,
            )
        )
    return observations


def _candidate_methods_for_question(research_task_kind: str) -> list[CandidateMethod]:
    routes: dict[str, list[tuple[str, str, str]]] = {
        "surface_adsorption": [
            (
                "vasp",
                "method.vasp.surface_adsorption.v1",
                "比较表面吸附构型和吸附能,需要先审查表面模型、覆盖度和参考态。",
            ),
            (
                "vasp",
                "method.vasp.site_coverage_screen.v1",
                "对多个位点或覆盖度做候选筛选,筛选结果仍需独立收敛和资格检查。",
            ),
        ],
        "diffusion": [
            (
                "vasp",
                "method.vasp.neb_diffusion.v1",
                "迁移势垒通常需要端点审查和 NEB,不能仅凭两个静态能量得出能垒。",
            )
        ],
        "thermochemistry": [
            (
                "gaussian",
                "method.gaussian.thermochemistry.v1",
                "适用于分子几何、频率和热化学候选,方法和基组需要按体系复核。",
            ),
            (
                "vasp",
                "method.vasp.reaction_energy.v1",
                "固体或表面反应能量可以走 DFT 反应能路线,参考态必须显式绑定。",
            ),
        ],
        "defect_stability": [
            (
                "vasp",
                "method.vasp.defect_formation_energy.v1",
                "缺陷形成能需要化学势、超胞、有限尺寸和电荷修正信息。",
            )
        ],
        "ml_screening": [
            (
                "ml",
                "method.ml.candidate_screening.v1",
                "用于候选排序和预筛选,预测不能替代独立高等级计算或实验验证。",
            )
        ],
    }
    return [
        CandidateMethod(
            method_id=method_id,
            engine=engine,
            task_family=research_task_kind,
            rationale=rationale,
        )
        for engine, method_id, rationale in routes.get(research_task_kind, [])
    ]


def _optional_unit(value: Mapping[str, Any]) -> str | None:
    for key in ("unit", "units"):
        unit = value.get(key)
        if isinstance(unit, str) and unit.strip():
            return unit.strip()
    return None


def _safe_observation_key(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "_", value.strip())
    return normalized.strip("_")[:96] or "observation"


def _unique_strings(values: Sequence[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        item = value.strip()
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _scope_string(scope: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = scope.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


class AutonomousStepResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: str
    tool_name: str
    status: str
    result: dict[str, Any] = Field(default_factory=dict)


class AutonomousRunReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str
    plan_id: str | None = None
    completed_steps: list[AutonomousStepResult] = Field(default_factory=list)
    blocked_step: str | None = None
    blockers: list[str] = Field(default_factory=list)
    information_requests: list[str] = Field(default_factory=list)
    next_action: str
    current_stage: str | None = None
    waiting_stages: list[str] = Field(default_factory=list)
    next_stage: str | None = None
    needs_continuation: bool = False
    needs_user_intervention: bool = False
    resume_token: str | None = None
    qualification_ceiling: str = "not_qualified"


ToolInvoker = Callable[[str, dict[str, Any]], Mapping[str, Any]]

_ALLOWED_TOOL_PREFIXES = ("chem_compute_project_",)
_WAITING_LIFECYCLES = frozenset(
    {"submitted", "queued", "running", "observed", "waiting", "pending"}
)
_ALLOWED_PROJECT_TOOLS = frozenset(
    {
        "chem_compute_project_advance",
        "chem_compute_project_adopt",
        "chem_compute_project_analyze",
        "chem_compute_project_batch",
        "chem_compute_project_collect",
        "chem_compute_project_free_energy",
        "chem_compute_project_prepare",
        "chem_compute_project_reconcile",
        "chem_compute_project_recover",
        "chem_compute_project_status",
        "chem_compute_project_submit",
        "chem_compute_project_tasks",
        "chem_compute_project_vasp_assess",
        "chem_compute_project_workflow",
    }
)


def orchestrate_autonomous_research(
    request: AutonomousResearchRequest,
    invoke_tool: ToolInvoker,
    *,
    initial_completed_steps: Sequence[AutonomousStepResult] = (),
    plan_id: str | None = None,
) -> AutonomousRunReceipt:
    """Run a Codex-authored internal tool chain through existing project tools."""
    completed: dict[str, AutonomousStepResult] = {
        step.step_id: step for step in initial_completed_steps
    }
    finished = set(completed)
    waiting: list[AutonomousToolStep] = []
    deferred: list[str] = []
    plan_id = plan_id or _plan_id_for_request(request)
    ordered = _topological_order(request.steps)
    for position, step in enumerate(ordered):
        if step.step_id in completed:
            continue
        if not _is_allowed_project_tool(step.tool_name):
            return AutonomousRunReceipt(
                status="blocked",
                plan_id=plan_id,
                completed_steps=list(completed.values()),
                blocked_step=step.step_id,
                blockers=["tool_not_allowed_for_research_orchestration"],
                next_action="Revise the internal tool plan to use an allowed project operation.",
            )
        if any(dependency not in finished for dependency in step.depends_on):
            deferred.append(step.step_id)
            continue
        try:
            result = dict(invoke_tool(step.tool_name, dict(step.arguments)))
        except Exception as exc:
            result = {"status": "error", "blockers": [type(exc).__name__]}
        status = str(result.get("status") or "unknown").lower()
        completed[step.step_id] = AutonomousStepResult(
            step_id=step.step_id,
            tool_name=step.tool_name,
            status=status,
            result=result,
        )
        lifecycle = _lifecycle_status(result)
        if step.stage_kind == "monitor" and lifecycle in _WAITING_LIFECYCLES:
            waiting.append(step)
            continue
        # A successful transport/facade response must not hide a failed job.
        if lifecycle in {"failed", "blocked", "cancelled", "review"}:
            status = lifecycle
        successful = {"ok", "completed", "submitted", "running", "planned"}
        if step.stage_kind in {"monitor", "collect"}:
            successful.add("collected")
        if status not in successful:
            blockers = result.get("blockers") or [f"step_{status}"]
            return AutonomousRunReceipt(
                status="blocked" if status == "blocked" else "failed",
                plan_id=plan_id,
                completed_steps=list(completed.values()),
                blocked_step=step.step_id,
                blockers=[str(item) for item in blockers],
                next_action="Inspect the reported blocker; later steps were not run.",
                current_stage=step.step_id,
                next_stage=ordered[position + 1].step_id if position + 1 < len(ordered) else None,
                needs_user_intervention=True,
            )
        finished.add(step.step_id)
    if waiting:
        current = waiting[0]
        return AutonomousRunReceipt(
            status="waiting",
            plan_id=plan_id,
            completed_steps=list(completed.values()),
            next_action="独立分支已推进;继续观察等待中的作业,仅在对应作业完成后收回和分析。",
            current_stage=current.step_id,
            waiting_stages=[step.step_id for step in waiting],
            next_stage=next(
                (step.step_id for step in ordered if current.step_id in step.depends_on), None
            ),
            needs_continuation=True,
            resume_token=_resume_token(request, current, completed[current.step_id].result),
            qualification_ceiling="engineering_check",
        )
    if deferred:
        return AutonomousRunReceipt(
            status="blocked",
            plan_id=plan_id,
            completed_steps=list(completed.values()),
            blocked_step=deferred[0],
            blockers=["tool_step_dependency_not_completed"],
            next_action="核对未完成的前置步骤后继续。",
        )
    return AutonomousRunReceipt(
        status="completed" if completed else "planned",
        plan_id=plan_id,
        completed_steps=list(completed.values()),
        next_action="Review the collected calculation results and scientific limitations.",
        current_stage=ordered[-1].step_id if ordered else None,
        qualification_ceiling="engineering_check" if completed else "not_qualified",
    )


def continue_autonomous_research(
    request: AutonomousResearchRequest,
    previous_receipt: AutonomousRunReceipt,
    invoke_tool: ToolInvoker,
) -> AutonomousRunReceipt:
    """Re-observe every waiting branch, preserving completed prerequisites."""

    current_stage = previous_receipt.current_stage
    by_id = {step.step_id: step for step in request.steps}
    waiting_ids = previous_receipt.waiting_stages or ([current_stage] if current_stage else [])
    waiting_set = set(waiting_ids)
    recorded = {step.step_id: step for step in previous_receipt.completed_steps}
    valid = (
        previous_receipt.status == "waiting"
        and previous_receipt.needs_continuation
        and bool(previous_receipt.resume_token)
        and bool(previous_receipt.plan_id)
        and bool(waiting_ids)
        and current_stage == waiting_ids[0]
        and len(waiting_ids) == len(waiting_set)
        and len(recorded) == len(previous_receipt.completed_steps)
        and waiting_set <= recorded.keys()
        and recorded.keys() <= by_id.keys()
        and all(
            recorded[step_id].tool_name == by_id[step_id].tool_name
            and all(
                dependency in recorded and dependency not in waiting_set
                for dependency in by_id[step_id].depends_on
            )
            and (
                by_id[step_id].stage_kind == "monitor"
                and _lifecycle_status(recorded[step_id].result) in _WAITING_LIFECYCLES
                if step_id in waiting_set
                else _lifecycle_status(recorded[step_id].result)
                not in {"failed", "blocked", "cancelled", "review", "unknown"}
                and not (
                    by_id[step_id].stage_kind == "monitor"
                    and _lifecycle_status(recorded[step_id].result) in _WAITING_LIFECYCLES
                )
            )
            for step_id in recorded
        )
    )
    if not valid:
        return AutonomousRunReceipt(
            status="blocked",
            plan_id=previous_receipt.plan_id,
            completed_steps=previous_receipt.completed_steps,
            blockers=["research_receipt_not_resumable"],
            next_action="核对本项目当前等待阶段与回执,已完成或结果不确定的执行不能重放。",
        )
    if not request.execute_requested:
        return previous_receipt
    prior = [step for step in previous_receipt.completed_steps if step.step_id not in waiting_set]
    return orchestrate_autonomous_research(
        request,
        invoke_tool,
        initial_completed_steps=prior,
        plan_id=previous_receipt.plan_id,
    )


def _plan_id_for_request(request: AutonomousResearchRequest) -> str:
    """Hash logical intent; preview/execution switches are runtime controls."""

    import hashlib
    import json

    logical = request.model_dump(mode="json")
    logical.pop("execute_requested", None)
    for step in logical["steps"]:
        step["arguments"].pop("execute", None)
    canonical = json.dumps(logical, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "research-plan." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def _lifecycle_status(result: Mapping[str, Any]) -> str:
    """Extract the scheduler/engine lifecycle without changing the public facade status."""

    candidates: list[Any] = [result.get("lifecycle_status"), result.get("target_result_status")]
    details = result.get("details")
    if isinstance(details, Mapping):
        candidates.extend(
            [
                details.get("lifecycle_status"),
                details.get("target_status"),
                details.get("scheduler_status"),
            ]
        )
        scheduler = details.get("scheduler")
        if isinstance(scheduler, Mapping):
            candidates.extend([scheduler.get("status"), scheduler.get("state")])
        progress = details.get("progress")
        if isinstance(progress, Mapping):
            candidates.extend([progress.get("status"), progress.get("state")])
    candidates.append(result.get("status"))
    for candidate in candidates:
        value = str(candidate or "").strip().lower()
        if value in {
            "submitted",
            "queued",
            "pending",
            "running",
            "observed",
            "waiting",
            "completed",
            "collected",
            "failed",
            "blocked",
            "cancelled",
            "review",
            "planned",
            "ok",
        }:
            return value
    return "unknown"


def _resume_token(
    request: AutonomousResearchRequest,
    step: AutonomousToolStep,
    result: Mapping[str, Any],
) -> str:
    import hashlib
    import json

    payload = {
        "plan": request.model_dump(mode="json"),
        "observation_nonce": secrets.token_hex(16),
        "step_id": step.step_id,
        "result": {
            key: result.get(key)
            for key in ("task_id", "job_id", "job_ids", "run_id", "status", "details")
            if result.get(key) is not None
        },
    }
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "resume." + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _is_allowed_project_tool(tool_name: str) -> bool:
    return tool_name in _ALLOWED_PROJECT_TOOLS and tool_name.startswith(_ALLOWED_TOOL_PREFIXES)


def _validate_acyclic(steps: Sequence[AutonomousToolStep]) -> None:
    state: dict[str, int] = {}
    by_id = {step.step_id: step for step in steps}

    def visit(step_id: str) -> None:
        marker = state.get(step_id, 0)
        if marker == 1:
            raise ValueError("tool steps contain a dependency cycle")
        if marker == 2:
            return
        state[step_id] = 1
        for dependency in by_id[step_id].depends_on:
            visit(dependency)
        state[step_id] = 2

    for step_id in by_id:
        visit(step_id)


def _topological_order(steps: Sequence[AutonomousToolStep]) -> list[AutonomousToolStep]:
    by_id = {step.step_id: step for step in steps}
    ordered: list[AutonomousToolStep] = []
    seen: set[str] = set()

    def visit(step_id: str) -> None:
        if step_id in seen:
            return
        for dependency in by_id[step_id].depends_on:
            visit(dependency)
        seen.add(step_id)
        ordered.append(by_id[step_id])

    for step in steps:
        visit(step.step_id)
    return ordered
