"""Tests for distributed coordination mechanisms.

This module verifies distributed locks, leader election, and task sharding
for multi-instance campaign orchestration.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from urllib.parse import urlunsplit

import pytest
from chem_compute_campaign.distributed_coordination import (
    CoordinatorRole,
    DistributedCoordinator,
    DistributedLock,
    LeaderElection,
    TaskSharding,
)
from chem_compute_core.authorization import SideEffectLevel
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_core.metadata_store import (
    MetadataStoreBackend,
    MetadataStoreProfile,
)


# Test fixtures
@pytest.fixture
def test_profile(monkeypatch: pytest.MonkeyPatch) -> Iterator[MetadataStoreProfile]:
    """Use the configured local database and an isolated schema when available."""
    dsn = os.environ.get("CHEM_COMPUTE_TEST_DURABLE_STATE_DSN", "").strip()
    database_uri = "postgresql://localhost:5432/chem_compute_test"
    schema_name = "public"
    connection = None
    if dsn:
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import conninfo_to_dict

        parameters = conninfo_to_dict(dsn)
        host = parameters.get("host", "localhost")
        authority = f"[{host}]" if ":" in host else host
        authority += ":" + parameters.get("port", "5432")
        database_uri = urlunsplit(
            ("postgresql", authority, "/" + parameters["dbname"], "", "")
        )
        if parameters.get("user"):
            monkeypatch.setenv("CHEM_COMPUTE_TEST_DB_USER", parameters["user"])
        schema_name = "test_coord_" + uuid.uuid4().hex[:12]
        connection = psycopg.connect(dsn, autocommit=True)
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema_name)))
    profile = MetadataStoreProfile(
        profile_id="test.postgresql.distributed",
        backend=MetadataStoreBackend.POSTGRESQL,
        database_uri=database_uri,
        schema_name=schema_name,
        authorization_ref="test.auth.distributed",
        username_secret_ref=SecretRef(
            secret_id="test.db.username",
            env_var="CHEM_COMPUTE_TEST_DB_USER",
            scope=SecretScope.LOCAL_DEV,
        ),
        password_secret_ref=SecretRef(
            secret_id="test.db.password",
            env_var="CHEM_COMPUTE_TEST_DB_PASSWORD",
            scope=SecretScope.LOCAL_DEV,
        ),
        persistent_write_scope="postgresql_schema_only",
        requested_side_effect_level=SideEffectLevel.P4,
        local_only=False,
    )
    try:
        yield profile
    finally:
        if connection is not None:
            try:
                connection.execute(
                    sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema_name))
                )
            finally:
                connection.close()


# Task Sharding Tests
def test_task_sharding_deterministic() -> None:
    """Test that task sharding is deterministic."""
    sharding1 = TaskSharding(total_shards=16, instance_id="instance-1")
    sharding2 = TaskSharding(total_shards=16, instance_id="instance-2")

    campaign_id = "campaign-test-001"

    # Same campaign_id should always map to same shard
    shard1 = sharding1.get_shard_id(campaign_id)
    shard2 = sharding2.get_shard_id(campaign_id)

    assert shard1 == shard2
    assert 0 <= shard1 < 16


def test_task_sharding_distribution() -> None:
    """Test that task sharding distributes campaigns across shards."""
    sharding = TaskSharding(total_shards=16, instance_id="instance-1")

    # Generate many campaign IDs and check distribution
    campaign_ids = [f"campaign-{i:04d}" for i in range(1000)]
    shard_counts = [0] * 16

    for campaign_id in campaign_ids:
        shard_id = sharding.get_shard_id(campaign_id)
        shard_counts[shard_id] += 1

    # Each shard should get roughly 1000/16 = 62.5 campaigns
    # Check that no shard is empty and distribution is reasonable
    assert all(count > 0 for count in shard_counts)
    assert all(count < 200 for count in shard_counts)  # Reasonable upper bound


def test_task_sharding_responsibility_all_shards() -> None:
    """Test responsibility when assigned all shards."""
    sharding = TaskSharding(total_shards=16, instance_id="instance-1")

    # Should be responsible for all campaigns
    assert sharding.is_responsible_for("campaign-001")
    assert sharding.is_responsible_for("campaign-002")
    assert sharding.is_responsible_for("campaign-999")


def test_task_sharding_responsibility_subset() -> None:
    """Test responsibility when assigned subset of shards."""
    # Instance 1 gets shards 0-7
    sharding1 = TaskSharding(
        total_shards=16,
        instance_id="instance-1",
        assigned_shard_ids=tuple(range(8)),
    )

    # Instance 2 gets shards 8-15
    sharding2 = TaskSharding(
        total_shards=16,
        instance_id="instance-2",
        assigned_shard_ids=tuple(range(8, 16)),
    )

    # Test many campaigns - each should be handled by exactly one instance
    campaign_ids = [f"campaign-{i:04d}" for i in range(100)]

    for campaign_id in campaign_ids:
        responsible1 = sharding1.is_responsible_for(campaign_id)
        responsible2 = sharding2.is_responsible_for(campaign_id)

        # Exactly one instance should be responsible
        assert responsible1 != responsible2


def test_task_sharding_reassign() -> None:
    """Test shard reassignment."""
    sharding = TaskSharding(
        total_shards=16,
        instance_id="instance-1",
        assigned_shard_ids=(0, 1, 2, 3),
    )

    assert sharding.get_assigned_shards() == (0, 1, 2, 3)

    # Reassign to different shards
    sharding.reassign_shards((4, 5, 6, 7))
    assert sharding.get_assigned_shards() == (4, 5, 6, 7)


def test_task_sharding_invalid_shard_id() -> None:
    """Test that invalid shard IDs are rejected."""
    sharding = TaskSharding(total_shards=16, instance_id="instance-1")

    with pytest.raises(ValueError, match="Invalid shard_id"):
        sharding.reassign_shards((0, 1, 16))  # 16 is out of range

    with pytest.raises(ValueError, match="Invalid shard_id"):
        sharding.reassign_shards((-1, 0, 1))  # -1 is out of range


# Distributed Lock Tests (unit tests without real PostgreSQL)
def test_distributed_lock_initialization(test_profile: MetadataStoreProfile) -> None:
    """Test distributed lock initialization."""
    lock = DistributedLock(profile=test_profile)
    assert lock._lock_namespace == "campaign_queue"


def test_distributed_lock_key_generation() -> None:
    """Test lock key generation is deterministic."""
    profile = MetadataStoreProfile(
        profile_id="test.postgresql.lock",
        backend=MetadataStoreBackend.POSTGRESQL,
        database_uri="postgresql://localhost:5432/test_db",
        schema_name="public",
        authorization_ref="test.auth.lock",
        username_secret_ref=SecretRef(
            secret_id="test.user",
            env_var="CHEM_COMPUTE_TEST_USER",
            scope=SecretScope.LOCAL_DEV,
        ),
        password_secret_ref=SecretRef(
            secret_id="test.password",
            env_var="CHEM_COMPUTE_TEST_PASSWORD",
            scope=SecretScope.LOCAL_DEV,
        ),
        persistent_write_scope="postgresql_schema_only",
        requested_side_effect_level=SideEffectLevel.P4,
        local_only=False,
    )

    lock1 = DistributedLock(profile=profile)
    lock2 = DistributedLock(profile=profile)

    # Same resource should generate same key
    key1 = lock1._lock_key("campaign-001")
    key2 = lock2._lock_key("campaign-001")

    assert key1 == key2
    assert isinstance(key1, int)

    # Different resources should generate different keys
    key3 = lock1._lock_key("campaign-002")
    assert key3 != key1


# Leader Election Tests (unit tests without real PostgreSQL)
def test_leader_election_initialization(test_profile: MetadataStoreProfile) -> None:
    """Test leader election initialization."""
    election = LeaderElection(
        profile=test_profile,
        instance_id="instance-1",
    )

    assert election._instance_id == "instance-1"
    assert election._is_leader is False


def test_leader_election_not_leader_initially(test_profile: MetadataStoreProfile) -> None:
    """Test that instance is not leader initially."""
    election = LeaderElection(
        profile=test_profile,
        instance_id="instance-1",
    )

    assert not election.is_leader()


# Distributed Coordinator Integration Tests
def test_distributed_coordinator_initialization(test_profile: MetadataStoreProfile) -> None:
    """Test distributed coordinator initialization."""
    coordinator = DistributedCoordinator(
        profile=test_profile,
        instance_id="instance-1",
        total_shards=16,
    )

    assert coordinator._instance_id == "instance-1"
    assert coordinator.sharding.get_assigned_shards() == tuple(range(16))
    assert not coordinator.election.is_leader()


def test_distributed_coordinator_metadata(test_profile: MetadataStoreProfile) -> None:
    """Test coordinator instance metadata."""
    coordinator = DistributedCoordinator(
        profile=test_profile,
        instance_id="instance-1",
        total_shards=8,
        assigned_shard_ids=(0, 1, 2, 3),
    )

    metadata = coordinator.get_instance_metadata()

    assert metadata.instance_id == "instance-1"
    assert metadata.role == CoordinatorRole.FOLLOWER  # Not leader initially
    assert metadata.task_shard_ids == (0, 1, 2, 3)
    assert metadata.started_at <= datetime.now(UTC)


def test_distributed_coordinator_sharding_integration(test_profile: MetadataStoreProfile) -> None:
    """Test coordinator sharding integration."""
    coordinator1 = DistributedCoordinator(
        profile=test_profile,
        instance_id="instance-1",
        total_shards=16,
        assigned_shard_ids=tuple(range(8)),
    )

    coordinator2 = DistributedCoordinator(
        profile=test_profile,
        instance_id="instance-2",
        total_shards=16,
        assigned_shard_ids=tuple(range(8, 16)),
    )

    # Test that campaigns are properly distributed
    campaign_ids = [f"campaign-{i:04d}" for i in range(100)]

    for campaign_id in campaign_ids:
        responsible1 = coordinator1.sharding.is_responsible_for(campaign_id)
        responsible2 = coordinator2.sharding.is_responsible_for(campaign_id)

        # Exactly one coordinator should be responsible
        assert responsible1 != responsible2


def test_distributed_coordinator_close(test_profile: MetadataStoreProfile) -> None:
    """Test coordinator cleanup."""
    coordinator = DistributedCoordinator(
        profile=test_profile,
        instance_id="instance-1",
        total_shards=16,
    )

    # Should not raise
    coordinator.close()


# NOTE: Full integration tests with real PostgreSQL connections require:
# 1. PostgreSQL server running
# 2. Test database created
# 3. Proper credentials configured
# These tests are marked as integration tests and can be run separately
# with pytest -m integration when the test environment is ready.


@pytest.mark.integration
def test_distributed_lock_acquire_release_real(test_profile: MetadataStoreProfile) -> None:
    """Test distributed lock acquire/release with real PostgreSQL.

    This test requires a running PostgreSQL instance.
    """
    lock = DistributedLock(profile=test_profile)

    try:
        # Acquire lock
        acquired = lock.acquire(resource_name="test-resource", timeout_seconds=5.0)
        assert acquired

        # Release lock
        released = lock.release(resource_name="test-resource")
        assert released
    finally:
        lock.close()


@pytest.mark.integration
def test_distributed_lock_concurrent_access_real(test_profile: MetadataStoreProfile) -> None:
    """Test that distributed locks prevent concurrent access.

    This test requires a running PostgreSQL instance.
    """
    lock1 = DistributedLock(profile=test_profile)
    lock2 = DistributedLock(profile=test_profile)

    try:
        # Lock 1 acquires
        acquired1 = lock1.acquire(resource_name="test-resource", timeout_seconds=5.0)
        assert acquired1

        # Lock 2 should fail to acquire with timeout
        acquired2 = lock2.acquire(resource_name="test-resource", timeout_seconds=0.5)
        assert not acquired2

        # Lock 1 releases
        released1 = lock1.release(resource_name="test-resource")
        assert released1

        # Lock 2 should now succeed
        acquired2 = lock2.acquire(resource_name="test-resource", timeout_seconds=5.0)
        assert acquired2

        released2 = lock2.release(resource_name="test-resource")
        assert released2
    finally:
        lock1.close()
        lock2.close()


@pytest.mark.integration
def test_leader_election_become_leader_real(test_profile: MetadataStoreProfile) -> None:
    """Test leader election with real PostgreSQL.

    This test requires a running PostgreSQL instance.
    """
    election = LeaderElection(
        profile=test_profile,
        instance_id="instance-1",
        lease_duration_seconds=30,
    )

    try:
        # Try to become leader
        became_leader = election.try_become_leader()
        assert became_leader
        assert election.is_leader()

        # Get current leader
        current_leader = election.get_current_leader()
        assert current_leader == "instance-1"
    finally:
        election.close()


@pytest.mark.integration
def test_leader_election_single_leader_real(test_profile: MetadataStoreProfile) -> None:
    """Test that only one instance can be leader at a time.

    This test requires a running PostgreSQL instance.
    """
    election1 = LeaderElection(
        profile=test_profile,
        instance_id="instance-1",
        lease_duration_seconds=30,
    )

    election2 = LeaderElection(
        profile=test_profile,
        instance_id="instance-2",
        lease_duration_seconds=30,
    )

    try:
        # Instance 1 becomes leader
        became_leader1 = election1.try_become_leader()
        assert became_leader1
        assert election1.is_leader()

        # Instance 2 should fail to become leader
        became_leader2 = election2.try_become_leader()
        assert not became_leader2
        assert not election2.is_leader()

        # Both should see instance-1 as leader
        assert election1.get_current_leader() == "instance-1"
        assert election2.get_current_leader() == "instance-1"
    finally:
        election1.close()
        election2.close()


@pytest.mark.integration
def test_leader_election_heartbeat_real(test_profile: MetadataStoreProfile) -> None:
    """Test leader heartbeat mechanism with real PostgreSQL.

    This test requires a running PostgreSQL instance.
    """
    election = LeaderElection(
        profile=test_profile,
        instance_id="instance-1",
        lease_duration_seconds=30,
        heartbeat_interval_seconds=5,
    )

    try:
        # Become leader
        election.try_become_leader()
        assert election.is_leader()

        # Send heartbeat
        heartbeat_ok = election.send_heartbeat()
        assert heartbeat_ok
        assert election.is_leader()

        # Multiple heartbeats should work
        for _ in range(3):
            time.sleep(1)
            heartbeat_ok = election.send_heartbeat()
            assert heartbeat_ok
    finally:
        election.close()


@pytest.mark.integration
def test_leader_election_lease_expiry_real(test_profile: MetadataStoreProfile) -> None:
    """Test that leader lease expires without heartbeat.

    This test requires a running PostgreSQL instance.
    """
    election1 = LeaderElection(
        profile=test_profile,
        instance_id="instance-1",
        lease_duration_seconds=2,  # Short lease for testing
    )

    election2 = LeaderElection(
        profile=test_profile,
        instance_id="instance-2",
        lease_duration_seconds=2,
    )

    try:
        # Instance 1 becomes leader
        election1.try_become_leader()
        assert election1.is_leader()

        # Wait for lease to expire (no heartbeat)
        time.sleep(3)

        # Instance 2 should now be able to become leader
        became_leader2 = election2.try_become_leader()
        assert became_leader2
        assert election2.is_leader()

        # Instance 1 is no longer leader
        assert not election1.is_leader()
    finally:
        election1.close()
        election2.close()


def _expire_leader(election: LeaderElection) -> None:
    from psycopg2 import sql

    with election._connection.cursor() as cursor:
        cursor.execute(
            sql.SQL(
                "UPDATE {} SET leader_heartbeat_at = clock_timestamp() - interval '1 hour'"
            ).format(sql.Identifier(election._profile.schema_name, election._election_table))
        )
    election._connection.commit()


@pytest.mark.integration
def test_expired_leader_cannot_revive_itself_with_heartbeat(test_profile) -> None:
    election = LeaderElection(profile=test_profile, instance_id="expired")
    try:
        assert election.try_become_leader()
        _expire_leader(election)
        assert not election.send_heartbeat()
        assert not election.is_leader()
        assert election.get_current_leader() is None
    finally:
        election.close()


@pytest.mark.integration
@pytest.mark.parametrize("action", ["resign", "send_heartbeat", "is_leader"])
def test_same_name_old_generation_cannot_delete_new_leader(test_profile, action) -> None:
    old = LeaderElection(profile=test_profile, instance_id="same-name")
    new = LeaderElection(profile=test_profile, instance_id="same-name")
    try:
        assert old.try_become_leader()
        _expire_leader(old)
        assert new.try_become_leader()
        result = getattr(old, action)()
        if action != "resign":
            assert result is False
        assert new.get_current_leader() == "same-name"
        assert new.is_leader()
    finally:
        old.close()
        new.close()


@pytest.mark.integration
def test_database_error_clears_cached_leadership(test_profile, monkeypatch) -> None:
    election = LeaderElection(profile=test_profile, instance_id="connection-error")
    try:
        assert election.try_become_leader()

        def fail():
            raise OSError("simulated disconnected database")

        with monkeypatch.context() as context:
            context.setattr(election, "_connect", fail)
            with pytest.raises(OSError):
                election.is_leader()
        assert election._is_leader is False
    finally:
        election.close()


@pytest.mark.integration
def test_leader_lease_uses_database_clock(test_profile, monkeypatch) -> None:
    import chem_compute_campaign.distributed_coordination as coordination

    class UnavailableLocalClock:
        @staticmethod
        def now(*_args):
            raise AssertionError("local clock must not determine database leases")

    election = LeaderElection(profile=test_profile, instance_id="database-clock")
    try:
        with monkeypatch.context() as context:
            context.setattr(coordination, "datetime", UnavailableLocalClock)
            assert election.try_become_leader()
            assert election.is_leader()
            assert election.send_heartbeat()
            assert election.get_current_leader() == "database-clock"
    finally:
        election.close()
