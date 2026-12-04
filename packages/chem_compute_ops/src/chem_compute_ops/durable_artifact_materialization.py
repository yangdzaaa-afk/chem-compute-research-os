"""Durable latest ownership around the existing exclusive local publisher.

An abandoned claim or a prepared publication is never retried or taken over.
Completed history is verified with the original receipt without renewing write
authority. The caller selects the trusted original state store and source guard.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

from chem_compute_core.contracts import ArtifactReceipt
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
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ops.artifact_local_materialization import (
    ArtifactMaterializationPreparation,
    ArtifactMaterializationReceipt,
    ArtifactMaterializationRequest,
    materialize_archived_artifact,
    read_materialization_reconciliation,
    read_materialized_artifact,
    reconcile_materialized_artifact,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

DURABLE_ARTIFACT_MATERIALIZATION_VERSION = "chem_compute_ops.durable_artifact_materialization.v1"
_SHA256 = "^[0-9a-f]{64}$"


def _request(value: ArtifactMaterializationRequest) -> ArtifactMaterializationRequest:
    if not isinstance(value, ArtifactMaterializationRequest):
        raise ValueError("durable materialization requires a validated request")
    checked = ArtifactMaterializationRequest.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    return ArtifactMaterializationRequest.model_validate_json(
        checked.model_dump_json(), strict=True
    )


def _binding(request: ArtifactMaterializationRequest) -> dict[str, Any]:
    return {
        "checkpoint": request.checkpoint.model_dump(mode="json"),
        "collection_request": request.collection_request.model_dump(
            mode="json", exclude={"authorization"}
        ),
        "destination_directory": str(Path(request.destination_directory).resolve()),
    }


def _original(request: ArtifactMaterializationRequest) -> ArtifactReceipt:
    source = request.checkpoint.source
    names = source.collection_request.collection_package.expected_required_files
    return source.collection_result.artifact_bundle.artifacts[names.index(source.filename)]


def _returns_value(callback: Callable[[], object]) -> object:
    """Call a None-declared guard while still checking its actual return value."""
    return callback()


class _MaterializationState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request: ArtifactMaterializationRequest
    source_sha256: str = Field(strict=True, pattern=_SHA256)
    collection_sha256: str = Field(strict=True, pattern=_SHA256)
    owner_id: str = Field(strict=True, pattern="^[0-9a-f]{32}$")
    active: bool = Field(strict=True)
    publication_pending: bool = Field(strict=True)
    preparation: ArtifactMaterializationPreparation | None = None
    receipt: ArtifactMaterializationReceipt | None = None

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        request, preparation, receipt = self.request, self.preparation, self.receipt
        source = request.checkpoint.source
        if (
            digest(source.collection_result.model_dump(mode="json")) != self.collection_sha256
            or source.filename != request.checkpoint.request.filename
            or digest(source.collection_request.model_dump(mode="json", exclude={"authorization"}))
            != digest(request.collection_request.model_dump(mode="json", exclude={"authorization"}))
        ):
            raise ValueError("durable materialization original collection binding mismatch")
        if preparation is not None and (
            digest(preparation.request.model_dump(mode="json"))
            != digest(request.model_dump(mode="json"))
            or preparation.archive_checkpoint_sha256
            != digest(request.checkpoint.model_dump(mode="json"))
            or preparation.collection_result_sha256 != self.collection_sha256
            or preparation.original_artifact != _original(request)
            or request.checkpoint.raw_write_receipt is None
            or preparation.archived_artifact
            != request.checkpoint.raw_write_receipt.artifact_receipt
        ):
            raise ValueError("durable materialization preparation binding mismatch")
        if receipt is not None:
            fields = (
                "request",
                "archive_checkpoint_sha256",
                "collection_result_sha256",
                "original_artifact",
                "archived_artifact",
                "directory_identity",
                "authorization_receipt",
            )
            if (
                preparation is None
                or self.active
                or self.publication_pending
                or digest(receipt.model_dump(mode="json", include=set(fields)))
                != digest(preparation.model_dump(mode="json", include=set(fields)))
                or receipt.file_identity[:5] != preparation.staged_file_identity[:5]
                or receipt.file_identity[6] != 1
            ):
                raise ValueError("durable materialization receipt binding mismatch")
        elif preparation is not None:
            if not self.active or not self.publication_pending:
                raise ValueError("durable prepared publication requires active pending ownership")
        elif self.publication_pending:
            raise ValueError("durable pending publication requires original preparation")
        return self


@dataclass(frozen=True)
class DurableArtifactMaterializationOutcome:
    record: DurableStateRecord
    receipt: ArtifactMaterializationReceipt


class DurableArtifactMaterializationError(RuntimeError):
    """Trusted latest state is separate from any unverified exception text."""

    def __init__(
        self, *, latest_record: DurableStateRecord | None, original_error: Exception
    ) -> None:
        super().__init__(
            "durable artifact materialization refused or stopped; inspect latest state"
        )
        self.latest_record: DurableStateRecord | None = latest_record
        self.original_error: Exception = original_error
        self.record = latest_record
        self.error = original_error


def materialization_id_for(request: ArtifactMaterializationRequest) -> str:
    """Lock the physical final name independently of mutable authority and source."""
    request = _request(request)
    return "artifact-materialization." + digest(
        {
            "directory": str(Path(request.destination_directory).resolve()),
            "filename": request.checkpoint.request.filename,
        }
    )


class DurableArtifactMaterializer:
    def __init__(self, *, store: DurableStateStorePort, state_namespace: str = "vasp_submission") -> None:
        if not isinstance(store, DurableStateStorePort):
            raise ValueError("durable materialization requires a DurableStateStorePort")
        DurableStateKey(scope=state_namespace, entity_id="namespace-check")
        self.store = store
        self.scope = "ops.artifact_materializations." + state_namespace

    materialization_id_for = staticmethod(materialization_id_for)

    def _key(self, materialization_id: str) -> DurableStateKey:
        if (
            not isinstance(materialization_id, str)
            or re.fullmatch(r"artifact-materialization\.[0-9a-f]{64}", materialization_id) is None
        ):
            raise ValueError("durable materialization ID is invalid")
        return DurableStateKey(scope=self.scope, entity_id=materialization_id)

    def read(self, materialization_id: str) -> DurableStateRecord | None:
        key = self._key(materialization_id)
        record = self.store.read(key)
        if record is None:
            return None
        if not isinstance(record, DurableStateRecord):
            raise ValueError("durable materialization store returned an invalid record")
        record = DurableStateRecord.model_validate(record.model_dump(mode="python"), strict=True)
        record = DurableStateRecord.model_validate_json(record.model_dump_json(), strict=True)
        if record.key != key or record.schema_ref != DURABLE_ARTIFACT_MATERIALIZATION_VERSION:
            raise ValueError("durable materialization record key or schema mismatch")
        state = _MaterializationState.model_validate_json(json.dumps(record.payload), strict=True)
        if digest(state.model_dump(mode="json")) != record.payload_sha256:
            raise ValueError("durable materialization record model identity mismatch")
        if materialization_id_for(state.request) != materialization_id:
            raise ValueError("durable materialization destination identity mismatch")
        return record

    def _commit(
        self,
        materialization_id: str,
        state: _MaterializationState,
        previous: DurableStateRecord | None,
    ) -> DurableStateRecord:
        revision = previous.revision if previous is not None else 0
        state = _MaterializationState.model_validate_json(state.model_dump_json(), strict=True)
        payload = state.model_dump(mode="json")
        receipt = self.store.compare_and_set(
            DurableStateWriteRequest(
                key=self._key(materialization_id),
                schema_ref=DURABLE_ARTIFACT_MATERIALIZATION_VERSION,
                expected_revision=revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        if not isinstance(receipt, DurableStateWriteReceipt):
            raise ValueError("durable materialization compare-and-set returned an invalid receipt")
        receipt = DurableStateWriteReceipt.model_validate_json(
            receipt.model_dump_json(), strict=True
        )
        status = DurableStateWriteStatus.UPDATED if previous else DurableStateWriteStatus.CREATED
        if (
            receipt.status != status
            or receipt.current_revision != revision + 1
            or receipt.record is None
            or receipt.record.key != self._key(materialization_id)
            or receipt.record.schema_ref != DURABLE_ARTIFACT_MATERIALIZATION_VERSION
            or receipt.record.payload != payload
        ):
            raise ValueError("durable materialization ownership or revision was not acquired")
        latest = self.read(materialization_id)
        if latest is None or latest != receipt.record:
            raise ValueError("durable materialization checkpoint readback mismatch")
        return latest

    def confirm_publication(
        self,
        materialization_id: str,
        *,
        expected_record_sha256: str,
        source_sha256: str,
        expected_collection_sha256: str,
        max_bytes: int,
        max_record_bytes: int,
        expected_reconciliation_sha256: str,
        runner: SshSlurmRunner,
        artifact_store: ArtifactStore,
        guard: Callable[[], None],
    ) -> DurableArtifactMaterializationOutcome:
        """Confirm only an already published original file at an exact latest revision.

        The caller independently authorizes this state write and pins its first
        read-only reconciliation. This operation never publishes, cleans staging,
        takes over an owner or retries an uncertain state update. Record budgets
        count canonical payload JSON bytes, excluding physical database overhead.
        Completed exact-latest replay verifies history without calling the guard.
        """
        latest = None
        try:
            for value in (
                expected_record_sha256,
                source_sha256,
                expected_collection_sha256,
                expected_reconciliation_sha256,
            ):
                if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                    raise ValueError("publication confirmation requires exact SHA-256 pins")
            if any(type(value) is not int or value < 0 for value in (max_bytes, max_record_bytes)):
                raise ValueError("publication confirmation requires nonnegative integer budgets")
            if not callable(guard):
                raise ValueError("publication confirmation requires a current-operation guard")
            latest = self.read(materialization_id)
            if latest is None or digest(latest.model_dump(mode="json")) != expected_record_sha256:
                raise ValueError("publication confirmation latest record pin mismatch")
            state = _MaterializationState.model_validate_json(
                json.dumps(latest.payload), strict=True
            )
            if (
                state.source_sha256 != source_sha256
                or state.collection_sha256 != expected_collection_sha256
            ):
                raise ValueError("publication confirmation original source pins changed")
            if _original(state.request).byte_size > max_bytes:
                raise ValueError("publication confirmation exceeds caller byte budget")
            if state.preparation is None or (
                state.receipt is None and (not state.active or not state.publication_pending)
            ):
                raise ValueError(
                    "publication confirmation requires an original prepared publication"
                )
            observed = reconcile_materialized_artifact(
                state.preparation,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=state.request.collection_request,
            )
            if digest(observed.model_dump(mode="json")) != expected_reconciliation_sha256:
                raise ValueError("publication confirmation changed from its first observation")
            candidate = _MaterializationState.model_validate_json(
                state.model_copy(
                    update={
                        "receipt": observed.receipt,
                        "active": False,
                        "publication_pending": False,
                    }
                ).model_dump_json(),
                strict=True,
            )
            record_bytes = len(
                json.dumps(
                    candidate.model_dump(mode="json"),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                    allow_nan=False,
                ).encode("ascii")
            )
            if record_bytes > max_record_bytes:
                raise ValueError("publication confirmation exceeds caller record budget")

            def verify(expected: DurableStateRecord, *, current_authority: bool) -> None:
                if self.read(materialization_id) != expected:
                    raise ValueError("publication confirmation latest record changed")
                if current_authority and _returns_value(guard) is not None:
                    raise ValueError("publication confirmation guard must return None")
                read_materialization_reconciliation(
                    observed,
                    runner=runner,
                    artifact_store=artifact_store,
                    collection_request=state.request.collection_request,
                )
                if self.read(materialization_id) != expected:
                    raise ValueError("publication confirmation history changed during verification")

            if state.receipt is not None:
                if state.receipt != observed.receipt:
                    raise ValueError("publication confirmation completed receipt changed")
                verify(latest, current_authority=False)
                return DurableArtifactMaterializationOutcome(latest, state.receipt)
            verify(latest, current_authority=True)
            latest = self._commit(materialization_id, candidate, latest)
            verify(latest, current_authority=True)
            return DurableArtifactMaterializationOutcome(latest, observed.receipt)
        except Exception as error:
            try:
                latest = self.read(materialization_id)
            except Exception:
                latest = None
            raise DurableArtifactMaterializationError(
                latest_record=latest, original_error=error
            ) from error

    def execute(
        self,
        request: ArtifactMaterializationRequest,
        *,
        runner: SshSlurmRunner,
        artifact_store: ArtifactStore,
        source_sha256: str,
        expected_collection_sha256: str,
        guard: Callable[[], None],
    ) -> DurableArtifactMaterializationOutcome:
        materialization_id: str | None = None
        owner_id: str | None = None
        latest: DurableStateRecord | None = None
        commit_uncertain = False
        try:
            request = _request(request)
            materialization_id = materialization_id_for(request)
            latest = self.read(materialization_id)
            state = _MaterializationState(
                request=request,
                source_sha256=source_sha256,
                collection_sha256=expected_collection_sha256,
                owner_id=uuid4().hex,
                active=True,
                publication_pending=False,
            )
            if _original(request).byte_size > request.max_bytes:
                raise ValueError("durable materialization exceeds caller byte budget")
            if latest is not None:
                previous = _MaterializationState.model_validate_json(
                    json.dumps(latest.payload), strict=True
                )
                if (
                    _binding(previous.request) != _binding(request)
                    or previous.source_sha256 != source_sha256
                    or previous.collection_sha256 != expected_collection_sha256
                ):
                    raise ValueError("durable materialization request or source pins changed")
                if previous.active or previous.publication_pending:
                    raise ValueError("durable materialization has an active or unknown publication")
                if previous.receipt is not None:
                    receipt = read_materialized_artifact(
                        previous.receipt,
                        runner=runner,
                        artifact_store=artifact_store,
                        collection_request=request.collection_request,
                    )
                    if self.read(materialization_id) != latest:
                        raise ValueError(
                            "durable materialization latest history changed during recovery"
                        )
                    return DurableArtifactMaterializationOutcome(latest, receipt)
            if not callable(guard):
                raise ValueError("durable materialization requires a current-operation guard")
            collection = runner.read_artifact_collection(request.collection_request)
            if (
                collection is None
                or digest(collection.model_dump(mode="json")) != expected_collection_sha256
            ):
                raise ValueError("durable materialization original collection pin mismatch")
            if _returns_value(guard) is not None:
                raise ValueError("durable materialization guard must return None")
            try:
                latest = self._commit(materialization_id, state, latest)
            except Exception:
                commit_uncertain = True
                raise
            owner_id = state.owner_id
            owned_id = materialization_id

            def assert_owned_latest() -> None:
                nonlocal commit_uncertain
                current = self.read(owned_id)
                if (
                    current is None
                    or current != latest
                    or current.payload["owner_id"] != owner_id
                    or not current.payload["active"]
                ):
                    commit_uncertain = True
                    raise ValueError("durable materialization progress lost its owner")

            def revalidate() -> None:
                assert_owned_latest()
                if _returns_value(guard) is not None:
                    raise ValueError("durable materialization guard must return None")
                assert_owned_latest()

            def prepared(value: ArtifactMaterializationPreparation) -> None:
                nonlocal latest, state, commit_uncertain
                revalidate()
                candidate = state.model_copy(
                    update={"preparation": value, "publication_pending": True}
                )
                try:
                    latest = self._commit(owned_id, candidate, latest)
                except Exception:
                    commit_uncertain = True
                    raise
                state = candidate
                revalidate()

            revalidate()
            receipt = materialize_archived_artifact(
                request,
                runner=runner,
                artifact_store=artifact_store,
                revalidate=revalidate,
                on_prepared=prepared,
            )
            receipt = read_materialized_artifact(
                receipt,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=request.collection_request,
            )
            revalidate()
            try:
                latest = self._commit(
                    materialization_id,
                    state.model_copy(
                        update={"receipt": receipt, "active": False, "publication_pending": False}
                    ),
                    latest,
                )
            except Exception:
                commit_uncertain = True
                raise
            return DurableArtifactMaterializationOutcome(latest, receipt)
        except Exception as error:
            owned_latest = latest
            try:
                latest = self.read(materialization_id) if materialization_id is not None else None
                if (
                    owner_id is not None
                    and materialization_id is not None
                    and not commit_uncertain
                    and latest is not None
                    and latest == owned_latest
                ):
                    current = _MaterializationState.model_validate_json(
                        json.dumps(latest.payload), strict=True
                    )
                    if (
                        current.active
                        and current.owner_id == owner_id
                        and current.preparation is None
                        and not current.publication_pending
                        and current.receipt is None
                    ):
                        # The acquired claim authorizes only its own known-error
                        # cleanup, never recovery or retry of a prepared publication.
                        latest = self._commit(
                            materialization_id, current.model_copy(update={"active": False}), latest
                        )
            except Exception:
                try:
                    latest = (
                        self.read(materialization_id) if materialization_id is not None else None
                    )
                except Exception:
                    latest = None
            raise DurableArtifactMaterializationError(
                latest_record=latest, original_error=error
            ) from error
