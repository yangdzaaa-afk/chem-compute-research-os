from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result
from chem_compute_core.execution_mode import execution_mode_scope


def test_compute_router_project_vasp_analyze_parses_local_outputs_and_returns_feedback(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    output_dir = project_root / "03_计算" / "vasp-relax"
    output_dir.mkdir(parents=True)
    (output_dir / "OUTCAR").write_text("OUTCAR fixture", encoding="utf-8")
    (output_dir / "OSZICAR").write_text("OSZICAR fixture", encoding="utf-8")
    (output_dir / "CONTCAR").write_text("CONTCAR fixture", encoding="utf-8")
    delegated_calls: list[dict[str, object]] = []

    def fake_delegate(**kwargs):
        delegated_calls.append(kwargs)
        tool = str(kwargs["tool"])
        if tool == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.021,
                    "total_energy_ev": -123.45,
                },
                "oszicar_summary": {"last_free_energy": -123.45, "ionic_step_count": 3},
                "contcar_summary": {"valid": True, "atom_count": 4},
            }
        elif tool == "vasp_parse_oszicar":
            payload = {
                "status": "ok",
                "last_free_energy": -123.45,
                "ionic_step_count": 3,
            }
        else:
            pytest.fail(f"unexpected VASP parser delegate: {tool}")
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-local-feedback",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "output",
            "vasp_output_dir": "03_计算/vasp-relax",
            "task_family": "relax",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["action"] == "analyze"
    assert result["analysis_result"]["energy_ev"] == -123.45
    assert result["analysis_result"]["max_force_ev_per_ang"] == 0.021
    assert result["analysis_result"]["convergence"]["status"] == "converged"
    assert result["analysis_feedback"]["observations"]
    assert result["analysis_feedback"]["experiment_correspondence"]
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["analysis_feedback"]["publication_ready"] is False
    assert result["can_promote_to_success"] is False
    assert delegated_calls[0]["tool"] == "vasp_diagnose_convergence"
    assert delegated_calls[0]["arguments"]["workdir"] != str(output_dir.resolve())
    assert set(result["output_identity"]) == {"OUTCAR", "OSZICAR", "CONTCAR"}
    stage = mcp_server.stage_response_projection(result)
    assert stage["source_mode"] == "real.local"
    assert stage["stage"] == "output_parsed"
    assert stage["output_parsed"] is True
    assert stage["scientific_qualification_passed"] is False
    assert stage["claim_release_allowed"] is False


@pytest.mark.parametrize("failure", [False, True])
def test_compute_router_project_vasp_dos_is_hash_bound_and_nonblocking(
    monkeypatch, tmp_path, failure
):
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    output_dir = project_root / "03_计算" / "dos"
    output_dir.mkdir(parents=True)
    xml = output_dir / "vasprun.xml"
    xml.write_text("<modeling/>")
    calls = []

    def delegate(**kwargs):
        calls.append(kwargs)
        if kwargs["tool"] == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "convergence": {"status": "unknown"},
                "failure_class": "missing_outputs",
            }
        elif kwargs["tool"] == "vasp_parse_dos":
            payload = (
                {
                    "status": "blocked",
                    "reason": "vasp_dos_projection_missing",
                    "blockers": ["vasp_dos_unavailable"],
                }
                if failure
                else {
                    "status": "ok",
                    "plot_data": {"schema_version": "chem.compute.vasp.dos-plot.v1"},
                }
            )
        else:
            pytest.fail(kwargs["tool"])
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate)
    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "dos-A",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "dos",
            "dos_projection": "element_spd",
            "dos_elements": ["Fe"],
            "vasp_output_dir": "03_计算/dos",
        }
    )
    assert result["status"] == "ok"
    analysis = result["analysis_result"]
    assert analysis["analysis_kind"] == "dos"
    assert ("plot_data" in analysis) is not failure
    assert ("vasp_dos_unavailable" in analysis["scientific_warnings"]) is failure
    if not failure:
        assert "vasp_force_missing" not in analysis["scientific_warnings"]
        assert "vasp_dos_settings_not_evaluated" in analysis["scientific_warnings"]
        assert "vasp_dos_convergence_not_evaluated" in analysis["scientific_warnings"]
    assert result["can_promote_to_success"] is False
    assert calls[-1]["arguments"]["path"] != str(xml)
    assert Path(calls[-1]["arguments"]["path"]).name == xml.name
    assert {key: value for key, value in calls[-1]["arguments"].items() if key != "path"} == {
        "source_sha256": hashlib.sha256(xml.read_bytes()).hexdigest(),
        "projection": "element_spd",
        "elements": ["Fe"],
    }


def test_compute_router_vasp_dos_tool_rejects_changed_source(tmp_path):
    load_chem_mcp_server()
    from servers.vasp import vasp_parse_dos_curves

    path = tmp_path / "vasprun.xml"
    path.write_text("<modeling/>")
    result = vasp_parse_dos_curves({"path": str(path), "source_sha256": "0" * 64})
    assert result["status"] == "blocked"
    assert result["blockers"] == ["vasp_dos_unavailable"]
    assert "hash" in result["reason"]


def test_compute_router_project_vasp_analyze_reads_output_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    external_output = tmp_path / "existing-results"
    external_output.mkdir()
    (external_output / "OUTCAR").write_text("external output", encoding="utf-8")
    observed = []
    monkeypatch.setattr(
        "mcp_vasp_analysis._project_facade_vasp_parse_local_outputs",
        lambda arguments, **kwargs: (
            observed.append((arguments, kwargs))
            or {"status": "ok", "analysis_result": {"observed": True}}
        ),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-external-output",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "output",
            "vasp_output_dir": str(external_output),
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert observed[0][1]["output_dir"] == external_output.resolve()
    assert observed[0][1]["project_root"] == project_root.resolve()


def test_compute_router_project_vasp_analyze_keeps_convergence_warnings_non_blocking(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    output_dir = project_root / "03_计算" / "vasp-incomplete"
    output_dir.mkdir(parents=True)
    (output_dir / "OUTCAR").write_text("OUTCAR fixture", encoding="utf-8")
    (output_dir / "OSZICAR").write_text("OSZICAR fixture", encoding="utf-8")

    def fake_delegate(**kwargs):
        tool = str(kwargs["tool"])
        if tool == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "failure_class": "completed_without_required_accuracy",
                "convergence": {"status": "not_converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": False,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.8,
                },
                "oszicar_summary": {"last_free_energy": -12.0, "ionic_step_count": 2},
                "contcar_summary": None,
            }
        elif tool == "vasp_parse_oszicar":
            payload = {"status": "ok", "last_free_energy": -12.0, "ionic_step_count": 2}
        else:
            pytest.fail(f"unexpected VASP parser delegate: {tool}")
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-warning-feedback",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "output",
            "vasp_output_dir": "03_计算/vasp-incomplete",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["blockers"] == []
    assert "vasp_not_converged" in result["scientific_warnings"]
    assert "vasp_contcar_missing" in result["scientific_warnings"]
    assert result["analysis_feedback"]["uncertainty"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_analyze_collects_remote_outputs_before_parsing(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/feedback"
    local_dir = project_root / "04_分析" / "vasp-remote"
    outcar_bytes = b"OUTCAR remote fixture"
    outcar_sha256 = hashlib.sha256(outcar_bytes).hexdigest()
    call_order: list[str] = []

    monkeypatch.setattr(
        "mcp_vasp_analysis._project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "mcp_vasp_analysis.issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        tool = str(kwargs["tool"])
        call_order.append(tool)
        if tool == "remote_collect_vasp_artifacts":
            destination = local_dir / "OUTCAR"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(outcar_bytes)
            payload = {
                "status": "collected",
                "artifacts": [
                    {
                        "name": "OUTCAR",
                        "path": str(destination),
                        "local_sha256": outcar_sha256,
                        "remote_sha256": outcar_sha256,
                    }
                ],
            }
        elif tool == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": {"last_free_energy": -22.0, "ionic_step_count": 1},
                "contcar_summary": None,
            }
        elif tool == "vasp_parse_oszicar":
            payload = {"status": "ok", "last_free_energy": -22.0, "ionic_step_count": 1}
        else:
            pytest.fail(f"unexpected VASP remote delegate: {tool}")
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-remote-feedback",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "controlled",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-remote",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["vasp_collection"]["artifacts"][0]["local_sha256"] == outcar_sha256
    assert result["analysis_result"]["energy_ev"] == -22.0
    assert result["analysis_feedback"]["possible_explanation"]
    assert result["can_promote_to_success"] is False
    assert call_order == [
        "remote_collect_vasp_artifacts",
        "vasp_diagnose_convergence",
    ]


def test_compute_router_project_vasp_read_only_collect_returns_observation(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_root = "/remote/project"
    remote_workdir = f"{remote_root}/assist-collect"
    output_bytes = b"OUTCAR collect fixture"
    output_sha256 = hashlib.sha256(output_bytes).hexdigest()

    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist collection must not require a lease"),
    )

    def fake_resolve(target, path, **kwargs):
        assert kwargs["remote_root"] == remote_root
        return {"status": "completed", "path": path}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "resolve_remote_transfer_source", fake_resolve)

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        assert arguments["remote_root"] == remote_root
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(output_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    def fake_checksum(arguments):
        assert arguments["remote_root"] == remote_root
        return {
            "status": "completed",
            "stdout": f"{output_sha256}  {arguments['path']}\n",
        }

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_checksum", fake_checksum)
    arguments = {
        "project_root": str(project_root),
        "task_id": "vasp-assist-collect",
        "engine": "vasp",
        "backend": "remote",
        "execution_mode": "assist",
        "target": "fixture-cluster",
        "remote_root": remote_root,
        "remote_workdir": remote_workdir,
        "artifact_names": ["OUTCAR"],
        "local_dir": "04_分析/vasp-assist-collect",
        "execute": True,
    }
    collect = mcp_server.build_tools("compute")["chem_compute_project_collect"]
    assert mcp_server.validate_mcp_arguments(collect.input_schema, arguments) == []
    result = collect.handler(arguments)

    observation = result["vasp_collection"]["collection_observation"]
    assert result["status"] == "collected"
    assert result["vasp_collection"]["collection_status"] == "completed"
    assert observation["source_issuance_authenticated"] is False
    assert observation["artifacts"][0]["local_sha256"] == output_sha256
    assert observation["artifacts"][0]["remote_sha256"] == output_sha256

    escaped = collect.handler({**arguments, "remote_workdir": "/remote/project-other/task"})
    assert escaped["status"] == "blocked"
    assert "remote_path_outside_configured_root" in escaped["blockers"]


def test_compute_router_project_vasp_read_only_collect_blocks_transfer_size_drift(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    output_bytes = b"OUTCAR size fixture"
    output_sha256 = hashlib.sha256(output_bytes).hexdigest()

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(output_bytes)
        return {
            "status": "completed",
            "local_path": str(destination),
            "artifacts": [{"size": len(output_bytes) + 1}],
        }

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{output_sha256}  {arguments['path']}\n",
        },
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-size-drift",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "fixture-cluster",
            "remote_root": "/scratch/vasp",
            "remote_workdir": "/scratch/vasp/size-drift",
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-size-drift",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_size_mismatch:OUTCAR" in result["blockers"]
    assert "collection_observation" not in result["vasp_collection"]
    assert result["details"]["collection"]["status"] == "blocked"
    assert "vasp_artifact_size_mismatch:OUTCAR" in result["details"]["collection"]["blockers"]


def test_project_collection_readback_blocks_path_replacement_before_open(
    monkeypatch,
    tmp_path: Path,
) -> None:
    source = tmp_path / "OUTCAR"
    replacement = tmp_path / "replacement"
    source.write_bytes(b"original content")
    replacement.write_bytes(b"replacement content")
    original_open = Path.open

    def replace_before_open(path: Path, *args, **kwargs):
        if path == source:
            os.replace(replacement, source)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", replace_before_open)

    with pytest.raises(ValueError, match="changed during readback"):
        load_mcp_module('mcp_collection_files')._project_facade_readback_file_facts(source)


def test_compute_router_project_vasp_assist_analyze_reads_declared_outputs_per_file(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"
    local_dir = project_root / "04_分析" / "vasp-assist"
    outcar_bytes = b"OUTCAR assist fixture"
    outcar_sha256 = hashlib.sha256(outcar_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []
    resolved_paths: list[str] = []

    def fail_lease(*args, **kwargs):
        pytest.fail("assist VASP analysis must not require a project lease")

    def fail_ticket(*args, **kwargs):
        pytest.fail("assist VASP analysis must not issue an authorization ticket")

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        resolved_paths.append(path)
        return {"status": "completed", "path": path}

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(outcar_bytes)
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    def fake_checksum(arguments: dict[str, object]) -> dict[str, object]:
        return {
            "status": "completed",
            "stdout": f"{outcar_sha256}  {arguments['path']}\n",
        }

    def fake_delegate(**kwargs):
        assert kwargs["tool"] == "vasp_diagnose_convergence"
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": None,
                "contcar_summary": None,
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_gaussian_analysis'), "_project_facade_remote_lease_block", fail_lease)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "_project_facade_remote_lease_block", fail_lease)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_remote_lease_block", fail_lease)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_remote_lease_block", fail_lease)
    monkeypatch.setattr(load_mcp_module('mcp_gaussian_analysis'), "issue_project_operation_ticket", fail_ticket)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "issue_project_operation_ticket", fail_ticket)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "issue_project_operation_ticket", fail_ticket)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(load_mcp_module('mcp_transfer'), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_checksum", fake_checksum)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-read",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-assist",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["vasp_collection"]["collection_status"] == "completed"
    assert result["vasp_collection"]["artifacts"][0]["remote_sha256"] == outcar_sha256
    observation = result["vasp_collection"]["collection_observation"]
    assert observation["source_issuance_authenticated"] is False
    assert observation["manifest_sha256"]
    assert observation["collection_result_sha256"]
    assert observation["artifacts"] == [
        {
            "name": "OUTCAR",
            "role": "raw_output",
            "byte_size": len(outcar_bytes),
            "local_sha256": outcar_sha256,
            "remote_sha256": outcar_sha256,
        }
    ]
    assert result["analysis_result"]["energy_ev"] == -22.0
    assert result["can_promote_to_success"] is False
    assert resolved_paths == [remote_workdir, f"{remote_workdir}/OUTCAR"]
    assert len(transfer_calls) == 1
    assert transfer_calls[0]["remote_path"] == f"{remote_workdir}/OUTCAR"
    assert transfer_calls[0]["allowed_local_root"] == str(local_dir.resolve())


def test_compute_router_project_vasp_readback_drift_blocks_observation_and_parser(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-readback-drift"
    original_bytes = b"OUTCAR readback fixture"
    original_sha256 = hashlib.sha256(original_bytes).hexdigest()
    readback_calls = 0

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{original_sha256}  {arguments['path']}\n",
        },
    )
    read_file_facts = load_mcp_module('mcp_collection_files')._project_facade_readback_file_facts

    def mutate_before_final_collection_check(path: Path) -> tuple[int, str]:
        nonlocal readback_calls
        if path.name == "OUTCAR":
            readback_calls += 1
            if readback_calls == 2:
                path.write_bytes(b"changed after collection validation")
        return read_file_facts(path)

    monkeypatch.setattr(
        __import__("mcp_vasp_collection"),
        "_project_facade_readback_file_facts",
        mutate_before_final_collection_check,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("readback drift must block parser delegation"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("readback drift must block parser delegation"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-readback-drift",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-assist",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_hash_mismatch" in result["blockers"]
    assert "collection_observation" not in result["vasp_collection"]


def test_compute_router_project_vasp_assist_requires_explicit_artifact_names(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "resolve_remote_transfer_source",
        lambda *args, **kwargs: pytest.fail(
            "missing artifact declaration must stop before transport"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda *args, **kwargs: pytest.fail(
            "missing artifact declaration must stop before transport"
        ),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-missing-artifacts",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/home/gengzi/yzw/vasp/assist-read",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_names_required_for_read_only_collection" in result["blockers"]


def test_compute_router_project_vasp_assist_blocks_resolved_remote_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        if path == remote_workdir:
            return {"status": "completed", "path": remote_workdir}
        return {
            "status": "completed",
            "path": "/home/gengzi/yzw/vasp/other/OUTCAR",
        }

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(load_mcp_module('mcp_transfer'), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "remote_transfer_get",
        lambda arguments: pytest.fail("remote escape must stop before transfer"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("remote escape must stop before parser"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("remote escape must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-remote-escape",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "remote_artifact_outside_workdir:OUTCAR" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_assist_blocks_existing_local_artifact(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "vasp-assist"
    local_dir.mkdir(parents=True)
    (local_dir / "OUTCAR").write_bytes(b"existing")
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{'0' * 64}  {arguments['path']}\n",
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "remote_transfer_get",
        lambda arguments: pytest.fail("existing local artifact must not be overwritten"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("existing local artifact must stop before parser"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("existing local artifact must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-existing-artifact",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-assist",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "collection_existing_content_conflict:OUTCAR" in result["blockers"]
    assert (local_dir / "OUTCAR").read_bytes() == b"existing"


def test_compute_router_project_vasp_assist_blocks_remote_hash_mismatch(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"local bytes")
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "remote_checksum",
        lambda arguments: {"status": "completed", "stdout": f"{'0' * 64}  {arguments['path']}\n"},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash mismatch must stop before parser"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash mismatch must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-hash-mismatch",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_hash_mismatch:OUTCAR" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_controlled_analyze_keeps_authorized_archive_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "vasp-controlled"
    remote_workdir = "/home/gengzi/yzw/vasp/controlled-read"
    outcar_bytes = b"OUTCAR controlled fixture"
    outcar_sha256 = hashlib.sha256(outcar_bytes).hexdigest()
    lease_calls: list[str] = []
    ticket_calls: list[str] = []
    delegated_tools: list[str] = []
    lease_path = str(tmp_path / "controlled-lease.yaml")

    def fake_lease(*args, **kwargs):
        lease_calls.append(str(kwargs["engine"]))
        return None

    def fake_ticket(*args, **kwargs):
        ticket_calls.append(str(kwargs["action"]))
        return {
            "status": "authorized",
            "ticket_path": str(tmp_path / "controlled-ticket.yaml"),
        }

    def fake_validate(arguments, *, target, engine, operation, remote_paths, resources=None, **kwargs):
        lease_calls.append(str(engine))
        return {
            "status": "authorized",
            "mode": "project_lease",
            "lease_id": "controlled-lease",
            "lease_path": lease_path,
            "project_root": str(project_root),
            "target": target,
            "remote_root": "/home/gengzi/yzw/vasp",
            "resource_limits": {},
            "blockers": [],
        }

    def fake_delegate(**kwargs):
        delegated_tools.append(str(kwargs["tool"]))
        tool = str(kwargs["tool"])
        if tool == "remote_collect_vasp_artifacts":
            assert kwargs["arguments"]["project_lease_path"] == lease_path
            assert "authorization_ticket_path" not in kwargs["arguments"]
            destination = local_dir / "OUTCAR"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(outcar_bytes)
            payload = {
                "status": "collected",
                "artifacts": [
                    {
                        "name": "OUTCAR",
                        "path": str(destination),
                        "local_sha256": outcar_sha256,
                        "remote_sha256": outcar_sha256,
                    }
                ],
            }
        else:
            payload = {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": None,
                "contcar_summary": None,
            }
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr("mcp_vasp_analysis._project_facade_remote_lease_block", fake_lease)
    monkeypatch.setattr("mcp_vasp_analysis.validate_project_lease_scope", fake_validate)
    monkeypatch.setattr(
        "mcp_vasp_analysis.issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("controlled project analysis must reuse its lease"),
    )
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    with execution_mode_scope("controlled"):
        result = mcp_server.chem_compute_project_analyze(
            {
                "project_root": str(project_root),
                "task_id": "vasp-controlled-read",
                "engine": "vasp",
                "project_lease_path": lease_path,
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": remote_workdir,
                "artifact_names": ["OUTCAR"],
                "local_dir": "04_分析/vasp-controlled",
                "execute": True,
            }
        )

    assert result["status"] == "ok"
    assert lease_calls == ["vasp", "vasp"]
    assert ticket_calls == []
    assert delegated_tools == ["remote_collect_vasp_artifacts", "vasp_diagnose_convergence"]
    assert result["project_authorization"]["lease_path"] == lease_path
    assert result["vasp_collection"]["collection_status"] == "completed"
    assert result["can_promote_to_success"] is False
