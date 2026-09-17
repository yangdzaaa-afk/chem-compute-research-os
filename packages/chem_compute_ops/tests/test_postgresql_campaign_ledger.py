from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.campaign_ledger import (
    CampaignLedgerAction,
    CampaignLedgerParentLineage,
    CampaignLedgerReference,
    CampaignLedgerReferences,
    CampaignLedgerState,
    CampaignLedgerTransitionRequest,
)
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_core.metadata_store import build_postgresql_metadata_store_profile
from pydantic import ValidationError

from chem_compute_ops import (
    CampaignLedgerAppendReceipt,
    CampaignLedgerReadError,
    PostgresqlCampaignLedgerAdapter,
    build_campaign_ledger_read_command,
    build_campaign_ledger_write_command,
    campaign_ledger_postgresql_migrations,
)

PROFILE_ID = "campaign-ledger.postgresql.task-0172"
AUTHORIZATION_ID = "auth.task-0172.postgresql-fake"
TARGET_ENVIRONMENT = "database:postgresql:task-0172-fake"
SCHEMA_NAME = "task_0172_fake"
NOW = datetime(2026, 7, 21, 9, 0, tzinfo=UTC)


def test_campaign_ledger_migration_declares_append_only_tables_and_rollback() -> None:
    migration = campaign_ledger_postgresql_migrations()[0]
    apply_sql = "\n".join(migration.apply_sql).lower()
    rollback_sql = "\n".join(migration.rollback_sql).lower()

    assert migration.target_version == 2
    assert "campaign_transition_events" in apply_sql
    assert "event_id text primary key" in apply_sql
    assert "unique (campaign_id, task_key, aggregate_version)" in apply_sql
    assert "unique (campaign_id, task_key, idempotency_key)" in apply_sql
    assert "campaign_current_projection" in apply_sql
    assert "primary key (campaign_id, task_key)" in apply_sql
    assert "before update or delete" in apply_sql
    assert "reject_campaign_transition_event_mutation" in apply_sql
    assert "drop trigger if exists" in rollback_sql
    assert "drop function if exists" in rollback_sql
    assert "drop table if exists {schema}.campaign_current_projection" in rollback_sql
    assert "drop table if exists {schema}.campaign_transition_events" in rollback_sql


def test_campaign_ledger_denial_happens_before_secret_resolution_or_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="denied")
    connect_calls: list[dict[str, Any]] = []

    def forbidden_connect(*_args: object, **kwargs: Any) -> None:
        connect_calls.append(kwargs)
        raise AssertionError("authorization denial must precede connection")

    adapter = PostgresqlCampaignLedgerAdapter(
        _profile(),
        ticket=_ticket(
            allowed_actions=["storage.campaign_ledger.read"],
            allowed_commands=[build_campaign_ledger_read_command(PROFILE_ID, None, None)],
        ),
        operator="codex.test",
        purpose="prove authorization precedes PostgreSQL connection",
        connect_factory=forbidden_connect,
    )
    monkeypatch.delenv("CHEM_COMPUTE_TEST_CAMPAIGN_USER", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD", raising=False)

    receipt = adapter.append_transition(request)

    assert receipt.status == "blocked"
    assert receipt.failure_class == "authorization_denied"
    assert receipt.connection_attempted is False
    assert receipt.database_write_performed is False
    with pytest.raises(CampaignLedgerReadError) as denied_read:
        adapter.read_aggregate("campaign.alpha", "task.001")
    assert denied_read.value.failure_class == "authorization_denied"
    assert connect_calls == []


def test_campaign_ledger_revalidates_constructed_request_before_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    valid = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="constructed")
    constructed = CampaignLedgerTransitionRequest.model_construct(
        campaign_id=valid.campaign_id,
        task_key=valid.task_key,
        expected_version=-1,
        action=valid.action,
        actor=valid.actor,
        reason=valid.reason,
        occurred_at=valid.occurred_at,
        idempotency_key=valid.idempotency_key,
        refs=valid.refs,
        parent_lineage=valid.parent_lineage,
    )

    def forbidden_connect(*_args: object, **_kwargs: Any) -> None:
        raise AssertionError("invalid reconstructed requests must not connect")

    monkeypatch.delenv("CHEM_COMPUTE_TEST_CAMPAIGN_USER", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD", raising=False)
    adapter = PostgresqlCampaignLedgerAdapter(
        _profile(),
        ticket=_ticket_for((valid,)),
        operator="codex.test",
        purpose="prove constructed request validation precedes secrets and connect",
        connect_factory=forbidden_connect,
    )

    receipt = adapter.append_transition(constructed)

    assert receipt.status == "failed"
    assert receipt.failure_class == "invalid_transition_request"
    assert receipt.connection_attempted is False


def test_campaign_ledger_command_scopes_bind_canonical_request_and_read_keys() -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="scope")
    changed = request.model_copy(update={"reason": "changed under the same idempotency key"})

    assert build_campaign_ledger_write_command(PROFILE_ID, request) != (
        build_campaign_ledger_write_command(PROFILE_ID, changed)
    )
    assert build_campaign_ledger_read_command(PROFILE_ID, "campaign:a", "task:b") != (
        build_campaign_ledger_read_command(PROFILE_ID, "campaign", "a:task:b")
    )
    assert build_campaign_ledger_read_command(PROFILE_ID, None, None) != (
        build_campaign_ledger_read_command(PROFILE_ID, request.campaign_id, request.task_key)
    )


def test_campaign_ledger_fast_completion_reconstructs_and_lists_active_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = (
        _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register"),
        _request(CampaignLedgerAction.AUTHORIZE, expected_version=1, key="authorize"),
        _request(CampaignLedgerAction.SUBMIT, expected_version=2, key="submit"),
        _request(
            CampaignLedgerAction.COMPLETE_SCHEDULER,
            expected_version=3,
            key="complete",
        ),
    )
    fake = _FakeDatabase()
    adapter = _adapter(fake, requests, monkeypatch)

    registered = adapter.append_transition(requests[0])
    authorized = adapter.append_transition(requests[1])
    submitted = adapter.append_transition(requests[2])

    assert registered.status == "committed"
    assert authorized.status == "committed"
    assert submitted.transition is not None
    assert submitted.transition.projection.state is CampaignLedgerState.SUBMITTED
    assert adapter.list_active_tasks() == (submitted.transition.projection,)
    completed = adapter.append_transition(requests[3])
    assert completed.status == "committed"
    assert completed.transition is not None
    assert completed.transition.projection.state is CampaignLedgerState.SCHEDULER_COMPLETED
    assert adapter.list_active_tasks() == ()
    assert adapter.read_aggregate("campaign.alpha", "task.001") == completed.transition.projection
    assert len(adapter.read_events("campaign.alpha", "task.001")) == 4

    restarted = _adapter(fake, requests, monkeypatch)
    assert (
        restarted.rebuild_aggregate("campaign.alpha", "task.001") == completed.transition.projection
    )
    statements = "\n".join(fake.statements).lower()
    assert "set transaction isolation level read committed" in statements
    assert "pg_advisory_xact_lock(hashtextextended" in statements
    assert "for update" in statements
    isolation_index = next(
        index
        for index, statement in enumerate(fake.statements)
        if "set transaction isolation level read committed" in statement.lower()
    )
    advisory_index = next(
        index
        for index, statement in enumerate(fake.statements)
        if "pg_advisory_xact_lock(hashtextextended" in statement.lower()
    )
    projection_lock_index = next(
        index
        for index, statement in enumerate(fake.statements)
        if "campaign_current_projection" in statement.lower() and "for update" in statement.lower()
    )
    idempotency_index = next(
        index
        for index, statement in enumerate(fake.statements)
        if "idempotency_key" in statement.lower() and "select" in statement.lower()
    )
    event_insert_index = next(
        index
        for index, statement in enumerate(fake.statements)
        if "insert into" in statement.lower() and "campaign_transition_events" in statement.lower()
    )
    projection_upsert_index = next(
        index
        for index, statement in enumerate(fake.statements)
        if "insert into" in statement.lower() and "campaign_current_projection" in statement.lower()
    )
    assert (
        isolation_index
        < advisory_index
        < projection_lock_index
        < idempotency_index
        < event_insert_index
        < projection_upsert_index
    )


def test_campaign_ledger_rejects_projection_without_matching_prior_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    authorize = _request(CampaignLedgerAction.AUTHORIZE, expected_version=1, key="authorize")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (register, authorize), monkeypatch)
    registered = adapter.append_transition(register)
    assert registered.status == "committed"
    projection_row = fake.projections[(register.campaign_id, register.task_key)]
    projection_payload = json.loads(projection_row["projection_json"])
    projection_payload["last_event_sha256"] = "f" * 64
    projection_row["projection_json"] = json.dumps(projection_payload)
    before_events = deepcopy(fake.events)

    receipt = adapter.append_transition(authorize)

    assert receipt.status == "failed"
    assert receipt.failure_class == "transition_rejected"
    assert receipt.connection_attempted is True
    assert receipt.database_write_performed is False
    assert fake.events == before_events


def test_campaign_ledger_corrupt_projection_returns_failed_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    authorize = _request(CampaignLedgerAction.AUTHORIZE, expected_version=1, key="authorize")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (register, authorize), monkeypatch)
    registered = adapter.append_transition(register)
    assert registered.status == "committed"
    projection_row = fake.projections[(register.campaign_id, register.task_key)]
    projection_payload = json.loads(projection_row["projection_json"])
    projection_payload["aggregate_version"] = 0
    projection_row["projection_json"] = json.dumps(projection_payload)
    before_events = deepcopy(fake.events)

    receipt = adapter.append_transition(authorize)

    assert receipt.status == "failed"
    assert receipt.failure_class == "transition_rejected"
    assert receipt.connection_attempted is True
    assert receipt.database_write_performed is False
    assert fake.events == before_events


def test_campaign_ledger_corrupt_idempotent_replay_returns_failed_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (register,), monkeypatch)
    registered = adapter.append_transition(register)
    assert registered.status == "committed"
    replay_projection = json.loads(fake.events[0]["projection_json"])
    replay_projection["allowed_actions"] = []
    fake.events[0]["projection_json"] = json.dumps(replay_projection)

    receipt = adapter.append_transition(register)

    assert receipt.status == "failed"
    assert receipt.failure_class == "transition_rejected"
    assert receipt.connection_attempted is True
    assert receipt.database_write_performed is False
    assert len(fake.events) == 1


def test_campaign_ledger_requires_existing_parent_lineage_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeDatabase()
    parent_request = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="parent-register",
        campaign_id="campaign.parent",
        task_key="task.parent",
    )
    parent_adapter = _adapter(fake, (parent_request,), monkeypatch)
    parent_receipt = parent_adapter.append_transition(parent_request)
    assert parent_receipt.transition is not None
    parent_event = parent_receipt.transition.event
    child_request = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="child-register",
        campaign_id="campaign.child",
        task_key="task.child",
        parent_lineage=CampaignLedgerParentLineage(
            campaign_id=parent_event.campaign_id,
            task_key=parent_event.task_key,
            event_sha256=parent_event.event_sha256,
        ),
    )
    child_adapter = _adapter(fake, (child_request,), monkeypatch)

    child = child_adapter.append_transition(child_request)

    assert child.status == "committed"
    assert child.transition is not None
    assert child.transition.projection.parent_lineage == child_request.parent_lineage

    parent_row = next(
        event for event in fake.events if event["event_sha256"] == parent_event.event_sha256
    )
    tampered_parent_payload = json.loads(parent_row["event_json"])
    tampered_parent_payload["reason"] = "tampered parent payload"
    parent_row["event_json"] = json.dumps(tampered_parent_payload)
    tampered_child = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="tampered-parent",
        campaign_id="campaign.tampered-child",
        task_key="task.tampered-child",
        parent_lineage=child_request.parent_lineage,
    )
    tampered_adapter = _adapter(fake, (tampered_child,), monkeypatch)
    tampered = tampered_adapter.append_transition(tampered_child)
    assert tampered.status == "failed"
    assert tampered.failure_class == "transition_rejected"
    assert tampered.database_write_performed is False

    missing_parent = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="missing-parent",
        campaign_id="campaign.orphan",
        task_key="task.orphan",
        parent_lineage=CampaignLedgerParentLineage(
            campaign_id="campaign.missing",
            task_key="task.missing",
            event_sha256="d" * 64,
        ),
    )
    missing_adapter = _adapter(fake, (missing_parent,), monkeypatch)
    missing = missing_adapter.append_transition(missing_parent)
    assert missing.status == "failed"
    assert missing.failure_class == "transition_rejected"
    assert missing.connection_attempted is True
    assert missing.database_write_performed is False


def test_campaign_ledger_receipts_require_authorization_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="receipt")
    adapter = _adapter(_FakeDatabase(), (request,), monkeypatch)
    committed = adapter.append_transition(request)
    assert committed.transition is not None

    with pytest.raises(ValidationError, match="authorization receipt"):
        CampaignLedgerAppendReceipt(
            status="committed",
            transition=committed.transition,
            connection_attempted=True,
            database_write_performed=True,
        )
    with pytest.raises(ValidationError, match="authorization receipt"):
        CampaignLedgerAppendReceipt(
            status="failed",
            failure_class="transition_rejected",
            connection_attempted=True,
        )


def test_campaign_ledger_authorization_denial_receipt_is_only_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="receipt")
    adapter = _adapter(_FakeDatabase(), (request,), monkeypatch)
    committed = adapter.append_transition(request)
    assert committed.authorization_receipt_ref is not None

    with pytest.raises(ValidationError, match="authorization denial"):
        CampaignLedgerAppendReceipt(
            status="failed",
            failure_class="authorization_denied",
            authorization_receipt_ref=committed.authorization_receipt_ref,
        )


def test_campaign_ledger_stale_version_and_idempotency_conflicts_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    fake = _FakeDatabase()
    stale_request = _request(CampaignLedgerAction.AUTHORIZE, expected_version=0, key="stale")
    different_request = request.model_copy(update={"reason": "different request hash"})
    adapter = _adapter(fake, (request, different_request, stale_request), monkeypatch)

    first = adapter.append_transition(request)
    replay = adapter.append_transition(request)
    conflicting = adapter.append_transition(different_request)
    stale = adapter.append_transition(stale_request)

    assert first.status == "committed"
    assert replay.status == "idempotent_replay"
    assert replay.connection_attempted is True
    assert replay.database_write_performed is False
    assert conflicting.status == "failed"
    assert conflicting.failure_class == "idempotency_key_conflict"
    assert conflicting.connection_attempted is True
    assert conflicting.database_write_performed is False
    assert stale.status == "failed"
    assert stale.failure_class == "aggregate_version_conflict"
    assert stale.connection_attempted is True
    assert stale.database_write_performed is False
    assert len(fake.events) == 1


def test_campaign_ledger_database_event_id_and_transaction_rollback_invariants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="duplicate")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (request,), monkeypatch)
    first = adapter.append_transition(request)
    assert first.status == "committed"
    fake.events[0]["idempotency_key"] = "tampered-idempotency-key"
    fake.projections.clear()

    duplicate = adapter.append_transition(request)

    assert duplicate.failure_class == "postgresql_integrity_error"
    assert duplicate.connection_attempted is True
    assert len(fake.events) == 1

    rollback_fake = _FakeDatabase(fail_projection_upsert=True)
    rollback_adapter = _adapter(rollback_fake, (request,), monkeypatch)
    rolled_back = rollback_adapter.append_transition(request)

    assert rolled_back.failure_class == "postgresql_operational_error"
    assert rollback_fake.events == []
    assert rollback_fake.projections == {}


def test_campaign_ledger_operational_and_secret_failures_do_not_leak_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="failure")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_CAMPAIGN_USER", "campaign-user")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD", "not-for-receipts")

    def unavailable_connect(*_args: object, **_kwargs: Any) -> None:
        raise psycopg.OperationalError("database unavailable")

    adapter = PostgresqlCampaignLedgerAdapter(
        _profile(),
        ticket=_ticket_for((request,)),
        operator="codex.test",
        purpose="prove operational error receipts are safe",
        connect_factory=unavailable_connect,
    )
    operational = adapter.append_transition(request)
    monkeypatch.delenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD")
    secret = adapter.append_transition(request)

    assert operational.failure_class == "postgresql_operational_error"
    assert operational.connection_attempted is True
    assert secret.failure_class == "secret_resolution_failed"
    assert secret.connection_attempted is False
    serialized = operational.model_dump_json() + secret.model_dump_json()
    assert "campaign-user" not in serialized
    assert "not-for-receipts" not in serialized
    assert "database unavailable" not in serialized


def test_campaign_ledger_read_failures_are_not_reported_as_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="read-error")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (request,), monkeypatch)
    committed = adapter.append_transition(request)
    assert committed.status == "committed"
    fake.projections[(request.campaign_id, request.task_key)]["projection_json"] = "not-json"

    with pytest.raises(CampaignLedgerReadError) as corrupt:
        adapter.read_aggregate(request.campaign_id, request.task_key)
    assert corrupt.value.failure_class == "campaign_ledger_contract_error"
    assert str(corrupt.value) == "campaign_ledger_contract_error"

    monkeypatch.setenv("CHEM_COMPUTE_TEST_CAMPAIGN_USER", "campaign-user")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD", "not-for-errors")

    def unavailable_connect(*_args: object, **_kwargs: Any) -> None:
        raise psycopg.OperationalError("database unavailable with not-for-errors")

    unavailable = PostgresqlCampaignLedgerAdapter(
        _profile(),
        ticket=_ticket_for((request,)),
        operator="codex.test",
        purpose="prove read failures stay distinct from missing state",
        connect_factory=unavailable_connect,
    )
    with pytest.raises(CampaignLedgerReadError) as operational:
        unavailable.read_events(request.campaign_id, request.task_key)
    assert operational.value.failure_class == "postgresql_operational_error"
    assert "database unavailable" not in str(operational.value)
    assert "not-for-errors" not in str(operational.value)

    monkeypatch.delenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD")
    with pytest.raises(CampaignLedgerReadError) as secret:
        unavailable.list_active_tasks()
    assert secret.value.failure_class == "secret_resolution_failed"


def test_campaign_ledger_read_events_rejects_tampered_hash_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    authorize = _request(CampaignLedgerAction.AUTHORIZE, expected_version=1, key="authorize")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (register, authorize), monkeypatch)
    assert adapter.append_transition(register).status == "committed"
    assert adapter.append_transition(authorize).status == "committed"
    tampered_event = json.loads(fake.events[1]["event_json"])
    tampered_event["previous_event_sha256"] = "d" * 64
    fake.events[1]["event_json"] = json.dumps(tampered_event)

    with pytest.raises(CampaignLedgerReadError) as corrupt:
        adapter.read_events(register.campaign_id, register.task_key)

    assert corrupt.value.failure_class == "campaign_ledger_contract_error"


def test_campaign_ledger_active_query_rejects_state_projection_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    fake = _FakeDatabase()
    adapter = _adapter(fake, (register,), monkeypatch)
    assert adapter.append_transition(register).status == "committed"
    fake.projections[(register.campaign_id, register.task_key)]["state"] = "running"

    with pytest.raises(CampaignLedgerReadError) as corrupt:
        adapter.list_active_tasks()

    assert corrupt.value.failure_class == "campaign_ledger_contract_error"


def _adapter(
    fake: _FakeDatabase,
    requests: tuple[CampaignLedgerTransitionRequest, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> PostgresqlCampaignLedgerAdapter:
    monkeypatch.setenv("CHEM_COMPUTE_TEST_CAMPAIGN_USER", "campaign-user")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD", "campaign-password")
    return PostgresqlCampaignLedgerAdapter(
        _profile(),
        ticket=_ticket_for(requests),
        operator="codex.test",
        purpose="stateful fake PostgreSQL campaign ledger test",
        connect_factory=fake.connect,
    )


def _profile():
    return build_postgresql_metadata_store_profile(
        profile_id=PROFILE_ID,
        database_uri="postgresql://127.0.0.1:55427/campaign_ledger_task_0172",
        authorization_ref=AUTHORIZATION_ID,
        target_environment=TARGET_ENVIRONMENT,
        schema_name=SCHEMA_NAME,
        username_secret_ref=SecretRef(
            secret_id="secret.task-0172.user",
            env_var="CHEM_COMPUTE_TEST_CAMPAIGN_USER",
            scope=SecretScope.STAGING,
        ),
        password_secret_ref=SecretRef(
            secret_id="secret.task-0172.password",
            env_var="CHEM_COMPUTE_TEST_CAMPAIGN_PASSWORD",
            scope=SecretScope.STAGING,
        ),
    )


def _ticket_for(requests: tuple[CampaignLedgerTransitionRequest, ...]):
    commands = [
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.alpha", "task.001"),
        build_campaign_ledger_read_command(PROFILE_ID, None, None),
        *(build_campaign_ledger_write_command(PROFILE_ID, request) for request in requests),
    ]
    return _ticket(
        allowed_actions=["storage.campaign_ledger.read", "storage.campaign_ledger.write"],
        allowed_commands=commands,
    )


def _ticket(
    *,
    allowed_actions: list[str] | None = None,
    allowed_commands: list[str] | None = None,
):
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=AUTHORIZATION_ID,
            approval_decision_ref="operator.task-0172.fake",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=allowed_actions or ["storage.campaign_ledger.write"],
            runner_profile_refs=[PROFILE_ID],
            allowed_commands=allowed_commands or [],
            resource_limits={"max_storage_mb": 16.0},
            target_environment=TARGET_ENVIRONMENT,
            stop_conditions=["stop on profile or authorization mismatch"],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )


def _request(
    action: CampaignLedgerAction,
    *,
    expected_version: int,
    key: str,
    refs: CampaignLedgerReferences | None = None,
    campaign_id: str = "campaign.alpha",
    task_key: str = "task.001",
    parent_lineage: CampaignLedgerParentLineage | None = None,
) -> CampaignLedgerTransitionRequest:
    default_refs = {
        CampaignLedgerAction.REGISTER: CampaignLedgerReferences(
            lineage_refs=(_ref("campaign.plan"),)
        ),
        CampaignLedgerAction.AUTHORIZE: CampaignLedgerReferences(
            authorization_refs=(_ref("authorization.001"),)
        ),
        CampaignLedgerAction.SUBMIT: CampaignLedgerReferences(
            input_refs=(_ref("input.incar"),),
            runner_receipt_refs=(_ref("runner.receipt.001"),),
            submission_receipt_refs=(_ref("submission.001"),),
            scheduler_job_refs=(_ref("scheduler.job.001"),),
        ),
        CampaignLedgerAction.START: CampaignLedgerReferences(
            evidence_refs=(_ref("evidence.running"),)
        ),
        CampaignLedgerAction.COMPLETE_SCHEDULER: CampaignLedgerReferences(
            evidence_refs=(_ref("evidence.scheduler-completed"),)
        ),
        CampaignLedgerAction.COLLECT: CampaignLedgerReferences(
            output_refs=(_ref("output.collected"),)
        ),
        CampaignLedgerAction.PARSE: CampaignLedgerReferences(
            evidence_refs=(_ref("evidence.parsed"),)
        ),
        CampaignLedgerAction.FAIL: CampaignLedgerReferences(),
        CampaignLedgerAction.CANCEL: CampaignLedgerReferences(),
    }
    return CampaignLedgerTransitionRequest(
        campaign_id=campaign_id,
        task_key=task_key,
        expected_version=expected_version,
        action=action,
        actor="codex.test",
        reason=f"test {action.value}",
        occurred_at=NOW,
        idempotency_key=f"{campaign_id}:{task_key}:{key}",
        refs=default_refs[action] if refs is None else refs,
        parent_lineage=parent_lineage,
    )


def _ref(ref_id: str) -> CampaignLedgerReference:
    return CampaignLedgerReference(ref_id=ref_id, sha256="a" * 64)


class _FakeDatabase:
    def __init__(self, *, fail_projection_upsert: bool = False) -> None:
        self.events: list[dict[str, Any]] = []
        self.projections: dict[tuple[str, str], dict[str, Any]] = {}
        self.statements: list[str] = []
        self.fail_projection_upsert = fail_projection_upsert

    def connect(self, *_args: object, **_kwargs: Any) -> _FakeConnection:
        return _FakeConnection(self)


class _FakeConnection:
    def __init__(self, database: _FakeDatabase) -> None:
        self.database = database

    def __enter__(self) -> _FakeConnection:
        self._snapshot = (deepcopy(self.database.events), deepcopy(self.database.projections))
        return self

    def __exit__(self, exception_type: object, *_args: object) -> None:
        if exception_type is not None:
            self.database.events, self.database.projections = self._snapshot
        return None

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.database)


class _FakeCursor:
    def __init__(self, database: _FakeDatabase) -> None:
        self.database = database
        self.rows: list[tuple[Any, ...]] = []

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: Any, params: tuple[Any, ...] | None = None) -> None:
        statement = str(query)
        normalized = statement.lower()
        self.database.statements.append(statement)
        self.rows = []
        if "idempotency_key" in normalized and "select" in normalized:
            assert params is not None
            campaign_id, task_key, idempotency_key = params
            matching = next(
                (
                    event
                    for event in self.database.events
                    if event["campaign_id"] == campaign_id
                    and event["task_key"] == task_key
                    and event["idempotency_key"] == idempotency_key
                ),
                None,
            )
            self.rows = (
                [] if matching is None else [(matching["event_json"], matching["projection_json"])]
            )
        elif (
            "campaign_current_projection" in normalized
            and "projection_json" in normalized
            and "select" in normalized
        ):
            if params is not None:
                assert params is not None
                projection = self.database.projections.get((str(params[0]), str(params[1])))
                self.rows = [] if projection is None else [(projection["projection_json"],)]
            else:
                self.rows = [
                    (value["state"], value["projection_json"])
                    for value in self.database.projections.values()
                    if value["state"] in {"submitted", "running"}
                ]
        elif "event_sha256 = %s" in normalized and "event_json" in normalized:
            assert params is not None
            if "aggregate_version = %s" in normalized:
                campaign_id, task_key, aggregate_version, event_sha256 = params
            else:
                campaign_id, task_key, event_sha256 = params
                aggregate_version = None
            matching = next(
                (
                    event
                    for event in self.database.events
                    if event["campaign_id"] == campaign_id
                    and event["task_key"] == task_key
                    and (
                        aggregate_version is None or event["aggregate_version"] == aggregate_version
                    )
                    and event["event_sha256"] == event_sha256
                ),
                None,
            )
            self.rows = [] if matching is None else [(matching["event_json"],)]
        elif "event_json" in normalized and "select" in normalized:
            assert params is not None
            campaign_id, task_key = params
            self.rows = [
                (event["event_json"],)
                for event in sorted(
                    self.database.events, key=lambda item: item["aggregate_version"]
                )
                if event["campaign_id"] == campaign_id and event["task_key"] == task_key
            ]
        elif "campaign_transition_events" in normalized and "insert into" in normalized:
            assert params is not None
            (
                event_id,
                campaign_id,
                task_key,
                aggregate_version,
                idempotency_key,
                _request_sha256,
                event_sha256,
                _previous_event_sha256,
                event_json,
                projection_json,
            ) = params
            if any(event["event_id"] == event_id for event in self.database.events):
                raise psycopg.IntegrityError("duplicate event_id")
            self.database.events.append(
                {
                    "event_id": event_id,
                    "campaign_id": campaign_id,
                    "task_key": task_key,
                    "aggregate_version": aggregate_version,
                    "idempotency_key": idempotency_key,
                    "event_sha256": event_sha256,
                    "event_json": event_json,
                    "projection_json": projection_json,
                }
            )
        elif "campaign_current_projection" in normalized and "insert into" in normalized:
            assert params is not None
            if self.database.fail_projection_upsert:
                raise psycopg.OperationalError("injected projection upsert failure")
            (
                campaign_id,
                task_key,
                _aggregate_version,
                state,
                _last_event_sha256,
                projection_json,
            ) = params
            self.database.projections[(campaign_id, task_key)] = {
                "state": state,
                "projection_json": projection_json,
            }

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows
