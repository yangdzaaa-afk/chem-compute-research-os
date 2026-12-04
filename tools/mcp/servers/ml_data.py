from __future__ import annotations

import hashlib
import json
import tempfile
from copy import deepcopy
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.file_output import write_new_text
from chem_compute_ml.dataset_ops import (
    DatasetFreezeRequest,
    DatasetSnapshot,
    freeze_dataset_snapshot,
    validate_frozen_dataset_snapshot,
)
from chem_mcp_shared import (
    B_DRIVE_MAIN_PYTHON,
    JsonDict,
    ToolSpec,
    local_command_path,
    object_schema,
    run_process,
)
from pydantic import BaseModel, ValidationError

from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    from servers.ml_collected_label_update import tools as collected_label_update_tools
    from servers.ml_label_update import tools as label_update_tools

    return [
        *label_update_tools(),
        *collected_label_update_tools(),
        ToolSpec(
            name="ml_data_freeze_dataset",
            description=(
                "Validate a project-local CSV and return its frozen ML dataset snapshot, "
                "including independent group leakage and electrochemical provenance checks. "
                "Read-only; does not save the snapshot, train a model or qualify science."
            ),
            input_schema=_dataset_schema("request", DatasetFreezeRequest),
            handler=ml_data_freeze_dataset,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="ml_data_validate_snapshot",
            description=(
                "Restore a frozen dataset snapshot from JSON, re-read its project-local CSV "
                "and reject content, group or provenance drift. No writes or training."
            ),
            input_schema=_dataset_schema("snapshot", DatasetSnapshot),
            handler=ml_data_validate_snapshot,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="ml_data_profile",
            description="Return audited ML data tooling availability.",
            input_schema=object_schema({}),
            handler=ml_data_profile,
        ),
        ToolSpec(
            name="ml_data_dvc_version",
            description="Run the audited DVC CLI version command.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=ml_data_dvc_version,
        ),
        ToolSpec(
            name="ml_data_dpdata_version",
            description="Probe dpdata version in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=ml_data_dpdata_version,
        ),
        ToolSpec(
            name="ml_data_freeze_manifest",
            description="Create a SHA256 freeze manifest for local dataset files.",
            input_schema=object_schema(
                {
                    "dataset_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "glob": {"type": "string"},
                },
                required=["dataset_path", "output_path"],
            ),
            handler=ml_data_freeze_manifest,
        ),
        ToolSpec(
            name="ml_data_inspect_jsonl_dataset",
            description="Inspect a JSONL dataset for row count, key coverage, and invalid lines.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "required_keys": {"type": "array", "items": {"type": "string"}},
                },
                required=["path"],
            ),
            handler=ml_data_inspect_jsonl_dataset,
        ),
    ]


def _dataset_schema(field: str, model: type[BaseModel]) -> JsonDict:
    return deepcopy(_dataset_schema_template(field, model))


@lru_cache(maxsize=128)
def _dataset_schema_template(field: str, model: type[BaseModel]) -> JsonDict:
    request_schema = model.model_json_schema()
    definitions = request_schema.pop("$defs", {})
    schema = object_schema(
        {
            "project_root": {"type": "string", "minLength": 1},
            field: request_schema,
        },
        required=["project_root", field],
    )
    schema["$defs"] = definitions

    def reject_unknown_fields(value: object) -> None:
        if isinstance(value, dict):
            if value.get("type") == "object" and "properties" in value:
                value["additionalProperties"] = False
            for child in value.values():
                reject_unknown_fields(child)
        elif isinstance(value, list):
            for child in value:
                reject_unknown_fields(child)

    reject_unknown_fields(schema)
    return schema


def _dataset_result(operation: str, **values: object) -> JsonDict:
    return {
        "schema_version": "chem.compute.ml.dataset-operation.v1",
        "operation": operation,
        "status": "ok",
        "side_effects_executed": False,
        "side_effect_level": "P0",
        "qualification_ceiling": "fixture_validated_only",
        **values,
    }


def _check_dataset_paths(project: Path, paths: set[str]) -> None:
    if len(paths) != 1:
        raise ValueError("dataset snapshot must bind exactly one CSV source path")
    for value in paths:
        path = Path(value)
        if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(project):
            raise AuthorizationTicketRootPolicyError("ml_dataset_source_path_invalid")
        try:
            assert_no_reparse_path(project, path)
        except AuthorizationTicketRootPolicyError as exc:
            raise AuthorizationTicketRootPolicyError("ml_dataset_source_path_invalid") from exc
        if not path.is_file() or not path.resolve().is_relative_to(project):
            raise AuthorizationTicketRootPolicyError("ml_dataset_source_path_invalid")


def ml_data_freeze_dataset(arguments: JsonDict) -> JsonDict:
    return _dataset_operation(arguments, operation="freeze")


def ml_data_validate_snapshot(arguments: JsonDict) -> JsonDict:
    return _dataset_operation(arguments, operation="validate_snapshot")


def _dataset_operation(arguments: JsonDict, *, operation: str) -> JsonDict:
    try:
        project = resolve_project_root(arguments["project_root"])
        if operation == "freeze":
            request = DatasetFreezeRequest.model_validate_json(
                json.dumps(arguments["request"], allow_nan=False)
            )
            _check_dataset_paths(project, {request.source_path})
            snapshot = freeze_dataset_snapshot(request)
        else:
            snapshot = DatasetSnapshot.model_validate_json(
                json.dumps(arguments["snapshot"], allow_nan=False)
            )
            _check_dataset_paths(project, {record.source_path for record in snapshot.source_hashes})
            snapshot = validate_frozen_dataset_snapshot(snapshot)
        payload = snapshot.model_dump(mode="json")
        return _dataset_result(
            operation,
            snapshot=payload,
            snapshot_sha256=durable_state_payload_sha256(payload),
            split_spec=snapshot.split_spec,
        )
    except AuthorizationTicketRootPolicyError as exc:
        return _dataset_result(operation, status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return _dataset_result(
            operation,
            status="BLOCK",
            blockers=["ml_dataset_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (ValueError, TypeError) as exc:
        return _dataset_result(
            operation,
            status="BLOCK",
            blockers=["ml_dataset_validation_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return _dataset_result(
            operation,
            status="BLOCK",
            blockers=["ml_dataset_source_read_failed"],
            exception_type=type(exc).__name__,
        )


def ml_data_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "commands": {"dvc": local_command_path("dvc"), "dpdata": local_command_path("dpdata")},
        "libraries": {"dpdata": "main-python", "dvc": "main-python", "mlflow": "main-python"},
    }


def ml_data_dvc_version(arguments: JsonDict) -> JsonDict:
    return run_process(
        command=[local_command_path("dvc"), "--version"],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="dvc",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="DVC version command only",
    )


def ml_data_dpdata_version(arguments: JsonDict) -> JsonDict:
    code = """
import json
import dpdata
print(json.dumps({"dpdata": getattr(dpdata, "__version__", "unknown")}))
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", code],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="dpdata",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="dpdata import/version probe only",
    )


def ml_data_freeze_manifest(arguments: JsonDict) -> JsonDict:
    dataset_path = Path(str(arguments["dataset_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    pattern = str(arguments.get("glob") or "**/*")
    files = [path for path in dataset_path.glob(pattern) if path.is_file()]
    entries = []
    for path in sorted(files):
        entries.append(
            {
                "path": str(path.relative_to(dataset_path)),
                "size": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    manifest = {
        "status": "ok",
        "dataset_path": str(dataset_path),
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "file_count": len(entries),
        "files": entries,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(
        output_path, json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"status": "ok", "manifest_path": str(output_path), "file_count": len(entries)}


def ml_data_inspect_jsonl_dataset(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    required_keys = [str(key) for key in arguments.get("required_keys") or []]
    key_counts: dict[str, int] = {}
    invalid_lines: list[int] = []
    missing_required: dict[str, int] = {key: 0 for key in required_keys}
    row_count = 0
    for index, line in enumerate(
        path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            invalid_lines.append(index)
            continue
        row_count += 1
        if isinstance(row, dict):
            for key in row:
                key_counts[key] = key_counts.get(key, 0) + 1
            for key in required_keys:
                if key not in row:
                    missing_required[key] += 1
    return {
        "status": "ok" if not invalid_lines else "invalid",
        "path": str(path),
        "row_count": row_count,
        "key_counts": key_counts,
        "missing_required": missing_required,
        "invalid_lines": invalid_lines,
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
