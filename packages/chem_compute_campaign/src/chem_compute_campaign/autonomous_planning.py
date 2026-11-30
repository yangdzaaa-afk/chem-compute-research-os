"""Build and revise existing research plans without executing tool steps."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any, Literal

from chem_compute_campaign.autonomous_analysis_scope import (
    _md_existing_analysis_needs_information,
    _md_scope_needs_information,
    _quantum_existing_analysis_scope,
    _quantum_scope_needs_information,
)
from chem_compute_campaign.autonomous_models import (
    AutonomousPlanningStep,
    AutonomousResearchPlan,
    AutonomousResearchRequest,
    AutonomousToolStep,
    CandidateMethod,
    ResearchClarificationAnswer,
    ResearchClarificationRequest,
    RouteCandidate,
    ScientificObservation,
)
from chem_compute_campaign.autonomous_tool_steps import (
    _EXECUTABLE_TASK_FAMILIES,
    _default_tool_steps,
    _resolve_materials,
)
from chem_compute_campaign.autonomous_values import (
    _optional_unit,
    _plan_id_for_request,
    _safe_observation_key,
    _scope_string,
    _unique_strings,
)
from chem_compute_campaign.research_decision import (
    ResearchQuestionModel,
    build_research_question_from_mission,
    route_specs_for_question,
)
from chem_compute_campaign.workflow_recipe_registry import (
    WorkflowRecipeRegistry,
    get_default_workflow_recipe_registry,
    validate_recipe_inputs,
)


def build_autonomous_research_plan(
    request: AutonomousResearchRequest,
    *,
    recipe_registry: WorkflowRecipeRegistry | None = None,
) -> AutonomousResearchPlan:
    """Translate a user request into an internal, deterministic project-tool chain."""
    registry = recipe_registry or get_default_workflow_recipe_registry()
    recipe = (
        registry.recipe(request.recipe_id, mode="preview", inputs=request.recipe_inputs)
        if request.recipe_id is not None
        else None
    )
    recipe_inputs = validate_recipe_inputs(recipe, request.recipe_inputs) if recipe else {}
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
    # target_system is untrusted JSON-shaped data; keep the original duck-typed access.
    requested_task_kinds: Any = question.target_system.get("requested_task_kinds")
    task_kinds = list(requested_task_kinds or [research_task_kind])
    quantum_output_analysis = research_task_kind == "quantum_output_analysis"
    output_scope, output_missing = (
        _quantum_existing_analysis_scope(request, question)
        if quantum_output_analysis and not request.steps and recipe is None
        else ({}, [])
    )
    requested_md_observables: Any = question.target_system.get("requested_md_analysis_kinds") or []
    multiple_md_observables = len(requested_md_observables) > 1
    md_observable_mismatch = bool(
        requested_md_observables
        and request.available_resources.get("analysis_kind")
        and request.available_resources["analysis_kind"] not in requested_md_observables
    )
    route_candidates = [
        candidate
        for task_kind in task_kinds
        for candidate in _route_candidates_for_question(
            question,
            research_task_kind=task_kind,
            composite=bool(
                len(task_kinds) > 1
                or multiple_md_observables
                or md_observable_mismatch
                or output_missing
            ),
            md_analysis_kind=_scope_string(request.available_resources, "analysis_kind"),
            quantum_output_engine=_scope_string(output_scope, "engine"),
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
    trajectory_analysis = research_task_kind == "md_trajectory_analysis"
    analysis_source_path = _scope_string(request.available_resources, "analysis_source_path")
    resolved_materials: list[str] = (
        [analysis_source_path]
        if trajectory_analysis and analysis_source_path
        else []
        if trajectory_analysis
        else []
        if quantum_output_analysis
        else _resolve_materials(request)
    )
    if not resolved_materials and not quantum_output_analysis:
        needs_information.append("materials_or_structure_source")
    needs_information.extend(output_missing)
    blockers: list[str] = []
    md_missing = (
        _md_scope_needs_information(request, resolved_materials)
        if research_task_kind == "molecular_dynamics" and not request.steps and recipe is None
        else []
    )
    needs_information.extend(md_missing)
    analysis_missing = (
        _md_existing_analysis_needs_information(request)
        if trajectory_analysis and not request.steps and recipe is None
        else []
    )
    if multiple_md_observables and not request.steps and recipe is None:
        analysis_missing.append("multiple_md_analysis_routes_required")
    if md_observable_mismatch and not request.steps and recipe is None:
        analysis_missing.append("md_requested_observable_conflicts_with_analysis_kind")
    needs_information.extend(analysis_missing)
    quantum_missing = (
        _quantum_scope_needs_information(
            request,
            resolved_materials,
            engine="gaussian"
            if research_task_kind in {"thermochemistry", "single_point_energy"}
            else "vasp",
        )
        if research_task_kind
        in {
            "surface_adsorption",
            "diffusion",
            "defect_stability",
            "thermochemistry",
            "single_point_energy",
        }
        and not request.steps
        and recipe is None
        else []
    )
    needs_information.extend(quantum_missing)
    if recipe is not None:
        needs_information = []
    steps = (
        [
            AutonomousToolStep(
                step_id=stage.stage_id,
                tool_name=stage.tool_name,
                depends_on=list(stage.depends_on),
                stage_kind=stage.stage_kind,
            )
            for stage in recipe.stages
        ]
        if recipe
        else list(request.steps)
        or (
            []
            if len(task_kinds) > 1
            or md_missing
            or analysis_missing
            or quantum_missing
            or output_missing
            else _default_tool_steps(
                request.model_copy(update={"available_resources": output_scope})
                if quantum_output_analysis
                else request,
                research_task_kind=research_task_kind,
                plan_id=plan_id,
                materials=resolved_materials,
            )
        )
    )
    if not request.steps and recipe is None:
        for task_kind in task_kinds:
            if (
                task_kind not in _EXECUTABLE_TASK_FAMILIES
                or (
                    task_kind == "md_trajectory_analysis"
                    and request.available_resources.get("analysis_kind")
                    not in {"rdf", "energy", "msd"}
                )
            ) and task_kind != "ambiguous":
                needs_information.append(f"execution_route_unavailable:{task_kind}")
        if len(task_kinds) > 1:
            needs_information.append("composite_execution_route_unavailable")
    planning_steps = _build_planning_steps(
        request,
        route_candidates=route_candidates,
        needs_information=_unique_strings(needs_information),
        observations=observations,
    )
    clarification_requests = _clarification_requests_for_information(
        _unique_strings(needs_information), route_candidates=route_candidates
    )
    planning_status: Literal["ready", "needs_information", "blocked"] = (
        "needs_information" if needs_information else "ready"
    )
    return AutonomousResearchPlan(
        plan_id=plan_id,
        research_question=request.research_question,
        planning_context=request.planning_context,
        research_task_kind=str(question.target_system.get("research_task_kind") or "ambiguous"),
        research_task_kinds=task_kinds,
        normalized_question=question.normalized_question,
        resource_scope=deepcopy(request.available_resources),
        planning_steps=planning_steps,
        clarification_requests=clarification_requests,
        steps=steps,
        blockers=blockers,
        needs_information=_unique_strings(needs_information),
        observations=observations,
        candidate_methods=candidate_methods,
        route_candidates=route_candidates,
        planning_status=planning_status,
        recipe_id=recipe.recipe_id if recipe else None,
        recipe_inputs=recipe_inputs,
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


def replan_autonomous_research(
    previous_plan: AutonomousResearchPlan | Mapping[str, Any],
    answers: Sequence[ResearchClarificationAnswer | Mapping[str, Any]],
) -> AutonomousResearchPlan:
    """Validate answers for one persisted plan and derive a new read-only plan.

    This function deliberately accepts only clarification requests from the parent
    plan. It does not create decision objects, authorization, executable steps, or
    a continuation token.
    """

    import hashlib
    import json

    parent = AutonomousResearchPlan.model_validate(previous_plan)
    if not parent.plan_id.strip():
        raise ValueError("research_plan_parent_identity_missing")
    if parent.planning_status != "needs_information":
        raise ValueError("research_plan_clarification_window_expired")
    if not parent.clarification_requests:
        raise ValueError("research_plan_has_no_clarification_requests")
    if len({item.request_id for item in parent.clarification_requests}) != len(
        parent.clarification_requests
    ):
        raise ValueError("research_plan_clarification_identity_invalid")
    expected = {item.request_id: item for item in parent.clarification_requests}
    if len(answers) > 64:
        raise ValueError("clarification_answers_too_many")
    supplied: list[ResearchClarificationAnswer] = []
    seen: set[str] = set()
    for raw in answers:
        answer = (
            raw
            if isinstance(raw, ResearchClarificationAnswer)
            else ResearchClarificationAnswer.model_validate(raw)
        )
        if answer.request_id in seen:
            raise ValueError("clarification_answer_duplicate_request_id")
        if answer.request_id not in expected:
            raise ValueError("clarification_answer_request_id_unknown")
        seen.add(answer.request_id)
        request = expected[answer.request_id]
        _validate_clarification_answer_shape(request, answer.value)
        supplied.append(answer)
    if seen != set(expected):
        raise ValueError("clarification_answer_missing_request_id")

    canonical_answers = [
        {"request_id": answer.request_id, "value": answer.value}
        for answer in sorted(supplied, key=lambda item: item.request_id)
    ]
    canonical = json.dumps(
        canonical_answers, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    answer_digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    materials: list[str] = []
    context: list[dict[str, Any]] = []
    for answer in supplied:
        request = expected[answer.request_id]
        if request.reason_code == "materials_or_structure_source":
            values = answer.value if isinstance(answer.value, list) else [answer.value]
            materials.extend(str(value).strip() for value in values)
        else:
            context.append({"request_id": answer.request_id, "value": answer.value})
    materials = _unique_strings(materials)
    clarification_text = json.dumps(
        context, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    research_question = parent.research_question or {
        "surface_adsorption": "Calculate adsorption energy on a surface and report adsorption sites.",
        "diffusion": "Calculate a diffusion barrier on a surface.",
        "defect_stability": "Calculate defect formation energy.",
        "thermochemistry": "Calculate thermochemistry.",
        "single_point_energy": "Calculate a single-point energy.",
        "molecular_dynamics": "Run a molecular dynamics simulation.",
        "md_trajectory_analysis": "Analyze a molecular dynamics trajectory for energy.",
        "quantum_output_analysis": "Analyze existing quantum chemistry output.",
        "ml_screening": "Screen materials with machine learning.",
    }.get(parent.research_task_kind, parent.normalized_question)
    if context:
        research_question += (
            "\n用户澄清信息 (仅作为重新规划输入, 仍需独立科学决策): " + clarification_text
        )
    child_request = AutonomousResearchRequest(
        research_question=research_question,
        materials=materials,
        available_resources=deepcopy(parent.resource_scope),
        planning_context={
            **parent.planning_context,
            "parent_plan_id": parent.plan_id,
            "clarification_answer_digest": answer_digest,
        },
        execute_requested=False,
    )
    child = build_autonomous_research_plan(child_request)
    return child.model_copy(
        update={
            "parent_plan_id": parent.plan_id,
            "replan_source": "clarification_answers",
            "clarification_answer_digest": answer_digest,
            # Preserve the parent's source-labelled characterization facts while
            # keeping clarification answers out of scientific decision objects.
            "observations": deepcopy(parent.observations),
        }
    )


def _validate_clarification_answer_shape(request: ResearchClarificationRequest, value: Any) -> None:
    if request.answer_type in {"text", "selection"}:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("clarification_answer_type_mismatch")
    elif request.answer_type == "path":
        values = value if isinstance(value, list) else [value]
        if not values or any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError("clarification_answer_type_mismatch")
        if any("\x00" in item for item in values):
            raise ValueError("clarification_answer_path_invalid")
    elif request.answer_type == "mapping":
        if not isinstance(value, dict):
            raise ValueError("clarification_answer_type_mismatch")
    elif request.answer_type == "boolean" and type(value) is not bool:
        raise ValueError("clarification_answer_type_mismatch")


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
    md_analysis_kind: str | None = None,
    quantum_output_engine: str | None = None,
) -> list[RouteCandidate]:
    if research_task_kind == "ambiguous":
        return []
    routed_question = question.model_copy(
        update={
            "target_system": {
                **question.target_system,
                "research_task_kind": research_task_kind,
                "md_analysis_kind": md_analysis_kind,
                "quantum_output_engine": quantum_output_engine,
            }
        }
    )
    # Only these exact routes correspond to the existing default project chain.
    # A catalogue entry or a tool name alone never proves a runner is available.
    connected_routes = {
        "surface_adsorption": "vasp_surface_adsorption",
        "diffusion": "vasp_neb",
        "thermochemistry": "gaussian_sp_opt_freq",
        "single_point_energy": "gaussian_single_point",
        "defect_stability": "vasp_defect_formation_energy",
        "ml_screening": "ml_screening",
        "molecular_dynamics": "md_molecular_dynamics",
    }
    if md_analysis_kind in {"rdf", "energy", "msd"}:
        connected_routes["md_trajectory_analysis"] = f"gromacs_{md_analysis_kind}_analysis"
    if quantum_output_engine in {"vasp", "gaussian"}:
        connected_routes["quantum_output_analysis"] = (
            f"{quantum_output_engine}_existing_output_analysis"
        )
    candidates = []
    for spec in route_specs_for_question(routed_question):
        workflow_type = str(spec["workflow_type"])
        connected = not composite and connected_routes.get(research_task_kind) == workflow_type
        candidates.append(
            RouteCandidate.model_validate(
                {
                    **spec,
                    "task_family": research_task_kind,
                    "engine": _route_engine(spec),
                    "rationale": (
                        "现有项目工具可编排此任务族;执行前仍须核验输入、方法、软件和资源。"
                        if connected
                        else "候选方法与产物用于路线预览;该路线尚未接通自动执行链。"
                    ),
                    "execution_available": connected,
                }
            )
        )
    return candidates


def _build_planning_steps(
    request: AutonomousResearchRequest,
    *,
    route_candidates: Sequence[RouteCandidate],
    needs_information: Sequence[str],
    observations: Sequence[ScientificObservation],
) -> list[AutonomousPlanningStep]:
    """Compile a reviewable candidate tree without creating executable steps.

    Caller-supplied tool steps are already an explicit execution contract. The
    planning tree is therefore only generated for the autonomous planning path,
    where it records what remains to be reviewed before a future decision package
    or project-tool chain can be admitted.
    """

    if request.steps:
        return []
    steps = [
        AutonomousPlanningStep(
            step_id="identify-question",
            stage_kind="identify_question",
            label="识别科研问题与目标体系",
            required_information=[
                item
                for item in needs_information
                if item
                in {
                    "target_system_missing",
                    "target_property_missing",
                    "research_task_kind_unclear",
                }
            ],
        ),
        AutonomousPlanningStep(
            step_id="review-characterization",
            stage_kind="review_characterization",
            label="审查已有表征与用户观察",
            depends_on=["identify-question"],
            required_information=[] if observations else ["characterization_observations_optional"],
        ),
    ]
    if not route_candidates:
        steps.append(
            AutonomousPlanningStep(
                step_id="route-selection",
                stage_kind="route_selection",
                label="补充路线选择所需信息",
                depends_on=["review-characterization"],
                required_information=list(needs_information),
            )
        )
        return steps
    for index, candidate in enumerate(route_candidates, start=1):
        route_id = f"candidate-route-{index}"
        input_id = f"input-readiness-{index}"
        gate_id = f"decision-gate-{index}"
        steps.extend(
            [
                AutonomousPlanningStep(
                    step_id=route_id,
                    stage_kind="candidate_route",
                    label=f"审查候选路线 {candidate.workflow_type}",
                    depends_on=["review-characterization"],
                    route_workflow_type=candidate.workflow_type,
                    required_information=[candidate.expected_evidence_level],
                ),
                AutonomousPlanningStep(
                    step_id=input_id,
                    stage_kind="input_readiness",
                    label=f"核对路线 {candidate.workflow_type} 的输入与资源",
                    depends_on=[route_id],
                    route_workflow_type=candidate.workflow_type,
                    required_information=list(needs_information),
                ),
                AutonomousPlanningStep(
                    step_id=gate_id,
                    stage_kind="decision_gate",
                    label=f"等待路线 {candidate.workflow_type} 的科学决策与授权门禁",
                    depends_on=[input_id],
                    route_workflow_type=candidate.workflow_type,
                    required_information=[
                        "research_decision_package",
                        "method_modeling_parameter_decisions",
                        "authorization_if_controlled",
                    ],
                ),
            ]
        )
    return steps


def _clarification_requests_for_information(
    needs_information: Sequence[str], *, route_candidates: Sequence[RouteCandidate]
) -> list[ResearchClarificationRequest]:
    route_stage_ids = [
        f"{stage}-{index}"
        for index, _candidate in enumerate(route_candidates, start=1)
        for stage in ("input-readiness", "decision-gate")
    ]
    requests: list[ResearchClarificationRequest] = []
    for reason_code in _unique_strings(needs_information):
        answer_type: Literal["text", "path", "selection", "mapping", "boolean"]
        if reason_code == "materials_or_structure_source":
            question = "请提供要研究的材料或结构文件路径\uff0c并说明每个路径对应的材料。"
            answer_type = "path"
            required_for = route_stage_ids or ["route-selection"]
        elif reason_code == "target_system_missing":
            question = "请说明研究对象\u3001组成和必要的结构或体系范围。"
            answer_type = "text"
            required_for = ["identify-question", "route-selection"]
        elif reason_code == "target_property_missing":
            question = "请说明希望计算或分析的目标性质\uff0c以及需要的输出形式。"
            answer_type = "text"
            required_for = ["identify-question", "route-selection"]
        elif reason_code == "research_task_kind_unclear":
            question = (
                "请明确要进行的任务类型\uff0c例如结构优化\u3001吸附能\u3001轨迹分析或已有输出解析。"
            )
            answer_type = "selection"
            required_for = ["identify-question", "route-selection"]
        elif reason_code.startswith("execution_route_unavailable:"):
            task_kind = reason_code.split(":", 1)[1]
            question = (
                f"当前任务类型 {task_kind} 只有候选路线\uff0c没有接通的自动执行链。"
                "请确认是否只需要路线预览\uff0c或提供经过批准的执行路线。"
            )
            answer_type = "selection"
            required_for = route_stage_ids or ["route-selection"]
        else:
            question = f"请补充规划所需信息\uff1a{reason_code}。"
            answer_type = "text"
            required_for = route_stage_ids or ["route-selection"]
        request_id = "clarification." + re.sub(r"[^A-Za-z0-9_.-]+", "_", reason_code)
        requests.append(
            ResearchClarificationRequest(
                request_id=request_id,
                reason_code=reason_code,
                question=question,
                answer_type=answer_type,
                required_for=required_for,
            )
        )
    return requests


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
                parsed_value: int | float = int(number) if number.is_integer() else number
                rows.append((match.group(1).strip(), parsed_value, match.group(3), text))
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
        "single_point_energy": [
            (
                "gaussian",
                "method.gaussian.single_point.v1",
                "固定几何的单点能;方法、基组、电荷和自旋需要显式给出。",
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
