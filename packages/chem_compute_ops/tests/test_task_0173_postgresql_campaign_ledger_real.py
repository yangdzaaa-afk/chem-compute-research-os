"""Authorized isolated PostgreSQL acceptance for TASK-0173.

This selector proves provider-sensitive campaign-ledger behavior only. It does
not promote the capability, grant scheduler submission, science success, or
claim-release authority.
"""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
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
from chem_compute_ops.postgresql_campaign_ledger import (
    PostgresqlCampaignLedgerAdapter,
    build_campaign_ledger_read_command,
    build_campaign_ledger_write_command,
    campaign_ledger_postgresql_migrations,
)

PROFILE_ID = "campaign-ledger.postgresql.task-0173-v3"
AUTHORIZATION_ID = "auth.task-0173-postgresql-campaign-ledger-20260721-v3"
TARGET_ENVIRONMENT = "database:postgresql:task-0173-v3"
SCHEMA_NAME = "task_0173_v3"
DATABASE_NAME = "chem_compute_task0173_v3"
HOST = "127.0.0.1"
PORT = 55430
NOW = datetime(2026, 7, 21, 10, 0, tzinfo=UTC)
USER_ENV = "CHEM_COMPUTE_TASK0173_POSTGRES_USER"
PASSWORD_ENV = "CHEM_COMPUTE_TASK0173_POSTGRES_PASSWORD"
URI_ENV = "CHEM_COMPUTE_TASK0173_POSTGRES_URI"


def _require_real_profile() -> str:
    database_uri = os.getenv(URI_ENV)
    if not database_uri:
        pytest.skip("TASK-0173 isolated PostgreSQL acceptance profile is not configured")
    if not os.getenv(USER_ENV) or not os.getenv(PASSWORD_ENV):
        pytest.skip("TASK-0173 credential environment is incomplete")
    return database_uri


class _FailAfterEventInsertAdapter(PostgresqlCampaignLedgerAdapter):
    """Test-only subclass: inject failure after event insert, before projection."""

    def _upsert_projection(self, cursor: Any, projection: Any) -> None:
        del cursor, projection
        raise psycopg.OperationalError("task0173_injected_projection_upsert_failure")


def test_task_0173_postgresql_campaign_ledger_real_acceptance() -> None:
    database_uri = _require_real_profile()
    migrations = campaign_ledger_postgresql_migrations()
    password = os.environ[PASSWORD_ENV]
    username = os.environ[USER_ENV]

    parent_register = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="parent-register",
        campaign_id="campaign.parent",
        task_key="task.parent",
    )
    register = _request(CampaignLedgerAction.REGISTER, expected_version=0, key="register")
    authorize = _request(CampaignLedgerAction.AUTHORIZE, expected_version=1, key="authorize")
    authorize_conflict = authorize.model_copy(
        update={
            "reason": "same-version concurrent conflict",
            "idempotency_key": "authorize-conflict",
        }
    )
    submit = _request(CampaignLedgerAction.SUBMIT, expected_version=2, key="submit")
    stale = _request(CampaignLedgerAction.AUTHORIZE, expected_version=0, key="stale")
    terminal_reopen = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="terminal-reopen",
        campaign_id="campaign.terminal",
        task_key="task.terminal",
    )
    fail_terminal = _request(
        CampaignLedgerAction.FAIL,
        expected_version=1,
        key="fail-terminal",
        campaign_id="campaign.terminal",
        task_key="task.terminal",
    )
    reopen_after_fail = _request(
        CampaignLedgerAction.AUTHORIZE,
        expected_version=2,
        key="reopen-after-fail",
        campaign_id="campaign.terminal",
        task_key="task.terminal",
    )
    rollback_request = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="rollback-inject",
        campaign_id="campaign.rollback",
        task_key="task.rollback",
    )
    child_request = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="child-register",
        campaign_id="campaign.child",
        task_key="task.child",
        parent_lineage=CampaignLedgerParentLineage(
            campaign_id=parent_register.campaign_id,
            task_key=parent_register.task_key,
            event_sha256="0" * 64,  # replaced after parent commit
        ),
    )

    planned_requests = [
        parent_register,
        register,
        authorize,
        authorize_conflict,
        submit,
        stale,
        terminal_reopen,
        fail_terminal,
        reopen_after_fail,
        rollback_request,
        child_request,
    ]
    profile = _profile(database_uri=database_uri)
    ticket = _ticket_for([*planned_requests, register])  # register race uses same request twice
    adapter = PostgresqlCampaignLedgerAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="TASK-0173 isolated PostgreSQL campaign ledger acceptance",
    )

    migrate = adapter.apply_campaign_ledger_migrations()
    assert migrate.status == "applied"
    assert migrate.applied_versions == (2,) or migrate.idempotent_replay is True
    print("TASK0173_MIGRATION_TARGET_2_OK")

    # Seed one event so trigger probes have a row target.
    seeded = adapter.append_transition(parent_register)
    assert seeded.status == "committed"
    assert seeded.transition is not None
    parent_event = seeded.transition.event
    child_request = child_request.model_copy(
        update={
            "parent_lineage": CampaignLedgerParentLineage(
                campaign_id=parent_event.campaign_id,
                task_key=parent_event.task_key,
                event_sha256=parent_event.event_sha256,
            )
        }
    )
    # Rebuild ticket for updated child request hash after parent event is known.
    ticket = _ticket_for(
        [
            parent_register,
            register,
            authorize,
            authorize_conflict,
            submit,
            stale,
            terminal_reopen,
            fail_terminal,
            reopen_after_fail,
            rollback_request,
            child_request,
        ]
    )
    adapter = PostgresqlCampaignLedgerAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="TASK-0173 isolated PostgreSQL campaign ledger acceptance",
    )

    with (
        psycopg.connect(
            database_uri,
            user=username,
            password=password,
            connect_timeout=10,
        ) as connection,
        connection.cursor() as cursor,
    ):
        # Direct UPDATE of an existing event row must be refused by the append-only trigger.
        with pytest.raises(psycopg.Error) as update_error:
            cursor.execute(
                f'update "{SCHEMA_NAME}".campaign_transition_events '
                "set request_sha256 = request_sha256 "
                "where event_id = %s",
                (parent_event.event_sha256,),
            )
        assert "append-only" in str(update_error.value).lower()
        connection.rollback()
        print("TASK0173_APPEND_ONLY_UPDATE_REFUSED")

        with pytest.raises(psycopg.Error) as delete_error:
            cursor.execute(
                f'delete from "{SCHEMA_NAME}".campaign_transition_events where event_id = %s',
                (parent_event.event_sha256,),
            )
        assert "append-only" in str(delete_error.value).lower()
        connection.rollback()
        print("TASK0173_APPEND_ONLY_DELETE_REFUSED")

    # Concurrent identical register: one commit, one idempotent replay.
    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def _race_register() -> None:
        local = PostgresqlCampaignLedgerAdapter(
            profile,
            ticket=ticket,
            operator="yangz / Codex",
            purpose="TASK-0173 concurrent register race",
        )
        barrier.wait(timeout=30)
        receipt = local.append_transition(register)
        with lock:
            results.append(receipt.status)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_race_register) for _ in range(2)]
        for future in futures:
            future.result(timeout=60)
    assert sorted(results) in (
        ["committed", "idempotent_replay"],
        ["idempotent_replay", "committed"],
    )
    print("TASK0173_CONCURRENT_REGISTER_OK")

    first_authorize = adapter.append_transition(authorize)
    assert first_authorize.status == "committed"

    # Spec: race two same-version authorize clients on a dedicated aggregate.
    race_a = _request(
        CampaignLedgerAction.REGISTER,
        expected_version=0,
        key="race-a-register",
        campaign_id="campaign.race",
        task_key="task.race",
    )
    race_auth_a = _request(
        CampaignLedgerAction.AUTHORIZE,
        expected_version=1,
        key="race-auth-a",
        campaign_id="campaign.race",
        task_key="task.race",
    )
    race_auth_b = _request(
        CampaignLedgerAction.AUTHORIZE,
        expected_version=1,
        key="race-auth-b",
        campaign_id="campaign.race",
        task_key="task.race",
        refs=CampaignLedgerReferences(authorization_refs=(_ref("authorization.race-b"),)),
    )
    ticket = _ticket_for(
        [
            parent_register,
            register,
            authorize,
            authorize_conflict,
            submit,
            stale,
            terminal_reopen,
            fail_terminal,
            reopen_after_fail,
            rollback_request,
            child_request,
            race_a,
            race_auth_a,
            race_auth_b,
        ]
    )
    adapter = PostgresqlCampaignLedgerAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="TASK-0173 isolated PostgreSQL campaign ledger acceptance",
    )
    assert adapter.append_transition(race_a).status == "committed"

    conflict_results: list[str] = []
    barrier2 = threading.Barrier(2)

    def _race_same_version_authorize(request: CampaignLedgerTransitionRequest) -> None:
        local = PostgresqlCampaignLedgerAdapter(
            profile,
            ticket=ticket,
            operator="yangz / Codex",
            purpose="TASK-0173 concurrent same-version authorize",
        )
        barrier2.wait(timeout=30)
        receipt = local.append_transition(request)
        label = (
            receipt.status if receipt.status != "failed" else (receipt.failure_class or "failed")
        )
        with lock:
            conflict_results.append(label)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(_race_same_version_authorize, race_auth_a),
            pool.submit(_race_same_version_authorize, race_auth_b),
        ]
        for future in futures:
            future.result(timeout=60)
    assert "committed" in conflict_results
    assert "aggregate_version_conflict" in conflict_results
    print("TASK0173_CONCURRENT_VERSION_CONFLICT_OK")

    # Stale version and terminal reopen refusals on main aggregate path.
    stale_receipt = adapter.append_transition(stale)
    assert stale_receipt.status == "failed"
    assert stale_receipt.failure_class == "aggregate_version_conflict"

    assert adapter.append_transition(terminal_reopen).status == "committed"
    assert adapter.append_transition(fail_terminal).status == "committed"
    reopen = adapter.append_transition(reopen_after_fail)
    assert reopen.status == "failed"
    assert reopen.failure_class == "transition_rejected"

    # Parent lineage validation for child aggregate.
    child = adapter.append_transition(child_request)
    assert child.status == "committed"
    assert child.transition is not None
    assert child.transition.projection.parent_lineage == child_request.parent_lineage

    # Active submitted state.
    assert adapter.append_transition(submit).status == "committed"
    active = adapter.list_active_tasks()
    assert any(
        item.campaign_id == submit.campaign_id and item.task_key == submit.task_key
        for item in active
    )
    assert all(
        item.state in {CampaignLedgerState.SUBMITTED, CampaignLedgerState.RUNNING}
        for item in active
    )

    # Fresh client reconstruction / event-chain rebuild.
    fresh = PostgresqlCampaignLedgerAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="TASK-0173 fresh client rebuild",
    )
    rebuilt = fresh.rebuild_aggregate(register.campaign_id, register.task_key)
    current = fresh.read_aggregate(register.campaign_id, register.task_key)
    events = fresh.read_events(register.campaign_id, register.task_key)
    assert rebuilt is not None and current is not None
    assert rebuilt == current
    assert len(events) >= 3
    print("TASK0173_FRESH_CLIENT_REPLAY_OK")

    # Injected post-event failure must roll back the whole transaction.
    failing = _FailAfterEventInsertAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="TASK-0173 transaction rollback injection",
    )
    rolled = failing.append_transition(rollback_request)
    assert rolled.status == "failed"
    assert rolled.failure_class == "postgresql_operational_error"
    assert rolled.database_write_performed is False
    assert fresh.read_aggregate(rollback_request.campaign_id, rollback_request.task_key) is None
    assert fresh.read_events(rollback_request.campaign_id, rollback_request.task_key) == ()
    print("TASK0173_TRANSACTION_ROLLBACK_OK")

    # Migration rollback to version 0.
    rollback = adapter.rollback_migrations(migrations, target_version=0)
    assert rollback.status == "rolled_back"
    assert rollback.rolled_back_versions == (2,) or 2 in rollback.rolled_back_versions
    print("TASK0173_MIGRATION_TARGET_0_OK")

    with (
        psycopg.connect(
            database_uri,
            user=username,
            password=password,
            connect_timeout=10,
        ) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            """
            select count(*) from information_schema.tables
            where table_schema = %s
              and table_name in ('campaign_transition_events', 'campaign_current_projection')
            """,
            (SCHEMA_NAME,),
        )
        remaining_tables = cursor.fetchone()
        assert remaining_tables is not None
        assert remaining_tables[0] == 0
        cursor.execute(
            """
            select count(*) from pg_proc p
            join pg_namespace n on n.oid = p.pronamespace
            where n.nspname = %s
              and p.proname = 'reject_campaign_transition_event_mutation'
            """,
            (SCHEMA_NAME,),
        )
        remaining_functions = cursor.fetchone()
        assert remaining_functions is not None
        assert remaining_functions[0] == 0
        cursor.execute(
            """
            select pg_database_size(%s)
            """,
            (DATABASE_NAME,),
        )
        size_row = cursor.fetchone()
        assert size_row is not None
        assert int(size_row[0]) <= 16 * 1024 * 1024
        print("TASK0173_RESOURCE_AUDIT_OK")

    receipts = [
        adapter.get_authorization_receipt(ref) for ref in adapter.authorization_receipt_refs()
    ]
    serialized = "".join(receipt.model_dump_json() for receipt in receipts)
    assert password not in serialized
    assert username not in serialized
    assert "postgresql://" not in serialized.lower() or password not in serialized
    print("TASK0173_CREDENTIAL_REDACTION_OK")


def _profile(*, database_uri: str):
    return build_postgresql_metadata_store_profile(
        profile_id=PROFILE_ID,
        database_uri=database_uri,
        authorization_ref=AUTHORIZATION_ID,
        target_environment=TARGET_ENVIRONMENT,
        schema_name=SCHEMA_NAME,
        username_secret_ref=SecretRef(
            secret_id="secret.task-0173.postgresql.user",
            env_var=USER_ENV,
            scope=SecretScope.STAGING,
        ),
        password_secret_ref=SecretRef(
            secret_id="secret.task-0173.postgresql.password",
            env_var=PASSWORD_ENV,
            scope=SecretScope.STAGING,
        ),
        max_storage_mb=16.0,
    )


def _ticket_for(requests: list[CampaignLedgerTransitionRequest]):
    read_commands = [
        build_campaign_ledger_read_command(PROFILE_ID, None, None),
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.alpha", "task.001"),
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.parent", "task.parent"),
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.child", "task.child"),
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.race", "task.race"),
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.rollback", "task.rollback"),
        build_campaign_ledger_read_command(PROFILE_ID, "campaign.terminal", "task.terminal"),
    ]
    write_commands = [
        build_campaign_ledger_write_command(PROFILE_ID, request) for request in requests
    ]
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=AUTHORIZATION_ID,
            approval_decision_ref="operator.task-0173.postgresql-acceptance",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=[
                "storage.metadata.migrate",
                "storage.metadata.rollback",
                "storage.campaign_ledger.read",
                "storage.campaign_ledger.write",
            ],
            runner_profile_refs=[PROFILE_ID],
            allowed_commands=[
                f"metadata.migrate:{PROFILE_ID}:2",
                f"metadata.rollback:{PROFILE_ID}:0",
                *read_commands,
                *write_commands,
            ],
            resource_limits={"max_storage_mb": 16.0},
            target_environment=TARGET_ENVIRONMENT,
            stop_conditions=[
                "stop on profile or authorization mismatch",
                "stop on credential leakage",
                "stop on cleanup mismatch",
            ],
            expires_at=datetime.now(UTC) + timedelta(hours=2),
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
        CampaignLedgerAction.FAIL: CampaignLedgerReferences(),
        CampaignLedgerAction.CANCEL: CampaignLedgerReferences(),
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
    }
    return CampaignLedgerTransitionRequest(
        campaign_id=campaign_id,
        task_key=task_key,
        expected_version=expected_version,
        action=action,
        actor="yangz / Codex",
        reason=f"task-0173 {action.value} {key}",
        occurred_at=NOW,
        idempotency_key=f"{campaign_id}:{task_key}:{key}",
        refs=default_refs[action] if refs is None else refs,
        parent_lineage=parent_lineage,
    )


def _ref(ref_id: str) -> CampaignLedgerReference:
    return CampaignLedgerReference(ref_id=ref_id, sha256="a" * 64)
