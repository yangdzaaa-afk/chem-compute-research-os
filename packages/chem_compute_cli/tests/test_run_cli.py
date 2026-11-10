from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from chem_compute_cli.main import app
from typer.testing import CliRunner


def test_run_submit_without_authorization_is_denied(tmp_path: Path) -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "run",
            "submit",
            "--task-id",
            "task.cli.fake.denied",
            "--workdir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 3, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.run_submit.v1"
    assert payload["status"] == "blocked"
    assert payload["authorization_required"] is True
    assert payload["runner_submit_performed"] is False
    assert payload["source_mode"] == "local.fake"
    assert payload["simulation_only"] is True
    assert payload["scheduler_accepted"] is False
    assert payload["process_started"] is False
    assert payload["output_collected"] is False
    assert payload["claim_eligible"] is False
    assert payload["failure"]["kind"] == "authorization_required"
    assert payload["scientific_success_claimed"] is False
    assert payload["remote_mutation_performed"] is False
    # Verify next_actions guidance is provided
    assert "next_actions" in payload
    assert isinstance(payload["next_actions"], list)
    assert len(payload["next_actions"]) > 0
    assert any("authorization" in action.lower() for action in payload["next_actions"])


def test_run_submit_with_authorization_id_is_denied_as_non_ticketed(tmp_path: Path) -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "run",
            "submit",
            "--task-id",
            "task.cli.fake.id-denied",
            "--workdir",
            str(tmp_path),
            "--authorization-id",
            "auth.cli.fake.id-only",
        ],
    )

    assert result.exit_code == 3, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.run_submit.v1"
    assert payload["status"] == "blocked"
    assert payload["runner_submit_performed"] is False
    assert payload["failure"]["kind"] == "authorization_ticket_required"
    # Verify next_actions guidance is provided
    assert "next_actions" in payload
    assert isinstance(payload["next_actions"], list)
    assert len(payload["next_actions"]) > 0
    assert any("authorization" in action.lower() for action in payload["next_actions"])


def test_run_submit_blocks_remote_profile_without_ticket_scope(tmp_path: Path) -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "run",
            "submit",
            "--task-id",
            "task.cli.remote.blocked",
            "--workdir",
            str(tmp_path),
            "--runner-profile",
            "slurm.cluster",
            "--authorization-file",
            str(_ticket_file(tmp_path)),
        ],
    )

    assert result.exit_code == 3, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.run_submit.v1"
    assert payload["status"] == "blocked"
    assert payload["runner_profile"] == "slurm.cluster"
    assert payload["runner_submit_performed"] is False
    assert payload["failure"]["kind"] == "authorization_ticket_refused"
    assert "runner_profile_not_authorized" in payload["failure"]["blockers"]
    assert payload["remote_mutation_performed"] is False
    # Verify next_actions guidance is provided
    assert "next_actions" in payload
    assert isinstance(payload["next_actions"], list)
    assert len(payload["next_actions"]) > 0


def test_run_fake_runner_submit_observe_logs_collect_and_cancel(tmp_path: Path) -> None:
    runner = CliRunner()
    ticket_file = _ticket_file(tmp_path)

    submitted = runner.invoke(
        app,
        [
            "run",
            "submit",
            "--task-id",
            "task.cli.fake.alpha",
            "--workdir",
            str(tmp_path),
            "--authorization-file",
            str(ticket_file),
        ],
    )

    assert submitted.exit_code == 0, submitted.output
    submit_payload = json.loads(submitted.output)
    assert submit_payload["status"] == "submitted"
    assert submit_payload["runner_submit_performed"] is True
    assert submit_payload["queue_status"]["state"] == "submitted"
    assert submit_payload["source_mode"] == "local.fake"
    assert submit_payload["simulation_only"] is True
    assert submit_payload["simulation_status"] == "simulation_only"
    assert submit_payload["scheduler_accepted"] is False
    assert submit_payload["process_started"] is False
    assert submit_payload["output_collected"] is False
    assert submit_payload["evidence_eligible"] is False
    assert submit_payload["claim_eligible"] is False
    assert submit_payload["stage_response"]["source_mode"] == "local.fake"
    assert submit_payload["stage_response"]["execution_performed"] is False
    assert submit_payload["stage_response"]["scheduler_accepted"] is False
    assert submit_payload["stage_response"]["scientific_qualification_passed"] is False
    assert submit_payload["stage_response"]["claim_release_allowed"] is False
    run_handle = submit_payload["run_handle"]
    assert run_handle["runner_profile_id"] == "local.fake"

    observed = runner.invoke(
        app,
        [
            "run",
            "observe",
            "--run-id",
            run_handle["run_id"],
            "--task-id",
            run_handle["task_id"],
            "--authorization-file",
            str(ticket_file),
        ],
    )

    assert observed.exit_code == 0, observed.output
    observe_payload = json.loads(observed.output)
    assert observe_payload["schema_version"] == "chem_compute.cli.run_observe.v1"
    assert observe_payload["source_mode"] == "local.fake"
    assert observe_payload["simulation_only"] is True
    assert observe_payload["scheduler_accepted"] is False
    assert observe_payload["process_started"] is False
    assert observe_payload["output_collected"] is False
    assert observe_payload["queue_status"]["state"] == "queued"
    assert observe_payload["scientific_success_claimed"] is False

    logs = runner.invoke(
        app,
        [
            "run",
            "logs",
            "--run-id",
            run_handle["run_id"],
            "--task-id",
            run_handle["task_id"],
            "--authorization-file",
            str(ticket_file),
        ],
    )

    assert logs.exit_code == 0, logs.output
    logs_payload = json.loads(logs.output)
    assert logs_payload["schema_version"] == "chem_compute.cli.run_logs.v1"
    assert logs_payload["source_mode"] == "local.fake"
    assert logs_payload["simulation_only"] is True
    assert logs_payload["output_collected"] is False
    assert logs_payload["evidence_eligible"] is False
    assert logs_payload["chunks"][0]["content"] == "submitted\nqueued\n"

    collected = runner.invoke(
        app,
        [
            "run",
            "collect",
            "--run-id",
            run_handle["run_id"],
            "--task-id",
            run_handle["task_id"],
            "--authorization-file",
            str(ticket_file),
        ],
    )

    assert collected.exit_code == 0, collected.output
    collect_payload = json.loads(collected.output)
    assert collect_payload["schema_version"] == "chem_compute.cli.run_collect.v1"
    assert collect_payload["artifact_bundle"]["artifacts"][0]["role"] == "log"
    assert collect_payload["artifact_store_write_performed"] is False
    assert collect_payload["source_mode"] == "local.fake"
    assert collect_payload["simulation_only"] is True
    assert collect_payload["output_collected"] is False
    assert collect_payload["real_output_collected"] is False
    assert collect_payload["simulated_output_collected"] is True
    assert collect_payload["evidence_eligible"] is False
    assert collect_payload["claim_eligible"] is False
    assert collect_payload["stage_response"]["source_mode"] == "local.fake"
    assert collect_payload["stage_response"]["output_collected"] is False
    assert collect_payload["stage_response"]["simulated_output_collected"] is True
    assert collect_payload["stage_response"]["qualification_ceiling"] == "fixture_only"
    assert collect_payload["stage_response"]["claim_release_allowed"] is False

    cancelled = runner.invoke(
        app,
        [
            "run",
            "cancel",
            "--run-id",
            run_handle["run_id"],
            "--task-id",
            run_handle["task_id"],
            "--authorization-file",
            str(ticket_file),
            "--reason",
            "operator test cancellation",
        ],
    )

    assert cancelled.exit_code == 0, cancelled.output
    cancel_payload = json.loads(cancelled.output)
    assert cancel_payload["schema_version"] == "chem_compute.cli.run_cancel.v1"
    assert cancel_payload["cancellation_accepted"] is True
    assert cancel_payload["queue_status"]["state"] == "cancelled"
    assert cancel_payload["remote_mutation_performed"] is False


def _ticket_file(tmp_path: Path) -> Path:
    payload = {
        "authorization_ticket_id": "ticket.cli.local-fake.alpha",
        "approval_decision_ref": "approval.cli.local-fake.alpha",
        "side_effect_level": "P4",
        "allowed_actions": [
            "run.submit",
            "run.observe",
            "run.logs",
            "run.collect",
            "run.cancel",
        ],
        "runner_profile_refs": ["local.fake"],
        "allowed_commands": ["fake-run"],
        "resource_limits": {
            "plugins": ["vasp.default"],
            "max_walltime_minutes": 5,
            "max_nodes": 0,
            "max_cpus": 0,
            "max_gpus": 0,
            "max_storage_gb": 0.0,
        },
        "target_environment": "local",
        "stop_conditions": ["pytest local fake runner only"],
        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    }
    path = tmp_path / "authorization-ticket.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path
