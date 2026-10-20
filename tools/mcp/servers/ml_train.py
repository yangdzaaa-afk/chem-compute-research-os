from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import B_DRIVE_MAIN_PYTHON, JsonDict, ToolSpec, object_schema, run_process

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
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
            description="Create a lightweight training run manifest JSON.",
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


def ml_train_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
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
    return {"status": "ok", "manifest_path": str(output_path), "manifest": manifest}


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
