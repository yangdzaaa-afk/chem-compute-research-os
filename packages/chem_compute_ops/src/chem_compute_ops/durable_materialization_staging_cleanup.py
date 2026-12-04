"""One durable intent around the existing exact staging-alias cleanup operation."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Self

from chem_compute_core.contracts import GateStatus
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_core.object_store import ArtifactStore
from pydantic import BaseModel, ConfigDict, model_validator

from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationReconciliation
from chem_compute_ops.durable_artifact_materialization import (
    DURABLE_ARTIFACT_MATERIALIZATION_VERSION,
    DurableArtifactMaterializer,
    _MaterializationState,
)
from chem_compute_ops.materialization_staging_cleanup import (
    ArtifactMaterializationStagingCleanupError,
    ArtifactMaterializationStagingCleanupReceipt,
    ArtifactMaterializationStagingCleanupRequest,
    _admission,
    cleanup_materialization_staging_alias,
    plan_materialization_staging_cleanup,
    read_materialization_staging_cleanup,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

DURABLE_MATERIALIZATION_STAGING_CLEANUP_VERSION = (
    "chem_compute_ops.durable_materialization_staging_cleanup.v1"
)


def _pin(value: object) -> None:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("durable staging cleanup requires exact SHA-256 pins")


def _budget(value: object) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("durable staging cleanup requires nonnegative integer budgets")


def _size(payload: Any) -> int:
    return len(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    )


def _baseline(record: DurableStateRecord) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.payload.items()
        if key not in {"receipt", "active", "publication_pending"}
    }


class _CleanupState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    materialization_record: DurableStateRecord
    request: ArtifactMaterializationStagingCleanupRequest
    receipt: ArtifactMaterializationStagingCleanupReceipt | None = None

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        original = self.materialization_record
        if original.schema_ref != DURABLE_ARTIFACT_MATERIALIZATION_VERSION:
            raise ValueError("durable staging cleanup original record schema mismatch")
        state = _MaterializationState.model_validate_json(json.dumps(original.payload), strict=True)
        if (
            not state.active
            or not state.publication_pending
            or state.receipt is not None
            or state.preparation is None
            or state.preparation != self.request.plan.preparation
            or DurableArtifactMaterializer.materialization_id_for(state.request)
            != original.key.entity_id
        ):
            raise ValueError("durable staging cleanup requires the original pending preparation")
        if self.receipt is not None and self.receipt.request != self.request:
            raise ValueError("durable staging cleanup completed request changed")
        return self


@dataclass(frozen=True)
class DurableMaterializationStagingCleanupOutcome:
    record: DurableStateRecord
    materialization_record: DurableStateRecord
    receipt: ArtifactMaterializationStagingCleanupReceipt


class DurableMaterializationStagingCleanupError(RuntimeError):
    def __init__(
        self,
        *,
        latest_record: DurableStateRecord | None,
        materialization_record: DurableStateRecord | None,
        original_error: BaseException,
        unlink_attempted: bool | None = False,
        unlink_returned: bool | None = False,
        unlink_may_have_occurred: bool | None = False,
        observed_receipt: ArtifactMaterializationStagingCleanupReceipt | None = None,
        observed_reconciliation: ArtifactMaterializationReconciliation | None = None,
    ) -> None:
        super().__init__("durable staging cleanup stopped; inspect without retrying unlink")
        self.latest_record = self.record = latest_record
        self.materialization_record = materialization_record
        self.original_error = original_error
        self.unlink_attempted = unlink_attempted
        self.unlink_returned = unlink_returned
        self.unlink_may_have_occurred = unlink_may_have_occurred
        self.observed_receipt = observed_receipt
        self.observed_reconciliation = observed_reconciliation


class DurableMaterializationStagingCleaner:
    def __init__(self, *, store: DurableStateStorePort, state_namespace: str = "vasp_submission") -> None:
        self.materializer = DurableArtifactMaterializer(
            store=store, state_namespace=state_namespace
        )
        self.store = store
        self.scope = "ops.materialization_staging_cleanups." + state_namespace

    def _key(self, materialization_id: str) -> DurableStateKey:
        if (
            type(materialization_id) is not str
            or re.fullmatch(r"artifact-materialization\.[0-9a-f]{64}", materialization_id) is None
        ):
            raise ValueError("durable staging cleanup materialization ID is invalid")
        return DurableStateKey(
            scope=self.scope,
            entity_id="materialization-staging-cleanup."
            + digest({"materialization_id": materialization_id}),
        )

    def _read_record(self, materialization_id: str) -> DurableStateRecord | None:
        key = self._key(materialization_id)
        record = self.store.read(key)
        if record is None:
            return None
        if not isinstance(record, DurableStateRecord):
            raise ValueError("durable staging cleanup returned an invalid record")
        record = DurableStateRecord.model_validate_json(record.model_dump_json(), strict=True)
        state = _CleanupState.model_validate_json(json.dumps(record.payload), strict=True)
        if (
            record.key != key
            or record.schema_ref != DURABLE_MATERIALIZATION_STAGING_CLEANUP_VERSION
            or digest(state.model_dump(mode="json")) != record.payload_sha256
            or state.materialization_record.key.scope != self.materializer.scope
            or state.materialization_record.key.entity_id != materialization_id
        ):
            raise ValueError("durable staging cleanup record or original binding mismatch")
        return record

    def _main(self, materialization_id: str, original: DurableStateRecord) -> DurableStateRecord:
        current = self.materializer.read(materialization_id)
        if (
            current is None
            or _baseline(current) != _baseline(original)
            or current.revision < original.revision
            or (current.revision == original.revision and current != original)
            or (current.revision > original.revision and current.payload["receipt"] is None)
        ):
            raise ValueError("durable staging cleanup original immutable binding changed")
        return current

    def _failure(
        self, materialization_id: str, error: BaseException, **facts: Any
    ) -> DurableMaterializationStagingCleanupError:
        latest: DurableStateRecord | None = None
        main: DurableStateRecord | None = None
        with suppress(Exception):
            latest = self._read_record(materialization_id)
        with suppress(Exception):
            main = self.materializer.read(materialization_id)
        return DurableMaterializationStagingCleanupError(
            latest_record=latest, materialization_record=main, original_error=error, **facts
        )

    def read(self, materialization_id: str) -> DurableStateRecord | None:
        """Read structure and original binding only; no file I/O or current authority."""
        record = self._read_record(materialization_id)
        if record is not None:
            original = DurableStateRecord.model_validate_json(
                json.dumps(record.payload["materialization_record"]), strict=True
            )
            self._main(materialization_id, original)
        return record

    def read_latest_record(self, materialization_id: str) -> DurableStateRecord | None:
        """Read validated stored facts for failure reporting, without current-main admission.

        This is not successful recovery or file verification. It preserves an
        actual cleanup intent/receipt even if the current main binding drifted.
        """
        return self._read_record(materialization_id)

    def _commit(
        self,
        materialization_id: str,
        state: _CleanupState,
        previous: DurableStateRecord | None,
    ) -> DurableStateRecord:
        state = _CleanupState.model_validate_json(state.model_dump_json(), strict=True)
        revision = previous.revision if previous is not None else 0
        payload = state.model_dump(mode="json")
        result = self.store.compare_and_set(
            DurableStateWriteRequest(
                key=self._key(materialization_id),
                schema_ref=DURABLE_MATERIALIZATION_STAGING_CLEANUP_VERSION,
                expected_revision=revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        if not isinstance(result, DurableStateWriteReceipt):
            raise ValueError("durable staging cleanup returned an invalid write receipt")
        result = DurableStateWriteReceipt.model_validate_json(result.model_dump_json(), strict=True)
        expected = DurableStateWriteStatus.UPDATED if previous else DurableStateWriteStatus.CREATED
        if (
            result.status != expected
            or result.current_revision != revision + 1
            or result.record is None
            or result.record.key != self._key(materialization_id)
            or result.record.schema_ref != DURABLE_MATERIALIZATION_STAGING_CLEANUP_VERSION
            or result.record.payload != payload
            or self._read_record(materialization_id) != result.record
        ):
            raise ValueError("durable staging cleanup ownership or readback was not acquired")
        return result.record

    def execute(
        self,
        materialization_id: str,
        *,
        expected_record_sha256: str,
        request: ArtifactMaterializationStagingCleanupRequest,
        max_record_bytes: int,
        runner: SshSlurmRunner,
        artifact_store: ArtifactStore,
        guard: Callable[[], None],
    ) -> DurableMaterializationStagingCleanupOutcome:
        """Persist one intent, perform one existing exact unlink, then save its receipt.

        Any existing intent blocks retries, including known pre-unlink errors.
        Budgets apply to each full canonical payload, not database overhead.
        The original materialization record is never written by this operation.
        """
        attempted: bool | None = False
        returned: bool | None = False
        may_have_occurred: bool | None = False
        observed: ArtifactMaterializationStagingCleanupReceipt | None = None
        reconciliation: ArtifactMaterializationReconciliation | None = None
        try:
            _pin(expected_record_sha256)
            _budget(max_record_bytes)
            if not isinstance(request, ArtifactMaterializationStagingCleanupRequest):
                raise ValueError("durable staging cleanup requires a validated cleanup request")
            request = ArtifactMaterializationStagingCleanupRequest.model_validate_json(
                request.model_dump_json(), strict=True
            )
            if not callable(guard):
                raise ValueError("durable staging cleanup requires a current-operation guard")
            original = self.materializer.read(materialization_id)
            if (
                original is None
                or digest(original.model_dump(mode="json")) != expected_record_sha256
            ):
                raise ValueError("durable staging cleanup original latest record pin mismatch")
            previous = self.read(materialization_id)
            if previous is not None:
                attempted = returned = may_have_occurred = (
                    True if previous.payload["receipt"] is not None else None
                )
                raise ValueError("durable staging cleanup existing intent cannot retry unlink")
            state = _CleanupState(materialization_record=original, request=request)
            if _size(state.model_dump(mode="json")) > max_record_bytes:
                raise ValueError("durable staging cleanup intent exceeds record budget")

            def source_guard() -> None:
                if self.materializer.read(materialization_id) != original:
                    raise ValueError("durable staging cleanup original latest state changed")
                if guard() is not None:  # type: ignore[func-returns-value]
                    raise ValueError("durable staging cleanup guard must return None")
                if self.materializer.read(materialization_id) != original:
                    raise ValueError("durable staging cleanup original history changed")

            source_guard()
            if _admission(request).gate.status != GateStatus.PASS:
                raise ValueError("durable staging cleanup current authority denied")
            planned = plan_materialization_staging_cleanup(
                request.plan.preparation,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=request.plan.preparation.request.collection_request,
                max_bytes=request.plan.max_bytes,
            )
            if planned != request.plan:
                raise ValueError("durable staging cleanup selected first plan changed")
            source_guard()
            latest = self._commit(materialization_id, state, None)

            def owned_guard() -> None:
                if self._read_record(materialization_id) != latest:
                    raise ValueError("durable staging cleanup intent changed")
                source_guard()
                if self._read_record(materialization_id) != latest:
                    raise ValueError("durable staging cleanup ownership changed")

            owned_guard()
            attempted = returned = may_have_occurred = None
            observed = cleanup_materialization_staging_alias(
                request,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=request.plan.preparation.request.collection_request,
                revalidate=owned_guard,
            )
            attempted = returned = may_have_occurred = True
            reconciliation = observed.reconciliation
            owned_guard()
            read_materialization_staging_cleanup(
                observed,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=request.plan.preparation.request.collection_request,
            )
            completed = state.model_copy(update={"receipt": observed})
            if _size(completed.model_dump(mode="json")) > max_record_bytes:
                raise ValueError("durable staging cleanup completion exceeds record budget")
            latest = self._commit(materialization_id, completed, latest)
            owned_guard()
            read_materialization_staging_cleanup(
                observed,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=request.plan.preparation.request.collection_request,
            )
            owned_guard()
            return DurableMaterializationStagingCleanupOutcome(latest, original, observed)
        except Exception as error:
            if isinstance(error, ArtifactMaterializationStagingCleanupError):
                attempted = error.unlink_attempted
                returned = error.unlink_returned
                may_have_occurred = error.unlink_may_have_occurred
                reconciliation = error.reconciliation
            raise self._failure(
                materialization_id,
                error,
                unlink_attempted=attempted,
                unlink_returned=returned,
                unlink_may_have_occurred=may_have_occurred,
                observed_receipt=observed,
                observed_reconciliation=reconciliation,
            ) from error

    def verify_completed(
        self,
        materialization_id: str,
        *,
        expected_record_sha256: str,
        expected_cleanup_record_sha256: str,
        max_bytes: int,
        max_record_bytes: int,
        runner: SshSlurmRunner,
        artifact_store: ArtifactStore,
    ) -> DurableMaterializationStagingCleanupOutcome:
        """Verify exact latest cleanup/main pins, allowing normal main confirmation.

        This never requests current authority or writes a state/file. An intent
        cannot become a cleanup receipt from observing an absent staging name.
        """
        try:
            _pin(expected_record_sha256)
            _pin(expected_cleanup_record_sha256)
            _budget(max_bytes)
            _budget(max_record_bytes)
            record = self.read(materialization_id)
            main = self.materializer.read(materialization_id)
            if (
                record is None
                or main is None
                or digest(record.model_dump(mode="json")) != expected_cleanup_record_sha256
                or digest(main.model_dump(mode="json")) != expected_record_sha256
            ):
                raise ValueError("durable staging cleanup completed latest pins mismatch")
            state = _CleanupState.model_validate_json(json.dumps(record.payload), strict=True)
            receipt = state.receipt
            if receipt is None:
                raise ValueError("durable staging cleanup intent has no confirmed cleanup receipt")
            if (
                receipt.request.plan.preparation.original_artifact.byte_size > max_bytes
                or _size(record.payload) > max_record_bytes
            ):
                raise ValueError("durable staging cleanup completed replay exceeds caller budget")
            if main.payload["receipt"] is not None and main.payload["receipt"] != (
                receipt.reconciliation.receipt.model_dump(mode="json")
            ):
                raise ValueError(
                    "durable staging cleanup main completion differs from saved observation"
                )
            read_materialization_staging_cleanup(
                receipt,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=receipt.request.plan.preparation.request.collection_request,
            )
            if (
                self.read(materialization_id) != record
                or self.materializer.read(materialization_id) != main
            ):
                raise ValueError("durable staging cleanup completed history changed during replay")
            return DurableMaterializationStagingCleanupOutcome(record, main, receipt)
        except Exception as error:
            raise self._failure(materialization_id, error) from error
