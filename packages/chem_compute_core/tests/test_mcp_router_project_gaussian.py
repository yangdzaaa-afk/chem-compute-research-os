from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result
from chem_compute_core.execution_mode import execution_mode_scope


def test_compute_router_project_gaussian_analyze_parses_local_log_and_returns_feedback(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    log_path = project_root / "04_分析" / "job.log"
    log_path.parent.mkdir()
    log_path.write_text("Gaussian log fixture", encoding="utf-8")
    delegated_calls: list[dict[str, object]] = []

    def fake_delegate(**kwargs):
        delegated_calls.append(kwargs)
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "error_termination": False,
                    "last_scf_energy_hartree": -40.123456,
                    "frequencies_cm1": [120.0, 240.0],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {
                        "zero_point_correction_hartree": 0.0123,
                        "sum_electronic_thermal_gibbs_hartree": -40.1111,
                    },
                    "route_metadata": {
                        "route_line": "#p B3LYP/6-31G(d) opt freq",
                        "method": "B3LYP",
                        "basis": "6-31G(d)",
                        "job_keywords": ["opt", "freq"],
                    },
                    "failure_class": "none",
                    "job_type": "opt_freq",
                },
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-local-feedback",
            "engine": "gaussian",
            "backend": "local",
            "log_path": "04_分析/job.log",
            "parser": "text_summary",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["action"] == "analyze"
    assert result["analysis_result"]["last_scf_energy_hartree"] == -40.123456
    assert result["analysis_result"]["route_metadata"]["method"] == "B3LYP"
    assert result["analysis_feedback"]["observations"]
    assert result["analysis_feedback"]["experiment_correspondence"]
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["analysis_feedback"]["publication_ready"] is False
    assert result["can_promote_to_success"] is False
    assert len(delegated_calls) == 1
    assert delegated_calls[0]["server"] == "gaussian"
    assert delegated_calls[0]["tool"] == "gaussian_parse_log_summary"
    assert Path(delegated_calls[0]["arguments"]["path"]).name == log_path.name
    assert delegated_calls[0]["arguments"]["path"] != str(log_path.resolve())
    assert (
        result["output_identity"][log_path.name]["sha256"]
        == hashlib.sha256(log_path.read_bytes()).hexdigest()
    )


def test_compute_router_project_gaussian_analyze_blocks_log_path_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside_log = tmp_path / "outside.log"
    outside_log.write_text("outside project fixture", encoding="utf-8")
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("Gaussian log path escape must stop before parser call"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("Gaussian log path escape must stop before parser call"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-path-escape",
            "engine": "gaussian",
            "backend": "local",
            "log_path": str(outside_log),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "log_path_outside_project" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_analyze_keeps_parser_warnings_non_blocking(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    log_path = project_root / "incomplete.log"
    log_path.write_text("Gaussian incomplete fixture", encoding="utf-8")

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "parsed": {
                    "normal_termination": False,
                    "error_termination": True,
                    "last_scf_energy_hartree": -12.0,
                    "frequencies_cm1": [-88.0, 130.0],
                    "imaginary_frequency_count": 1,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G opt"},
                    "failure_class": "scf_failure",
                    "job_type": "opt",
                },
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-warning-feedback",
            "engine": "gaussian",
            "backend": "local",
            "log_path": "incomplete.log",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["blockers"] == []
    assert "gaussian_normal_termination_missing" in result["scientific_warnings"]
    assert "imaginary_frequencies" in result["scientific_warnings"]
    assert result["analysis_feedback"]["uncertainty"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_analyze_collects_remote_log_before_parsing(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/feedback"
    local_dir = project_root / "04_分析" / "gaussian-remote"
    log_bytes = b"Gaussian remote fixture"
    log_sha256 = hashlib.sha256(log_bytes).hexdigest()
    call_order: list[str] = []

    monkeypatch.setattr(
        "mcp_gaussian_analysis._project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "mcp_gaussian_analysis.issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        tool = str(kwargs["tool"])
        call_order.append(tool)
        if tool == "remote_collect_gaussian_outputs":
            destination = local_dir / "job.log"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(log_bytes)
            payload = {
                "status": "collected",
                "artifact_manifest": {
                    "expected": ["job.log"],
                    "missing": [],
                    "present": [
                        {
                            "name": "job.log",
                            "path": str(destination),
                            "local_sha256": log_sha256,
                            "remote_sha256": log_sha256,
                        }
                    ],
                },
                "artifacts": [
                    {
                        "name": "job.log",
                        "path": str(destination),
                        "local_sha256": log_sha256,
                        "remote_sha256": log_sha256,
                    }
                ],
            }
        else:
            payload = {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "last_scf_energy_hartree": -20.0,
                    "frequencies_cm1": [],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G sp"},
                    "failure_class": "none",
                },
            }
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-remote-feedback",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "controlled",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "local_dir": "04_分析/gaussian-remote",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["gaussian_collection"]["artifacts"][0]["local_sha256"] == log_sha256
    assert result["analysis_result"]["normal_termination"] is True
    assert result["analysis_feedback"]["possible_explanation"]
    assert result["can_promote_to_success"] is False
    assert call_order == ["remote_collect_gaussian_outputs", "gaussian_parse_log_summary"]


@pytest.mark.parametrize("collect_and_parse", [False, True])
def test_compute_router_project_gaussian_assist_analyze_reads_declared_log_per_file(
    monkeypatch,
    tmp_path: Path,
    collect_and_parse: bool,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"
    local_dir = project_root / "04_分析" / "gaussian-assist"
    log_bytes = b"Gaussian assist fixture"
    log_sha256 = hashlib.sha256(log_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []
    resolved_paths: list[str] = []

    def fail_lease(*args, **kwargs):
        pytest.fail("assist Gaussian analysis must not require a project lease")

    def fail_ticket(*args, **kwargs):
        pytest.fail("assist Gaussian analysis must not issue an authorization ticket")

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        resolved_paths.append(path)
        return {"status": "completed", "path": path}

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(log_bytes)
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    def fake_checksum(arguments: dict[str, object]) -> dict[str, object]:
        return {
            "status": "completed",
            "stdout": f"{log_sha256}  {arguments['path']}\n",
        }

    def fake_delegate(**kwargs):
        assert kwargs["tool"] == "gaussian_parse_log_summary"
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "last_scf_energy_hartree": -20.0,
                    "frequencies_cm1": [],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G sp"},
                    "failure_class": "none",
                },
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

    arguments = {
        "project_root": str(project_root),
        "task_id": "gaussian-assist-read",
        "engine": "gaussian",
        "backend": "remote",
        "execution_mode": "assist",
        "target": "yzw-cluster",
        "remote_workdir": remote_workdir,
        "local_dir": "04_分析/gaussian-assist",
        "execute": True,
    }
    if collect_and_parse:
        outcome = mcp_server.invoke_mcp_tool(
            "compute",
            "chem_compute_project_collect",
            mcp_server.build_tools("compute"),
            arguments | {"parse": True, "artifact_names": ["job.log"]},
        )
        assert outcome["call_status"] == "ok", outcome["error"]
        result = outcome["payload"]
        assert result["action"] == "collect"
        receipt = mcp_server.mcp_success_call_result(result).structuredContent
        assert receipt["analysis_result"]["last_scf_energy_hartree"] == -20.0
        assert receipt["collection"]["artifact_count"] == 1
    else:
        result = mcp_server.chem_compute_project_analyze(
            arguments | {"gaussian_log_name": "job.log"}
        )

    assert result["status"] == "ok"
    assert result["gaussian_collection"]["collection_status"] == "completed"
    assert result["gaussian_collection"]["artifacts"][0]["remote_sha256"] == log_sha256
    assert result["analysis_result"]["normal_termination"] is True
    assert result["can_promote_to_success"] is False
    assert resolved_paths == [remote_workdir, f"{remote_workdir}/job.log"]
    assert len(transfer_calls) == 1
    assert transfer_calls[0]["remote_path"] == f"{remote_workdir}/job.log"
    assert transfer_calls[0]["allowed_local_root"] == str(local_dir.resolve())


def test_compute_router_project_gaussian_controlled_analyze_keeps_authorized_archive_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "gaussian-controlled"
    remote_workdir = "/home/gengzi/yzw/gaussian/controlled-read"
    log_bytes = b"Gaussian controlled fixture"
    log_sha256 = hashlib.sha256(log_bytes).hexdigest()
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
            "remote_root": "/home/gengzi/yzw/gaussian",
            "resource_limits": {},
            "blockers": [],
        }

    def fake_delegate(**kwargs):
        delegated_tools.append(str(kwargs["tool"]))
        tool = str(kwargs["tool"])
        if tool == "remote_collect_gaussian_outputs":
            assert kwargs["arguments"]["project_lease_path"] == lease_path
            assert "authorization_ticket_path" not in kwargs["arguments"]
            destination = local_dir / "job.log"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(log_bytes)
            payload = {
                "status": "collected",
                "artifacts": [
                    {
                        "name": "job.log",
                        "path": str(destination),
                        "local_sha256": log_sha256,
                        "remote_sha256": log_sha256,
                    }
                ],
            }
        else:
            payload = {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "last_scf_energy_hartree": -20.0,
                    "frequencies_cm1": [],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G sp"},
                    "failure_class": "none",
                },
            }
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr("mcp_gaussian_analysis._project_facade_remote_lease_block", fake_lease)
    monkeypatch.setattr("mcp_gaussian_analysis.validate_project_lease_scope", fake_validate)
    monkeypatch.setattr(
        "mcp_gaussian_analysis.issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("controlled project analysis must reuse its lease"),
    )
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    with execution_mode_scope("controlled"):
        result = mcp_server.chem_compute_project_analyze(
            {
                "project_root": str(project_root),
                "task_id": "gaussian-controlled-read",
                "engine": "gaussian",
                "project_lease_path": lease_path,
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": remote_workdir,
                "gaussian_log_name": "job.log",
                "local_dir": "04_分析/gaussian-controlled",
                "execute": True,
            }
        )

    assert result["status"] == "ok"
    assert lease_calls == ["gaussian", "gaussian"]
    assert ticket_calls == []
    assert delegated_tools == ["remote_collect_gaussian_outputs", "gaussian_parse_log_summary"]
    assert result["project_authorization"]["lease_path"] == lease_path
    assert result["gaussian_collection"]["collection_status"] == "completed"
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_assist_blocks_resolved_remote_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        if path == remote_workdir:
            return {"status": "completed", "path": remote_workdir}
        return {
            "status": "completed",
            "path": "/home/gengzi/yzw/gaussian/other/job.log",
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
            "task_id": "gaussian-assist-remote-escape",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "assist",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "remote_artifact_outside_workdir:job.log" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_assist_blocks_existing_local_log(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "gaussian-assist"
    local_dir.mkdir(parents=True)
    (local_dir / "job.log").write_bytes(b"existing")
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"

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
        lambda arguments: pytest.fail("existing local log must not be overwritten"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("existing local log must stop before parser"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("existing local log must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-assist-existing-log",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "assist",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "local_dir": "04_分析/gaussian-assist",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "collection_existing_content_conflict:job.log" in result["blockers"]
    assert (local_dir / "job.log").read_bytes() == b"existing"


def test_compute_router_project_gaussian_assist_blocks_remote_hash_mismatch(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"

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
            "task_id": "gaussian-assist-hash-mismatch",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "assist",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "gaussian_artifact_hash_mismatch:job.log" in result["blockers"]
    assert result["can_promote_to_success"] is False
