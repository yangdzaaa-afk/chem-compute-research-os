"""Distributed coordination for Campaign queue orchestration.

This module provides distributed coordination mechanisms to enable multiple
campaign orchestrator instances to work together safely:
- Distributed locks for exclusive operations
- Leader election for singleton coordination tasks
- Task sharding for parallel processing
- Heartbeat and health monitoring
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from contextlib import suppress
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

try:
    import psycopg2
    import psycopg2.extras
    from psycopg2 import sql

    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False

from chem_compute_core.metadata_store import MetadataStoreProfile


class CoordinatorRole(StrEnum):
    """Role of a coordinator instance in the cluster."""

    LEADER = "leader"
    FOLLOWER = "follower"
    CANDIDATE = "candidate"


class CoordinatorHealth(StrEnum):
    """Health status of a coordinator instance."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class CoordinatorInstance(BaseModel):
    """Metadata about a coordinator instance in the cluster."""

    model_config = ConfigDict(frozen=True)

    instance_id: str = Field(min_length=1)
    role: CoordinatorRole
    health: CoordinatorHealth
    started_at: datetime
    last_heartbeat_at: datetime
    task_shard_ids: tuple[int, ...] = Field(default_factory=tuple)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DistributedLock:
    """PostgreSQL advisory lock for distributed coordination.

    Uses PostgreSQL's pg_advisory_lock for cluster-wide exclusive operations.
    Advisory locks are automatically released when the connection closes.
    """

    def __init__(
        self,
        *,
        profile: MetadataStoreProfile,
        lock_namespace: str = "campaign_queue",
    ) -> None:
        """Initialize distributed lock manager.

        Args:
            profile: Metadata store profile with PostgreSQL connection
            lock_namespace: Namespace for lock keys (default: campaign_queue)

        Raises:
            ImportError: If psycopg2 is not available
            ValueError: If profile is not PostgreSQL backend
        """
        if not PSYCOPG2_AVAILABLE:
            raise ImportError(
                "psycopg2 is required for distributed coordination. "
                "Install with: pip install psycopg2-binary"
            )

        if profile.backend.value != "postgresql":
            raise ValueError(f"Profile backend must be 'postgresql', got '{profile.backend}'")

        self._profile = profile
        self._lock_namespace = lock_namespace
        self._connection: Any = None
        self._local_lock = threading.RLock()

    def _connect(self) -> None:
        """Establish database connection."""
        if self._connection is None:
            # Parse database_uri to extract connection parameters
            import os
            from urllib.parse import urlsplit

            parsed = urlsplit(self._profile.database_uri)

            # Get credentials from environment variables
            username = (
                os.environ.get(self._profile.username_secret_ref.env_var)
                if self._profile.username_secret_ref
                else None
            )
            password = (
                os.environ.get(self._profile.password_secret_ref.env_var)
                if self._profile.password_secret_ref
                else None
            )

            self._connection = psycopg2.connect(
                host=parsed.hostname,
                port=parsed.port or 5432,
                database=parsed.path.strip("/"),
                user=username,
                password=password,
            )
            self._connection.autocommit = True

    def _lock_key(self, resource_name: str) -> int:
        """Convert resource name to PostgreSQL advisory lock key.

        PostgreSQL advisory locks use bigint keys. We hash the namespace + resource
        to generate a consistent 64-bit signed integer.

        Args:
            resource_name: Name of the resource to lock

        Returns:
            64-bit signed integer lock key
        """
        full_name = f"{self._lock_namespace}:{resource_name}"
        hash_bytes = hashlib.sha256(full_name.encode()).digest()
        # Take first 8 bytes and convert to signed int64
        lock_id = int.from_bytes(hash_bytes[:8], byteorder="big", signed=False)
        # Convert to signed int64 range
        if lock_id > 2**63 - 1:
            lock_id = lock_id - 2**64
        return lock_id

    def acquire(
        self,
        *,
        resource_name: str,
        timeout_seconds: float | None = None,
    ) -> bool:
        """Acquire distributed lock on a resource.

        Args:
            resource_name: Name of resource to lock
            timeout_seconds: Max time to wait for lock (None = wait forever)

        Returns:
            True if lock acquired, False if timeout
        """
        with self._local_lock:
            self._connect()
            lock_key = self._lock_key(resource_name)

            if timeout_seconds is None:
                # Blocking lock
                with self._connection.cursor() as cur:
                    cur.execute("SELECT pg_advisory_lock(%s)", (lock_key,))
                return True
            else:
                # Try lock with timeout
                start_time = time.time()
                while time.time() - start_time < timeout_seconds:
                    with self._connection.cursor() as cur:
                        cur.execute("SELECT pg_try_advisory_lock(%s)", (lock_key,))
                        acquired = cur.fetchone()[0]
                        if acquired:
                            return True
                    time.sleep(0.1)
                return False

    def release(self, *, resource_name: str) -> bool:
        """Release distributed lock on a resource.

        Args:
            resource_name: Name of resource to unlock

        Returns:
            True if lock was held and released, False if not held
        """
        with self._local_lock:
            if self._connection is None:
                return False

            lock_key = self._lock_key(resource_name)
            with self._connection.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", (lock_key,))
                return bool(cur.fetchone()[0])

    def close(self) -> None:
        """Close connection and release all locks."""
        with self._local_lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None


class LeaderElection:
    """Leader election for singleton coordination tasks.

    Uses PostgreSQL table with unique constraint + heartbeat to elect a leader.
    Only one coordinator can be leader at a time; followers become candidates
    if leader heartbeat times out.
    """

    def __init__(
        self,
        *,
        profile: MetadataStoreProfile,
        instance_id: str,
        election_table: str = "coordinator_election",
        lease_duration_seconds: int = 30,
        heartbeat_interval_seconds: int = 10,
    ) -> None:
        """Initialize leader election.

        Args:
            profile: Metadata store profile with PostgreSQL connection
            instance_id: Unique identifier for this coordinator instance
            election_table: Table name for election state
            lease_duration_seconds: How long leader lease lasts without heartbeat
            heartbeat_interval_seconds: How often to send heartbeats

        Raises:
            ImportError: If psycopg2 is not available
            ValueError: If profile is not PostgreSQL backend
        """
        if not PSYCOPG2_AVAILABLE:
            raise ImportError(
                "psycopg2 is required for leader election. "
                "Install with: pip install psycopg2-binary"
            )

        if profile.backend.value != "postgresql":
            raise ValueError(f"Profile backend must be 'postgresql', got '{profile.backend}'")

        if lease_duration_seconds <= 0 or heartbeat_interval_seconds <= 0:
            raise ValueError("lease and heartbeat intervals must be positive")
        self._profile = profile
        self._instance_id = instance_id
        self._election_table = election_table
        self._lease_duration = lease_duration_seconds
        self._heartbeat_interval = heartbeat_interval_seconds
        self._connection: Any = None
        self._is_leader = False
        self._leadership_started_at: datetime | None = None
        self._leadership_generation: str | None = None
        self._last_heartbeat: datetime | None = None
        self._lock = threading.RLock()

    def _connect(self) -> None:
        """Establish database connection."""
        if self._connection is None or self._connection.closed:
            # Parse database_uri to extract connection parameters
            import os
            from urllib.parse import urlsplit

            parsed = urlsplit(self._profile.database_uri)

            # Get credentials from environment variables
            username = (
                os.environ.get(self._profile.username_secret_ref.env_var)
                if self._profile.username_secret_ref
                else None
            )
            password = (
                os.environ.get(self._profile.password_secret_ref.env_var)
                if self._profile.password_secret_ref
                else None
            )

            self._connection = psycopg2.connect(
                host=parsed.hostname,
                port=parsed.port or 5432,
                database=parsed.path.strip("/"),
                user=username,
                password=password,
            )
            self._connection.autocommit = False

    def _table(self) -> sql.Identifier:
        return sql.Identifier(self._profile.schema_name, self._election_table)

    def _query(
        self,
        statement: sql.Composable,
        parameters: tuple[object, ...] = (),
        *,
        fetch: bool = True,
    ) -> Any:
        """Finish each short transaction and drop cached authority on failure."""
        try:
            self._connect()
            with self._connection.cursor() as cursor:
                cursor.execute(statement, parameters)
                result = cursor.fetchone() if fetch else None
            self._connection.commit()
            return result
        except Exception:
            self._is_leader = False
            if self._connection is not None:
                with suppress(Exception):
                    self._connection.rollback()
            raise

    def _initialize_schema(self) -> None:
        self._query(
            sql.SQL("""
            CREATE TABLE IF NOT EXISTS {} (
                election_key VARCHAR(255) PRIMARY KEY,
                leader_instance_id VARCHAR(255) NOT NULL,
                leader_started_at TIMESTAMP WITH TIME ZONE NOT NULL,
                leader_heartbeat_at TIMESTAMP WITH TIME ZONE NOT NULL,
                leader_metadata JSONB DEFAULT '{{}}'::jsonb
            )
        """).format(self._table()),
            fetch=False,
        )

    def try_become_leader(self) -> bool:
        """Atomically claim an empty/expired row using the database clock."""
        with self._lock:
            if self._is_leader and self.is_leader():
                return True
            self._initialize_schema()
            generation = secrets.token_hex(16)
            result = self._query(
                sql.SQL("""
                INSERT INTO {} AS incumbent
                    (election_key, leader_instance_id, leader_started_at, leader_heartbeat_at, leader_metadata)
                VALUES ('campaign_queue_leader', %s, clock_timestamp(), clock_timestamp(), %s)
                ON CONFLICT (election_key) DO UPDATE
                SET leader_instance_id = EXCLUDED.leader_instance_id,
                    leader_started_at = EXCLUDED.leader_started_at,
                    leader_heartbeat_at = EXCLUDED.leader_heartbeat_at,
                    leader_metadata = EXCLUDED.leader_metadata
                WHERE incumbent.leader_heartbeat_at <= clock_timestamp() - %s * interval '1 second'
                RETURNING leader_started_at, leader_heartbeat_at
            """).format(self._table()),
                (
                    self._instance_id,
                    psycopg2.extras.Json({"lease_generation": generation}),
                    self._lease_duration,
                ),
            )
            self._is_leader = result is not None
            if result:
                self._leadership_started_at, self._last_heartbeat = result
                self._leadership_generation = generation
            return self._is_leader

    def send_heartbeat(self) -> bool:
        """Renew this generation only while its existing lease is still live."""
        with self._lock:
            if not self._is_leader:
                return False
            result = self._query(
                sql.SQL("""
                UPDATE {} SET leader_heartbeat_at = clock_timestamp()
                WHERE election_key = 'campaign_queue_leader'
                  AND leader_instance_id = %s AND leader_metadata->>'lease_generation' = %s
                  AND leader_heartbeat_at > clock_timestamp() - %s * interval '1 second'
                RETURNING leader_heartbeat_at
            """).format(self._table()),
                (
                    self._instance_id,
                    self._leadership_generation,
                    self._lease_duration,
                ),
            )
            self._is_leader = result is not None
            if result:
                self._last_heartbeat = result[0]
            return self._is_leader

    def is_leader(self) -> bool:
        """Check current database ownership, generation and unexpired lease."""
        with self._lock:
            if not self._is_leader:
                return False
            result = self._query(
                sql.SQL("""
                SELECT leader_instance_id FROM {}
                WHERE election_key = 'campaign_queue_leader'
                  AND leader_instance_id = %s AND leader_metadata->>'lease_generation' = %s
                  AND leader_heartbeat_at > clock_timestamp() - %s * interval '1 second'
            """).format(self._table()),
                (
                    self._instance_id,
                    self._leadership_generation,
                    self._lease_duration,
                ),
            )
            self._is_leader = result is not None
            return self._is_leader

    def get_current_leader(self) -> str | None:
        """Return the live database owner, independent of this object's cache."""
        with self._lock:
            result = self._query(
                sql.SQL("""
                SELECT leader_instance_id FROM {}
                WHERE election_key = 'campaign_queue_leader'
                  AND leader_heartbeat_at > clock_timestamp() - %s * interval '1 second'
            """).format(self._table()),
                (self._lease_duration,),
            )
            return result[0] if result else None

    def resign(self) -> None:
        """Release only the generation actually claimed by this object."""
        with self._lock:
            if self._leadership_generation is None:
                return
            try:
                self._query(
                    sql.SQL("""
                    DELETE FROM {} WHERE election_key = 'campaign_queue_leader'
                    AND leader_instance_id = %s AND leader_metadata->>'lease_generation' = %s
                """).format(self._table()),
                    (
                        self._instance_id,
                        self._leadership_generation,
                    ),
                    fetch=False,
                )
            finally:
                self._is_leader = False
                self._leadership_started_at = None
                self._leadership_generation = None

    def close(self) -> None:
        with self._lock:
            try:
                self.resign()
            finally:
                if self._connection is not None:
                    self._connection.close()
                    self._connection = None


class TaskSharding:
    """Task sharding for parallel processing across coordinators.

    Distributes campaign tasks across multiple coordinator instances using
    consistent hashing. Each coordinator is responsible for a subset of
    task shards based on campaign_id.
    """

    def __init__(
        self,
        *,
        total_shards: int = 16,
        instance_id: str,
        assigned_shard_ids: tuple[int, ...] | None = None,
    ) -> None:
        """Initialize task sharding.

        Args:
            total_shards: Total number of shards in the cluster
            instance_id: Unique identifier for this coordinator instance
            assigned_shard_ids: Shard IDs assigned to this instance (None = all shards)
        """
        if total_shards < 1:
            raise ValueError("total_shards must be >= 1")

        self._total_shards = total_shards
        self._instance_id = instance_id
        self._assigned_shards = (
            set(assigned_shard_ids) if assigned_shard_ids else set(range(total_shards))
        )

    def get_shard_id(self, campaign_id: str) -> int:
        """Get shard ID for a campaign.

        Args:
            campaign_id: Campaign identifier

        Returns:
            Shard ID (0 to total_shards-1)
        """
        hash_bytes = hashlib.sha256(campaign_id.encode()).digest()
        hash_int = int.from_bytes(hash_bytes[:4], byteorder="big")
        return hash_int % self._total_shards

    def is_responsible_for(self, campaign_id: str) -> bool:
        """Check if this instance is responsible for a campaign.

        Args:
            campaign_id: Campaign identifier

        Returns:
            True if this instance should process this campaign
        """
        shard_id = self.get_shard_id(campaign_id)
        return shard_id in self._assigned_shards

    def get_assigned_shards(self) -> tuple[int, ...]:
        """Get shard IDs assigned to this instance.

        Returns:
            Tuple of shard IDs
        """
        return tuple(sorted(self._assigned_shards))

    def reassign_shards(self, shard_ids: tuple[int, ...]) -> None:
        """Reassign shards to this instance.

        Args:
            shard_ids: New set of shard IDs to assign
        """
        for shard_id in shard_ids:
            if shard_id < 0 or shard_id >= self._total_shards:
                raise ValueError(f"Invalid shard_id {shard_id}, must be 0-{self._total_shards - 1}")

        self._assigned_shards = set(shard_ids)


class DistributedCoordinator:
    """Complete distributed coordination for campaign orchestration.

    Combines distributed locks, leader election, and task sharding to enable
    multiple coordinator instances to work together safely and efficiently.
    """

    def __init__(
        self,
        *,
        profile: MetadataStoreProfile,
        instance_id: str,
        total_shards: int = 16,
        assigned_shard_ids: tuple[int, ...] | None = None,
        lease_duration_seconds: int = 30,
        heartbeat_interval_seconds: int = 10,
    ) -> None:
        """Initialize distributed coordinator.

        Args:
            profile: Metadata store profile with PostgreSQL connection
            instance_id: Unique identifier for this coordinator instance
            total_shards: Total number of task shards in cluster
            assigned_shard_ids: Shard IDs assigned to this instance (None = all)
            lease_duration_seconds: Leader lease duration
            heartbeat_interval_seconds: Heartbeat interval
        """
        self._instance_id = instance_id
        self._started_at = datetime.now(UTC)

        self.lock = DistributedLock(profile=profile)
        self.election = LeaderElection(
            profile=profile,
            instance_id=instance_id,
            lease_duration_seconds=lease_duration_seconds,
            heartbeat_interval_seconds=heartbeat_interval_seconds,
        )
        self.sharding = TaskSharding(
            total_shards=total_shards,
            instance_id=instance_id,
            assigned_shard_ids=assigned_shard_ids,
        )

    def get_instance_metadata(self) -> CoordinatorInstance:
        """Get metadata about this coordinator instance.

        Returns:
            CoordinatorInstance with current state
        """
        role = CoordinatorRole.LEADER if self.election.is_leader() else CoordinatorRole.FOLLOWER

        return CoordinatorInstance(
            instance_id=self._instance_id,
            role=role,
            health=CoordinatorHealth.HEALTHY,
            started_at=self._started_at,
            last_heartbeat_at=datetime.now(UTC),
            task_shard_ids=self.sharding.get_assigned_shards(),
        )

    def close(self) -> None:
        """Close all coordination resources."""
        self.lock.close()
        self.election.close()
