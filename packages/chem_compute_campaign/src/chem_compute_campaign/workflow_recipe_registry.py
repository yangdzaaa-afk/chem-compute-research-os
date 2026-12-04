"""Explicit recipe and tool-adapter contracts for the existing research orchestrator."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    OutputRef,
    SideEffectLevel,
    StageReceipt,
    StageSpec,
    WorkflowPlan,
    output_refs_sha256,
)
from chem_compute_vasp.modeling import (
    CandidateStructureManifest,
    VaspCandidatePreparePreview,
    build_vasp_candidate_prepare_preview,
)
from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

_RECIPE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
PROJECT_TOOL_ALLOWLIST = frozenset(
    {
        "chem_compute_call_tool",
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
        "chem_compute_project_structure_screen",
        "chem_compute_project_submit",
        "chem_compute_project_tasks",
        "chem_compute_project_vasp_assess",
        "chem_compute_project_workflow",
        "chem_compute_real_run_qualify",
    }
)
_RECEIPT_FIELDS = frozenset(
    {
        "attempt_id",
        "checkpoint_ref",
        "exit_code",
        "input_identity",
        "legacy_run_id",
        "result_summary",
    }
)
_STAGE_KINDS = frozenset(
    {"operation", "prepare", "submit", "monitor", "collect", "analyze", "qualify"}
)
VASP_COLLECT_ANALYZE_RECIPE_ID = "vasp.collect-analyze.v1"
VASP_STRUCTURE_SCREENING_RECIPE_ID = "vasp.structure-screening.v1"
VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID = "vasp.adsorbate-structure-screening.v1"
VASP_CANDIDATE_LIFECYCLE_RECIPE_ID = "vasp.candidate-lifecycle.v1"
VASP_NEB_LIFECYCLE_RECIPE_ID = "vasp.neb-lifecycle.v1"
GAUSSIAN_LIFECYCLE_RECIPE_ID = "gaussian.lifecycle.v1"
MD_GROMACS_LIFECYCLE_RECIPE_ID = "md.gromacs-lifecycle.v1"
_PROJECT_ADAPTER_BACKEND = "project.facade.v1"
_STRUCTURE_SCREENING_ADAPTER_BACKEND = "local.ase-emt.structure-screening.v1"
_CANDIDATE_HANDOFF_ADAPTER_BACKEND = "local.vasp-candidate-handoff.v1"
_VASP_ANALYSIS_KINDS = frozenset({"output", "convergence"})
_VASP_JOB_REF_PREFIX = "scheduler-job:"


class RecipeParameterSource(BaseModel):
    """A declared source for one argument passed to a registered domain adapter."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: Literal["recipe_input", "output_ref", "receipt_field"]
    input_name: str | None = None
    predecessor_stage: str | None = None
    output_index: int | None = Field(default=None, ge=0)
    receipt_field: str | None = None

    @model_validator(mode="after")
    def validate_source(self) -> RecipeParameterSource:
        if self.source == "recipe_input":
            if (
                not self.input_name
                or self.predecessor_stage
                or self.output_index is not None
                or self.receipt_field
            ):
                raise ValueError("recipe_input source requires only input_name")
        elif self.source == "output_ref":
            if (
                not self.predecessor_stage
                or self.output_index is None
                or self.input_name
                or self.receipt_field
            ):
                raise ValueError("output_ref source requires predecessor_stage and output_index")
        elif (
            not self.predecessor_stage
            or self.receipt_field not in _RECEIPT_FIELDS
            or self.input_name
            or self.output_index is not None
        ):
            raise ValueError("receipt_field source is invalid or unsupported")
        return self


class WorkflowRecipeStage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stage_id: str
    tool_name: str
    backend: str
    stage_kind: str = "operation"
    depends_on: tuple[str, ...] = ()
    side_effect_level: SideEffectLevel = "none"
    argument_sources: dict[str, RecipeParameterSource] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_stage(self) -> WorkflowRecipeStage:
        if not _RECIPE_ID_RE.fullmatch(self.stage_id):
            raise ValueError("recipe stage_id is invalid")
        if self.tool_name not in PROJECT_TOOL_ALLOWLIST:
            raise ValueError("recipe tool is not in the project tool allowlist")
        if not _RECIPE_ID_RE.fullmatch(self.backend):
            raise ValueError("recipe backend is invalid")
        if self.stage_kind not in _STAGE_KINDS:
            raise ValueError("recipe stage_kind is not registered")
        if len(set(self.depends_on)) != len(self.depends_on) or self.stage_id in self.depends_on:
            raise ValueError("recipe stage dependencies are invalid")
        if any(not key.strip() for key in self.argument_sources):
            raise ValueError("recipe argument names must be non-empty")
        if "project_root" in self.argument_sources:
            raise ValueError("recipe arguments cannot override the research project root")
        return self


class WorkflowRecipe(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    recipe_id: str
    input_names: tuple[str, ...] = ()
    input_defaults: dict[str, Any] = Field(default_factory=dict)
    stages: tuple[WorkflowRecipeStage, ...]

    @model_serializer(mode="wrap")
    def serialize_recipe(self, handler: Any) -> Any:
        payload = handler(self)
        if not self.input_defaults:
            payload.pop("input_defaults", None)
        return payload

    @model_validator(mode="after")
    def validate_recipe(self) -> WorkflowRecipe:
        if not _RECIPE_ID_RE.fullmatch(self.recipe_id):
            raise ValueError("recipe_id is invalid")
        if len(set(self.input_names)) != len(self.input_names) or any(
            not name.strip() for name in self.input_names
        ):
            raise ValueError("recipe input names must be unique and non-empty")
        if not set(self.input_defaults) <= set(self.input_names):
            raise ValueError("recipe defaults reference undeclared inputs")
        stage_ids = [stage.stage_id for stage in self.stages]
        if not stage_ids or len(stage_ids) != len(set(stage_ids)):
            raise ValueError("recipe stages must be non-empty and unique")
        known = set(stage_ids)
        by_id = {stage.stage_id: stage for stage in self.stages}
        for stage in self.stages:
            if not set(stage.depends_on) <= known:
                raise ValueError("recipe stage references an unknown predecessor")
            for binding in stage.argument_sources.values():
                if binding.source == "recipe_input" and binding.input_name not in self.input_names:
                    raise ValueError("recipe stage references an undeclared input")
                if (
                    binding.source in {"output_ref", "receipt_field"}
                    and binding.predecessor_stage not in stage.depends_on
                ):
                    raise ValueError("recipe value source must be a declared predecessor")

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(stage_id: str) -> None:
            if stage_id in visiting:
                raise ValueError("recipe stage dependencies contain a cycle")
            if stage_id in visited:
                return
            visiting.add(stage_id)
            for parent in by_id[stage_id].depends_on:
                visit(parent)
            visiting.remove(stage_id)
            visited.add(stage_id)

        for stage_id in stage_ids:
            visit(stage_id)
        return self


@dataclass(frozen=True)
class WorkflowStepInvocation:
    workflow_id: str
    recipe_id: str
    stage: WorkflowRecipeStage
    attempt_id: str
    arguments: Mapping[str, Any]
    project_root: str | None = None
    handoffs: tuple[NextStageHandoff, ...] = ()
    resume_token: str | None = None
    stage_continuation_token: str | None = None


ToolInvoker = Callable[[str, dict[str, Any]], Mapping[str, Any]]
StepAdapterHandler = Callable[
    [WorkflowStepInvocation, ToolInvoker], StageReceipt | Mapping[str, Any]
]


@dataclass(frozen=True)
class WorkflowStepAdapter:
    tool_name: str
    backend: str
    handler: StepAdapterHandler


class WorkflowRecipeRegistry:
    """An immutable finite registry assembled by trusted application code."""

    def __init__(
        self,
        *,
        recipes: Sequence[WorkflowRecipe] = (),
        adapters: Sequence[WorkflowStepAdapter] = (),
    ) -> None:
        self._recipes = {recipe.recipe_id: recipe for recipe in recipes}
        if len(self._recipes) != len(recipes):
            raise ValueError("workflow recipe registration is duplicated")
        self._adapters: dict[tuple[str, str], WorkflowStepAdapter] = {}
        for adapter in adapters:
            if adapter.tool_name not in PROJECT_TOOL_ALLOWLIST:
                raise ValueError("workflow adapter tool is not in the project tool allowlist")
            if not _RECIPE_ID_RE.fullmatch(adapter.backend):
                raise ValueError("workflow adapter backend is invalid")
            key = (adapter.tool_name, adapter.backend)
            if key in self._adapters:
                raise ValueError("workflow adapter registration is duplicated")
            self._adapters[key] = adapter
        for recipe in self._recipes.values():
            for stage in recipe.stages:
                if (stage.tool_name, stage.backend) not in self._adapters:
                    raise ValueError("workflow recipe references an unregistered tool or backend")

    @property
    def recipes(self) -> tuple[WorkflowRecipe, ...]:
        return tuple(self._recipes.values())

    def recipe(self, recipe_id: str, *, mode: str, inputs: Mapping[str, Any] | None = None) -> WorkflowRecipe:
        if mode not in {"preview", "execute"}:
            raise ValueError("workflow_mode_not_registered")
        recipe = self._recipes.get(recipe_id)
        if recipe is None:
            raise ValueError("workflow_recipe_not_registered")
        if inputs is not None:
            from chem_compute_campaign.adsorption_screening_workflow import (
                RECIPE_ID as adsorption_recipe_id,
            )
            from chem_compute_campaign.adsorption_screening_workflow import expand_adsorption_recipe
            from chem_compute_campaign.specialized_vasp_workflow import (
                SPECIALIZED_RECIPE_IDS,
                expand_specialized_recipe,
            )

            if recipe_id in SPECIALIZED_RECIPE_IDS:
                recipe = expand_specialized_recipe(recipe_id, inputs)
            # Keep the exact declaration/hash of pre-existing plans when none
            # of the newly optional inputs was supplied. New plans declaring
            # these inputs retain the full current binding graph.
            if recipe.input_defaults and not (set(recipe.input_defaults) & set(inputs)):
                defaults = set(recipe.input_defaults)
                recipe = recipe.model_copy(update={
                    "input_names": tuple(name for name in recipe.input_names if name not in defaults),
                    "input_defaults": {},
                    "stages": tuple(stage.model_copy(update={
                        "argument_sources": {
                            name: binding for name, binding in stage.argument_sources.items()
                            if not (binding.source == "recipe_input" and binding.input_name in defaults)
                        },
                    }) for stage in recipe.stages),
                })
            elif recipe_id == adsorption_recipe_id:
                recipe = expand_adsorption_recipe(inputs)
        for stage in recipe.stages:
            if (stage.tool_name, stage.backend) not in self._adapters:
                raise ValueError("workflow_tool_or_backend_not_registered")
        return recipe

    def adapter(self, stage: WorkflowRecipeStage, *, mode: str) -> WorkflowStepAdapter:
        if mode != "execute":
            if mode == "preview":
                raise ValueError("workflow_preview_does_not_dispatch_adapters")
            raise ValueError("workflow_mode_not_registered")
        try:
            return self._adapters[(stage.tool_name, stage.backend)]
        except KeyError as exc:
            raise ValueError("workflow_tool_or_backend_not_registered") from exc

    def build_plan(
        self, workflow_id: str, recipe: WorkflowRecipe, *, preview: bool
    ) -> WorkflowPlan:
        stages = tuple(
            StageSpec(
                workflow_id=workflow_id,
                recipe_id=recipe.recipe_id,
                stage_id=stage.stage_id,
                tool_name=stage.tool_name,
                depends_on=stage.depends_on,
                side_effect_level=stage.side_effect_level,
            )
            for stage in recipe.stages
        )
        return WorkflowPlan(
            workflow_id=workflow_id,
            recipe_id=recipe.recipe_id,
            stages=stages,
            preview=preview,
        )


def default_workflow_recipe_registry() -> WorkflowRecipeRegistry:
    """Register the bounded VASP collection and candidate-screening flows."""
    collect = WorkflowRecipeStage(
        stage_id="collect",
        tool_name="chem_compute_project_collect",
        backend=_PROJECT_ADAPTER_BACKEND,
        stage_kind="collect",
        side_effect_level="local_write",
        argument_sources={
            name: RecipeParameterSource(source="recipe_input", input_name=name)
            for name in (
                "task_id",
                "workdir",
                "target",
                "remote_workdir",
                "artifact_names",
                "local_dir",
                "analysis_kind",
            )
        },
    )
    analyze = WorkflowRecipeStage(
        stage_id="analyze",
        tool_name="chem_compute_project_analyze",
        backend=_PROJECT_ADAPTER_BACKEND,
        stage_kind="analyze",
        depends_on=("collect",),
        side_effect_level="read_only",
        argument_sources={
            "task_id": RecipeParameterSource(source="recipe_input", input_name="task_id"),
            "workdir": RecipeParameterSource(source="recipe_input", input_name="workdir"),
            "local_dir": RecipeParameterSource(source="recipe_input", input_name="local_dir"),
            "analysis_kind": RecipeParameterSource(
                source="recipe_input", input_name="analysis_kind"
            ),
            "collected_output": RecipeParameterSource(
                source="output_ref", predecessor_stage="collect", output_index=0
            ),
        },
    )
    recipe = WorkflowRecipe(
        recipe_id=VASP_COLLECT_ANALYZE_RECIPE_ID,
        input_names=(
            "task_id",
            "workdir",
            "target",
            "remote_workdir",
            "artifact_names",
            "local_dir",
            "analysis_kind",
        ),
        stages=(collect, analyze),
    )
    adapters = (
        WorkflowStepAdapter(
            "chem_compute_project_collect", _PROJECT_ADAPTER_BACKEND, _collect_vasp_outputs
        ),
        WorkflowStepAdapter(
            "chem_compute_project_analyze", _PROJECT_ADAPTER_BACKEND, _analyze_vasp_outputs
        ),
        WorkflowStepAdapter(
            "chem_compute_project_structure_screen",
            _STRUCTURE_SCREENING_ADAPTER_BACKEND,
            _screen_vasp_structure_candidates,
        ),
        WorkflowStepAdapter(
            "chem_compute_project_structure_screen",
            _CANDIDATE_HANDOFF_ADAPTER_BACKEND,
            _validate_vasp_candidate_handoff,
        ),
        WorkflowStepAdapter(
            "chem_compute_project_prepare", _PROJECT_ADAPTER_BACKEND, _prepare_vasp_candidate
        ),
        WorkflowStepAdapter(
            "chem_compute_project_submit", _PROJECT_ADAPTER_BACKEND, _submit_vasp_candidate
        ),
        WorkflowStepAdapter(
            "chem_compute_project_status", _PROJECT_ADAPTER_BACKEND, _monitor_vasp_candidate
        ),
        WorkflowStepAdapter(
            "chem_compute_real_run_qualify", _PROJECT_ADAPTER_BACKEND, _qualify_vasp_candidate
        ),
    )
    screening_inputs = (
        "manifest",
        "mode",
        "backend",
        "local_mlip",
        "metric",
        "unit",
        "top_k",
        "tie_break",
        "failure_policy",
        "receipt_ttl_seconds",
    )
    screening_manifest_stage = WorkflowRecipeStage(
        stage_id="validate-manifest",
        tool_name="chem_compute_project_structure_screen",
        backend=_STRUCTURE_SCREENING_ADAPTER_BACKEND,
        stage_kind="operation",
        side_effect_level="none",
        argument_sources={
            "manifest": RecipeParameterSource(source="recipe_input", input_name="manifest")
        },
    )
    screening_stage = WorkflowRecipeStage(
        stage_id="screen-and-prepare-preview",
        tool_name="chem_compute_project_structure_screen",
        backend=_STRUCTURE_SCREENING_ADAPTER_BACKEND,
        stage_kind="operation",
        side_effect_level="process_execution",
        depends_on=("validate-manifest",),
        # The payload is also re-read from the explicit recipe input and its hash
        # is checked against this upstream typed handoff before ASE is invoked.
        argument_sources={
            **{
                name: RecipeParameterSource(source="recipe_input", input_name=name)
                for name in screening_inputs
                if name != "manifest"
            },
            "manifest": RecipeParameterSource(source="recipe_input", input_name="manifest"),
            "manifest_output_ref": RecipeParameterSource(
                source="output_ref", predecessor_stage="validate-manifest", output_index=0
            ),
        },
    )
    screening_recipe = WorkflowRecipe(
        recipe_id=VASP_STRUCTURE_SCREENING_RECIPE_ID,
        input_names=screening_inputs,
        input_defaults={"local_mlip": None},
        stages=(screening_manifest_stage, screening_stage),
    )
    adsorbate_screening_inputs = (
        "adsorbate_request",
        "mode",
        "backend",
        "local_mlip",
        "metric",
        "unit",
        "top_k",
        "tie_break",
        "failure_policy",
        "receipt_ttl_seconds",
    )
    adsorbate_screening_recipe = WorkflowRecipe(
        recipe_id=VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
        input_names=adsorbate_screening_inputs,
        input_defaults={"local_mlip": None},
        stages=(
            WorkflowRecipeStage(
                stage_id="generate-screen-and-prepare-preview",
                tool_name="chem_compute_project_structure_screen",
                backend=_STRUCTURE_SCREENING_ADAPTER_BACKEND,
                stage_kind="operation",
                side_effect_level="process_execution",
                argument_sources={
                    name: RecipeParameterSource(source="recipe_input", input_name=name)
                    for name in adsorbate_screening_inputs
                },
            ),
        ),
    )
    lifecycle_inputs = (
        "candidate_prepare_preview",
        "selected_candidate_id",
        "task_id",
        "task_family",
        "workdir",
        "backend",
        "target",
        "remote_root",
        "remote_workdir",
        "local_bundle_dir",
        "local_dir",
        "potential_family",
        "potential_mapping",
        "kpoints_strategy",
        "kpoints",
        "incar_overrides",
        "resources",
        "timeout_seconds",
        "project_lease_path",
        "lease_id",
        "submit_authorized",
        "artifact_names",
        "analysis_kind",
        "qualification_arguments",
        "jobsub",
        "expected_input_identity",
        "remote_input_sources",
        "adsorption_scientific_policy",
        "adsorption_scientific_review",
    )
    candidate_input_sources = {
        "candidate_prepare_preview": RecipeParameterSource(
            source="recipe_input", input_name="candidate_prepare_preview"
        ),
        "selected_candidate_id": RecipeParameterSource(
            source="recipe_input", input_name="selected_candidate_id"
        ),
    }
    lifecycle_shared = {
        name: RecipeParameterSource(source="recipe_input", input_name=name)
        for name in lifecycle_inputs
        if name not in {"candidate_prepare_preview", "selected_candidate_id"}
    }
    lifecycle_recipe = WorkflowRecipe(
        recipe_id=VASP_CANDIDATE_LIFECYCLE_RECIPE_ID,
        input_names=lifecycle_inputs,
        input_defaults={
            name: None for name in (
                "jobsub", "expected_input_identity", "remote_input_sources",
                "adsorption_scientific_policy", "adsorption_scientific_review",
            )
        },
        stages=(
            WorkflowRecipeStage(
                stage_id="validate-selection",
                tool_name="chem_compute_project_structure_screen",
                backend=_CANDIDATE_HANDOFF_ADAPTER_BACKEND,
                stage_kind="operation",
                side_effect_level="none",
                argument_sources=candidate_input_sources,
            ),
            WorkflowRecipeStage(
                stage_id="prepare",
                tool_name="chem_compute_project_prepare",
                backend=_PROJECT_ADAPTER_BACKEND,
                stage_kind="prepare",
                depends_on=("validate-selection",),
                side_effect_level="remote_write",
                argument_sources={
                    **lifecycle_shared,
                    **candidate_input_sources,
                    "candidate_handoff": RecipeParameterSource(
                        source="output_ref", predecessor_stage="validate-selection", output_index=0
                    ),
                },
            ),
            WorkflowRecipeStage(
                stage_id="submit",
                tool_name="chem_compute_project_submit",
                backend=_PROJECT_ADAPTER_BACKEND,
                stage_kind="submit",
                depends_on=("prepare",),
                side_effect_level="remote_write",
                argument_sources={
                    **lifecycle_shared,
                    "prepared_input": RecipeParameterSource(
                        source="output_ref", predecessor_stage="prepare", output_index=0
                    ),
                    "expected_input_identity": RecipeParameterSource(
                        source="receipt_field",
                        predecessor_stage="prepare",
                        receipt_field="input_identity",
                    ),
                },
            ),
            WorkflowRecipeStage(
                stage_id="monitor",
                tool_name="chem_compute_project_status",
                backend=_PROJECT_ADAPTER_BACKEND,
                stage_kind="monitor",
                depends_on=("submit",),
                side_effect_level="read_only",
                argument_sources={
                    **lifecycle_shared,
                    "scheduler_job": RecipeParameterSource(
                        source="output_ref", predecessor_stage="submit", output_index=0
                    ),
                },
            ),
            WorkflowRecipeStage(
                stage_id="collect",
                tool_name="chem_compute_project_collect",
                backend=_PROJECT_ADAPTER_BACKEND,
                stage_kind="collect",
                depends_on=("monitor",),
                side_effect_level="local_write",
                argument_sources={
                    **lifecycle_shared,
                    "scheduler_observation": RecipeParameterSource(
                        source="output_ref", predecessor_stage="monitor", output_index=0
                    ),
                },
            ),
            WorkflowRecipeStage(
                stage_id="parse",
                tool_name="chem_compute_project_analyze",
                backend=_PROJECT_ADAPTER_BACKEND,
                stage_kind="analyze",
                depends_on=("collect",),
                side_effect_level="read_only",
                argument_sources={
                    **lifecycle_shared,
                    "collected_output": RecipeParameterSource(
                        source="output_ref", predecessor_stage="collect", output_index=0
                    ),
                },
            ),
            WorkflowRecipeStage(
                stage_id="qualify",
                tool_name="chem_compute_real_run_qualify",
                backend=_PROJECT_ADAPTER_BACKEND,
                stage_kind="qualify",
                depends_on=("parse",),
                side_effect_level="read_only",
                argument_sources={
                    **lifecycle_shared,
                    "parsed_output": RecipeParameterSource(
                        source="output_ref", predecessor_stage="parse", output_index=0
                    ),
                },
            ),
        ),
    )
    from chem_compute_campaign.neb_workflow import registered_neb_workflow

    neb_recipe, neb_adapters = registered_neb_workflow()
    from chem_compute_campaign.molecular_workflow import registered_molecular_workflows

    molecular_recipes, molecular_adapters = registered_molecular_workflows()
    from chem_compute_campaign.ml_compute_workflow import registered_ml_compute_workflow

    ml_recipe, ml_adapters = registered_ml_compute_workflow()
    from chem_compute_campaign.specialized_vasp_workflow import registered_specialized_workflows

    specialized_recipes, specialized_adapters = registered_specialized_workflows()
    from chem_compute_campaign.adsorption_screening_workflow import registered_adsorption_workflow

    adsorption_recipe, adsorption_adapters = registered_adsorption_workflow()
    return WorkflowRecipeRegistry(
        recipes=(recipe, screening_recipe, adsorbate_screening_recipe, lifecycle_recipe, neb_recipe,
                 *molecular_recipes, ml_recipe, *specialized_recipes, adsorption_recipe),
        adapters=(*adapters, *neb_adapters, *molecular_adapters, *ml_adapters, *specialized_adapters, *adsorption_adapters),
    )


def _screen_vasp_structure_candidates(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    arguments = dict(invocation.arguments)
    if invocation.recipe_id == VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID:
        try:
            if "manifest" in arguments:
                raise ValueError("workflow_generated_screen_does_not_accept_manifest")
        except (KeyError, TypeError, ValueError) as exc:
            return StageReceipt(
                **_base_receipt_values(
                    invocation,
                    state="blocked",
                    blockers=(str(exc) or "workflow_adsorbate_request_invalid",),
                    backend="local.ase_emt",
                )
            )
    if invocation.stage.stage_id == "validate-manifest":
        try:
            manifest = CandidateStructureManifest.model_validate(arguments["manifest"])
        except (KeyError, TypeError, ValueError) as exc:
            return StageReceipt(
                **_base_receipt_values(
                    invocation,
                    state="blocked",
                    blockers=(str(exc) or "workflow_candidate_manifest_invalid",),
                    backend="local.ase_emt",
                )
            )
        output = OutputRef(
            workflow_id=invocation.workflow_id,
            recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id,
            attempt_id=invocation.attempt_id,
            ref_id=f"candidate-manifest:{manifest.manifest_id}",
            sha256=manifest.content_sha256,
            media_type="application/vnd.chem-compute.candidate-structure-manifest+json",
        )
        return StageReceipt(
            **_base_receipt_values(
                invocation, state="completed", backend="local.ase_emt"
            ),
            output_refs=(output,),
            output_collected=True,
            integrity_passed=True,
        )
    if arguments.get("mode") != "execute_local":
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=("workflow_structure_screening_requires_execute_local",),
                backend="local.ase_emt",
            )
        )
    try:
        if invocation.recipe_id == VASP_STRUCTURE_SCREENING_RECIPE_ID:
            manifest = CandidateStructureManifest.model_validate(arguments["manifest"])
            manifest_ref = OutputRef.model_validate(arguments.pop("manifest_output_ref"))
            expected_refs = _input_refs(invocation)
            if (
                len(expected_refs) != 1
                or manifest_ref != expected_refs[0]
                or manifest_ref.workflow_id != invocation.workflow_id
                or manifest_ref.recipe_id != invocation.recipe_id
                or manifest_ref.stage_id != "validate-manifest"
                or manifest_ref.sha256 != manifest.content_sha256
            ):
                raise ValueError("workflow_candidate_manifest_handoff_mismatch")
        elif invocation.recipe_id == VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID:
            if _input_refs(invocation) or not isinstance(arguments.get("adsorbate_request"), Mapping):
                raise ValueError("workflow_generated_candidate_request_invalid")
        else:
            raise ValueError("workflow_structure_screening_recipe_not_registered")
    except (KeyError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=(str(exc) or "workflow_candidate_manifest_handoff_mismatch",),
                backend="local.ase_emt",
            )
        )
    try:
        result = invoke_tool(invocation.stage.tool_name, arguments)
    except (OSError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="failed",
                blockers=(str(exc) or "workflow_structure_screening_failed",),
                backend="local.ase_emt",
            ),
            execution_requested=True,
            execution_performed=True,
        )
    if result.get("status") != "ok" or result.get("local_backend_executed") is not True:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked" if result.get("status") == "blocked" else "failed",
                blockers=_result_blockers(result, "workflow_structure_screening_failed"),
                backend="local.ase_emt",
            ),
            execution_requested=True,
            execution_performed=bool(result.get("local_backend_executed")),
        )
    digest = result.get("output_sha256")
    manifest_digest = result.get("manifest_sha256")
    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or not isinstance(manifest_digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", manifest_digest)
        or not isinstance(result.get("manifest_id"), str)
    ):
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=("workflow_structure_screening_hash_missing",),
                backend="local.ase_emt",
            )
        )
    if invocation.recipe_id == VASP_STRUCTURE_SCREENING_RECIPE_ID and (
        result.get("manifest_id") != manifest.manifest_id
        or manifest_digest != manifest.content_sha256
    ):
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=("workflow_structure_screening_manifest_mismatch",),
                backend="local.ase_emt",
            ),
            execution_requested=True,
            execution_performed=True,
        )
    if invocation.recipe_id == VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID:
        candidate_generation = result.get("candidate_generation")
        if (
            not isinstance(candidate_generation, Mapping)
            or candidate_generation.get("status") != "ok"
            or candidate_generation.get("manifest_id") != result.get("manifest_id")
            or candidate_generation.get("manifest_sha256") != manifest_digest
        ):
            return StageReceipt(
                **_base_receipt_values(
                    invocation,
                    state="blocked",
                    blockers=("workflow_generated_candidate_manifest_unverified",),
                    backend="local.ase_emt",
                ),
                execution_requested=True,
                execution_performed=True,
            )
    output = OutputRef(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id,
        attempt_id=invocation.attempt_id,
        ref_id=f"vasp-prepare-preview:{result['manifest_id']}",
        sha256=digest,
        media_type="application/vnd.chem-compute.vasp-candidate-preview+json",
    )
    values = _base_receipt_values(
        invocation, state="completed", backend="local.ase_emt"
    )
    values["source_mode"] = "local.ase"
    values["backend"] = "ase_emt"
    values["legacy_input_hash"] = manifest_digest
    return StageReceipt(
        **values,
        output_refs=(output,),
        execution_requested=True,
        execution_performed=True,
        process_started=True,
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
    )


def validate_recipe_inputs(recipe: WorkflowRecipe, values: Mapping[str, Any]) -> dict[str, Any]:
    normalized = {**recipe.input_defaults, **values}
    if set(normalized) != set(recipe.input_names):
        raise ValueError("workflow_recipe_inputs_invalid")
    _validate_recipe_json_value(normalized, path="recipe_inputs")
    return normalized


def _input_refs(invocation: WorkflowStepInvocation) -> tuple[OutputRef, ...]:
    return tuple(ref for handoff in invocation.handoffs for ref in handoff.input_refs)


def _predecessor_refs(invocation: WorkflowStepInvocation) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(ref for handoff in invocation.handoffs for ref in handoff.predecessor_refs)
    )


def _receipt_state(result: Mapping[str, Any]) -> Literal["completed", "failed", "blocked"]:
    status = result.get("status")
    if isinstance(status, str) and status.strip().lower() in {
        "ok",
        "pass",
        "passed",
        "success",
        "completed",
        "collected",
    }:
        return "completed"
    if isinstance(status, str) and status.strip().lower() in {"failed", "error"}:
        return "failed"
    return "blocked"


def _result_blockers(result: Mapping[str, Any], fallback: str) -> tuple[str, ...]:
    raw = result.get("blockers")
    if isinstance(raw, (list, tuple)):
        blockers = tuple(item.strip() for item in raw if isinstance(item, str) and item.strip())
        if blockers:
            return tuple(dict.fromkeys(blockers))
    return (fallback,)


def _base_receipt_values(
    invocation: WorkflowStepInvocation,
    *,
    state: str,
    blockers: tuple[str, ...] = (),
    backend: str | None,
) -> dict[str, Any]:
    inputs = _input_refs(invocation)
    return {
        "workflow_id": invocation.workflow_id,
        "recipe_id": invocation.recipe_id,
        "stage_id": invocation.stage.stage_id,
        "attempt_id": invocation.attempt_id,
        "input_refs": inputs,
        "input_hash": output_refs_sha256(inputs) if inputs else None,
        "predecessor_refs": _predecessor_refs(invocation),
        "state": state,
        "side_effect_level": invocation.stage.side_effect_level,
        "source_mode": "mcp.handler",
        "backend": backend,
        "blockers": blockers,
    }


def _validate_vasp_inputs(
    arguments: Mapping[str, Any], *, require_remote_context: bool = True
) -> tuple[str, ...]:
    task_id = arguments.get("task_id")
    target = arguments.get("target")
    remote_workdir = arguments.get("remote_workdir")
    workdir = arguments.get("workdir")
    local_dir = arguments.get("local_dir")
    artifact_names = arguments.get("artifact_names")
    required_values: tuple[Any, ...] = (task_id, workdir, local_dir)
    if require_remote_context:
        required_values += (target, remote_workdir)
    if any(not isinstance(item, str) or not item.strip() for item in required_values):
        raise ValueError("workflow_vasp_collection_inputs_invalid")
    if not isinstance(local_dir, str) or not Path(local_dir).is_absolute():
        raise ValueError("workflow_vasp_collection_dir_must_be_absolute")
    if not isinstance(artifact_names, list) or not artifact_names:
        raise ValueError("workflow_vasp_artifact_names_required")
    if arguments.get("analysis_kind") not in _VASP_ANALYSIS_KINDS:
        raise ValueError("workflow_vasp_analysis_kind_invalid")
    names = tuple(artifact_names)
    if any(
        not isinstance(name, str)
        or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name)
        or name in {".", ".."}
        for name in names
    ) or len(set(names)) != len(names):
        raise ValueError("workflow_vasp_artifact_names_invalid")
    return names


def _collect_vasp_outputs(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        # The candidate lifecycle collect stage is intentionally downstream of
        # monitor and must consume its typed scheduler observation.  The legacy
        # collect-analyze recipe predates that handoff and starts at collect, so
        # requiring an observation there would make its established recovery
        # entry point unusable.
        if invocation.recipe_id in {VASP_CANDIDATE_LIFECYCLE_RECIPE_ID, "vasp.adsorption-screening-lifecycle.v1"}:
            observation_ref = _verified_handoff_ref(
                invocation, prefix="scheduler-observation:"
            )
            supplied_observation = OutputRef.model_validate(
                invocation.arguments["scheduler_observation"]
            )
            if supplied_observation != observation_ref:
                raise ValueError("workflow_vasp_scheduler_observation_handoff_mismatch")
        names = _validate_vasp_inputs(invocation.arguments)
    except (TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation, state="blocked", blockers=(str(exc),), backend="remote"
            )
        )
    tool_arguments = {
        key: invocation.arguments[key]
        for key in (
            "task_id",
            "workdir",
            "target",
            "remote_workdir",
            "artifact_names",
            "local_dir",
            "timeout_seconds",
            "project_lease_path",
            "lease_id",
        )
        if invocation.arguments.get(key) is not None
    }
    if invocation.project_root:
        tool_arguments["project_root"] = invocation.project_root
    tool_arguments.update(engine="vasp", backend="remote", execute=True, dry_run=False)
    result = invoke_tool(invocation.stage.tool_name, tool_arguments)
    state = _receipt_state(result)
    collection = result.get("vasp_collection")
    if not isinstance(collection, Mapping):
        collection = {}
    artifacts = collection.get("artifacts")
    refs: list[OutputRef] = []
    files_present = False
    blockers: tuple[str, ...] = ()
    if state == "completed":
        if collection.get("collection_status") != "completed" or not isinstance(artifacts, list):
            state = "blocked"
            blockers = ("workflow_vasp_collection_unverified",)
        else:
            by_name: dict[str, Mapping[str, Any]] = {}
            for item in artifacts:
                if not isinstance(item, Mapping):
                    state = "blocked"
                    blockers = ("workflow_vasp_collection_artifact_invalid",)
                    break
                name = item.get("name")
                path_value = item.get("local_path")
                digest = item.get("local_sha256")
                if (
                    not isinstance(name, str)
                    or name not in names
                    or name in by_name
                    or not isinstance(path_value, str)
                    or not isinstance(digest, str)
                    or not re.fullmatch(r"[a-fA-F0-9]{64}", digest)
                ):
                    state = "blocked"
                    blockers = ("workflow_vasp_collection_artifact_invalid",)
                    break
                artifact_path = Path(path_value)
                collection_dir = Path(str(invocation.arguments["local_dir"])).resolve()
                try:
                    resolved_path = artifact_path.resolve(strict=True)
                    if (
                        artifact_path.is_symlink()
                        or not resolved_path.is_file()
                        or resolved_path.parent != collection_dir
                        or resolved_path.name != name
                    ):
                        state = "blocked"
                        blockers = ("workflow_vasp_collection_path_invalid",)
                        break
                    files_present = True
                    with resolved_path.open("rb") as handle:
                        actual_digest = hashlib.file_digest(handle, "sha256").hexdigest()
                except (OSError, RuntimeError):
                    state = "blocked"
                    blockers = ("workflow_vasp_collection_path_invalid",)
                    break
                if actual_digest != digest.lower():
                    state = "blocked"
                    blockers = ("workflow_vasp_collection_hash_mismatch",)
                    break
                by_name[name] = item
            if state == "completed" and set(by_name) != set(names):
                state = "blocked"
                blockers = ("workflow_vasp_collection_artifact_set_mismatch",)
            if state == "completed":
                refs = [
                    OutputRef(
                        workflow_id=invocation.workflow_id,
                        recipe_id=invocation.recipe_id,
                        stage_id=invocation.stage.stage_id,
                        attempt_id=invocation.attempt_id,
                        ref_id=f"artifact:{name}",
                        sha256=str(by_name[name]["local_sha256"]),
                    )
                    for name in names
                ]
    elif state in {"blocked", "failed"}:
        blockers = _result_blockers(result, "workflow_vasp_collection_failed")

    return StageReceipt(
        **_base_receipt_values(
            invocation, state=state, blockers=blockers, backend="remote"
        ),
        output_refs=tuple(refs),
        execution_requested=True,
        execution_performed=bool(
            result.get("execution_performed")
            or result.get("side_effects_executed")
            or result.get("collect_executed")
            or files_present
        ),
        files_written=files_present,
        output_collected=files_present,
    )


def _qualify_vasp_candidate(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        parsed_ref = _verified_handoff_ref(invocation, prefix="parsed-vasp-output:")
        supplied = OutputRef.model_validate(invocation.arguments["parsed_output"])
        if supplied != parsed_ref:
            raise ValueError("workflow_vasp_parse_handoff_mismatch")
        local_dir = invocation.arguments.get("local_dir")
        if not isinstance(local_dir, str) or not Path(local_dir).is_absolute():
            raise ValueError("workflow_vasp_qualification_workdir_invalid")
        task_family = invocation.arguments.get("task_family")
        if not isinstance(task_family, str) or not task_family.strip():
            raise ValueError("workflow_vasp_qualification_task_family_required")
        gate_arguments = invocation.arguments.get("qualification_arguments") or {}
        if not isinstance(gate_arguments, Mapping):
            raise ValueError("workflow_vasp_qualification_arguments_invalid")
        tool_arguments = {
            "engine": "vasp",
            "task_family": task_family,
            "workdir": local_dir,
            "gate_arguments": dict(gate_arguments),
            "execute": True,
        }
    except (KeyError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=(str(exc) or "workflow_vasp_qualification_inputs_invalid",),
                backend="local",
            )
        )
    result = invoke_tool(invocation.stage.tool_name, tool_arguments)
    status = str(result.get("status") or "BLOCK").upper()
    blockers = tuple(
        str(item)
        for item in result.get("qualification_blockers", result.get("blockers", []))
        if isinstance(item, str) and item.strip()
    )
    completed = status in {"OK", "PASS", "PASSED"} and result.get("target_call_status", "ok") == "ok"
    return StageReceipt(
        **_base_receipt_values(
            invocation,
            state="completed" if completed else "blocked",
            blockers=() if completed else (blockers or ("workflow_vasp_qualification_blocked",)),
            backend="local",
        ),
        legacy_input_hash=parsed_ref.sha256,
        integrity_passed=bool(result.get("integrity_passed")),
        scientific_qualification_passed=False,
        qualification_ceiling="engineering_validation",
    )


def _analyze_vasp_outputs(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        names = _validate_vasp_inputs(
            {
                **invocation.arguments,
                "artifact_names": [
                    ref.ref_id.removeprefix("artifact:") for ref in _input_refs(invocation)
                ],
            },
            require_remote_context=False,
        )
        analysis_kind = invocation.arguments["analysis_kind"]
        selected = invocation.arguments.get("collected_output")
        refs = _input_refs(invocation)
        if not refs or not isinstance(selected, Mapping):
            raise ValueError("workflow_vasp_handoff_missing")
        selected_ref = OutputRef.model_validate(selected)
        if selected_ref not in refs or selected_ref != refs[0]:
            raise ValueError("workflow_vasp_handoff_identity_mismatch")
    except (TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation, state="blocked", blockers=(str(exc),), backend="local"
            )
        )

    collection_dir = Path(str(invocation.arguments["local_dir"])).resolve()
    tool_arguments = {
        **({"project_root": invocation.project_root} if invocation.project_root else {}),
        "task_id": invocation.arguments["task_id"],
        "workdir": invocation.arguments["workdir"],
        "engine": "vasp",
        "backend": "local",
        "vasp_output_dir": str(collection_dir),
        "artifact_names": list(names),
        "analysis_kind": analysis_kind,
        "execute": True,
    }
    requires_collected_origin = (
        invocation.recipe_id in {VASP_CANDIDATE_LIFECYCLE_RECIPE_ID, "vasp.adsorption-screening-lifecycle.v1"}
        or invocation.arguments.get("backend") == "remote"
    )
    if requires_collected_origin:
        # The project facade loads its event-owned collection when the remote
        # context and retained local directory match. An explicit local import
        # would discard that provenance even when the bytes still match.
        tool_arguments.pop("vasp_output_dir")
        remote_arguments = _project_lifecycle_arguments(
            invocation.arguments, project_root=invocation.project_root
        )
        remote_arguments.pop("remote_root", None)
        tool_arguments.update(
            remote_arguments,
            backend="remote",
            local_dir=str(collection_dir),
        )
    result = invoke_tool(invocation.stage.tool_name, tool_arguments)
    state = _receipt_state(result)
    identity = result.get("output_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    # The generic VASP parser returns identities for parsed output artifacts;
    # staged input files are already bound by the collect receipt. Accept an
    # optional superset for fixtures that echo input identities, while requiring
    # every requested output artifact to be present and hash matched.
    input_names = {"POSCAR", "INCAR", "KPOINTS", "POTCAR", "candidate-source.json"}
    expected_output_names = set(names) - input_names
    refs_by_name = {ref.ref_id.removeprefix("artifact:"): ref for ref in refs}
    output_matches = expected_output_names <= set(identity) and all(
        isinstance(identity.get(name), Mapping)
        and identity[name].get("sha256") == refs_by_name[name].sha256
        for name in expected_output_names
    )
    analysis_result = result.get("analysis_result")
    collected_origin = not requires_collected_origin or result.get("output_origin") == "collected"
    parsed = isinstance(analysis_result, Mapping) and output_matches and collected_origin
    blockers: tuple[str, ...] = ()
    if state == "completed" and not collected_origin:
        state = "blocked"
        blockers = ("workflow_vasp_analysis_collection_origin_unverified",)
    elif state == "completed" and not parsed:
        state = "blocked"
        blockers = ("workflow_vasp_analysis_output_identity_mismatch",)
    elif state in {"blocked", "failed"}:
        blockers = _result_blockers(result, "workflow_vasp_analysis_failed")
    output_refs: tuple[OutputRef, ...] = ()
    if parsed:
        digest = _payload_sha256(
            {
                "analysis_result": analysis_result,
                "output_identity": dict(identity),
                "input_refs": [ref.model_dump(mode="json") for ref in refs],
            }
        )
        output_refs = (
            OutputRef(
                workflow_id=invocation.workflow_id,
                recipe_id=invocation.recipe_id,
                stage_id=invocation.stage.stage_id,
                attempt_id=invocation.attempt_id,
                ref_id="parsed-vasp-output:" + digest[:24],
                sha256=digest,
                media_type="application/vnd.chem-compute.vasp-parsed-output+json",
            ),
        )
    return StageReceipt(
        **_base_receipt_values(
            invocation, state=state, blockers=blockers, backend="local"
        ),
        output_refs=output_refs,
        output_collected=parsed,
        output_parsed=parsed,
        integrity_passed=parsed,
    )


def _payload_sha256(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _checked_vasp_candidate_preview(arguments: Mapping[str, Any], *, saved_checkpoint: bool = False) -> Any:
    preview = VaspCandidatePreparePreview.model_validate(arguments["candidate_prepare_preview"])
    rebuilt = build_vasp_candidate_prepare_preview(
        manifest=preview.source_manifest,
        receipt=preview.screening_receipt,
        output_ref=preview.screening_output_ref,
        **({"now": preview.screening_receipt.created_at} if saved_checkpoint else {}),
    )
    if rebuilt.model_dump(mode="json") != preview.model_dump(mode="json"):
        raise ValueError("workflow_vasp_candidate_preview_content_mismatch")
    candidate_id = arguments.get("selected_candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        raise ValueError("workflow_vasp_selected_candidate_required")
    candidate = next(
        (item for item in preview.selected_candidates if item.candidate_id == candidate_id), None
    )
    if candidate is None:
        raise ValueError("workflow_vasp_candidate_not_selected")
    return preview, candidate


def _candidate_preview_ref(
    invocation: WorkflowStepInvocation,
    preview: Any,
    candidate: Any,
    *,
    stage_id: str | None = None,
    attempt_id: str | None = None,
) -> OutputRef:
    digest = _payload_sha256(
        {
            "candidate_prepare_preview_sha256": preview.output_sha256,
            "candidate_id": candidate.candidate_id,
            "structure_sha256": candidate.structure_sha256,
        }
    )
    return OutputRef(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=stage_id or invocation.stage.stage_id,
        attempt_id=attempt_id or invocation.attempt_id,
        ref_id=f"vasp-candidate-preview:{candidate.candidate_id}",
        sha256=digest,
        media_type="application/vnd.chem-compute.vasp-candidate-preview+json",
    )


def _validate_vasp_candidate_handoff(
    invocation: WorkflowStepInvocation, _invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        preview, candidate = _checked_vasp_candidate_preview(
            invocation.arguments, saved_checkpoint=invocation.recipe_id == "vasp.adsorption-screening-lifecycle.v1"
        )
    except (KeyError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=(str(exc) or "workflow_vasp_candidate_preview_invalid",),
                backend="local",
            )
        )
    output = _candidate_preview_ref(invocation, preview, candidate)
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed", backend="local"),
        output_refs=(output,),
        output_collected=True,
        integrity_passed=True,
        qualification_ceiling="engineering_validation",
    )


def _candidate_source_payload(preview: Any, candidate: Any) -> dict[str, Any]:
    poscar_text = candidate.poscar_preview.replace("\r\n", "\n").replace("\r", "\n")
    if not poscar_text.endswith("\n"):
        poscar_text += "\n"
    return {
        "schema_version": "chem.compute.vasp.candidate-source.v1",
        "candidate_id": candidate.candidate_id,
        "candidate_rank": candidate.candidate_rank,
        "engineering_score": candidate.engineering_score,
        "score_unit": candidate.score_unit,
        "structure_sha256": candidate.structure_sha256,
        "manifest_sha256": preview.manifest_sha256,
        "screening_receipt_sha256": preview.screening_receipt_sha256,
        "screening_output_ref": preview.screening_output_ref.model_dump(mode="json"),
        "candidate_preview_sha256": preview.output_sha256,
        "poscar_sha256": hashlib.sha256(poscar_text.encode("utf-8")).hexdigest(),
    }


def _verified_handoff_ref(invocation: WorkflowStepInvocation, *, prefix: str) -> OutputRef:
    refs = _input_refs(invocation)
    if len(refs) != 1 or not refs[0].ref_id.startswith(prefix):
        raise ValueError("workflow_vasp_predecessor_handoff_invalid")
    return refs[0]


def _prepare_vasp_candidate(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        preview, candidate = _checked_vasp_candidate_preview(
            invocation.arguments, saved_checkpoint=invocation.recipe_id == "vasp.adsorption-screening-lifecycle.v1"
        )
        handoff_ref = _verified_handoff_ref(invocation, prefix="vasp-candidate-preview:")
        expected_ref = _candidate_preview_ref(
            invocation,
            preview,
            candidate,
            stage_id="validate-selection",
            attempt_id=handoff_ref.attempt_id,
        )
        supplied_ref = OutputRef.model_validate(invocation.arguments["candidate_handoff"])
        if supplied_ref != expected_ref or handoff_ref != expected_ref:
            raise ValueError("workflow_vasp_candidate_handoff_mismatch")
        for name in (
            "task_id",
            "task_family",
            "workdir",
            "target",
            "remote_workdir",
            "remote_root",
        ):
            if not isinstance(invocation.arguments.get(name), str) or not invocation.arguments[name].strip():
                raise ValueError("workflow_vasp_prepare_inputs_invalid")
        project_root = invocation.project_root
        if not isinstance(project_root, str) or not Path(project_root).is_absolute():
            raise ValueError("workflow_vasp_project_root_must_be_absolute")
        backend = invocation.arguments.get("backend")
        if backend not in {"remote", "cluster", "yzw-cluster"}:
            raise ValueError("workflow_vasp_prepare_requires_remote_backend")
        local_bundle_dir = invocation.arguments.get("local_bundle_dir")
        if not isinstance(local_bundle_dir, str) or not Path(local_bundle_dir).is_absolute():
            raise ValueError("workflow_vasp_local_bundle_dir_must_be_absolute")
        input_bundle_arguments = {
            key: invocation.arguments[key]
            for key in (
                "potential_family",
                "potential_mapping",
                "kpoints_strategy",
                "kpoints",
                "incar_overrides",
            )
            if invocation.arguments.get(key) is not None
        }
        input_bundle_arguments["poscar_content"] = candidate.poscar_preview
        tool_arguments = {
            "task_id": invocation.arguments["task_id"],
            "project_root": project_root,
            "engine": "vasp",
            "task_family": invocation.arguments["task_family"],
            "workdir": invocation.arguments["workdir"],
            "backend": backend,
            "target": invocation.arguments["target"],
            "remote_root": invocation.arguments["remote_root"],
            "remote_workdir": invocation.arguments["remote_workdir"],
            "local_bundle_dir": local_bundle_dir,
            "input_bundle_arguments": input_bundle_arguments,
            "candidate_source": _candidate_source_payload(preview, candidate),
            "execute": True,
        }
        for name in (
            "resources", "timeout_seconds", "project_lease_path", "lease_id",
            "jobsub", "expected_input_identity", "remote_input_sources",
            "adsorption_scientific_policy", "adsorption_scientific_review",
            "adsorbate_indices", "slab_indices", "fixed_layer_indices", "adsorbate_bond_pairs",
            "require_selective_dynamics", "selective_dynamics_policy", "min_adsorbate_height",
            "min_adsorbate_slab_distance", "min_lateral_image_distance", "min_vacuum_thickness",
            "xy_centering_policy", "xy_centering_reference", "xy_centering_anchor_indices",
        ):
            if invocation.arguments.get(name) is not None:
                tool_arguments[name] = invocation.arguments[name]
    except (KeyError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=(str(exc) or "workflow_vasp_prepare_inputs_invalid",),
                backend="remote",
            )
        )
    try:
        result = invoke_tool(invocation.stage.tool_name, tool_arguments)
    except (OSError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="failed",
                blockers=(str(exc) or "workflow_vasp_prepare_failed",),
                backend="remote",
            ),
            execution_requested=True,
            execution_performed=True,
        )
    stages = result.get("prepare_stages")
    stages = stages if isinstance(stages, Mapping) else {}
    identity = stages.get("input_identity")
    identity = identity if isinstance(identity, Mapping) else result.get("input_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    candidate_digest = _candidate_source_payload(preview, candidate)
    expected_sidecar_digest = _payload_sha256(candidate_digest)
    sidecar = identity.get("candidate-source.json")
    poscar_identity = identity.get("POSCAR")
    safe_identity = _safe_vasp_prepared_identity(identity)
    readback = stages.get("readback_verified") is True and (
        isinstance(sidecar, Mapping) and sidecar.get("sha256") == expected_sidecar_digest
    ) and (
        isinstance(poscar_identity, Mapping)
        and poscar_identity.get("sha256") == candidate_digest["poscar_sha256"]
    )
    if not readback:
        blockers = _result_blockers(result, "workflow_vasp_prepare_readback_unverified")
        if not blockers:
            blockers = ("workflow_vasp_prepare_readback_unverified",)
        return StageReceipt(
            **_base_receipt_values(
                invocation, state="blocked", blockers=blockers, backend="remote"
            ),
            execution_requested=True,
            execution_performed=bool(result.get("execution_performed")),
            files_written=bool(result.get("files_written")),
        )
    # The facade may complete the remote write and verify its input readback,
    # then report that its preflight still blocks promotion (for example when
    # the daily submit checks reject the task).  Keep that status on the
    # prepare receipt so the orchestrator cannot advance to submit and so the
    # returned facts about the performed write remain auditable.
    result_state = _receipt_state(result)
    # The project facade uses ``planned`` for an executed prepare that has
    # completed its write/readback and leaves the submit action as the next
    # operation. Treat that shape as a completed prepare only when execution
    # actually occurred, the request was explicit, the facade allowed it, the
    # readback was verified, and there are no blockers. A preview or blocked
    # prepare must never unlock the submit stage.
    if (
        result_state == "blocked"
        and str(result.get("status") or "").strip().lower() == "planned"
        and result.get("execute_requested") is True
        and result.get("execution_allowed") is True
        and result.get("execution_performed") is True
        and result.get("files_written") is True
        and result.get("blockers") == []
    ):
        result_state = "completed"
    if result_state != "completed":
        blockers = _result_blockers(result, "workflow_vasp_prepare_blocked")
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state=result_state,
                blockers=blockers,
                backend="remote",
            ),
            execution_requested=True,
            execution_performed=bool(result.get("execution_performed")),
            files_written=bool(result.get("files_written")),
        )
    digest = _payload_sha256(
        {
            "input_identity": dict(identity),
            "candidate_source_sha256": expected_sidecar_digest,
            "candidate_handoff": expected_ref.model_dump(mode="json"),
        }
    )
    output = OutputRef(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id,
        attempt_id=invocation.attempt_id,
        ref_id="vasp-prepared-input:" + candidate.candidate_id,
        sha256=digest,
        media_type="application/vnd.chem-compute.vasp-prepared-input+json",
    )
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed", backend="remote"),
        output_refs=(output,),
        input_identity=safe_identity,
        legacy_input_hash=(
            result["input_hash"]
            if isinstance(result.get("input_hash"), str)
            and re.fullmatch(r"[a-f0-9]{64}", result["input_hash"])
            else None
        ),
        execution_requested=True,
        execution_performed=bool(result.get("execution_performed")),
        files_written=bool(result.get("files_written")),
        output_collected=True,
        integrity_passed=True,
        qualification_ceiling="engineering_validation",
    )


def _project_lifecycle_arguments(
    arguments: Mapping[str, Any], *, project_root: str | None
) -> dict[str, Any]:
    keys = (
        "task_id",
        "task_family",
        "workdir",
        "backend",
        "target",
        "remote_root",
        "remote_workdir",
        "resources",
        "timeout_seconds",
        "project_lease_path",
        "lease_id",
        "jobsub",
        "adsorption_scientific_policy",
        "adsorption_scientific_review",
        "adsorbate_indices", "slab_indices", "fixed_layer_indices", "adsorbate_bond_pairs",
        "require_selective_dynamics", "selective_dynamics_policy", "min_adsorbate_height",
        "min_adsorbate_slab_distance", "min_lateral_image_distance", "min_vacuum_thickness",
        "xy_centering_policy", "xy_centering_reference", "xy_centering_anchor_indices",
    )
    values = {key: arguments[key] for key in keys if arguments.get(key) is not None}
    if project_root:
        values["project_root"] = project_root
    return values


def _safe_vasp_prepared_identity(identity: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    safe: dict[str, dict[str, Any]] = {}
    allowed = {"INCAR", "POSCAR", "KPOINTS", "POTCAR", "candidate-source.json", "neb-path.json"}
    for name, details in identity.items():
        if (name not in allowed and not re.fullmatch(r"\d{2,3}/POSCAR", name)) or not isinstance(details, Mapping):
            continue
        digest = details.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            continue
        item: dict[str, Any] = {"sha256": digest.lower()}
        byte_count = details.get("bytes")
        if isinstance(byte_count, int) and not isinstance(byte_count, bool) and byte_count > 0:
            item["bytes"] = byte_count
        safe[name] = item
    return safe


def _submit_vasp_candidate(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        prepared = _verified_handoff_ref(invocation, prefix="vasp-prepared-input:")
        supplied = OutputRef.model_validate(invocation.arguments["prepared_input"])
        if supplied != prepared:
            raise ValueError("workflow_vasp_prepared_input_handoff_mismatch")
        if invocation.arguments.get("submit_authorized") is not True:
            return StageReceipt(
                **_base_receipt_values(
                    invocation,
                    state="blocked",
                    blockers=("workflow_vasp_submit_authorization_required",),
                    backend="remote",
                )
            )
        expected_identity = invocation.arguments.get("expected_input_identity")
        expected_identity = (
            _safe_vasp_prepared_identity(expected_identity)
            if isinstance(expected_identity, Mapping)
            else {}
        )
        tool_arguments = {
            **_project_lifecycle_arguments(
                invocation.arguments, project_root=invocation.project_root
            ),
            "engine": "vasp",
            "execute": True,
            "expected_input_identity": expected_identity,
        }
    except (KeyError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=(str(exc) or "workflow_vasp_submit_inputs_invalid",),
                backend="remote",
            )
        )
    result = invoke_tool(invocation.stage.tool_name, tool_arguments)
    details = result.get("details")
    details = details if isinstance(details, Mapping) else {}
    submission = details.get("submission")
    submission = submission if isinstance(submission, Mapping) else {}
    job_id = result.get("job_id") or submission.get("job_id")
    accepted = result.get("submit_executed") is True or submission.get("submission_performed") is True
    if not accepted or not isinstance(job_id, (str, int)) or not str(job_id).strip():
        attempted = submission.get("submission_attempted") is True
        blocker = (
            "workflow_vasp_submission_outcome_unknown_do_not_resubmit"
            if attempted
            else "workflow_vasp_scheduler_acceptance_unverified"
        )
        return StageReceipt(
            **_base_receipt_values(
                invocation, state="blocked", blockers=(blocker, *(result.get("blockers") or [])), backend="remote"
            ),
            execution_requested=True,
            execution_performed=bool(result.get("execution_performed") or attempted),
        )
    job_ref = OutputRef(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id,
        attempt_id=invocation.attempt_id,
        ref_id=_VASP_JOB_REF_PREFIX + str(job_id),
        sha256=_payload_sha256(
            {
                "job_id": str(job_id),
                "task_id": invocation.arguments["task_id"],
                "remote_workdir": invocation.arguments["remote_workdir"],
            }
        ),
        media_type="application/vnd.chem-compute.scheduler-job+json",
    )
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed", backend="remote"),
        output_refs=(job_ref,),
        legacy_run_id=str(result.get("run_id") or job_id),
        execution_requested=True,
        execution_performed=True,
        scheduler_accepted=True,
        qualification_ceiling="engineering_validation",
    )


def _monitor_vasp_candidate(
    invocation: WorkflowStepInvocation, invoke_tool: ToolInvoker
) -> StageReceipt:
    try:
        job_ref = _verified_handoff_ref(invocation, prefix=_VASP_JOB_REF_PREFIX)
        supplied = OutputRef.model_validate(invocation.arguments["scheduler_job"])
        if supplied != job_ref:
            raise ValueError("workflow_vasp_scheduler_job_handoff_mismatch")
        job_id = job_ref.ref_id.removeprefix(_VASP_JOB_REF_PREFIX)
        arguments = {
            **_project_lifecycle_arguments(
                invocation.arguments, project_root=invocation.project_root
            ),
            "engine": "vasp",
            "job_ids": [job_id],
            "execute": True,
        }
        # Status is read-only and its published facade schema does not accept
        # preparation/submission resource or lease fields.
        for name in ("remote_root", "resources", "task_family", "project_lease_path", "lease_id"):
            arguments.pop(name, None)
    except (KeyError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=(str(exc) or "workflow_vasp_status_inputs_invalid",),
                backend="remote",
            )
        )
    result = invoke_tool(invocation.stage.tool_name, arguments)
    details = result.get("details")
    details = details if isinstance(details, Mapping) else {}
    scheduler = result.get("scheduler") or details.get("scheduler")
    scheduler = scheduler if isinstance(scheduler, Mapping) else {}
    observed_ids = [result.get("job_id"), scheduler.get("job_id")]
    observed_ids = [str(value) for value in observed_ids if value is not None]
    evidence_complete = result.get("status_evidence_complete") is True or details.get(
        "status_evidence_complete"
    ) is True
    status = str(result.get("status") or "unknown").strip().lower()
    if not evidence_complete or not observed_ids or any(value != job_id for value in observed_ids):
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=_result_blockers(result, "workflow_vasp_status_evidence_incomplete"),
                backend="remote",
            ),
            execution_requested=True,
            execution_performed=True,
        )
    if status in {"running", "pending", "waiting", "queued", "submitted"}:
        return StageReceipt(
            **_base_receipt_values(invocation, state="waiting", backend="remote"),
            continuation_token=f"vasp-job:{job_id}",
            pending_task_run_attempt=f"{invocation.arguments['task_id']}:{job_id}:{invocation.attempt_id}",
            execution_requested=True,
            execution_performed=True,
        )
    terminal = result.get("scheduler_terminal_confirmed") is True or details.get(
        "scheduler_terminal_confirmed"
    ) is True
    if status not in {"completed", "failed", "cancelled", "canceled"} or not terminal:
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state="blocked",
                blockers=_result_blockers(result, "workflow_vasp_terminal_status_unconfirmed"),
                backend="remote",
            ),
            execution_requested=True,
            execution_performed=True,
        )
    if status != "completed":
        state = "cancelled" if status in {"cancelled", "canceled"} else "failed"
        return StageReceipt(
            **_base_receipt_values(
                invocation,
                state=state,
                blockers=_result_blockers(result, f"workflow_vasp_job_{state}"),
                backend="remote",
            ),
            execution_requested=True,
            execution_performed=True,
            execution_completed=True,
        )
    digest = _payload_sha256({"job_ref": job_ref.model_dump(mode="json"), "status": result})
    observation_ref = OutputRef(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id,
        attempt_id=invocation.attempt_id,
        ref_id="scheduler-observation:" + job_id,
        sha256=digest,
        media_type="application/vnd.chem-compute.scheduler-observation+json",
    )
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed", backend="remote"),
        output_refs=(observation_ref,),
        legacy_run_id=str(result.get("run_id") or job_id),
        execution_requested=True,
        execution_performed=True,
        execution_completed=True,
        qualification_ceiling="engineering_validation",
    )


def _validate_recipe_json_value(value: Any, *, path: str) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if math.isfinite(value):
            return
        raise ValueError(f"{path} must contain finite JSON numbers")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_recipe_json_value(item, path=f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} object keys must be strings")
            _validate_recipe_json_value(item, path=f"{path}.{key}")
        return
    raise ValueError(f"{path} must be JSON-compatible")


DEFAULT_WORKFLOW_RECIPE_REGISTRY = default_workflow_recipe_registry()


def get_default_workflow_recipe_registry() -> WorkflowRecipeRegistry:
    return DEFAULT_WORKFLOW_RECIPE_REGISTRY


__all__ = [
    "DEFAULT_WORKFLOW_RECIPE_REGISTRY",
    "PROJECT_TOOL_ALLOWLIST",
    "VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID",
    "VASP_COLLECT_ANALYZE_RECIPE_ID",
    "VASP_NEB_LIFECYCLE_RECIPE_ID",
    "VASP_STRUCTURE_SCREENING_RECIPE_ID",
    "RecipeParameterSource",
    "WorkflowRecipe",
    "WorkflowRecipeRegistry",
    "WorkflowRecipeStage",
    "WorkflowStepAdapter",
    "WorkflowStepInvocation",
    "default_workflow_recipe_registry",
    "get_default_workflow_recipe_registry",
    "validate_recipe_inputs",
]
