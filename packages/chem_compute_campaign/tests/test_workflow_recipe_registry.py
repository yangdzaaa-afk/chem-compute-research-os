from __future__ import annotations

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    AutonomousToolStep,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)
from chem_compute_campaign.workflow_recipe_registry import (
    VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
    VASP_COLLECT_ANALYZE_RECIPE_ID,
    VASP_STRUCTURE_SCREENING_RECIPE_ID,
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeRegistry,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
    default_workflow_recipe_registry,
)
from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    OutputRef,
    StageReceipt,
    output_refs_sha256,
)
from chem_compute_vasp.modeling import (
    AdsorbateModelingRequest,
    CandidateManifestEntry,
    CandidateStructureManifest,
    LocalStructureSnapshot,
)

RECIPE_ID = "fixture.output-handoff.v1"
BACKEND = "fixture.adapter.v1"
SHA_A = "a" * 64
SHA_B = "b" * 64


def _stage_receipt(
    invocation,
    *,
    state: str = "completed",
    output: bool = True,
    collected: bool = True,
) -> StageReceipt:
    inputs = tuple(ref for handoff in invocation.handoffs for ref in handoff.input_refs)
    predecessor_refs = tuple(
        dict.fromkeys(ref for handoff in invocation.handoffs for ref in handoff.predecessor_refs)
    )
    output_refs = (
        (
            OutputRef(
                workflow_id=invocation.workflow_id,
                recipe_id=invocation.recipe_id,
                stage_id=invocation.stage.stage_id,
                attempt_id=invocation.attempt_id,
                ref_id=f"fixture:{invocation.stage.stage_id}",
                sha256=SHA_A if invocation.stage.stage_id == "prepare" else SHA_B,
            ),
        )
        if output
        else ()
    )
    return StageReceipt(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id,
        attempt_id=invocation.attempt_id,
        input_refs=inputs,
        predecessor_refs=predecessor_refs,
        input_hash=output_refs_sha256(inputs) if inputs else None,
        output_refs=output_refs,
        state=state,
        output_collected=collected,
        continuation_token="stage.resume.1" if state == "waiting" else None,
        side_effect_level=invocation.stage.side_effect_level,
        legacy_status=state,
    )


def _two_stage_registry(first_handler, second_handler):
    recipe = WorkflowRecipe(
        recipe_id=RECIPE_ID,
        input_names=("candidate",),
        stages=(
            WorkflowRecipeStage(
                stage_id="prepare",
                tool_name="chem_compute_project_prepare",
                backend=BACKEND,
                side_effect_level="remote_write",
                argument_sources={
                    "candidate": RecipeParameterSource(
                        source="recipe_input", input_name="candidate"
                    )
                },
            ),
            WorkflowRecipeStage(
                stage_id="analyze",
                tool_name="chem_compute_project_analyze",
                backend=BACKEND,
                depends_on=("prepare",),
                side_effect_level="read_only",
                argument_sources={
                    "source_ref": RecipeParameterSource(
                        source="output_ref", predecessor_stage="prepare", output_index=0
                    ),
                    "producer_attempt": RecipeParameterSource(
                        source="receipt_field",
                        predecessor_stage="prepare",
                        receipt_field="attempt_id",
                    ),
                },
            ),
        ),
    )
    return WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(
            WorkflowStepAdapter("chem_compute_project_prepare", BACKEND, first_handler),
            WorkflowStepAdapter("chem_compute_project_analyze", BACKEND, second_handler),
        ),
    )


def _request(*, execute: bool, recipe_id: str = RECIPE_ID, candidate: str = "candidate-1"):
    return AutonomousResearchRequest(
        research_question="Run the fixture recipe",
        available_resources={"project_root": "/tmp/fixture"},
        execute_requested=execute,
        recipe_id=recipe_id,
        recipe_inputs={"candidate": candidate},
    )


def test_registered_recipe_runs_through_orchestrator_and_passes_typed_output_ref() -> None:
    calls = []
    observed = {}

    def prepare(invocation, _invoke_tool):
        calls.append("prepare")
        assert invocation.arguments == {"candidate": "candidate-1"}
        return _stage_receipt(invocation)

    def analyze(invocation, _invoke_tool):
        calls.append("analyze")
        observed["output_ref"] = invocation.arguments["source_ref"]
        observed["producer_attempt"] = invocation.arguments["producer_attempt"]
        observed["handoff"] = invocation.handoffs[0]
        return _stage_receipt(invocation)

    registry = _two_stage_registry(prepare, analyze)
    preview = orchestrate_autonomous_research(
        _request(execute=False),
        lambda *_: pytest.fail("preview called the project tool invoker"),
        recipe_registry=registry,
    )
    assert preview.status == "planned"
    assert preview.workflow_plan is not None and preview.workflow_plan.preview is True
    assert [receipt.preview for receipt in preview.stage_receipts] == [True, True]
    assert calls == []

    result = orchestrate_autonomous_research(
        _request(execute=True),
        lambda *_: pytest.fail("fixture adapter should own the fake handler"),
        recipe_registry=registry,
    )

    assert result.status == "completed"
    assert calls == ["prepare", "analyze"]
    assert observed["output_ref"]["ref_id"] == "fixture:prepare"
    assert observed["producer_attempt"] == result.stage_receipts[0].attempt_id
    assert isinstance(observed["handoff"], NextStageHandoff)
    assert observed["handoff"].input_hash == output_refs_sha256(observed["handoff"].input_refs)
    assert result.next_stage_handoffs[0] == observed["handoff"]
    assert result.workflow_plan is not None and result.workflow_plan.preview is False


@pytest.mark.parametrize(
    ("state", "output", "collected"),
    [
        ("failed", True, True),
        ("cancelled", True, True),
        ("completed", False, True),
        ("completed", True, False),
    ],
)
def test_unsuccessful_or_unavailable_predecessor_never_invokes_consumer(
    state: str, output: bool, collected: bool
) -> None:
    calls = []

    def prepare(invocation, _invoke_tool):
        return _stage_receipt(invocation, state=state, output=output, collected=collected)

    def analyze(invocation, _invoke_tool):
        calls.append(invocation.stage.stage_id)
        return _stage_receipt(invocation)

    result = orchestrate_autonomous_research(
        _request(execute=True),
        lambda *_: {},
        recipe_registry=_two_stage_registry(prepare, analyze),
    )

    assert result.status in {"failed", "blocked"}
    assert calls == []


def test_adapter_attempt_mismatch_blocks_downstream_before_its_handler() -> None:
    calls = []

    def prepare(invocation, _invoke_tool):
        receipt = _stage_receipt(invocation)
        stale_attempt = "attempt.stale"
        output_ref = receipt.output_refs[0].model_copy(update={"attempt_id": stale_attempt})
        return receipt.model_copy(
            update={"attempt_id": stale_attempt, "output_refs": (output_ref,)}
        )

    def analyze(invocation, _invoke_tool):
        calls.append("analyze")
        return _stage_receipt(invocation)

    result = orchestrate_autonomous_research(
        _request(execute=True),
        lambda *_: {},
        recipe_registry=_two_stage_registry(prepare, analyze),
    )

    assert result.status in {"failed", "blocked"}
    assert "analyze" in result.skipped_steps or result.blocked_step == "analyze"
    assert calls == []


def test_unknown_mode_tool_backend_and_step_fail_closed() -> None:
    registry = _two_stage_registry(lambda *_: None, lambda *_: None)
    with pytest.raises(ValueError, match="workflow_mode_not_registered"):
        registry.recipe(RECIPE_ID, mode="submit")
    with pytest.raises(ValueError, match="workflow_recipe_not_registered"):
        registry.recipe("fixture.unknown.v1", mode="execute")
    with pytest.raises(ValueError, match="project tool allowlist"):
        WorkflowRecipeStage(
            stage_id="unsafe",
            tool_name="chem_compute_shell",
            backend=BACKEND,
        )
    with pytest.raises(ValueError, match="cannot override the research project root"):
        WorkflowRecipeStage(
            stage_id="unsafe-root",
            tool_name="chem_compute_project_prepare",
            backend=BACKEND,
            argument_sources={
                "project_root": RecipeParameterSource(
                    source="recipe_input", input_name="candidate"
                )
            },
        )

    recipe = WorkflowRecipe(
        recipe_id="fixture.unknown-backend.v1",
        stages=(
            WorkflowRecipeStage(
                stage_id="step",
                tool_name="chem_compute_project_prepare",
                backend="fixture.unknown.v1",
            ),
        ),
    )
    with pytest.raises(ValueError, match="unregistered tool or backend"):
        WorkflowRecipeRegistry(
            recipes=(recipe,),
            adapters=(
                WorkflowStepAdapter("chem_compute_project_prepare", BACKEND, lambda *_: None),
            ),
        )

    calls = []
    request = _request(execute=True).model_copy(
        update={
            "steps": [
                AutonomousToolStep(
                    step_id="unregistered-step",
                    tool_name="chem_compute_project_prepare",
                )
            ]
        }
    )
    result = orchestrate_autonomous_research(
        request,
        lambda *_: {},
        recipe_registry=registry,
    )
    assert result.status == "blocked"
    assert result.blockers == ["workflow_recipe_steps_mismatch"]
    assert calls == []


def test_registered_adapter_cannot_dispatch_a_different_tool() -> None:
    recipe = WorkflowRecipe(
        recipe_id="fixture.tool-boundary.v1",
        stages=(
            WorkflowRecipeStage(
                stage_id="prepare",
                tool_name="chem_compute_project_prepare",
                backend=BACKEND,
                side_effect_level="remote_write",
            ),
        ),
    )

    def adapter(_invocation, invoke_tool):
        invoke_tool("chem_compute_project_collect", {})
        raise AssertionError("the unregistered tool was dispatched")

    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(WorkflowStepAdapter("chem_compute_project_prepare", BACKEND, adapter),),
    )
    calls = []
    request = AutonomousResearchRequest(
        research_question="Test adapter tool binding",
        available_resources={"project_root": "/tmp/fixture"},
        execute_requested=True,
        recipe_id=recipe.recipe_id,
    )

    result = orchestrate_autonomous_research(
        request,
        lambda name, args: calls.append((name, args)) or {},
        recipe_registry=registry,
    )

    assert result.status in {"failed", "blocked"}
    assert calls == []


def test_consumer_receipt_hash_mismatch_blocks_its_child_stage() -> None:
    calls = []
    base = _two_stage_registry(lambda *_: None, lambda *_: None).recipes[0]
    recipe = base.model_copy(
        update={
            "stages": (
                *base.stages,
                WorkflowRecipeStage(
                    stage_id="finish",
                    tool_name="chem_compute_project_collect",
                    backend=BACKEND,
                    depends_on=("analyze",),
                    side_effect_level="local_write",
                    argument_sources={
                        "source_ref": RecipeParameterSource(
                            source="output_ref", predecessor_stage="analyze", output_index=0
                        )
                    },
                ),
            )
        }
    )

    def prepare(invocation, _invoke_tool):
        return _stage_receipt(invocation)

    def analyze(invocation, _invoke_tool):
        calls.append("analyze")
        receipt = _stage_receipt(invocation)
        payload = receipt.model_dump(mode="json")
        payload["input_hash"] = "f" * 64
        return {"stage_receipt": payload}

    def finish(invocation, _invoke_tool):
        calls.append("finish")
        return _stage_receipt(invocation)

    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(
            WorkflowStepAdapter("chem_compute_project_prepare", BACKEND, prepare),
            WorkflowStepAdapter("chem_compute_project_analyze", BACKEND, analyze),
            WorkflowStepAdapter("chem_compute_project_collect", BACKEND, finish),
        ),
    )
    result = orchestrate_autonomous_research(
        _request(execute=True), lambda *_: {}, recipe_registry=registry
    )

    assert result.status in {"failed", "blocked"}
    assert calls == ["analyze"]


def test_continue_reexecutes_only_waiting_stage_and_passes_both_tokens() -> None:
    calls = []
    waiting_attempt = []

    def prepare(invocation, _invoke_tool):
        calls.append("prepare")
        return _stage_receipt(invocation)

    def analyze(invocation, _invoke_tool):
        calls.append("analyze")
        return _stage_receipt(invocation)

    recipe = WorkflowRecipe(
        recipe_id=RECIPE_ID,
        input_names=("candidate",),
        stages=(
            WorkflowRecipeStage(
                stage_id="prepare",
                tool_name="chem_compute_project_prepare",
                backend=BACKEND,
                side_effect_level="remote_write",
                argument_sources={
                    "candidate": RecipeParameterSource(
                        source="recipe_input", input_name="candidate"
                    )
                },
            ),
            WorkflowRecipeStage(
                stage_id="monitor",
                tool_name="chem_compute_project_status",
                backend=BACKEND,
                stage_kind="monitor",
                depends_on=("prepare",),
                side_effect_level="read_only",
            ),
            WorkflowRecipeStage(
                stage_id="analyze",
                tool_name="chem_compute_project_analyze",
                backend=BACKEND,
                depends_on=("monitor",),
                side_effect_level="read_only",
                argument_sources={
                    "source_ref": RecipeParameterSource(
                        source="output_ref", predecessor_stage="monitor", output_index=0
                    )
                },
            ),
        ),
    )

    def monitor(invocation, _invoke_tool):
        calls.append("monitor")
        if not waiting_attempt:
            waiting_attempt.append(invocation.attempt_id)
            return _stage_receipt(invocation, state="waiting", output=False, collected=False)
        assert invocation.attempt_id == waiting_attempt[0]
        assert invocation.resume_token
        assert invocation.stage_continuation_token == "stage.resume.1"
        return _stage_receipt(invocation)

    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(
            WorkflowStepAdapter("chem_compute_project_prepare", BACKEND, prepare),
            WorkflowStepAdapter("chem_compute_project_status", BACKEND, monitor),
            WorkflowStepAdapter("chem_compute_project_analyze", BACKEND, analyze),
        ),
    )
    request = _request(execute=True)
    request = request.model_copy(
        update={
            "steps": [
                AutonomousToolStep(
                    step_id=stage.stage_id,
                    tool_name=stage.tool_name,
                    depends_on=list(stage.depends_on),
                    stage_kind=stage.stage_kind,
                )
                for stage in recipe.stages
            ]
        }
    )
    first = orchestrate_autonomous_research(request, lambda *_: {}, recipe_registry=registry)
    assert first.status == "waiting"
    assert calls == ["prepare", "monitor"]

    calls.clear()
    final = continue_autonomous_research(request, first, lambda *_: {}, recipe_registry=registry)

    assert final.status == "completed"
    assert calls == ["monitor", "analyze"]
    assert final.stage_receipts[0].stage_id == "prepare"
    assert final.stage_receipts[1].attempt_id == waiting_attempt[0]


def test_default_screening_recipe_consumes_manifest_output_ref_and_hash() -> None:
    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="cu-fixture",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="manifest-fixture",
        source_kind="fixture",
        source_ref="fixture:screening",
        candidates=(
            CandidateManifestEntry(
                candidate_id="cu-a",
                source_ref="fixture:screening/candidate:cu-a",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    recipe_inputs = {
        "manifest": manifest.model_dump(mode="json"),
        "mode": "execute_local",
        "backend": "ase_emt",
        "metric": "potential_energy",
        "unit": "eV",
        "top_k": 1,
        "tie_break": "score_ascending_candidate_id",
        "failure_policy": "fail_all",
        "receipt_ttl_seconds": 300,
    }
    calls = []

    def fake_screen(tool_name, arguments):
        calls.append((tool_name, arguments))
        return {
            "status": "ok",
            "local_backend_executed": True,
            "manifest_id": manifest.manifest_id,
            "manifest_sha256": manifest.content_sha256,
            "output_sha256": SHA_B,
        }

    request = AutonomousResearchRequest(
        research_question="Screen manifest candidates",
        available_resources={"project_root": "/tmp/fixture"},
        execute_requested=True,
        recipe_id=VASP_STRUCTURE_SCREENING_RECIPE_ID,
        recipe_inputs=recipe_inputs,
    )
    result = orchestrate_autonomous_research(
        request,
        fake_screen,
        recipe_registry=default_workflow_recipe_registry(),
    )
    assert result.status == "completed"
    assert len(calls) == 1
    producer, consumer = result.stage_receipts
    assert producer.stage_id == "validate-manifest"
    assert producer.output_refs[0].sha256 == manifest.content_sha256
    assert consumer.stage_id == "screen-and-prepare-preview"
    assert consumer.input_refs == producer.output_refs
    assert consumer.input_hash == output_refs_sha256(producer.output_refs)
    assert consumer.predecessor_refs == (producer.receipt_ref,)
    assert result.next_stage_handoffs[0].input_refs == producer.output_refs
    assert len(default_workflow_recipe_registry().recipe(
        VASP_COLLECT_ANALYZE_RECIPE_ID, mode="execute"
    ).stages) == 2


def test_screening_manifest_mismatch_stops_before_domain_tool_invocation() -> None:
    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="cu-fixture",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="manifest-fixture-mismatch",
        source_kind="fixture",
        source_ref="fixture:mismatch",
        candidates=(
            CandidateManifestEntry(
                candidate_id="cu-a",
                source_ref="fixture:mismatch/candidate:cu-a",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    payload = manifest.model_dump(mode="json")
    payload["candidates"][0]["structure_sha256"] = SHA_B
    payload["content_sha256"] = "0" * 64
    request = AutonomousResearchRequest(
        research_question="Screen manifest candidates",
        available_resources={"project_root": "/tmp/fixture"},
        execute_requested=True,
        recipe_id=VASP_STRUCTURE_SCREENING_RECIPE_ID,
        recipe_inputs={
            "manifest": payload,
            "mode": "execute_local",
            "backend": "ase_emt",
            "metric": "potential_energy",
            "unit": "eV",
            "top_k": 1,
            "tie_break": "score_ascending_candidate_id",
            "failure_policy": "fail_all",
            "receipt_ttl_seconds": 300,
        },
    )
    calls = []
    result = orchestrate_autonomous_research(
        request,
        lambda *args: calls.append(args) or {},
        recipe_registry=default_workflow_recipe_registry(),
    )
    assert result.status in {"failed", "blocked"}
    assert calls == []


def _adsorbate_recipe_request(*, coverage_fractions=(1.0,)):
    slab = LocalStructureSnapshot.from_payload(
        structure_id="ag-111",
        species=["Ag"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.5, 0.5, 0.5]],
        constraints=[[0]],
    )
    adsorbate = LocalStructureSnapshot.from_payload(
        structure_id="no2",
        species=["N", "O", "O"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.5, 0.5, 0.5], [0.62, 0.5, 0.5], [0.44, 0.6, 0.5]],
        pbc=(False, False, False),
    )
    return AdsorbateModelingRequest(
        request_id="ag-no2",
        slab=slab,
        adsorbate=adsorbate,
        distance_angstrom=2,
        site_kinds=("ontop",),
        coverage_fractions=coverage_fractions,
        max_configurations=2,
    )


def _adsorbate_recipe_inputs(request):
    return {
        "adsorbate_request": request.model_dump(mode="json"),
        "mode": "execute_local",
        "backend": "ase_emt",
        "metric": "potential_energy",
        "unit": "eV",
        "top_k": 1,
        "tie_break": "score_ascending_candidate_id",
        "failure_policy": "fail_all",
        "receipt_ttl_seconds": 300,
    }


def test_adsorbate_recipe_passes_modeling_inputs_to_project_screening_adapter() -> None:
    request = _adsorbate_recipe_request()
    screen_calls = []

    def screen(tool_name, arguments):
        screen_calls.append((tool_name, arguments))
        return {
            "status": "ok",
            "local_backend_executed": True,
            "manifest_id": "manifest-generated",
            "manifest_sha256": SHA_A,
            "output_sha256": SHA_B,
            "candidate_generation": {
                "status": "ok",
                "manifest_id": "manifest-generated",
                "manifest_sha256": SHA_A,
            },
        }

    result = orchestrate_autonomous_research(
        AutonomousResearchRequest(
            research_question="Screen generated Ag/NO2 adsorption candidates",
            available_resources={"project_root": "/tmp/fixture"},
            execute_requested=True,
            recipe_id=VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
            recipe_inputs=_adsorbate_recipe_inputs(request),
        ),
        screen,
        recipe_registry=default_workflow_recipe_registry(),
    )

    assert result.status == "completed"
    assert len(screen_calls) == 1
    tool_name, arguments = screen_calls[0]
    assert tool_name == "chem_compute_project_structure_screen"
    assert "manifest" not in arguments
    assert arguments["adsorbate_request"] == request.model_dump(mode="json")
    assert arguments["top_k"] == 1
    assert result.stage_receipts[0].legacy_input_hash == SHA_A
