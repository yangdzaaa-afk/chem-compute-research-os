"""Read-only daily preparation of fixed local training inputs."""

from __future__ import annotations

import json

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ml.training_manifest import (
    MlTrainingManifestRequest,
    compile_ml_training_manifest,
)
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from servers.authorization import AuthorizationTicketRootPolicyError, resolve_project_root
from servers.ml_data import _check_dataset_paths, _dataset_schema


def _schema():
    schema = _dataset_schema("request", MlTrainingManifestRequest)
    schema["properties"]["expected_manifest_sha256"] = {
        "type": "string",
        "pattern": "^[0-9a-f]{64}$",
    }
    return schema


def tools():
    return [
        ToolSpec(
            name="ml_train_prepare_training_manifest",
            description=(
                "Build a versioned local training manifest from complete training_preparation, "
                "explicit parameters, finite_float64 value_encoding and data_limits. Revalidate "
                "frozen CSV provenance/groups and budgets, consume only fixed train/validation "
                "partitions, withhold all other partition values. Return manifest, summary, SHA-256 "
                "and replay_request; expected_manifest_sha256 rejects drift on replay. Daily modes "
                "only, project paths checked before domain reads. No file writes, model loading, "
                "training, dispatch or qualification. Original sources must remain available."
            ),
            input_schema=_schema(),
            handler=ml_train_prepare_training_manifest,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def ml_train_prepare_training_manifest(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.training-manifest-operation.v1",
            "execution_mode": mode.value,
            "side_effects_executed": False,
            "training_executed": False,
            "runner_dispatch_permitted": False,
            "qualification_ceiling": "engineering_validation",
            "readback_attempted": attempted,
            "readback_performed": None if attempted else False,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_training_manifest_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("training manifest request schema is invalid")
        project = resolve_project_root(payload["project_root"])
        preparation = payload["request"]["training_preparation"]
        preview = preparation["input_preview"]
        if preview["execution_mode"] != mode.value:
            raise ValueError("training preparation mode must match active daily mode")
        _check_dataset_paths(
            project, {row["source_path"] for row in preview["dataset_snapshot"]["source_hashes"]}
        )
        attempted = True
        request = MlTrainingManifestRequest.model_validate_json(
            json.dumps(payload["request"], allow_nan=False)
        )
        manifest = compile_ml_training_manifest(request).model_dump(mode="json")
        digest = sha(manifest)
        if payload.get("expected_manifest_sha256", digest) != digest:
            raise ValueError("saved training manifest differs from revalidated preparation")
        snapshot = request.training_preparation.input_preview.dataset_snapshot
        counts = {item.split_name: item.row_count for item in snapshot.split_refs}
        return result(
            status="ok",
            blockers=[],
            readback_performed=True,
            manifest=manifest,
            manifest_sha256=digest,
            data_summary={
                "dataset_ref": snapshot.dataset_id,
                "feature_columns": list(snapshot.feature_recipe.feature_columns),
                "target_column": snapshot.feature_recipe.target_column,
                "group_columns": list(snapshot.group_columns),
                "train_rows": counts["train"],
                "validation_rows": counts["validation"],
                "excluded_splits": {
                    k: v for k, v in counts.items() if k not in {"train", "validation"}
                },
            },
            replay_request={**payload, "expected_manifest_sha256": digest},
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return result(status="BLOCK", blockers=[str(exc)])
