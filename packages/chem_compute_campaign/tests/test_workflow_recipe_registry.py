from __future__ import annotations

import hashlib
import json

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    AutonomousToolStep,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)
from chem_compute_campaign.workflow_recipe_registry import (
    VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
    VASP_CANDIDATE_LIFECYCLE_RECIPE_ID,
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
    StructureScreeningRequest,
    build_vasp_candidate_prepare_preview,
    prescreen_candidate_manifest,
    screening_output_ref,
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


def _candidate_prepare_preview_fixture():
    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="cu-lifecycle",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="manifest-lifecycle",
        source_kind="fixture",
        source_ref="fixture:lifecycle",
        candidates=(
            CandidateManifestEntry(
                candidate_id="cu-lifecycle",
                source_ref="fixture:lifecycle/candidate:cu-lifecycle",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    request = StructureScreeningRequest(
        manifest=manifest,
        mode="execute_local",
        backend="ase_emt",
        metric="potential_energy",
        unit="eV",
        top_k=1,
        tie_break="score_ascending_candidate_id",
        failure_policy="fail_all",
        receipt_ttl_seconds=300,
    )
    receipt = prescreen_candidate_manifest(request)
    return build_vasp_candidate_prepare_preview(
        manifest=manifest,
        receipt=receipt,
        output_ref=screening_output_ref(receipt),
    )


def _candidate_lifecycle_recipe_inputs(preview, tmp_path, *, submit_authorized: bool):
    return {
        "candidate_prepare_preview": preview.model_dump(mode="json"),
        "selected_candidate_id": "cu-lifecycle",
        "task_id": "task-lifecycle",
        "task_family": "static",
        "workdir": str(tmp_path / "project" / "task-lifecycle"),
        "backend": "remote",
        "target": "yzw-cluster",
        "remote_root": "/home/gengzi/yzw/vasp/codex_remote_command_tests/TP-WF-04",
        "remote_workdir": "/home/gengzi/yzw/vasp/codex_remote_command_tests/TP-WF-04/task-lifecycle",
        "local_bundle_dir": str(tmp_path / "project" / "task-lifecycle" / "inputs"),
        "local_dir": str(tmp_path / "project" / "task-lifecycle" / "collected"),
        "potential_family": "PBE",
        "potential_mapping": {"Cu": "Cu"},
        "kpoints_strategy": "slab-2d",
        "kpoints": [1, 1, 1],
        "incar_overrides": {"ENCUT": "100"},
        "resources": {"nodes": 1, "tasks": 1, "walltime": "00:05:00"},
        "timeout_seconds": 120,
        "project_lease_path": None,
        "lease_id": None,
        "submit_authorized": submit_authorized,
        "artifact_names": ["OUTCAR"],
        "analysis_kind": "output",
        "qualification_arguments": {},
    }


@pytest.mark.parametrize(
    ("status", "files_written", "blockers"),
    [
        ("blocked", True, ["vasp_daily_preflight_blocked"]),
        ("planned", False, []),
    ],
)
def test_vasp_candidate_prepare_does_not_advance_without_verified_write(
    tmp_path, status, files_written, blockers
) -> None:
    preview = _candidate_prepare_preview_fixture()
    candidate = preview.selected_candidates[0]
    poscar = candidate.poscar_preview.replace("\r\n", "\n").replace("\r", "\n")
    if not poscar.endswith("\n"):
        poscar += "\n"
    candidate_source = {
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
        "poscar_sha256": hashlib.sha256(poscar.encode()).hexdigest(),
    }
    sidecar_sha256 = hashlib.sha256(
        json.dumps(candidate_source, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    calls = []

    def invoke(tool_name, arguments):
        calls.append((tool_name, arguments))
        assert tool_name == "chem_compute_project_prepare"
        return {
            "status": status,
            "execute_requested": True,
            "execution_allowed": True,
            "execution_performed": True,
            "files_written": files_written,
            "blockers": blockers,
            "prepare_stages": {
                "readback_verified": True,
                "input_identity": {
                    "INCAR": {"sha256": SHA_A, "bytes": 20},
                    "KPOINTS": {"sha256": SHA_B, "bytes": 30},
                    "POTCAR": {"sha256": "c" * 64, "bytes": 40},
                    "candidate-source.json": {"sha256": sidecar_sha256},
                    "POSCAR": {"sha256": candidate_source["poscar_sha256"]},
                },
            },
        }

    request = AutonomousResearchRequest(
        research_question="Prepare a selected VASP candidate",
        available_resources={"project_root": str(tmp_path / "project")},
        execute_requested=True,
        recipe_id=VASP_CANDIDATE_LIFECYCLE_RECIPE_ID,
        recipe_inputs=_candidate_lifecycle_recipe_inputs(
            preview, tmp_path, submit_authorized=True
        ),
    )
    result = orchestrate_autonomous_research(
        request, invoke, recipe_registry=default_workflow_recipe_registry()
    )

    assert result.status == "blocked"
    assert [name for name, _ in calls] == ["chem_compute_project_prepare"]
    prepare_receipt = next(item for item in result.stage_receipts if item.stage_id == "prepare")
    assert prepare_receipt.state == "blocked"
    assert prepare_receipt.blockers == (
        tuple(blockers) if blockers else ("workflow_vasp_prepare_blocked",)
    )
    assert prepare_receipt.execution_performed is True
    assert prepare_receipt.files_written is files_written
    assert prepare_receipt.output_refs == ()


def test_vasp_candidate_lifecycle_binds_candidate_and_resumes_same_scheduler_job(
    tmp_path,
) -> None:
    preview = _candidate_prepare_preview_fixture()
    candidate = preview.selected_candidates[0]
    poscar = candidate.poscar_preview.replace("\r\n", "\n").replace("\r", "\n")
    if not poscar.endswith("\n"):
        poscar += "\n"
    candidate_source = {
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
        "poscar_sha256": hashlib.sha256(poscar.encode()).hexdigest(),
    }
    sidecar_sha256 = hashlib.sha256(
        json.dumps(candidate_source, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    artifact_dir = tmp_path / "project" / "task-lifecycle" / "collected"
    artifact_dir.mkdir(parents=True)
    artifact_path = artifact_dir / "OUTCAR"
    artifact_path.write_text("VASP output fixture\n")
    artifact_sha256 = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    recipe_inputs = _candidate_lifecycle_recipe_inputs(
        preview, tmp_path, submit_authorized=True
    )
    recipe_inputs.update(
        jobsub={"software": "vasp", "script": "do.pbs"},
        expected_input_identity={"INCAR": {"sha256": SHA_A}},
        remote_input_sources={"POTCAR": "/project/potentials/POTCAR"},
        adsorption_scientific_policy={"version": "project.v1"},
        adsorption_scientific_review={"poscar_sha256": candidate_source["poscar_sha256"]},
    )
    expected_project_root = str(tmp_path / "project")
    registry = default_workflow_recipe_registry()
    tool_calls = []

    def invoke(tool_name, arguments):
        tool_calls.append((tool_name, arguments))
        if tool_name == "chem_compute_project_prepare":
            assert arguments["project_root"] == expected_project_root
            assert arguments["input_bundle_arguments"]["poscar_content"] == candidate.poscar_preview
            assert arguments["candidate_source"]["candidate_id"] == candidate.candidate_id
            for key in (
                "jobsub", "expected_input_identity", "remote_input_sources",
                "adsorption_scientific_policy", "adsorption_scientific_review",
            ):
                assert arguments[key] == recipe_inputs[key]
            return {
                # This is the current facade shape after a successful executed
                # prepare: the write/readback is complete, and the next action
                # remains planned for the caller.
                "status": "planned",
                "execute_requested": True,
                "execution_allowed": True,
                "execution_performed": True,
                "files_written": True,
                "blockers": [],
                "input_hash": SHA_A,
                "prepare_stages": {
                    "readback_verified": True,
                    "input_identity": {
                        "INCAR": {"sha256": SHA_A, "bytes": 20},
                        "KPOINTS": {"sha256": SHA_B, "bytes": 30},
                        "POTCAR": {"sha256": "c" * 64, "bytes": 40},
                        "candidate-source.json": {"sha256": sidecar_sha256},
                        "POSCAR": {"sha256": candidate_source["poscar_sha256"]},
                    },
                },
            }
        if tool_name == "chem_compute_project_submit":
            assert arguments["project_root"] == expected_project_root
            for key in ("jobsub", "adsorption_scientific_policy", "adsorption_scientific_review"):
                assert arguments[key] == recipe_inputs[key]
            assert set(arguments["expected_input_identity"]) == {
                "INCAR",
                "POSCAR",
                "KPOINTS",
                "POTCAR",
                "candidate-source.json",
            }
            assert all(
                set(identity) <= {"sha256", "bytes"}
                for identity in arguments["expected_input_identity"].values()
            )
            return {
                "status": "submitted",
                "submit_executed": True,
                "execution_performed": True,
                "job_id": "123456",
                "run_id": "run-lifecycle",
                "details": {
                    "submission": {
                        "job_id": "123456",
                        "submission_performed": True,
                    }
                },
            }
        if tool_name == "chem_compute_project_status":
            assert arguments["project_root"] == expected_project_root
            if sum(name == tool_name for name, _ in tool_calls) == 1:
                return {
                    "status": "running",
                    "job_id": "123456",
                    "status_evidence_complete": True,
                    "scheduler": {"job_id": "123456", "state": "RUNNING"},
                }
            return {
                "status": "completed",
                "job_id": "123456",
                "run_id": "run-lifecycle",
                "status_evidence_complete": True,
                "scheduler_terminal_confirmed": True,
                "scheduler": {"job_id": "123456", "state": "COMPLETED"},
            }
        if tool_name == "chem_compute_project_collect":
            assert arguments["project_root"] == expected_project_root
            assert "remote_root" not in arguments
            assert arguments["timeout_seconds"] == recipe_inputs["timeout_seconds"]
            return {
                "status": "collected",
                "execution_performed": True,
                "vasp_collection": {
                    "collection_status": "completed",
                    "artifacts": [
                        {
                            "name": "OUTCAR",
                            "local_path": str(artifact_path),
                            "local_sha256": artifact_sha256,
                        }
                    ],
                },
            }
        if tool_name == "chem_compute_project_analyze":
            assert arguments["project_root"] == expected_project_root
            assert arguments["analysis_kind"] == "output"
            assert arguments["backend"] == "remote"
            assert arguments["target"] == recipe_inputs["target"]
            assert arguments["remote_workdir"] == recipe_inputs["remote_workdir"]
            assert arguments["local_dir"] == str(artifact_dir)
            assert "vasp_output_dir" not in arguments
            assert "remote_root" not in arguments
            return {
                "status": "ok",
                "analysis_result": {"free_energy_ev": -1.0},
                "output_identity": {"OUTCAR": {"sha256": artifact_sha256}},
                "output_origin": "collected",
            }
        if tool_name == "chem_compute_real_run_qualify":
            return {
                "status": "REVIEW",
                "target_call_status": "ok",
                "qualification_status": "REVIEW",
                "qualification_gate_status": "REVIEW",
                "qualification_blockers": ["result_qualification_refs_missing"],
                "result_qualification_is_scientific_success": False,
            }
        raise AssertionError(f"unexpected tool: {tool_name}")

    request = AutonomousResearchRequest(
        research_question="Reevaluate the selected VASP candidate",
        available_resources={"project_root": str(tmp_path / "project")},
        execute_requested=True,
        recipe_id=VASP_CANDIDATE_LIFECYCLE_RECIPE_ID,
        recipe_inputs=recipe_inputs,
    )
    preview_result = orchestrate_autonomous_research(
        request.model_copy(update={"execute_requested": False}),
        invoke,
        recipe_registry=registry,
    )
    assert preview_result.status == "planned"
    assert tool_calls == []

    unauthorized_inputs = {**recipe_inputs, "submit_authorized": False}
    unauthorized = orchestrate_autonomous_research(
        request.model_copy(update={"recipe_inputs": unauthorized_inputs}),
        invoke,
        recipe_registry=registry,
    )
    assert unauthorized.status == "blocked"
    assert [name for name, _ in tool_calls] == ["chem_compute_project_prepare"]
    assert unauthorized.stage_receipts[-1].blockers == (
        "workflow_vasp_submit_authorization_required",
    )

    tool_calls.clear()
    first = orchestrate_autonomous_research(request, invoke, recipe_registry=registry)
    assert first.status == "waiting"
    assert [name for name, _ in tool_calls] == [
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_status",
    ]
    submit_receipt = next(item for item in first.stage_receipts if item.stage_id == "submit")
    assert submit_receipt.scheduler_accepted is True
    assert submit_receipt.output_collected is False
    assert first.stage_receipts[-1].state == "waiting"
    first_monitor_attempt = first.stage_receipts[-1].attempt_id

    final = continue_autonomous_research(request, first, invoke, recipe_registry=registry)
    assert final.status == "blocked"
    assert [name for name, _ in tool_calls].count("chem_compute_project_submit") == 1
    assert final.stage_receipts[-1].stage_id == "qualify"
    assert final.stage_receipts[-1].scientific_qualification_passed is False
    assert "result_qualification_refs_missing" in final.stage_receipts[-1].blockers
    monitor_receipt = next(item for item in final.stage_receipts if item.stage_id == "monitor")
    assert monitor_receipt.attempt_id == first_monitor_attempt
    collect_receipt = next(item for item in final.stage_receipts if item.stage_id == "collect")
    assert collect_receipt.output_collected is True
    parse_receipt = next(item for item in final.stage_receipts if item.stage_id == "parse")
    assert parse_receipt.output_parsed is True
    assert parse_receipt.integrity_passed is True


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


def test_adsorbate_recipe_retains_local_mlip_weights_runtime_and_optimizer() -> None:
    inputs = _adsorbate_recipe_inputs(_adsorbate_recipe_request())
    inputs.update(
        backend="local_mlip",
        local_mlip={
            "model_id": "mace", "python_environment": "mace-py312",
            "weights_path": "/models/weights.model", "weights_sha256": SHA_A,
            "device": "cpu", "optimizer_id": "fire", "max_steps": 5,
        },
    )
    calls = []

    def screen(tool_name, arguments):
        calls.append(arguments)
        return {
            "status": "ok", "local_backend_executed": True,
            "manifest_id": "generated", "manifest_sha256": SHA_A, "output_sha256": SHA_B,
            "candidate_generation": {
                "status": "ok", "manifest_id": "generated", "manifest_sha256": SHA_A,
            },
        }

    result = orchestrate_autonomous_research(
        AutonomousResearchRequest(
            research_question="Screen local MLIP adsorption candidates",
            available_resources={"project_root": "/tmp/fixture"},
            execute_requested=True,
            recipe_id=VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
            recipe_inputs=inputs,
        ),
        screen,
        recipe_registry=default_workflow_recipe_registry(),
    )
    assert result.status == "completed"
    assert calls[0]["backend"] == "local_mlip"
    assert calls[0]["local_mlip"] == inputs["local_mlip"]


def test_optional_recipe_inputs_preserve_previous_declaration_when_absent() -> None:
    registry = default_workflow_recipe_registry()
    old_inputs = _adsorbate_recipe_inputs(_adsorbate_recipe_request())
    recipe = registry.recipe(VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID, mode="execute", inputs=old_inputs)
    dumped = recipe.model_dump(mode="json")
    assert "input_defaults" not in dumped
    assert "local_mlip" not in dumped["input_names"]
    assert "local_mlip" not in dumped["stages"][0]["argument_sources"]
    declared = registry.recipe(VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID, mode="execute", inputs={**old_inputs, "local_mlip": None})
    assert "local_mlip" in declared.input_names
