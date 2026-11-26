from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.engine_worker import worker_artifact_read_root, worker_local_input
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_core.file_output import write_new_text
from chem_compute_ml.active_learning import MlActiveLearningBridgeRequest
from chem_compute_ml.candidate_predictions import (
    MlCandidatePredictionRequest,
    import_ml_candidate_predictions,
)
from chem_compute_ml.input_objects import (
    MlInputObjectPreviewRequest,
    prepare_ml_input_object_preview,
)
from chem_compute_ml.prediction_evaluation import (
    MlPredictionEvaluationRequest,
    build_ml_interval_calibration_evidence,
    evaluate_ml_prediction_artifact,
)
from chem_compute_ml.ranking_archive import MlRankingSnapshot, build_ml_ranking_snapshot
from chem_compute_ml.training_preview import (
    MlTrainingEvaluationPreviewRequest,
    compile_ml_training_evaluation_preview,
)
from chem_mcp_shared import B_DRIVE_MAIN_PYTHON, JsonDict, ToolSpec, object_schema, run_process
from pydantic import ValidationError

from servers.authorization import AuthorizationTicketRootPolicyError, resolve_project_root
from servers.ml_collected_feedback import tools as collected_feedback_tools
from servers.ml_data import _check_dataset_paths, _dataset_schema
from servers.ml_feedback import tools as feedback_tools
from servers.ml_materialized_state_collection import tools as materialized_state_collection_tools
from servers.ml_queue_admission import tools as queue_admission_tools
from servers.ml_queued_candidate_check import tools as queued_candidate_check_tools
from servers.ml_round_evaluation import tools as round_evaluation_tools
from servers.ml_round_preparation import tools as round_preparation_tools
from servers.ml_state_admission import tools as state_admission_tools
from servers.ml_state_artifact_archive import tools as state_artifact_archive_tools
from servers.ml_state_artifact_materialization import tools as state_artifact_materialization_tools
from servers.ml_state_artifact_read import tools as state_artifact_read_tools
from servers.ml_state_collection import tools as state_collection_tools
from servers.ml_state_inspection import tools as state_inspection_tools
from servers.ml_state_publication import tools as state_publication_tools
from servers.ml_state_reconciliation import tools as state_reconciliation_tools
from servers.ml_state_recovery import tools as state_recovery_tools
from servers.ml_state_submission import tools as state_submission_tools
from servers.ml_training_manifest import tools as training_manifest_tools
from servers.ml_training_publication import tools as training_publication_tools
from servers.ml_vasp_preparation import tools as vasp_preparation_tools
from servers.parser_checkpoint_inspection import parser_checkpoint_inspection_tool

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        *training_manifest_tools(),
        *training_publication_tools(),
        *feedback_tools(),
        *collected_feedback_tools(),
        *round_preparation_tools(),
        *round_evaluation_tools(),
        *queue_admission_tools(),
        *vasp_preparation_tools(),
        *state_admission_tools(),
        *state_collection_tools(),
        *state_inspection_tools(),
        *queued_candidate_check_tools(),
        *state_publication_tools(),
        *state_reconciliation_tools(),
        *state_artifact_read_tools(),
        *state_artifact_archive_tools(),
        *state_artifact_materialization_tools(),
        *materialized_state_collection_tools(),
        parser_checkpoint_inspection_tool(
            name="ml_train_inspect_vasp_parser_checkpoint",
            expected_schema_version="chem.compute.ml.vasp-parser-checkpoint.v1",
            description=(
                "Inspect a caller-retained ML seven-file VASP parser checkpoint entirely in memory. "
                "Accept only the checkpoint envelope; do not provide project, path, database, "
                "evidence, submission or source locator fields. This validates integrity only "
                "and does not authenticate source issuance, reread files, reparse, train or qualify science."
            ),
        ),
        *state_recovery_tools(),
        *state_submission_tools(),
        ToolSpec(
            name="ml_train_import_candidate_predictions",
            description=(
                "Import transferred prediction/score/standard-deviation rows for an entire "
                "candidate CSV pool. Bind exact input rows and the evaluated model, without "
                "loading a model or verifying calibration. All source uri values must be "
                "absolute project-local file paths or local file URIs, except historical model/"
                "prediction artifacts admitted by explicit artifact_read_root. Pools remain project-local. "
                "For later electrochemical feedback, bind "
                "label_identity_spec in both request and prediction file with explicit reaction "
                "and complete structure columns. Return receipt and derived benchmark_payload."
                " Optional known_label_exclusion uses explicit frozen-to-pool column_pairs, "
                "exact_csv_key strategy, versioned method_profile_ref, max_match_references "
                "and source_refs to exclude known labels before ranking; full pool remains verified."
            ),
            input_schema=_artifact_scope_schema(
                _dataset_schema("request", MlCandidatePredictionRequest)
            ),
            handler=ml_train_import_candidate_predictions,
            annotations=_preview_annotations(),
        ),
        ToolSpec(
            name="ml_train_evaluate_predictions",
            description=(
                "Recompute explicit holdout MAE/RMSE from transferred predictions and frozen CSV. "
                "Verify opaque model bytes and declared provenance without loading a model or "
                "training/inference. CSV source_path values must be absolute project paths; "
                "artifact uri values also accept local file URIs and an explicit artifact_read_root "
                "within the current evidence root. Dataset sources remain project-local. "
                "Return a replayable receipt; file consistency does not authenticate execution."
                " Optional interval_spec selects v2 interval rows and recomputes full holdout "
                "coverage/widths under explicit nominal level, tolerance, method and unit. "
                "Returned calibration evidence binds these counts, without certifying uncertainty."
            ),
            input_schema=_artifact_scope_schema(
                _dataset_schema("request", MlPredictionEvaluationRequest)
            ),
            handler=ml_train_evaluate_predictions,
            annotations=_preview_annotations(),
        ),
        ToolSpec(
            name="ml_train_rank_candidates",
            description=(
                "Revalidate a full daily evaluation_request and rank caller-supplied candidate "
                "scores using the established ML proposal contract. Return a replayable JSON "
                "snapshot without training, inference, saving or queueing tasks. "
                "request contains bridge parameters without training_preview; it is derived here. "
                "Explicit artifact_read_root admits historical model/prediction files, never sources/pools."
            ),
            input_schema=_artifact_scope_schema(_ranking_schema(restore=False)),
            handler=ml_train_rank_candidates,
            annotations=_preview_annotations(),
        ),
        ToolSpec(
            name="ml_train_validate_ranking",
            description=(
                "Restore a daily ranking JSON snapshot, verify its SHA-256 and rederive "
                "the full bridge/proposals. Attached prediction evaluations also reverify "
                "project-local sources; external artifacts require artifact_read_root redeclared on replay. "
                "Previews without evaluations retain historical replay. "
                "Neither path authenticates model execution or scientific validity."
            ),
            input_schema=_artifact_scope_schema(_ranking_schema(restore=True)),
            handler=ml_train_validate_ranking,
            annotations=_preview_annotations(),
        ),
        ToolSpec(
            name="ml_train_prepare_inputs",
            description=(
                "Prepare a read-only ML input preview from a frozen project-local dataset. "
                "Daily assist/reproducible modes only; omitted request execution_mode uses "
                "the active route. No training, dispatch, writes or scientific qualification. "
                "The current helper has no training execution backend."
            ),
            input_schema=_preview_schema(evaluation=False),
            handler=ml_train_prepare_inputs,
            annotations=_preview_annotations(),
        ),
        ToolSpec(
            name="ml_train_evaluation_preview",
            description=(
                "Recheck daily ML inputs and package preview metrics, optionally recomputed "
                "from a complete prediction_evaluation receipt, "
                "with frozen data, group and budget bindings. Does not train, dispatch, evaluate a model "
                "or write results. The input preview mode must match the active daily route. "
                "Explicit artifact_read_root admits historical model/prediction files, never dataset sources."
            ),
            input_schema=_preview_schema(evaluation=True),
            handler=ml_train_evaluation_preview,
            annotations=_preview_annotations(),
        ),
        ToolSpec(
            name="ml_train_profile",
            description="Return audited ML training helper availability.",
            input_schema=object_schema({}),
            handler=ml_train_profile,
        ),
        ToolSpec(
            name="ml_train_mlflow_version",
            description="Probe MLflow version in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=ml_train_mlflow_version,
        ),
        ToolSpec(
            name="ml_train_create_run_manifest",
            description="Create a planned training manifest JSON file; does not train or dispatch a run.",
            input_schema=object_schema(
                {
                    "output_path": {"type": "string"},
                    "run_name": {"type": "string"},
                    "dataset_ref": {"type": "string"},
                    "model_name": {"type": "string"},
                    "parameters": {"type": "object"},
                },
                required=["output_path", "run_name"],
            ),
            handler=ml_train_create_run_manifest,
        ),
        ToolSpec(
            name="ml_train_inspect_metrics",
            description="Inspect metrics JSON for required numeric metrics.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "required_metrics": {"type": "array", "items": {"type": "string"}},
                },
                required=["path"],
            ),
            handler=ml_train_inspect_metrics,
        ),
        ToolSpec(
            name="ml_train_checkpoint_summary",
            description="Summarize checkpoint files under a directory.",
            input_schema=object_schema(
                {"checkpoint_dir": {"type": "string"}, "glob": {"type": "string"}},
                required=["checkpoint_dir"],
            ),
            handler=ml_train_checkpoint_summary,
        ),
    ]


def _preview_annotations() -> JsonDict:
    return {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }


def _preview_schema(*, evaluation: bool) -> JsonDict:
    model = MlTrainingEvaluationPreviewRequest if evaluation else MlInputObjectPreviewRequest
    schema = _dataset_schema("request", model)
    if not evaluation:
        properties = schema["properties"]["request"]["properties"]
        # Authority belongs to the router, never to an embedded caller context.
        properties.pop("decision_context", None)
        properties["execution_mode"] = {
            "type": "string",
            "enum": [ExecutionMode.ASSIST.value, ExecutionMode.REPRODUCIBLE.value],
            "description": "Omitted mode inherits the active daily route.",
        }
    return _artifact_scope_schema(schema) if evaluation else schema


def _artifact_scope_schema(schema: JsonDict) -> JsonDict:
    # Registrations opt in individually; the shared ranking schema remains
    # unchanged for downstream callers that have not admitted this read scope.
    schema["properties"]["artifact_read_root"] = {
        "type": ["string", "null"],
        "minLength": 1,
        "description": (
            "Optional explicit absolute artifact directory within CHEM_COMPUTE_EVIDENCE_ROOT; "
            "no symlinks, traversal or source-tree overlap. Historical model/prediction uri "
            "reads only; source_path and candidate pools remain project-local. Redeclare on replay."
        ),
    }
    return schema


def _artifact_read_scope(arguments: JsonDict) -> Path | None:
    value = arguments.get("artifact_read_root")
    if value is None:
        return None
    try:
        if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("invalid artifact directory")
        return worker_artifact_read_root(Path(value))
    except (ValueError, OSError) as exc:
        raise AuthorizationTicketRootPolicyError("ml_artifact_read_scope_invalid") from exc


def _artifact_scope_result(scope: Path | None) -> JsonDict:
    return {} if scope is None else {"artifact_read_root": str(scope)}


def _ranking_schema(*, restore: bool) -> JsonDict:
    if restore:
        schema = _dataset_schema("snapshot", MlRankingSnapshot)
        schema["properties"]["snapshot_sha256"] = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
        schema["required"].append("snapshot_sha256")
        return schema
    schema = _dataset_schema("request", MlActiveLearningBridgeRequest)
    request = schema["properties"]["request"]
    request["properties"].pop("training_preview")
    request["required"].remove("training_preview")
    evaluation = _dataset_schema("evaluation_request", MlTrainingEvaluationPreviewRequest)
    schema["properties"]["evaluation_request"] = evaluation["properties"]["evaluation_request"]
    schema["required"].append("evaluation_request")
    schema["$defs"].update(evaluation["$defs"])
    return schema


def _preview_result(operation: str, mode: ExecutionMode, **values: object) -> JsonDict:
    return {
        "schema_version": "chem.compute.ml.preview-operation.v1",
        "operation": operation,
        "execution_mode": mode.value,
        "status": "ok",
        "side_effects_executed": False,
        "side_effect_level": "P0",
        "training_executed": False,
        "runner_dispatch_permitted": False,
        "training_backend_available": False,
        "evaluation_executed": False,
        "qualification_ceiling": "fixture_validated_only",
        **values,
    }


def _scoped_preview_request(
    arguments: JsonDict,
    mode: ExecutionMode,
    *,
    evaluation: bool,
    artifact_read_root: Path | None = None,
) -> JsonDict:
    project = resolve_project_root(arguments["project_root"])
    raw = arguments["request"]
    if not isinstance(raw, dict):
        raise ValueError("ML preview request must be an object")
    payload = dict(raw)
    input_payload = payload.get("input_preview") if evaluation else payload
    if not isinstance(input_payload, dict):
        raise ValueError("ML input preview must be an object")
    if "decision_context" in input_payload:
        raise ValueError("embedded decision_context is not accepted by daily preview tools")
    # New preparation requests inherit the route. Existing preview objects retain
    # their historical controlled default; missing mode never downgrades them.
    default = ExecutionMode.CONTROLLED.value if evaluation else mode.value
    if input_payload.get("execution_mode", default) != mode.value:
        raise ValueError("ML input execution_mode must match the active daily route mode")
    if not evaluation:
        payload["execution_mode"] = mode.value
    snapshot = input_payload.get("dataset_snapshot")
    records = snapshot.get("source_hashes") if isinstance(snapshot, dict) else None
    if not isinstance(records, list) or not records:
        raise ValueError("dataset snapshot requires CSV source hashes")
    paths = set()
    for record in records:
        value = record.get("source_path") if isinstance(record, dict) else None
        if not isinstance(value, str) or not value:
            raise ValueError("dataset snapshot source_path must be a non-empty string")
        paths.add(value)
    # Request validators re-read CSV. Check raw JSON scope before constructing
    # either model, including the nested input preview in an evaluation request.
    _check_dataset_paths(project, paths)
    if evaluation and payload.get("prediction_evaluation") is not None:
        _check_prediction_evaluation_paths(
            project,
            payload["prediction_evaluation"]["request"],
            artifact_read_root=artifact_read_root,
        )
    return payload


def _check_prediction_evaluation_paths(
    project: Path, raw: JsonDict, *, artifact_read_root: Path | None = None
) -> None:
    if not isinstance(raw, dict):
        raise ValueError("prediction evaluation request must be an object")
    snapshot = raw.get("dataset_snapshot")
    records = snapshot.get("source_hashes") if isinstance(snapshot, dict) else None
    if not isinstance(records, list) or not records:
        raise ValueError("prediction evaluation dataset sources required")
    paths = set()
    for record in records:
        value = record.get("source_path") if isinstance(record, dict) else None
        if not isinstance(value, str) or not value:
            raise ValueError("prediction evaluation CSV source_path required")
        paths.add(value)
    _check_dataset_paths(project, paths)
    for name in ("prediction_artifact", "model_artifact"):
        artifact = raw.get(name)
        uri = artifact.get("uri") if isinstance(artifact, dict) else None
        if not isinstance(uri, str) or not uri:
            raise ValueError("prediction evaluation artifact uri required")
        _check_artifact_path(project, uri, artifact_read_root=artifact_read_root)


def _check_artifact_path(
    project: Path, reference: str, *, artifact_read_root: Path | None = None
) -> None:
    """Scope the exact path the domain reads, including original store file URIs.

    Core's resolver only inspects file metadata here. No artifact content or
    Pydantic domain validator is invoked before the project/symlink checks pass.
    Query/fragment and control characters cannot silently change URI identity.
    """
    from chem_compute_core.local_engine_files import local_reference_path

    try:
        if any(ord(char) < 32 or ord(char) == 127 for char in reference):
            raise ValueError("artifact reference contains control characters")
        if reference.startswith("file:"):
            parsed = urlparse(reference)
            if parsed.query or parsed.fragment or "?" in reference or "#" in reference:
                raise ValueError("artifact file URI cannot contain query or fragment")
        path = local_reference_path(reference)
        if any(ord(char) < 32 or ord(char) == 127 for char in str(path)):
            raise ValueError("artifact path contains control characters")
        if artifact_read_root is None or path.is_relative_to(project):
            _check_dataset_paths(project, {str(path)})
        else:
            path = worker_local_input(
                reference, project_root=project, artifact_read_root=artifact_read_root
            )
            if not path.is_file():
                raise ValueError("artifact must be a file")
    except (ValueError, OSError) as exc:
        raise AuthorizationTicketRootPolicyError("ml_dataset_source_path_invalid") from exc


def ml_train_evaluate_predictions(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    operation = "evaluate_predictions"
    if mode is ExecutionMode.CONTROLLED:
        return _preview_result(
            operation, mode, status="BLOCK", blockers=["ml_preview_daily_mode_required"]
        )
    try:
        project = resolve_project_root(arguments["project_root"])
        scope = _artifact_read_scope(arguments)
        raw = arguments["request"]
        _check_prediction_evaluation_paths(project, raw, artifact_read_root=scope)
        receipt = evaluate_ml_prediction_artifact(
            MlPredictionEvaluationRequest.model_validate_json(json.dumps(raw, allow_nan=False))
        )
        return _preview_result(
            operation,
            mode,
            receipt=receipt.model_dump(mode="json"),
            metric_origin=receipt.metric_origin,
            model_execution_verified=False,
            dataset_revalidated=True,
            **_artifact_scope_result(scope),
            **(
                {
                    "interval_calibration_evidence": build_ml_interval_calibration_evidence(
                        receipt
                    ).model_dump(mode="json")
                }
                if receipt.interval_coverage is not None
                else {}
            ),
        )
    except AuthorizationTicketRootPolicyError as exc:
        return _preview_result(operation, mode, status="BLOCK", blockers=[exc.code])
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_prediction_evaluation_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_preview_source_read_failed"],
            exception_type=type(exc).__name__,
        )


def _check_candidate_prediction_paths(
    project: Path, raw: JsonDict, *, artifact_read_root: Path | None = None
) -> None:
    if not isinstance(raw, dict):
        raise ValueError("candidate prediction request must be an object")
    for name in ("pool_artifact", "prediction_artifact"):
        artifact = raw.get(name)
        uri = artifact.get("uri") if isinstance(artifact, dict) else None
        if not isinstance(uri, str) or not uri:
            raise ValueError("candidate prediction artifact uri required")
        _check_artifact_path(
            project, uri, artifact_read_root=artifact_read_root if name != "pool_artifact" else None
        )
    evaluation = raw.get("evaluation_receipt")
    if not isinstance(evaluation, dict):
        raise ValueError("candidate prediction evaluation receipt required")
    _check_prediction_evaluation_paths(
        project, evaluation["request"], artifact_read_root=artifact_read_root
    )


def ml_train_import_candidate_predictions(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    operation = "import_candidate_predictions"
    if mode is ExecutionMode.CONTROLLED:
        return _preview_result(
            operation, mode, status="BLOCK", blockers=["ml_preview_daily_mode_required"]
        )
    try:
        project = resolve_project_root(arguments["project_root"])
        scope = _artifact_read_scope(arguments)
        raw = arguments["request"]
        _check_candidate_prediction_paths(project, raw, artifact_read_root=scope)
        receipt = import_ml_candidate_predictions(
            MlCandidatePredictionRequest.model_validate_json(json.dumps(raw, allow_nan=False))
        )
        return _preview_result(
            operation,
            mode,
            receipt=receipt.model_dump(mode="json"),
            benchmark_payload=receipt.benchmark_payload,
            prediction_origin="imported_prediction_file",
            model_execution_verified=False,
            uncertainty_calibrated=False,
            candidate_inputs_revalidated=True,
            dataset_revalidated=True,
            **_artifact_scope_result(scope),
        )
    except AuthorizationTicketRootPolicyError as exc:
        return _preview_result(operation, mode, status="BLOCK", blockers=[exc.code])
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_candidate_prediction_import_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_preview_source_read_failed"],
            exception_type=type(exc).__name__,
        )


def ml_train_prepare_inputs(arguments: JsonDict) -> JsonDict:
    return _preview_operation(arguments, evaluation=False)


def ml_train_evaluation_preview(arguments: JsonDict) -> JsonDict:
    return _preview_operation(arguments, evaluation=True)


def ml_train_rank_candidates(arguments: JsonDict) -> JsonDict:
    return _ranking_operation(arguments, restore=False)


def ml_train_validate_ranking(arguments: JsonDict) -> JsonDict:
    return _ranking_operation(arguments, restore=True)


def _ranking_operation(arguments: JsonDict, *, restore: bool) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    operation = "validate_ranking" if restore else "rank_candidates"
    scope = None

    def result(**values: object) -> JsonDict:
        details = {
            "schema_version": "chem.compute.ml.ranking-operation.v1",
            "prediction_origin": "caller_supplied_preview",
            "metric_origin": "caller_supplied_preview",
            "dataset_revalidated": False,
            **_artifact_scope_result(scope),
            **values,
        }
        return _preview_result(
            operation,
            mode,
            **details,
        )

    if mode is ExecutionMode.CONTROLLED:
        return result(status="BLOCK", blockers=["ml_preview_daily_mode_required"])
    try:
        scope = _artifact_read_scope(arguments)
        if restore:
            project = resolve_project_root(arguments["project_root"])
            raw = arguments["snapshot"]
            if durable_state_payload_sha256(raw) != arguments["snapshot_sha256"]:
                raise ValueError("ranking snapshot hash mismatch")
            training_payload = raw["request"]["training_preview"]
            if not isinstance(training_payload, dict):
                raise ValueError("ranking training preview must be an object")
            evaluation = training_payload.get("prediction_evaluation")
            if evaluation is not None:
                _check_prediction_evaluation_paths(
                    project, evaluation["request"], artifact_read_root=scope
                )
            candidates = raw["request"].get("candidate_predictions")
            if candidates is not None:
                _check_candidate_prediction_paths(
                    project, candidates["request"], artifact_read_root=scope
                )
            snapshot = MlRankingSnapshot.model_validate_json(json.dumps(raw, allow_nan=False))
        else:
            payload = _scoped_preview_request(
                {
                    "project_root": arguments["project_root"],
                    "request": arguments["evaluation_request"],
                },
                mode,
                evaluation=True,
                artifact_read_root=scope,
            )
            ranking = arguments["request"]
            if not isinstance(ranking, dict) or "training_preview" in ranking:
                raise ValueError("ranking request must omit caller-supplied training_preview")
            if ranking.get("candidate_predictions") is not None:
                project = resolve_project_root(arguments["project_root"])
                _check_candidate_prediction_paths(
                    project, ranking["candidate_predictions"]["request"], artifact_read_root=scope
                )
            training = compile_ml_training_evaluation_preview(
                MlTrainingEvaluationPreviewRequest.model_validate_json(
                    json.dumps(payload, allow_nan=False)
                )
            )
            benchmark = ranking.get("benchmark_payload")
            metrics = benchmark.get("metrics") if isinstance(benchmark, dict) else None
            if (
                not isinstance(metrics, dict)
                or any(isinstance(value, bool) for value in metrics.values())
                or metrics != training.metric_results
            ):
                raise ValueError("ranking benchmark metrics must match the evaluation preview")
            request = MlActiveLearningBridgeRequest.model_validate_json(
                json.dumps(
                    {**ranking, "training_preview": training.model_dump(mode="json")},
                    allow_nan=False,
                )
            )
            snapshot = build_ml_ranking_snapshot(request)
        if snapshot.request.training_preview.execution_mode is not mode:
            raise ValueError(
                "ranking snapshot execution_mode must match the active daily route mode"
            )
        exported = snapshot.model_dump(mode="json")
        return result(
            status="BLOCK" if snapshot.bridge.blockers else "ok",
            blockers=list(snapshot.bridge.blockers),
            snapshot=exported,
            snapshot_sha256=durable_state_payload_sha256(exported),
            prediction_origin=(
                "imported_prediction_file"
                if snapshot.request.candidate_predictions
                else "caller_supplied_preview"
            ),
            **(
                {
                    "candidate_inputs_revalidated": True,
                    "uncertainty_calibrated": False,
                    "model_execution_verified": False,
                }
                if snapshot.request.candidate_predictions
                else {}
            ),
            metric_origin=(
                "recomputed_supplied_predictions"
                if snapshot.request.training_preview.prediction_evaluation
                else "caller_supplied_preview"
            ),
            dataset_revalidated=(
                not restore or snapshot.request.training_preview.prediction_evaluation is not None
            ),
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_ranking_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK", blockers=["ml_ranking_validation_failed"], message=str(exc)[:500]
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_preview_source_read_failed"],
            exception_type=type(exc).__name__,
        )


def _preview_operation(arguments: JsonDict, *, evaluation: bool) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    operation = "evaluation_preview" if evaluation else "prepare_inputs"
    if mode is ExecutionMode.CONTROLLED:
        return _preview_result(
            operation, mode, status="BLOCK", blockers=["ml_preview_daily_mode_required"]
        )
    try:
        scope = _artifact_read_scope(arguments) if evaluation else None
        payload = _scoped_preview_request(
            arguments, mode, evaluation=evaluation, artifact_read_root=scope
        )
        encoded = json.dumps(payload, allow_nan=False)
        if evaluation:
            preview = compile_ml_training_evaluation_preview(
                MlTrainingEvaluationPreviewRequest.model_validate_json(encoded)
            )
        else:
            preview = prepare_ml_input_object_preview(
                MlInputObjectPreviewRequest.model_validate_json(encoded)
            )
        result = preview.model_dump(mode="json")
        return _preview_result(
            operation,
            mode,
            status="BLOCK" if preview.blockers else "ok",
            blockers=list(preview.blockers),
            preview=result,
            preview_sha256=durable_state_payload_sha256(result),
            **_artifact_scope_result(scope),
            **(
                {
                    "metric_origin": (
                        "recomputed_supplied_predictions"
                        if preview.prediction_evaluation
                        else "caller_supplied_preview"
                    )
                }
                if evaluation
                else {}
            ),
        )
    except AuthorizationTicketRootPolicyError as exc:
        return _preview_result(operation, mode, status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_preview_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (KeyError, ValueError, TypeError) as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_preview_validation_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return _preview_result(
            operation,
            mode,
            status="BLOCK",
            blockers=["ml_preview_source_read_failed"],
            exception_type=type(exc).__name__,
        )


def ml_train_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "training_backend_available": False,
        "runner_dispatch_permitted": False,
        "python": MAIN_PYTHON,
        "libraries": {"mlflow": "main-python", "dvc": "main-python", "torch": "main-python"},
    }


def ml_train_mlflow_version(arguments: JsonDict) -> JsonDict:
    code = """
import json
import mlflow
print(json.dumps({"mlflow": getattr(mlflow, "__version__", "unknown")}))
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", code],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="mlflow",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="MLflow import/version probe only",
    )


def ml_train_create_run_manifest(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).absolute()
    manifest = {
        "status": "planned",
        "run_name": str(arguments["run_name"]),
        "dataset_ref": arguments.get("dataset_ref"),
        "model_name": arguments.get("model_name"),
        "parameters": arguments.get("parameters") or {},
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(
        output_path, json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {
        "status": "ok",
        "manifest_path": str(output_path),
        "manifest": manifest,
        "training_executed": False,
        "runner_dispatch_permitted": False,
        "training_backend_available": False,
    }


def ml_train_inspect_metrics(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    payload = json.loads(path.read_text(encoding="utf-8"))
    metrics = payload.get("metrics", payload)
    required = [str(item) for item in arguments.get("required_metrics") or []]
    missing = [name for name in required if name not in metrics]
    non_numeric = [name for name, value in metrics.items() if not isinstance(value, int | float)]
    return {
        "status": "ok" if not missing and not non_numeric else "invalid",
        "path": str(path),
        "metric_count": len(metrics),
        "missing": missing,
        "non_numeric": non_numeric,
        "metrics": metrics,
    }


def ml_train_checkpoint_summary(arguments: JsonDict) -> JsonDict:
    checkpoint_dir = Path(str(arguments["checkpoint_dir"])).resolve()
    pattern = str(arguments.get("glob") or "*")
    files = [
        {"path": str(path), "name": path.name, "size": path.stat().st_size}
        for path in sorted(checkpoint_dir.glob(pattern))
        if path.is_file()
    ]
    return {
        "status": "ok",
        "checkpoint_dir": str(checkpoint_dir),
        "file_count": len(files),
        "files": files,
    }
