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
    assert coverage["entrypoint_count"] >= 20

    covered_surfaces = {entry.surface for entry in entries}
    assert set(REQUIRED_SIDE_EFFECT_SURFACES) <= covered_surfaces
    assert all(entry.source_refs for entry in entries)
    assert all(entry.current_gate_status for entry in entries)


def test_side_effect_entrypoint_audit_keeps_followup_boundaries_explicit() -> None:
    entries = {entry.entrypoint_id: entry for entry in side_effect_entrypoint_audit()}

    assert entries["core.noop_runner.authorized_execute"].current_gate_status == (
        "gated_by_compute_authorization"
    )
    assert entries["vasp.input_materialization.preview"].current_gate_status == (
        "blocked_by_design"
    )
    assert entries["mcp.remote_scheduler.mutation"].requires_authorization is True
    assert entries["mcp.remote_scheduler.mutation"].followup_task == "SYS-T0011"
    assert entries["mcp.authorization.record_execution"].mutates_state is True
    assert entries["gaussian.toolkit.write_input"].side_effect_level == "P1"
