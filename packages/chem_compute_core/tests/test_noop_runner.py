from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    ArtifactRole,
    ComputeAuthorization,
    GateStatus,
    MaterializedInputBundle,
    ProvenanceEventKind,
    RunStatus,
)
from chem_compute_core.noop_runner import (
    NoOpRunner,
    execute_authorized_no_op_run,
    execute_authorized_no_op_run_from_ticket,
    preview_no_op_runner_admission,
    preview_no_op_runner_admission_from_ticket,
)


def _authorization(
    *,
    allowed_runner_profiles: list[str] | None = None,
    allowed_commands: list[str] | None = None,
) -> ComputeAuthorization:
    return build_compute_authorization_from_ticket(
        _authorization_ticket(
            runner_profile_refs=allowed_runner_profiles or ["local.noop"],
            allowed_commands=allowed_commands or ["noop:render-and-complete"],
        ),
        operator="assistant",
        purpose="Validate local no-op runner ledger flow without external compute.",
    )


def _raw_authorization(
    *,
    allowed_runner_profiles: list[str] | None = None,
    allowed_commands: list[str] | None = None,
) -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.noop.task-0015",
        operator="assistant",
        purpose="Validate local no-op runner ledger flow without external compute.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=allowed_runner_profiles or ["local.noop"],
        allowed_commands=allowed_commands or ["noop:render-and-complete"],
        max_walltime_minutes=5,
        max_nodes=0,
        max_cpus=0,
        max_gpus=0,
        max_storage_gb=0,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        stop_conditions=["any external command requested"],
    )


def _authorization_ticket(**updates: object):
    ticket_payload = {
        "authorization_ticket_id": "auth.ticket.noop.task-0015",
        "approval_decision_ref": "approval.decision.noop.task-0015",
        "side_effect_level": SideEffectLevel.P4,
        "allowed_actions": ["noop_runner_admission"],
        "runner_profile_refs": ["local.noop"],
        "allowed_commands": ["noop:render-and-complete"],
        "resource_limits": {
            "plugins": ["vasp.default"],
            "max_walltime_minutes": 5,
            "max_nodes": 0,
            "max_cpus": 0,
            "max_gpus": 0,
            "max_storage_gb": 0,
        },
        "target_environment": "local",
        "stop_conditions": ["any external command requested"],
        "expires_at": datetime.now(UTC) + timedelta(days=1),
    }
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(**(ticket_payload | updates))
    )


def _bundle(tmp_path) -> MaterializedInputBundle:
    return MaterializedInputBundle(
        task_id="task.vasp.dry_run",
        workdir=tmp_path,
        command_preview=["noop:render-and-complete"],
    )


def test_authorized_noop_runner_emits_auditable_receipt_without_side_effects(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    receipt = execute_authorized_no_op_run(
        bundle=_bundle(tmp_path),
        authorization=_authorization(),
        runner=runner,
    )

    assert receipt.authorization_gate.status == GateStatus.PASS
    assert receipt.authorization_receipt.authorization_status == "approved"
    assert receipt.authorization_receipt.receipt_kind.value == "approval"
    assert receipt.authorization_receipt.ref() == receipt.admission_preview.authorization_receipt_ref
    assert (
        runner.get_authorization_receipt(receipt.authorization_receipt.ref())
        == receipt.authorization_receipt
    )
    assert receipt.resource_budget_gate.status == GateStatus.PASS
    assert receipt.admission_preview.admission_state == "admitted_for_noop_receipt_only"
    assert receipt.admission_preview.dispatch_permitted is False
    assert receipt.admission_preview.runner_submit_performed is False
    assert receipt.handle.run_id == "run.noop.task.vasp.dry_run.local.noop"
    assert receipt.handle.runner_profile_id == "local.noop"
    assert receipt.submitted_observation.status == RunStatus.SUBMITTED
    assert receipt.completed_observation.status == RunStatus.SUCCEEDED
    assert receipt.artifact_receipts[0].role == ArtifactRole.LOG
    assert receipt.artifact_receipts[0].producing_run_id == receipt.handle.run_id
    assert receipt.artifact_receipts[0].uri.startswith("memory://")
    assert len(receipt.artifact_receipts[0].sha256) == 64
    assert [event.kind for event in receipt.provenance_events] == [
        ProvenanceEventKind.RUN_AUTHORIZED,
        ProvenanceEventKind.RUN_SUBMITTED,
        ProvenanceEventKind.RUN_OBSERVED,
        ProvenanceEventKind.RUN_COMPLETED,
        ProvenanceEventKind.ARTIFACT_REGISTERED,
    ]
    assert all(
        event.authorization_ref.ref_id == "auth.ticket.noop.task-0015"
        for event in receipt.provenance_events
    )
    assert receipt.registry_entry.run_id == receipt.handle.run_id
    assert (
        receipt.registry_entry.authorization_receipt_ref
        == receipt.authorization_receipt.receipt_id
    )
    assert receipt.registry_entry.status == RunStatus.SUCCEEDED
    assert receipt.registry_entry.artifact_ids == [receipt.artifact_receipts[0].artifact_id]
    assert "No external compute" in receipt.registry_entry.notes
    assert receipt.registry_entry.to_markdown_row().startswith(
        "| run.noop.task.vasp.dry_run.local.noop | auth.ticket.noop.task-0015 |"
    )
    assert list(tmp_path.iterdir()) == []


def test_noop_runner_rejects_unauthorized_profile_and_command(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    profile_gate = runner.validate_authorization(
        bundle=_bundle(tmp_path),
        authorization=_authorization(allowed_runner_profiles=["local.other"]),
    )
    command_gate = runner.validate_authorization(
        bundle=_bundle(tmp_path),
        authorization=_authorization(allowed_commands=["noop:other-command"]),
    )

    assert profile_gate.status == GateStatus.FAIL
    assert "runner_profile_not_authorized" in profile_gate.blockers
    assert command_gate.status == GateStatus.FAIL
    assert "command_not_authorized" in command_gate.blockers


def test_noop_runner_admission_preview_does_not_submit(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    preview = preview_no_op_runner_admission(
        bundle=_bundle(tmp_path),
        authorization=_authorization(),
        runner=runner,
    )

    assert preview.admission_id == "runner.admission_preview.task.vasp.dry_run.local.noop"
    assert preview.task_id == "task.vasp.dry_run"
    assert preview.authorization_id == "auth.ticket.noop.task-0015"
    assert preview.runner_profile_id == "local.noop"
    assert preview.plugin_id == "vasp.default"
    assert preview.command_preview == ["noop:render-and-complete"]
    assert preview.authorization_gate.status == GateStatus.PASS
    assert preview.resource_budget_gate.status == GateStatus.PASS
    assert preview.admission_state == "admitted_for_noop_receipt_only"
    assert preview.dispatch_permitted is False
    assert preview.external_compute is False
    assert preview.runner_submit_performed is False
    assert preview.blockers == []
    assert "RunHandle" in preview.forbidden_outputs
    assert list(tmp_path.iterdir()) == []


def test_noop_runner_resource_denial_emits_refusal_receipt(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    authorization = _authorization().model_copy(update={"max_walltime_minutes": 0})

    preview = preview_no_op_runner_admission(
        bundle=_bundle(tmp_path),
        authorization=authorization,
        runner=runner,
    )

    receipt = runner.get_authorization_receipt(preview.authorization_receipt_ref)
    assert preview.admission_state == "blocked"
    assert "max_walltime_minutes_invalid" in preview.blockers
    assert receipt.authorization_status == "refused"
    assert "max_walltime_minutes_invalid" in receipt.blockers


def test_authorization_ticket_can_preview_and_execute_noop_runner_admission(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    ticket = _authorization_ticket()

    preview = preview_no_op_runner_admission_from_ticket(
        bundle=_bundle(tmp_path),
        authorization_ticket=ticket,
        runner=runner,
        operator="assistant.fixture",
        purpose="Admit the local no-op runner from an issued authorization ticket.",
    )
    receipt = execute_authorized_no_op_run_from_ticket(
        bundle=_bundle(tmp_path),
        authorization_ticket=ticket,
        runner=runner,
        operator="assistant.fixture",
        purpose="Admit the local no-op runner from an issued authorization ticket.",
    )

    assert preview.authorization_id == "auth.ticket.noop.task-0015"
    assert preview.authorization_gate.status == GateStatus.PASS
    assert receipt.authorization_gate.status == GateStatus.PASS
    assert receipt.registry_entry.authorization_id == "auth.ticket.noop.task-0015"
    assert all(
        event.authorization_ref.ref_id == "auth.ticket.noop.task-0015"
        for event in receipt.provenance_events
    )
    assert list(tmp_path.iterdir()) == []


def test_noop_runner_ticket_helpers_block_missing_ticket_before_admission(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")

    with pytest.raises(ValueError, match="missing_authorization_ticket"):
        preview_no_op_runner_admission_from_ticket(
            bundle=_bundle(tmp_path),
            authorization_ticket=None,
            runner=runner,
            operator="assistant.fixture",
            purpose="Admit the local no-op runner from an issued authorization ticket.",
        )

    receipt_refs = runner.authorization_receipt_refs()
    assert len(receipt_refs) == 1
    refused = runner.get_authorization_receipt(receipt_refs[0])
    assert refused.authorization_status == "refused"
    assert refused.receipt_kind.value == "refusal"
    assert refused.denied_reason == "missing_authorization_ticket"
    assert runner._handles == {}
    assert list(tmp_path.iterdir()) == []


def test_noop_runner_ticket_helpers_block_wrong_target_before_handle(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    ticket = _authorization_ticket(target_environment="cluster:yzw")

    with pytest.raises(ValueError, match="target_environment_not_authorized"):
        execute_authorized_no_op_run_from_ticket(
            bundle=_bundle(tmp_path),
            authorization_ticket=ticket,
            runner=runner,
            operator="assistant.fixture",
            purpose="Admit the local no-op runner from an issued authorization ticket.",
        )

    assert runner._handles == {}
    assert list(tmp_path.iterdir()) == []


def test_noop_runner_blocks_non_ticketed_authorization_before_handle(tmp_path) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")

    with pytest.raises(ValueError, match="missing_authorization_ticket"):
        execute_authorized_no_op_run(
            bundle=_bundle(tmp_path),
            authorization=_raw_authorization(),
            runner=runner,
        )

    assert runner._handles == {}
    assert list(tmp_path.iterdir()) == []


def test_authorization_ticket_noop_runner_helpers_are_exported_from_core_package() -> None:
    import chem_compute_core as core

    assert (
        core.preview_no_op_runner_admission_from_ticket
        is preview_no_op_runner_admission_from_ticket
    )
    assert core.execute_authorized_no_op_run_from_ticket is execute_authorized_no_op_run_from_ticket


def test_execute_authorized_noop_run_rejects_failed_admission_without_handle(
    tmp_path,
) -> None:
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")

    with pytest.raises(ValueError, match="no-op runner admission blocked"):
        execute_authorized_no_op_run(
            bundle=_bundle(tmp_path),
            authorization=_authorization(allowed_runner_profiles=["local.other"]),
            runner=runner,
        )

    assert runner._handles == {}
    assert list(tmp_path.iterdir()) == []
