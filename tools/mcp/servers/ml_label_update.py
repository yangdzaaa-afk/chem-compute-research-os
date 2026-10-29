"""Daily project-scoped adapter for label preparation and recoverable publication."""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from pydantic import ValidationError

from chem_compute_ml import (
    MlDatasetUpdatePlan,
    MlDatasetUpdateRequest,
    materialize_ml_dataset_update,
    prepare_ml_dataset_update,
)
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_data import _check_dataset_paths, _dataset_schema


def tools() -> list[ToolSpec]:
    apply_schema = _dataset_schema("plan", MlDatasetUpdatePlan)
    apply_schema["properties"]["expected_plan_sha256"] = {
        "type": "string",
        "pattern": "^[0-9a-f]{64}$",
    }
    apply_schema["required"].append("expected_plan_sha256")
    return [
        ToolSpec(
            name="ml_data_prepare_label_update",
            description=(
                "Revalidate a project-local electrochemical parent CSV and derive a complete "
                "label-update plan/hash without writing. Save the returned JSON and hash for "
                "explicit materialization/recovery. Daily assist/reproducible only; no training."
            ),
            input_schema=_dataset_schema("request", MlDatasetUpdateRequest),
            handler=ml_data_prepare_label_update,
            annotations=_annotations(read_only=True),
        ),
        ToolSpec(
            name="ml_data_materialize_label_update",
            description=(
                "Consume a saved full plan and expected_plan_sha256, rederive from the parent, "
                "then publish one new project-local CSV or verify an identical complete result. "
                "Never overwrite. May create destination parent directories. Safe to retry the "
                "same plan after errors, including errors after publication. Returns a verified "
                "dataset_update for ml_train_plan_next_round; does not train, collect or dispatch. "
                "Daily assist/reproducible only. A verified result does not distinguish creation "
                "from reuse; side_effects_executed is null after materialization was attempted."
            ),
            input_schema=apply_schema,
            handler=ml_data_materialize_label_update,
            annotations=_annotations(read_only=False),
        ),
    ]


def _annotations(*, read_only: bool) -> dict[str, bool]:
    return {
        "readOnlyHint": read_only,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }


def _snapshot_paths(snapshot: object) -> set[str]:
    if not isinstance(snapshot, dict):
        raise ValueError("label update requires a full dataset snapshot")
    records = snapshot.get("source_hashes")
    if not isinstance(records, list) or not records:
        raise ValueError("label update snapshot requires source_hashes")
    paths = set()
    for record in records:
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("source_path"), str)
            or not record["source_path"].strip()
        ):
            raise ValueError("label update snapshot source_path is invalid")
        paths.add(record["source_path"])
    return paths


def _check_destination(project: Path, value: object) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise AuthorizationTicketRootPolicyError("ml_label_update_destination_invalid")
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(project):
        raise AuthorizationTicketRootPolicyError("ml_label_update_destination_invalid")
    try:
        assert_no_reparse_path(project, path)
    except AuthorizationTicketRootPolicyError as exc:
        raise AuthorizationTicketRootPolicyError("ml_label_update_destination_invalid") from exc
    if not path.resolve().is_relative_to(project) or (path.exists() and not path.is_file()):
        raise AuthorizationTicketRootPolicyError("ml_label_update_destination_invalid")
    return path


def _check_paths(project: Path, payload: object, *, materialize: bool) -> None:
    if not isinstance(payload, dict):
        raise ValueError("label update requires a full JSON object")
    request = payload.get("request") if materialize else payload
    if not isinstance(request, dict):
        raise ValueError("label update requires a full request")
    # Inspect raw JSON before constructing models or calling any CSV reader.
    _check_dataset_paths(project, _snapshot_paths(request.get("base_snapshot")))
    destination = _check_destination(project, request.get("destination"))
    if materialize:
        receipt = payload.get("receipt")
        if not isinstance(receipt, dict):
            raise ValueError("label update requires a full receipt")
        _check_dataset_paths(project, _snapshot_paths(receipt.get("base_snapshot")))
        updated_paths = _snapshot_paths(receipt.get("updated_snapshot"))
        for value in updated_paths:
            _check_destination(project, value)
        if updated_paths != {str(destination)}:
            raise ValueError("updated snapshot must bind the explicit destination")


def ml_data_prepare_label_update(arguments: JsonDict) -> JsonDict:
    return _operation(arguments, materialize=False)


def ml_data_materialize_label_update(arguments: JsonDict) -> JsonDict:
    return _operation(arguments, materialize=True)


def _operation(arguments: JsonDict, *, materialize: bool) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.label-update-operation.v1",
            "operation": "materialize_label_update" if materialize else "prepare_label_update",
            "status": "ok",
            "execution_mode": mode.value,
            # The domain returns a verified receipt, not a reliable creation count.
            # Errors may happen after publication; never infer writes from exists().
            "side_effects_executed": None if attempted else False,
            "side_effect_level": "P1_local_write" if attempted else "P0",
            "materialization_attempted": attempted,
            "publication_status": "not_verified" if attempted else "not_attempted",
            "training_executed": False,
            "runner_dispatch_permitted": False,
            "qualification_ceiling": "fixture_validated_only",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_label_update_daily_mode_required"])
    try:
        root = arguments["project_root"]
        if not isinstance(root, str) or not root.strip():
            raise AuthorizationTicketRootPolicyError("project_root_invalid")
        project = resolve_project_root(root)
        payload = arguments["plan" if materialize else "request"]
        _check_paths(project, payload, materialize=materialize)
        if not materialize:
            request = MlDatasetUpdateRequest.model_validate_json(
                json.dumps(payload, allow_nan=False)
            )
            plan = prepare_ml_dataset_update(request)
            return result(plan=plan.model_dump(mode="json"), plan_sha256=plan.plan_sha256)
        plan = MlDatasetUpdatePlan.model_validate_json(json.dumps(payload, allow_nan=False))
        expected = arguments["expected_plan_sha256"]
        if plan.plan_sha256 != expected:
            raise ValueError("expected dataset update plan hash mismatch")
        attempted = True
        receipt = materialize_ml_dataset_update(plan, expected_plan_sha256=expected)
        return result(
            dataset_update=receipt.model_dump(mode="json"),
            plan_sha256=plan.plan_sha256,
            publication_status="complete_content_verified",
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_label_update_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (KeyError, ValueError, TypeError) as exc:
        return result(
            status="BLOCK", blockers=["ml_label_update_validation_failed"], message=str(exc)[:500]
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_label_update_io_failed"],
            exception_type=type(exc).__name__,
        )
