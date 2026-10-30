"""Compile revalidated candidate inputs into core queue specs, without enqueueing.

The application validates engine receipts and original ranking sources. Campaign
owns the state assignment, lineage and aggregate budget, and never imports an
engine, renders an input or grants authorization.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from decimal import Decimal, localcontext
from typing import Any, Literal

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from pydantic import BaseModel, ConfigDict, Field, field_validator

from chem_compute_campaign.campaign_queue_orchestrator import (
    _validate_ml_prediction_provenance,
)
from chem_compute_campaign.ml_feedback import _match_candidate_label_identity
from chem_compute_core import QueueTaskRecord, QueueTaskSpec, QueueTaskState


class MlStateResources(BaseModel):
    """Explicit task caps; in a plan budget these are sums across all states.

    Summed CPU/node/GPU counts conservatively cover concurrent tasks. Summed
    walltime covers sequential tasks. This declaration is not a scheduler limit
    or an authorization; execution must independently enforce its own scope.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    max_cpus: int = Field(ge=1)
    max_nodes: int = Field(ge=1)
    max_gpus: int = Field(ge=0)
    max_walltime_minutes: int = Field(ge=1)
    max_storage_gb: float = Field(ge=0, allow_inf_nan=False)


class MlCandidateStateAssignment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    structure_identity_ref: str = Field(min_length=1)
    resource_hints: MlStateResources

    @field_validator("structure_identity_ref")
    @classmethod
    def trimmed_ref(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError("state structure identity must be nonempty and trimmed")
        return value


class MlCandidateStatePlan(BaseModel):
    """A reproducible plan of existing queue contracts, not an executable grant."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_campaign.ml_candidate_state_plan.v1"] = (
        "chem_compute_campaign.ml_candidate_state_plan.v1"
    )
    plan_id: str
    parent_task_id: str
    parent_task_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    preparation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_ref: str
    reaction_edge_ref: str
    resource_budget: MlStateResources
    resource_totals: MlStateResources
    task_specs: tuple[QueueTaskSpec, ...] = Field(min_length=1, max_length=256)
    queue_mutation_performed: Literal[False] = False
    runner_dispatch_permitted: Literal[False] = False
    scientific_qualification_performed: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation"] = "engineering_validation"


def compile_ml_candidate_state_plan(
    *,
    parent_task: QueueTaskRecord,
    preparation: Mapping[str, Any],
    state_assignments: Mapping[str, Mapping[str, Any] | MlCandidateStateAssignment],
    resource_budget: Mapping[str, Any] | MlStateResources,
    preparation_validator: Callable[[dict[str, Any]], Mapping[str, Any]] | None = None,
) -> MlCandidateStatePlan:
    """Compile one state for each explicitly prepared structure.

    ``preparation_validator`` is a trusted application callback, never a JSON
    flag. It must rederive the preparation from original engine/ranking/queue
    sources and return the exact supplied content. Restoring a saved plan must
    call this compiler again and compare the whole result, not only parse a DTO.
    Parent authority refs are retained as provenance only; a later enqueue or
    dispatch operation must resolve appropriate operation-level authorization.
    """
    if not callable(preparation_validator):
        raise ValueError("state planning requires an explicit preparation_validator")
    data = json.loads(json.dumps(dict(preparation), allow_nan=False))
    digest = sha(data)
    checked = preparation_validator(json.loads(json.dumps(data)))
    if not isinstance(checked, Mapping) or sha(dict(checked)) != digest:
        raise ValueError("preparation validator returned content drift")
    # Reconstruct copied Pydantic instances at this public boundary.
    parent = QueueTaskRecord.model_validate(parent_task.model_dump(mode="python"))
    if (
        parent.spec.engine_family != "vasp"
        or parent.state
        not in {
            QueueTaskState.PENDING,
            QueueTaskState.READY,
            QueueTaskState.BLOCKED,
        }
        or parent.produced_evidence_refs
        or any(
            getattr(parent, field) is not None
            for field in (
                "run_id",
                "runner_state",
                "dispatched_at",
                "started_at",
                "completed_at",
                "dispatch_claim_id",
                "dispatch_claimed_at",
            )
        )
    ):
        raise ValueError("state planning requires an undispatched VASP candidate")
    spec, payload = parent.spec, parent.spec.task_payload
    if (
        data.get("schema_version") != "chem.compute.ml.vasp-candidate-preparation.v1"
        or data.get("execution_mode") not in {"assist", "reproducible"}
        or data.get("task_id") != spec.task_id
        or data.get("task_sha256") != sha(parent.model_dump(mode="json"))
        or data.get("candidate_ref") != payload.get("candidate_ref")
        or data.get("proposal_id") != payload.get("proposal_id")
        or data.get("runner_dispatch_permitted") is not False
        or data.get("filesystem_materialized") is not False
        or data.get("qualification_ceiling") != "engineering_validation"
    ):
        raise ValueError("preparation does not match current candidate task")
    inputs, lineage = data.get("structure_inputs"), payload.get("prediction_provenance")
    if (
        not isinstance(inputs, dict)
        or not 1 <= len(inputs) <= 256
        or (
            not isinstance(lineage, dict)
            or data.get("prediction_provenance") != lineage
            or payload.get("prediction_provenance_sha256") != sha(lineage)
        )
    ):
        raise ValueError("state preparation inputs or candidate provenance mismatch")
    # New imported candidate bindings carry model and feature content digests.
    # Revalidate that nested binding before compiling child state tasks; merely
    # recomputing the outer preparation hash must not make a substituted model
    # or feature recipe self-consistent. Historical provenance without the
    # explicit marker remains on the compatibility path.
    if lineage.get("candidate_prediction_binding_required") is True:
        _validate_ml_prediction_provenance(lineage)
    match = _match_candidate_label_identity(
        payload,
        lineage,
        {
            "reaction_edge_ref": data.get("reaction_edge_ref"),
            "structure_identity_refs": list(inputs),
        },
    )
    if match is None or data.get("label_identity_spec") != match["spec"]:
        raise ValueError("state planning requires explicit candidate label identity roles")
    assignments: dict[str, MlCandidateStateAssignment] = {}
    if not isinstance(state_assignments, Mapping) or not 1 <= len(state_assignments) <= 256:
        raise ValueError("state assignments must be a bounded nonempty mapping")
    for state, raw in state_assignments.items():
        if not isinstance(state, str) or not state.strip() or state != state.strip():
            raise ValueError("state references must be nonempty and trimmed")
        assignments[state] = MlCandidateStateAssignment.model_validate(
            raw.model_dump(mode="python") if isinstance(raw, BaseModel) else dict(raw)
        )
    structures = [item.structure_identity_ref for item in assignments.values()]
    if len(set(structures)) != len(structures) or set(structures) != set(inputs):
        raise ValueError("states must cover exactly each prepared structure once")
    budget = MlStateResources.model_validate(
        resource_budget.model_dump(mode="python")
        if isinstance(resource_budget, BaseModel)
        else dict(resource_budget)
    )
    # Compare declared decimal storage caps before converting back to the public
    # float field: neither 0.1 + 0.2 rounding nor lost small addends may change
    # whether a budget passes. 700 digits cover the complete finite float range
    # (including subnormals) and the bounded 256-state sum.
    with localcontext() as context:
        context.prec = 700
        storage_total = sum(
            (Decimal(str(a.resource_hints.max_storage_gb)) for a in assignments.values()),
            start=Decimal(0),
        )
        if storage_total > Decimal(str(budget.max_storage_gb)):
            raise ValueError("aggregate state resources exceed explicit plan budget")
    totals = MlStateResources.model_validate(
        {
            name: float(storage_total)
            if name == "max_storage_gb"
            else sum(
                getattr(assignments[state].resource_hints, name) for state in sorted(assignments)
            )
            for name in MlStateResources.model_fields
        }
    )
    if any(getattr(totals, name) > getattr(budget, name) for name in MlStateResources.model_fields):
        raise ValueError("aggregate state resources exceed explicit plan budget")
    identity = {
        "parent_task_sha256": data["task_sha256"],
        "preparation_sha256": digest,
        "state_assignments": {k: v.model_dump(mode="json") for k, v in sorted(assignments.items())},
        "resource_budget": budget.model_dump(mode="json"),
    }
    plan_id = "ml-state-plan." + sha(identity)
    tasks = []
    for state, assignment in sorted(assignments.items()):
        prepared = inputs[assignment.structure_identity_ref]
        if (
            not isinstance(prepared, dict)
            or set(prepared) != {"render_receipt", "receipt_sha256"}
            or (
                not isinstance(prepared["render_receipt"], dict)
                or prepared["receipt_sha256"] != sha(prepared["render_receipt"])
            )
        ):
            raise ValueError("prepared state receipt identity mismatch")
        state_digest = sha({"state_ref": state})
        node_id = spec.node_id + ".state." + state_digest
        task_id = spec.task_id + ".state." + state_digest
        if task_id in spec.depends_on_task_ids or spec.task_id in spec.depends_on_task_ids:
            raise ValueError("state prerequisites cannot depend on candidate or generated state")
        tasks.append(
            QueueTaskSpec(
                task_id=task_id,
                campaign_id=spec.campaign_id,
                graph_id=spec.graph_id,
                node_id=node_id,
                engine_family=spec.engine_family,
                runner_profile_ref=spec.runner_profile_ref,
                priority=spec.priority,
                task_payload={
                    **json.loads(json.dumps(payload, allow_nan=False)),
                    "task_kind": "prepared_candidate_state",
                    "parent_task_id": spec.task_id,
                    "candidate_state_plan_id": plan_id,
                    "state_ref": state,
                    "structure_identity_ref": assignment.structure_identity_ref,
                    "preparation_sha256": digest,
                    "prepared_input": prepared,
                },
                authorization_ref=spec.authorization_ref,
                decision_package_ref=spec.decision_package_ref,
                evidence_refs=tuple(
                    dict.fromkeys(
                        (
                            *spec.evidence_refs,
                            spec.task_id,
                            plan_id,
                            "vasp.daily-input-receipt." + prepared["receipt_sha256"],
                        )
                    )
                ),
                depends_on_task_ids=spec.depends_on_task_ids,
                resource_hints=assignment.resource_hints.model_dump(mode="json"),
                # Preserve the source time rather than introducing compilation-time
                # entropy. Actual enqueue time remains the queue operation's concern.
                enqueued_at=spec.enqueued_at,
            )
        )
    return MlCandidateStatePlan(
        plan_id=plan_id,
        parent_task_id=spec.task_id,
        parent_task_sha256=data["task_sha256"],
        preparation_sha256=digest,
        candidate_ref=data["candidate_ref"],
        reaction_edge_ref=data["reaction_edge_ref"],
        resource_budget=budget,
        resource_totals=totals,
        task_specs=tuple(tasks),
    )
