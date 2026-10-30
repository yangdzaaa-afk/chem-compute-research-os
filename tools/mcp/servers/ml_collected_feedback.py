"""Read-only application composition of VASP readback, ML rows and queue feedback."""

from __future__ import annotations

import json
from typing import Annotated

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionRequest,
    VaspCollectedEnergyReceipt,
    derive_collected_electrochemical_reaction_label,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from chem_compute_campaign import plan_ml_campaign_next_round
from chem_compute_ml import (
    MlDatasetUpdateReceipt,
    validate_ml_dataset_update_labels,
    validate_ml_dataset_update_receipt,
)
from servers.authorization import AuthorizationTicketRootPolicyError, resolve_project_root
from servers.ml_data import _dataset_schema
from servers.ml_feedback import _check_feedback_paths, _ObservedTasks
from servers.vasp_electrochemistry_tools import (
    _check_source_paths,
    _collected_read_scope,
    _collected_scope_result,
    _collected_scope_schema,
)


class _CollectedReaction(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    request: ElectrochemicalReactionRequest
    energy_receipts: tuple[VaspCollectedEnergyReceipt, ...] = Field(min_length=2, max_length=256)


class _FeedbackRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    project_root: str = Field(min_length=1)
    collected_read_root: str | None = Field(default=None, min_length=1)
    queue_database_path: str = Field(min_length=1)
    round_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)
    dataset_update: MlDatasetUpdateReceipt
    label_task_bindings: dict[str, Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]] = Field(
        min_length=1, max_length=1000
    )
    collected_reactions: tuple[_CollectedReaction, ...] = Field(min_length=1, max_length=1000)


def _schema() -> JsonDict:
    wrapped = _dataset_schema("request", _FeedbackRequest)
    schema = wrapped["properties"]["request"]
    schema["$defs"] = wrapped["$defs"]
    return _collected_scope_schema(schema)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_plan_collected_next_round",
            description=(
                "Reparse project-local collected VASP energy receipts, rederive every added "
                "reaction label and match its content to the updated CSV. In one existing local "
                "queue observation, bind each state to its completed VASP task/run and four "
                "original artifact refs, or seven when prepared input_binding is selected. "
                "All bound input contents are rechecked. The candidate task must participate in those sources. "
                "Prepared state tasks additionally require their fixed input receipt and one shared candidate plan. "
                "Return a deterministic next-round preparation plan; no label writes, training, "
                "dispatch or scientific qualification. Daily modes only; all paths checked first. "
                "Collection/review issuers remain unauthenticated; WAL readers may coordinate sidecars."
                " Optional current collected_read_root admits external collected files only within "
                "the evidence root; CSV/queue stay project-local and saved receipts grant no scope."
            ),
            input_schema=_schema(),
            handler=ml_train_plan_collected_next_round,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _derive_collected_reactions(raw_reactions):
    """Reparse sources once and share the exact label rows and trusted projection."""
    rows, projections = [], []
    artifact_contexts = {}
    for raw in raw_reactions:
        checked = _CollectedReaction.model_validate_json(json.dumps(raw, allow_nan=False))
        if checked.request.decision_context is not None:
            raise ValueError("daily collected feedback cannot contain decision_context")
        label = derive_collected_electrochemical_reaction_label(
            checked.request, energy_receipts=checked.energy_receipts
        )
        for receipt in checked.energy_receipts:
            selected = set(receipt.request.required_file_artifact_ids)
            for artifact in receipt.request.artifact_bundle.artifacts:
                if artifact.artifact_id not in selected:
                    continue
                context = artifact.model_dump(mode="json")
                previous = artifact_contexts.setdefault(artifact.artifact_id, context)
                if previous != context:
                    raise ValueError(
                        "collected artifact identity has conflicting content or origin"
                    )
        row = label.as_dataset_row()
        rows.append(row)
        projections.append(
            {
                "contract_version": "chem_compute_campaign.collected_label_evidence.v1",
                "label_input_sha256": label.input_sha256,
                "label_sha256": row["label_sha256"],
                "reaction_edge_ref": label.edge_ref,
                "structure_identity_refs": row["structure_identity_refs"],
                "sources": [
                    {
                        "energy_source_ref": receipt.binding_id,
                        "state_ref": receipt.state.state_ref,
                        "structure_identity_ref": receipt.state.structure_identity_ref,
                        "task_id": receipt.request.task_id,
                        "run_id": receipt.request.run_id,
                        "artifact_refs": sorted(receipt.request.required_file_artifact_ids),
                        "receipt_sha256": receipt.receipt_sha256,
                        "input_receipt_sha256": (
                            receipt.request.input_binding.receipt_sha256
                            if receipt.request.input_binding is not None
                            else None
                        ),
                        **(
                            {
                                "publication_binding_ref": receipt.request.input_binding.publication_binding_ref
                            }
                            if receipt.request.input_binding is not None
                            and receipt.request.input_binding.publication_binding_ref is not None
                            else {}
                        ),
                    }
                    for receipt in checked.energy_receipts
                ],
                "source_payload_sha256": durable_state_payload_sha256(raw),
            }
        )
    return tuple(rows), tuple(projections)


def _validate_collected_reactions(dataset_update, raw_reactions):
    """Trusted adapter, supplied as a callable rather than a JSON success flag."""
    rows, projections = _derive_collected_reactions(raw_reactions)
    validate_ml_dataset_update_labels(dataset_update, label_rows=rows)
    return projections


def ml_train_plan_collected_next_round(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.collected-feedback-operation.v1",
            "status": "ok",
            "execution_mode": mode.value,
            "side_effects_executed": False,
            "side_effect_level": "P0",
            "training_executed": False,
            "runner_dispatch_permitted": False,
            "readback_attempted": attempted,
            "readback_performed": None if attempted else False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_collected_feedback_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("collected feedback request schema is invalid")
        project = resolve_project_root(payload["project_root"])
        collection_scope = _collected_read_scope(payload)
        database = _check_feedback_paths(project, payload)
        task_ids = set(payload["label_task_bindings"])
        for reaction in payload["collected_reactions"]:
            if reaction["request"].get("decision_context") is not None:
                raise ValueError("daily collected feedback cannot contain decision_context")
            for receipt in reaction["energy_receipts"]:
                _check_source_paths(
                    project, receipt["request"], collected_read_root=collection_scope
                )
                task_ids.add(receipt["request"]["task_id"])
        if len(task_ids) > 1000 or any(not tid.strip() or tid != tid.strip() for tid in task_ids):
            raise ValueError("collected feedback requires at most 1000 explicit task identities")
        # Only after EVERY path is admitted may domain models or readers run.
        _FeedbackRequest.model_validate_json(json.dumps(payload, allow_nan=False))
        observed = _ObservedTasks(database, tuple(sorted(task_ids)))
        attempted = True
        plan = plan_ml_campaign_next_round(
            round_id=payload["round_id"],
            campaign_id=payload["campaign_id"],
            graph_id=payload["graph_id"],
            queue_consumer=observed,
            dataset_update=payload["dataset_update"],
            label_task_bindings=payload["label_task_bindings"],
            dataset_update_validator=validate_ml_dataset_update_receipt,
            collected_reactions=tuple(payload["collected_reactions"]),
            collected_reaction_validator=_validate_collected_reactions,
        )
        serialized = plan.model_dump(mode="json")
        records = [record.model_dump(mode="json") for record in observed.records]
        return result(
            **_collected_scope_result(collection_scope),
            plan=serialized,
            plan_sha256=durable_state_payload_sha256(serialized),
            dataset_revalidated=True,
            collected_reactions_revalidated=True,
            readback_performed=True,
            queue_origin="existing_local_sqlite_observation",
            queue_observation={
                "database_path": str(database),
                "record_sha256": {
                    r["spec"]["task_id"]: durable_state_payload_sha256(r) for r in records
                },
                "snapshot_sha256": durable_state_payload_sha256(records),
            },
            limitations=[
                "readback and label/queue consistency do not authenticate collection/review issuers",
                "execution method, references/corrections and scientific qualification are unverified",
                "exact source identities; no cross-campaign references or structure-equivalence inference",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_collected_feedback_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK",
            blockers=["ml_collected_feedback_validation_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_collected_feedback_source_read_failed"],
            exception_type=type(exc).__name__,
        )
