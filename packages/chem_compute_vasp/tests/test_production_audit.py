from chem_compute_vasp import audit_vasp_production_readiness


def test_vasp_production_audit_maps_preview_gaps_to_followup_tasks() -> None:
    audit = audit_vasp_production_readiness()

    assert audit.audit_id == "vasp.production-readiness.audit.v1"
    assert audit.production_ready is False
    assert audit.scientific_result_capable is False
    assert audit.capability_promotion_permitted is False
    assert audit.followup_task_ids == [
        "SYS-T0039",
        "SYS-T0040",
        "SYS-T0041",
        "SYS-T0042",
    ]

    entries = {entry.capability_id: entry for entry in audit.entries}
    assert entries["vasp.task_family_and_structure_preview"].followup_task_id == "SYS-T0039"
    assert entries["vasp.input_preview"].followup_task_id == "SYS-T0039"
    assert entries["vasp.preflight_and_execution_preview"].followup_task_id == "SYS-T0040"
    assert entries["vasp.runner_port_delegation"].followup_task_id == "SYS-T0040"
    assert entries["vasp.parser_and_analysis"].followup_task_id == "SYS-T0041"
    assert entries["vasp.recovery_policy"].followup_task_id == "SYS-T0042"
    assert all(entry.production_ready is False for entry in audit.entries)
