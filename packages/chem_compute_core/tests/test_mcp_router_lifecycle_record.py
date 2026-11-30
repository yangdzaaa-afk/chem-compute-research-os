from __future__ import annotations

import hashlib
import json
from pathlib import Path

from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_cases import write_router_authorization_ticket
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module


def test_compute_router_record_and_cancel_facades_preserve_boundaries(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_root = tmp_path / "authorization-root"
    ticket_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(ticket_root.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    ticket_path = ticket_root / "auth.test.yaml"
    write_router_authorization_ticket(
        ticket_path,
        authorization_id="auth.test",
        allowed_command="sbatch vasp.slurm",
        remote_scope=str(tmp_path),
        ticket_root=ticket_root,
    )

    record_args = {
        "engine": "vasp",
        "ticket_path": str(ticket_path),
        "run_id": "run-1",
        "command": "sbatch vasp.slurm",
        "status": "completed",
        "job_id": "12345",
        "return_code": 0,
        "artifact_ids": ["outcar.sha256:test"],
        "outcome_summary": "scheduler completed and artifacts collected",
        "resource_usage_summary": "elapsed=00:05:00 nodes=1",
    }
    record_plan = mcp_server.chem_compute_real_run_record(record_args)
    assert record_plan["status"] == "planned"
    assert record_plan["target_tool"]["server"] == "authorization"
    assert record_plan["target_tool"]["tool"] == "authorization_record_execution"
    assert record_plan["side_effects_executed"] is False
    assert record_plan["record_execution_required"] is True
    assert record_plan["can_promote_to_success"] is False

    record = mcp_server.chem_compute_real_run_record(record_args | {"execute": True})
    assert record["status"] == "ok"
    assert record["side_effects_executed"] is True
    assert record["record_side_effect_executed"] is True
    assert record["remote_or_scheduler_side_effects_executed"] is False
    assert record["record_is_claim_evidence"] is False
    assert record["can_promote_to_success"] is False
    record_path = Path(record["result"]["record_path"])
    assert record_path.exists()
    lines = record_path.read_text(encoding="utf-8").splitlines()
    record_line = json.loads(lines[-1])
    assert record_line["run_id"] == "run-1"
    assert record_line["job_id"] == "12345"
    assert record_line["artifact_ids"] == ["outcar.sha256:test"]
    assert record_line["outcome_summary"] == "scheduler completed and artifacts collected"

    missing_ticket_record = mcp_server.chem_compute_real_run_record(
        record_args | {"ticket_path": str(tmp_path / "missing-auth.yaml"), "execute": True}
    )
    assert missing_ticket_record["status"] == "BLOCK"
    assert missing_ticket_record["side_effects_executed"] is False
    assert missing_ticket_record["record_side_effect_executed"] is False
    assert "authorization_ticket_path_missing" in missing_ticket_record["blockers"]
    assert missing_ticket_record["record_is_claim_evidence"] is False
    assert missing_ticket_record["can_promote_to_success"] is False

    cancel_plan = mcp_server.chem_compute_real_run_cancel(
        {"engine": "gaussian", "job_id": "12345", "execute": False}
    )
    assert cancel_plan["status"] == "planned"
    assert cancel_plan["target_tool"]["server"] == "remote-cluster"
    assert cancel_plan["target_tool"]["tool"] == "remote_cancel_own_gaussian_job"
    assert cancel_plan["authorization_required"] is True
    assert cancel_plan["side_effects_executed"] is False

    vasp_cancel = mcp_server.chem_compute_real_run_cancel(
        {"engine": "vasp", "job_id": "12345", "execute": True}
    )
    assert vasp_cancel["status"] == "BLOCK"
    assert "no_registered_cancel_tool_for_engine" in vasp_cancel["blockers"]
    assert vasp_cancel["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert vasp_cancel["gap"]["engine"] == "vasp"
    assert vasp_cancel["gap"]["lifecycle_stage"] == "cancelled"
    assert vasp_cancel["side_effects_executed"] is False

    gaussian_cancel_without_ticket = mcp_server.chem_compute_real_run_cancel(
        {"engine": "gaussian", "job_id": "12345", "execute": True}
    )
    assert gaussian_cancel_without_ticket["status"] == "BLOCK"
    assert gaussian_cancel_without_ticket["side_effects_executed"] is False
    assert gaussian_cancel_without_ticket["remote_scheduler_mutation_executed"] is False
    assert "authorization_ticket_required" in gaussian_cancel_without_ticket["blockers"]
    assert gaussian_cancel_without_ticket["can_promote_to_success"] is False
    gaussian_cancel_missing_ticket_path = mcp_server.chem_compute_real_run_cancel(
        {
            "engine": "gaussian",
            "job_id": "12345",
            "authorization_ticket_path": str(tmp_path / "missing-cancel-auth.yaml"),
            "execute": True,
        }
    )
    assert gaussian_cancel_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in gaussian_cancel_missing_ticket_path["blockers"]
    assert gaussian_cancel_missing_ticket_path["side_effects_executed"] is False
    assert gaussian_cancel_missing_ticket_path["mutating_side_effects_executed"] is False
    assert gaussian_cancel_missing_ticket_path["remote_scheduler_mutation_executed"] is False
    assert gaussian_cancel_missing_ticket_path["can_promote_to_success"] is False


def test_compute_router_forwards_ssh_fallback_record_and_accepts_dry_run_receipt(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_path = tmp_path / "submit-ticket.yaml"
    ticket_path.write_text("authorization_id: fixture\n", encoding="utf-8")
    captured = []

    def record_tool(**kwargs):
        captured.append(kwargs)
        return {"call_status": "ok", "result": {"status": "ok", "record_path": "receipt.jsonl"}}

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_parse'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_record'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_status'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", record_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", record_tool)
    command = "ssh yzw-cluster 'cd /scratch/project/task-1 && sbatch --nodes=1 --ntasks=60 --time=00:10:00 --test-only vasp.slurm'"
    resources = {"nodes": 1, "ntasks": 60, "walltime": "00:10:00", "mem": "64G"}
    arguments = {
        "engine": "vasp",
        "ticket_path": str(ticket_path),
        "run_id": "ssh-fallback-dry-run",
        "command": command,
        "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
        "status": "completed",
        "target": "yzw-cluster",
        "execution_source": "ssh_fallback",
        "remote_workdir": "/scratch/project/task-1",
        "resources": resources,
        "dry_run": True,
        "job_receipt": {"status": "completed", "return_code": 0, "target": "yzw-cluster", "workdir": "/scratch/project/task-1", "resources": resources},
        "execute": True,
    }
    schema_entry = next(
        spec for spec in mcp_server.compute_router_tools()
        if spec.name == "chem_compute_real_run_record"
    )
    properties = schema_entry.input_schema["properties"]
    assert {"execution_source", "command_sha256", "remote_workdir", "resources", "dry_run", "job_receipt", "target"} <= set(properties)
    result = mcp_server.chem_compute_real_run_record(arguments)
    assert result["status"] == "ok", result
    assert captured[0]["server"] == "authorization"
    assert captured[0]["tool"] == "authorization_record_execution"
    assert captured[0]["arguments"]["execution_source"] == "ssh_fallback"
    assert captured[0]["arguments"]["job_receipt"]["return_code"] == 0
    assert captured[0]["arguments"]["dry_run"] is True


def test_compute_router_attaches_a_running_ssh_submit_receipt_to_task(
    monkeypatch, tmp_path: Path
) -> None:
    module = load_mcp_module("mcp_lifecycle_record")
    lease_path = tmp_path / "lease.json"
    lease_path.write_text("{}", encoding="utf-8")
    task_record = {
        "task_id": "task-1",
        "project_root": str(tmp_path),
        "event_id": "a" * 32,
        "job_ids": [],
        "status": "prepared",
        "qualification_ceiling": "not_qualified",
    }
    binding = {
        "input_hashes": {"POSCAR": "b" * 64},
        "scheduler_terminal_confirmed": False,
        "job_identity": {"job_id": "12345", "owner": "runner"},
    }
    monkeypatch.setattr(module, "_ssh_fallback_task_binding", lambda *_args: (task_record, binding))
    monkeypatch.setattr(
        module,
        "lifecycle_delegate_tool",
        lambda **_kwargs: {
            "call_status": "ok",
            "result": {
                "status": "ok",
                "record_path": str(tmp_path / "record.jsonl"),
                "record": {"recorded_at": "2026-12-01T00:00:00+00:00"},
            },
        },
    )
    monkeypatch.setattr(module, "latest_task", lambda _args: task_record)
    monkeypatch.setattr(
        load_mcp_module("project_tasks"),
        "save_task_event",
        lambda *_args, **_kwargs: "chem-task://task-1/event",
    )

    result = module.chem_compute_real_run_record(
        {
            "engine": "vasp",
            "project_root": str(tmp_path),
            "task_id": "task-1",
            "project_lease_path": str(lease_path),
            "run_id": "ssh-running-receipt",
            "command": "ssh yzw-cluster sbatch vasp.slurm",
            "command_sha256": hashlib.sha256(b"ssh yzw-cluster sbatch vasp.slurm").hexdigest(),
            "status": "submitted",
            "target": "yzw-cluster",
            "execution_source": "ssh_fallback",
            "remote_workdir": "/scratch/project/task-1",
            "resources": {"nodes": 1},
            "dry_run": False,
            "job_id": "12345",
            "return_code": 0,
            "job_receipt": {
                "status": "running",
                "return_code": 0,
                "job_id": "12345",
            },
            "execute": True,
        }
    )
    assert result["status"] == "ok", result
    assert result["task_record_attached"] is True


def test_compute_router_real_run_record_requires_job_artifact_and_outcome_before_write(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_path = tmp_path / "auth.test.yaml"
    ticket_path.write_text("authorization_id: auth.test\n", encoding="utf-8")

    incomplete_record = mcp_server.chem_compute_real_run_record(
        {
            "engine": "vasp",
            "ticket_path": str(ticket_path),
            "run_id": "run-without-job-artifacts",
            "command": "sbatch vasp.slurm",
            "status": "completed",
            "execute": True,
        }
    )

    assert incomplete_record["status"] == "BLOCK"
    assert "record_required_evidence_missing" in incomplete_record["blockers"]
    assert set(incomplete_record["missing_evidence"]) == {
        "job_id_or_job_ids",
        "artifact_ids",
        "outcome_summary_or_return_code",
    }
    assert incomplete_record["record_side_effect_executed"] is False
    assert incomplete_record["record_is_claim_evidence"] is False
    assert incomplete_record["can_promote_to_success"] is False
    assert not ticket_path.with_suffix(".execution.jsonl").exists()
