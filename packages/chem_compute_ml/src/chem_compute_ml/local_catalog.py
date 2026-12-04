"""Read installed model facts and select explicit, versioned local inference recipes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from chem_compute_core.local_installation import read_local_installation

ROUTING_VERSION = "chem.local-model-routing.v1"


def file_digest(path: Path) -> str:
    if path.is_file():
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()
    digest = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if item.is_file():
            digest.update(item.relative_to(path).as_posix().encode() + b"\0")
            with item.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
    return digest.hexdigest()


def read_catalog() -> dict[str, Any]:
    path, config, facts = read_local_installation()
    handoff_path = Path(config["handoff_path"])
    environments = {entry["id"]: entry for entry in facts["environments"]}
    models = {}
    for item in facts["models"]:
        family = "aimnet2" if item["family"] == "aimnet" else item["family"]
        variant = item.get("subfamily", "generic")
        if family == "orb":
            variant = "orbmol" if item["id"] == "orbmol-v2" else "orb_v3"
        if family == "upet":
            variant = "pet_mad" if item["id"].startswith("pet-mad") else "pet_oam"
        heads = [head for group in item.get("model_heads", []) for head in group]
        models[item["id"]] = {
            "weight_ref": item["id"],
            "model_id": family,
            "variant": variant,
            "weights_path": item["weight_path"],
            "weights_sha256": item["weight_sha256"],
            "model_argument": item.get("model_argument", item["weight_path"]),
            "python_environment": item["environment"],
            "python": environments[item["environment"]]["python"],
            "dtype": "float32" if family in {"upet", "aimnet2"} else "float64",
            "head": "omat_pbe" if "omat_pbe" in heads else None,
            "available_heads": heads,
            "ensemble_member": item.get("ensemble_member", 0),
            "config_path": item.get("config_path"),
            "config_sha256": config.get("config_sha256", {}).get(item["id"]),
            "metadata": item.get("artifact_metadata", {}),
            "installation_receipt": item["installation_receipt"],
        }
    for item in config.get("models", []):
        entry = {**item, "python": environments[item["python_environment"]]["python"]}
        models[item["weight_ref"]] = entry
    return {
        "routing_version": ROUTING_VERSION,
        "models": models,
        "environments": environments,
        "native_tools": facts["native_tools"],
        "handoff_path": str(handoff_path),
        "config_path": str(path),
    }


def select_local_model(arguments: dict[str, Any], *, symbols: Any=None, pbc: Any=None) -> dict[str, Any]:
    catalog = read_catalog()
    reference = arguments.get("weight_ref")
    model = arguments.get("model") or arguments.get("model_id")
    model = {"aimnet": "aimnet2", "m3gnet": "matgl"}.get(str(model), model)
    task = str(arguments.get("task") or "").lower()
    kind = arguments.get("system_kind")
    if pbc is not None:
        kind = "material" if any(pbc) else "molecule"
    if not kind and not reference:
        raise ValueError("local_selection_requires_system_kind_or_structure")
    charge, multiplicity = arguments.get("charge"), arguments.get("multiplicity")
    if reference:
        reason = "explicit_weight_ref"
    elif kind == "molecule":
        if charge is None or multiplicity is None:
            raise ValueError("molecule_charge_and_multiplicity_required")
        if symbols and "Pd" in symbols and model in {None, "aimnet2"}:
            if arguments.get("solvent_reference") != "cpcm_thf":
                raise ValueError("aimnet2_pd_requires_solvent_reference_cpcm_thf")
            reference = "aimnet2-pd-0"
        elif model == "orb":
            reference = "orbmol-v2"
        elif model == "mace":
            reference = "mace/omol-full"
        elif model == "upet":
            reference = "pet-mad-m-v1.6.0"
        elif model not in {None, "aimnet2"}:
            raise ValueError("selected_model_has_no_molecular_default")
        elif symbols and not set(symbols) <= {
            "H",
            "B",
            "C",
            "N",
            "O",
            "F",
            "Si",
            "P",
            "S",
            "Cl",
            "As",
            "Se",
            "Br",
            "I",
        }:
            reference = "orbmol-v2"
        elif multiplicity > 1:
            reference = "aimnet2-nse-0"
        elif arguments.get("purpose") == "reaction":
            reference = (
                "aimnet2-rxn-0"
                if charge == 0 and symbols and set(symbols) <= {"H", "C", "N", "O"}
                else "aimnet2-nse-0"
            )
        elif arguments.get("reference_level") == "b97-3c" or "noncovalent" in task:
            reference = "aimnet2-2025-0"
        else:
            reference = "aimnet2-0"
        reason = "molecular_elements_charge_spin_and_purpose"
    else:
        defaults = {
            "orb": "orb-v3",
            "upet": "pet-oam-l-v0.1.1",
            "chgnet": "chgnet-r2scan",
            "sevennet": "7net-omni-i12",
            "mattersim": "mattersim-v1.0.0-5M",
            "matgl": "m3gnet-mp-2021.2.8-pes",
        }
        if model and model not in {"mace", *defaults}:
            raise ValueError("selected_model_has_no_material_default")
        reference_level = arguments.get("reference_level")
        if model == "chgnet" and reference_level is not None:
            # A CHGNet family default is R2SCAN. Respect an explicit reference
            # request rather than silently returning that different checkpoint.
            chgnet_references = {
                "pbe": "chgnet-0.3.0",
                "r2scan": "chgnet-r2scan",
            }
            reference = chgnet_references.get(reference_level)
            if reference is None:
                raise ValueError("reference_level_not_supported_by_selected_model")
        else:
            reference = defaults.get(
                str(model),
                {
                    "pbe": "mace/matpes-pbe",
                    "r2scan": "mace/matpes-r2scan",
                }.get(str(reference_level), "mace/mh-1"),
            )
        if model is None and arguments.get("purpose") in {"dynamics", "surface", "interface"}:
            reference = "pet-mad-m-v1.6.0"
        reason = "material_reference_level_and_purpose"
    if reference not in catalog["models"]:
        raise ValueError(f"local_weight_not_installed:{reference}")
    recipe = dict(catalog["models"][reference])
    if model and recipe["model_id"] != model:
        raise ValueError("local_model_and_weight_ref_conflict")
    if arguments.get("head") is not None:
        if arguments["head"] not in recipe.get("available_heads", []):
            raise ValueError("selected_head_not_in_local_checkpoint")
        recipe["head"] = arguments["head"]
    if recipe["model_id"] == "aimnet2":
        if kind == "material":
            raise ValueError("aimnet2_molecular_training_domain_required")
        if charge is None or multiplicity is None:
            raise ValueError("molecule_charge_and_multiplicity_required")
        metadata = recipe["metadata"]
        if metadata.get("supports_charged_systems") is False and charge != 0:
            raise ValueError("aimnet2_rxn_requires_neutral_system")
        if "aimnet2-pd" in reference and arguments.get("solvent_reference") != "cpcm_thf":
            raise ValueError("aimnet2_pd_requires_solvent_reference_cpcm_thf")
        if multiplicity != 1 and "aimnet2-nse" not in reference:
            raise ValueError("aimnet2_open_shell_requires_nse")
        if symbols:
            from ase.data import atomic_numbers

            if not {atomic_numbers[symbol] for symbol in symbols} <= set(
                metadata["implemented_species"]
            ):
                raise ValueError("local_model_elements_not_supported")
    if kind == "molecule" and recipe["model_id"] in {"chgnet", "sevennet", "mattersim", "matgl"}:
        raise ValueError("material_model_not_selected_for_molecule")
    if kind == "material" and (recipe["variant"] in {"off", "omol", "polar", "orbmol"}):
        raise ValueError("selected_molecular_model_periodic_route_not_qualified")
    if kind == "molecule" and (charge is None or multiplicity is None):
        raise ValueError("molecule_charge_and_multiplicity_required")
    if recipe["variant"] == "off" and (charge != 0 or multiplicity != 1):
        raise ValueError("mace_off_requires_neutral_closed_shell")
    recipe.update({"device": "cpu", "selection_reason": reason, "routing_version": ROUTING_VERSION})
    return recipe


def verify_recipe(recipe: dict[str, Any]) -> dict[str, str]:
    path = Path(recipe["weights_path"])
    if not path.is_absolute() or not path.exists():
        raise ValueError("local_weights_path_unavailable")
    digest = file_digest(path)
    if digest != recipe["weights_sha256"]:
        raise ValueError("local_weights_sha256_mismatch")
    identity = {"weights_sha256": digest}
    if recipe.get("config_path"):
        identity["config_sha256"] = file_digest(Path(recipe["config_path"]))
        if recipe.get("config_sha256") and identity["config_sha256"] != recipe["config_sha256"]:
            raise ValueError("local_model_config_sha256_mismatch")
    return identity


def configuration_from_handoff(path: Path) -> dict[str, Any]:
    """Generate machine configuration once; directory digests are not recomputed by discovery."""
    facts = json.loads(path.read_text(encoding="utf-8"))
    models: list[dict[str, Any]] = []
    for item in facts.get("other_preexisting_model_files", []):
        source = Path(item["path"])
        if "chgnet" in source.parts:
            family, environment = "chgnet", "main-py312"
            reference = "chgnet-" + source.parent.name
        elif source.name.startswith("mattersim-"):
            family, environment, reference = "mattersim", "main-py312", source.stem
        elif source.name == "checkpoint_sevennet_omni_i12.pth":
            family, environment, reference = "sevennet", "main-py312", "7net-omni-i12"
        elif source.name == "model.json" and "matgl" in source.parts:
            family, environment, reference = "matgl", "compat-py312", "m3gnet-mp-2021.2.8-pes"
            source = source.parent
        else:
            continue
        models.append(
            {
                "weight_ref": reference,
                "model_id": family,
                "variant": "generic",
                "weights_path": str(source),
                "weights_sha256": file_digest(source),
                "python_environment": environment,
                "dtype": "float32",
                "model_modal": "mpa" if family == "sevennet" else None,
                "chgnet_model_version": reference.removeprefix("chgnet-") if family == "chgnet" else None,
                "available_heads": [],
            }
        )
    config_digests = {}
    for item in facts["models"]:
        if item.get("config_path"):
            tested = json.loads(Path(item["installation_test"]["result_path"]).read_text())
            config_digests[item["id"]] = tested["config_sha256"]
    return {
        "schema_version": "chem.local-models.v1",
        "handoff_path": str(path.resolve()),
        "models": models,
        "config_sha256": config_digests,
    }
