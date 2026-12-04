from __future__ import annotations

import contextlib
import hashlib
import json
import os
import posixpath
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chem_compute_core.execution_mode import ExecutionMode, active_execution_mode
from chem_compute_core.project_runtime_ports import (
    record_project_execution,
    run_remote_process,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)
from chem_compute_core.runtime_support import (
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROFILE_ID,
    JsonDict,
    ToolSpec,
    declared_ssh_hosts,
    normalize_remote_target,
    object_schema,
    optional_string,
    quote_linux,
    quote_linux_args,
)

from chem_compute_ml.mlip_comparison import (
    _tie_aware_ranks as _tie_aware_ranks,
)
from chem_compute_ml.mlip_comparison import (
    mlip_compare_model_agreement as mlip_compare_model_agreement,
)
from chem_compute_ml.mlip_model_selection import (
    EVIDENCE_BOUNDARY as EVIDENCE_BOUNDARY,
)
from chem_compute_ml.mlip_model_selection import (
    MODEL_DEFAULTS as MODEL_DEFAULTS,
)
from chem_compute_ml.mlip_model_selection import (
    REMOTE_RUNTIME_ROOT as REMOTE_RUNTIME_ROOT,
)
from chem_compute_ml.mlip_model_selection import (
    WEIGHTS as WEIGHTS,
)
from chem_compute_ml.mlip_model_selection import (
    _normalize_model as _normalize_model,
)
from chem_compute_ml.mlip_model_selection import (
    _select_model_from_task as _select_model_from_task,
)
from chem_compute_ml.mlip_model_selection import (
    _select_weight as _select_weight,
)
from chem_compute_ml.mlip_model_selection import (
    _selection_payload as _selection_payload,
)
from chem_compute_ml.mlip_model_selection import (
    mlip_select_model_weight as mlip_select_model_weight,
)

REMOTE_PROJECT_ROOT = os.environ.get("CHEM_REMOTE_PROJECT_ROOT", "").strip()
REMOTE_MLIP_ROOT = os.environ.get(
    "CHEM_MLIP_REMOTE_ROOT", f"{REMOTE_RUNTIME_ROOT}/runs" if REMOTE_RUNTIME_ROOT else ""
).strip()
MODEL_PYTHONS = {
    "chgnet": f"{REMOTE_RUNTIME_ROOT}/envs/chgnet-0.4.2/bin/python",
    "sevennet": f"{REMOTE_RUNTIME_ROOT}/envs/sevennet-0.12.1/bin/python",
    "mattersim": f"{REMOTE_RUNTIME_ROOT}/envs/mattersim-1.2.3/bin/python",
    "mace": os.environ.get("CHEM_MLIP_MACE_PYTHON", f"{REMOTE_RUNTIME_ROOT}/envs/mace/bin/python"),
    "matgl": os.environ.get(
        "CHEM_MLIP_MATGL_PYTHON", f"{REMOTE_RUNTIME_ROOT}/envs/matgl/bin/python"
    ),
}


def tools() -> list[ToolSpec]:
    specifications = [
        ToolSpec(
            name="mlip_runtime_profile",
            description="Report the configured MLIP runtime profile, model registry, and optional live probe.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "live_probe": {"type": "boolean"},
                    "load_models": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "dry_run": {"type": "boolean"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "task_id": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                }
            ),
            handler=mlip_runtime_profile,
        ),
        ToolSpec(
            name="mlip_select_model_weight",
            description=(
                "Select an MLIP model and exact weight. execution_site=local uses the installed catalog "
                "and composition/state/reference routing; remote keeps the configured cluster registry. "
                "Explicit model and weight_ref override automatic task selection."
            ),
            input_schema=object_schema(
                {
                    "task": {"type": "string"},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "preference": {
                        "type": "string",
                        "enum": ["best", "fast", "compatibility", "cross_model"],
                    },
                }
            ),
            handler=mlip_select_model_weight,
        ),
        ToolSpec(
            name="mlip_score_structure",
            description="Run CPU MLIP scoring on the configured target, or in an isolated installed environment with execution_site=local. Local all_frames scores and ranks conformers with one model load.",
            input_schema=object_schema(
                {
                    "structure": {"type": "string"},
                    "target": {"type": "string"},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "task": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 1200},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["structure"],
            ),
            handler=mlip_score_structure,
        ),
        ToolSpec(
            name="mlip_relax_short",
            description="Run a bounded CPU MLIP relaxation on the configured target or execution_site=local; local output is an exclusively created extxyz file.",
            input_schema=object_schema(
                {
                    "structure": {"type": "string"},
                    "output": {"type": "string"},
                    "target": {"type": "string"},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "task": {"type": "string"},
                    "steps": {"type": "integer", "minimum": 0, "maximum": 50},
                    "fmax": {"type": "number", "minimum": 0.001, "maximum": 1.0},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 1800},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["structure", "output"],
            ),
            handler=mlip_relax_short,
        ),
        ToolSpec(
            name="mlip_prepare_batch_manifest",
            description="Create a remote batch manifest for CPU-only MLIP scoring/short relaxation.",
            input_schema=object_schema(
                {
                    "structures": {"type": "array", "items": {"type": "string"}},
                    "manifest_path": {"type": "string"},
                    "target": {"type": "string"},
                    "operation": {"type": "string", "enum": ["score", "relax_short"]},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "task": {"type": "string"},
                    "steps": {"type": "integer", "minimum": 0, "maximum": 50},
                    "fmax": {"type": "number", "minimum": 0.001, "maximum": 1.0},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["structures", "manifest_path"],
            ),
            handler=mlip_prepare_batch_manifest,
        ),
        ToolSpec(
            name="mlip_submit_batch",
            description=(
                "Create and execute a CPU-only MLIP batch in one call when structures are supplied. "
                "Omit structures to resume a prepared manifest. Runs on the configured target without Slurm."
            ),
            input_schema=object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "structures": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                    "operation": {"type": "string", "enum": ["score", "relax_short"]},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "task": {"type": "string"},
                    "steps": {"type": "integer", "minimum": 0, "maximum": 50},
                    "fmax": {"type": "number", "minimum": 0.001, "maximum": 1.0},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "dry_run": {"type": "boolean"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "task_id": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["manifest_path"],
            ),
            handler=mlip_submit_batch,
        ),
        ToolSpec(
            name="mlip_batch_status",
            description="Read MLIP batch manifest/result status from the configured target.",
            input_schema=object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "dry_run": {"type": "boolean"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "task_id": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["manifest_path"],
            ),
            handler=mlip_batch_status,
        ),
        ToolSpec(
            name="mlip_collect_batch_results",
            description="Collect MLIP batch JSONL results from the configured target as a structured summary.",
            input_schema=object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "dry_run": {"type": "boolean"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "task_id": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["manifest_path"],
            ),
            handler=mlip_collect_batch_results,
        ),
        ToolSpec(
            name="mlip_compare_model_agreement",
            description="Compare per-model relative energies, tie-aware ranks, consensus ranks and Top-K unions. Each result row must carry comparison_group identifying a shared substrate/composition/intermediate comparison.",
            input_schema=object_schema(
                {
                    "result_rows": {"type": "array", "items": {"type": "object"}},
                    "tie_tolerance_ev": {"type": "number", "minimum": 0, "maximum": 1},
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 128},
                },
                required=["result_rows"],
            ),
            handler=mlip_compare_model_agreement,
        ),
    ]
    from chem_compute_ml.local_runtime import LOCAL_FIELDS

    for specification in specifications:
        if specification.name in {
            "mlip_runtime_profile",
            "mlip_select_model_weight",
            "mlip_score_structure",
            "mlip_relax_short",
        }:
            specification.input_schema["properties"].update(LOCAL_FIELDS)
    return specifications


def mlip_runtime_profile(arguments: JsonDict) -> JsonDict:
    if arguments.get("execution_site") == "local":
        from chem_compute_ml.local_runtime import local_profile

        return local_profile()
    profile = {
        "status": "ok"
        if REMOTE_RUNTIME_ROOT
        and (optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET)
        else "needs_configuration",
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET or None,
        "runtime_root": REMOTE_RUNTIME_ROOT,
        "defaults": MODEL_DEFAULTS,
        "python_runtimes": MODEL_PYTHONS if REMOTE_RUNTIME_ROOT else {},
        "weights": WEIGHTS if REMOTE_RUNTIME_ROOT else {},
        "batch_mode": "remote CPU process, no Slurm submission",
        "evidence_boundary": EVIDENCE_BOUNDARY,
        "can_promote_to_success": False,
    }
    if not arguments.get("live_probe"):
        return profile
    remote_command = "bash -lc " + quote_linux(
        f"MLIP_RUNTIME_ROOT={quote_linux(REMOTE_RUNTIME_ROOT)} "
        # Run with a runtime env Python: the script's `env python3` shebang can resolve
        # to an old system interpreter (e.g. 3.6) that lacks importlib.metadata.
        f"{quote_linux(MODEL_PYTHONS['chgnet'])} "
        f"{quote_linux(REMOTE_RUNTIME_ROOT + '/scripts/mlip_probe.py')}"
        + (" --load-models" if arguments.get("load_models") else "")
    )
    live = _run_mlip_remote_command(
        arguments=arguments,
        remote_command=remote_command,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=240, minimum=1, maximum=600
        ),
        tool_id="mlip_probe",
        side_effect_level="P3_remote_read",
        selection=None,
    )
    if live["status"] != "ok":
        live["profile"] = profile
        return live
    profile["live_probe"] = live["result"]
    profile["remote_execution"] = live["remote_execution"]
    return profile


def mlip_score_structure(arguments: JsonDict) -> JsonDict:
    if arguments.get("execution_site") == "local":
        from chem_compute_ml.local_runtime import local_inference

        return local_inference(arguments)
    selection = mlip_select_model_weight(arguments)
    if selection["status"] != "ok":
        return selection
    script = f"{REMOTE_RUNTIME_ROOT}/scripts/mlip_score_dispatch.py"
    remote_args = [
        MODEL_PYTHONS[selection["model"]],
        script,
        str(arguments["structure"]),
        "--model",
        selection["model"],
        "--model-ref",
        selection["weight_ref"],
    ]
    return _run_mlip_remote_tool(
        arguments=arguments,
        command_args=remote_args,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=600, minimum=1, maximum=1200
        ),
        tool_id="mlip_score_structure",
        side_effect_level="P3_remote_read",
        selection=selection,
    )


def mlip_relax_short(arguments: JsonDict) -> JsonDict:
    if arguments.get("execution_site") == "local":
        from chem_compute_ml.local_runtime import local_inference

        return local_inference(arguments, relax=True)
    selection = mlip_select_model_weight(arguments)
    if selection["status"] != "ok":
        return selection
    script = (
        f"{REMOTE_RUNTIME_ROOT}/scripts/mlip_relax_dispatch.py"
        if selection["model"] in {"mace", "matgl"}
        else f"{REMOTE_RUNTIME_ROOT}/scripts/mlip_relax_short.py"
    )
    steps = _bounded_int(arguments.get("steps"), default=20, minimum=0, maximum=50)
    fmax = _bounded_float(arguments.get("fmax"), default=0.08, minimum=0.001, maximum=1.0)
    remote_args = [
        MODEL_PYTHONS[selection["model"]],
        script,
        str(arguments["structure"]),
        "--model",
        selection["model"],
        "--model-ref",
        selection["weight_ref"],
        "--steps",
        str(steps),
        "--fmax",
        str(fmax),
    ]
    if optional_string(arguments.get("output")):
        remote_args.extend(["--output", str(arguments["output"])])
    return _run_mlip_remote_tool(
        arguments=arguments,
        command_args=remote_args,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=900, minimum=1, maximum=1800
        ),
        tool_id="mlip_relax_short",
        side_effect_level="P4_remote_file_write",
        selection=selection,
    )


def _mlip_batch_manifest(arguments: JsonDict, selection: JsonDict) -> JsonDict:
    structures = [str(item) for item in arguments.get("structures") or []]
    manifest_path = str(arguments["manifest_path"])
    return {
        "schema_version": "chem_mlip_batch_manifest.v1",
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "operation": str(arguments.get("operation") or "score"),
        "model": selection["model"],
        "weight_ref": selection["weight_ref"],
        "task": optional_string(arguments.get("task")),
        "structures": structures,
        "steps": _bounded_int(arguments.get("steps"), default=20, minimum=0, maximum=50),
        "fmax": _bounded_float(arguments.get("fmax"), default=0.08, minimum=0.001, maximum=1.0),
        "results_path": manifest_path + ".results.jsonl",
        "summary_path": manifest_path + ".summary.json",
        "evidence_boundary": EVIDENCE_BOUNDARY,
    }


def _mlip_batch_manifest_script(manifest_path: str, manifest: JsonDict, *, new: bool) -> str:
    contents = json.dumps(manifest, indent=2, sort_keys=True)
    write = (
        "with path.open('x', encoding='utf-8') as stream: stream.write(contents)"
        if new
        else "path.write_text(contents, encoding='utf-8')"
    )
    return "\n".join(
        [
            "set -euo pipefail",
            f"mkdir -p {quote_linux(str(Path(manifest_path).parent))}",
            "python3 - <<'PY'",
            "import json, pathlib",
            f"path = pathlib.Path({manifest_path!r})",
            f"contents = {contents!r}",
            write,
            "payload = json.loads(contents)",
            "print(json.dumps({'status':'ok','manifest_path':str(path),'task_count':len(payload['structures']),'summary_path':payload['summary_path'],'results_path':payload['results_path']}))",
            "PY",
        ]
    )


def mlip_prepare_batch_manifest(arguments: JsonDict) -> JsonDict:
    selection = mlip_select_model_weight(arguments)
    if selection["status"] != "ok":
        return selection
    manifest = _mlip_batch_manifest(arguments, selection)
    manifest_path = str(arguments["manifest_path"])
    path_check = _validate_mlip_paths([manifest_path, *manifest["structures"]])
    if path_check:
        return path_check
    script = _mlip_batch_manifest_script(manifest_path, manifest, new=False)
    return _run_mlip_remote_shell_script(
        arguments=arguments,
        script=script,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=120, minimum=1, maximum=300
        ),
        tool_id="mlip_prepare_batch_manifest",
        side_effect_level="P4_remote_file_write",
        selection=selection,
    )


def mlip_submit_batch(arguments: JsonDict) -> JsonDict:
    manifest_path = str(arguments["manifest_path"])
    selection = None
    manifest = None
    preparation_script = ""
    if "structures" in arguments:
        if not arguments.get("structures"):
            return {"status": "blocked", "blockers": ["mlip_batch_structures_required"]}
        selection = mlip_select_model_weight(arguments)
        if selection["status"] != "ok":
            return selection
        manifest = _mlip_batch_manifest(arguments, selection)
        preparation_script = _mlip_batch_manifest_script(manifest_path, manifest, new=True)
    script = "\n".join(
        [
            "set -euo pipefail",
            preparation_script,
            "model=$(python3 - <<'PY'",
            "import json",
            f"payload=json.load(open({manifest_path!r}, encoding='utf-8'))",
            "print(payload.get('model',''))",
            "PY",
            ")",
            'case "$model" in',
            f"  chgnet) py={quote_linux(MODEL_PYTHONS['chgnet'])}; env_prefix='' ;;",
            f"  sevennet) py={quote_linux(MODEL_PYTHONS['sevennet'])}; env_prefix='' ;;",
            f"  mattersim) py={quote_linux(MODEL_PYTHONS['mattersim'])}; env_prefix='' ;;",
            f"  mace) py={quote_linux(MODEL_PYTHONS['mace'])}; env_prefix='' ;;",
            f"  matgl) py={quote_linux(MODEL_PYTHONS['matgl'])}; env_prefix='LD_LIBRARY_PATH=/opt/pub/toolkits/anaconda3/lib' ;;",
            '  *) echo "{\\"status\\":\\"failed\\",\\"failure_class\\":\\"unknown_model_in_manifest\\"}"; exit 2 ;;',
            "esac",
            f'$env_prefix "$py" {quote_linux(REMOTE_RUNTIME_ROOT + "/scripts/mlip_batch.py")} run {quote_linux(manifest_path)}',
        ]
    )
    result = _run_mlip_remote_shell_script(
        arguments=arguments,
        script=script,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=3600, minimum=1, maximum=7200
        ),
        tool_id="mlip_submit_batch",
        side_effect_level="P4_remote_file_write",
        selection=selection,
    )
    if manifest is not None:
        result.update(
            {
                "manifest_path": manifest_path,
                "manifest_sha256": hashlib.sha256(
                    json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")
                ).hexdigest(),
                "task_count": len(manifest["structures"]),
            }
        )
    return result


def mlip_batch_status(arguments: JsonDict) -> JsonDict:
    remote_args = [
        f"{REMOTE_RUNTIME_ROOT}/scripts/mlip_batch.py",
        "status",
        str(arguments["manifest_path"]),
    ]
    return _run_mlip_remote_tool(
        arguments=arguments,
        command_args=remote_args,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=120, minimum=1, maximum=300
        ),
        tool_id="mlip_batch_status",
        side_effect_level="P3_remote_read",
        selection=None,
    )


def mlip_collect_batch_results(arguments: JsonDict) -> JsonDict:
    remote_args = [
        f"{REMOTE_RUNTIME_ROOT}/scripts/mlip_batch.py",
        "collect",
        str(arguments["manifest_path"]),
    ]
    return _run_mlip_remote_tool(
        arguments=arguments,
        command_args=remote_args,
        timeout_seconds=_bounded_int(
            arguments.get("timeout_seconds"), default=120, minimum=1, maximum=300
        ),
        tool_id="mlip_collect_batch_results",
        side_effect_level="P3_remote_read",
        selection=None,
    )


def project_batch_receipt(
    job_context: JsonDict,
    *,
    execution_performed: bool,
    blockers: list[Any],
    manifest_path: str | None = None,
) -> JsonDict:
    """One completion rule shared by both project application adapters."""
    batch = job_context.get("result")
    batch = batch if isinstance(batch, dict) else {}
    summary = {
        key: job_context.get(key, batch.get(key))
        for key in (
            "manifest_path",
            "manifest_sha256",
            "task_count",
            "summary_path",
            "results_path",
            "status_counts",
            "model",
            "operation",
        )
        if key in job_context or key in batch
    }
    if manifest_path is not None:
        summary["remote_manifest_path"] = summary.get("manifest_path")
        summary["manifest_path"] = manifest_path
    counts = batch.get("status_counts") or {}
    remote_execution = job_context.get("remote_execution")
    completed = bool(
        execution_performed
        and isinstance(remote_execution, dict)
        and remote_execution.get("status") == "completed"
        and batch.get("status") in {"completed", "ok"}
        and not (blockers or batch.get("blockers"))
        and not any(batch.get(key) for key in ("failed", "unknown", "errors"))
        and isinstance(counts, dict)
        and not any(
            count
            for state, count in counts.items()
            if str(state).lower() in {"failed", "error", "unknown", "blocked"}
        )
    )
    return {"result_summary": summary, "mlip_batch_completed": completed}


def _bounded_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _bounded_float(value: Any, *, default: float, minimum: float, maximum: float) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _validate_mlip_authorization(
    arguments: JsonDict, *, action: str, remote_paths: list[str] | None = None
) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        return {
            "status": "denied",
            "mode": "inline",
            "action": action,
            "blockers": ["authorization_ticket_path_required"],
        }
    project_lease_path = optional_string(arguments.get("project_lease_path"))
    project_operation = optional_string(arguments.get("project_operation"))
    if project_lease_path and project_operation:
        return validate_project_lease_scope(
            arguments,
            target=optional_string(arguments.get("target")),
            engine="ml",
            operation=project_operation,
            remote_paths=remote_paths or [],
            resources=(
                arguments.get("resources") if isinstance(arguments.get("resources"), dict) else None
            ),
        )
    if ticket_path:
        path = Path(ticket_path).resolve()
        if path.exists():
            checked = validate_authorization_ticket_scope(
                ticket_path=str(path),
                command_candidates=[action, "mlip", "python3"],
                target=optional_string(arguments.get("target")),
                remote_paths=remote_paths or [],
            )
            checked["action"] = action
            return checked
    return {"status": "missing", "action": action}


def _mlip_authorization_block(
    arguments: JsonDict, *, action: str, side_effect_level: str, remote_paths: list[str]
) -> JsonDict | None:
    mode = active_execution_mode()
    if mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE} and (
        side_effect_level == "P3_remote_read"
        or (action == "mlip_relax_short" and side_effect_level == "P4_remote_file_write")
    ):
        return None
    authorization = _validate_mlip_authorization(
        arguments, action=action, remote_paths=remote_paths
    )
    if authorization.get("status") == "authorized":
        return None
    return {
        "status": "BLOCK",
        "failure_class": "authorization_required",
        "blockers": ["authorization_ticket_required"],
        "authorization": authorization,
        "tool_id": action,
        "side_effect_level": side_effect_level,
        "evidence_boundary": EVIDENCE_BOUNDARY,
        "can_promote_to_success": False,
    }


def _run_mlip_remote_tool(
    *,
    arguments: JsonDict,
    command_args: list[str],
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
    selection: JsonDict | None,
) -> JsonDict:
    command_args = ["env", f"MLIP_RUNTIME_ROOT={REMOTE_RUNTIME_ROOT}", *command_args]
    if (
        selection
        and selection.get("model") == "matgl"
        and (library_path := os.environ.get("CHEM_MLIP_MATGL_LIBRARY_PATH"))
    ):
        command_args = [
            "env",
            f"LD_LIBRARY_PATH={library_path}",
            *command_args,
        ]
    remote_command = "bash -lc " + quote_linux(
        "set -euo pipefail; "
        + (
            f"test ! -e {quote_linux(str(arguments['output']))}; "
            if tool_id == "mlip_relax_short" and optional_string(arguments.get("output"))
            else ""
        )
        + f"cd {quote_linux(REMOTE_MLIP_ROOT)} && "
        + quote_linux_args(command_args)
    )
    return _run_mlip_remote_command(
        arguments=arguments,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        side_effect_level=side_effect_level,
        selection=selection,
    )


def _run_mlip_remote_shell_script(
    *,
    arguments: JsonDict,
    script: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
    selection: JsonDict | None,
) -> JsonDict:
    remote_command = "bash -lc " + quote_linux(
        f"set -euo pipefail; cd {quote_linux(REMOTE_MLIP_ROOT)}; " + script
    )
    return _run_mlip_remote_command(
        arguments=arguments,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        side_effect_level=side_effect_level,
        selection=selection,
    )


def _run_mlip_remote_command(
    *,
    arguments: JsonDict,
    remote_command: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
    selection: JsonDict | None,
) -> JsonDict:
    mode = active_execution_mode()
    if not REMOTE_RUNTIME_ROOT.startswith("/") or not REMOTE_MLIP_ROOT.startswith("/"):
        return {
            "status": "BLOCK",
            "failure_class": "remote_runtime_not_configured",
            "blockers": ["configure_CHEM_MLIP_RUNTIME_ROOT_and_CHEM_MLIP_REMOTE_ROOT"],
        }
    remote_paths = _mlip_requested_paths(arguments)
    path_check = _validate_mlip_paths(remote_paths)
    guard_lines = [
        "set -euo pipefail",
        f"root=$(readlink -f -- {quote_linux(REMOTE_MLIP_ROOT)})",
    ]
    for path in remote_paths:
        guard_lines.extend(
            [
                f"resolved=$(readlink -m -- {quote_linux(path)})",
                '[ "$resolved" = "$root" ] || case "$resolved" in "$root"/*) ;; *) echo REMOTE_PATH_OUTSIDE_ROOT >&2; exit 64;; esac',
            ]
        )
    guard_lines.append(f"cd {quote_linux(REMOTE_MLIP_ROOT)}")
    guarded_command = "bash -lc " + quote_linux("; ".join(guard_lines) + "; " + remote_command)
    if path_check:
        path_check.update(
            {
                "tool_id": tool_id,
                "side_effect_level": side_effect_level,
                "command_preview": guarded_command,
                "selection": selection,
                "evidence_boundary": EVIDENCE_BOUNDARY,
                "can_promote_to_success": False,
            }
        )
        return path_check
    project_record_args = None
    if arguments.get("project_lease_path") and arguments.get("project_operation"):
        authorization = _validate_mlip_authorization(
            arguments, action=tool_id, remote_paths=remote_paths
        )
        if authorization.get("status") != "authorized":
            return {
                "status": "BLOCK",
                "failure_class": "authorization_required",
                "blockers": list(authorization.get("blockers") or ["project_lease_required"]),
                "authorization": authorization,
                "tool_id": tool_id,
                "side_effect_level": side_effect_level,
                "command_preview": guarded_command,
                "selection": selection,
                "evidence_boundary": EVIDENCE_BOUNDARY,
                "can_promote_to_success": False,
            }
        project_record_args = {
            "project_lease_path": authorization.get("lease_path"),
            "lease_id": authorization.get("lease_id"),
            "project_root": arguments.get("project_root"),
            "run_id": str(arguments.get("run_id") or f"{tool_id}.{uuid.uuid4().hex}"),
            "operation": str(arguments["project_operation"]),
            "action": tool_id,
            "engine": "ml",
            "target": normalize_remote_target(optional_string(arguments.get("target"))),
            "task_path": remote_paths[0] if remote_paths else None,
            "remote_paths": remote_paths,
            "resources": dict(arguments.get("resources") or {}),
        }
    if mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        assist_check = _validate_assist_remote_score_request(
            arguments=arguments,
            tool_id=tool_id,
            side_effect_level=side_effect_level,
            project_authorized=project_record_args is not None,
        )
        if assist_check:
            assist_check.update(
                {
                    "command_preview": guarded_command,
                    "selection": selection,
                    "evidence_boundary": EVIDENCE_BOUNDARY,
                    "can_promote_to_success": False,
                }
            )
            return assist_check
    if arguments.get("dry_run"):
        return {
            "status": "dry_run",
            "tool_id": tool_id,
            "target": normalize_remote_target(optional_string(arguments.get("target"))),
            "command_preview": guarded_command,
            "timeout_seconds": timeout_seconds,
            "side_effect_level": side_effect_level,
            "remote_execution": None,
            "selection": selection,
            "evidence_boundary": EVIDENCE_BOUNDARY,
            "can_promote_to_success": False,
        }
    block = _mlip_authorization_block(
        arguments, action=tool_id, side_effect_level=side_effect_level, remote_paths=remote_paths
    )
    if block:
        block["command_preview"] = guarded_command
        block["target"] = normalize_remote_target(optional_string(arguments.get("target")))
        block["selection"] = selection
        return block
    if project_record_args is not None:
        started = record_project_execution(
            {**project_record_args, "event": "started", "status": "started"}
        )
        if started.get("status") != "ok":
            return {
                "status": "BLOCK",
                "failure_class": "authorization_required",
                "blockers": list(started.get("blockers") or ["project_lease_required"]),
                "authorization": started,
                "tool_id": tool_id,
                "side_effect_level": side_effect_level,
                "command_preview": guarded_command,
                "selection": selection,
                "evidence_boundary": EVIDENCE_BOUNDARY,
                "can_promote_to_success": False,
            }
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command=guarded_command,
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        side_effect_level=side_effect_level,
    )
    wrapped = _wrap_remote_result(result, selection)
    if project_record_args is not None:
        status = str(result.get("status") or "failed")
        wrapped["execution_record"] = record_project_execution(
            {
                **project_record_args,
                "event": "completed" if status == "completed" else "failed",
                "status": status,
                "result_summary": status,
            }
        )
    return wrapped


def _validate_assist_remote_score_request(
    *,
    arguments: JsonDict,
    tool_id: str,
    side_effect_level: str,
    project_authorized: bool = False,
) -> JsonDict | None:
    # Read-only remote operations (runtime probe, scoring) are daily inspection,
    # not research-governed work; only the target scope is checked here.
    if side_effect_level == "P3_remote_read":
        allowed_target_error = _validate_assist_remote_target(arguments)
        return allowed_target_error
    if (
        tool_id == "mlip_submit_batch"
        and side_effect_level == "P4_remote_file_write"
        and project_authorized
    ):
        return _validate_assist_remote_target(arguments)
    if tool_id == "mlip_relax_short" and side_effect_level == "P4_remote_file_write":
        allowed_target_error = _validate_assist_remote_target(arguments)
        if allowed_target_error:
            return allowed_target_error
        output = optional_string(arguments.get("output"))
        structure = optional_string(arguments.get("structure"))
        if not output:
            return {
                "status": "BLOCK",
                "failure_class": "mlip_relax_output_required",
                "blockers": ["remote_output_path_required"],
                "tool_id": tool_id,
                "side_effect_level": side_effect_level,
            }
        if structure and posixpath.normpath(structure) == posixpath.normpath(output):
            return {
                "status": "BLOCK",
                "failure_class": "mlip_relax_output_must_differ_from_input",
                "blockers": ["remote_output_must_not_overwrite_input"],
                "tool_id": tool_id,
                "side_effect_level": side_effect_level,
            }
        steps = arguments.get("steps")
        if steps is not None and (
            isinstance(steps, bool) or not isinstance(steps, int) or not 0 <= steps <= 20
        ):
            return {
                "status": "BLOCK",
                "failure_class": "mlip_relax_steps_exceed_assist_limit",
                "blockers": ["assist_relax_steps_must_be_between_0_and_20"],
                "tool_id": tool_id,
                "side_effect_level": side_effect_level,
                "max_steps": 20,
            }
        return None
    return {
        "status": "BLOCK",
        "failure_class": "controlled_mode_required",
        "blockers": ["execution_mode_requires_controlled"],
        "tool_id": tool_id,
        "side_effect_level": side_effect_level,
    }


def _validate_assist_remote_target(arguments: JsonDict) -> JsonDict | None:
    requested_target = optional_string(arguments.get("target"))
    try:
        normalized_target = normalize_remote_target(requested_target)
    except ValueError:
        return {
            "status": "BLOCK",
            "failure_class": "remote_target_not_configured",
            "blockers": ["explicit_remote_target_required"],
        }
    # Allowed: the configured default/profile target, or a Host declared in ~/.ssh/config.
    allowed_targets = set(declared_ssh_hosts())
    for candidate in (REMOTE_DEFAULT_TARGET, REMOTE_PROFILE_ID):
        if optional_string(candidate):
            with contextlib.suppress(ValueError):
                allowed_targets.add(normalize_remote_target(candidate))
    if normalized_target not in allowed_targets:
        return {
            "status": "BLOCK",
            "failure_class": "remote_target_not_allowed_for_assist",
            "blockers": ["assist_remote_target_not_allowed"],
            "target": normalized_target,
            "allowed_targets": sorted(allowed_targets),
        }
    return None


def _wrap_remote_result(result: JsonDict, selection: JsonDict | None) -> JsonDict:
    parsed = _parse_remote_json_result(result)
    return {
        "status": "ok" if result.get("status") == "completed" else "failed",
        "remote_execution": result,
        "selection": selection,
        "result": parsed,
        "evidence_boundary": EVIDENCE_BOUNDARY,
        "can_promote_to_success": False,
    }


def _mlip_requested_paths(arguments: JsonDict) -> list[str]:
    values = []
    for key in ("structure", "output", "manifest_path"):
        value = optional_string(arguments.get(key))
        if value:
            values.append(value)
    values.extend(str(item) for item in arguments.get("structures") or [])
    return list(dict.fromkeys(values))


def _validate_mlip_paths(paths: list[str]) -> JsonDict | None:
    root = posixpath.normpath(REMOTE_MLIP_ROOT)
    for value in paths:
        if (
            "\\" in value
            or not value.startswith("/")
            or any(part in {".", ".."} for part in value.split("/"))
        ):
            return {
                "status": "BLOCK",
                "failure_class": "remote_path_invalid",
                "blockers": ["remote_path_must_be_absolute_posix"],
                "remote_path": value,
            }
        resolved = posixpath.normpath(value)
        if not (resolved == root or resolved.startswith(root + "/")):
            return {
                "status": "BLOCK",
                "failure_class": "remote_path_out_of_scope",
                "blockers": ["remote_path_outside_controlled_mlip_root"],
                "remote_path": value,
                "controlled_root": root,
            }
    return None


def _parse_remote_json_result(result: JsonDict) -> Any:
    stdout = str(result.get("stdout") or "").strip()
    if not stdout:
        return None
    for line in reversed(stdout.splitlines()):
        text = line.strip()
        if not text:
            continue
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            continue
    return {"raw_stdout_tail": stdout[-4000:]}
