from __future__ import annotations

import hashlib

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    orchestrate_autonomous_research,
)
from chem_compute_campaign.molecular_workflow import (
    MD_GROMACS_LIFECYCLE_RECIPE_ID,
    _md_analysis_summary,
    registered_molecular_workflows,
)
from chem_compute_campaign.workflow_recipe_registry import WorkflowStepInvocation
from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    OutputRef,
    StageReceipt,
    output_refs_sha256,
)

SHA_A = "a" * 64


def _recipe_and_handler():
    recipes, adapters = registered_molecular_workflows()
    recipe = next(item for item in recipes if item.recipe_id == MD_GROMACS_LIFECYCLE_RECIPE_ID)
    handler = next(item.handler for item in adapters if item.backend == "project." + recipe.recipe_id)
    return recipe, handler


def _request(tmp_path, *, engine="md"):
    project = tmp_path / "project"
    workdir = project / "task"
    local_dir = project / "collected"
    analysis_dir = project / "analysis"
    workdir.mkdir(parents=True)
    local_dir.mkdir()
    analysis_dir.mkdir()
    if engine == "md":
        return project, workdir, local_dir, analysis_dir, {
            "task_id": "md-task",
            "task_family": "md",
            "workdir": str(workdir),
            "target": "test-cluster",
            "remote_root": "/remote/project",
            "remote_workdir": "/remote/project/md-task",
            "local_dir": str(local_dir),
            "analysis_dir": str(analysis_dir),
            "tpr_path": "md.tpr",
            "deffnm": "md",
            "artifact_names": ["md.edr", "md.log"],
            "analysis_kind": "energy",
            "analysis_source_path": "md.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            "module": "gromacs/2025",
            "executable": "gmx",
        }
    return project, workdir, local_dir, analysis_dir, {
        "task_id": "gaussian-task",
        "task_family": "sp",
        "workdir": str(workdir),
        "target": "test-cluster",
        "remote_root": "/remote/project",
        "remote_workdir": "/remote/project/gaussian-task",
        "local_dir": str(local_dir),
        "input_file": "water.gjf",
        "artifact_names": ["water.log"],
    }


def _receipt(workflow_id, recipe_id, stage_id, attempt_id, refs, *, effect):
    return StageReceipt(
        workflow_id=workflow_id,
        recipe_id=recipe_id,
        stage_id=stage_id,
        attempt_id=attempt_id,
        state="completed",
        output_refs=refs,
        output_collected=True,
        side_effect_level=effect,
    )


def _handoff(receipt, *, next_stage, next_tool, effect):
    return NextStageHandoff(
        workflow_id=receipt.workflow_id,
        recipe_id=receipt.recipe_id,
        predecessor_refs=(receipt.receipt_ref,),
        input_refs=receipt.output_refs,
        input_hash=output_refs_sha256(receipt.output_refs),
        next_stage=next_stage,
        next_tool=next_tool,
        side_effect_level=effect,
    )


def _invocation(recipe, stage_id, *, arguments, handoffs, project_root, attempt_id):
    stage = next(item for item in recipe.stages if item.stage_id == stage_id)
    return WorkflowStepInvocation(
        workflow_id="workflow.test-md",
        recipe_id=recipe.recipe_id,
        stage=stage,
        attempt_id=attempt_id,
        arguments=arguments,
        project_root=str(project_root),
        handoffs=tuple(handoffs),
    )


def test_md_qualification_returns_hash_bound_not_evaluated_handoff(tmp_path):
    recipe, handler = _recipe_and_handler()
    project, _workdir, local_dir, analysis_dir, request = _request(tmp_path)
    edr = local_dir / "md.edr"
    xvg = analysis_dir / "potential.xvg"
    edr.write_bytes(b"collected energy source")
    xvg.write_text("# energy output\n", encoding="utf-8")
    edr_sha = hashlib.sha256(edr.read_bytes()).hexdigest()
    xvg_sha = hashlib.sha256(xvg.read_bytes()).hexdigest()
    collect_ref = OutputRef(
        workflow_id="workflow.test-md",
        recipe_id=recipe.recipe_id,
        stage_id="collect",
        attempt_id="attempt.collect",
        ref_id="artifact:md.edr",
        sha256=edr_sha,
        media_type="application/octet-stream",
    )
    collected = _receipt(
        "workflow.test-md", recipe.recipe_id, "collect", "attempt.collect", (collect_ref,),
        effect="local_write",
    )
    collect_handoff = _handoff(
        collected, next_stage="parse", next_tool="chem_compute_project_analyze",
        effect="process_execution",
    )
    diagnostic = {
        "profile_id": "gromacs.energy.sampling-diagnostics.v1",
        "status": "unavailable",
        "reason": "too_few_samples",
        "qualification": "not_evaluated",
        "sample_count": 21,
        "source_sha256": xvg_sha,
        "parameters": {"minimum_samples": 32},
        "limitations": ["stationarity_not_tested", "independent_replicates_not_evaluated"],
    }
    parse_result = {
        "status": "ok",
        "output_identity": {"potential.xvg": {"sha256": xvg_sha}},
        "output_origin": "collected",
        "analysis_input_identity": {"source": {"sha256": edr_sha}},
        "analysis_result": {
            "plot_data": {"row_count": 21},
            "sampling_diagnostics": diagnostic,
        },
    }
    parse_invocation = _invocation(
        recipe,
        "parse",
        arguments={
            "request": request,
            "submit_authorized": True,
            "qualification_arguments": {},
            "collected_output": collect_ref.model_dump(mode="json"),
        },
        handoffs=(collect_handoff,),
        project_root=project,
        attempt_id="attempt.parse",
    )
    parsed = handler(parse_invocation, lambda _tool, _arguments: parse_result)
    assert parsed.state == "completed"
    assert parsed.result_summary["row_count"] == 21
    assert parsed.result_summary["sampling_diagnostics"]["source_sha256"] == xvg_sha

    parse_handoff = _handoff(
        parsed, next_stage="qualify", next_tool="chem_compute_real_run_qualify",
        effect="read_only",
    )
    qualify_invocation = _invocation(
        recipe,
        "qualify",
        arguments={
            "request": request,
            "submit_authorized": True,
            "qualification_arguments": {},
            "parsed_output": parsed.output_refs[0].model_dump(mode="json"),
            "collected_output": collect_ref.model_dump(mode="json"),
            "analysis_summary": parsed.result_summary,
        },
        handoffs=(parse_handoff, collect_handoff),
        project_root=project,
        attempt_id="attempt.qualify",
    )
    calls = []
    qualified = handler(
        qualify_invocation,
        lambda tool, args: calls.append((tool, args)) or {},
    )

    assert calls == []
    assert qualified.state == "blocked"
    assert qualified.blockers == ("md_sampling_qualification_not_evaluated",)
    assert qualified.scientific_qualification_passed is False
    assert qualified.claim_release_allowed is False
    assert qualified.output_refs[0].ref_id == "molecular-qualification-observation:md"
    assert qualified.result_summary["status"] == "not_evaluated"
    assert qualified.result_summary["reason"] == "too_few_samples"
    assert "32 点" in qualified.result_summary["next_steps"][0]


def test_md_qualification_blocks_when_analysis_output_changes_after_parse(tmp_path):
    recipe, handler = _recipe_and_handler()
    project, _workdir, local_dir, analysis_dir, request = _request(tmp_path)
    edr = local_dir / "md.edr"
    xvg = analysis_dir / "potential.xvg"
    edr.write_bytes(b"collected energy source")
    xvg.write_text("original\n", encoding="utf-8")
    edr_sha = hashlib.sha256(edr.read_bytes()).hexdigest()
    xvg_sha = hashlib.sha256(xvg.read_bytes()).hexdigest()
    collect_ref = OutputRef(
        workflow_id="workflow.test-md", recipe_id=recipe.recipe_id, stage_id="collect",
        attempt_id="attempt.collect", ref_id="artifact:md.edr", sha256=edr_sha,
        media_type="application/octet-stream",
    )
    collected = _receipt(
        "workflow.test-md", recipe.recipe_id, "collect", "attempt.collect", (collect_ref,),
        effect="local_write",
    )
    collect_handoff = _handoff(
        collected, next_stage="parse", next_tool="chem_compute_project_analyze",
        effect="process_execution",
    )
    parse_result = {
        "status": "ok",
        "output_identity": {"potential.xvg": {"sha256": xvg_sha}},
        "output_origin": "collected",
        "analysis_input_identity": {"source": {"sha256": edr_sha}},
        "analysis_result": {
            "plot_data": {"row_count": 1},
            "sampling_diagnostics": {
                "profile_id": "gromacs.energy.sampling-diagnostics.v1",
                "status": "unavailable",
                "reason": "too_few_samples",
                "qualification": "not_evaluated",
                "sample_count": 1,
                "source_sha256": xvg_sha,
                "limitations": [],
            },
        },
    }
    parsed = handler(
        _invocation(
            recipe,
            "parse",
            arguments={"request": request, "collected_output": collect_ref.model_dump(mode="json")},
            handoffs=(collect_handoff,),
            project_root=project,
            attempt_id="attempt.parse",
        ),
        lambda _tool, _arguments: parse_result,
    )
    xvg.write_text("changed\n", encoding="utf-8")
    parse_handoff = _handoff(
        parsed, next_stage="qualify", next_tool="chem_compute_real_run_qualify",
        effect="read_only",
    )
    qualified = handler(
        _invocation(
            recipe,
            "qualify",
            arguments={
                "request": request,
                "parsed_output": parsed.output_refs[0].model_dump(mode="json"),
                "collected_output": collect_ref.model_dump(mode="json"),
                "analysis_summary": parsed.result_summary,
            },
            handoffs=(parse_handoff, collect_handoff),
            project_root=project,
            attempt_id="attempt.qualify",
        ),
        lambda _tool, _arguments: {},
    )

    assert qualified.state == "blocked"
    assert qualified.blockers == ("workflow_gromacs_analysis_output_hash_mismatch",)
    assert qualified.output_refs == ()


def test_md_analysis_summary_rejects_inconsistent_sample_counts(tmp_path):
    _project, _workdir, _local_dir, _analysis_dir, request = _request(tmp_path)
    source_ref = OutputRef(
        workflow_id="workflow.test-md",
        recipe_id=MD_GROMACS_LIFECYCLE_RECIPE_ID,
        stage_id="collect",
        attempt_id="attempt.collect",
        ref_id="artifact:md.edr",
        sha256=SHA_A,
    )
    analysis_sha = "b" * 64

    with pytest.raises(ValueError, match="workflow_gromacs_analysis_sample_count_mismatch"):
        _md_analysis_summary(
            request,
            {
                "output_identity": {"potential.xvg": {"sha256": analysis_sha}},
                "output_origin": "collected",
                "analysis_result": {
                    "plot_data": {"row_count": 21},
                    "sampling_diagnostics": {
                        "profile_id": "gromacs.energy.sampling-diagnostics.v1",
                        "qualification": "not_evaluated",
                        "sample_count": 20,
                        "source_sha256": analysis_sha,
                    },
                },
            },
            source_ref,
        )


def test_gaussian_qualification_still_calls_existing_gate(tmp_path):
    recipes, adapters = registered_molecular_workflows()
    recipe = next(item for item in recipes if item.recipe_id == "gaussian.lifecycle.v1")
    handler = next(item.handler for item in adapters if item.backend == "project." + recipe.recipe_id)
    project, _workdir, local_dir, _analysis_dir, request = _request(tmp_path, engine="gaussian")
    log = local_dir / "water.log"
    log.write_text("Gaussian fixture log\n", encoding="utf-8")
    log_sha = hashlib.sha256(log.read_bytes()).hexdigest()
    collected_ref = OutputRef(
        workflow_id="workflow.test-md", recipe_id=recipe.recipe_id, stage_id="collect",
        attempt_id="attempt.collect", ref_id="artifact:water.log", sha256=log_sha,
        media_type="application/octet-stream",
    )
    collected = _receipt(
        "workflow.test-md", recipe.recipe_id, "collect", "attempt.collect", (collected_ref,),
        effect="local_write",
    )
    parsed_ref = OutputRef(
        workflow_id="workflow.test-md", recipe_id=recipe.recipe_id, stage_id="parse",
        attempt_id="attempt.parse", ref_id="parsed-molecular-output:gaussian", sha256=SHA_A,
    )
    parsed = _receipt(
        "workflow.test-md", recipe.recipe_id, "parse", "attempt.parse", (parsed_ref,),
        effect="process_execution",
    )
    qualify_invocation = _invocation(
        recipe,
        "qualify",
        arguments={
            "request": request,
            "qualification_arguments": {},
            "parsed_output": parsed_ref.model_dump(mode="json"),
            "collected_output": collected_ref.model_dump(mode="json"),
        },
        handoffs=(
            _handoff(parsed, next_stage="qualify", next_tool="chem_compute_real_run_qualify", effect="read_only"),
            _handoff(collected, next_stage="qualify", next_tool="chem_compute_real_run_qualify", effect="read_only"),
        ),
        project_root=project,
        attempt_id="attempt.qualify",
    )
    calls = []

    result = handler(
        qualify_invocation,
        lambda tool, args: calls.append((tool, args)) or {"status": "REVIEW", "blockers": ["manual_review"]},
    )

    assert [tool for tool, _ in calls] == ["chem_compute_real_run_qualify"]
    assert calls[0][1]["engine"] == "gaussian"
    assert calls[0][1]["gate_arguments"]["path"] == str(log)
    assert result.state == "blocked"


def test_md_recipe_carries_analysis_summary_to_final_public_receipt(tmp_path):
    project, _workdir, local_dir, analysis_dir, request = _request(tmp_path)
    edr = local_dir / "md.edr"
    log = local_dir / "md.log"
    xvg = analysis_dir / "potential.xvg"
    edr.write_bytes(b"collected energy source")
    log.write_text("Finished mdrun\n", encoding="utf-8")
    xvg.write_text("# energy output\n", encoding="utf-8")
    edr_sha = hashlib.sha256(edr.read_bytes()).hexdigest()
    log_sha = hashlib.sha256(log.read_bytes()).hexdigest()
    xvg_sha = hashlib.sha256(xvg.read_bytes()).hexdigest()
    diagnostic = {
        "profile_id": "gromacs.energy.sampling-diagnostics.v1",
        "status": "unavailable",
        "reason": "too_few_samples",
        "qualification": "not_evaluated",
        "sample_count": 21,
        "source_sha256": xvg_sha,
        "parameters": {"minimum_samples": 32},
        "limitations": ["stationarity_not_tested", "independent_replicates_not_evaluated"],
    }
    calls = []

    def invoke(tool, arguments):
        calls.append(tool)
        if tool == "chem_compute_project_prepare":
            return {
                "status": "planned",
                "execution_allowed": True,
                "input_identity": {"md.tpr": {"sha256": SHA_A}},
            }
        if tool == "chem_compute_project_submit":
            return {
                "status": "submitted",
                "submit_executed": True,
                "job_id": "1234",
                "details": {"submission": {"job_id": "1234", "submission_performed": True}},
            }
        if tool == "chem_compute_project_status":
            return {
                "status": "completed",
                "job_id": "1234",
                "status_evidence_complete": True,
                "scheduler_terminal_confirmed": True,
                "scheduler": {"job_id": "1234", "status": "completed", "state": "COMPLETED"},
            }
        if tool == "chem_compute_project_collect":
            return {
                "status": "collected",
                "collect_executed": True,
                "output_origin": "collected",
                "output_identity": {
                    "md.edr": {"sha256": edr_sha},
                    "md.log": {"sha256": log_sha},
                },
            }
        if tool == "chem_compute_project_analyze":
            return {
                "status": "ok",
                "output_identity": {"potential.xvg": {"sha256": xvg_sha}},
                "output_origin": "collected",
                "analysis_input_identity": {"source": {"sha256": edr_sha}},
                "analysis_result": {
                    "plot_data": {"row_count": 21},
                    "sampling_diagnostics": diagnostic,
                },
            }
        raise AssertionError(f"unexpected tool: {tool}")

    result = orchestrate_autonomous_research(
        AutonomousResearchRequest(
            research_question="Review a collected GROMACS energy series",
            available_resources={"project_root": str(project)},
            execute_requested=True,
            recipe_id=MD_GROMACS_LIFECYCLE_RECIPE_ID,
            recipe_inputs={
                "request": request,
                "submit_authorized": True,
                "qualification_arguments": {},
            },
        ),
        invoke,
    )

    qualification = result.stage_receipts[-1]
    assert result.status == "blocked", [
        (item.stage_id, item.state, item.blockers) for item in result.stage_receipts
    ]
    assert [item.stage_id for item in result.stage_receipts] == [
        "prepare", "submit", "monitor", "collect", "parse", "qualify"
    ]
    assert "chem_compute_real_run_qualify" not in calls
    assert qualification.result_summary["reason"] == "too_few_samples"
    assert qualification.result_summary["analysis_output"]["sha256"] == xvg_sha
    assert qualification.result_summary["scientific_qualification_passed"] is False
