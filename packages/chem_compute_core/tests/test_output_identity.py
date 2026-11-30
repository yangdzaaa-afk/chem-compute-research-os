"""Collected bytes, rather than directory leftovers, are parser inputs."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module

pytest_plugins = ["test_daily_project_flow"]


@pytest.fixture(autouse=True)
def source_mcp():
    from _mcp_router_helpers import load_chem_mcp_server

    load_chem_mcp_server()


def manifest(path):
    return {
        "collection_status": "completed",
        "artifacts": [
            {
                "name": path.name,
                "local_path": str(path),
                "local_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "remote_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size": path.stat().st_size,
            }
        ],
    }


def test_snapshot_ignores_uncollected_files_and_binds_exact_bytes(tmp_path):
    from output_identity import verified_output_snapshot

    output = tmp_path / "OUTCAR"
    output.write_bytes(b"current output")
    (tmp_path / "OSZICAR").write_text("stale output")
    with verified_output_snapshot(
        [output, tmp_path / "OSZICAR"], collection=manifest(output)
    ) as snapshot:
        assert (snapshot.directory / "OUTCAR").read_bytes() == b"current output"
        assert not (snapshot.directory / "OSZICAR").exists()
        assert (
            snapshot.identity["OUTCAR"]["sha256"] == hashlib.sha256(b"current output").hexdigest()
        )
        assert snapshot.origin == "collected"
    assert not snapshot.directory.exists()


@pytest.mark.parametrize(
    "fault", ["hash", "remote_hash", "missing", "duplicate", "size", "symlink"]
)
def test_snapshot_rejects_manifest_faults(tmp_path, fault):
    from output_identity import verified_output_snapshot

    path = tmp_path / "output.log"
    path.write_text("current")
    collection = manifest(path)
    item = collection["artifacts"][0]
    if fault == "hash":
        item["local_sha256"] = "0" * 64
    if fault == "remote_hash":
        item["remote_sha256"] = "0" * 64
    if fault == "missing":
        path.unlink()
    if fault == "duplicate":
        collection["artifacts"].append(dict(item))
    if fault == "size":
        item["size"] += 1
    if fault == "symlink":
        other = tmp_path / "other.log"
        path.rename(other)
        path.symlink_to(other)
    with (
        pytest.raises(ValueError, match="output_"),
        verified_output_snapshot([path], collection=collection),
    ):
        pytest.fail("invalid collection admitted")


def test_snapshot_detects_original_mutation_during_parse(tmp_path):
    from output_identity import verified_output_snapshot

    path = tmp_path / "output.log"
    path.write_text("before")
    with (
        pytest.raises(ValueError, match="output_changed_during_parse"),
        verified_output_snapshot([path]) as snapshot,
    ):
        path.write_text("after")
        assert (snapshot.directory / path.name).read_text() == "before"


def test_task_preserves_outputs_for_queries_but_resets_on_new_calculation(project):
    from project_tasks import latest_task, read_task_authority, save_task_event

    _, args, _ = project
    outputs = {"OUTCAR": {"sha256": "a" * 64, "bytes": 7}}
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    save_task_event(
        args,
        action="analyze",
        result={
            "status": "ok",
            "output_identity": outputs,
            "output_origin": "collected",
            "parser_contract": "test.v1",
        },
    )
    first = latest_task(args)
    assert first["output_identity"] == outputs
    assert first["analysis_id"].startswith("analysis.")
    save_task_event(args, action="status", result={"status": "running"})
    assert latest_task(args)["analysis_id"] == first["analysis_id"]
    assert read_task_authority(args)["payload"]["output_identity"] == outputs
    save_task_event(args, action="status", result={"status": "running", "job_id": "124"})
    assert latest_task(args)["output_identity"] == {}
    assert latest_task(args)["analysis_id"] is None


def test_outputs_and_analysis_identity_restore_in_a_fresh_process(project):
    _, args, _ = project
    import project_tasks

    project_tasks.save_task_event(
        args,
        action="analyze",
        result={
            "status": "ok",
            "output_identity": {"result.log": {"sha256": "a" * 64, "bytes": 13}},
            "output_origin": "local_import",
            "parser_contract": "test.parser.v1",
        },
    )
    expected = project_tasks.read_task_authority(args)["payload"]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = (
        str(Path(project_tasks.__file__).parents[1]) + os.pathsep + environment.get("PYTHONPATH", "")
    )
    restored = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json,sys; from chem_compute_ops.project_task_store import read_task_authority; print(json.dumps(read_task_authority(json.loads(sys.argv[1]))['payload']))",
            json.dumps(args),
        ],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    actual = json.loads(restored.stdout)
    assert actual["output_identity"] == expected["output_identity"]
    assert actual["analysis_id"] == expected["analysis_id"]


def test_collection_persists_hashes_without_fabricating_a_parser_result(project):
    from project_tasks import latest_task, save_task_event

    _server, args, _ = project
    root = Path(args["project_root"])
    path = root / "output.log"
    path.write_text("collected")
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="collect",
        project_root=root,
        task_id=args["task_id"],
        engine="gaussian",
        workdir=root,
        backend="remote",
        execute_requested=True,
        execution_allowed=True,
        delegated={
            "status": "ok",
            "result": {"status": "collected", "artifacts": manifest(path)["artifacts"]},
        },
    )
    save_task_event(args, action="collect", result=result)
    saved = latest_task(args)
    assert (
        saved["output_identity"][path.name]["sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    assert saved["analysis_id"] is None


def test_local_gaussian_result_exposes_exact_hash_without_claiming_job_provenance(project):
    server, args, _ = project
    path = Path(args["project_root"]) / "input.log"
    path.write_text("SCF Done: E(RHF) = -1.117 A.U.\nNormal termination of Gaussian 16\n")
    result = server.chem_compute_project_analyze(
        {**args, "engine": "gaussian", "backend": "local", "execute": True, "log_path": str(path)}
    )
    assert result["status"] == "ok", result
    assert result["output_identity"] == {
        "input.log": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size,
        }
    }
    assert result["output_origin"] == "local_import"
    assert result["analysis_id"].startswith("analysis.")
    repeated = server.chem_compute_project_analyze(
        {**args, "engine": "gaussian", "backend": "local", "execute": True, "log_path": str(path)}
    )
    assert repeated["analysis_id"] == result["analysis_id"]


def test_vasp_remote_parser_cannot_read_uncollected_directory_leftovers(project):
    _server, args, _ = project
    root = Path(args["project_root"])
    output = root / "outputs"
    output.mkdir()
    outcar = output / "OUTCAR"
    outcar.write_text("free  energy   TOTEN  =      -10.25 eV\n")
    (output / "OSZICAR").write_text(" 1 F= -.999999E+04 E0= -.999999E+04 d E = .0\n")
    result = load_mcp_module('mcp_project_analysis_ports')._project_facade_vasp_parse_local_outputs(
        args,
        project_root=root,
        task_id=args["task_id"],
        workdir=output,
        output_dir=output,
        backend="remote",
        execute_requested=True,
        collection=manifest(outcar),
    )
    assert result["status"] == "ok", result
    assert set(result["output_identity"]) == {"OUTCAR"}
    assert result["analysis_result"]["files"]["OSZICAR"] is False
    assert result["analysis_result"]["oszicar_summary"] == {}


def test_gaussian_discards_parsed_values_if_source_changes(project, monkeypatch):
    _server, args, _ = project
    path = Path(args["project_root"]) / "result.log"
    path.write_text("before")

    def parse(**kwargs):
        assert Path(kwargs["arguments"]["path"]).read_text() == "before"
        path.write_text("after")
        return {"status": "ok", "result": {"last_scf_energy_hartree": -1}}

    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "lifecycle_delegate_tool", parse)
    result = load_mcp_module('mcp_project_analysis_ports')._project_facade_gaussian_parse_snapshot(
        path, parser_tool="gaussian_parse_log_summary"
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["output_changed_during_parse"]
    assert "output_binding" not in result
    assert "last_scf_energy_hartree" not in result["result"]


def test_md_hash_mismatch_cannot_retain_engine_numeric_result(project):
    _server, args, _ = project
    path = Path(args["project_root"]) / "energy.xvg"
    path.write_text('@ xaxis label "Time (ps)"\n@ yaxis label "Energy (kJ/mol)"\n0 -10\n1 -11\n')
    collection = manifest(path)
    accepted = load_mcp_module('mcp_project_analysis')._project_facade_gromacs_plot_result({"energy": -11}, collection=collection)
    assert (
        accepted["output_identity"][path.name]["sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    path.write_text("changed")
    rejected = load_mcp_module('mcp_project_analysis')._project_facade_gromacs_plot_result({"energy": -11}, collection=collection)
    assert rejected == {"output_binding_error": "output_manifest_hash_mismatch"}


@pytest.mark.parametrize("current", ["running", "restarted", "completed"])
def test_gaussian_daily_analysis_uses_current_step_for_facts_and_structure(project, current):
    server, args, _ = project
    root = Path(args["project_root"])
    path = root / "input.log"
    fixture = Path(__file__).parent / "fixtures/reference_state_calibration/h2_thermo_41472.log"
    text = fixture.read_text()
    marker = " Link1:  Proceeding to internal job step number  2."
    if current == "running":
        text = text[: text.index(marker)] + marker + "\n"
    elif current == "restarted":
        text += " Entering Gaussian System, Link 0=g16\n#p MP2/cc-pVDZ Freq\n-----\n"
    path.write_text(text)
    result = server.chem_compute_project_analyze(
        {**args, "engine": "gaussian", "backend": "local", "execute": True, "log_path": str(path)}
    )
    assert result["status"] == "ok", result
    data = result["analysis_result"]
    assert data["log_scope"]["segment_count"] == (3 if current == "restarted" else 2)
    assert result["parser_contract"] == "chem.compute.gaussian.text-summary.v3"
    assert (
        result["output_identity"]["input.log"]["sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    if current == "completed":
        assert data["normal_termination"] is True
        assert data["frequencies_cm1"] == [5481.1263]
        assert result["visualization_structures"][0]["data"].startswith("2\n")
    else:
        assert data["normal_termination"] is False
        assert data["last_scf_energy_hartree"] is None
        assert data["frequencies_cm1"] == []
        assert result["visualization_structures"] == []
        assert result["structure_preview_unavailable"] is True
        assert "gaussian_normal_termination_missing" in data["scientific_warnings"]
        assert "gaussian_normal_termination_observed" not in data["observations"]


def test_gaussian_progress_excerpt_does_not_keep_previous_stage():
    from servers.gaussian import parse_gaussian_progress_log_stage

    text = (
        "Entering Link 1 = l9999.exe\nStep number 8\nCycle 40\nFreq\n"
        "Error termination via Lnk1e\n"
        "Entering Gaussian System, Link 0=g16\n#p HF/STO-3G SP\n-----\n"
    )
    stage = parse_gaussian_progress_log_stage(text)
    assert stage == {
        "current_link": None,
        "scf_cycle": None,
        "opt_step": None,
        "in_frequency": False,
        "error_markers": [],
    }
