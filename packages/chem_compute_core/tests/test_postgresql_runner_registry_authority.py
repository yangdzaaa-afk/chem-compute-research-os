from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    DomainRef,
    RunnerQueueState,
    RunnerQueueStatus,
    SecretRef,
    SecretScope,
)
from chem_compute_core.metadata_store import MetadataStoreBackend, MetadataStoreProfile
from chem_compute_core.postgresql_runner_registry import PostgresqlRunnerRegistry
from chem_compute_core.runner_dispatcher import (
    RunnerCapabilities,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
)

from chem_compute_core import postgresql_runner_registry as registry_module


class _Cursor:
    def __init__(self, row: dict[str, Any] | None) -> None:
        self.row = row

    def __enter__(self) -> _Cursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, *_args: object, **_kwargs: object) -> None:
        return None

    def fetchone(self) -> dict[str, Any] | None:
        return self.row


class _Connection:
    def __init__(self, row: dict[str, Any] | None) -> None:
        self.cursor_instance = _Cursor(row)

    def cursor(self, **_kwargs: object) -> _Cursor:
        return self.cursor_instance

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


class _RecordingEngineRunner:
    def __init__(self) -> None:
        self.payload: dict[str, Any] | None = None

    def get_capabilities(self) -> RunnerCapabilities:
        return RunnerCapabilities(
            engine_family="vasp",
            supported_profiles=("local.mock",),
            max_concurrent_runs=1,
            current_load=0,
            available_capacity=1,
        )

    def submit_task(
        self,
        *,
        task_id: str,
        runner_profile_ref: str,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef,
        resource_hints: dict[str, Any],
    ) -> str:
        self.payload = task_payload
        return "run.registry.001"

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        return RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.SUBMITTED)

    def cancel(self, run_id: str) -> RunnerQueueStatus:
        return RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.CANCELLED)

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        return ("artifact.registry.001",)


def _profile() -> MetadataStoreProfile:
    return MetadataStoreProfile(
        profile_id="test.runner.registry",
        backend=MetadataStoreBackend.POSTGRESQL,
        database_uri="postgresql://localhost:5432/chem_compute_test",
        authorization_ref="metadata.auth.registry",
        target_environment="development",
        local_only=False,
        persistent_write_scope="postgresql_schema_only",
        schema_name="test_runner",
        username_secret_ref=SecretRef(
            secret_id="secret.test.db.user",
            env_var="CHEM_COMPUTE_TEST_DB_USER",
            scope=SecretScope.HPC,
        ),
        password_secret_ref=SecretRef(
            secret_id="secret.test.db.password",
            env_var="CHEM_COMPUTE_TEST_DB_PASSWORD",
            scope=SecretScope.HPC,
        ),
        requested_side_effect_level=SideEffectLevel.P4,
    )


def _ticket() -> Any:
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="ticket.registry.001",
            approval_decision_ref="approval.registry.001",
            side_effect_level=SideEffectLevel.P3,
            allowed_actions=["run.submit"],
            runner_profile_refs=["local.mock"],
            target_environment="development",
            stop_conditions=["operator cancel"],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )


def _request() -> RunnerDispatchRequest:
    return RunnerDispatchRequest(
        task_id="task.registry.001",
        campaign_id="campaign.registry.001",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"input": "prepared"},
        authorization_ref=DomainRef(
            ref_id="ticket.registry.001",
            ref_type="authorization",
        ),
        decision_package_ref=DomainRef(
            ref_id="decision.registry.001",
            ref_type="research_decision",
        ),
    )


def _registry(
    monkeypatch: pytest.MonkeyPatch,
    resolver,
) -> PostgresqlRunnerRegistry:
    monkeypatch.setattr(registry_module, "PSYCOPG2_AVAILABLE", True)
    if getattr(registry_module, "psycopg2", None) is None:
        monkeypatch.setattr(
            registry_module,
            "psycopg2",
            SimpleNamespace(extras=SimpleNamespace(RealDictCursor=object)),
        )
    return PostgresqlRunnerRegistry(
        profile=_profile(),
        authorization_ticket_resolver=resolver,
    )


def test_registry_refuses_unresolved_ticket_before_database_or_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = _registry(monkeypatch, lambda _ref: None)
    monkeypatch.setattr(
        registry,
        "_get_connection",
        lambda: pytest.fail("unresolved authorization must stop before database access"),
    )

    result = registry.dispatch_task(_request())

    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "authorization_denied"
    assert "could not be resolved" in result.failure_message


def test_registry_resolves_ticket_and_passes_authorization_to_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ticket = _ticket()
    runner = _RecordingEngineRunner()
    connection = _Connection(
        {"runner_id": "runner.registry.001"}
    )
    registry = _registry(monkeypatch, lambda ref: ticket if ref.ref_id == ticket.authorization_ticket_id else None)
    registry._runner_cache["runner.registry.001"] = runner
    monkeypatch.setattr(registry, "_get_connection", lambda: connection)

    result = registry.dispatch_task(_request())

    assert isinstance(result, RunnerDispatchReceipt)
    assert result.run_id == "run.registry.001"
    assert runner.payload is not None
    assert runner.payload["authorization"]["authorization_id"] == ticket.authorization_ticket_id
    assert runner.payload["authorization"]["authorization_ticket_ref"] == (
        ticket.authorization_ticket_id
    )
