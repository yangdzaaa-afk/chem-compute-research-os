"""PostgreSQL persistence for the core-owned operational campaign ledger.

The adapter persists core transition results.  It does not grant scheduler
submission permission, scientific qualification, claim release, promotion, or
durable fencing authority.
"""

from __future__ import annotations

import json
from hashlib import sha256
from typing import Any, Literal, Self

import psycopg
from chem_compute_core.campaign_ledger import (
    CAMPAIGN_LEDGER_CONTRACT_VERSION,
    CampaignLedgerEvent,
    CampaignLedgerProjection,
    CampaignLedgerTransitionRequest,
    CampaignLedgerTransitionResult,
    apply_campaign_ledger_transition,
    campaign_ledger_event_sha256,
    campaign_ledger_request_sha256,
    rebuild_campaign_ledger_projection,
)
from chem_compute_core.contracts import DomainRef
from chem_compute_core.metadata_store import (
    MetadataStoreMigration,
    MetadataStoreMigrationRunReceipt,
)
from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from chem_compute_ops.postgresql_metadata_store import PostgresqlMetadataStoreAdapter

CampaignLedgerAppendStatus = Literal["blocked", "committed", "failed", "idempotent_replay"]
CampaignLedgerAppendFailureClass = Literal[
    "aggregate_version_conflict",
    "authorization_denied",
    "idempotency_key_conflict",
    "invalid_transition_request",
    "postgresql_integrity_error",
    "postgresql_operational_error",
    "secret_resolution_failed",
    "transition_rejected",
]
CampaignLedgerReadFailureClass = Literal[
    "authorization_denied",
    "campaign_ledger_contract_error",
    "postgresql_operational_error",
    "secret_resolution_failed",
]


class CampaignLedgerReadError(RuntimeError):
    """Sanitized failure from an authorized campaign-ledger read."""

    def __init__(self, failure_class: CampaignLedgerReadFailureClass) -> None:
        super().__init__(failure_class)
        self.failure_class = failure_class


def build_campaign_ledger_write_command(
    profile_id: str,
    request: CampaignLedgerTransitionRequest,
) -> str:
    """Build the exact P4 command scope for one immutable transition request."""

    validated = CampaignLedgerTransitionRequest.model_validate(request.model_dump(mode="json"))
    return f"campaign-ledger.write:{profile_id}:{campaign_ledger_request_sha256(validated)}"


def build_campaign_ledger_read_command(
    profile_id: str,
    campaign_id: str | None,
    task_key: str | None,
) -> str:
    """Build an unambiguous exact or active-list read command scope."""

    if (campaign_id is None) != (task_key is None):
        raise ValueError("campaign ledger reads require both aggregate keys or neither")
    scope_sha256 = sha256(
        _canonical_json(
            {
                "campaign_id": campaign_id,
                "contract_version": CAMPAIGN_LEDGER_CONTRACT_VERSION,
                "task_key": task_key,
            }
        ).encode("utf-8")
    ).hexdigest()
    return f"campaign-ledger.read:{profile_id}:{scope_sha256}"


class CampaignLedgerAppendReceipt(BaseModel):
    """Safe operational receipt for one attempted ledger transition."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: CampaignLedgerAppendStatus
    transition: CampaignLedgerTransitionResult | None = None
    failure_class: CampaignLedgerAppendFailureClass | None = None
    authorization_receipt_ref: DomainRef | None = None
    connection_attempted: bool = False
    database_write_performed: bool = False

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        if self.status == "blocked":
            if (
                self.failure_class != "authorization_denied"
                or self.transition is not None
                or self.authorization_receipt_ref is None
                or self.connection_attempted
                or self.database_write_performed
            ):
                raise ValueError(
                    "blocked campaign ledger receipts require an authorization receipt "
                    "and denial before connect"
                )
        elif self.status == "committed":
            if (
                self.transition is None
                or self.failure_class is not None
                or self.authorization_receipt_ref is None
                or not self.connection_attempted
                or not self.database_write_performed
            ):
                raise ValueError(
                    "committed campaign ledger receipts require an authorization receipt "
                    "and one database write"
                )
        elif self.status == "idempotent_replay":
            if (
                self.transition is None
                or self.failure_class is not None
                or self.authorization_receipt_ref is None
                or not self.connection_attempted
                or self.database_write_performed
            ):
                raise ValueError(
                    "idempotent replays require an authorization receipt and a read-only "
                    "connected transaction"
                )
        elif (
            self.transition is not None
            or self.failure_class is None
            or self.database_write_performed
        ):
            raise ValueError("failed campaign ledger receipts must be non-writing failures")
        if self.status == "failed":
            if self.failure_class == "authorization_denied":
                raise ValueError("authorization denial receipts must use blocked status")
            if self.failure_class == "invalid_transition_request":
                if self.authorization_receipt_ref is not None or self.connection_attempted:
                    raise ValueError("invalid transition requests must fail before authorization")
            elif self.authorization_receipt_ref is None:
                raise ValueError(
                    "authorized campaign ledger failures require an authorization receipt"
                )
        return self


def campaign_ledger_postgresql_migrations() -> tuple[MetadataStoreMigration, ...]:
    """Return the dedicated append-only campaign-ledger migration plan.

    Version two follows the pre-existing generic metadata migration in the
    shared migration history.  The plan remains usable for a fresh dedicated
    schema because the history supports sparse target versions.
    """

    return (
        MetadataStoreMigration(
            migration_id="campaign_ledger.postgresql.0002.authority",
            target_version=2,
            apply_sql=(
                """
                create table {schema}.campaign_transition_events (
                    event_id text primary key,
                    campaign_id text not null,
                    task_key text not null,
                    aggregate_version integer not null check (aggregate_version > 0),
                    idempotency_key text not null,
                    request_sha256 text not null,
                    event_sha256 text not null unique,
                    previous_event_sha256 text,
                    event_json jsonb not null,
                    projection_json jsonb not null,
                    created_at timestamptz not null default now(),
                    unique (campaign_id, task_key, aggregate_version),
                    unique (campaign_id, task_key, idempotency_key)
                )
                """,
                """
                create table {schema}.campaign_current_projection (
                    campaign_id text not null,
                    task_key text not null,
                    aggregate_version integer not null check (aggregate_version > 0),
                    state text not null,
                    last_event_sha256 text not null,
                    projection_json jsonb not null,
                    updated_at timestamptz not null default now(),
                    primary key (campaign_id, task_key)
                )
                """,
                """
                create function {schema}.reject_campaign_transition_event_mutation()
                returns trigger
                language plpgsql
                as $$
                begin
                    raise exception 'campaign transition events are append-only';
                end;
                $$
                """,
                """
                create trigger campaign_transition_events_append_only
                before update or delete on {schema}.campaign_transition_events
                for each row execute function {schema}.reject_campaign_transition_event_mutation()
                """,
            ),
            rollback_sql=(
                """
                drop trigger if exists campaign_transition_events_append_only
                on {schema}.campaign_transition_events
                """,
                "drop function if exists {schema}.reject_campaign_transition_event_mutation()",
                "drop table if exists {schema}.campaign_current_projection",
                "drop table if exists {schema}.campaign_transition_events",
            ),
        ),
    )


class PostgresqlCampaignLedgerAdapter(PostgresqlMetadataStoreAdapter):
    """Authorized PostgreSQL adapter for core campaign-ledger transition results."""

    def apply_campaign_ledger_migrations(self) -> MetadataStoreMigrationRunReceipt:
        """Apply only the dedicated ledger migration through the shared boundary."""

        return self.apply_migrations(campaign_ledger_postgresql_migrations())

    def append_transition(
        self,
        request: CampaignLedgerTransitionRequest,
    ) -> CampaignLedgerAppendReceipt:
        try:
            request = CampaignLedgerTransitionRequest.model_validate(
                request.model_dump(mode="json")
            )
        except ValidationError:
            return CampaignLedgerAppendReceipt(
                status="failed",
                failure_class="invalid_transition_request",
            )
        request_sha256 = campaign_ledger_request_sha256(request)
        command = build_campaign_ledger_write_command(self.profile.profile_id, request)
        authorized, authorization_ref = self._authorize(
            action="storage.campaign_ledger.write",
            command=command,
            authoritative_refs=[
                self.profile.authorization_ref,
                self.profile.profile_id,
                request.campaign_id,
                request.task_key,
                request.idempotency_key,
                request_sha256,
            ],
            include_storage_budget=True,
        )
        if not authorized:
            return self._append_receipt(
                status="blocked",
                authorization_receipt_ref=authorization_ref,
                failure_class="authorization_denied",
            )

        try:
            connection_kwargs = self._connection_kwargs()
        except ValueError:
            return self._append_receipt(
                status="failed",
                authorization_receipt_ref=authorization_ref,
                failure_class="secret_resolution_failed",
            )

        try:
            with (
                self._connect_factory(
                    self.profile.database_uri,
                    **connection_kwargs,
                ) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute("set transaction isolation level read committed")
                cursor.execute(
                    "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (_aggregate_lock_text(request),),
                )
                projection = self._read_projection_for_update(
                    cursor, request.campaign_id, request.task_key
                )
                try:
                    prior_event = self._read_prior_event(cursor, projection)
                    self._validate_parent_lineage(cursor, request)
                except ValueError:
                    return self._append_receipt(
                        status="failed",
                        authorization_receipt_ref=authorization_ref,
                        failure_class="transition_rejected",
                        connection_attempted=True,
                    )
                replay = self._find_idempotent_replay(cursor, request)
                if replay is not None:
                    event, replay_projection = replay
                    if event.request_sha256 == campaign_ledger_request_sha256(request):
                        return self._append_receipt(
                            status="idempotent_replay",
                            authorization_receipt_ref=authorization_ref,
                            transition=CampaignLedgerTransitionResult(
                                event=event,
                                projection=replay_projection,
                            ),
                            connection_attempted=True,
                        )
                    return self._append_receipt(
                        status="failed",
                        authorization_receipt_ref=authorization_ref,
                        failure_class="idempotency_key_conflict",
                        connection_attempted=True,
                    )
                current_version = projection.aggregate_version if projection is not None else 0
                if request.expected_version != current_version:
                    return self._append_receipt(
                        status="failed",
                        authorization_receipt_ref=authorization_ref,
                        failure_class="aggregate_version_conflict",
                        connection_attempted=True,
                    )
                try:
                    transition = apply_campaign_ledger_transition(
                        projection,
                        request,
                        prior_event=prior_event,
                    )
                except ValueError:
                    return self._append_receipt(
                        status="failed",
                        authorization_receipt_ref=authorization_ref,
                        failure_class="transition_rejected",
                        connection_attempted=True,
                    )
                self._insert_event(cursor, transition)
                self._upsert_projection(cursor, transition.projection)
        except psycopg.IntegrityError:
            return self._append_receipt(
                status="failed",
                authorization_receipt_ref=authorization_ref,
                failure_class="postgresql_integrity_error",
                connection_attempted=True,
            )
        except psycopg.Error:
            return self._append_receipt(
                status="failed",
                authorization_receipt_ref=authorization_ref,
                failure_class="postgresql_operational_error",
                connection_attempted=True,
            )
        except (TypeError, ValueError, ValidationError):
            return self._append_receipt(
                status="failed",
                authorization_receipt_ref=authorization_ref,
                failure_class="transition_rejected",
                connection_attempted=True,
            )

        return self._append_receipt(
            status="committed",
            authorization_receipt_ref=authorization_ref,
            transition=transition,
            connection_attempted=True,
            database_write_performed=True,
        )

    def read_aggregate(self, campaign_id: str, task_key: str) -> CampaignLedgerProjection | None:
        self._read_authorized(campaign_id, task_key)
        try:
            connection_kwargs = self._connection_kwargs()
        except ValueError:
            raise CampaignLedgerReadError("secret_resolution_failed") from None
        try:
            with (
                self._connect_factory(self.profile.database_uri, **connection_kwargs) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(
                    self._schema_sql(
                        """
                            select projection_json
                            from {schema}.campaign_current_projection
                            where campaign_id = %s and task_key = %s
                            """
                    ),
                    (campaign_id, task_key),
                )
                row = cursor.fetchone()
                if row is None:
                    return None
                projection = CampaignLedgerProjection.model_validate(_json_value(row[0]))
                prior_event = self._read_prior_event(cursor, projection)
                if prior_event is None:
                    raise ValueError("campaign ledger projection requires a prior event")
                CampaignLedgerTransitionResult(event=prior_event, projection=projection)
                return projection
        except psycopg.Error:
            raise CampaignLedgerReadError("postgresql_operational_error") from None
        except (TypeError, ValueError, ValidationError):
            raise CampaignLedgerReadError("campaign_ledger_contract_error") from None

    def read_events(self, campaign_id: str, task_key: str) -> tuple[CampaignLedgerEvent, ...]:
        self._read_authorized(campaign_id, task_key)
        try:
            connection_kwargs = self._connection_kwargs()
        except ValueError:
            raise CampaignLedgerReadError("secret_resolution_failed") from None
        try:
            with (
                self._connect_factory(self.profile.database_uri, **connection_kwargs) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(
                    self._schema_sql(
                        """
                            select event_json
                            from {schema}.campaign_transition_events
                            where campaign_id = %s and task_key = %s
                            order by aggregate_version
                            """
                    ),
                    (campaign_id, task_key),
                )
                rows = cursor.fetchall()
                events = tuple(
                    CampaignLedgerEvent.model_validate(_json_value(row[0])) for row in rows
                )
                if events:
                    rebuild_campaign_ledger_projection(events)
                return events
        except psycopg.Error:
            raise CampaignLedgerReadError("postgresql_operational_error") from None
        except (TypeError, ValueError, ValidationError):
            raise CampaignLedgerReadError("campaign_ledger_contract_error") from None

    def rebuild_aggregate(self, campaign_id: str, task_key: str) -> CampaignLedgerProjection | None:
        events = self.read_events(campaign_id, task_key)
        if not events:
            return None
        try:
            return rebuild_campaign_ledger_projection(events)
        except (TypeError, ValueError, ValidationError):
            raise CampaignLedgerReadError("campaign_ledger_contract_error") from None

    def list_active_tasks(self) -> tuple[CampaignLedgerProjection, ...]:
        self._read_authorized(None, None)
        try:
            connection_kwargs = self._connection_kwargs()
        except ValueError:
            raise CampaignLedgerReadError("secret_resolution_failed") from None
        try:
            with (
                self._connect_factory(self.profile.database_uri, **connection_kwargs) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(
                    self._schema_sql(
                        """
                            select state, projection_json
                            from {schema}.campaign_current_projection
                            where state in ('submitted', 'running')
                            order by campaign_id, task_key
                            """
                    )
                )
                rows = cursor.fetchall()
                projections: list[CampaignLedgerProjection] = []
                for row in rows:
                    stored_state = str(row[0])
                    projection = CampaignLedgerProjection.model_validate(_json_value(row[1]))
                    if stored_state != projection.state.value or projection.state.value not in {
                        "submitted",
                        "running",
                    }:
                        raise ValueError(
                            "campaign ledger active projection state does not match stored state"
                        )
                    prior_event = self._read_prior_event(cursor, projection)
                    if prior_event is None:
                        raise ValueError("campaign ledger projection requires a prior event")
                    CampaignLedgerTransitionResult(event=prior_event, projection=projection)
                    projections.append(projection)
                return tuple(projections)
        except psycopg.Error:
            raise CampaignLedgerReadError("postgresql_operational_error") from None
        except (TypeError, ValueError, ValidationError):
            raise CampaignLedgerReadError("campaign_ledger_contract_error") from None

    def _read_authorized(self, campaign_id: str | None, task_key: str | None) -> None:
        authorized, _ = self._authorize(
            action="storage.campaign_ledger.read",
            command=build_campaign_ledger_read_command(
                self.profile.profile_id,
                campaign_id,
                task_key,
            ),
            authoritative_refs=[
                self.profile.authorization_ref,
                self.profile.profile_id,
                *(
                    (campaign_id, task_key)
                    if campaign_id is not None and task_key is not None
                    else ()
                ),
            ],
            include_storage_budget=False,
        )
        if not authorized:
            raise CampaignLedgerReadError("authorization_denied")

    def _read_projection_for_update(
        self, cursor: Any, campaign_id: str, task_key: str
    ) -> CampaignLedgerProjection | None:
        cursor.execute(
            self._schema_sql(
                """
                select projection_json
                from {schema}.campaign_current_projection
                where campaign_id = %s and task_key = %s
                for update
                """
            ),
            (campaign_id, task_key),
        )
        row = cursor.fetchone()
        return CampaignLedgerProjection.model_validate(_json_value(row[0])) if row else None

    def _find_idempotent_replay(
        self, cursor: Any, request: CampaignLedgerTransitionRequest
    ) -> tuple[CampaignLedgerEvent, CampaignLedgerProjection] | None:
        cursor.execute(
            self._schema_sql(
                """
                select event_json, projection_json
                from {schema}.campaign_transition_events
                where campaign_id = %s and task_key = %s and idempotency_key = %s
                """
            ),
            (request.campaign_id, request.task_key, request.idempotency_key),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return (
            CampaignLedgerEvent.model_validate(_json_value(row[0])),
            CampaignLedgerProjection.model_validate(_json_value(row[1])),
        )

    def _read_prior_event(
        self,
        cursor: Any,
        projection: CampaignLedgerProjection | None,
    ) -> CampaignLedgerEvent | None:
        if projection is None:
            return None
        cursor.execute(
            self._schema_sql(
                """
                select event_json
                from {schema}.campaign_transition_events
                where campaign_id = %s
                  and task_key = %s
                  and aggregate_version = %s
                  and event_sha256 = %s
                """
            ),
            (
                projection.campaign_id,
                projection.task_key,
                projection.aggregate_version,
                projection.last_event_sha256,
            ),
        )
        row = cursor.fetchone()
        if row is None:
            raise ValueError("campaign ledger projection has no matching prior event")
        event = CampaignLedgerEvent.model_validate(_json_value(row[0]))
        if (
            event.campaign_id != projection.campaign_id
            or event.task_key != projection.task_key
            or event.aggregate_version != projection.aggregate_version
            or event.event_sha256 != projection.last_event_sha256
        ):
            raise ValueError("campaign ledger prior event does not match projection")
        return event

    def _validate_parent_lineage(
        self,
        cursor: Any,
        request: CampaignLedgerTransitionRequest,
    ) -> None:
        parent = request.parent_lineage
        if parent is None:
            return
        cursor.execute(
            self._schema_sql(
                """
                select event_json
                from {schema}.campaign_transition_events
                where campaign_id = %s
                  and task_key = %s
                  and event_sha256 = %s
                """
            ),
            (parent.campaign_id, parent.task_key, parent.event_sha256),
        )
        row = cursor.fetchone()
        if row is None:
            raise ValueError("campaign ledger parent lineage event does not exist")
        event = CampaignLedgerEvent.model_validate(_json_value(row[0]))
        if (
            event.campaign_id != parent.campaign_id
            or event.task_key != parent.task_key
            or event.event_sha256 != parent.event_sha256
            or event.event_sha256 != campaign_ledger_event_sha256(event)
        ):
            raise ValueError("campaign ledger parent lineage event is invalid")

    def _insert_event(self, cursor: Any, transition: CampaignLedgerTransitionResult) -> None:
        event = transition.event
        cursor.execute(
            self._schema_sql(
                """
                insert into {schema}.campaign_transition_events
                (
                    event_id, campaign_id, task_key, aggregate_version, idempotency_key,
                    request_sha256, event_sha256, previous_event_sha256, event_json, projection_json
                )
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                """
            ),
            (
                event.event_sha256,
                event.campaign_id,
                event.task_key,
                event.aggregate_version,
                event.idempotency_key,
                event.request_sha256,
                event.event_sha256,
                event.previous_event_sha256,
                _canonical_json(event.model_dump(mode="json")),
                _canonical_json(transition.projection.model_dump(mode="json")),
            ),
        )

    def _upsert_projection(self, cursor: Any, projection: CampaignLedgerProjection) -> None:
        cursor.execute(
            self._schema_sql(
                """
                insert into {schema}.campaign_current_projection
                (campaign_id, task_key, aggregate_version, state, last_event_sha256, projection_json)
                values (%s, %s, %s, %s, %s, %s::jsonb)
                on conflict (campaign_id, task_key) do update
                set aggregate_version = excluded.aggregate_version,
                    state = excluded.state,
                    last_event_sha256 = excluded.last_event_sha256,
                    projection_json = excluded.projection_json,
                    updated_at = now()
                """
            ),
            (
                projection.campaign_id,
                projection.task_key,
                projection.aggregate_version,
                projection.state.value,
                projection.last_event_sha256,
                _canonical_json(projection.model_dump(mode="json")),
            ),
        )

    def _append_receipt(
        self,
        *,
        status: CampaignLedgerAppendStatus,
        authorization_receipt_ref: DomainRef,
        transition: CampaignLedgerTransitionResult | None = None,
        failure_class: CampaignLedgerAppendFailureClass | None = None,
        connection_attempted: bool = False,
        database_write_performed: bool = False,
    ) -> CampaignLedgerAppendReceipt:
        return CampaignLedgerAppendReceipt(
            status=status,
            transition=transition,
            failure_class=failure_class,
            authorization_receipt_ref=authorization_receipt_ref,
            connection_attempted=connection_attempted,
            database_write_performed=database_write_performed,
        )


def _aggregate_lock_text(request: CampaignLedgerTransitionRequest) -> str:
    return _canonical_json(
        {
            "campaign_id": request.campaign_id,
            "contract_version": CAMPAIGN_LEDGER_CONTRACT_VERSION,
            "task_key": request.task_key,
        }
    )


def _canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _json_value(value: object) -> object:
    return json.loads(value) if isinstance(value, str) else value
