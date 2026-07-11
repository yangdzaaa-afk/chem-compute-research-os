from chem_compute_gaussian import audit_gaussian_production_readiness


def test_gaussian_production_audit_maps_preview_gaps_to_followup_tasks() -> None:
    audit = audit_gaussian_production_readiness()

    assert audit.production_ready is False
    assert audit.scientific_result_capable is False
    assert audit.capability_promotion_permitted is False
    assert audit.followup_task_ids == ["SYS-T0044", "SYS-T0045", "SYS-T0046", "SYS-T0047"]

    entries = {entry.capability_id: entry for entry in audit.entries}
    assert entries["gaussian.molecule_route_and_input_preview"].followup_task_id == "SYS-T0044"
    assert entries["gaussian.preflight_and_execution_preview"].followup_task_id == "SYS-T0045"
    assert entries["gaussian.parser_and_thermochemistry"].followup_task_id == "SYS-T0046"
    assert entries["gaussian.recovery_policy"].followup_task_id == "SYS-T0047"
    assert all(entry.production_ready is False for entry in audit.entries)
