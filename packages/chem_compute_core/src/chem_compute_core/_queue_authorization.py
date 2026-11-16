"""Shared operation checks for local queues and the in-memory dispatcher.

The application supplies a trusted resolver on every instance. A queue ticket
does not authorize an engine command; dispatchers must enforce their own gate.
This module neither issues tickets nor persists authorization receipts.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import overload

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateStatus
from chem_compute_core.queue_consumer import QueueTaskSpec
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
from chem_compute_core.runner_dispatcher import RunnerDispatchRequest

AuthorizationTicketResolver = Callable[
    [DomainRef], AuthorizationTicketModel | QueueTaskAuthorizationBinding | None
]
OperationAuthorizer = Callable[[QueueTaskSpec | RunnerDispatchRequest, str], None]

# Existing runner budget names, plus the explicit hints used by campaign callers.
# Other hints are metadata, not an inferred or authorized resource budget.
_RESOURCE_NAMES = {
    "max_walltime_minutes": "max_walltime_minutes",
    "walltime_minutes": "max_walltime_minutes",
    "max_nodes": "max_nodes",
    "nodes": "max_nodes",
    "max_cpus": "max_cpus",
    "cpus": "max_cpus",
    "cores": "max_cpus",
    "max_gpus": "max_gpus",
    "gpus": "max_gpus",
    "max_storage_gb": "max_storage_gb",
    "storage_gb": "max_storage_gb",
}


def _resource_number(value: object, name: str) -> int | float:
    # Exact int/float only (bool and numeric subclasses are rejected).
    if isinstance(value, (int, float)) and type(value) in (int, float):
        try:
            valid = value >= 0 and math.isfinite(value)
        except OverflowError:
            valid = False
        if valid:
            return value
    raise ValueError(f"invalid_resource_budget:{name}")


class LocalOperationAuthorization:
    """Private adapter policy; callback/configuration never come from task JSON.

    Recheck queue.enqueue on insertion and queue.dispatch on ready selection,
    claiming and dispatch recording, and runner.dispatch independently before
    runner submission. Resolution is fresh on each check, so a
    missing/revoked/expired ticket cannot rely on prior enqueue success. There is
    no atomic transaction spanning the resolver and queue or subsequent runner.
    The compatibility skip default is for testing, not product authorization.
    """

    def __init__(
        self,
        *,
        skip_authorization: bool,
        authorization_ticket_resolver: AuthorizationTicketResolver | None,
        target_environment: str,
        operation_authorizer: OperationAuthorizer | None = None,
    ) -> None:
        if type(skip_authorization) is not bool:
            raise ValueError("skip_authorization must be a bool")
        if not isinstance(target_environment, str) or not target_environment.strip():
            raise ValueError("target_environment must be non-empty")
        if authorization_ticket_resolver is not None and not callable(
            authorization_ticket_resolver
        ):
            raise ValueError("authorization_ticket_resolver must be callable")
        self._skip = skip_authorization
        self._resolver = authorization_ticket_resolver
        self._environment = target_environment
        if operation_authorizer is not None and not callable(operation_authorizer):
            raise ValueError("operation_authorizer must be callable")
        self._operation_authorizer = operation_authorizer

    @overload
    def authorize(self, spec: RunnerDispatchRequest, *, action: str) -> RunnerDispatchRequest: ...

    @overload
    def authorize(self, spec: QueueTaskSpec, *, action: str) -> QueueTaskSpec: ...

    def authorize(
        self, spec: QueueTaskSpec | RunnerDispatchRequest, *, action: str
    ) -> QueueTaskSpec | RunnerDispatchRequest:
        if self._operation_authorizer is not None:
            checked = type(spec).model_validate_json(spec.model_dump_json())
            self._operation_authorizer(checked, action)
            return checked
        if self._skip:
            return spec
        try:
            model = (
                RunnerDispatchRequest if isinstance(spec, RunnerDispatchRequest) else QueueTaskSpec
            )
            checked = model.model_validate(spec.model_dump(mode="python"))
            ref = checked.authorization_ref
            if ref is None or ref.ref_type != "authorization" or not ref.ref_id.strip():
                raise ValueError("authorization_reference_invalid")
            ticket = None
            bound = False
            if self._resolver is not None:
                try:
                    resolved = self._resolver(ref.model_copy(deep=True))
                    if resolved is not None:
                        if isinstance(resolved, QueueTaskAuthorizationBinding):
                            if action not in {"queue.dispatch", "runner.dispatch"}:
                                raise ValueError("bound_authority_dispatch_only")
                            resolved = QueueTaskAuthorizationBinding.model_validate_json(
                                resolved.model_dump_json()
                            )
                            resolved.verify_source(checked)
                            resolved = resolved.ticket
                            bound = True
                        if not isinstance(resolved, AuthorizationTicketModel):
                            raise ValueError("authorization_ticket_model_required")
                        # model_validate(instance) alone can trust a model_copy.
                        ticket = AuthorizationTicketModel.model_validate(
                            resolved.model_dump(mode="python")
                        )
                except Exception as exc:
                    raise ValueError("authorization_ticket_resolution_failed") from exc
            if ticket is not None and not bound and ticket.authorization_ticket_id != ref.ref_id:
                raise ValueError("authorization_ticket_identity_mismatch")
            requested: dict[str, int | float] = {}
            for name, budget_name in _RESOURCE_NAMES.items():
                if name not in checked.resource_hints:
                    continue
                value = _resource_number(checked.resource_hints[name], name)
                if budget_name in requested and requested[budget_name] != value:
                    raise ValueError(f"conflicting_resource_hints:{budget_name}")
                requested[budget_name] = value
            if ticket is not None:
                for name in set(_RESOURCE_NAMES.values()) & ticket.resource_limits.keys():
                    _resource_number(ticket.resource_limits[name], name)
                if isinstance(checked, RunnerDispatchRequest):
                    required = {"max_cpus", "max_walltime_minutes"}
                    if not required.issubset(requested):
                        raise ValueError("missing_dispatch_resource_budget")
                    if any(requested[name] <= 0 for name in required):
                        raise ValueError("invalid_dispatch_resource_budget")
            refs = [checked.campaign_id]
            if isinstance(checked, QueueTaskSpec):
                refs.append(checked.graph_id)
            refs.extend([checked.task_id, ref.ref_id])
            if isinstance(checked, RunnerDispatchRequest) and checked.decision_package_ref is not None:
                refs.append(checked.decision_package_ref.ref_id)
            evaluation = evaluate_authorization_ticket_for_side_effect(
                ticket,
                action=action,
                target_environment=self._environment,
                operator="campaign_queue_orchestrator",
                purpose=f"{action} task {checked.task_id} for campaign {checked.campaign_id}",
                authoritative_refs=refs,
                runner_profile_ref=checked.runner_profile_ref,
                requested_resources=requested,
            )
            if evaluation.gate.status != GateStatus.PASS:
                raise ValueError(", ".join(evaluation.gate.blockers))
            return checked
        except (AttributeError, TypeError, ValueError) as exc:
            prefix = (
                "Authorization denied"
                if isinstance(spec, RunnerDispatchRequest)
                else f"Authorization denied for task {spec.task_id}"
            )
            raise ValueError(f"{prefix}: {exc}") from exc

    def can_dispatch(self, spec: QueueTaskSpec) -> bool:
        try:
            self.authorize(spec, action="queue.dispatch")
        except ValueError:
            return False
        return True
