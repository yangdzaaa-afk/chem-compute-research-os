from __future__ import annotations

from pathlib import Path

from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_cases import router_stub_error, write_router_authorization_ticket
from _mcp_router_helpers import (
    load_chem_mcp_server,
    load_mcp_module,
    router_stub_result,
    router_vasp_snapshot_fixture,
)


def test_compute_router_project_status_forwards_explicit_remote_root(
    monkeypatch, tmp_path: Path
) -> None:
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    server = load_chem_mcp_server()
    remote_root = "/scratch/project"
    workdir = f"{remote_root}/run-1"
    delegated = []

    def snapshot_result(arguments):
        delegated.append(arguments)
        return router_stub_result(
            server,
            arguments,
            {"status": "completed", "progress": [{"workdir": workdir, "status": "ok"}]},
        )

    monkeypatch.setattr(load_mcp_module("mcp_router_call"), "chem_compute_call_tool", snapshot_result)
    outcome = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_status",
        server.build_tools("compute"),
        {
            "project_root": str(tmp_path / "router-project"),
            "task_id": "vasp-run-1",
            "engine": "vasp",
            "target": "test-cluster",
            "remote_root": remote_root,
            "remote_workdir": workdir,
            "include_scheduler": False,
            "include_progress": True,
            "include_intermediate": False,
            "execute": True,
        },
        execution_mode="assist",
    )

    assert outcome["call_status"] == "ok", outcome.get("error")
    (request,) = delegated
    assert request["tool"] == "remote_vasp_monitor_snapshot"
    assert request["arguments"]["remote_root"] == remote_root
    assert request["arguments"]["workdirs"] == [workdir]


def test_compute_router_vasp_status_delegates_once_to_atomic_snapshot(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def snapshot_result(arguments):
        delegated_tools.append(arguments.get("tool"))
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "contract_version": "chem_compute_core.monitor_snapshot.v1",
                "snapshot_id": "monitor-snapshot:fixture-router",
                "status": "completed",
                "target": "yzw-cluster",
                "queue": {
                    "jobs": [
                        {
                            "job_id": "12345",
                            "name": "vasp-neb",
                            "state": "RUNNING",
                            "workdir": "/scratch/vasp/run-1",
                        }
                    ]
                },
                "jobs": {
                    "requested_job_ids": ["12345"],
                    "lookup_by_job": {
                        "12345": {
                            "JobId": "12345",
                            "JobState": "RUNNING",
                            "WorkDir": "/scratch/vasp/run-1",
                        }
                    },
                    "errors_by_job": {},
                    "accounting_by_job": {"12345": None},
                },
                "progress": [
                    {
                        "status": "ok",
                        "workdir": "/scratch/vasp/run-1",
                        "files": {},
                    }
                ],
                "transport_receipt": {"status": "completed"},
                "can_promote_to_success": False,
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", snapshot_result)

    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "snapshot_arguments": {"fixture_stdout": "framed-fixture"},
        }
    )

    assert delegated_tools == ["remote_vasp_monitor_snapshot"]
    assert payload["monitor_snapshot"]["tool"] == "remote_vasp_monitor_snapshot"
    assert payload["monitor_snapshot"]["result"]["snapshot_id"] == (
        "monitor-snapshot:fixture-router"
    )
    assert payload["scheduler"]["tool"] == "remote_job_detail"
    assert payload["progress"]["tool"] == "remote_vasp_progress"
    assert payload["scheduler"]["result"]["snapshot_id"] == ("monitor-snapshot:fixture-router")
    assert payload["progress"]["result"]["snapshot_id"] == ("monitor-snapshot:fixture-router")
    assert payload["scheduler"]["result"]["jobs"][0]["JobId"] == "12345"
    assert payload["progress"]["result"]["tasks"][0]["workdir"] == ("/scratch/vasp/run-1")
    assert payload["status"] == "ok"
    assert payload["status_evidence_complete"] is True
    assert payload["monitoring_evidence_status"] == "PASS"
    assert payload["can_promote_to_success"] is False


def test_compute_router_vasp_status_blocks_legacy_fixture_without_snapshot_fixture(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    ticket_path = write_router_authorization_ticket(
        tmp_path / "vasp-status-legacy-fixture-auth.yaml",
        authorization_id="auth.router-status-legacy-fixture",
        allowed_command="vasp_status_read",
        remote_scope="/scratch/vasp/run-1",
    )
    delegated_tools = []

    def record_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "completed",
                "snapshot_id": "monitor-snapshot:unreachable",
                "target": "yzw-cluster",
                "jobs": {
                    "requested_job_ids": ["12345"],
                    "lookup_by_job": {"12345": {"JobId": "12345"}},
                    "errors_by_job": {},
                    "accounting_by_job": {"12345": None},
                },
                "progress": [{"status": "ok", "workdir": "/scratch/vasp/run-1"}],
                "transport_receipt": {"status": "completed"},
                "can_promote_to_success": False,
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", record_delegation)

    for legacy_arguments in [
        {
            "scheduler_arguments": {
                "fixture_stdout": "JobId=12345 JobState=RUNNING WorkDir=/scratch/vasp/run-1"
            }
        },
        {"progress_arguments": {"fixture_stdout": "__CHEM_TASK__|/scratch/vasp/run-1"}},
    ]:
        delegated_tools.clear()
        payload = mcp_server.chem_compute_real_run_status(
            {
                "engine": "vasp",
                "job_ids": ["12345"],
                "workdirs": ["/scratch/vasp/run-1"],
                "execute": True,
                "authorization_ticket_path": str(ticket_path),
                "snapshot_arguments": {"lines": 40},
                **legacy_arguments,
            }
        )

        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["legacy_vasp_fixture_requires_framed_snapshot_fixture"]
        assert payload["remote_status_read_executed"] is False
        assert payload["can_promote_to_success"] is False
        assert delegated_tools == []


def test_compute_router_vasp_status_excludes_disabled_snapshot_dimension(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_arguments = []

    def snapshot_result(arguments):
        delegated_arguments.append(arguments)
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "completed",
                "snapshot_id": "monitor-snapshot:dimension-filter",
                "target": "yzw-cluster",
                "jobs": {
                    "requested_job_ids": ["top-job"],
                    "lookup_by_job": {"top-job": {"JobId": "top-job"}},
                    "errors_by_job": {},
                    "accounting_by_job": {"top-job": None},
                },
                "progress": [{"status": "ok", "workdir": "/scratch/vasp/run-1"}],
                "transport_receipt": {"status": "completed"},
                "can_promote_to_success": False,
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", snapshot_result)

    scheduler_disabled = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "include_scheduler": False,
            "job_ids": ["top-job"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "scheduler_arguments": {"job_ids": ["scheduler-job"]},
            "snapshot_arguments": {
                "job_ids": ["snapshot-job"],
                "fixture_stdout": "framed-fixture",
            },
        }
    )

    assert delegated_arguments[-1]["arguments"]["job_ids"] == []
    assert delegated_arguments[-1]["arguments"]["workdirs"] == ["/scratch/vasp/run-1"]
    assert scheduler_disabled["scheduler"]["status"] == "SKIP"

    progress_disabled = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "include_progress": False,
            "job_ids": ["top-job"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "progress_arguments": {"workdirs": ["/scratch/vasp/other"]},
            "snapshot_arguments": {
                "workdirs": ["/scratch/vasp/snapshot"],
                "fixture_stdout": "framed-fixture",
            },
        }
    )

    assert delegated_arguments[-1]["arguments"]["job_ids"] == ["top-job"]
    assert delegated_arguments[-1]["arguments"]["workdirs"] == []
    assert progress_disabled["progress"]["status"] == "SKIP"


def test_compute_router_real_run_status_combines_vasp_scheduler_and_progress() -> None:
    mcp_server = load_chem_mcp_server()
    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "snapshot_arguments": {
                "fixture_stdout": router_vasp_snapshot_fixture(
                    job_id="12345",
                    workdir="/scratch/vasp/run-1",
                    state="RUNNING",
                ),
            },
        }
    )

    assert payload["status"] == "ok"
    assert payload["engine"] == "vasp"
    assert payload["scheduler"]["tool"] == "remote_job_detail"
    assert payload["progress"]["tool"] == "remote_vasp_progress"
    assert payload["scheduler"]["result"]["status"] in {"ok", "partial_ok"}
    assert payload["progress"]["result"]["tasks"][0]["workdir"] == "/scratch/vasp/run-1"
    assert payload["scheduler_completed_is_scientific_success"] is False
    assert payload["parser_success_is_scientific_success"] is False
    assert payload["mutating_side_effects_executed"] is False
    assert payload["can_promote_to_success"] is False
    assert payload["status_evidence_complete"] is True
    assert payload["monitoring_evidence_status"] == "PASS"

    scheduler_only = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "execute": True,
            "snapshot_arguments": {
                "fixture_stdout": router_vasp_snapshot_fixture(
                    job_id="12345",
                    workdir="/scratch/vasp/run-1",
                    state="COMPLETED",
                ),
            },
        }
    )
    assert scheduler_only["status"] == "REVIEW"
    assert scheduler_only["status_evidence_complete"] is False
    assert "engine_progress_evidence_missing" in scheduler_only["status_evidence_blockers"]
    assert scheduler_only["scheduler_completed_is_scientific_success"] is False
    assert scheduler_only["can_promote_to_success"] is False

    gaussian_payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "gaussian",
            "job_ids": ["23456"],
            "execute": False,
        }
    )

    assert gaussian_payload["status"] == "planned"
    assert gaussian_payload["engine"] == "gaussian"
    assert gaussian_payload["target_tool"]["tool"] == "remote_gaussian_status"
    assert gaussian_payload["progress_target_tool"]["tool"] == "remote_gaussian_progress"
    assert gaussian_payload["status_execution_required"] is True
    assert gaussian_payload["side_effects_executed"] is False
    assert gaussian_payload["scheduler_completed_is_scientific_success"] is False
    assert gaussian_payload["can_promote_to_success"] is False

    gaussian_scheduler_only = mcp_server.chem_compute_real_run_status(
        {
            "engine": "gaussian",
            "job_ids": ["23456"],
            "execute": True,
            "scheduler_arguments": {
                "fixture_stdout": "23456 user gaussian debug COMPLETED 0:00 1 node001"
            },
            "progress_arguments": {"job_ids": []},
        }
    )
    assert gaussian_scheduler_only["status"] == "REVIEW"
    assert gaussian_scheduler_only["status_evidence_complete"] is False
    assert "engine_progress_evidence_missing" in gaussian_scheduler_only["status_evidence_blockers"]
    assert gaussian_scheduler_only["scheduler_completed_is_scientific_success"] is False
    assert gaussian_scheduler_only["publication_ready"] is False


def test_compute_router_real_run_status_blocks_target_tool_exceptions(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    original_call_tool = mcp_server.chem_compute_call_tool
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    ticket_path = write_router_authorization_ticket(
        tmp_path / "vasp-status-auth.yaml",
        authorization_id="auth.router-status-exception",
        allowed_command="vasp_status_read",
        remote_scope="/scratch/vasp/run-1",
    )

    def fail_vasp_snapshot(arguments):
        if arguments.get("tool") == "remote_vasp_monitor_snapshot":
            return router_stub_error(mcp_server, arguments, exception_type="RuntimeError")
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fail_vasp_snapshot)

    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "authorization_ticket_path": str(ticket_path),
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["monitoring_evidence_status"] == "BLOCK"
    assert "engine_progress_tool_failed" in payload["status_evidence_blockers"]
    assert "target_tool_exception" in payload["status_evidence_blockers"]
    assert payload["progress"]["call_status"] == "error"
    assert payload["progress"]["result"] is None
    assert payload["progress"]["error"]["details"]["exception_type"] == "RuntimeError"
    assert payload["scheduler_completed_is_scientific_success"] is False
    assert payload["can_promote_to_success"] is False


def test_compute_router_real_run_status_without_ticket_delegates_read_only_snapshot(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def track_status_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        assert arguments.get("tool") == "remote_vasp_monitor_snapshot"
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "ok",
                "snapshot_id": "status-fixture",
                "jobs": {
                    "lookup_by_job": {"12345": {"job_id": "12345", "state": "RUNNING"}},
                    "errors_by_job": {},
                    "accounting_by_job": {},
                },
                "progress": [{"workdir": "/scratch/vasp/run-1", "status": "running"}],
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", track_status_delegation)

    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
        }
    )

    assert payload["status"] == "ok"
    assert payload["monitoring_evidence_status"] == "PASS"
    assert payload["side_effects_executed"] is False
    assert payload["mutating_side_effects_executed"] is False
    assert payload["can_promote_to_success"] is False
    assert delegated_tools == ["remote_vasp_monitor_snapshot"]
