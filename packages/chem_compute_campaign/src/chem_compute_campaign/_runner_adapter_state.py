"""Campaign adapter context through the existing core durable-state port."""

from __future__ import annotations

from datetime import UTC, datetime

from chem_compute_core.authorization import build_compute_authorization_from_ticket
from chem_compute_core.contracts import CollectionPackage, RunnerSubmitRequest, RunnerSubmitResult
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
from chem_compute_core.runner_dispatcher import (
    RunnerDispatchRequest,
    _checked_recovery_dispatch_request,
    runner_dispatch_request_sha256,
    validate_runner_submit_result,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

RUNNER_ADAPTER_STATE_VERSION = "chem_compute_campaign.runner_adapter_state.v1"


def _context_identity(model: BaseModel | None, *, exclude: set[str] | None = None) -> str | None:
    """Reuse core's persisted JSON identity without conflating nested types."""
    return (
        durable_state_payload_sha256(model.model_dump(mode="json", exclude=exclude))
        if model is not None
        else None
    )


class AdapterRunEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request: RunnerSubmitRequest
    collection_package: CollectionPackage
    result: RunnerSubmitResult | None = None
    dispatch_request: RunnerDispatchRequest | None = None
    materialized_dispatch_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    authorization_binding: QueueTaskAuthorizationBinding | None = None

    @model_validator(mode="after")
    def validate_context(self) -> AdapterRunEntry:
        request = self.request
        auth = request.authorization
        if (
            request.request_id != f"submit_req.{request.input_bundle.task_id}"
            or auth.authorization_id != auth.authorization_ticket_ref
            or auth.authorization_id != request.execution_package.authorization_ticket_ref.ref_id
        ):
            raise ValueError("runner adapter stored request binding mismatch")
        if self.result is not None:
            validate_runner_submit_result(self.result, request=request)
        if self.dispatch_request is not None:
            dispatch = _checked_recovery_dispatch_request(self.dispatch_request)
            if dispatch.authorization_ref is None:
                raise ValueError("runner adapter dispatch authorization reference missing")
            expected_authority_id = dispatch.authorization_ref.ref_id
            if self.authorization_binding is not None:
                if self.materialized_dispatch_sha256 is None:
                    raise ValueError("bound authority requires explicit materialization")
                self.authorization_binding.verify_source(dispatch)
                projected = build_compute_authorization_from_ticket(
                    self.authorization_binding.ticket, operator=auth.operator, purpose=auth.purpose
                )
                if _context_identity(projected) != _context_identity(auth):
                    raise ValueError("runner adapter bound compute authorization mismatch")
                expected_authority_id = self.authorization_binding.ticket.authorization_ticket_id
            if (
                dispatch.task_id != request.input_bundle.task_id
                or dispatch.runner_profile_ref != request.runner_profile_id
                or expected_authority_id != auth.authorization_id
            ):
                raise ValueError("runner adapter dispatch context binding mismatch")
        elif self.authorization_binding is not None:
            raise ValueError("bound authority requires original dispatch source")
        if self.materialized_dispatch_sha256 is not None and (
            self.dispatch_request is None
            or self.materialized_dispatch_sha256
            != runner_dispatch_request_sha256(self.dispatch_request)
            or self.collection_package.execution_attempt_ref.ref_id != request.input_bundle.task_id
        ):
            raise ValueError("runner adapter materialization source or collection binding mismatch")
        return self


class AdapterSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    engine_family: str
    supported_profiles: tuple[str, ...]
    max_concurrent: int = Field(ge=1)
    entries: dict[str, AdapterRunEntry] = Field(default_factory=dict, max_length=10_000)

    @model_validator(mode="after")
    def validate_entries(self) -> AdapterSnapshot:
        runs = set()
        for task_id, entry in self.entries.items():
            if (
                task_id != entry.request.input_bundle.task_id
                or entry.request.runner_profile_id not in self.supported_profiles
                or (
                    entry.dispatch_request is not None
                    and entry.dispatch_request.engine_family != self.engine_family
                )
            ):
                raise ValueError("runner adapter task or profile mismatch")
            if entry.result is not None:
                handle = entry.result.run_handle
                if handle is None:
                    # Unreachable: AdapterRunEntry already validated the submit result.
                    raise ValueError("runner adapter result missing run handle")
                run_id = handle.run_id
                if run_id in runs:
                    raise ValueError("runner adapter duplicate run identity")
                runs.add(run_id)
        return self


class RunnerAdapterJournal:
    """One CAS aggregate; no database, scheduler, queue or authority is added."""

    def __init__(
        self,
        *,
        state_store: DurableStateStorePort,
        state_namespace: str,
        engine_family: str,
        supported_profiles: tuple[str, ...],
        max_concurrent: int,
    ) -> None:
        if not isinstance(state_store, DurableStateStorePort):
            raise ValueError("runner adapter requires a DurableStateStorePort")
        self.store = state_store
        self.key = DurableStateKey(scope="campaign.runner_adapter", entity_id=state_namespace)
        self.empty = AdapterSnapshot(
            engine_family=engine_family,
            supported_profiles=supported_profiles,
            max_concurrent=max_concurrent,
        )
        self._known = self.empty

    def read(self) -> tuple[int, AdapterSnapshot]:
        raw = self.store.read(self.key)
        revision, snapshot = 0, self.empty.model_copy(deep=True)
        if raw is not None:
            record = DurableStateRecord.model_validate_json(raw.model_dump_json())
            if record.key != self.key or record.schema_ref != RUNNER_ADAPTER_STATE_VERSION:
                raise ValueError("runner adapter state identity or schema mismatch")
            revision = record.revision
            snapshot = AdapterSnapshot.model_validate(record.payload)
        if _context_identity(snapshot, exclude={"entries"}) != _context_identity(
            self.empty, exclude={"entries"}
        ):
            raise ValueError("runner adapter configuration mismatch")
        _preserve_context(self._known, snapshot)
        self._known = snapshot.model_copy(deep=True)
        return revision, snapshot

    def write(
        self, revision: int, snapshot: AdapterSnapshot, *, task_id: str, exclusive: bool
    ) -> bool:
        snapshot = AdapterSnapshot.model_validate_json(snapshot.model_dump_json())
        payload = snapshot.model_dump(mode="json")
        raw = self.store.compare_and_set(
            DurableStateWriteRequest(
                key=self.key,
                schema_ref=RUNNER_ADAPTER_STATE_VERSION,
                expected_revision=revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        receipt = DurableStateWriteReceipt.model_validate_json(raw.model_dump_json())
        if receipt.status == DurableStateWriteStatus.CONFLICT:
            return False
        if exclusive and receipt.status == DurableStateWriteStatus.IDEMPOTENT_REPLAY:
            return False
        expected_status = (
            DurableStateWriteStatus.CREATED if revision == 0 else DurableStateWriteStatus.UPDATED
        )
        if receipt.status != DurableStateWriteStatus.IDEMPOTENT_REPLAY and (
            receipt.status != expected_status or receipt.current_revision != revision + 1
        ):
            raise RuntimeError("runner adapter state write status mismatch; do not resubmit")
        if (
            receipt.record is None
            or receipt.record.key != self.key
            or receipt.record.schema_ref != RUNNER_ADAPTER_STATE_VERSION
            or receipt.record.payload_sha256 != durable_state_payload_sha256(payload)
        ):
            raise RuntimeError("runner adapter state receipt mismatch; do not resubmit")
        current_revision, current = self.read()
        if current_revision < receipt.current_revision or _context_identity(
            current.entries.get(task_id)
        ) != _context_identity(snapshot.entries[task_id]):
            raise RuntimeError("runner adapter state readback mismatch; do not resubmit")
        # Other callers may append intents or accept their own pending entries
        # between this CAS and readback. Their progress must preserve our prefix.
        _preserve_context(snapshot, current)
        return True


def _preserve_context(before: AdapterSnapshot, after: AdapterSnapshot) -> None:
    for key, original in before.entries.items():
        restored = after.entries.get(key)
        if (
            restored is None
            or _context_identity(restored, exclude={"result"})
            != _context_identity(original, exclude={"result"})
            or (
                original.result is not None
                and _context_identity(restored.result) != _context_identity(original.result)
            )
        ):
            raise ValueError("runner adapter state prefix mismatch; do not resubmit")
