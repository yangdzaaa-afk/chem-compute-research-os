from chem_compute_ml import audit_ml_production_readiness


def test_ml_production_audit_maps_preview_gaps_to_followup_tasks() -> None:
    audit = audit_ml_production_readiness()

    assert audit.production_ready is False
    assert audit.scientific_result_capable is False
    assert audit.capability_promotion_permitted is False
    assert audit.followup_task_ids == ["SYS-T0054", "SYS-T0055", "SYS-T0056", "SYS-T0057"]

    entries = {entry.capability_id: entry for entry in audit.entries}
    assert entries["ml.dataset_and_input_preview"].followup_task_id == "SYS-T0054"
    assert entries["ml.training_and_evaluation_preview"].followup_task_id == "SYS-T0055"
    assert entries["ml.registry_and_active_learning_preview"].followup_task_id == "SYS-T0056"
    assert entries["ml.external_evaluation_and_recovery"].followup_task_id == "SYS-T0057"
    assert all(entry.production_ready is False for entry in audit.entries)
