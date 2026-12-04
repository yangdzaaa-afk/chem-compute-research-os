from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.workflow_recipe_registry import (
    GAUSSIAN_LIFECYCLE_RECIPE_ID,
    MD_GROMACS_LIFECYCLE_RECIPE_ID,
)
from chem_compute_core.workflow_envelope import NextStageHandoff, StageReceipt


def molecular_inputs(project, engine):
    request = {
        "task_id": "molecular-task", "task_family": "sp" if engine == "gaussian" else "md",
        "workdir": str(project / "task"), "target": "fixture-target",
        "remote_root": "/isolated/molecular", "remote_workdir": "/isolated/molecular/task",
        "local_dir": str(project / "collected"),
        "resources": {"nodes": 1, "ntasks": 1, "walltime": "00:05:00"},
    }
    if engine == "gaussian":
        request.update(input_file="water.gjf", artifact_names=["water.log"])
    else:
        request.update(
            tpr_path="md.tpr", artifact_names=["md.edr", "md.log"],
            analysis_dir=str(project / "analysis"), analysis_kind="energy",
            analysis_source_path="md.edr", analysis_selection="Potential",
            analysis_output_name="potential.xvg",
        )
        request["resources"] = {"nodes": 1, "cpus_per_task": 1, "walltime": "00:05:00"}
    return {"request": request, "submit_authorized": True, "qualification_arguments": {}}


@pytest.mark.parametrize("engine", ["gaussian", "md"])
@pytest.mark.parametrize("terminal,tamper,qualification_pass", [
    ("completed", None, False), ("failed", None, False), ("cancelled", None, False), ("unknown", None, False),
    ("completed", "parse", False), ("completed", "qualify", False), ("completed", None, True),
])
def test_molecular_queue_restart_lineage_waiting_and_terminal_states(tmp_path, monkeypatch, engine, terminal, tamper, qualification_pass):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    inputs = molecular_inputs(project, engine)
    request = inputs["request"]
    recipe = GAUSSIAN_LIFECYCLE_RECIPE_ID if engine == "gaussian" else MD_GROMACS_LIFECYCLE_RECIPE_ID
    name = "water.gjf" if engine == "gaussian" else "md.tpr"
    identity = {name: {"sha256": "a" * 64}}
    calls = []
    statuses = iter(["running", terminal])
    artifacts = {}

    def fresh_server():

        server = load_chem_mcp_server()

        def observed(group, tool, tools, arguments, **kwargs):
            from jsonschema import validate

            validate(arguments, tools[tool].input_schema)
            calls.append((tool, arguments))
            payload = {"status": "ok", "blockers": []}
            if tool.endswith("_prepare"):
                payload.update(status="planned", execution_allowed=True,
                               input_identity=identity, execution_performed=engine == "gaussian")
            elif tool.endswith("_submit"):
                assert arguments["expected_input_identity"] == identity
                payload.update(job_id="1234", submit_executed=True)
            elif tool.endswith("_status"):
                assert arguments["job_ids"] == ["1234"]
                state = next(statuses)
                payload.update(status=state, job_id="1234", status_evidence_complete=state != "unknown",
                               scheduler_terminal_confirmed=state in {"completed", "failed", "cancelled"})
                if engine == "md":
                    # The GROMACS facade exposes call success separately from
                    # the scheduler lifecycle, as observed by public MCP.
                    payload.update(status="ok", details={"scheduler": {"status": state, "job_id": "1234"}})
            elif tool.endswith("_collect"):
                directory = Path(request["local_dir"])
                directory.mkdir()
                for output in request["artifact_names"]:
                    data = (output + " fixture\n").encode()
                    (directory / output).write_bytes(data)
                    artifacts[output] = {"sha256": hashlib.sha256(data).hexdigest()}
                payload.update(status="collected", collect_executed=True,
                               output_identity=artifacts, output_origin="collected")
            elif tool.endswith("_analyze"):
                payload.update(output_identity=artifacts, output_parsed=True)
                if engine == "md":
                    from chem_compute_md.sampling_diagnostics import sampling_diagnostics

                    assert arguments["local_dir"] == request["analysis_dir"]
                    payload["analysis_input_identity"] = {"source": artifacts["md.edr"]}
                    analysis_directory = Path(request["analysis_dir"])
                    analysis_directory.mkdir()
                    curve = b'@ xaxis label "Time (ps)"\n@ yaxis label "Potential (kJ/mol)"\n0 -1\n1 -2\n'
                    (analysis_directory / request["analysis_output_name"]).write_bytes(curve)
                    curve_sha256 = hashlib.sha256(curve).hexdigest()
                    payload.update(
                        output_origin="collected",
                        output_identity={request["analysis_output_name"]: {"sha256": curve_sha256}},
                        analysis_result={
                            "plot_data": {"row_count": 2},
                            "sampling_diagnostics": sampling_diagnostics(
                                [[0.0, -1.0], [1.0, -2.0]], sample_count=2,
                                source_sha256=curve_sha256,
                                metadata={"xaxis": "Time (ps)", "yaxis": "Potential (kJ/mol)"},
                                legends={0: "Potential"},
                            ),
                        },
                    )
                else:
                    assert arguments["backend"] == "local"
            elif tool.endswith("_qualify"):
                payload.update(status="PASS" if qualification_pass else "BLOCK",
                               blockers=[] if qualification_pass else ["qualification_evidence_missing"])
            else:
                pytest.fail(tool)
            return {"call_status": "ok", "payload": payload}

        monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", observed)
        return server

    arguments = {
        "project_root": str(project), "research_question": "Run a bounded molecular lifecycle",
        "available_resources": {"project_root": str(project)},
        "recipe_id": recipe, "recipe_inputs": inputs, "execution_backend": "queue",
    }
    server = fresh_server()
    preview = server.chem_compute_research_orchestrate({**arguments, "execute": False})
    assert preview["status"] == "planned" and not calls, preview
    assert not list(project.rglob("*.sqlite*"))
    result = server.chem_compute_research_orchestrate({**arguments, "execute": True})
    assert result["status"] == "waiting", result
    for _ in range(9):
        if result["status"] in {"blocked", "failed", "cancelled", "completed"}:
            break
        previous = result
        prior_stage = "collect" if tamper == "parse" else "parse"
        if tamper and result["stage_receipts"][-1]["stage_id"] == prior_stage:
            (Path(request["local_dir"]) / request["artifact_names"][0]).write_text("changed after collection")
        continuation = {"project_root": str(project), "plan_id": result["plan_id"],
                        "resume_token": result["resume_token"], "execute": True}
        result = fresh_server().chem_compute_research_continue(continuation)
        count = len(calls)
        repeated = fresh_server().chem_compute_research_continue(continuation)
        assert len(calls) == count
        assert repeated["side_effects_executed"] is False
        assert repeated["queue_tasks"] == result["queue_tasks"]
        assert result["plan_id"] == previous["plan_id"]
    assert result["status"] in {"blocked", "failed", "cancelled", "completed"}, result
    receipts = [StageReceipt.model_validate(r) for r in result["stage_receipts"]]
    assert sum(tool.endswith("_submit") for tool, _ in calls) == 1
    assert sum(tool.endswith("_status") for tool, _ in calls) == 2
    for raw in result["next_stage_handoffs"]:
        handoff = NextStageHandoff.model_validate(raw)
        predecessor = next(r for r in receipts if r.receipt_ref in handoff.predecessor_refs)
        following = next((r for r in receipts if r.stage_id == handoff.next_stage), None)
        if following is None:
            continue
        assert predecessor.output_refs == handoff.input_refs
        assert set(handoff.input_refs).issubset(set(following.input_refs))
    if tamper:
        assert receipts[-1].stage_id == tamper and receipts[-1].state == "blocked"
        assert "workflow_molecular_collected_hash_mismatch" in receipts[-1].blockers
        suffix = "_analyze" if tamper == "parse" else "_qualify"
        assert not any(tool.endswith(suffix) for tool, _ in calls)
    elif terminal == "completed":
        assert [r.stage_id for r in receipts] == ["prepare", "submit", "monitor", "collect", "parse", "qualify"], result.get("blockers")
        assert receipts[-2].output_parsed is True
        assert receipts[-1].state == (
            "completed" if qualification_pass and engine == "gaussian" else "blocked"
        )
        if engine == "md":
            assert receipts[-1].blockers == ("md_sampling_qualification_not_evaluated",)
            assert not any(tool.endswith("_qualify") for tool, _ in calls)
            assert receipts[-1].result_summary["status"] == "not_evaluated"
            assert receipts[-1].result_summary["scientific_qualification_passed"] is False
            assert receipts[-1].result_summary["claim_release_allowed"] is False
            assert receipts[-1].result_summary["publication_ready"] is False
        assert receipts[-1].output_refs[0].ref_id == "molecular-qualification-observation:" + engine
        assert receipts[-1].scientific_qualification_passed is False
    else:
        assert [r.stage_id for r in receipts] == (
            ["prepare", "submit"] if terminal == "unknown" else ["prepare", "submit", "monitor"]
        )
        assert not any(tool.endswith(("_collect", "_analyze", "_qualify")) for tool, _ in calls)
    assert result["publication_ready"] is False


@pytest.mark.parametrize("engine", ["gaussian", "md"])
def test_molecular_submission_requires_explicit_authorization(tmp_path, monkeypatch, engine):
    from chem_compute_campaign.molecular_workflow import _advance
    from chem_compute_campaign.workflow_recipe_registry import (
        WorkflowStepInvocation,
        default_workflow_recipe_registry,
    )

    project = tmp_path / "project"
    inputs = molecular_inputs(project, engine)
    inputs["submit_authorized"] = False
    recipe_id = GAUSSIAN_LIFECYCLE_RECIPE_ID if engine == "gaussian" else MD_GROMACS_LIFECYCLE_RECIPE_ID
    recipe = default_workflow_recipe_registry().recipe(recipe_id, mode="execute")
    first = _advance(WorkflowStepInvocation(
        workflow_id="test", recipe_id=recipe_id, stage=recipe.stages[0], attempt_id="prepare",
        arguments=inputs, project_root=str(project),
    ), lambda *_: {"status": "planned", "blockers": [], "execution_allowed": True,
                  "input_identity": {"water.gjf" if engine == "gaussian" else "md.tpr": {"sha256": "a" * 64}}})
    from chem_compute_core.workflow_envelope import StageSpec, build_next_stage_handoff

    stage = recipe.stages[1]
    handoff = build_next_stage_handoff(first, StageSpec(
        workflow_id="test", recipe_id=recipe_id, stage_id="submit", tool_name=stage.tool_name,
        depends_on=("prepare",), side_effect_level="remote_write",
    ))
    receipt = _advance(WorkflowStepInvocation(
        workflow_id="test", recipe_id=recipe_id, stage=stage, attempt_id="submit",
        arguments={**inputs, "expected_input_identity": first.input_identity,
                   "prepared_input": first.output_refs[0].model_dump(mode="json")},
        project_root=str(project), handoffs=(handoff,),
    ), lambda *_: pytest.fail("unauthorized submission"))
    assert receipt.state == "blocked"
    assert receipt.blockers == ("workflow_molecular_submit_authorization_required",)
