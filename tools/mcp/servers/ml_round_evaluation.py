"""Bind imported holdout predictions to an original pinned round preparation."""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_ml import (
    MlPredictionEvaluationRequest,
    MlTrainingEvaluationPreviewRequest,
    build_ml_interval_calibration_evidence,
    compile_ml_training_evaluation_preview,
    evaluate_ml_prediction_artifact,
)
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_data import _dataset_schema
from servers.ml_round_preparation import _schema as preparation_schema
from servers.ml_round_preparation import ml_train_prepare_collected_next_round


def _schema():
    from servers.ml_train import _artifact_scope_schema

    schema = _dataset_schema("prediction_spec", MlPredictionEvaluationRequest)
    prediction = schema["properties"]["prediction_spec"]
    for field in ("dataset_snapshot", "training_profile_ref", "metric_names"):
        prediction["properties"].pop(field)
        prediction["required"].remove(field)
    prediction["properties"]["split_name"] = {"const": "validation", "type": "string"}
    preparation = preparation_schema()
    schema["$defs"].update(preparation.pop("$defs"))
    preparation["properties"].pop("project_root")
    preparation["required"].remove("project_root")
    preparation["required"].append("expected_preparation_sha256")
    schema["properties"]["preparation_request"] = preparation
    schema["required"].append("preparation_request")
    schema["properties"]["expected_evaluation_sha256"] = {
        "type": "string",
        "pattern": "^[0-9a-f]{64}$",
    }
    return _artifact_scope_schema(schema)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_evaluate_collected_next_round",
            description=(
                "Revalidate a pinned preparation_request returned by prepare_collected_next_round "
                "(omit its project_root; require expected_preparation_sha256), including original "
                "collected sources, queue, updated CSV, groups and budget. Derive the dataset, "
                "training profile and metric names for prediction_spec; its opaque model artifact "
                "must match the prepared model output identity. Recompute complete validation "
                "holdout errors and optional interval coverage using the original evaluator. "
                "Return receipt, preview, evaluation_request for existing candidate ranking and "
                "replay_request. No caller metrics or replacement training configuration; all paths "
                "admitted before reads. Read only, no model loading/training/inference, writes, "
                "queue mutation or execution permission. No issuer/science authentication or "
                "atomic snapshot across sources. Daily modes only."
                " Optional artifact_read_root admits historical model/prediction reads under "
                "current caller scope; CSV/state/queue remain project-local. Canonical scope "
                "binds evaluation identity and replay. Redeclare on every replay; saved "
                "receipts never grant scope. Missing/null preserves project-only identity."
            ),
            input_schema=_schema(),
            handler=ml_train_evaluate_collected_next_round,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def ml_train_evaluate_collected_next_round(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.round-evaluation-operation.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P0",
            "side_effects_executed": False,
            "readback_attempted": attempted,
            "readback_performed": None if attempted else False,
            "training_executed": False,
            "evaluation_executed": False,
            "model_execution_verified": False,
            "uncertainty_calibrated": False,
            "queue_mutation_performed": False,
            "runner_dispatch_permitted": False,
            "qualification_ceiling": "engineering_validation_only",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_round_evaluation_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("round evaluation request schema is invalid")
        lexical = Path(payload["project_root"])
        if lexical.is_absolute():
            assert_no_reparse_path(Path(lexical.anchor), lexical)
        project = resolve_project_root(payload["project_root"])
        from servers.ml_train import (
            _artifact_read_scope,
            _artifact_scope_result,
            _check_prediction_evaluation_paths,
        )

        scope = _artifact_read_scope(payload)
        scope_result = _artifact_scope_result(scope)
        payload.pop("artifact_read_root", None)
        payload.update(scope_result)
        payload["project_root"] = str(project)
        raw = payload["preparation_request"]
        # Admit prediction/model paths before the existing preparation adapter
        # admits every feedback CSV, state and queue sidecar, then reads sources.
        # This raw snapshot is used only for path admission, not as verified data.
        _check_prediction_evaluation_paths(
            project,
            {
                **payload["prediction_spec"],
                "dataset_snapshot": raw["feedback_request"]["dataset_update"]["updated_snapshot"],
            },
            artifact_read_root=scope,
        )
        preparation = ml_train_prepare_collected_next_round({"project_root": str(project), **raw})
        attempted = preparation["readback_attempted"]
        if preparation["status"] != "ok":
            return result(
                blockers=preparation["blockers"],
                readback_performed=preparation["readback_performed"],
            )
        training = preparation["training_preparation"]
        spec = payload["prediction_spec"]
        if (
            spec["model_artifact"]["artifact_id"]
            != training["model_output_contract"]["model_artifact_ref"]
        ):
            raise ValueError("prediction model differs from the prepared output contract")
        evaluation = evaluate_ml_prediction_artifact(
            MlPredictionEvaluationRequest.model_validate_json(
                json.dumps(
                    {
                        **spec,
                        "dataset_snapshot": training["input_preview"]["dataset_snapshot"],
                        "training_profile_ref": training["training_profile_ref"],
                        "metric_names": training["metrics"],
                        "source_refs": list(
                            dict.fromkeys([*spec["source_refs"], preparation["preparation_id"]])
                        ),
                    },
                    allow_nan=False,
                )
            )
        )
        evaluation_request = {
            **training,
            "metric_results": evaluation.metric_results,
            "prediction_evaluation": evaluation.model_dump(mode="json"),
            "source_refs": list(
                dict.fromkeys([*training["source_refs"], preparation["preparation_id"]])
            ),
        }
        preview = compile_ml_training_evaluation_preview(
            MlTrainingEvaluationPreviewRequest.model_validate_json(
                json.dumps(evaluation_request, allow_nan=False)
            )
        )
        identity = {
            **scope_result,
            "round_preparation": preparation,
            "receipt": evaluation.model_dump(mode="json"),
            "evaluation_request": evaluation_request,
            "preview": preview.model_dump(mode="json"),
        }
        if evaluation.interval_coverage is not None:
            identity["interval_calibration_evidence"] = build_ml_interval_calibration_evidence(
                evaluation
            ).model_dump(mode="json")
        digest = sha(identity)
        if payload.get("expected_evaluation_sha256", digest) != digest:
            raise ValueError("replayed round evaluation content hash mismatch")
        return result(
            status="BLOCK" if preview.blockers else "ok",
            blockers=list(preview.blockers),
            **identity,
            evaluation_id=f"ml-round-evaluation.{digest}",
            evaluation_sha256=digest,
            replay_request={
                **payload,
                "project_root": str(project),
                "expected_evaluation_sha256": digest,
            },
            readback_performed=True,
            dataset_revalidated=True,
            collected_reactions_revalidated=True,
            prediction_metrics_recomputed=True,
            metric_origin=evaluation.metric_origin,
            limitations=[
                *preparation["limitations"],
                "Imported model/prediction byte integrity does not authenticate training or inference.",
                "No atomic snapshot across original feedback, queue, dataset and predictions.",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(blockers=["ml_round_evaluation_validation_failed"], message=str(exc)[:500])
    except OSError as exc:
        return result(
            blockers=["ml_round_evaluation_source_read_failed"], exception_type=type(exc).__name__
        )
