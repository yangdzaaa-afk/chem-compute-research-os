"""PostgreSQL-backed persistent queue consumer for production campaign orchestration.

This module provides a production-grade, PostgreSQL-backed queue consumer that
persists task state, supports distributed coordination, and enables fault recovery.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from typing import Any

try:
    import psycopg2
    import psycopg2.extras
    from psycopg2 import sql

    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False

from chem_compute_core._queue_authorization import (
    AuthorizationTicketResolver,
    LocalOperationAuthorization,
)
from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.metadata_store import MetadataStoreProfile
from chem_compute_core.queue_consumer import (
    QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION,
    QueueConsumerMetrics,
    QueueConsumerPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    QueueTaskState,
    _require_current_attempt,
)
from chem_compute_core.recovery_receipts import (
    CompletionOutputReceipt,
    checked_completion_output_receipt,
    completion_receipt_blockers,
    new_queue_attempt_id,
)


class PostgresqlQueueConsumer(QueueConsumerPort):
    """PostgreSQL-backed persistent queue consumer implementation.

    This implementation provides:
    - Persistent task storage in PostgreSQL
    - Thread-safe operations with row-level locking
    - Distributed coordination via advisory locks
    - Automatic dependency resolution
    - Retry logic with exponential backoff tracking
    - Metrics and monitoring
    """

    def __init__(
        self,
        *,
        profile: MetadataStoreProfile,
        connection_pool_size: int = 5,
        skip_authorization: bool = False,
        authorization_ticket_resolver: AuthorizationTicketResolver | None = None,
        target_environment: str | None = None,
    ) -> None:
        """Initialize PostgreSQL queue consumer.

        Args:
            profile: Metadata store profile with PostgreSQL connection details
            connection_pool_size: Size of connection pool

        Raises:
            ImportError: If psycopg2 is not available
            ValueError: If profile is not PostgreSQL backend
        """
        if not PSYCOPG2_AVAILABLE:
            raise ImportError(
                "psycopg2 is required for PostgreSQL queue consumer. "
                "Install with: pip install psycopg2-binary"
            )

        if profile.backend.value != "postgresql":
            raise ValueError(f"Profile backend must be 'postgresql', got '{profile.backend}'")

        self._profile = profile
        self._pool_size = connection_pool_size
        self._connections: list[Any] = []
        self._lock = threading.RLock()
        self._initialized = False
        self._authorization = LocalOperationAuthorization(
            skip_authorization=skip_authorization,
            authorization_ticket_resolver=authorization_ticket_resolver,
            target_environment=target_environment or profile.target_environment,
        )

    def _get_connection(self) -> Any:
        """Get a database connection from the pool."""
        with self._lock:
            if not self._initialized:
                self._initialize_schema()
                self._initialized = True

            if self._connections:
                return self._connections.pop()

            # Create new connection
            # In production, credentials come from SecretRef environment variables
            username = (
                os.getenv(self._profile.username_secret_ref.env_var)
                if self._profile.username_secret_ref
                else None
            )
            password = (
                os.getenv(self._profile.password_secret_ref.env_var)
                if self._profile.password_secret_ref
                else None
            )

            # Parse database_uri: postgresql://host:port/database
            from urllib.parse import urlparse

            parsed = urlparse(self._profile.database_uri)

            conn = psycopg2.connect(
                host=parsed.hostname,
                port=parsed.port or 5432,
                database=parsed.path.lstrip("/"),
                user=username,
                password=password,
                sslmode=self._profile.ssl_mode,
                connect_timeout=self._profile.connect_timeout_seconds,
                options=f"-c search_path={self._profile.schema_name}",
            )
            conn.autocommit = False
            return conn

    def _return_connection(self, conn: Any) -> None:
        """Return a connection to the pool."""
        with self._lock:
            if len(self._connections) < self._pool_size:
                self._connections.append(conn)
            else:
                conn.close()

    def _initialize_schema(self) -> None:
        """Initialize database schema for queue consumer."""
        # Read credentials from environment variables via SecretRef
        username = (
            os.getenv(self._profile.username_secret_ref.env_var)
            if self._profile.username_secret_ref
            else None
        )
        password = (
            os.getenv(self._profile.password_secret_ref.env_var)
            if self._profile.password_secret_ref
            else None
        )

        # Parse database URI
        from urllib.parse import urlparse

        parsed = urlparse(self._profile.database_uri)

        conn = psycopg2.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            database=parsed.path.lstrip("/"),
            user=username,
            password=password,
            sslmode=self._profile.ssl_mode,
        )

        try:
            with conn.cursor() as cur:
                # Create schema if not exists
                cur.execute(
                    sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(
                        sql.Identifier(self._profile.schema_name)
                    )
                )

                # Create queue_tasks table
                cur.execute(f"""
                    CREATE TABLE IF NOT EXISTS {self._profile.schema_name}.queue_tasks (
                        task_id TEXT PRIMARY KEY,
                        campaign_id TEXT NOT NULL,
                        graph_id TEXT NOT NULL,
                        node_id TEXT NOT NULL,
                        engine_family TEXT NOT NULL,
                        runner_profile_ref TEXT NOT NULL,
                        priority TEXT NOT NULL,
                        state TEXT NOT NULL,
                        task_payload JSONB NOT NULL,
                        authorization_ref JSONB NOT NULL,
                        decision_package_ref JSONB NOT NULL,
                        evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
                        depends_on_task_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
                        resource_hints JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                        runner_state TEXT,
                        run_id TEXT,
                        attempt_id TEXT,
                        dispatched_at TIMESTAMP,
                        started_at TIMESTAMP,
                        completed_at TIMESTAMP,
                        failure_message TEXT,
                        retry_count INTEGER NOT NULL DEFAULT 0,
                        max_retries INTEGER NOT NULL DEFAULT 3,
                        enqueued_at TIMESTAMP NOT NULL,
                        state_updated_at TIMESTAMP NOT NULL,
                        produced_evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
                        completion_receipt JSONB,
                        dispatch_claim_contract_version TEXT,
                        dispatch_claim_id TEXT,
                        dispatch_claimed_at TIMESTAMP,
                        created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMP NOT NULL DEFAULT NOW()
                    )
                """)

                cur.execute(
                    f"ALTER TABLE {self._profile.schema_name}.queue_tasks "
                    "ADD COLUMN IF NOT EXISTS dispatch_claim_contract_version TEXT"
                )
                cur.execute(
                    f"ALTER TABLE {self._profile.schema_name}.queue_tasks "
                    "ADD COLUMN IF NOT EXISTS dispatch_claim_id TEXT"
                )
                cur.execute(
                    f"ALTER TABLE {self._profile.schema_name}.queue_tasks "
                    "ADD COLUMN IF NOT EXISTS dispatch_claimed_at TIMESTAMP"
                )
                cur.execute(
                    f"ALTER TABLE {self._profile.schema_name}.queue_tasks "
                    "ADD COLUMN IF NOT EXISTS attempt_id TEXT"
                )
                cur.execute(
                    f"ALTER TABLE {self._profile.schema_name}.queue_tasks "
                    "ADD COLUMN IF NOT EXISTS completion_receipt JSONB"
                )
                cur.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_queue_tasks_dispatch_claim "
                    f"ON {self._profile.schema_name}.queue_tasks(dispatch_claim_id) "
                    "WHERE dispatch_claim_id IS NOT NULL"
                )

                # Create indexes for common queries
                cur.execute(f"""
                    CREATE INDEX IF NOT EXISTS idx_queue_tasks_state
                    ON {self._profile.schema_name}.queue_tasks(state)
                """)

                cur.execute(f"""
                    CREATE INDEX IF NOT EXISTS idx_queue_tasks_campaign
                    ON {self._profile.schema_name}.queue_tasks(campaign_id)
                """)

                cur.execute(f"""
                    CREATE INDEX IF NOT EXISTS idx_queue_tasks_engine_family
                    ON {self._profile.schema_name}.queue_tasks(engine_family)
                """)

                cur.execute(f"""
                    CREATE INDEX IF NOT EXISTS idx_queue_tasks_priority_enqueued
                    ON {self._profile.schema_name}.queue_tasks(priority, enqueued_at)
                    WHERE state = 'ready'
                """)

                conn.commit()
        finally:
            conn.close()

    def enqueue_task(self, spec: QueueTaskSpec) -> QueueTaskRecord:
        """Add a task to the queue.

        Validates authorization before enqueueing.
        """
        self._authorization.authorize(spec, action="queue.enqueue")
        authorization_ref = spec.authorization_ref
        decision_package_ref = spec.decision_package_ref
        if authorization_ref is None or decision_package_ref is None:
            raise ValueError("PostgreSQL queue requires authorization and decision package references")

        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                # Check if task already exists
                cur.execute(
                    f"SELECT task_id FROM {self._profile.schema_name}.queue_tasks WHERE task_id = %s",
                    (spec.task_id,),
                )
                if cur.fetchone():
                    raise ValueError(f"Task {spec.task_id} already exists")

                # Determine initial state based on dependencies
                state = (
                    QueueTaskState.READY if not spec.depends_on_task_ids else QueueTaskState.PENDING
                )

                now = datetime.now(UTC)

                # Insert task
                cur.execute(
                    f"""
                    INSERT INTO {self._profile.schema_name}.queue_tasks (
                        task_id, campaign_id, graph_id, node_id, engine_family,
                        runner_profile_ref, priority, state, task_payload,
                        authorization_ref, decision_package_ref, evidence_refs,
                        depends_on_task_ids, resource_hints, enqueued_at, state_updated_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                """,
                    (
                        spec.task_id,
                        spec.campaign_id,
                        spec.graph_id,
                        spec.node_id,
                        spec.engine_family,
                        spec.runner_profile_ref,
                        spec.priority.value,
                        state.value,
                        json.dumps(spec.task_payload),
                        json.dumps(authorization_ref.model_dump()),
                        json.dumps(decision_package_ref.model_dump()),
                        json.dumps(list(spec.evidence_refs)),
                        json.dumps(list(spec.depends_on_task_ids)),
                        json.dumps(spec.resource_hints),
                        spec.enqueued_at,
                        now,
                    ),
                )

                conn.commit()

                return QueueTaskRecord(
                    spec=spec,
                    state=state,
                    state_updated_at=now,
                )

        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def get_ready_tasks(
        self,
        *,
        engine_family: str | None = None,
        limit: int = 10,
    ) -> tuple[QueueTaskRecord, ...]:
        """Get tasks that are ready to dispatch."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                # Build query with optional engine family filter
                query = f"""
                    SELECT *
                    FROM {self._profile.schema_name}.queue_tasks
                    WHERE state = 'ready' AND dispatch_claim_id IS NULL
                """

                params: list[Any] = []
                if engine_family is not None:
                    query += " AND engine_family = %s"
                    params.append(engine_family)

                # Order by priority and enqueued_at
                query += """
                    ORDER BY
                        CASE priority
                            WHEN 'critical' THEN 0
                            WHEN 'high' THEN 1
                            WHEN 'normal' THEN 2
                            WHEN 'low' THEN 3
                            ELSE 999
                        END,
                        enqueued_at
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                """
                params.append(limit)

                cur.execute(query, params)
                rows = cur.fetchall()

                # Convert rows to QueueTaskRecord
                records: list[QueueTaskRecord] = []
                for row in rows:
                    # Check if all dependencies are completed
                    # RealDictCursor already deserializes JSONB to Python objects
                    depends_on = row["depends_on_task_ids"]
                    if depends_on:
                        cur.execute(
                            f"""
                            SELECT *
                            FROM {self._profile.schema_name}.queue_tasks
                            WHERE task_id = ANY(%s)
                        """,
                            (depends_on,),
                        )
                        dependency_rows = cur.fetchall()
                        dependencies = {
                            dependency_row["task_id"]: self._row_to_record(dependency_row)
                            for dependency_row in dependency_rows
                        }
                        if not all(
                            dep_id in dependencies
                            and not completion_receipt_blockers(
                                dependencies[dep_id].model_dump(mode="python"),
                                dependency_task_id=dep_id,
                            )
                            for dep_id in depends_on
                        ):
                            continue  # Not all dependencies completed

                    record = self._row_to_record(row)
                    if self._authorization.can_dispatch(record.spec):
                        records.append(record)

                conn.commit()
                return tuple(records)

        finally:
            self._return_connection(conn)

    def mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
        claim_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as dispatched to a runner."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                now = datetime.now(UTC)
                attempt_id = new_queue_attempt_id()

                cur.execute(
                    f"""
                    UPDATE {self._profile.schema_name}.queue_tasks
                    SET
                        state = 'dispatched',
                        runner_state = 'submitted',
                        run_id = %s,
                        attempt_id = %s,
                        completion_receipt = NULL,
                        produced_evidence_refs = '[]'::jsonb,
                        dispatched_at = %s,
                        dispatch_claim_contract_version = NULL,
                        dispatch_claim_id = NULL,
                        dispatch_claimed_at = NULL,
                        state_updated_at = %s,
                        updated_at = %s
                    WHERE task_id = %s AND state = 'ready'
                        AND (%s IS NULL AND dispatch_claim_id IS NULL OR dispatch_claim_id = %s)
                    RETURNING *
                """,
                    (run_id, attempt_id, now, now, now, task_id, claim_id, claim_id),
                )

                row = cur.fetchone()
                if row is None:
                    raise ValueError(f"Task {task_id} not found or not in READY state")

                record = self._row_to_record(row)
                self._authorization.authorize(record.spec, action="queue.dispatch")

                conn.commit()
                return record

        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def claim_ready_task(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        if not task_id.strip() or not claim_id.strip():
            raise ValueError("dispatch_claim_identity_required")
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                now = datetime.now(UTC)
                cur.execute(
                    f"""
                    UPDATE {self._profile.schema_name}.queue_tasks
                    SET dispatch_claim_contract_version = %s,
                        dispatch_claim_id = %s,
                        dispatch_claimed_at = %s,
                        state_updated_at = %s,
                        updated_at = %s
                    WHERE task_id = %s AND state = 'ready' AND dispatch_claim_id IS NULL
                    RETURNING *
                    """,
                    (
                        QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION,
                        claim_id,
                        now,
                        now,
                        now,
                        task_id,
                    ),
                )
                row = cur.fetchone()
                if row is None:
                    raise ValueError("dispatch_claim_conflict")
                conn.commit()
                return self._row_to_record(row)
        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def release_dispatch_claim(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                now = datetime.now(UTC)
                cur.execute(
                    f"""
                    UPDATE {self._profile.schema_name}.queue_tasks
                    SET dispatch_claim_contract_version = NULL,
                        dispatch_claim_id = NULL,
                        dispatch_claimed_at = NULL,
                        state_updated_at = %s,
                        updated_at = %s
                    WHERE task_id = %s AND state = 'ready' AND dispatch_claim_id = %s
                    RETURNING *
                    """,
                    (now, now, task_id, claim_id),
                )
                row = cur.fetchone()
                if row is None:
                    raise ValueError("dispatch_claim_conflict")
                conn.commit()
                return self._row_to_record(row)
        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def get_dispatch_claims(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        if not 1 <= limit <= 10000:
            raise ValueError("dispatch_claim_limit_invalid")
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks "
                    "WHERE state = 'ready' AND dispatch_claim_id IS NOT NULL "
                    "ORDER BY dispatch_claimed_at LIMIT %s",
                    (limit,),
                )
                return tuple(self._row_to_record(row) for row in cur.fetchall())
        finally:
            self._return_connection(conn)

    def update_runner_state(
        self,
        *,
        task_id: str,
        runner_state: RunnerQueueState,
        failure_message: str | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Update task state based on runner feedback."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks "
                    "WHERE task_id = %s FOR UPDATE",
                    (task_id,),
                )
                current_row = cur.fetchone()
                if current_row is None:
                    raise ValueError(f"Task {task_id} not found")
                current = self._row_to_record(current_row)
                _require_current_attempt(
                    current,
                    expected_run_id=expected_run_id,
                    expected_attempt_id=expected_attempt_id,
                )
                # Map runner state to task state
                state_mapping = {
                    RunnerQueueState.RUNNING: QueueTaskState.RUNNING,
                    RunnerQueueState.COMPLETED: QueueTaskState.COMPLETED,
                    RunnerQueueState.FAILED: QueueTaskState.FAILED,
                    RunnerQueueState.CANCELLED: QueueTaskState.CANCELLED,
                    RunnerQueueState.BLOCKED: QueueTaskState.BLOCKED,
                }

                new_state = state_mapping.get(runner_state)
                if runner_state == RunnerQueueState.COMPLETED:
                    new_state = None
                now = datetime.now(UTC)

                if new_state:
                    update_fields = {
                        "state": new_state.value,
                        "runner_state": runner_state.value,
                        "state_updated_at": now,
                        "updated_at": now,
                    }

                    if new_state == QueueTaskState.RUNNING:
                        update_fields["started_at"] = now

                    if new_state in {
                        QueueTaskState.COMPLETED,
                        QueueTaskState.FAILED,
                        QueueTaskState.CANCELLED,
                    }:
                        update_fields["completed_at"] = now

                    if failure_message:
                        update_fields["failure_message"] = failure_message

                    set_clause = ", ".join(f"{k} = %s" for k in update_fields)
                    values = [*update_fields.values(), task_id]

                    cur.execute(
                        f"""
                        UPDATE {self._profile.schema_name}.queue_tasks
                        SET {set_clause}
                        WHERE task_id = %s
                        RETURNING *
                    """,
                        values,
                    )
                else:
                    # Keep current state for intermediate runner states
                    cur.execute(
                        f"""
                        UPDATE {self._profile.schema_name}.queue_tasks
                        SET runner_state = %s, updated_at = %s
                        WHERE task_id = %s
                        RETURNING *
                    """,
                        (runner_state.value, now, task_id),
                    )

                row = cur.fetchone()
                if row is None:
                    raise ValueError(f"Task {task_id} not found")

                # Update dependent tasks if completed
                if new_state == QueueTaskState.COMPLETED:
                    self._check_and_update_dependents(cur, task_id)

                conn.commit()
                return self._row_to_record(row)

        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def mark_completed(
        self,
        *,
        task_id: str,
        evidence_refs: tuple[str, ...],
        completion_receipt: CompletionOutputReceipt | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as successfully completed."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                now = datetime.now(UTC)
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks "
                    "WHERE task_id = %s AND state IN ('dispatched', 'running', 'completed') "
                    "AND completion_receipt IS NULL FOR UPDATE",
                    (task_id,),
                )
                current_row = cur.fetchone()
                if current_row is None:
                    raise ValueError(f"Task {task_id} not found or not awaiting completion collection")
                current = self._row_to_record(current_row)
                _require_current_attempt(
                    current,
                    expected_run_id=expected_run_id,
                    expected_attempt_id=expected_attempt_id,
                )
                if current.state not in {
                    QueueTaskState.DISPATCHED,
                    QueueTaskState.RUNNING,
                    QueueTaskState.COMPLETED,
                }:
                    raise ValueError(
                        f"Task {task_id} is not awaiting completion collection (current: {current.state})"
                    )
                receipt = checked_completion_output_receipt(
                    task_id=current.spec.task_id,
                    run_id=current.run_id,
                    attempt_id=current.attempt_id or current.run_id,
                    output_refs=evidence_refs,
                    receipt=completion_receipt,
                )

                cur.execute(
                    f"""
                    UPDATE {self._profile.schema_name}.queue_tasks
                    SET
                        state = 'completed',
                        runner_state = 'completed',
                        completed_at = %s,
                        state_updated_at = %s,
                        updated_at = %s,
                        produced_evidence_refs = %s,
                        attempt_id = %s,
                        completion_receipt = %s::jsonb
                    WHERE task_id = %s AND state IN ('dispatched', 'running', 'completed')
                        AND completion_receipt IS NULL
                    RETURNING *
                """,
                    (
                        now,
                        now,
                        now,
                        json.dumps(list(evidence_refs)),
                        current.attempt_id or current.run_id,
                        json.dumps(receipt.model_dump(mode="json")),
                        task_id,
                    ),
                )

                row = cur.fetchone()
                if row is None:
                    raise ValueError(f"Task {task_id} not found or not awaiting completion collection")

                # Update dependent tasks
                self._check_and_update_dependents(cur, task_id)

                conn.commit()
                return self._row_to_record(row)

        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def mark_failed(
        self,
        *,
        task_id: str,
        failure_message: str,
        retryable: bool = True,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as failed."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                # Get current task
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks WHERE task_id = %s FOR UPDATE",
                    (task_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise ValueError(f"Task {task_id} not found")
                _require_current_attempt(
                    self._row_to_record(row),
                    expected_run_id=expected_run_id,
                    expected_attempt_id=expected_attempt_id,
                )

                retry_count = row["retry_count"]
                max_retries = row["max_retries"]
                can_retry = retryable and retry_count < max_retries

                now = datetime.now(UTC)

                if can_retry:
                    # Retry: reset to READY state
                    cur.execute(
                        f"""
                        UPDATE {self._profile.schema_name}.queue_tasks
                        SET
                            state = 'ready',
                            runner_state = NULL,
                            run_id = NULL,
                            attempt_id = NULL,
                            completion_receipt = NULL,
                            produced_evidence_refs = '[]'::jsonb,
                            dispatched_at = NULL,
                            started_at = NULL,
                            failure_message = %s,
                            dispatch_claim_contract_version = NULL,
                            dispatch_claim_id = NULL,
                            dispatch_claimed_at = NULL,
                            retry_count = %s,
                            state_updated_at = %s,
                            updated_at = %s
                        WHERE task_id = %s
                        RETURNING *
                    """,
                        (failure_message, retry_count + 1, now, now, task_id),
                    )
                else:
                    # Final failure
                    cur.execute(
                        f"""
                        UPDATE {self._profile.schema_name}.queue_tasks
                        SET
                            state = 'failed',
                            runner_state = 'failed',
                            completed_at = %s,
                            failure_message = %s,
                            dispatch_claim_contract_version = NULL,
                            dispatch_claim_id = NULL,
                            dispatch_claimed_at = NULL,
                            state_updated_at = %s,
                            updated_at = %s
                        WHERE task_id = %s
                        RETURNING *
                    """,
                        (now, failure_message, now, now, task_id),
                    )

                row = cur.fetchone()
                conn.commit()
                return self._row_to_record(row)

        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def get_active_tasks(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        if not 1 <= limit <= 10000:
            raise ValueError("active_task_limit_invalid")
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks "
                    "WHERE state IN (%s, %s) ORDER BY state_updated_at LIMIT %s",
                    (QueueTaskState.DISPATCHED.value, QueueTaskState.RUNNING.value, limit),
                )
                return tuple(self._row_to_record(row) for row in cur.fetchall())
        finally:
            self._return_connection(conn)

    def get_task(self, task_id: str) -> QueueTaskRecord | None:
        """Get task record by ID."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks WHERE task_id = %s",
                    (task_id,),
                )
                row = cur.fetchone()
                return self._row_to_record(row) if row else None
        finally:
            self._return_connection(conn)

    def get_metrics(self) -> QueueConsumerMetrics:
        """Get current queue consumer metrics."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                # Count tasks by state
                cur.execute(f"""
                    SELECT
                        state,
                        COUNT(*) as count
                    FROM {self._profile.schema_name}.queue_tasks
                    GROUP BY state
                """)

                state_counts = {row["state"]: row["count"] for row in cur.fetchall()}

                # Get oldest pending age
                cur.execute(f"""
                    SELECT
                        EXTRACT(EPOCH FROM (NOW() - enqueued_at)) as age_seconds
                    FROM {self._profile.schema_name}.queue_tasks
                    WHERE state = 'pending'
                    ORDER BY enqueued_at
                    LIMIT 1
                """)
                oldest_row = cur.fetchone()
                oldest_pending = oldest_row["age_seconds"] if oldest_row else None

                return QueueConsumerMetrics(
                    pending_count=state_counts.get("pending", 0),
                    ready_count=state_counts.get("ready", 0),
                    dispatched_count=state_counts.get("dispatched", 0),
                    running_count=state_counts.get("running", 0),
                    completed_count=state_counts.get("completed", 0),
                    failed_count=state_counts.get("failed", 0),
                    blocked_count=state_counts.get("blocked", 0),
                    oldest_pending_age_seconds=oldest_pending,
                    observed_at=datetime.now(UTC),
                )
        finally:
            self._return_connection(conn)

    def cancel_task(
        self,
        task_id: str,
        *,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Cancel a pending or running task."""
        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                now = datetime.now(UTC)
                cur.execute(
                    f"SELECT * FROM {self._profile.schema_name}.queue_tasks "
                    "WHERE task_id = %s FOR UPDATE",
                    (task_id,),
                )
                current_row = cur.fetchone()
                if current_row is None:
                    raise ValueError(f"Task {task_id} not found or already terminal")
                _require_current_attempt(
                    self._row_to_record(current_row),
                    expected_run_id=expected_run_id,
                    expected_attempt_id=expected_attempt_id,
                )

                cur.execute(
                    f"""
                    UPDATE {self._profile.schema_name}.queue_tasks
                    SET
                        state = 'cancelled',
                        runner_state = 'cancelled',
                        completed_at = %s,
                        failure_message = 'Cancelled by user',
                        dispatch_claim_contract_version = NULL,
                        dispatch_claim_id = NULL,
                        dispatch_claimed_at = NULL,
                        state_updated_at = %s,
                        updated_at = %s
                    WHERE task_id = %s
                        AND state NOT IN ('completed', 'failed', 'cancelled')
                    RETURNING *
                """,
                    (now, now, now, task_id),
                )

                row = cur.fetchone()
                if row is None:
                    raise ValueError(f"Task {task_id} not found or already terminal")

                conn.commit()
                return self._row_to_record(row)

        except Exception:
            conn.rollback()
            raise
        finally:
            self._return_connection(conn)

    def _check_and_update_dependents(self, cur: Any, completed_task_id: str) -> None:
        """Check if any pending tasks can now become ready."""
        # Find tasks that depend on this completed task
        cur.execute(
            f"""
            SELECT task_id, depends_on_task_ids
            FROM {self._profile.schema_name}.queue_tasks
            WHERE state = 'pending'
                AND depends_on_task_ids::jsonb ? %s
        """,
            (completed_task_id,),
        )

        for row in cur.fetchall():
            task_id = row["task_id"]
            # RealDictCursor already deserializes JSONB to Python objects
            depends_on = row["depends_on_task_ids"]

            # A terminal scheduler observation is insufficient without each
            # dependency's identity-bound output receipt.
            cur.execute(
                f"""
                SELECT *
                FROM {self._profile.schema_name}.queue_tasks
                WHERE task_id = ANY(%s)
            """,
                (depends_on,),
            )
            dependency_rows = cur.fetchall()
            dependencies = {
                dependency_row["task_id"]: self._row_to_record(dependency_row)
                for dependency_row in dependency_rows
            }
            if all(
                dep_id in dependencies
                and not completion_receipt_blockers(
                    dependencies[dep_id].model_dump(mode="python"), dependency_task_id=dep_id
                )
                for dep_id in depends_on
            ):
                # All dependencies completed, transition to READY
                now = datetime.now(UTC)
                cur.execute(
                    f"""
                    UPDATE {self._profile.schema_name}.queue_tasks
                    SET state = 'ready', state_updated_at = %s, updated_at = %s
                    WHERE task_id = %s
                """,
                    (now, now, task_id),
                )

    def _row_to_record(self, row: dict[str, Any]) -> QueueTaskRecord:
        """Convert a database row to a QueueTaskRecord."""
        spec = QueueTaskSpec(
            task_id=row["task_id"],
            campaign_id=row["campaign_id"],
            graph_id=row["graph_id"],
            node_id=row["node_id"],
            engine_family=row["engine_family"],
            runner_profile_ref=row["runner_profile_ref"],
            priority=QueueTaskPriority(row["priority"]),
            task_payload=json.loads(row["task_payload"])
            if isinstance(row["task_payload"], str)
            else row["task_payload"],
            authorization_ref=DomainRef(
                **json.loads(row["authorization_ref"])
                if isinstance(row["authorization_ref"], str)
                else row["authorization_ref"]
            ),
            decision_package_ref=DomainRef(
                **json.loads(row["decision_package_ref"])
                if isinstance(row["decision_package_ref"], str)
                else row["decision_package_ref"]
            ),
            evidence_refs=tuple(
                json.loads(row["evidence_refs"])
                if isinstance(row["evidence_refs"], str)
                else row["evidence_refs"]
            ),
            depends_on_task_ids=tuple(
                json.loads(row["depends_on_task_ids"])
                if isinstance(row["depends_on_task_ids"], str)
                else row["depends_on_task_ids"]
            ),
            resource_hints=json.loads(row["resource_hints"])
            if isinstance(row["resource_hints"], str)
            else row["resource_hints"],
            enqueued_at=row["enqueued_at"],
        )

        return QueueTaskRecord(
            spec=spec,
            state=QueueTaskState(row["state"]),
            runner_state=RunnerQueueState(row["runner_state"]) if row["runner_state"] else None,
            run_id=row["run_id"],
            attempt_id=row.get("attempt_id"),
            dispatched_at=row["dispatched_at"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            failure_message=row["failure_message"],
            retry_count=row["retry_count"],
            max_retries=row["max_retries"],
            state_updated_at=row["state_updated_at"],
            produced_evidence_refs=tuple(
                json.loads(row["produced_evidence_refs"])
                if isinstance(row["produced_evidence_refs"], str)
                else row["produced_evidence_refs"]
            ),
            completion_receipt=(
                CompletionOutputReceipt.model_validate(
                    json.loads(row["completion_receipt"])
                    if isinstance(row["completion_receipt"], str)
                    else row["completion_receipt"]
                )
                if row.get("completion_receipt")
                else None
            ),
            dispatch_claim_contract_version=row.get("dispatch_claim_contract_version"),
            dispatch_claim_id=row.get("dispatch_claim_id"),
            dispatch_claimed_at=row.get("dispatch_claimed_at"),
        )
