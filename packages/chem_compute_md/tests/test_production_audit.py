from chem_compute_md import audit_md_production_readiness


def test_md_production_audit_maps_preview_gaps_to_followup_tasks() -> None:
    audit = audit_md_production_readiness()

    assert audit.production_ready is False
    assert audit.scientific_result_capable is False
    assert audit.capability_promotion_permitted is False
    assert audit.followup_task_ids == ["SYS-T0049", "SYS-T0050", "SYS-T0051", "SYS-T0052"]

    entries = {entry.capability_id: entry for entry in audit.entries}
    assert entries["md.system_preparation_preview"].followup_task_id == "SYS-T0049"
    assert entries["md.backend_protocol_and_execution_preview"].followup_task_id == "SYS-T0050"
    assert entries["md.trajectory_and_analysis"].followup_task_id == "SYS-T0051"
    assert entries["md.recovery_policy"].followup_task_id == "SYS-T0052"
    assert all(entry.production_ready is False for entry in audit.entries)
