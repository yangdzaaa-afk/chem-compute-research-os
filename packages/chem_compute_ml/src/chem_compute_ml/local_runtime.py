"""Local scoring and bounded relaxation through the existing MLIP tool contracts."""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
from pathlib import Path
from typing import Any, cast

from chem_compute_core.local_process import local_science_environment, run_local_process

from chem_compute_ml.local_catalog import read_catalog, select_local_model, verify_recipe

LOCAL_FIELDS = {
    "execution_site": {"type": "string", "enum": ["local", "remote"]},
    "system_kind": {"type": "string", "enum": ["molecule", "material"]},
    "purpose": {
        "type": "string",
        "enum": ["screen", "reaction", "dynamics", "surface", "interface"],
    },
    "reference_level": {"type": "string", "enum": ["pbe", "r2scan", "b97-3c"]},
    "solvent_reference": {"type": "string", "enum": ["vacuum", "cpcm_thf"]},
    "charge": {"type": "integer"},
    "multiplicity": {"type": "integer", "minimum": 1},
    "head": {"type": "string"},
    "external_field": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
    "all_frames": {"type": "boolean"},
}


def local_profile() -> dict[str, Any]:
    try:
        catalog = read_catalog()
        return {
            "status": "ok",
            "execution_site": "local",
            **catalog,
            "defaults": {"device": "cpu", "threads": 2, "blas_threads": 1},
            "loaded_models": False,
            "publication_ready": False,
        }
    except (ValueError, KeyError, OSError) as exc:
        return {"status": "needs_configuration", "execution_site": "local", "error": str(exc)}


def local_select(arguments: dict[str, Any]) -> dict[str, Any]:
    try:
        recipe = select_local_model(arguments)
        return {
            "status": "ok",
            "execution_site": "local",
            "model": recipe["model_id"],
            "weight_ref": recipe["weight_ref"],
            "recipe": recipe,
            "can_promote_to_success": False,
        }
    except (ValueError, KeyError, OSError) as exc:
        return {"status": "blocked", "blockers": [str(exc)], "execution_site": "local"}


def local_inference(arguments: dict[str, Any], *, relax: bool = False) -> dict[str, Any]:
    """Keep inference in the model environment; only ASE structure IO is used here."""
    try:
        return _local_inference(arguments, relax=relax)
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        return {
            "status": "failed",
            "failure_class": type(exc).__name__,
            "blockers": [str(exc)],
            "execution_site": "local",
            "publication_ready": False,
        }


def _local_inference(arguments: dict[str, Any], *, relax: bool) -> dict[str, Any]:
    from ase.io import read, write

    source = Path(arguments["structure"]).expanduser().resolve(strict=True)
    root = Path(arguments.get("project_root") or source.parent).expanduser().resolve(strict=True)
    if not source.is_relative_to(root):
        raise ValueError("local_structure_outside_project")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    frames = read(source, index=":" if arguments.get("all_frames") else -1)
    if not isinstance(frames, list):
        frames = [frames]
    if not 1 <= len(frames) <= 128 or any(not 1 <= len(atoms) <= 512 for atoms in frames):
        raise ValueError("local_inference_requires_1_to_128_frames_of_1_to_512_atoms")
    symbols, pbc = cast(Any, frames[0].get_chemical_symbols)(), frames[0].pbc.tolist()
    if any(
        cast(Any, atoms.get_chemical_symbols)() != symbols or atoms.pbc.tolist() != pbc for atoms in frames
    ):
        raise ValueError("local_candidates_require_same_composition_and_boundary")
    charge, multiplicity = arguments.get("charge"), arguments.get("multiplicity")
    if charge is not None and type(charge) is not int:
        raise ValueError("charge_must_be_integer")
    if multiplicity is not None and (type(multiplicity) is not int or multiplicity < 1):
        raise ValueError("multiplicity_must_be_positive_integer")
    if not any(pbc) and charge is not None and multiplicity is not None:
        electrons = int(frames[0].numbers.sum()) - charge
        if electrons < multiplicity - 1 or (electrons - multiplicity + 1) % 2:
            raise ValueError("charge_multiplicity_electron_parity_mismatch")
    recipe = select_local_model(arguments, symbols=symbols, pbc=pbc)
    identity = verify_recipe(recipe)
    steps = arguments.get("steps", 20)
    fmax = arguments.get("fmax", 0.08)
    if type(steps) is not int or not 0 <= steps <= 50:
        raise ValueError("local_relaxation_steps_must_be_0_to_50")
    if isinstance(fmax, bool) or not isinstance(fmax, int | float) or not 0 < fmax <= 1:
        raise ValueError("local_relaxation_fmax_out_of_range")
    output = None
    if relax:
        output = Path(arguments["output"]).expanduser().resolve(strict=False)
        if not output.is_relative_to(root) or not output.parent.is_dir():
            raise ValueError("local_output_must_be_in_existing_project_directory")
        if output.exists():
            raise ValueError("local_output_exists")
    result = {
        "status": "preview",
        "execution_site": "local",
        "selection": recipe,
        "structure": str(source),
        "input_sha256": source_hash,
        "frame_count": len(frames),
        "charge": charge,
        "multiplicity": multiplicity,
        "external_field": arguments.get("external_field"),
        "optimizer": {
            "id": "FIRE" if relax else "none",
            "steps": steps if relax else 0,
            "fmax_ev_per_angstrom": fmax if relax else None,
        },
        "publication_ready": False,
        "can_promote_to_success": False,
        "source_mode": "preview", "backend": "local",
        "execution_requested": not arguments.get("dry_run", True),
        "execution_performed": False, "process_started": False,
        "execution_completed": False, "output_parsed": False, "integrity_passed": False,
    }
    if arguments.get("dry_run", True):
        return result
    if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
        raise ValueError("CHEM_COMPUTE_EVIDENCE_ROOT_required")
    payload = {
        **recipe,
        "charge": charge,
        "multiplicity": multiplicity,
        "external_field": arguments.get("external_field", [0.0, 0.0, 0.0]),
        "optimizer_id": "FIRE" if relax else "none",
        "max_steps": steps,
        "fmax_ev_per_angstrom": fmax,
        "candidates": [
            {
                "candidate_id": f"frame-{index}",
                "path": str(source),
                "frame": index if arguments.get("all_frames") else -1,
            }
            for index in range(len(frames))
        ],
    }
    completed = run_local_process(
        [recipe["python"], "-I", str(Path(__file__).with_name("local_worker.py"))],
        input_text=json.dumps(payload, allow_nan=False),
        timeout=min(max(int(arguments.get("timeout_seconds", 600)), 1), 1800),
        env=local_science_environment(),
        cwd=root,
    )
    result.update({"exit_code": completed.returncode, "stderr_tail": completed.stderr[-4000:],
                   "source_mode": "real.local", "execution_performed": True, "process_started": True})
    try:
        computed = json.loads(completed.stdout)
    except ValueError as exc:
        raise ValueError("local_worker_invalid_json:" + completed.stderr[-1000:]) from exc
    if completed.returncode or computed.get("status") != "ok":
        return {**result, "status": "failed", "worker_error": computed}
    if source_hash != hashlib.sha256(source.read_bytes()).hexdigest() or identity != verify_recipe(
        recipe
    ):
        raise ValueError("local_inference_inputs_changed")
    rows = computed["records"]
    if len(rows) != len(frames) or [row["candidate_id"] for row in rows] != [
        f"frame-{i}" for i in range(len(frames))
    ]:
        raise ValueError("local_worker_candidate_set_mismatch")
    energies = []
    for row, atoms in zip(rows, frames, strict=True):
        energy, forces = row["energy_ev"], row["forces_ev_per_angstrom"]
        if (
            not math.isfinite(energy)
            or len(forces) != len(atoms)
            or any(len(force) != 3 or not all(math.isfinite(x) for x in force) for force in forces)
        ):
            raise ValueError("local_worker_invalid_energy_or_forces")
        energies.append(energy)
        row["force_max_ev_per_angstrom"] = max(math.sqrt(sum(x * x for x in f)) for f in forces)
        geometry = row["geometry"]
        if geometry["species"] != symbols or geometry["pbc"] != pbc:
            raise ValueError("local_worker_changed_composition_or_boundary")
        cast(Any, atoms.set_positions)(geometry["positions_angstrom"])
        row["geometry_sha256"] = hashlib.sha256(
            json.dumps(geometry, sort_keys=True).encode()
        ).hexdigest()
    for row in rows:
        row["relative_energy_ev"] = row["energy_ev"] - min(energies)
    if output:
        # Exclusive creation protects existing user work, including a late-arriving output.
        with output.open("x", encoding="utf-8") as destination:
            write(destination, frames, format="extxyz")
        result["output"] = str(output)
        result["output_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
    result.update(
        {
            "status": "ok",
            "records": rows,
            "package_version": computed["package_version"],
            "model_identity": identity,
            "ranking": sorted(range(len(rows)), key=lambda i: energies[i]),
            "execution_completed": True, "output_parsed": True, "integrity_passed": True,
            "files_written": output is not None,
        }
    )
    return result
