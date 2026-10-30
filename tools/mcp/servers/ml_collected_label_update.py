"""Collected evidence -> verified prospective update -> exclusive CSV -> feedback.

The existing domain planner derives the prospective CSV in memory. Trusted
callbacks bind precisely that derivation, never a caller-selected bypass flag.
After publication the original feedback path verifies the actual destination.
This is resumable, not a transaction across files, queue and scientific sources.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_campaign import plan_ml_campaign_next_round
from chem_compute_ml import DatasetSnapshot, MlDatasetUpdateRequest, prepare_ml_dataset_update
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_collected_feedback import (
    _CollectedReaction,
    _derive_collected_reactions,
    ml_train_plan_collected_next_round,
)
from servers.ml_data import _dataset_schema
from servers.ml_feedback import _check_feedback_paths, _ObservedTasks
from servers.ml_label_update import _check_paths, ml_data_materialize_label_update
from servers.vasp_electrochemistry_tools import (
    _check_source_paths,
    _collected_read_scope,
    _collected_scope_result,
    _collected_scope_schema,
)


class _Request(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    queue_database_path: str = Field(min_length=1)
    round_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)
    base_snapshot: DatasetSnapshot
    dataset_id: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    collected_reactions: tuple[_CollectedReaction, ...] = Field(min_length=1, max_length=256)
    # Exact request_id -> selected completed task, and explicit output partition.
    reaction_task_bindings: dict[str, str] = Field(min_length=1, max_length=256)
    label_splits: dict[str, Literal["train", "validation", "test"]] = Field(
        min_length=1, max_length=256
    )


def _schema(*, materialize=False):
    schema = _dataset_schema("request", _Request)
    schema["properties"]["expected_preparation"] = {"type": "object"}
    schema["properties"]["expected_preparation_sha256"] = {
        "type": "string",
        "pattern": "^[0-9a-f]{64}$",
    }
    schema["dependentRequired"] = {
        "expected_preparation": ["expected_preparation_sha256"],
        "expected_preparation_sha256": ["expected_preparation"],
    }
    if materialize:
        schema["required"].extend(["expected_preparation", "expected_preparation_sha256"])
    return _collected_scope_schema(schema)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_data_" + name + "_collected_label_update",
            description=(
                (
                    "Revalidate a complete saved preparation before exclusive dataset publication; "
                    "then reparse original sources and verify the actual CSV and next-round plan. "
                    "Retry revalidates originals and reuses identical bytes, never overwrites conflicts. "
                    "Errors after an attempted write may leave a complete CSV; preserve replay_request. "
                    if materialize
                    else "Reparse reviewed collected energy receipts, derive label rows with explicit label_splits, "
                    "prepare the existing ML dataset update in memory, and validate completed queue/run/"
                    "artifact/candidate bindings before any write. reaction_task_bindings maps each exact "
                    "reaction request_id to one participating completed task. Return a pinned full preparation "
                    "and replay_request for materialization; no destination CSV is read or created. "
                )
                + "Use an explicit project, parent snapshot, new dataset/destination, campaign/graph/round. "
                "No caller-supplied labels, update plans or skip flags. No automatic reviews, queue mutation, "
                "training or runner. Content integrity does not authenticate issuers or science. "
                "Cross-source observations are not atomic. Daily modes only."
                " Optional current collected_read_root admits external collected files only, "
                "inside the configured evidence root. Dataset and queue scope remain project-local; "
                "redeclare at materialization/replay. Saved preparations never grant read authority."
            ),
            input_schema=_schema(materialize=materialize),
            handler=ml_data_materialize_collected_label_update
            if materialize
            else ml_data_prepare_collected_label_update,
            annotations={
                "readOnlyHint": not materialize,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
        for name, materialize in [("prepare", False), ("materialize", True)]
    ]


def _derive(project, request, mode, *, collected_read_root=None):
    # Admit ALL file and queue/sidecar paths before model reconstruction or reads.
    _check_paths(project, request, materialize=False)
    database = _check_feedback_paths(
        project,
        {
            "dataset_update": {
                "base_snapshot": request["base_snapshot"],
                "updated_snapshot": request["base_snapshot"],
            },
            "queue_database_path": request["queue_database_path"],
        },
    )
    task_ids = set(request["reaction_task_bindings"].values())
    for raw in request["collected_reactions"]:
        for receipt in raw["energy_receipts"]:
            _check_source_paths(
                project, receipt["request"], collected_read_root=collected_read_root
            )
            task_ids.add(receipt["request"]["task_id"])
    if len(task_ids) > 1000 or any(not t.strip() or t != t.strip() for t in task_ids):
        raise ValueError("collected update requires at most 1000 trimmed task identities")
    checked = _Request.model_validate_json(json.dumps(request, allow_nan=False))
    request = checked.model_dump(mode="json")
    ids = [r.request.request_id for r in checked.collected_reactions]
    if (
        len(set(ids)) != len(ids)
        or set(ids) != set(checked.reaction_task_bindings)
        or set(ids) != set(checked.label_splits)
    ):
        raise ValueError(
            "task bindings and explicit splits must cover exactly distinct reaction request IDs"
        )
    raw_reactions = tuple(request["collected_reactions"])
    rows, projections = _derive_collected_reactions(raw_reactions)
    split_column = checked.base_snapshot.split_strategy.split_column
    if not split_column:
        raise ValueError("collected label updates require the parent's explicit split column")
    new_rows = tuple(
        {**row, split_column: checked.label_splits[rid]} for rid, row in zip(ids, rows, strict=True)
    )
    dataset_plan = prepare_ml_dataset_update(
        MlDatasetUpdateRequest(
            base_snapshot=checked.base_snapshot,
            new_rows=new_rows,
            dataset_id=checked.dataset_id,
            destination=checked.destination,
            source_refs=tuple(
                sorted(
                    {r.binding_id for c in checked.collected_reactions for r in c.energy_receipts}
                )
            ),
        )
    )
    receipt = dataset_plan.receipt.model_dump(mode="json")

    def prospective_validator(value):
        # This exact receipt was derived above from the actual parent and the
        # freshly reparsed labels by ML's same CSV/freeze/group implementation.
        # It is prospective: validating it must not read a non-existent CSV.
        if value != receipt:
            raise ValueError("prospective dataset receipt content drift")
        return dataset_plan.receipt

    def collected_validator(value, reactions):
        if value != receipt or reactions != raw_reactions:
            raise ValueError("prospective collected validation content drift")
        return projections

    bindings = {
        checked.reaction_task_bindings[rid]: row["input_sha256"]
        for rid, row in zip(ids, rows, strict=True)
    }
    if len(bindings) != len(ids):
        raise ValueError("each updated reaction requires a distinct selected task")
    observed = _ObservedTasks(database, tuple(sorted(task_ids)))
    next_plan = plan_ml_campaign_next_round(
        round_id=checked.round_id,
        campaign_id=checked.campaign_id,
        graph_id=checked.graph_id,
        queue_consumer=observed,
        dataset_update=receipt,
        label_task_bindings=bindings,
        dataset_update_validator=prospective_validator,
        collected_reactions=raw_reactions,
        collected_reaction_validator=collected_validator,
    ).model_dump(mode="json")
    records = [r.model_dump(mode="json") for r in observed.records]
    feedback_request = {
        "queue_database_path": str(database),
        "round_id": checked.round_id,
        "campaign_id": checked.campaign_id,
        "graph_id": checked.graph_id,
        "dataset_update": receipt,
        "label_task_bindings": bindings,
        "collected_reactions": list(raw_reactions),
    }
    preparation = {
        **_collected_scope_result(collected_read_root),
        "schema_version": "chem.compute.ml.collected-label-update-preparation.v1",
        "project_root": str(project),
        "execution_mode": mode.value,
        "request": request,
        "dataset_update_plan": dataset_plan.model_dump(mode="json"),
        "feedback_request": feedback_request,
        "prospective_next_round_plan": next_plan,
        "queue_observation": {
            "database_path": str(database),
            "record_sha256": {r["spec"]["task_id"]: sha(r) for r in records},
            "snapshot_sha256": sha(records),
        },
        "dataset_materialized": False,
        "queue_mutation_performed": False,
        "training_executed": False,
        "runner_dispatch_permitted": False,
        "qualification_ceiling": "engineering_validation",
    }
    return preparation


def ml_data_prepare_collected_label_update(arguments):
    return _operation(arguments, materialize=False)


def ml_data_materialize_collected_label_update(arguments):
    return _operation(arguments, materialize=True)


def _operation(arguments, *, materialize):
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False
    progress = {}

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.collected-label-update-operation.v1",
            "status": "BLOCK",
            "operation": "materialize" if materialize else "prepare",
            "execution_mode": mode.value,
            "side_effect_level": "P1_local_write" if materialize else "P0",
            "side_effects_executed": None if attempted else False,
            "side_effects_may_have_occurred": attempted,
            "materialization_attempted": attempted,
            "dataset_materialized": None if attempted else False,
            "feedback_verified": False,
            "queue_mutation_performed": False,
            "review_gates_created": False,
            "training_executed": False,
            "runner_dispatch_permitted": False,
            "qualification_ceiling": "engineering_validation",
            **progress,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_collected_label_update_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema(materialize=materialize)).is_valid(payload):
            raise ValueError("collected label update request schema is invalid")
        lexical = Path(payload["project_root"])
        if lexical.is_absolute():
            assert_no_reparse_path(Path(lexical.anchor), lexical)
        project = resolve_project_root(payload["project_root"])
        collection_scope = _collected_read_scope(payload)
        scoped = _collected_scope_result(collection_scope)
        prepared = _derive(project, payload["request"], mode, collected_read_root=collection_scope)
        digest = sha(prepared)
        if "expected_preparation" in payload and (
            sha(payload["expected_preparation"]) != payload["expected_preparation_sha256"]
            or digest != payload["expected_preparation_sha256"]
            or payload["expected_preparation"] != prepared
        ):
            raise ValueError("saved collected update differs from revalidated preparation")
        replay = {
            **scoped,
            "project_root": str(project),
            "request": prepared["request"],
            "expected_preparation": prepared,
            "expected_preparation_sha256": digest,
        }
        progress.update(replay_request=replay, preparation_sha256=digest)
        if not materialize:
            return result(status="ok", preparation=prepared, **scoped)
        # The original materializer retains all path, exclusive publication,
        # conflict, concurrent reuse and complete-content readback behavior.
        attempted = True
        published = ml_data_materialize_label_update(
            {
                "project_root": str(project),
                "plan": prepared["dataset_update_plan"],
                "expected_plan_sha256": prepared["dataset_update_plan"]["plan_sha256"],
            }
        )
        attempted = published["materialization_attempted"]
        progress["publication"] = published
        if published["status"] != "ok":
            return result(blockers=published["blockers"])
        # The CSV readback succeeded even if a later source/queue observation
        # blocks feedback. Preserve that partial fact instead of denying writes.
        progress["dataset_materialized"] = True
        feedback = ml_train_plan_collected_next_round(
            {"project_root": str(project), **prepared["feedback_request"], **scoped}
        )
        if feedback["status"] != "ok":
            return result(blockers=feedback["blockers"])
        if (
            feedback["plan"] != prepared["prospective_next_round_plan"]
            or feedback["queue_observation"] != prepared["queue_observation"]
        ):
            raise ValueError("post-publication feedback differs from verified preparation")
        return result(
            **scoped,
            status="ok",
            dataset_materialized=True,
            feedback_verified=True,
            dataset_update=published["dataset_update"],
            feedback_request=prepared["feedback_request"],
            plan=feedback["plan"],
            plan_sha256=feedback["plan_sha256"],
            queue_observation=feedback["queue_observation"],
            collected_reactions_revalidated=True,
            publication_status="complete_content_and_feedback_verified",
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            blockers=["ml_collected_label_update_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
