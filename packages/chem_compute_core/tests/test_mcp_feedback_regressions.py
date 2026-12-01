from __future__ import annotations

import hashlib
import importlib
import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import import_vasp_server, write_minimal_vasp_input_set
from chem_compute_vasp.text_output import stream_outcar_summary, stream_vasprun_summary

pytest_plugins = ["test_vasp_daily", "test_daily_project_flow"]


def test_mcp005_preserves_final_outcar_and_xml_energy_definitions(tmp_path: Path):
    outcar = tmp_path / "OUTCAR"
    outcar.write_text(
        "free energy TOTEN = -200.0 eV\n"
        "energy without entropy = -201.0 energy(sigma->0) = -202.0\n"
        "free energy TOTEN = -223.98573032 eV\n"
        "energy without entropy = -223.99953954 energy(sigma->0) = -223.99263493\n"
    )
    xml = tmp_path / "vasprun.xml"
    xml.write_text(
        '<modeling><calculation><energy><i name="e_fr_energy">-223.98573032</i>'
        '<i name="e_0_energy">-223.99263493</i></energy>'
        '<scstep><energy><i name="e_0_energy">-999</i></energy></scstep>'
        '</calculation></modeling>'
    )
    summary = stream_outcar_summary(outcar, buffer_bytes=128)
    assert summary["total_energy_ev"] == -223.98573032
    assert summary["free_energy_ev"] == -223.98573032
    assert summary["energy_sigma0_ev"] == -223.99263493
    assert summary["energy_without_entropy_ev"] == -223.99953954
    assert summary["energy_sources"]["energy_sigma0_ev"] == "OUTCAR.energy(sigma->0)"
    assert stream_vasprun_summary(xml, buffer_bytes=128)["energy_sigma0_ev"] == -223.99263493


def test_mcp007_target_version_does_not_block_annotated_preview(tmp_path: Path):
    vasp = import_vasp_server()
    write_minimal_vasp_input_set(tmp_path)
    result = vasp.vasp_input_bundle_compile({
        "workdir": str(tmp_path), "task_family": "relax", "vasp_version": "6.2.1",
        "incar_overrides": {"ENCUT": 450, "EDIFF": "1E-6"},
    })
    assert result["status"] != "BLOCK", result
    assert result["target_vasp_version"] == "6.2.1"
    assert result["annotation_catalog_version"] == "6.6.1"
    assert "ENCUT = 450" in result["files"]["INCAR"]["content"]
    assert result["incar_annotation_warnings"]


def test_mcp013_facade_keeps_poscar_constraints_in_verified_snapshot(tmp_path: Path):
    import_vasp_server()
    _server = importlib.import_module("chem_mcp_server")
    (tmp_path / "POSCAR").write_text(
        "fixed slab\n1\n10 0 0\n0 10 0\n0 0 20\nAg\n16\nSelective dynamics\nDirect\n"
        + "0 0 0 F F F\n" * 8 + "0 0 0 T T T\n" * 8
    )
    (tmp_path / "INCAR").write_text("IBRION = 2\nNSW = 50\nEDIFFG = -0.01\n")
    (tmp_path / "OUTCAR").write_text(
        "NIONS = 16\n TOTAL-FORCE (eV/Angst)\n ----\n"
        + "0 0 0 0.148719 0 0\n" * 8 + "0 0 0 0.005527 0 0\n" * 8
        + " ----\n reached required accuracy\n General timing and accounting informations\n"
    )
    result = load_mcp_module('mcp_project_analysis_ports')._project_facade_vasp_parse_local_outputs(
        {"analysis_kind": "convergence", "task_family": "relax"}, project_root=tmp_path,
        task_id="slab", workdir=tmp_path, output_dir=tmp_path, backend="local",
        execute_requested=True,
    )
    summary = result["analysis_result"]["outcar_summary"]
    assert summary["active_force_available"] is True
    assert summary["active_atom_count"] == 8
    assert summary["active_max_force_ev_per_ang"] == pytest.approx(0.005527)
    assert summary["max_force_ev_per_ang"] == pytest.approx(0.148719)
    assert "POSCAR" in result["output_identity"]


def test_mcp002_missing_adsorption_fields_reach_facade_blockers(daily, monkeypatch):
    module, args, _, _ = daily
    problems = module.vasp.adsorption_submit_contract_problems({})
    monkeypatch.setattr(module.vasp, "build_vasp_submit_structure_preflight_gate", lambda *a, **k: {
        "status": "BLOCK", "required_for_task_family": True, "problems": problems,
    })
    result = module.daily_vasp_submit({**args, "task_family": "adsorption"})
    assert "fixed_layer_indices_required" in result["blockers"]
    assert "adsorbate_indices_required" in result["blockers"]


def test_mcp006_accounting_keeps_allocation_and_step_units():
    import_vasp_server()
    cluster = importlib.import_module("servers.remote_cluster")
    rows = cluster.parse_sacct_jobs(
        "JobID|JobName|State|ExitCode|NodeList|WorkDir|AllocCPUS|AllocTRES|ElapsedRaw|NTasks|TotalCPU|MaxRSS\n"
        "44527|vasp|COMPLETED|0:0|cn8|/scratch/run|64|cpu=64,mem=252800M|120||01:00:00|\n"
        "44527.batch|batch|COMPLETED|0:0|cn8||64||120|1|00:00:01|5.0M\n"
        "44527.0|vasp_std|COMPLETED|0:0|cn8||64||118|64|00:59:59|25925.41M\n"
    )
    assert len(rows) == 1
    assert rows[0]["AllocCPUS"] == "64"
    assert "mem=252800M" in rows[0]["AllocTRES"]
    steps = {step["JobId"]: step for step in rows[0]["steps"]}
    assert steps["44527.0"]["MaxRSS"] == "25925.41M"
    assert steps["44527.0"]["record_scope"] == "step"
    assert "44527.batch" in steps


def test_mcp020_model_agreement_uses_group_relative_energies_and_tie_aware_ranks():
    import_vasp_server()
    from servers.mlip import mlip_compare_model_agreement

    rows = [
        {"comparison_group": "Cu|NO3|top", "structure": "top", "model": "model-a", "status": "ok", "energy_ev": -10.0},
        {"comparison_group": "Cu|NO3|top", "structure": "fcc", "model": "model-a", "status": "ok", "energy_ev": -9.0},
        {"comparison_group": "Cu|NO3|top", "structure": "top", "model": "model-b", "status": "ok", "energy_ev": 100.0},
        {"comparison_group": "Cu|NO3|top", "structure": "fcc", "model": "model-b", "status": "ok", "energy_ev": 101.0},
        {"comparison_group": "Cu|CO3|top", "structure": "top", "model": "model-a", "status": "ok", "energy_ev": 500.0},
        {"comparison_group": "Cu|CO3|top", "structure": "fcc", "model": "model-a", "status": "ok", "energy_ev": 501.0},
        {"structure": "unassigned", "model": "model-a", "status": "ok", "energy_ev": 0.0},
    ]
    result = mlip_compare_model_agreement({"result_rows": rows, "top_k": 1})
    assert result["status"] == "partial"
    assert [item["comparison_group"] for item in result["comparisons"]] == [
        "Cu|CO3|top",
        "Cu|NO3|top",
    ]
    first = result["comparisons"][1]
    assert first["model_comparisons"]["model-a"]["ranking"]["top"]["relative_energy_ev"] == 0
    assert first["model_comparisons"]["model-b"]["ranking"]["top"]["relative_energy_ev"] == 0
    assert first["consensus_top_k_candidate_ids_including_boundary_ties"] == ["top"]
    shifted = [
        {**row, "energy_ev": row["energy_ev"] + (1_000_000 if row.get("model") == "model-b" else 0)}
        for row in rows
    ]
    shifted_result = mlip_compare_model_agreement({"result_rows": shifted, "top_k": 1})
    assert shifted_result["comparisons"][1]["consensus_top_k_candidate_ids_including_boundary_ties"] == ["top"]
    original_ranks = {
        candidate["candidate_id"]: candidate["consensus_rank"] for candidate in first["candidates"]
    }
    shifted_ranks = {
        candidate["candidate_id"]: candidate["consensus_rank"]
        for candidate in shifted_result["comparisons"][1]["candidates"]
    }
    assert shifted_ranks == original_ranks

    tied = mlip_compare_model_agreement(
        {
            "result_rows": [
                {"comparison_group": "Cu|NO3", "structure": candidate, "model": model, "status": "ok", "energy_ev": offset}
                for candidate in ("a", "b")
                for model, offset in (("model-a", 0.0), ("model-b", 100.0))
            ],
            "top_k": 1,
        }
    )
    assert tied["comparisons"][0]["model_comparisons"]["model-a"]["ranking"]["a"]["rank"] == 1.5
    assert tied["comparisons"][0]["model_comparisons"]["model-a"]["top_k_candidate_ids_including_boundary_ties"] == ["a", "b"]
    assert tied["comparisons"][0]["consensus_top_k_candidate_ids_including_boundary_ties"] == ["a", "b"]


def test_model_agreement_accepts_candidate_ids_from_screening_rows():
    import_vasp_server()
    from servers.mlip import mlip_compare_model_agreement

    rows = [
        {
            "comparison_group": "Cu|Br|surface",
            "candidate_id": candidate,
            "model": model,
            "weight_ref": model + "-weight",
            "status": "ok",
            "energy_ev": energy,
        }
        for candidate, energies in (("br-top", (0.0, 10.0)), ("br-hollow", (0.2, 9.8)))
        for model, energy in zip(("chgnet", "sevennet"), energies, strict=True)
    ]

    result = mlip_compare_model_agreement({"result_rows": rows, "top_k": 1})

    assert result["status"] == "ok"
    assert result["comparison_group_count"] == 1
    ranking = result["comparisons"][0]
    assert {row["candidate_id"] for row in ranking["candidates"]} == {"br-top", "br-hollow"}
    assert (
        ranking["model_comparisons"]["chgnet"]["ranking"]["br-top"]["relative_energy_ev"]
        == 0
    )
    assert (
        ranking["model_comparisons"]["sevennet"]["ranking"]["br-hollow"]["relative_energy_ev"]
        == 0
    )


def test_model_agreement_keeps_rows_without_success_status_out_of_rankings():
    import_vasp_server()
    from servers.mlip import mlip_compare_model_agreement

    result = mlip_compare_model_agreement(
        {
            "result_rows": [
                {"comparison_group": "Cu|Br", "candidate_id": "top", "model": "a", "energy_ev": 0.0},
                {"comparison_group": "Cu|Br", "candidate_id": "hollow", "model": "a", "energy_ev": 0.1},
            ]
        }
    )
    assert result["status"] == "blocked"
    assert all(issue["reason"] == "result_missing_valid_energy" for issue in result["issues"])


def test_mcp020_conflicting_duplicate_result_stays_excluded_after_later_rows():
    import_vasp_server()
    from servers.mlip import mlip_compare_model_agreement

    rows = [
        {"comparison_group": "Cu|NO3", "structure": "a", "model": "model-a", "status": "ok", "energy_ev": 0.0},
        {"comparison_group": "Cu|NO3", "structure": "a", "model": "model-a", "status": "ok", "energy_ev": 1.0},
        {"comparison_group": "Cu|NO3", "structure": "a", "model": "model-a", "status": "ok", "energy_ev": 0.0},
        {"comparison_group": "Cu|NO3", "structure": "b", "model": "model-a", "status": "ok", "energy_ev": 2.0},
        {"comparison_group": "Cu|NO3", "structure": "a", "model": "model-b", "status": "ok", "energy_ev": 10.0},
        {"comparison_group": "Cu|NO3", "structure": "b", "model": "model-b", "status": "ok", "energy_ev": 11.0},
    ]

    result = mlip_compare_model_agreement({"result_rows": rows})

    comparison = result["comparisons"][0]
    assert result["status"] == "partial"
    assert comparison["model_comparisons"]["model-a"]["ranking"] == {"b": {
        "energy_ev": 2.0,
        "relative_energy_ev": 0.0,
        "rank": 1.0,
        "rank_min": 1.0,
        "rank_max": 1.0,
        "is_tied": False,
        "normalized_rank": 0.0,
        "weight_ref": None,
    }}
    assert any(issue["reason"] == "conflicting_duplicate_model_result" for issue in result["issues"])


def test_mcp008_remote_staging_returns_submit_ready_byte_identity(project, monkeypatch):
    import project_vasp

    _, args, _ = project
    local = Path(args["project_root"]) / "inputs"
    write_minimal_vasp_input_set(local)
    payloads = {name: (local / name).read_bytes() for name in project_vasp.INPUTS}
    expected = {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                for name, data in payloads.items()}
    monkeypatch.setattr(project_vasp, "mutation", lambda *a, **k: {
        "status": "completed", "stdout": "".join(
            f"{row['sha256']}  {name}\n__CHEM_INPUT_SIZE__ {row['bytes']} {name}\n"
            for name, row in expected.items()
        ),
    })
    result = project_vasp.stage_remote_inputs({
        **args, "local_bundle_dir": str(local), "execute": True,
        "remote_input_sources": {"POTCAR": "/scratch/project/ref/POTCAR"},
    }, None)
    assert result["readback_verified"] is True
    assert result["input_identity"] == expected


def test_mcp014_collect_publishes_requested_manifest_without_clobber(project, monkeypatch):
    server, args, _ = project
    local = Path(args["project_root"]) / "04_分析" / "结果回收_01"
    local.mkdir(parents=True)
    output = local / "OUTCAR"
    output.write_text("completed output\n")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    calls = []

    def collect(**kwargs):
        calls.append(kwargs)
        return {"status": "ok", "result": {"status": "collected", "artifacts": [{
            "name": "OUTCAR", "path": str(output), "size": output.stat().st_size,
            "local_sha256": digest, "remote_sha256": digest,
        }], "blockers": []}}

    monkeypatch.setattr(load_mcp_module('mcp_project_collection'), "_project_facade_collect_vasp_read_only_outputs", collect)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_collect_vasp_read_only_outputs", collect)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_collect_vasp_read_only_outputs", collect)
    manifest = local / "manifest.json"
    values = {**args, "artifact_names": ["OUTCAR"], "local_dir": str(local),
              "manifest_path": str(manifest), "execute": True}
    result = server.chem_compute_project_collect(values)
    assert result["status"] == "collected", result
    assert json.loads(manifest.read_text())["artifacts"] == result["details"]["collection"]["artifacts"]
    before = manifest.read_bytes()
    repeated = server.chem_compute_project_collect(values)
    assert "collection_manifest_exists" in repeated["blockers"]
    assert manifest.read_bytes() == before
    assert len(calls) == 1


@pytest.mark.parametrize("entry", ["vaspkit_run_task", "vaspkit_run_command"])
def test_mcp003_native_zero_exit_does_not_accept_wrong_mesh(tmp_path, monkeypatch, entry):
    import_vasp_server()
    server = importlib.import_module("chem_mcp_server")
    (tmp_path / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n")
    monkeypatch.setattr(load_mcp_module("mcp_vaspkit_tools"), "run_backend_command_with_input", lambda **k: {
        "status": "completed", "exit_code": 0,
    })
    values = {"backend": "local-wrapper", "workdir": str(tmp_path),
              "task_lines": ["102", "2", "0.025"],
              "expected_kpoints": {"mesh": [5, 5, 1], "centering": "Gamma", "shift": [0, 0, 0]}}
    result = getattr(server, entry)(values)
    assert result["exit_code"] == 0
    assert result["status"] == "failed"
    assert "kpoints_expectation_mismatch" in result["blockers"]
    (tmp_path / "KPOINTS").write_text("Gamma\n0\nGamma\n5 5 1\n0 0 0\n")
    accepted = getattr(server, entry)(values)
    assert accepted["status"] == "completed"
    assert accepted["kpoints_verification"]["provider"] == "vaspkit"


@pytest.mark.parametrize("potential", ["Sn", "Sn_d"])
def test_mcp010_remote_potcar_uses_explicit_native_selection(tmp_path, potential):
    vasp = import_vasp_server()
    (tmp_path / "POSCAR").write_text("Sn\n1\n10 0 0\n0 10 0\n0 0 10\nSn\n1\nDirect\n0 0 0\n")
    executable = tmp_path / "vaspkit"
    executable.write_text("#!/bin/bash\ncat > selected.txt\nprintf 'dummy fixture' > POTCAR\n")
    executable.chmod(0o755)
    preview = vasp.generate_remote_potcar_default({
        "workdir": str(tmp_path), "target": "test-cluster", "potential_mapping": {"Sn": potential},
    })
    result = subprocess.run(["bash", "-c", shlex.split(preview["command"])[2]],
                            env={**os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"]},
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "selected.txt").read_text() == f"104\n{potential}\n"


@pytest.mark.parametrize("cpus", [52, 64, 104])
@pytest.mark.parametrize("launcher", ["mpirun", "srun"])
def test_mcp001_whole_node_queues_across_partitions_and_uses_allocated_cpus(daily, monkeypatch, tmp_path, cpus, launcher):
    module, args, _, _ = daily
    monkeypatch.setattr(module.vasp, "collect_vasp_scheduler_snapshot", lambda *a: (
        [{"node": f"n{n}", "cpus": n, "state": "allocated", "eligible_partitions": [f"p{n}"]}
         for n in (52, 64, 104, 128)], [],
        {"node_status": {"status": "completed"}, "queue": {"status": "completed"}},
    ))
    result = module.daily_vasp_submit({**args, "launcher": launcher, "resources": {
        "nodes": 1, "whole_node": True, "max_ntasks": 104, "walltime": "00:05:00",
        "partition": "p52,p64,p104", "exclude_nodes": ["unwanted"],
    }})
    assert result["can_submit"], result
    script = result["slurm_script"]
    assert "#SBATCH --nodelist" not in script
    assert "#SBATCH --partition=p52,p64,p104" in script
    assert "#SBATCH --ntasks=" not in script
    assert "export OMP_NUM_THREADS=1" in script
    assert "#SBATCH --exclude=n128,unwanted" in script
    stub = tmp_path / launcher
    stub.write_text("#!/bin/bash\nprintf '%s\\n' \"$@\" > \"$RANKS_OUTPUT\"\n")
    stub.chmod(0o755)
    executable = tmp_path / "vasp_std"
    executable.write_text("#!/bin/bash\nexit 0\n")
    executable.chmod(0o755)
    output = tmp_path / "ranks.txt"
    executed = subprocess.run(["bash", "-c", script], env={
        **os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"],
        "SLURM_CPUS_ON_NODE": str(cpus), "RANKS_OUTPUT": str(output),
    }, capture_output=True, text=True)
    assert executed.returncode == 0, executed.stderr
    assert str(cpus) in output.read_text() if launcher == "mpirun" else f"--ntasks={cpus}" in output.read_text()
