"""Consume a recovered collected-feedback plan without training or dispatch."""

from __future__ import annotations

import json

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import MlCampaignNextRoundPlan
from chem_compute_ml import (
    MlInputObjectPreviewRequest,
    MlTrainingPreparationRequest,
    prepare_ml_input_object_preview,
)
from servers.ml_collected_feedback import _schema as feedback_schema
from servers.ml_collected_feedback import ml_train_plan_collected_next_round
from servers.ml_data import _dataset_schema
from servers.vasp_electrochemistry_tools import (
    _collected_read_scope,
    _collected_scope_result,
    _collected_scope_schema,
)


def _schema() -> JsonDict:
    schema = _dataset_schema("plan", MlCampaignNextRoundPlan)
    feedback = feedback_schema()
    schema["$defs"].update(feedback.pop("$defs"))
    feedback["properties"].pop("project_root")
    feedback["properties"].pop("collected_read_root")
    feedback["required"].remove("project_root")
    schema["properties"]["feedback_request"] = feedback
    for field, model, removed in (
        ("input_request", MlInputObjectPreviewRequest, ("dataset_snapshot", "decision_context")),
        ("training_spec", MlTrainingPreparationRequest, ("input_preview",)),
    ):
        wrapped = _dataset_schema(field, model)
        schema["$defs"].update(wrapped["$defs"])
        nested = wrapped["properties"][field]
        for name in removed:
            nested["properties"].pop(name)
            if name in nested["required"]:
                nested["required"].remove(name)
        schema["properties"][field] = nested
    schema["properties"]["input_request"]["properties"]["execution_mode"] = {
        "type": "string",
        "enum": ["assist", "reproducible"],
    }
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    schema["properties"]["plan_sha256"] = dict(digest)
    schema["properties"]["expected_preparation_sha256"] = dict(digest)
    schema["required"].extend(["feedback_request", "input_request", "training_spec", "plan_sha256"])
    return _collected_scope_schema(schema)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_prepare_collected_next_round",
            description=(
                "Revalidate feedback_request collected sources and queue, then compare the saved "
                "plan and plan_sha256 exactly. Prepare ML inputs from its updated snapshot and "
                "validate explicit training_spec budgets, stops and output contract without "
                "observed metrics. input_request omits dataset_snapshot; it is derived here. "
                "Return a deterministic preparation plus replay_request for fresh-source-process "
                "recovery. All paths checked before reads; no writes, model execution, dispatch, "
                "or science qualification. Daily modes only; WAL readers may coordinate sidecars."
                " External collected-file reads require current top-level collected_read_root "
                "inside the configured evidence root, never scope from nested feedback."
            ),
            input_schema=_schema(),
            handler=ml_train_prepare_collected_next_round,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def ml_train_prepare_collected_next_round(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.round-preparation-operation.v1",
            "status": "ok",
            "execution_mode": mode.value,
            "side_effects_executed": False,
            "side_effect_level": "P0",
            "training_executed": False,
            "evaluation_executed": False,
            "runner_dispatch_permitted": False,
            "readback_attempted": attempted,
            "readback_performed": None if attempted else False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_round_preparation_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("round preparation request schema is invalid")
        collection_scope = _collected_read_scope(payload)
        scoped = _collected_scope_result(collection_scope)
        if sha(payload["plan"]) != payload["plan_sha256"]:
            raise ValueError("saved next-round plan hash mismatch")
        raw = dict(payload["input_request"])
        if raw.get("execution_mode", mode.value) != mode.value:
            raise ValueError("input execution mode must match the active daily route")
        # Neither preparation spec contains file sources. All source paths are
        # confined to feedback_request, whose existing adapter admits EVERY
        # CSV, queue/sidecar and state path before constructing domain models.
        feedback = ml_train_plan_collected_next_round(
            {"project_root": payload["project_root"], **payload["feedback_request"], **scoped}
        )
        attempted = feedback["readback_attempted"]
        if feedback["status"] != "ok":
            return result(
                status="BLOCK",
                blockers=feedback["blockers"],
                readback_performed=feedback["readback_performed"],
            )
        if feedback["plan_sha256"] != payload["plan_sha256"] or sha(feedback["plan"]) != sha(
            payload["plan"]
        ):
            raise ValueError("saved next-round plan differs from revalidated feedback")
        raw.update(
            execution_mode=mode.value,
            dataset_snapshot=payload["feedback_request"]["dataset_update"]["updated_snapshot"],
            source_refs=list(
                dict.fromkeys([*raw.get("source_refs", []), feedback["plan"]["plan_id"]])
            ),
        )
        preview = prepare_ml_input_object_preview(
            MlInputObjectPreviewRequest.model_validate_json(json.dumps(raw, allow_nan=False))
        )
        if (
            sha(preview.dataset_snapshot.model_dump(mode="json"))
            != (feedback["plan"]["dataset_snapshot_sha256"])
        ):
            raise ValueError("prepared dataset differs from the validated next-round plan")
        training = MlTrainingPreparationRequest.model_validate_json(
            json.dumps(
                {
                    **payload["training_spec"],
                    "input_preview": preview.model_dump(mode="json"),
                    "source_refs": list(
                        dict.fromkeys(
                            [
                                *payload["training_spec"].get("source_refs", []),
                                feedback["plan"]["plan_id"],
                            ]
                        )
                    ),
                },
                allow_nan=False,
            )
        )
        identity = {
            **scoped,
            "plan": feedback["plan"],
            "plan_sha256": feedback["plan_sha256"],
            "queue_observation": feedback["queue_observation"],
            "training_preparation": training.model_dump(mode="json"),
        }
        digest = sha(identity)
        if payload.get("expected_preparation_sha256", digest) != digest:
            raise ValueError("replayed preparation content hash mismatch")
        return result(
            **identity,
            preparation_id=f"ml-round-preparation.{digest}",
            preparation_sha256=digest,
            replay_request={**payload, **scoped, "expected_preparation_sha256": digest},
            dataset_revalidated=True,
            collected_reactions_revalidated=True,
            readback_performed=True,
            remaining_actions=[
                "execute_training_separately_under_valid_authorization",
                "collect_and_validate_actual_predictions_and_evaluation",
            ],
            limitations=feedback["limitations"],
        )
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK",
            blockers=["ml_round_preparation_validation_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_round_preparation_source_read_failed"],
            exception_type=type(exc).__name__,
        )
