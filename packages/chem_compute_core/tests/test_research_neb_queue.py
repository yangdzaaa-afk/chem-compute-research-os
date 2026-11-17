from __future__ import annotations

import hashlib
import json

import pytest
import test_project_mcp_router as router_module
from chem_compute_campaign.workflow_recipe_registry import VASP_NEB_LIFECYCLE_RECIPE_ID
from chem_compute_core.workflow_envelope import NextStageHandoff, StageReceipt
from chem_compute_vasp.modeling import (
    LocalStructureSnapshot,
    NebInterpolationRequest,
    build_neb_candidate_path,
    interpolate_neb_candidates,
    review_neb_candidate_path,
)
from test_project_mcp_router import load_chem_mcp_server


@pytest.mark.parametrize("prepare_blocked", [False, True])
def test_neb_queue_restarts_from_real_review_without_replaying_same_token(
    tmp_path, monkeypatch, prepare_blocked
):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    endpoints = [LocalStructureSnapshot.from_payload(
        structure_id=f"neb-endpoint-{index}", species=["Cu"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.3 + 0.1 * index, 0.3, 0.3]],
    ) for index in range(2)]
    request = NebInterpolationRequest(
        request_id="queue-neb", initial_structure=endpoints[0], final_structure=endpoints[1],
        intermediate_image_count=1,
    )
    path = build_neb_candidate_path(request, interpolate_neb_candidates(request))
    inputs = {
        "neb_path": path.model_dump(mode="json"), "task_id": "neb-queue",
        "workdir": str(project / "task"), "backend": "remote", "target": "fixture-target",
        "remote_root": "/isolated/neb-queue", "remote_workdir": "/isolated/neb-queue/task",
        "local_bundle_dir": str(project / "inputs"), "local_dir": str(project / "collected"),
        "potential_family": "PBE", "potential_mapping": {"Cu": "Cu"},
        "kpoints_strategy": "gamma", "kpoints": [1, 1, 1], "incar_overrides": {},
        "resources": {"nodes": 1, "tasks": 1, "walltime": "00:05:00"},
        "timeout_seconds": 120, "project_lease_path": None, "lease_id": None,
        "submit_authorized": False,
        "artifact_names": ["INCAR", "neb-path.json", "00/POSCAR", "01/POSCAR", "02/POSCAR", "01/OUTCAR"],
        "qualification_arguments": {},
    }
    arguments = {
        "project_root": str(project), "research_question": "Use the selected NEB path",
        "available_resources": {"project_root": str(project)},
        "recipe_id": VASP_NEB_LIFECYCLE_RECIPE_ID, "recipe_inputs": inputs,
        "execution_backend": "queue", "execute": True,
    }
    calls = []

    def fresh_server():
        monkeypatch.setattr(router_module, "_CHEM_MCP_SERVER", None)
        server = load_chem_mcp_server()
        invoke = server.invoke_mcp_tool

        def observed(group, tool, tools, tool_arguments, **kwargs):
            calls.append((tool, tool_arguments))
            assert tool == "chem_compute_project_prepare", "No remote submit is authorized by this test"
            assert tool_arguments["neb_path"] == inputs["neb_path"]
            review = review_neb_candidate_path(path)
            identity = {name: {"sha256": "a" * 64} for name in ("INCAR", "KPOINTS", "POTCAR")}
            identity["neb-path.json"] = {"sha256": hashlib.sha256(json.dumps(
                inputs["neb_path"], sort_keys=True, separators=(",", ":")
            ).encode()).hexdigest()}
            identity.update({image["image_id"] + "/POSCAR": {"sha256": image["sha256"]} for image in review["images"]})
            return {"call_status": "ok", "payload": {
                "status": "blocked" if prepare_blocked else "planned",
                "execute_requested": True, "execution_allowed": True,
                "execution_performed": True, "files_written": True,
                "blockers": ["fixture_prepare_preflight_blocked"] if prepare_blocked else [],
                "prepare_stages": {"readback_verified": True, "input_identity": identity},
            }}

        monkeypatch.setattr(server, "invoke_mcp_tool", observed)
        return server, invoke

    server, _ = fresh_server()
    first = server.chem_compute_research_orchestrate(arguments)
    assert first["status"] == "waiting", first
    assert calls == []
    review_receipt = StageReceipt.model_validate(first["stage_receipts"][0])
    assert review_receipt.stage_id == "review" and review_receipt.integrity_passed
    assert review_receipt.backend == "local.neb-review"
    assert "unknown_backend" not in first["blockers"]
    assert review_receipt.legacy_input_hash == path.content_sha256
    assert [task["state"] for task in first["queue_tasks"]][:2] == ["completed", "ready"]

    fresh, _ = fresh_server()
    continuation = {
        "project_root": str(project), "plan_id": first["plan_id"],
        "resume_token": first["resume_token"], "execute": True,
    }
    prepared = fresh.chem_compute_research_continue(continuation)
    assert prepared["status"] == ("blocked" if prepare_blocked else "waiting"), prepared
    assert len(calls) == 1
    prepare_receipt = StageReceipt.model_validate(prepared["stage_receipts"][1])
    assert prepare_receipt.files_written is True
    assert prepare_receipt.state == ("blocked" if prepare_blocked else "completed")
    assert prepare_receipt.scheduler_accepted is False
    assert prepare_receipt.execution_completed is False
    assert prepared["status"] != "completed"
    handoff = NextStageHandoff.model_validate(prepared["next_stage_handoffs"][0])
    assert prepare_receipt.input_refs == review_receipt.output_refs == handoff.input_refs
    assert prepare_receipt.predecessor_refs == (review_receipt.receipt_ref,)
    assert "01/POSCAR" in prepare_receipt.input_identity
    assert prepared["queue_tasks"][0]["run_id"] == first["queue_tasks"][0]["run_id"]
    repeated = fresh.chem_compute_research_continue(continuation)
    assert repeated["queue_tasks"] == prepared["queue_tasks"]
    assert repeated["side_effects_executed"] is False and len(calls) == 1
    if prepare_blocked:
        assert prepare_receipt.blockers == ("fixture_prepare_preflight_blocked",)
        fresh, _ = fresh_server()
        repeated = fresh.chem_compute_research_continue(continuation)
        assert repeated["status"] == "blocked"
        assert repeated["stage_receipts"][1]["files_written"] is True
        assert len(calls) == 1
        assert all(not task.get("run_id") for task in repeated["queue_tasks"][2:])
        return
    blocked = fresh.chem_compute_research_continue({
        **continuation, "resume_token": prepared["resume_token"],
    })
    assert blocked["status"] == "blocked", blocked
    assert len(calls) == 1
    assert blocked["stage_receipts"][-1]["blockers"] == ["workflow_vasp_submit_authorization_required"]
    assert all(not task.get("run_id") for task in blocked["queue_tasks"][3:])
    assert blocked["publication_ready"] is False
