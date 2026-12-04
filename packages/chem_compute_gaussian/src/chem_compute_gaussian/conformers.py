"""Bounded xTB/CREST molecular preparation for subsequent Gaussian calculations."""

from __future__ import annotations

import hashlib
import math
import os
import subprocess
from pathlib import Path
from typing import Any, cast

from chem_compute_core.local_installation import read_local_installation
from chem_compute_core.local_process import local_science_environment, run_local_process
from chem_compute_core.runtime_support import ToolSpec, object_schema

from chem_compute_gaussian.toolkit import render_gaussian_input


def tools() -> Any:
    return [
        ToolSpec(
            name="gaussian_prepare_conformers",
            description="Prepare a molecule with local xTB and optional bounded CREST search; return deduplicated XYZ candidates and optional Gaussian inputs. Preview by default.",
            input_schema=object_schema(
                {
                    "structure": {"type": "string"},
                    "project_root": {"type": "string"},
                    "workdir": {"type": "string"},
                    "charge": {"type": "integer"},
                    "multiplicity": {"type": "integer", "minimum": 1},
                    "search": {"type": "boolean"},
                    "dry_run": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 1800},
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 32},
                    "rmsd_angstrom": {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
                    "md_length_ps": {"type": "number", "exclusiveMinimum": 0, "maximum": 5},
                    "gaussian_route": {"type": "string"},
                },
                required=["structure", "project_root", "workdir", "charge", "multiplicity"],
            ),
            handler=prepare_conformers,
        )
    ]


def _digest(path: Any) -> Any:
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def prepare_conformers(arguments: Any) -> Any:
    try:
        return _prepare_conformers(arguments)
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "failed", "blockers": [str(exc)], "publication_ready": False}


def _prepare_conformers(arguments: Any) -> Any:
    from ase import Atoms
    from ase.geometry import distance
    from ase.io import read, write

    root = Path(arguments["project_root"]).expanduser().resolve(strict=True)
    source = Path(arguments["structure"]).expanduser().resolve(strict=True)
    workdir = Path(arguments["workdir"]).expanduser().resolve(strict=False)
    if not source.is_relative_to(root) or not workdir.is_relative_to(root):
        raise ValueError("conformer_paths_must_be_within_project")
    if workdir.exists() or not workdir.parent.is_dir():
        raise ValueError("conformer_workdir_must_be_new_with_existing_parent")
    molecule = cast(Atoms, read(source))
    if any(molecule.pbc) or not 1 <= len(molecule) <= 128:
        raise ValueError("conformer_preparation_requires_nonperiodic_1_to_128_atoms")
    charge, multiplicity = arguments["charge"], arguments["multiplicity"]
    if type(charge) is not int or type(multiplicity) is not int or multiplicity < 1:
        raise ValueError("invalid_charge_or_multiplicity")
    electrons = int(molecule.numbers.sum()) - charge
    if electrons < multiplicity - 1 or (electrons - multiplicity + 1) % 2:
        raise ValueError("charge_multiplicity_electron_parity_mismatch")
    _config_path, _config, facts = read_local_installation()
    native = {item["name"]: item for item in facts["native_tools"]}
    search = arguments.get("search", True)
    for name in ["xtb", "crest"] if search else ["xtb"]:
        if _digest(native[name]["binary_path"]) != native[name]["binary_sha256"]:
            raise ValueError(f"{name}_binary_sha256_mismatch")
    timeout = int(arguments.get("timeout_seconds", 600))
    top_k = arguments.get("top_k", 8)
    md_length = arguments.get("md_length_ps", 0.2)
    threshold = arguments.get("rmsd_angstrom", 0.1)
    if not 1 <= timeout <= 1800 or type(top_k) is not int or not 1 <= top_k <= 32:
        raise ValueError("conformer_budget_out_of_range")
    if not 0 < md_length <= 5 or not 0 < threshold <= 1:
        raise ValueError("conformer_search_settings_out_of_range")
    xtb_command = [
        native["xtb"]["launcher"],
        "input.xyz",
        "--gfn",
        "2",
        "--opt",
        "tight",
        "--cycles",
        "100",
        "--chrg",
        str(charge),
        "--uhf",
        str(multiplicity - 1),
        "--parallel",
        "2",
    ]
    crest_command = [
        native["crest"]["launcher"],
        "input.xyz",
        "--gfn2",
        "--mquick",
        "--mdlen",
        str(md_length),
        "--mddump",
        "10",
        "--norotmd",
        "--nocross",
        "--chrg",
        str(charge),
        "--uhf",
        str(multiplicity - 1),
        "-T",
        "2",
        "-xnam",
        native["xtb"]["launcher"],
    ]
    result = {
        "status": "preview",
        "protocol_version": "chem.conformer-preparation.v1",
        "input_sha256": _digest(source),
        "workdir": str(workdir),
        "charge": charge,
        "multiplicity": multiplicity,
        "commands": [xtb_command] + ([crest_command] if search else []),
        "resource_limits": {"cpu_threads": 2, "timeout_per_stage_seconds": timeout},
        "publication_ready": False,
        "stages": [],
        "source_mode": "preview", "backend": "local",
        "execution_requested": not arguments.get("dry_run", True),
        "execution_performed": False, "process_started": False,
    }
    if arguments.get("dry_run", True):
        return result
    if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
        raise ValueError("CHEM_COMPUTE_EVIDENCE_ROOT_required")
    workdir.mkdir()
    result.update(source_mode="real.local", files_written=True)
    xtb_dir = workdir / "xtb"
    xtb_dir.mkdir()
    write(xtb_dir / "input.xyz", molecule, format="xyz")

    def execute(name: Any, command: Any, directory: Any) -> Any:
        completed = run_local_process(
            command, timeout=timeout, cwd=directory, env=local_science_environment()
        )
        result.update(execution_performed=True, process_started=True)
        log = directory / f"{name}.log"
        log.write_text(completed.stdout + "\n" + completed.stderr, encoding="utf-8")
        result["stages"].append(
            {
                "tool": name,
                "version": native[name]["version"],
                "binary_sha256": native[name]["binary_sha256"],
                "exit_code": completed.returncode,
                "log": str(log),
                "log_sha256": _digest(log),
            }
        )
        if completed.returncode:
            raise ValueError(f"{name}_failed:{completed.stderr[-1000:]}")
        return completed.stdout

    xtb_stdout = execute("xtb", xtb_command, xtb_dir)
    if "GEOMETRY OPTIMIZATION CONVERGED" not in xtb_stdout.upper():
        raise ValueError("xtb_optimization_not_converged")
    best = xtb_dir / "xtbopt.xyz"
    if search:
        crest_dir = workdir / "crest"
        crest_dir.mkdir()
        write(crest_dir / "input.xyz", read(best), format="xyz")
        crest_stdout = execute("crest", crest_command, crest_dir)
        if "CREST TERMINATED NORMALLY" not in crest_stdout.upper():
            raise ValueError("crest_normal_termination_not_found")
        best = crest_dir / "crest_conformers.xyz"
    frames = cast(list[Atoms], read(best, index=":"))
    retained: list[Atoms] = []
    for frame in frames:
        if list(frame.symbols) != list(molecule.symbols):
            raise ValueError("native_conformer_changed_atom_order_or_composition")
        if any(not math.isfinite(float(value)) for row in frame.positions for value in row):
            raise ValueError("native_conformer_nonfinite_geometry")
        if all(
            cast(Any, distance)(frame, other, permute=False) / math.sqrt(len(frame)) >= threshold
            for other in retained
        ):
            frame.info.update({"charge": charge, "spin": multiplicity})
            retained.append(frame)
        if len(retained) == top_k:
            break
    output = workdir / "candidates.extxyz"
    write(output, retained, format="extxyz")
    gaussian_inputs = []
    if route := arguments.get("gaussian_route"):
        for index, frame in enumerate(retained):
            coordinates = "\n".join(
                f"{s} {x:.12f} {y:.12f} {z:.12f}"
                for s, (x, y, z) in zip(frame.symbols, frame.positions, strict=True)
            )
            rendered = render_gaussian_input(
                "opt",
                {
                    "route": route,
                    "charge": charge,
                    "multiplicity": multiplicity,
                    "coordinates": coordinates,
                },
            )
            gjf = workdir / f"candidate-{index}.gjf"
            gjf.write_text(rendered.text, encoding="utf-8")
            gaussian_inputs.append({"path": str(gjf), "sha256": _digest(gjf)})
    result.update(
        {
            "status": "ok",
            "output": str(output),
            "output_sha256": _digest(output),
            "generated_count": len(frames),
            "retained_count": len(retained),
            "ranking_source": "native_search_order",
            "gaussian_inputs": gaussian_inputs,
            "next_step": "mlip_score_structure with execution_site=local, all_frames=true, structure=output",
            "execution_completed": True, "output_parsed": True, "integrity_passed": True,
        }
    )
    return result
