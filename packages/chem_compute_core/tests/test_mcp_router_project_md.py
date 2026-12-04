from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result
from chem_compute_core.execution_mode import execution_mode_scope


def test_compute_router_project_md_assist_submit_bypasses_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    delegated: list[dict[str, object]] = []

    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist short MD submit must not require a lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_staging'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist short MD submit must not require a lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('servers.authorization'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("assist short MD submit must not issue a ticket"),
    )

    def fake_delegate(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "submitted",
                "operation": "submit",
                "job_id": "12345",
                "submission_performed": True,
                "authorization": {"status": "not_required", "mode": "assist"},
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", fake_delegate)

    with execution_mode_scope("assist"):
        result = mcp_server.chem_compute_project_submit(
            {
                "project_root": str(project_root),
                "task_id": "md-assist-submit",
                "engine": "md",
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": "/home/gengzi/yzw/md/assist-submit",
                "tpr_path": "md.tpr",
                "deffnm": "short-md",
                "resources": {"nodes": 1, "cpus_per_task": 4, "walltime": "00:10:00"},
                "execute": True,
                "background_monitor": False,
            }
        )

    assert result["status"] == "submitted"
    assert result["execution_mode"] == "assist"
    assert result["execution_allowed"] is True
    assert result["execution_performed"] is True
    assert "internal_authorization" not in result
    assert delegated[0]["arguments"]["execution_mode"] == "assist"


def test_compute_router_project_facade_reports_md_and_ml_capabilities_without_fake_success(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from chem_compute_ml import mlip_runtime

    runtime = tmp_path / "mlip-runtime"
    runtime.mkdir()
    monkeypatch.setattr(mlip_runtime, "REMOTE_RUNTIME_ROOT", str(runtime))
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    md_prepare = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "md-01",
            "engine": "md",
        }
    )
    assert md_prepare["status"] == "blocked"
    assert "md_system_readiness_refs_missing" in md_prepare["blockers"]
    assert md_prepare["execution_allowed"] is False

    md_status = mcp_server.chem_compute_project_status(
        {"project_root": str(project_root), "task_id": "md-01", "engine": "md"}
    )
    assert md_status["status"] in {"ok", "planned", "blocked"}
    assert md_status["can_promote_to_success"] is False

    md_submit = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "md-01",
            "engine": "md",
            "execute": False,
        }
    )
    md_collect = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-01",
            "engine": "md",
            "execute": False,
        }
    )
    assert md_submit["status"] == "blocked"
    assert md_submit["blockers"] == ["gromacs_tpr_path_required", "remote_workdir_required"]
    assert md_collect["status"] == "blocked"
    assert md_collect["blockers"] == ["gromacs_tpr_path_required", "remote_workdir_required"]
    assert md_submit["can_promote_to_success"] is False
    assert md_collect["can_promote_to_success"] is False

    ml_prepare = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-01",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
        }
    )
    assert ml_prepare["status"] == "ok"
    assert ml_prepare["can_promote_to_success"] is False

    ml_submit = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-01",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "manifest_path": "batch.json",
            "execute": False,
        }
    )
    assert ml_submit["status"] in {"ok", "planned", "blocked"}
    assert ml_submit["can_promote_to_success"] is False


def test_compute_router_project_md_collect_transfers_declared_artifacts_and_builds_analysis_handoff(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_collection'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        xtc_sha256 = hashlib.sha256(b"collected:nvt.xtc").hexdigest()
        log_sha256 = hashlib.sha256(b"collected:nvt.log").hexdigest()
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc", "nvt.log"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
                            "remote_sha256": xtc_sha256,
                        },
                        {
                            "name": "nvt.log",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.log",
                            "remote_sha256": log_sha256,
                        },
                    ],
                },
                "scientific_warnings": ["trajectory_sampling_not_qualified"],
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"collected:" + destination.name.encode("ascii"))
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-collect-01",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "local_dir": "04_分析/md-collect-01",
            "artifact_names": ["nvt.xtc", "nvt.log"],
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["side_effects_executed"] is True
    assert len(transfer_calls) == 2
    assert all(
        str(call["allowed_local_root"]).startswith(str(project_root.resolve()))
        for call in transfer_calls
    )
    assert result["gromacs_collection"]["collection_status"] == "completed"
    assert result["analysis_handoff"]["trajectory_paths"]
    assert result["scientific_warnings"] == ["trajectory_sampling_not_qualified"]


def test_compute_router_project_md_assist_collect_bypasses_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/md/assist-read"
    artifact_bytes = b"assist:nvt.xtc"
    artifact_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not require a project lease"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not require a project lease"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_collection'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not require a project lease"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not require a project lease"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not require a project lease"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not issue an authorization ticket"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not issue an authorization ticket"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not issue an authorization ticket"
        ),
    )

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": f"{remote_workdir}/nvt.xtc",
                            "remote_sha256": artifact_sha256,
                        }
                    ],
                },
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(artifact_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-assist-collect",
            "engine": "md",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "tpr_path": "md.tpr",
            "local_dir": "04_分析/md-assist-collect",
            "artifact_names": ["nvt.xtc"],
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execution_mode"] == "assist"
    assert result["gromacs_collection"]["collection_status"] == "completed"
    assert len(transfer_calls) == 1
    assert "internal_authorization" not in result


def test_compute_router_project_md_assist_analyze_bypasses_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/md/assist-analysis"
    xvg_bytes = b"@ title 'Potential'\n0 -1.0\n"
    xvg_sha256 = hashlib.sha256(xvg_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist MD analysis must not require a project lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist MD analysis must not require a project lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist MD analysis must not require a project lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist MD analysis must not require a project lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD analysis must not issue an authorization ticket"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD analysis must not issue an authorization ticket"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD analysis must not issue an authorization ticket"
        ),
    )

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["potential.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "potential.xvg",
                            "remote_path": f"{kwargs['arguments']['analysis_dir']}/potential.xvg",
                            "remote_sha256": xvg_sha256,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "energy",
                    "observations": ["energy_xvg_generated"],
                    "scientific_interpretation": "conditional energy trace",
                },
                "scientific_warnings": ["thermodynamic_convergence_not_evaluated"],
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(xvg_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "md-assist-analyze",
            "engine": "md",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "tpr_path": "md.tpr",
            "analysis_kind": "energy",
            "analysis_source_path": "nvt.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            "local_dir": "04_分析/md-assist-analyze",
            "execute": True,
        }
    )

    assert result["status"] == "ok", result
    assert result["execution_mode"] == "assist"
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["gromacs_analysis"]["collection_status"] == "completed"
    assert len(transfer_calls) == 1
    assert "internal_authorization" not in result


def test_compute_router_project_md_controlled_analyze_keeps_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    xvg_bytes = b"controlled:potential.xvg"
    xvg_sha256 = hashlib.sha256(xvg_bytes).hexdigest()
    lease_calls: list[str] = []
    ticket_calls: list[str] = []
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
            "remote_root": "/home/gengzi/yzw/md",
            "resource_limits": {},
            "blockers": [],
        }

    def fake_delegate(**kwargs):
        assert kwargs["arguments"]["project_lease_path"] == lease_path
        assert "authorization_ticket_path" not in kwargs["arguments"]
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["potential.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "potential.xvg",
                            "remote_path": f"{kwargs['arguments']['analysis_dir']}/potential.xvg",
                            "remote_sha256": xvg_sha256,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "energy",
                    "observations": ["energy_xvg_generated"],
                },
            },
        )

    monkeypatch.setattr("mcp_project_analysis._project_facade_remote_lease_block", fake_lease)
    monkeypatch.setattr("mcp_project_analysis.validate_project_lease_scope", fake_validate)
    monkeypatch.setattr(
        "mcp_project_analysis.issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("controlled project analysis must reuse its lease"),
    )
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(xvg_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    with execution_mode_scope("controlled"):
        result = mcp_server.chem_compute_project_analyze(
            {
                "project_root": str(project_root),
                "task_id": "md-controlled-analyze",
                "engine": "md",
                "project_lease_path": lease_path,
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": "/home/gengzi/yzw/md/controlled",
                "tpr_path": "md.tpr",
                "analysis_kind": "energy",
                "analysis_source_path": "nvt.edr",
                "analysis_output_name": "potential.xvg",
                "analysis_selection": "Potential",
                "execute": True,
            }
        )

    assert result["status"] == "ok", result
    assert lease_calls == ["md", "md"]
    assert ticket_calls == []
    assert result["project_authorization"]["lease_path"] == lease_path


def test_compute_router_project_md_collect_blocks_hash_mismatch_without_promotion(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_collection'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
                            "remote_sha256": "0" * 64,
                        }
                    ],
                },
            },
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
                            "remote_sha256": "0" * 64,
                        }
                    ],
                },
            },
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
                            "remote_sha256": "0" * 64,
                        }
                    ],
                },
            },
        ),
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"different-bytes")
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-collect-hash-mismatch",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "artifact_names": ["nvt.xtc"],
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "gromacs_artifact_hash_mismatch" in result["blockers"]
    assert result["can_promote_to_success"] is False


@pytest.mark.parametrize("valid_curve", [True, False])
def test_compute_router_project_md_analyze_transfers_xvg_and_returns_feedback(
    monkeypatch,
    tmp_path: Path,
    valid_curve: bool,
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    project_root = tmp_path / "project"
    project_root.mkdir()
    xvg_bytes = b'@ title "Energy"\n@ xaxis label "Time (ps)"\n@ yaxis label "Energy (kJ/mol)"\n@ s0 legend "Potential"\n0 -1.0\n0.5 -0.9\n'
    if not valid_curve:
        xvg_bytes = b"0 nan\n"
    xvg_sha256 = hashlib.sha256(xvg_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["potential.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "potential.xvg",
                            "remote_path": f"{kwargs['arguments']['analysis_dir']}/potential.xvg",
                            "remote_sha256": xvg_sha256,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "energy",
                    "observations": ["energy_xvg_generated"],
                    "scientific_interpretation": "conditional energy trace",
                },
                "scientific_warnings": ["thermodynamic_convergence_not_evaluated"],
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(xvg_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "md-analyze-01",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "analysis_kind": "energy",
            "analysis_source_path": "nvt.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            "local_dir": "04_分析/md-analyze-01",
            "execute": True,
        }
    )

    assert result["status"] == "ok", result
    assert result["action"] == "analyze"
    assert result["execution_performed"] is True
    assert result["analysis_result"]["observations"] == ["energy_xvg_generated"]
    projection = json.loads((project_root / ".chem-compute/workbench/projection.json").read_text())
    if valid_curve:
        assert result["analysis_result"]["plot_data"]["series"][0]["points"] == [
            [0, -1.0],
            [0.5, -0.9],
        ]
        assert len(projection["figures"]) == 1
        assert projection["figures"][0]["x_axis_label"] == "Time (ps)"
        assert projection["figures"][0]["y_axis_label"] == "Energy (kJ/mol)"
    else:
        assert "plot_data" not in result["analysis_result"]
        assert "曲线未更新" in result["analysis_result"]["plot_warning"]
        assert not projection["figures"]
        assert any("曲线未更新" in warning for warning in projection["warnings"])
    artifact_path = result["gromacs_analysis"]["artifacts"][0]["local_path"]
    assert Path(artifact_path).read_bytes() == xvg_bytes
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["analysis_feedback"]["publication_ready"] is False
    assert result["gromacs_analysis"]["collection_status"] == "completed"
    assert result["gromacs_analysis"]["artifacts"][0]["local_sha256"] == xvg_sha256
    assert len(transfer_calls) == 1
    assert str(transfer_calls[0]["allowed_local_root"]).startswith(str(project_root.resolve()))
    assert result["scientific_warnings"] == ["thermodynamic_convergence_not_evaluated"]


def test_compute_router_project_md_analyze_blocks_local_backend_without_engine_call(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local GROMACS analysis must not call an engine"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local GROMACS analysis must not call an engine"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "md-analyze-local",
            "engine": "md",
            "backend": "local",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "analysis_kind": "msd",
            "analysis_source_path": "nvt.xtc",
            "analysis_output_name": "msd.xvg",
            "analysis_selection": "System",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "md_gromacs_remote_backend_required" in result["blockers"]


def test_compute_router_project_md_collect_rejects_local_destination_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local destination escape must stop before engine call"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local destination escape must stop before engine call"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local destination escape must stop before engine call"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-collect-path-escape",
            "engine": "md",
            "backend": "remote",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "local_dir": str(tmp_path / "outside"),
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["local_dir_outside_project"]


def test_compute_router_project_md_prepare_normalizes_file_refs_and_preserves_logical_refs(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "PASS"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "md-logical-refs",
            "engine": "md",
            "backend": "local",
            "system_asset_ref": "inputs/system.yaml",
            "topology_ref": "topology:nacl-water",
            "coordinate_ref": "coordinate:nacl-water",
            "force_field_ref": "forcefield:opls",
            "box_ref": "box:orthorhombic",
            "backend_profile_ref": "profile:openmm-local",
            "trajectory_ref": "trajectory:fixture-001",
            "parameters": {"timestep_fs": 1.0},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "parameters": {"timestep_fs": 0.5},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
        }
    )

    assert result["status"] == "ok"
    assert result["execution_allowed"] is True
    assert result["execute_requested"] is False
    assert result["execution_performed"] is False
    assert delegated[0]["arguments"] == {
        "system_asset_ref": str((project_root / "inputs" / "system.yaml").resolve()),
        "topology_ref": "topology:nacl-water",
        "coordinate_ref": "coordinate:nacl-water",
        "force_field_ref": "forcefield:opls",
        "box_ref": "box:orthorhombic",
        "backend_profile_ref": "profile:openmm-local",
        "trajectory_ref": "trajectory:fixture-001",
        "parameters": {"timestep_fs": 0.5},
        "resources": {"nodes": 2},
        "task_id": "md-logical-refs",
    }


def test_compute_router_project_md_remote_refs_stay_logical_and_unknown_backend_blocks(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    remote_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-md-logical-refs",
            "engine": "md",
            "backend": "remote",
            "system_asset_ref": "artifact://systems/nacl-water",
            "topology_ref": "topology:nacl-water",
            "coordinate_ref": "coordinate:nacl-water",
            "force_field_ref": "forcefield.md.opls.fixture",
            "box_ref": "box:orthorhombic",
            "backend_profile_ref": "profile:openmm-remote",
            "trajectory_ref": "trajectory:fixture-001",
        }
    )

    unavailable_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "unsupported-engine",
            "engine": "future-engine",
            "backend": "local",
        }
    )

    assert remote_result["status"] == "ok"
    assert remote_result["execution_allowed"] is True
    assert delegated[0]["arguments"] == {
        "system_asset_ref": "artifact://systems/nacl-water",
        "topology_ref": "topology:nacl-water",
        "coordinate_ref": "coordinate:nacl-water",
        "force_field_ref": "forcefield.md.opls.fixture",
        "box_ref": "box:orthorhombic",
        "backend_profile_ref": "profile:openmm-remote",
        "trajectory_ref": "trajectory:fixture-001",
        "task_id": "remote-md-logical-refs",
    }
    assert unavailable_result["status"] == "blocked"
    assert unavailable_result["execution_allowed"] is False
    assert unavailable_result["can_promote_to_success"] is False
    assert unavailable_result["blockers"] == ["backend_not_configured"]


def test_compute_router_project_md_prepare_rejects_file_ref_parent_traversal(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_preflight'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("MD file-ref traversal must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("MD file-ref traversal must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("MD file-ref traversal must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "md-path-boundary",
            "engine": "md",
            "backend": "local",
            "system_asset_ref": "../outside/system.yaml",
            "topology_ref": "topology:nacl-water",
            "coordinate_ref": "coordinate:nacl-water",
            "force_field_ref": "forcefield:opls",
            "box_ref": "box:orthorhombic",
            "backend_profile_ref": "profile:openmm-local",
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["system_asset_ref_parent_traversal_forbidden"]
