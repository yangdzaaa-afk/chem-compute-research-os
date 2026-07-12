from __future__ import annotations

from chem_compute_cli.workflow_audit import audit_cli_workflow_gaps


def test_cli_workflow_audit_maps_current_commands_to_design_workflows() -> None:
    audit = audit_cli_workflow_gaps()

    commands = {command.command: command for command in audit.current_commands}

    assert audit.task_id == "SYS-T0066"
    assert "chem-compute campaign plan" in commands
    assert commands["chem-compute campaign plan"].coverage_level == "partial"
    assert commands["chem-compute campaign plan"].workflow_ids == (
        "task_graph_compile",
    )
    assert "chem-compute ops projection" in commands
    assert commands["chem-compute ops projection"].workflow_ids == (
        "report_preview",
    )
    assert "chem-compute mission create" in commands
    assert commands["chem-compute mission create"].workflow_ids == (
        "mission_creation",
    )
    assert "chem-compute decision review" in commands
    assert commands["chem-compute decision review"].workflow_ids == (
        "decision_review",
        "task_graph_compile",
    )
    assert "chem-compute run submit" not in commands


def test_cli_workflow_audit_lists_missing_required_workflows() -> None:
    audit = audit_cli_workflow_gaps()

    missing = {gap.workflow_id: gap for gap in audit.missing_commands}

    assert {
        "submit",
        "monitor_status",
        "log_inspect",
        "artifact_collect",
        "cancel",
        "evidence_inspect",
        "repair_reentry",
    }.issubset(missing)
    assert "mission_creation" not in missing
    assert "decision_review" not in missing
    assert "task_graph_compile" not in missing
    assert missing["submit"].hard_gate == "authorization_behavior"
    assert "chem-compute run submit" in missing["submit"].expected_commands


def test_cli_workflow_audit_lists_unsafe_shortcuts_and_output_contract_gaps() -> None:
    audit = audit_cli_workflow_gaps()

    unsafe = {finding.finding_id: finding for finding in audit.unsafe_shortcuts}
    output_gaps = {finding.finding_id: finding for finding in audit.output_contract_gaps}

    assert "direct_runner_bypass" in unsafe
    assert unsafe["direct_runner_bypass"].status == "forbidden"
    assert "authorization_bypass" in unsafe
    assert unsafe["authorization_bypass"].status == "forbidden"
    assert "scientific_success_claim" in unsafe

    assert "standard_json_envelope" in output_gaps
    assert "authorization_denial_shape" in output_gaps
    assert "qualification_ceiling" in output_gaps
    assert output_gaps["standard_json_envelope"].status == "open_gap"


def test_cli_workflow_audit_is_machine_readable() -> None:
    audit = audit_cli_workflow_gaps()
    payload = audit.to_dict()

    assert payload["task_id"] == "SYS-T0066"
    assert payload["hard_gate"] == "none"
    assert payload["completion_boundary"] == (
        "read_only_gap_audit_no_public_cli_contract_change"
    )
    assert isinstance(payload["missing_commands"], list)
    assert payload["missing_commands"][0]["workflow_id"]
