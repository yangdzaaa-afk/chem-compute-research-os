from __future__ import annotations

import contextlib
import hashlib
import json
import math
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

REMOTE_RUNTIME_ROOT = os.environ.get("CHEM_MLIP_RUNTIME_ROOT", "").strip()
REMOTE_PROJECT_ROOT = os.environ.get("CHEM_REMOTE_PROJECT_ROOT", "").strip()
REMOTE_MLIP_ROOT = os.environ.get(
    "CHEM_MLIP_REMOTE_ROOT", f"{REMOTE_RUNTIME_ROOT}/runs" if REMOTE_RUNTIME_ROOT else ""
).strip()
EVIDENCE_BOUNDARY = (
    "MLIP prescreen/developer-tool evidence only; never final DFT, product artifact "
    "promotion, accepted scientific result, or claim-release evidence."
)
MODEL_DEFAULTS = {
    "chgnet": "chgnet-r2scan",
    "sevennet": "7net-omni-i12",
    "mattersim": "mattersim-v1.0.0-5M",
    # Keep unverified additions blocked until the new runtime is probed.
    "mace": "mace-mp-0",
    "matgl": "m3gnet-mp-2021.2.8-pes",
}
MODEL_PYTHONS = {
    "chgnet": f"{REMOTE_RUNTIME_ROOT}/envs/chgnet-0.4.2/bin/python",
    "sevennet": f"{REMOTE_RUNTIME_ROOT}/envs/sevennet-0.12.1/bin/python",
    "mattersim": f"{REMOTE_RUNTIME_ROOT}/envs/mattersim-1.2.3/bin/python",
    "mace": os.environ.get("CHEM_MLIP_MACE_PYTHON", f"{REMOTE_RUNTIME_ROOT}/envs/mace/bin/python"),
    "matgl": os.environ.get(
        "CHEM_MLIP_MATGL_PYTHON", f"{REMOTE_RUNTIME_ROOT}/envs/matgl/bin/python"
    ),
}


WEIGHTS: dict[str, dict[str, JsonDict]] = {
    "chgnet": {
        "chgnet-0.2.0": {
            "status": "ready",
            "loader_ref": "0.2.0",
            "source": "CHGNet package pretrained registry",
            "notes": "Earlier MPtrj-pretrained CHGNet checkpoint.",
        },
        "chgnet-0.3.0": {
            "status": "ready",
            "loader_ref": "0.3.0",
            "source": "CHGNet package pretrained registry",
            "notes": "Default MPtrj-pretrained CHGNet checkpoint in CHGNet 0.4.2.",
        },
        "chgnet-r2scan": {
            "status": "ready",
            "loader_ref": "r2scan",
            "source": "CHGNet package pretrained registry",
            "notes": "R2SCAN transfer-learning checkpoint; default CHGNet selection.",
        },
    },
    "sevennet": {
        "7net-0": {
            "status": "ready",
            "path": f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-0/checkpoint_sevennet_0.pth",
            "source": "SevenNet public pretrained registry",
        },
        "7net-0_22may2024": {
            "status": "ready",
            "path": (
                f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-0_22may2024/checkpoint_sevennet_0.pth"
            ),
            "source": "SevenNet public pretrained registry",
        },
        "7net-l3i5": {
            "status": "ready",
            "path": f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-l3i5/checkpoint_l3i5.pth",
            "source": "SevenNet public pretrained registry",
        },
        "7net-mf-0": {
            "status": "ready",
            "path": f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-mf-0/checkpoint_sevennet_mf_0.pth",
            "source": "SevenNet public pretrained registry",
        },
        "7net-mf-ompa": {
            "status": "ready",
            "path": (
                f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-mf-ompa/"
                "checkpoint_sevennet_mf_ompa.pth"
            ),
            "source": "SevenNet public pretrained registry",
        },
        "7net-omat": {
            "status": "ready",
            "path": f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-omat/checkpoint_sevennet_omat.pth",
            "source": "SevenNet public pretrained registry",
        },
        "7net-omni": {
            "status": "ready",
            "path": f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-omni/checkpoint_sevennet_omni.pth",
            "modal_default": "omat24",
            "source": "SevenNet public pretrained registry",
        },
        "7net-omni-i8": {
            "status": "ready",
            "path": (
                f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-omni-i8/"
                "checkpoint_sevennet_omni_i8.pth"
            ),
            "modal_default": "mpa",
            "source": "SevenNet public pretrained registry",
        },
        "7net-omni-i12": {
            "status": "ready",
            "path": (
                f"{REMOTE_RUNTIME_ROOT}/models/sevennet/7net-omni-i12/"
                "checkpoint_sevennet_omni_i12.pth"
            ),
            "modal_default": "mpa",
            "source": "SevenNet public pretrained registry",
            "notes": "Largest installed public SevenNet-Omni checkpoint.",
        },
    },
    "mattersim": {
        "mattersim-v1.0.0-1M": {
            "status": "ready",
            "path": (
                f"{REMOTE_RUNTIME_ROOT}/models/mattersim/mattersim-v1.0.0-1M/"
                "mattersim-v1.0.0-1M.pth"
            ),
            "source": "MatterSim public checkpoint registry",
            "notes": "Lightweight public checkpoint.",
        },
        "mattersim-v1.0.0-5M": {
            "status": "ready",
            "path": (
                f"{REMOTE_RUNTIME_ROOT}/models/mattersim/mattersim-v1.0.0-5M/"
                "mattersim-v1.0.0-5M.pth"
            ),
            "source": "MatterSim public checkpoint registry",
            "notes": "Largest public MatterSim runtime checkpoint currently installed.",
        },
        "mattersim-v1.0.0-35M": {
            "status": "not_public_or_not_supported",
            "source": "MatterSim paper/training-scale reference",
            "notes": "Do not schedule; this is not an installed public runtime checkpoint.",
        },
    },
    "mace": {
        "mace-mp-0": {
            "status": "ready",
            "loader_ref": "MACE-MP-0",
            "package_version": "mace-torch==0.3.16",
            "path": (f"{REMOTE_RUNTIME_ROOT}/models/mace/mace-mp-0/mace-mpa-0-medium.model"),
            "sha256": "75428afe3a1d7d8062e19bcaabd5c433623cabf308242ec9fb493e38604fb638",
            "source": "MACE official foundation-model registry",
            "notes": "Package, checkpoint load, and CPU single-structure smoke verified on yzw-cluster.",
        },
    },
    "matgl": {
        "m3gnet-mp-2021.2.8-pes": {
            "status": "ready",
            "loader_ref": "M3GNet-MP-2021.2.8-PES",
            "package_version": "matgl==1.0.0; dgl==2.4.0",
            "path": f"{REMOTE_RUNTIME_ROOT}/models/matgl/m3gnet-mp-2021.2.8-pes",
            "files_sha256": {
                "model.pt": "d4922ab730f066764d461886903756533841264a4ea633fc2e7d47b0eede4e21",
                "state.pt": "a9aa723705bd1a242ec8749332f137811c4a94e17995a564f8f94a9aca68061b",
                "model.json": "0408617094914af6ad42419ec5a5a61c1940a9326191a660989871c824c857f0",
            },
            "runtime_env": {"LD_LIBRARY_PATH": "/opt/pub/toolkits/anaconda3/lib"},
            "source": "MatGL official pretrained model registry",
            "notes": "Package, DGL loader, checkpoint load, and CPU single-structure smoke verified on yzw-cluster.",
        },
    },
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
        if specification.name in {"mlip_runtime_profile", "mlip_select_model_weight", "mlip_score_structure", "mlip_relax_short"}:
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


def mlip_select_model_weight(arguments: JsonDict) -> JsonDict:
    if arguments.get("execution_site") == "local":
        from chem_compute_ml.local_runtime import local_select

        return local_select(arguments)
    model = optional_string(arguments.get("model"))
    weight_ref = optional_string(arguments.get("weight_ref"))
    task = (optional_string(arguments.get("task")) or "").lower()
    preference = optional_string(arguments.get("preference")) or "best"
    model = _normalize_model(model) if model else _select_model_from_task(task, preference)
    if not weight_ref:
        weight_ref = _select_weight(model, task, preference)
    return _selection_payload(model, weight_ref, task, preference)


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
        result.update({
            "manifest_path": manifest_path,
            "manifest_sha256": hashlib.sha256(
                json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "task_count": len(manifest["structures"]),
        })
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


def project_batch_receipt(job_context: JsonDict, *, execution_performed: bool,
                          blockers: list, manifest_path: str | None = None) -> JsonDict:
    """One completion rule shared by both project application adapters."""
    batch = job_context.get("result")
    batch = batch if isinstance(batch, dict) else {}
    summary = {key: job_context.get(key, batch.get(key)) for key in (
        "manifest_path", "manifest_sha256", "task_count", "summary_path", "results_path",
        "status_counts", "model", "operation",
    ) if key in job_context or key in batch}
    if manifest_path is not None:
        summary["remote_manifest_path"] = summary.get("manifest_path")
        summary["manifest_path"] = manifest_path
    counts = batch.get("status_counts") or {}
    remote_execution = job_context.get("remote_execution")
    completed = bool(execution_performed and isinstance(remote_execution, dict)
        and remote_execution.get("status") == "completed" and batch.get("status") in {"completed", "ok"}
        and not (blockers or batch.get("blockers"))
        and not any(batch.get(key) for key in ("failed", "unknown", "errors"))
        and isinstance(counts, dict) and not any(count for state, count in counts.items()
            if str(state).lower() in {"failed", "error", "unknown", "blocked"}))
    return {"result_summary": summary, "mlip_batch_completed": completed}


def mlip_compare_model_agreement(arguments: JsonDict) -> JsonDict:
    tie_tolerance = arguments.get("tie_tolerance_ev", 1e-6)
    top_k = arguments.get("top_k", 5)
    if (
        isinstance(tie_tolerance, bool)
        or not isinstance(tie_tolerance, int | float)
        or not math.isfinite(tie_tolerance)
        or not 0 <= tie_tolerance <= 1
    ):
        return {
            "status": "blocked",
            "blockers": ["tie_tolerance_ev_must_be_between_0_and_1"],
            "comparison_groups": [],
        }
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 128:
        return {
            "status": "blocked",
            "blockers": ["top_k_must_be_between_1_and_128"],
            "comparison_groups": [],
        }
    rows = [dict(row) for row in arguments.get("result_rows") or []]
    grouped: dict[str, dict[str, dict[str, JsonDict]]] = {}
    unassigned_rows: list[JsonDict] = []
    issues: list[JsonDict] = []
    conflicted_results: set[tuple[str, str, str]] = set()
    for index, row in enumerate(rows):
        group = str(row.get("comparison_group") or "").strip()
        candidate = str(
            row.get("structure") or row.get("input_structure_hash") or ""
        ).strip()
        model = str(row.get("model") or "").strip()
        if not group:
            unassigned_rows.append(
                {"row_index": index, "candidate_id": candidate or None, "reason": "comparison_group_missing"}
            )
            continue
        if not candidate or not model:
            issues.append(
                {
                    "row_index": index,
                    "comparison_group": group,
                    "reason": "candidate_id_or_model_missing",
                }
            )
            continue
        result_key = (group, candidate, model)
        if result_key in conflicted_results:
            continue
        energy = row.get("energy_ev")
        if (
            row.get("status") not in {"executed", "ok"}
            or isinstance(energy, bool)
            or not isinstance(energy, int | float)
            or not math.isfinite(energy)
        ):
            issues.append(
                {
                    "comparison_group": group,
                    "candidate_id": candidate,
                    "model": model,
                    "reason": "result_missing_valid_energy",
                }
            )
            continue
        candidate_rows = grouped.setdefault(group, {}).setdefault(candidate, {})
        if model in candidate_rows:
            if not math.isclose(float(candidate_rows[model]["energy_ev"]), float(energy), abs_tol=1e-12):
                issues.append(
                    {
                        "comparison_group": group,
                        "candidate_id": candidate,
                        "model": model,
                        "reason": "conflicting_duplicate_model_result",
                    }
                )
                del candidate_rows[model]
                conflicted_results.add(result_key)
            continue
        candidate_rows[model] = {
            "energy_ev": float(energy),
            "weight_ref": row.get("model_ref") or row.get("weight_ref"),
        }

    comparisons: list[JsonDict] = []
    for group, candidates in sorted(grouped.items()):
        models = sorted({model for result in candidates.values() for model in result})
        if len(candidates) < 2:
            issues.append(
                {"comparison_group": group, "reason": "fewer_than_two_candidates"}
            )
            continue
        model_results: dict[str, dict[str, JsonDict]] = {}
        top_k_union: dict[str, list[str]] = {}
        for model in models:
            available = {
                candidate: candidate_results[model]
                for candidate, candidate_results in candidates.items()
                if model in candidate_results
            }
            if not available:
                continue
            baseline = min(item["energy_ev"] for item in available.values())
            relative = {candidate: item["energy_ev"] - baseline for candidate, item in available.items()}
            ranks = _tie_aware_ranks(relative, float(tie_tolerance))
            count = len(available)
            model_results[model] = {}
            for candidate in available:
                rank = ranks[candidate]["rank"]
                normalized = (rank - 1.0) / (count - 1) if count > 1 else 0.0
                model_results[model][candidate] = {
                    "energy_ev": available[candidate]["energy_ev"],
                    "relative_energy_ev": relative[candidate],
                    "rank": rank,
                    "rank_min": ranks[candidate]["rank_min"],
                    "rank_max": ranks[candidate]["rank_max"],
                    "is_tied": ranks[candidate]["rank_min"] != ranks[candidate]["rank_max"],
                    "normalized_rank": normalized,
                    "weight_ref": available[candidate]["weight_ref"],
                }
            top_k_union[model] = sorted(
                candidate
                for candidate, values in model_results[model].items()
                if values["rank_min"] <= top_k
            )
        candidate_ids = sorted(candidates)
        consensus_values: dict[str, float] = {}
        candidate_summaries: list[JsonDict] = []
        for candidate in candidate_ids:
            rows_by_model = {
                model: model_results[model][candidate]
                for model in model_results
                if candidate in model_results[model]
            }
            normalized_ranks = [item["normalized_rank"] for item in rows_by_model.values()]
            consensus_values[candidate] = sum(normalized_ranks) / len(normalized_ranks)
            actual_ranks = [item["rank"] for item in rows_by_model.values()]
            candidate_summaries.append(
                {
                    "candidate_id": candidate,
                    "models": rows_by_model,
                    "model_count": len(rows_by_model),
                    "missing_models": sorted(set(models) - set(rows_by_model)),
                    "consensus_mean_normalized_rank": consensus_values[candidate],
                    "model_rank_span": max(actual_ranks) - min(actual_ranks) if actual_ranks else None,
                }
            )
        consensus_rank_data = _tie_aware_ranks(consensus_values, 1e-12)
        for row in candidate_summaries:
            rank_data = consensus_rank_data[row["candidate_id"]]
            row["consensus_rank"] = rank_data["rank"]
            row["consensus_rank_min"] = rank_data["rank_min"]
            row["consensus_rank_max"] = rank_data["rank_max"]
        consensus_top_k = sorted(
            candidate
            for candidate, values in consensus_rank_data.items()
            if values["rank_min"] <= top_k
        )
        comparisons.append(
            {
                "comparison_group": group,
                "candidate_count": len(candidate_ids),
                "expected_models": models,
                "model_comparisons": {
                    model: {
                        "candidate_count": len(model_results[model]),
                        "missing_candidates": sorted(set(candidate_ids) - set(model_results[model])),
                        "ranking": model_results[model],
                        "top_k_candidate_ids_including_boundary_ties": top_k_union[model],
                    }
                    for model in model_results
                },
                "consensus_top_k_candidate_ids_including_boundary_ties": consensus_top_k,
                "top_k": top_k,
                "candidates": candidate_summaries,
            }
        )
    return {
        "status": "ok" if comparisons and not unassigned_rows and not issues else "partial" if comparisons else "blocked",
        "comparison_group_count": len(comparisons),
        "comparisons": comparisons,
        "unassigned_rows": unassigned_rows,
        "issues": issues,
        "ranking_basis": "per-model relative energies within explicit comparison_group; absolute cross-model energy offsets are never compared",
        "tie_tolerance_ev": float(tie_tolerance),
        "top_k": top_k,
        "evidence_boundary": EVIDENCE_BOUNDARY,
        "can_promote_to_success": False,
    }


def _tie_aware_ranks(values: dict[str, float], tolerance: float) -> dict[str, JsonDict]:
    ordered = sorted(values.items(), key=lambda item: (item[1], item[0]))
    result: dict[str, JsonDict] = {}
    index = 0
    while index < len(ordered):
        start = index
        anchor = ordered[index][1]
        while index + 1 < len(ordered) and ordered[index + 1][1] - anchor <= tolerance:
            index += 1
        end = index
        rank_min = float(start + 1)
        rank_max = float(end + 1)
        rank = (rank_min + rank_max) / 2
        for candidate, _ in ordered[start : end + 1]:
            result[candidate] = {"rank": rank, "rank_min": rank_min, "rank_max": rank_max}
        index += 1
    return result


def _normalize_model(model: str) -> str:
    key = model.strip().lower().replace("_", "-")
    aliases = {
        "chg": "chgnet",
        "sevenn": "sevennet",
        "seven-net": "sevennet",
        "matter-sim": "mattersim",
        "mace-mp": "mace",
        "m3gnet": "matgl",
        "mat-gl": "matgl",
    }
    return aliases.get(key, key)


def _select_model_from_task(task: str, preference: str) -> str:
    if "mace" in task:
        return "mace"
    if "m3gnet" in task or "matgl" in task:
        return "matgl"
    if "r2scan" in task or "chg" in task or "charge" in task:
        return "chgnet"
    if "fast" in task or "light" in task or preference == "fast":
        return "mattersim"
    if "cross" in task or "agreement" in task or preference == "cross_model":
        return "sevennet"
    if "omni" in task or "many element" in task or "universal" in task:
        return "sevennet"
    return "sevennet"


def _select_weight(model: str, task: str, preference: str) -> str:
    if model == "mattersim" and preference == "fast":
        return "mattersim-v1.0.0-1M"
    if model == "sevennet" and preference == "compatibility":
        return "7net-omni"
    if model == "chgnet" and preference == "compatibility":
        return "chgnet-0.3.0"
    return MODEL_DEFAULTS[model]


def _selection_payload(model: str, weight_ref: str, task: str, preference: str) -> JsonDict:
    if model not in WEIGHTS:
        return {
            "status": "failed",
            "failure_class": "unknown_model",
            "model": model,
            "available_models": sorted(WEIGHTS),
            "can_promote_to_success": False,
        }
    record = WEIGHTS[model].get(weight_ref)
    if record is None:
        return {
            "status": "failed",
            "failure_class": "unknown_weight_ref",
            "model": model,
            "weight_ref": weight_ref,
            "available_weight_refs": sorted(WEIGHTS[model]),
            "can_promote_to_success": False,
        }
    if record["status"] not in {"ready"}:
        return {
            "status": "blocked",
            "failure_class": "weight_not_ready",
            "model": model,
            "weight_ref": weight_ref,
            "weight_status": record["status"],
            "weight_record": record,
            "can_promote_to_success": False,
        }
    return {
        "status": "ok",
        "model": model,
        "weight_ref": weight_ref,
        "task": task or None,
        "preference": preference,
        "weight_record": record,
        "evidence_boundary": EVIDENCE_BOUNDARY,
        "can_promote_to_success": False,
    }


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
            resources=(arguments.get("resources") if isinstance(arguments.get("resources"), dict) else None),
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
    *, arguments: JsonDict, tool_id: str, side_effect_level: str,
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
