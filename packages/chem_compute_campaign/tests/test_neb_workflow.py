from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)
from chem_compute_campaign.workflow_recipe_registry import (
    VASP_NEB_LIFECYCLE_RECIPE_ID,
    WorkflowStepInvocation,
    _payload_sha256,
    default_workflow_recipe_registry,
)
from chem_compute_core.workflow_envelope import StageSpec, build_next_stage_handoff
from chem_compute_vasp.modeling import (
    LocalStructureSnapshot,
    NebInterpolationRequest,
    build_neb_candidate_path,
    interpolate_neb_candidates,
    review_neb_candidate_path,
)


def neb_inputs(tmp_path: Path, *, submit_authorized=True):
    initial = LocalStructureSnapshot.from_payload(
        structure_id="neb-initial", species=["Cu"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.3, 0.3, 0.3]],
    )
    final = LocalStructureSnapshot.from_payload(
        structure_id="neb-final", species=["Cu"],
        lattice_angstrom=initial.lattice_angstrom,
        fractional_coordinates=[[0.4, 0.3, 0.3]],
    )
    request = NebInterpolationRequest(
        request_id="neb-test", initial_structure=initial, final_structure=final,
        intermediate_image_count=1,
    )
    path = build_neb_candidate_path(request, interpolate_neb_candidates(request))
    root = tmp_path / "project"
    return {
        "neb_path": path.model_dump(mode="json"), "task_id": "neb-task",
        "workdir": str(root / "task"), "backend": "remote", "target": "fixture-target",
        "remote_root": "/isolated/neb-fixture", "remote_workdir": "/isolated/neb-fixture/task",
        "local_bundle_dir": str(root / "inputs"), "local_dir": str(root / "collected"),
        "potential_family": "PBE", "potential_mapping": {"Cu": "Cu"},
        "kpoints_strategy": "gamma", "kpoints": [1, 1, 1], "incar_overrides": {},
        "resources": {"nodes": 1, "tasks": 1, "walltime": "00:05:00"},
        "timeout_seconds": 120, "project_lease_path": None, "lease_id": None,
        "submit_authorized": submit_authorized,
        "artifact_names": ["INCAR", "neb-path.json", "00/POSCAR", "01/POSCAR", "02/POSCAR", "01/OUTCAR"],
        "qualification_arguments": {},
    }


def prepared_result(inputs):
    from chem_compute_vasp.modeling import NebCandidatePath

    path = NebCandidatePath.model_validate(inputs["neb_path"])
    images = review_neb_candidate_path(path)["images"]
    identity = {name: {"sha256": "a" * 64} for name in ("INCAR", "KPOINTS", "POTCAR")}
    identity["neb-path.json"] = {"sha256": _payload_sha256(inputs["neb_path"])}
    identity.update({image["image_id"] + "/POSCAR": {"sha256": image["sha256"]} for image in images})
    return {
        "status": "planned", "execute_requested": True, "execution_allowed": True,
        "execution_performed": True, "files_written": True, "blockers": [],
        "prepare_stages": {"readback_verified": True, "input_identity": identity},
    }


def _request(inputs, tmp_path):
    return AutonomousResearchRequest(
        research_question="Use the selected NEB path with explicit execution",
        available_resources={"project_root": str(tmp_path / "project")},
        execute_requested=True, recipe_id=VASP_NEB_LIFECYCLE_RECIPE_ID, recipe_inputs=inputs,
    )


@pytest.mark.parametrize("damage", ["endpoint_atom_count", "species_order", "image_count", "structure_hash", "path_identity"])
def test_neb_invalid_path_retains_validation_reason_in_blocked_receipt(tmp_path, damage):
    inputs = neb_inputs(tmp_path)
    path = inputs["neb_path"]
    if damage == "endpoint_atom_count":
        path["request"]["final_structure"]["species"] = []
    elif damage == "species_order":
        path["request"]["final_structure"]["species"] = ["H"]
    elif damage == "image_count":
        path["candidates"].pop()
    elif damage == "structure_hash":
        path["request"]["final_structure"]["content_sha256"] = "0" * 64
    else:
        path["content_sha256"] = "0" * 64
    result = orchestrate_autonomous_research(
        _request(inputs, tmp_path),
        lambda *_: pytest.fail("Invalid NEB path must block before tool/file/scheduler effects"),
    )
    assert result.status == "blocked"
    receipt = result.stage_receipts[0]
    assert receipt.state == "blocked" and receipt.blockers
    assert "validation error" in receipt.blockers[0].lower()
    assert all(char.isprintable() for char in receipt.blockers[0])
    assert not receipt.files_written and not receipt.scheduler_accepted


def test_neb_review_handoff_and_input_hashes_block_prepare_before_submit(tmp_path):
    inputs = neb_inputs(tmp_path)
    registry = default_workflow_recipe_registry()
    recipe = registry.recipe(VASP_NEB_LIFECYCLE_RECIPE_ID, mode="execute")
    review_stage, prepare_stage = recipe.stages[:2]
    review = registry.adapter(review_stage, mode="execute").handler(
        WorkflowStepInvocation(
            workflow_id="neb-workflow", recipe_id=recipe.recipe_id, stage=review_stage,
            attempt_id="review-attempt", arguments=inputs,
        ), lambda *_: pytest.fail("NEB review must use the real engine geometry API"),
    )
    assert review.state == "completed"
    assert review.output_collected and review.integrity_passed
    assert review.scientific_qualification_passed is False
    next_stage = StageSpec(
        workflow_id=review.workflow_id, recipe_id=recipe.recipe_id, stage_id="prepare",
        tool_name=prepare_stage.tool_name, depends_on=("review",), side_effect_level="remote_write",
    )
    handoff = build_next_stage_handoff(review, next_stage)
    invocation = WorkflowStepInvocation(
        workflow_id=review.workflow_id, recipe_id=recipe.recipe_id, stage=prepare_stage,
        attempt_id="prepare-attempt", arguments={**inputs, "neb_path_review": handoff.input_refs[0].model_dump(mode="json")},
        project_root=str(tmp_path / "project"), handoffs=(handoff,),
    )
    corrupt = {**invocation.arguments["neb_path_review"], "sha256": "f" * 64}
    invalid = registry.adapter(prepare_stage, mode="execute").handler(
        replace(invocation, arguments={**invocation.arguments, "neb_path_review": corrupt}),
        lambda *_: pytest.fail("A mismatched typed review must not prepare inputs"),
    )
    assert invalid.state == "blocked"
    assert invalid.blockers == ("workflow_neb_path_review_handoff_mismatch",)
    prepared = registry.adapter(prepare_stage, mode="execute").handler(
        invocation, lambda *_: prepared_result(inputs)
    )
    assert prepared.state == "completed"


@pytest.mark.parametrize("changed_file", ["neb-path.json", "01/POSCAR"])
def test_neb_prepared_file_hash_mismatch_never_unlocks_submit(tmp_path, changed_file):
    inputs = neb_inputs(tmp_path)
    calls = []

    def invoke(tool, arguments):
        calls.append((tool, arguments))
        assert tool == "chem_compute_project_prepare"
        result = prepared_result(inputs)
        result["prepare_stages"]["input_identity"][changed_file]["sha256"] = "f" * 64
        return result

    result = orchestrate_autonomous_research(_request(inputs, tmp_path), invoke)
    assert result.status == "blocked", result.model_dump(mode="json")
    assert [receipt.stage_id for receipt in result.stage_receipts] == ["review", "prepare"]
    assert result.stage_receipts[-1].blockers == ("workflow_neb_prepare_readback_unverified",)
    assert len(calls) == 1


def test_neb_submit_without_scheduler_acceptance_never_completes(tmp_path):
    calls = []
    inputs = neb_inputs(tmp_path)

    def invoke(tool, _arguments):
        calls.append(tool)
        if tool == "chem_compute_project_prepare":
            return prepared_result(inputs)
        assert tool == "chem_compute_project_submit"
        return {"status": "completed", "submit_executed": False, "job_id": "123"}

    result = orchestrate_autonomous_research(_request(inputs, tmp_path), invoke)
    assert result.status == "blocked"
    assert calls == ["chem_compute_project_prepare", "chem_compute_project_submit"]
    receipt = result.stage_receipts[-1]
    assert receipt.stage_id == "submit" and receipt.state == "blocked"
    assert receipt.blockers == ("workflow_vasp_scheduler_acceptance_unverified",)
    assert receipt.scheduler_accepted is False
    assert receipt.execution_completed is False


@pytest.mark.parametrize("relative_local_dir", [False, True])
@pytest.mark.parametrize("collected_input_mutation", [None, "neb-path.json", "01/POSCAR"])
def test_neb_lifecycle_preserves_images_and_scheduler_attempt_to_honest_qualification(
    tmp_path, collected_input_mutation, relative_local_dir
):
    inputs = neb_inputs(tmp_path)
    calls = []
    local = Path(inputs["local_dir"])
    local.mkdir(parents=True)
    if relative_local_dir:
        inputs["local_dir"] = "collected"
    artifacts = []
    from chem_compute_vasp.modeling import NebCandidatePath

    images = review_neb_candidate_path(NebCandidatePath.model_validate(inputs["neb_path"]))["images"]
    contents = {image["image_id"] + "/POSCAR": image["poscar_content"] for image in images}
    contents["neb-path.json"] = json.dumps(inputs["neb_path"], sort_keys=True, separators=(",", ":"))
    contents["INCAR"] = "IMAGES = 1\n"
    if collected_input_mutation:
        contents[collected_input_mutation] += "changed after preparation\n"
    for name in inputs["artifact_names"]:
        path = local / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents.get(name, "declared output fixture: " + name))
        artifacts.append({"name": name, "local_path": str(path), "local_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})

    def invoke(tool, arguments):
        calls.append((tool, arguments))
        if tool == "chem_compute_project_prepare":
            assert arguments["neb_path"] == inputs["neb_path"]
            assert arguments["task_family"] == "neb"
            return prepared_result(inputs)
        if tool == "chem_compute_project_submit":
            assert set(arguments["expected_input_identity"]) == set(prepared_result(inputs)["prepare_stages"]["input_identity"])
            return {"status": "submitted", "submit_executed": True, "job_id": "123", "execution_performed": True}
        if tool == "chem_compute_project_status":
            running = sum(name == tool for name, _ in calls) == 1
            return {"status": "running" if running else "completed", "job_id": "123",
                    "status_evidence_complete": True, "scheduler_terminal_confirmed": not running}
        if tool == "chem_compute_project_collect":
            assert arguments["local_dir"] == str(local)
            assert arguments["artifact_names"] == inputs["artifact_names"]
            assert arguments["task_family"] == "neb"
            return {"status": "collected", "collect_executed": True,
                    "vasp_collection": {"collection_status": "completed", "artifacts": artifacts}}
        if tool == "chem_compute_project_analyze":
            assert arguments["local_dir"] == str(local)
            assert arguments["analysis_kind"] == "neb"
            return {"status": "ok", "output_origin": "collected", "analysis_result": {"status": "parsed"},
                    "output_identity": {item["name"]: {"sha256": item["local_sha256"]} for item in artifacts}}
        assert tool == "chem_compute_real_run_qualify"
        assert arguments["workdir"] == str(local)
        return {"status": "BLOCK", "qualification_blockers": ["neb_endpoint_energy_evidence_missing"]}

    request = _request(inputs, tmp_path)
    preview = orchestrate_autonomous_research(request.model_copy(update={"execute_requested": False}), invoke)
    assert preview.status == "planned" and calls == []
    unauthorized = orchestrate_autonomous_research(
        request.model_copy(update={"recipe_inputs": {**inputs, "submit_authorized": False}}), invoke
    )
    assert unauthorized.status == "blocked", unauthorized.model_dump(mode="json")
    assert [name for name, _ in calls] == ["chem_compute_project_prepare"]
    assert unauthorized.stage_receipts[-1].blockers == ("workflow_vasp_submit_authorization_required",)
    calls.clear()
    first = orchestrate_autonomous_research(request, invoke)
    assert first.status == "waiting"
    monitor_attempt = first.stage_receipts[-1].attempt_id
    final = continue_autonomous_research(request, first, invoke)
    assert final.status == "blocked"
    if collected_input_mutation:
        assert [item.stage_id for item in final.stage_receipts] == ["review", "prepare", "submit", "monitor", "collect"]
        assert final.stage_receipts[-1].blockers == ("workflow_neb_collected_path_input_hash_mismatch",)
        assert not any(name == "chem_compute_project_analyze" for name, _ in calls)
        return
    assert [item.stage_id for item in final.stage_receipts] == ["review", "prepare", "submit", "monitor", "collect", "parse", "qualify"]
    assert [name for name, _ in calls].count("chem_compute_project_submit") == 1
    assert next(item for item in final.stage_receipts if item.stage_id == "monitor").attempt_id == monitor_attempt
    assert final.stage_receipts[-2].output_parsed is True
    assert final.stage_receipts[-1].scientific_qualification_passed is False
    assert final.stage_receipts[-1].blockers == ("neb_endpoint_energy_evidence_missing",)
    assert all(receipt.claim_release_allowed is False for receipt in final.stage_receipts)
