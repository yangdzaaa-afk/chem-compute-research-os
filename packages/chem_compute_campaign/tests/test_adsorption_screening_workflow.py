from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest
from chem_compute_campaign.adsorption_screening_workflow import RECIPE_ID
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)
from chem_compute_campaign.workflow_recipe_registry import default_workflow_recipe_registry
from chem_compute_ml.mlip_comparison import mlip_compare_model_agreement
from chem_compute_vasp.modeling import (
    CandidateManifestEntry,
    CandidateStructureManifest,
    LocalStructureSnapshot,
    StructureScreeningRequest,
    build_vasp_candidate_prepare_preview,
    screening_output_ref,
)
from chem_compute_vasp.modeling.screening import build_candidate_screening_receipt


def workflow_inputs(tmp_path):
    entries = []
    for index in range(2):
        structure = LocalStructureSnapshot.from_payload(
            structure_id=f"candidate-{index}", species=["Cu", "O"],
            lattice_angstrom=[[10, 0, 0], [0, 10, 0], [0, 0, 24]],
            fractional_coordinates=[[.3, .3, .3], [.3 + .02 * index, .3, .4]], constraints=[[0]],
        )
        entries.append(CandidateManifestEntry(candidate_id=f"candidate-{index}",
            source_ref=f"fixture:adsorption/candidate:candidate-{index}",
            structure_sha256=structure.content_sha256, structure=structure))
    manifest = CandidateStructureManifest.issue(manifest_id="adsorption-fixture", source_kind="fixture",
                                               source_ref="fixture:adsorption", candidates=entries)
    return {
        "group": {"comparison_group": "Cu111-O", "manifest": manifest.model_dump(mode="json")},
        "models": [{"id": model, "local_mlip": {"model_id": model, "weights_path": f"/models/{model}",
                     "weights_sha256": ("a" if index == 0 else "b") * 64, "device": "cpu",
                     "python_environment": f"runtime-{index}"}} for index, model in enumerate(("chgnet", "mattersim"))],
        "relaxation": {"optimizer_id": "FIRE", "fmax_ev_per_angstrom": .2, "max_steps": 5},
        "selection": {"initial_top_k": 2, "final_top_k": 1},
        "execution": {"task_id": "adsorption-cu-o", "task_family": "adsorption", "workdir": str(tmp_path / "local"),
            "backend": "remote", "target": "cluster", "remote_root": "/project", "remote_workdir": "/project/cu-o",
            "local_bundle_dir": str(tmp_path / "inputs"), "local_dir": str(tmp_path / "collected"),
            "resources": {"nodes": 1, "ntasks": 1, "walltime": "00:05:00"}, "timeout_seconds": 60,
            "submit_authorized": True, "artifact_names": ["OUTCAR"], "analysis_kind": "output", "qualification_arguments": {},
            "jobsub": {"software": "vasp-cpu", "version": "fixture", "variant": "std"},
            "adsorption_scientific_policy": {"version": "project-rules-v1"}},
    }


def fake_scoring(arguments):
    request = StructureScreeningRequest.model_validate({key: value for key, value in arguments.items() if key != "project_root"})
    scores, metadata = {}, {}
    for index, entry in enumerate(request.manifest.candidates):
        scores[entry.candidate_id] = float(index)
        forces = ((0., 0., 0.),) * len(entry.structure.species)
        metadata[entry.candidate_id] = {
            "forces_ev_per_angstrom": forces, "force_max_ev_per_angstrom": 0.,
            "forces_sha256": hashlib.sha256(json.dumps(forces, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        }
        if request.local_mlip.optimizer_id != "none":
            coordinates = [list(row) for row in entry.structure.fractional_coordinates]
            coordinates[-1][2] -= .005 if request.local_mlip.model_id == "chgnet" else .01
            optimized = entry.structure.model_copy(update={"fractional_coordinates": coordinates})
            metadata[entry.candidate_id].update(optimized_structure=optimized, optimizer_id="FIRE",
                                               optimizer_converged=True, optimizer_steps=3)
    receipt = build_candidate_screening_receipt(request, score_values=scores, score_metadata=metadata,
                                               backend_version="fixture-model-v1", now=datetime.now(UTC))
    preview = build_vasp_candidate_prepare_preview(manifest=request.manifest, receipt=receipt, output_ref=screening_output_ref(receipt))
    return {"status": "ok", "local_backend_executed": True, "vasp_prepare_preview": preview.model_dump(mode="json"),
            "model_provenance": {"python_environment": request.local_mlip.python_environment, "weights_sha256": request.local_mlip.weights_sha256}}


@pytest.mark.parametrize("frozen", [False, True])
def test_multimodel_relax_rescore_selection_and_submit_reuse_completed_checkpoints(tmp_path, monkeypatch, frozen):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    inputs = workflow_inputs(tmp_path)
    if frozen:
        template = {"version": "teacher-v1"}
        for name, data in {"INCAR": b"ENCUT = 450\r\n# teacher bytes\r\n", "KPOINTS": b"Gamma\n0\nGamma\n1 1 1\n0 0 0\n"}.items():
            path = tmp_path / ("teacher-" + name)
            path.write_bytes(data)
            template[name] = {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}
        inputs["execution"]["frozen_input_template"] = template
    counts = Counter()
    selected = {}
    artifact = tmp_path / "collected" / "OUTCAR"
    artifact.parent.mkdir()
    artifact.write_bytes(b"verified VASP output fixture\n")
    artifact_hash = hashlib.sha256(artifact.read_bytes()).hexdigest()

    def invoke(tool, args):
        counts[tool] += 1
        if tool == "chem_compute_project_structure_screen":
            return fake_scoring(args)
        if tool == "chem_compute_call_tool":
            assert args["tool"] == "mlip_compare_model_agreement"
            assert {row["comparison_group"] for row in args["arguments"]["result_rows"]} == {"Cu111-O"}
            return mlip_compare_model_agreement(args["arguments"])
        if tool == "chem_compute_project_prepare":
            selected.update(args)
            if frozen:
                assert "input_bundle_arguments" not in args
                for name in ("INCAR", "KPOINTS"):
                    assert (Path(args["local_bundle_dir"]) / name).read_bytes() == Path(template[name]["path"]).read_bytes()
                    assert args["expected_input_identity"][name]["sha256"] == template[name]["sha256"]
            payload = args["candidate_source"]
            return {"status": "planned", "execute_requested": True, "execution_allowed": True,
                    "execution_performed": True, "files_written": True, "blockers": [],
                    "prepare_stages": {"readback_verified": True, "input_identity": {
                        "POSCAR": {"sha256": payload["poscar_sha256"]},
                        "INCAR": {"sha256": template["INCAR"]["sha256"] if frozen else "c" * 64},
                        "KPOINTS": {"sha256": template["KPOINTS"]["sha256"] if frozen else "d" * 64},
                        "POTCAR": {"sha256": "e" * 64, "bytes": 100},
                        "candidate-source.json": {"sha256": hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()},
                    }}}
        if tool == "chem_compute_project_submit":
            assert args["adsorption_scientific_policy"] == inputs["execution"]["adsorption_scientific_policy"]
            assert args["jobsub"] == inputs["execution"]["jobsub"]
            assert args["expected_input_identity"]["POSCAR"]["sha256"] == selected["candidate_source"]["poscar_sha256"]
            return {"status": "submitted", "submit_executed": True, "execution_performed": True, "job_id": "123"}
        if tool == "chem_compute_project_status":
            if counts[tool] > 2:
                return {"status": "completed", "job_id": "123", "status_evidence_complete": True,
                        "scheduler_terminal_confirmed": True, "scheduler": {"job_id": "123", "state": "COMPLETED"}}
            return {"status": "running", "job_id": "123", "status_evidence_complete": True,
                    "scheduler": {"job_id": "123", "state": "RUNNING"}}
        if tool == "chem_compute_project_collect":
            return {"status": "collected", "execution_performed": True, "vasp_collection": {
                "collection_status": "completed", "artifacts": [{"name": "OUTCAR", "local_path": str(artifact), "local_sha256": artifact_hash}]}}
        if tool == "chem_compute_project_analyze":
            assert args["backend"] == "remote"
            return {"status": "ok", "analysis_result": {"free_energy_ev": -1.0},
                    "output_identity": {"OUTCAR": {"sha256": artifact_hash}}, "output_origin": "collected"}
        if tool == "chem_compute_real_run_qualify":
            return {"status": "REVIEW", "target_call_status": "ok", "qualification_status": "REVIEW",
                    "qualification_gate_status": "REVIEW", "qualification_blockers": ["independent_qualification_pending"],
                    "result_qualification_is_scientific_success": False}
        raise AssertionError(tool)

    registry = default_workflow_recipe_registry()
    request = AutonomousResearchRequest(research_question="Screen Cu111-O with two models", available_resources={"project_root": str(tmp_path)},
                                        execute_requested=True, recipe_id=RECIPE_ID, recipe_inputs=inputs)
    first = orchestrate_autonomous_research(request, invoke, recipe_registry=registry)
    assert first.status == "waiting", first.model_dump(mode="json")
    assert counts["chem_compute_project_structure_screen"] == 6
    assert counts["chem_compute_call_tool"] == 2
    assert counts["chem_compute_project_prepare"] == counts["chem_compute_project_submit"] == 1
    records = list((tmp_path / "evidence").rglob("select.json"))
    assert len(records) == 1
    selection = json.loads(records[0].read_text())
    assert len(selection["relaxation_lineage"]) == 4
    assert selected["candidate_source"]["candidate_id"] == selection["selected_candidate_id"]
    assert "-relax-" in selection["selected_candidate_id"]
    final_z = selection["candidate_prepare_preview"]["selected_candidates"][0]["structure"]["fractional_coordinates"][-1][2]
    assert final_z in {.395, .39}
    resumed = continue_autonomous_research(request, first, invoke, recipe_registry=registry)
    assert resumed.status == "waiting"
    assert counts["chem_compute_project_structure_screen"] == 6
    assert counts["chem_compute_project_submit"] == 1
    final = continue_autonomous_research(request, resumed, invoke, recipe_registry=registry)
    assert final.status == "blocked", final
    assert final.stage_receipts[-1].stage_id == "qualify"
    assert final.stage_receipts[-1].scientific_qualification_passed is False
    assert counts["chem_compute_project_structure_screen"] == 6
    assert counts["chem_compute_project_submit"] == 1
    assert counts["chem_compute_project_collect"] == counts["chem_compute_project_analyze"] == 1


def test_changed_teacher_template_blocks_before_prepare(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    inputs = workflow_inputs(tmp_path)
    path = tmp_path / "teacher-INCAR"
    path.write_bytes(b"changed teacher template\r\n")
    inputs["execution"]["frozen_input_template"] = {
        "version": "teacher-v1", "INCAR": {"path": str(path), "sha256": "0" * 64},
        "KPOINTS": {"path": str(path), "sha256": "0" * 64},
    }
    calls = []

    def invoke(tool, args):
        calls.append(tool)
        if tool == "chem_compute_project_structure_screen":
            return fake_scoring(args)
        if tool == "chem_compute_call_tool":
            return mlip_compare_model_agreement(args["arguments"])
        raise AssertionError("template drift must block before prepare")

    result = orchestrate_autonomous_research(AutonomousResearchRequest(
        research_question="Frozen template drift", available_resources={"project_root": str(tmp_path)},
        execute_requested=True, recipe_id=RECIPE_ID, recipe_inputs=inputs), invoke,
        recipe_registry=default_workflow_recipe_registry())
    assert result.status == "blocked", result
    assert "adsorption_frozen_template_hash_changed:INCAR" in result.stage_receipts[-1].blockers
    assert "chem_compute_project_prepare" not in calls


def test_model_failure_blocks_its_group_before_prepare_or_submit(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    inputs = workflow_inputs(tmp_path)
    calls = []

    def invoke(tool, args):
        calls.append(tool)
        if args["local_mlip"]["model_id"] == "mattersim":
            return {"status": "blocked", "blockers": ["weights_unavailable"]}
        return fake_scoring(args)

    result = orchestrate_autonomous_research(AutonomousResearchRequest(
        research_question="One group fails", available_resources={"project_root": str(tmp_path)},
        execute_requested=True, recipe_id=RECIPE_ID, recipe_inputs=inputs), invoke,
        recipe_registry=default_workflow_recipe_registry())
    assert result.status == "blocked", result
    assert calls == ["chem_compute_project_structure_screen"] * 2
    assert "weights_unavailable" in result.stage_receipts[-1].blockers[0]


def test_group_models_and_bounded_relaxation_are_validated_before_execution(tmp_path):
    inputs = workflow_inputs(tmp_path)
    inputs["models"] = inputs["models"][:1]
    with pytest.raises(ValueError, match="two_to_eight"):
        default_workflow_recipe_registry().recipe(RECIPE_ID, mode="execute", inputs=inputs)
