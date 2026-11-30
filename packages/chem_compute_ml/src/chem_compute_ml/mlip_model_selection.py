"""Select only existing model families and weights without loading a model or downloading files."""

from __future__ import annotations

import os

from chem_compute_core.runtime_support import JsonDict, optional_string

REMOTE_RUNTIME_ROOT = os.environ.get("CHEM_MLIP_RUNTIME_ROOT", "").strip()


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
