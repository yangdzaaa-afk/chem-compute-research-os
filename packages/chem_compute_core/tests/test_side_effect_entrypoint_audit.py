from __future__ import annotations

from chem_compute_core._side_effect_entrypoint_audit import (
    REQUIRED_SIDE_EFFECT_SURFACES,
    audit_side_effect_entrypoint_coverage,
    side_effect_entrypoint_audit,
)


def test_side_effect_entrypoint_audit_covers_required_surfaces_and_gate_status() -> None:
    entries = side_effect_entrypoint_audit()
    coverage = audit_side_effect_entrypoint_coverage(entries)

    assert coverage["missing_required_surfaces"] == []
    assert coverage["ungated_high_risk_entrypoints"] == []
    assert coverage["entrypoint_count"] >= 25
    assert coverage["missing_production_gap_classification"] == []

    covered_surfaces = {entry.surface for entry in entries}
    assert set(REQUIRED_SIDE_EFFECT_SURFACES) <= covered_surfaces
    assert all(entry.source_refs for entry in entries)
    assert all(entry.current_gate_status for entry in entries)
    assert all(entry.current_gate_strength for entry in entries)
    assert all(entry.missing_production_blocker for entry in entries)
    assert all(entry.next_code_files for entry in entries)
    assert all(entry.next_test_files for entry in entries)


def test_side_effect_entrypoint_audit_keeps_followup_boundaries_explicit() -> None:
    entries = {entry.entrypoint_id: entry for entry in side_effect_entrypoint_audit()}

    assert entries["core.noop_runner.authorized_execute"].current_gate_status == (
        "ticket_and_receipt_gated"
    )
    assert entries["core.noop_runner.authorized_execute"].followup_task == "PROM-T0004"
    assert entries["core.authorization.ticket_models"].current_gate_strength == (
        "versioned_content_addressed_decision_receipts"
    )
    assert entries["core.authorization.ticket_models"].followup_task == "PROM-T0004"
    artifact_store = entries["core.artifact_store.write_port"]
    assert artifact_store.current_gate_status == (
        "ticket_and_receipt_gated_local_and_s3_adapters"
    )
    assert artifact_store.consumes_real_resources is True
    assert artifact_store.followup_task == "PROM-T0028"
    assert "packages/chem_compute_ops/src/chem_compute_ops/s3_artifact_store.py" in (
        artifact_store.source_refs
    )
    assert "packages/chem_compute_ops/tests/test_s3_artifact_store.py" in (
        artifact_store.next_test_files
    )
    assert entries["vasp.input_materialization.preview"].current_gate_status == (
        "blocked_by_design"
    )
    assert entries["cli.run_local_fake_lifecycle"].current_gate_strength == (
        "ticket_file_and_runner_receipt_ref"
    )
    assert entries["cli.run_local_fake_lifecycle"].followup_task == "PROM-T0004"
    assert entries["mcp.authorization.create_ticket"].followup_task == "PROM-T0004"
    assert entries["mcp.authorization.record_execution"].followup_task == "PROM-T0004"
    assert entries["mcp.remote_scheduler.mutation"].requires_authorization is True
    assert entries["mcp.remote_scheduler.mutation"].current_gate_strength == (
        "developer_ticket_gate_and_shared_profile_projection"
    )
    assert entries["mcp.remote_scheduler.mutation"].followup_task == "none"
    assert entries["mcp.remote_scheduler.mutation"].next_code_files == (
        "tools/mcp/chem_mcp_server.py",
        "tools/mcp/chem_mcp_shared.py",
        "tools/mcp/servers/remote_cluster.py",
    )
    assert entries["mcp.authorization.record_execution"].mutates_state is True
    assert entries["gaussian.toolkit.write_input"].side_effect_level == "P1"
    assert entries["core.runner_protocols.submit_collect_ports"].followup_task == (
        "PROM-T0022"
    )
    assert [
        entry.entrypoint_id
        for entry in entries.values()
        if entry.followup_task == "PROM-T0021"
    ] == []

    historical_followups = [
        entry.followup_task
        for entry in entries.values()
        if entry.followup_task.startswith("SYS-T")
    ]
    assert historical_followups == []
