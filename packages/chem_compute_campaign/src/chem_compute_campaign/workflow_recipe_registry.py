"""Explicit recipe and tool-adapter contracts for the existing research orchestrator."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    SideEffectLevel,
    StageReceipt,
    StageSpec,
    WorkflowPlan,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

_RECIPE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
PROJECT_TOOL_ALLOWLIST = frozenset(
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
_RECEIPT_FIELDS = frozenset({"attempt_id", "checkpoint_ref", "exit_code", "legacy_run_id"})
_STAGE_KINDS = frozenset(
    {"operation", "prepare", "submit", "monitor", "collect", "analyze", "qualify"}
)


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
    stages: tuple[WorkflowRecipeStage, ...]

    @model_validator(mode="after")
    def validate_recipe(self) -> WorkflowRecipe:
        if not _RECIPE_ID_RE.fullmatch(self.recipe_id):
            raise ValueError("recipe_id is invalid")
        if len(set(self.input_names)) != len(self.input_names) or any(
            not name.strip() for name in self.input_names
        ):
            raise ValueError("recipe input names must be unique and non-empty")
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

    def recipe(self, recipe_id: str, *, mode: str) -> WorkflowRecipe:
        if mode not in {"preview", "execute"}:
            raise ValueError("workflow_mode_not_registered")
        recipe = self._recipes.get(recipe_id)
        if recipe is None:
            raise ValueError("workflow_recipe_not_registered")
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
    """Keep default recipes disabled until a tool returns a validated stage receipt."""
    return WorkflowRecipeRegistry()


DEFAULT_WORKFLOW_RECIPE_REGISTRY = default_workflow_recipe_registry()


def get_default_workflow_recipe_registry() -> WorkflowRecipeRegistry:
    return DEFAULT_WORKFLOW_RECIPE_REGISTRY


def validate_recipe_inputs(recipe: WorkflowRecipe, values: Mapping[str, Any]) -> dict[str, Any]:
    normalized = dict(values)
    if set(normalized) != set(recipe.input_names):
        raise ValueError("workflow_recipe_inputs_invalid")
    _validate_recipe_json_value(normalized, path="recipe_inputs")
    return normalized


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


__all__ = [
    "DEFAULT_WORKFLOW_RECIPE_REGISTRY",
    "PROJECT_TOOL_ALLOWLIST",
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
