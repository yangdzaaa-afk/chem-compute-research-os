"""Latest durable ownership gates one exclusive original-file publication."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest
from chem_compute_core.durable_state import (
    DurableStateRecord,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_ops.durable_artifact_materialization import (
    DURABLE_ARTIFACT_MATERIALIZATION_VERSION,
    DurableArtifactMaterializationError,
    DurableArtifactMaterializer,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from .test_artifact_local_materialization import _case

SOURCE = "a" * 64


@pytest.fixture
def case(tmp_path):
    request, executor, runner, store = _case(tmp_path, b"\0\xfforiginal bytes")
    journal = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
    return request, executor, runner, store, journal


def _execute(case, *, materializer=None, request=None, guard=lambda: None, **kwargs):
    original, _, runner, store, journal = case
    return (materializer or DurableArtifactMaterializer(store=journal)).execute(
        request or original,
        runner=runner,
        artifact_store=store,
        source_sha256=SOURCE,
        expected_collection_sha256=digest(
            original.checkpoint.source.collection_result.model_dump(mode="json")
        ),
        guard=guard,
        **kwargs,
    )


def _target(request):
    return Path(request.destination_directory) / request.checkpoint.request.filename


@pytest.mark.parametrize("authority", ["expired", "missing"])
def test_completed_new_instance_recovery_is_readonly_and_preserves_original_receipt(
    case, authority
):
    request, executor, _, _, journal = case
    result = _execute(case)
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"
    assert result.record.schema_ref == DURABLE_ARTIFACT_MATERIALIZATION_VERSION
    assert result.record.payload["active"] is False
    assert result.record.payload["publication_pending"] is False
    assert result.record.payload["preparation"]
    assert result.record.payload["receipt"] == result.receipt.model_dump(mode="json")
    before = len(executor.calls), result.record
    expired = request.model_copy(deep=True)
    if authority == "expired":
        expired.authorization_ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    else:
        expired = expired.model_copy(update={"authorization_ticket": None})
    expired = expired.model_copy(update={"operator": "new observer", "purpose": "history"})

    def forbidden():
        pytest.fail("historical recovery requested current write authority")

    class ReadOnlyStore:
        def read(self, key):
            return journal.read(key)

        def compare_and_set(self, _request):
            pytest.fail("historical recovery attempted a journal write")

    materializer = DurableArtifactMaterializer(store=ReadOnlyStore())
    replay = _execute(case, materializer=materializer, request=expired, guard=forbidden)
    assert replay.receipt == result.receipt
    assert replay.record == result.record
    assert (len(executor.calls), materializer.read(result.record.key.entity_id)) == before


def test_completed_recovery_rechecks_lower_current_budget_without_writes(case):
    request, executor, _, _, journal = case
    result = _execute(case)
    limited = request.model_copy(
        update={"max_bytes": result.receipt.original_artifact.byte_size - 1}
    )

    def forbidden():
        pytest.fail("budget refusal tried current authority")

    class ReadOnlyStore:
        def read(self, key):
            return journal.read(key)

        def compare_and_set(self, _write):
            pytest.fail("budget refusal attempted a journal write")

    count = len(executor.calls)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(
            case,
            materializer=DurableArtifactMaterializer(store=ReadOnlyStore()),
            request=limited,
            guard=forbidden,
        )
    assert stopped.value.latest_record == result.record
    assert len(executor.calls) == count
    assert journal.read(result.record.key) == result.record


def test_identity_locks_physical_destination_independently_of_authority_and_archive(case):
    request, _, _, _, journal = case
    materializer = DurableArtifactMaterializer(store=journal)
    changed = request.model_copy(
        update={
            "authorization_ticket": None,
            "max_bytes": 1,
            "operator": "other",
            "purpose": "other",
        }
    )
    assert materializer.materialization_id_for(changed) == materializer.materialization_id_for(
        request
    )
    changed = changed.model_copy(
        update={
            "checkpoint": changed.checkpoint.model_copy(
                update={
                    "request": changed.checkpoint.request.model_copy(update={"max_bytes": 10000})
                }
            )
        }
    )
    assert materializer.materialization_id_for(changed) == materializer.materialization_id_for(
        request
    )
    changed = request.model_copy(
        update={"destination_directory": request.destination_directory + "-other"}
    )
    assert materializer.materialization_id_for(changed) != materializer.materialization_id_for(
        request
    )


class _FaultStore:
    def __init__(self, delegate, *, fail_at, after_commit=False, idempotent=False):
        self.delegate, self.fail_at = delegate, fail_at
        self.after_commit, self.idempotent = after_commit, idempotent
        self.calls = 0

    def read(self, key):
        return self.delegate.read(key)

    def compare_and_set(self, write):
        self.calls += 1
        if self.calls != self.fail_at:
            return self.delegate.compare_and_set(write)
        if not self.after_commit:
            raise OSError("journal not acknowledged")
        receipt = self.delegate.compare_and_set(write)
        if self.idempotent:
            return DurableStateWriteReceipt(
                status=DurableStateWriteStatus.IDEMPOTENT_REPLAY,
                current_revision=receipt.current_revision,
                record=receipt.record,
            )
        raise OSError("journal reply lost after actual commit")


@pytest.mark.parametrize("fail_at", [1, 2, 3])
@pytest.mark.parametrize("after_commit", [False, True])
def test_uncertain_journal_preserves_actual_latest_and_never_republishes(
    case, fail_at, after_commit
):
    request, executor, _, _, journal = case
    materializer = DurableArtifactMaterializer(
        store=_FaultStore(journal, fail_at=fail_at, after_commit=after_commit)
    )
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer)
    latest = DurableArtifactMaterializer(store=journal).read(
        materializer.materialization_id_for(request)
    )
    assert stopped.value.latest_record == latest
    assert _target(request).exists() == (fail_at == 3)
    if latest is not None:
        count = len(executor.calls)
        if latest.payload["receipt"] is None:
            assert latest.payload["active"] is True
            with pytest.raises(DurableArtifactMaterializationError):
                _execute(case)
        else:
            assert _execute(case).record == latest
        assert journal.read(latest.key) == latest
        assert len(executor.calls) == count


def test_idempotent_claim_receipt_never_grants_publication_ownership(case):
    request, _, _, _, journal = case
    materializer = DurableArtifactMaterializer(
        store=_FaultStore(journal, fail_at=1, after_commit=True, idempotent=True)
    )
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer)
    assert stopped.value.latest_record.payload["active"] is True
    assert not _target(request).exists()
    assert not list(Path(request.destination_directory).iterdir())


def test_lost_publication_reply_keeps_original_preparation_and_pending(case, monkeypatch):
    from chem_compute_core import file_output

    request, executor, _, _, journal = case
    link = file_output.os.link
    calls = 0

    def lose_reply(*args, **kwargs):
        nonlocal calls
        calls += 1
        link(*args, **kwargs)
        raise OSError("unverified publication reply lost")

    monkeypatch.setattr(file_output.os, "link", lose_reply)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case)
    latest = stopped.value.latest_record
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"
    assert latest.payload["preparation"]
    assert latest.payload["active"] is True
    assert latest.payload["publication_pending"] is True
    assert latest.payload["receipt"] is None
    assert "unverified" not in str(stopped.value)
    before = len(executor.calls), journal.read(latest.key)
    for changed in (
        request,
        request.model_copy(update={"max_bytes": 8192, "authorization_ticket": None}),
    ):
        with pytest.raises(DurableArtifactMaterializationError):
            _execute(case, request=changed)
    assert calls == 1
    assert (len(executor.calls), journal.read(latest.key)) == before


def test_known_error_before_preparation_releases_only_own_claim_and_can_retry(case):
    request, _, _, _, journal = case
    calls = 0

    def guard():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("current authority revoked")

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, guard=guard)
    latest = stopped.value.latest_record
    assert latest.payload["active"] is False
    assert latest.payload["preparation"] is None
    assert not _target(request).exists()
    assert journal.read(latest.key) == latest
    assert _execute(case).receipt.path == _target(request)


def test_two_instances_have_exactly_one_publisher(case):
    request, _, _, _, journal = case
    barrier = Barrier(2)

    class RacingStore:
        def __init__(self):
            self.first = True

        def read(self, key):
            result = journal.read(key)
            if self.first:
                self.first = False
                barrier.wait(timeout=10)
            return result

        def compare_and_set(self, write):
            return journal.compare_and_set(write)

    def execute():
        try:
            return _execute(case, materializer=DurableArtifactMaterializer(store=RacingStore()))
        except DurableArtifactMaterializationError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: execute(), range(2)))
    assert sum(not isinstance(value, DurableArtifactMaterializationError) for value in results) == 1
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"


@pytest.mark.parametrize("when", ["before_prepared", "after_prepared", "after_publication"])
def test_external_owner_change_stops_without_overwriting_latest(case, when):
    request, executor, _, _, journal = case
    materializer = DurableArtifactMaterializer(store=journal)
    materialization_id = materializer.materialization_id_for(request)
    stolen = None

    def guard():
        nonlocal stolen
        latest = materializer.read(materialization_id)
        if latest is None or stolen is not None:
            return
        is_prepared = latest.payload["preparation"] is not None
        is_published = _target(request).exists()
        if (
            (when == "before_prepared" and not is_prepared)
            or (when == "after_prepared" and is_prepared and not is_published)
            or (when == "after_publication" and is_published)
        ):
            stolen = journal.compare_and_set(
                DurableStateWriteRequest(
                    key=latest.key,
                    schema_ref=latest.schema_ref,
                    expected_revision=latest.revision,
                    payload=dict(latest.payload, owner_id="b" * 32),
                    recorded_at=datetime.now(UTC),
                )
            ).record

    before = len(executor.calls)
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer, guard=guard)
    assert stolen is not None
    assert stopped.value.latest_record == stolen
    assert journal.read(stolen.key) == stolen
    assert _target(request).exists() == (when == "after_publication")
    assert len(executor.calls) == before


@pytest.mark.parametrize("after_publication", [False, True])
def test_revoked_guard_after_preparation_preserves_pending_without_retry(case, after_publication):
    request, _, _, _, journal = case
    materializer = DurableArtifactMaterializer(store=journal)

    def guard():
        latest = materializer.read(materializer.materialization_id_for(request))
        if (
            latest is not None
            and latest.payload["preparation"] is not None
            and _target(request).exists() == after_publication
        ):
            raise ValueError("current authority revoked")

    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case, materializer=materializer, guard=guard)
    latest = stopped.value.latest_record
    assert latest.payload["preparation"]
    assert latest.payload["publication_pending"] is True
    assert latest.payload["active"] is True
    assert _target(request).exists() == after_publication

    def forbidden():
        pytest.fail("pending publication attempted to renew authority")

    with pytest.raises(DurableArtifactMaterializationError):
        _execute(case, guard=forbidden)
    assert journal.read(latest.key) == latest


def test_existing_same_bytes_never_becomes_a_successful_durable_receipt(case):
    request, _, _, _, journal = case
    _target(request).write_bytes(b"\0\xfforiginal bytes")
    original_identity = _target(request).stat().st_ino
    with pytest.raises(DurableArtifactMaterializationError) as stopped:
        _execute(case)
    latest = stopped.value.latest_record
    assert latest.payload["preparation"]
    assert latest.payload["receipt"] is None
    assert latest.payload["publication_pending"] is True
    assert _target(request).read_bytes() == b"\0\xfforiginal bytes"
    assert _target(request).stat().st_ino == original_identity
    assert journal.read(latest.key) == latest


@pytest.mark.parametrize("fault", ["source", "collection", "checkpoint"])
def test_existing_latest_rejects_new_source_or_checkpoint(case, fault):
    request, executor, runner, store, journal = case
    result = _execute(case)
    source = SOURCE
    collection = digest(request.checkpoint.source.collection_result.model_dump(mode="json"))
    if fault == "source":
        source = "b" * 64
    elif fault == "collection":
        collection = "b" * 64
    else:
        request = request.model_copy(
            update={
                "checkpoint": request.checkpoint.model_copy(
                    update={
                        "request": request.checkpoint.request.model_copy(
                            update={"max_bytes": 10000}
                        )
                    }
                )
            }
        )
    count = len(executor.calls)
    with pytest.raises(DurableArtifactMaterializationError):
        DurableArtifactMaterializer(store=journal).execute(
            request,
            runner=runner,
            artifact_store=store,
            source_sha256=source,
            expected_collection_sha256=collection,
            guard=lambda: None,
        )
    assert journal.read(result.record.key) == result.record
    assert len(executor.calls) == count


@pytest.mark.parametrize(
    "fault",
    [
        "schema",
        "hash",
        "active",
        "source",
        "preparation",
        "receipt",
        "destination",
        "rehashed_preparation",
        "rehashed_receipt",
    ],
)
def test_read_rejects_corrupt_shape_identity_and_binding(case, fault):
    request, _, _, _, _ = case
    record = _execute(case).record
    payload = deepcopy(record.payload)
    if fault == "schema":
        record = record.model_copy(update={"schema_ref": "unknown"})
    elif fault == "hash":
        record = record.model_copy(update={"payload_sha256": "0" * 64})
    else:
        if fault == "active":
            payload["active"] = 1
        elif fault == "source":
            payload["source_sha256"] = "invalid"
        elif fault == "preparation":
            payload["preparation"] = None
        elif fault == "receipt":
            payload["publication_pending"] = True
        elif fault == "rehashed_preparation":
            preparation = payload["preparation"]
            preparation["collection_result_sha256"] = "b" * 64
            preparation["preparation_id"] = "artifact.materialization.preparation." + digest(
                {key: value for key, value in preparation.items() if key != "preparation_id"}
            )
        elif fault == "rehashed_receipt":
            receipt = payload["receipt"]
            receipt["file_identity"][1] += 1
            receipt["receipt_id"] = "artifact.materialization." + digest(
                {key: value for key, value in receipt.items() if key != "receipt_id"}
            )
        else:
            payload["request"] = request.model_copy(
                update={"destination_directory": request.destination_directory + "-other"}
            ).model_dump(mode="json")
        record = DurableStateRecord.issue(
            key=record.key,
            schema_ref=record.schema_ref,
            revision=record.revision,
            payload=payload,
            recorded_at=record.recorded_at,
        )

    class CorruptStore:
        def read(self, _key):
            return record

        def compare_and_set(self, _write):
            pytest.fail("untrusted read attempted a journal write")

    with pytest.raises(ValueError):
        DurableArtifactMaterializer(store=CorruptStore()).read(record.key.entity_id)
