"""Explicit application binding of queued sources to current operation authority.

This is resolver output, never an authority issuer or a value loaded from task
JSON. The original enqueue reference stays provenance. Consumers must still
evaluate the current ticket for their own operation and configured environment.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.queue_consumer import QueueTaskSpec

if TYPE_CHECKING:
    from chem_compute_core.runner_dispatcher import RunnerDispatchRequest


class QueueTaskAuthorizationBinding(BaseModel):
    """Pin complete original tasks to a separately resolved, current ticket.

    A copied or persisted binding is historical context, not current authority.
    Queues and dispatchers accept it only from their configured trusted resolver.
    No implicit permission transfer from an enqueue ticket is supported.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["chem_compute_core.queue_task_authorization_binding.v1"] = (
        "chem_compute_core.queue_task_authorization_binding.v1"
    )
    task_specs: tuple[QueueTaskSpec, ...] = Field(min_length=1, max_length=10000)
    ticket: AuthorizationTicketModel

    @model_validator(mode="after")
    def validate_tasks(self) -> QueueTaskAuthorizationBinding:
        ids = [s.task_id for s in self.task_specs]
        if len(ids) != len(set(ids)) or any(
            s.authorization_ref is None or s.authorization_ref.ref_type != "authorization" for s in self.task_specs
        ):
            raise ValueError("bound queue tasks must be unique and retain authorization sources")
        return self

    def verify_source(self, source: QueueTaskSpec | RunnerDispatchRequest) -> None:
        # Reconstruct nested objects too: frozen models can contain mutable data
        # and model_copy(update=...) does not perform validation.
        checked = type(self).model_validate_json(self.model_dump_json())
        original = next((s for s in checked.task_specs if s.task_id == source.task_id), None)
        if original is None:
            raise ValueError("current authority has no binding for this queue task")
        if isinstance(source, QueueTaskSpec):
            if durable_state_payload_sha256(source.model_dump(mode="json")) != (
                durable_state_payload_sha256(original.model_dump(mode="json"))
            ):
                raise ValueError("current authority bound queue source mismatch")
            return
        from chem_compute_core.runner_dispatcher import _checked_recovery_dispatch_request

        request = _checked_recovery_dispatch_request(source)
        projected = {
            "task_id",
            "campaign_id",
            "engine_family",
            "runner_profile_ref",
            "task_payload",
            "authorization_ref",
            "decision_package_ref",
            "evidence_refs",
            "resource_hints",
        }
        if request.queue_task_spec_sha256 != durable_state_payload_sha256(
            original.model_dump(mode="json")
        ) or durable_state_payload_sha256(
            request.model_dump(mode="json", include=projected)
        ) != durable_state_payload_sha256(original.model_dump(mode="json", include=projected)):
            raise ValueError("current authority bound dispatch source mismatch")
