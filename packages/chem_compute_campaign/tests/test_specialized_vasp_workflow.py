"""Exercise real generators, pymatgen XML reading, analyzers and finite adapters."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError

import numpy as np
import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    continue_autonomous_research,
    orchestrate_autonomous_research,
)
from chem_compute_campaign.workflow_recipe_registry import default_workflow_recipe_registry
from chem_compute_vasp.modeling import LocalStructureSnapshot
from chem_compute_vasp.modeling.specialized import (
    build_specialized_series,
    read_specialized_observation,
)


def inputs_for(tmp_path, kind):
    source = LocalStructureSnapshot.from_payload(
        structure_id="si-series", species=["Si", "Si"],
        lattice_angstrom=(np.eye(3) * 5.43).tolist(),
        fractional_coordinates=[[0, 0, 0], [0.25, 0.25, 0.25]],
    ).model_dump(mode="json")
    modeling = {"request_id": "series-test", "source_structure": source}
    parameters = {"policy": "static-specialized-series.v1"}
    if kind == "phonon":
        modeling.update(supercell_matrix=np.eye(3, dtype=int).tolist(), displacement_distance_angstrom=0.01)
        parameters.update(mesh=[1, 1, 1], temperatures_k=[0, 300], cutoff_frequency_cm1=1e-4)
    elif kind == "elastic":
        deformations = []
        for i, j in ((0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)):
            array = np.eye(3)
            array[i, j] += 0.005
            if i != j:
                array[j, i] += 0.005
            deformations.append(array.tolist())
        modeling["strain_matrices"] = deformations
    else:
        modeling.update(defect_kind="vacancy", target_species="Si", charge_states=[0], max_candidates=1)
        parameters.update(chemical_potentials_ev={"Si": -5.0}, chemical_potential_set_ref="user:Si-mu-v1",
                          reference_structures={"Si": source})
    return {"modeling_request": modeling, "analysis_parameters": parameters, "execution": {
        "task_id": "specialized-test", "backend": "remote", "target": "fixture-target",
        "remote_root": "/isolated/series", "remote_workdir": "/isolated/series/run",
        "workdir": str(tmp_path / "work"), "local_bundle_dir": str(tmp_path / "inputs"),
        "local_dir": str(tmp_path / "outputs"), "submit_authorized": True,
        "resources": {"nodes": 1, "ntasks": 1, "walltime": "00:02:00"},
        "potential_family": "PBE", "potential_mapping": {"Si": "Si"},
        "kpoints_strategy": "gamma", "kpoints": [1, 1, 1],
        "incar_overrides": {"NSW": 0, "IBRION": -1, "ISIF": 2},
    }}


def xml_for(entry, *, final_damage=None):
    snapshot = entry["structure"]

    def structure(name=""):
        basis = "".join("<v>" + " ".join(map(str, row)) + "</v>" for row in snapshot["lattice_angstrom"])
        positions = "".join("<v>" + " ".join(map(str, row)) + "</v>" for row in snapshot["fractional_coordinates"])
        return f'<structure name="{name}"><crystal><varray name="basis">{basis}</varray></crystal><varray name="positions">{positions}</varray></structure>'

    atoms = "".join(f"<rc><c>{s}</c><c>1</c></rc>" for s in snapshot["species"])
    force = '<varray name="forces">' + "<v>0.1 0.2 0.3</v>" * len(snapshot["species"]) + "</varray>"
    stress = '<varray name="stress"><v>10 4 5</v><v>4 20 6</v><v>5 6 30</v></varray>'
    energy = '<energy><i name="e_0_energy">-10</i><i name="e_fr_energy">-10</i><i name="e_wo_entrp">-10</i></energy>'
    step = "<calculation><scstep>" + energy + "</scstep>" + energy + structure() + force + stress + "</calculation>"
    last = step.replace("0.1 0.2 0.3", "0.4 0.5 0.6").replace(">-10<", ">-12<")
    if final_damage == "forces":
        last = last.replace(force.replace("0.1 0.2 0.3", "0.4 0.5 0.6"), "")
    elif final_damage == "stress":
        last = last.replace(stress, "")
    elif final_damage == "unit":
        last = last.replace('name="stress"', 'name="stress" unit="GPa"')
    elif final_damage == "partial":
        last = last[:-10]
    return ('<modeling><generator><i name="version" type="string">6.test</i></generator>'
            '<incar/><parameters><i name="NSW" type="int">0</i><i name="IBRION" type="int">-1</i>'
            '<i name="NELM" type="int">60</i></parameters>'
            f'<atominfo><array name="atoms"><set>{atoms}</set></array></atominfo>'
            + structure("initialpos") + step + last + structure("finalpos") + '</modeling>')


def write_outputs(directory, entry, damage=None):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "POSCAR").write_text(entry["poscar"])
    (directory / "CONTCAR").write_text(entry["poscar"])
    (directory / "OUTCAR").write_text("vasp.6.test\nGeneral timing and accounting informations\n")
    (directory / "vasprun.xml").write_text(xml_for(entry, final_damage=damage))


@pytest.mark.parametrize("kind", ["phonon", "elastic", "defect"])
def test_final_step_observation_uses_real_pymatgen_and_explicit_units(tmp_path, kind):
    inputs = inputs_for(tmp_path, kind)
    entry = build_specialized_series(kind, inputs["modeling_request"], inputs["analysis_parameters"])[0]
    write_outputs(tmp_path, entry)
    observed = read_specialized_observation(str(tmp_path), entry)
    assert observed["final_step_index"] == 1
    assert observed["forces"][0] == [0.4, 0.5, 0.6]
    assert observed["stress"][0] == [-1, -0.4, -0.5]
    assert observed["energy_ev"] == -12
    assert observed["structure_sha256"] == entry["structure"]["content_sha256"]


@pytest.mark.parametrize("damage", ["forces", "stress", "partial", "unit", "geometry", "order", "incomplete"])
def test_missing_or_mismatched_final_output_never_borrows_prior_step(tmp_path, damage):
    inputs = inputs_for(tmp_path, "phonon")
    entry = build_specialized_series("phonon", inputs["modeling_request"], inputs["analysis_parameters"])[0]
    write_outputs(tmp_path, entry, damage)
    if damage == "geometry":
        (tmp_path / "POSCAR").write_text(entry["poscar"].replace("5.4300000000000006", "5.9300000000000006"))
        # Ensure a real mismatch regardless of writer precision.
        from pymatgen.io.vasp import Poscar
        structure = Poscar.from_file(tmp_path / "POSCAR", check_for_potcar=False).structure
        structure.translate_sites([0], [0.1, 0, 0])
        (tmp_path / "POSCAR").write_text(str(Poscar(structure)))
    elif damage == "order":
        (tmp_path / "vasprun.xml").write_text(xml_for(entry).replace("<c>Si</c>", "<c>C</c>", 1))
    elif damage == "incomplete":
        (tmp_path / "OUTCAR").write_text("vasp.6.test\n")
    with pytest.raises((ValueError, ParseError)):
        read_specialized_observation(str(tmp_path), entry)


@pytest.mark.parametrize("kind", ["phonon", "elastic", "defect"])
@pytest.mark.parametrize("terminal", ["completed", "failed", "cancelled", "unknown"])
def test_finite_series_real_generators_to_analysis_with_wait_and_resume(tmp_path, kind, terminal):
    from chem_compute_vasp.modeling import (
        DefectFormationEnergyRequest,
        ElasticAnalysisRequest,
        PhononAnalysisRequest,
        analyze_elastic_stress_strain,
        analyze_phonon_force_set,
        calculate_defect_formation_energy,
    )

    inputs = inputs_for(tmp_path, kind)
    series = build_specialized_series(kind, inputs["modeling_request"], inputs["analysis_parameters"])
    by_key = {item["key"]: item for item in series}
    calls = []
    running = [True]

    def invoke(tool, args):
        calls.append((tool, args))
        if tool == "chem_compute_call_tool":
            name = args["tool"]
            if name.endswith(("displacements", "strains", "candidates")):
                return {"call_status": "ok", "result": {"status": "ok", "candidates": [
                    item["metadata"]["candidate"] for item in series if item["metadata"]["role"] == "candidate"]}}
            model, analyze = {
                "vasp_modeling_phonon_analyze": (PhononAnalysisRequest, analyze_phonon_force_set),
                "vasp_modeling_elastic_analyze": (ElasticAnalysisRequest, analyze_elastic_stress_strain),
                "vasp_modeling_defect_formation_energy": (DefectFormationEnergyRequest, calculate_defect_formation_energy),
            }[name]
            return {"status": "ok", **analyze(model.model_validate(args["arguments"])).model_dump(mode="json")}
        key = Path(args.get("remote_workdir", "")).name
        if tool == "chem_compute_project_prepare":
            return {"status": "planned", "execution_performed": True, "blockers": [],
                    "prepare_stages": {"readback_verified": True, "input_identity": {
                        "POSCAR": {"sha256": hashlib.sha256(by_key[key]["poscar"].encode()).hexdigest()},
                        **{name: {"sha256": hashlib.sha256(name.encode()).hexdigest()} for name in ("INCAR", "KPOINTS", "POTCAR")}}}}
        if tool == "chem_compute_project_submit":
            return {"status": "submitted", "submit_executed": True, "job_id": "123"}
        if tool == "chem_compute_project_status":
            return {"status": "running" if running[0] else terminal, "job_id": "123",
                    "status_evidence_complete": True, "scheduler_terminal_confirmed": not running[0]}
        if tool == "chem_compute_project_collect":
            directory = Path(args["local_dir"])
            write_outputs(directory, by_key[key])
            if kind == "elastic":
                strain = np.asarray(by_key[key]["structure"]["lattice_angstrom"]) / 5.43 - np.eye(3)
                stress = -10 * (100 * strain + 50 * np.trace(strain) * np.eye(3))
                stress_xml = '<varray name="stress">' + ''.join(
                    '<v>' + ' '.join(map(str, row)) + '</v>' for row in stress) + '</varray>'
                text = (directory / "vasprun.xml").read_text()
                text = text.replace('<varray name="stress"><v>10 4 5</v><v>4 20 6</v><v>5 6 30</v></varray>', stress_xml)
                (directory / "vasprun.xml").write_text(text)
            for name in ("INCAR", "KPOINTS"):
                (directory / name).write_text(name)
            # Transport may return artifacts in arbitrary order.
            return {"status": "completed", "collect_executed": True, "vasp_collection": {
                "collection_status": "completed", "artifacts": [
                    {"name": name, "local_path": str(directory / name),
                     "local_sha256": hashlib.sha256((directory / name).read_bytes()).hexdigest()}
                    for name in reversed(args["artifact_names"])]}}
        if tool == "chem_compute_project_analyze":
            directory = Path(args["local_dir"])
            return {"status": "ok", "output_origin": "collected", "analysis_result": {"fixture": True},
                    "output_identity": {name: {"sha256": hashlib.sha256((directory / name).read_bytes()).hexdigest()}
                                        for name in args["artifact_names"]}}
        raise AssertionError(tool)

    request = AutonomousResearchRequest(
        research_question="Exercise finite specialized VASP fixture chain",
        available_resources={"project_root": str(tmp_path)}, execute_requested=True,
        recipe_id=f"vasp.{kind}-lifecycle.v1", recipe_inputs=inputs,
    )
    result = orchestrate_autonomous_research(request, invoke)
    assert result.status == "waiting", result.model_dump(mode="json")
    before = sum(tool == "chem_compute_project_submit" for tool, _ in calls)
    running[0] = False
    result = continue_autonomous_research(request, result, invoke,
                                         recipe_registry=default_workflow_recipe_registry())
    if terminal != "completed":
        assert result.status in {"failed", "blocked", "cancelled"}
        assert sum(tool == "chem_compute_project_submit" for tool, _ in calls) == 1
        assert not any(tool == "chem_compute_project_collect" for tool, _ in calls)
        return
    assert result.status == "completed", (result.blockers, [(r.stage_id, r.blockers) for r in result.stage_receipts if r.blockers])
    assert sum(tool == "chem_compute_project_submit" for tool, _ in calls) == len(series)
    assert before == 1
    assert not any(receipt.scientific_qualification_passed for receipt in result.stage_receipts)
    record = tmp_path / ".chem-compute" / "specialized" / result.plan_id / "analyze.json"
    assert json.loads(record.read_text())["claim_release"] is False


@pytest.mark.parametrize("kind", ["phonon", "elastic", "defect"])
@pytest.mark.parametrize("damage", ["request_hash", "prepare_hash", "submit_permission"])
def test_invalid_candidate_binding_blocks_before_submit(tmp_path, kind, damage):
    inputs = inputs_for(tmp_path, kind)
    calls = []
    if damage == "request_hash":
        inputs["modeling_request"]["source_structure"]["content_sha256"] = "0" * 64
    if damage == "submit_permission":
        inputs["execution"]["submit_authorized"] = False

    def invoke(tool, arguments):
        calls.append(tool)
        if tool == "chem_compute_call_tool":
            series = build_specialized_series(kind, inputs["modeling_request"], inputs["analysis_parameters"])
            return {"status": "ok", "candidates": [item["metadata"]["candidate"] for item in series
                                                    if item["metadata"]["role"] == "candidate"]}
        assert tool == "chem_compute_project_prepare"
        return {"status": "planned", "execution_performed": True, "blockers": [], "prepare_stages": {
            "readback_verified": True, "input_identity": {name: {"sha256": "0" * 64}
                                                          for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR")}}}

    request = AutonomousResearchRequest(
        research_question="Block invalid series before scheduler dispatch",
        available_resources={"project_root": str(tmp_path)}, execute_requested=True,
        recipe_id=f"vasp.{kind}-lifecycle.v1", recipe_inputs=inputs,
    )
    result = orchestrate_autonomous_research(request, invoke)
    assert result.status == "blocked"
    assert "chem_compute_project_submit" not in calls


def test_defect_scientific_inputs_and_charge_scope_are_explicit(tmp_path):
    inputs = inputs_for(tmp_path, "defect")
    for name in ("chemical_potentials_ev", "chemical_potential_set_ref", "reference_structures"):
        parameters = {key: value for key, value in inputs["analysis_parameters"].items() if key != name}
        with pytest.raises(ValueError, match=name):
            build_specialized_series("defect", inputs["modeling_request"], parameters)
    inputs["modeling_request"]["charge_states"] = [1]
    with pytest.raises(ValueError, match="neutral"):
        build_specialized_series("defect", inputs["modeling_request"], inputs["analysis_parameters"])


def test_failed_prepare_retains_execution_and_upstream_diagnostic(tmp_path):
    inputs = inputs_for(tmp_path, "phonon")

    def invoke(tool, arguments):
        if tool == "chem_compute_call_tool":
            series = build_specialized_series("phonon", inputs["modeling_request"], inputs["analysis_parameters"])
            return {"status": "ok", "candidates": [item["metadata"]["candidate"] for item in series]}
        assert tool == "chem_compute_project_prepare"
        return {"status": "blocked", "execution_performed": True, "files_written": True,
                "blockers": ["remote_input_staging_not_verified"], "prepare_stages": {
                    "remote_staging": {"execution": {"status": "failed", "exit_code": 1,
                                                       "stderr": "mkdir: parent missing"}}}}

    result = orchestrate_autonomous_research(AutonomousResearchRequest(
        research_question="Keep real prepare failure evidence", available_resources={"project_root": str(tmp_path)},
        execute_requested=True, recipe_id="vasp.phonon-lifecycle.v1", recipe_inputs=inputs), invoke)
    receipt = next(r for r in result.stage_receipts if r.stage_id.endswith("-prepare"))
    assert receipt.state == "blocked"
    assert receipt.execution_performed and receipt.files_written and receipt.exit_code == 1
    assert "remote_input_staging_not_verified" in receipt.blockers
    diagnostic = tmp_path / ".chem-compute/specialized" / result.plan_id / (receipt.stage_id + ".json")
    assert hashlib.sha256(diagnostic.read_bytes()).hexdigest() == receipt.output_refs[0].sha256
    assert json.loads(diagnostic.read_text())["remote_staging"]["stderr"] == "mkdir: parent missing"
