"""Project-defined structure, convergence and thermochemistry checks for daily work."""

from __future__ import annotations

import hashlib
import io
import math
import re
from pathlib import Path
from typing import Any

from chem_compute_core.log_stream import scan_text_log

from chem_compute_vasp.force_metrics import poscar_free_mask, poscar_mask_text
from chem_compute_vasp.text_output import (
    ElectronicCycleTracker,
    _finite_outcar_energy_number,
    stream_outcar_summary,
    stream_vasprun_summary,
)

_SIGMA_ENERGY_RECORD = re.compile(r"energy\(sigma->0\)[ \t]*=[ \t]*")


def parse_slow_growth_report(
    path: Path, *, coordinate_count: int, coordinate_index: int,
) -> dict[str, Any]:
    """Integrate the selected REPORT cc>/b_m> series as in AIMD-calculation."""
    from itertools import pairwise

    if not 1 <= coordinate_index <= coordinate_count:
        raise ValueError("slow_growth_coordinate_index_out_of_range")
    coordinates: list[float] = []
    mean_forces: list[float] = []
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            fields = line.split()
            if not fields or fields[0] not in {"cc>", "b_m>"}:
                continue
            if len(fields) < 2:
                raise ValueError("slow_growth_malformed_report_row")
            value = float(fields[1].replace("D", "E").replace("d", "e"))
            if not math.isfinite(value):
                raise ValueError("slow_growth_nonfinite_report_row")
            series = coordinates if fields[0] == "cc>" else mean_forces
            if len(series) >= 100_000:
                raise ValueError("slow_growth_report_row_limit")
            series.append(value)
    if (
        len(coordinates) != len(mean_forces)
        or len(coordinates) % coordinate_count or len(coordinates) < 2 * coordinate_count
    ):
        raise ValueError("slow_growth_unpaired_report_records")
    start = coordinate_index - 1
    x = coordinates[start::coordinate_count]
    y = mean_forces[start::coordinate_count]
    free_energy = [0.0]
    for (x0, y0), (x1, y1) in pairwise(zip(x, y, strict=True)):
        free_energy.append(free_energy[-1] + (x1 - x0) * (y1 + y0) / 2)
    if not all(map(math.isfinite, free_energy)):
        raise ValueError("slow_growth_nonfinite_integral")
    return {
        "status": "review", "method": "AIMD-calculation.blue_moon_trapezoid.v1",
        "source": str(path), "coordinate_index_1based": coordinate_index,
        "coordinate": x, "report_mean_force": y, "relative_free_energy_ev": free_energy,
    }


def harmonic_frequency_correction(energies: list[float], temperature: float) -> dict[str, float]:
    from ase.thermochemistry import HarmonicThermo

    thermo = HarmonicThermo(vib_energies=energies, potentialenergy=0, ignore_imag_modes=False)
    return {
        "zero_point_energy_ev": float(thermo.get_ZPE_correction()),
        "frequency_correction_ev": float(thermo.get_helmholtz_energy(temperature, verbose=False)),
    }


def outcar_harmonic_thermochemistry(
    outcar: Path, *, temperature: float, expected_mode_count: int, transition_state: bool = False,
) -> dict[str, Any]:
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature_must_be_positive")
    modes = electronic_and_modes(outcar)["modes"]
    if not modes or len(modes) != expected_mode_count:
        raise ValueError("frequency_mode_count_mismatch")
    if any(not math.isfinite(mode["energy_ev"]) or mode["energy_ev"] <= 0 for mode in modes):
        raise ValueError("nonpositive_or_nonfinite_frequency_energy")
    imaginary = [mode for mode in modes if mode["imaginary"]]
    if len(imaginary) != int(transition_state):
        raise ValueError("unexpected_imaginary_mode_count")
    energies = [mode["energy_ev"] for mode in modes if not mode["imaginary"]]
    if not energies:
        raise ValueError("positive_frequency_modes_required")
    return {
        "status": "computed",
        "model": "ASE.HarmonicThermo.fixed_geometry.v1",
        "temperature_k": temperature,
        "outcar": str(outcar),
        "modes": modes,
        "excluded_imaginary_mode_indices": [mode["index"] for mode in imaginary],
        **harmonic_frequency_correction(energies, temperature),
    }


def _read_single_vasp(source: Any) -> Any:
    """Read one VASP structure; ASE types ``read`` as ``Atoms | list[Atoms]``."""
    from ase import Atoms
    from ase.io import read

    atoms = read(source, format="vasp")
    if not isinstance(atoms, Atoms):
        raise ValueError("vasp_structure_must_be_single_image")
    return atoms


def compare_geometry_text(reference: str, current: str, spec: dict[str, Any]) -> dict[str, Any]:
    import numpy as np
    from ase.geometry import find_mic

    parent = _read_single_vasp(io.StringIO(reference))
    atoms = _read_single_vasp(io.StringIO(current))
    blockers: list[str] = []
    if poscar_mask_text(reference) != poscar_mask_text(current):
        blockers.append("selective_dynamics_mask_changed")
    if parent.get_chemical_symbols() != atoms.get_chemical_symbols():
        return {"blockers": ["structure_species_or_order_changed"]}
    if not np.allclose(
        parent.cell, atoms.cell, atol=float(spec.get("cell_tolerance_ang", 1e-8)), rtol=0
    ):
        return {"blockers": ["structure_cell_changed"]}
    if not np.isfinite(atoms.positions).all() or not np.isfinite(parent.positions).all():
        return {"blockers": ["structure_coordinates_nonfinite"]}
    delta, _ = find_mic(  # type: ignore[no-untyped-call]
        atoms.positions - parent.positions, parent.cell, pbc=True
    )
    # ASE implements Cartesian FixAtoms/FixScaled projection for VASP's direct flags.
    projected = parent.copy()
    projected.set_positions(parent.positions + delta, apply_constraint=True)
    forbidden = parent.positions + delta - projected.positions
    frozen_motion = float(np.linalg.norm(forbidden, axis=1).max())
    if frozen_motion > float(spec.get("frozen_tolerance_ang", 1e-8)):
        blockers.append("frozen_parent_coordinates_changed")
    parent_mapping = spec.get("frozen_parent_map") or []
    if spec.get("frozen_parent_path") or spec.get("frozen_parent_text"):
        if not parent_mapping:
            raise ValueError("explicit_frozen_parent_atom_mapping_required")
        mother = _read_single_vasp(
            io.StringIO(spec["frozen_parent_text"])
            if spec.get("frozen_parent_text") else spec["frozen_parent_path"]
        )
        if not np.allclose(
            mother.cell, atoms.cell, atol=float(spec.get("cell_tolerance_ang", 1e-8)), rtol=0
        ):
            blockers.append("frozen_mother_cell_changed")
        for pair in parent_mapping:
            i, j = int(pair["parent_1based"]) - 1, int(pair["current_1based"]) - 1
            if (
                min(i, j) < 0
                or i >= len(mother)
                or j >= len(atoms)
                or mother[i].symbol != atoms[j].symbol
            ):
                raise ValueError("frozen_parent_atom_mapping_invalid")
            _, motion = find_mic(  # type: ignore[no-untyped-call]
                atoms.positions[j] - mother.positions[i], mother.cell, pbc=True
            )
            if not np.isfinite(motion) or float(motion) > float(
                spec.get("frozen_tolerance_ang", 1e-8)
            ):
                blockers.append(f"frozen_mother_coordinate_changed:{j + 1}")
    distances: list[dict[str, Any]] = []
    assignments: list[dict[str, Any]] = []
    for rule in spec.get("bonds", []):
        i, j = int(rule["i_1based"]) - 1, int(rule["j_1based"]) - 1
        if i == j or min(i, j) < 0 or max(i, j) >= len(atoms):
            raise ValueError("bond_atom_index_invalid")
        distance = float(atoms.get_distance(i, j, mic=True))
        distances.append({**rule, "distance_ang": distance})
        if not float(rule["min_ang"]) <= distance <= float(rule["max_ang"]):
            blockers.append(f"chemical_bond_changed:{i + 1}:{j + 1}")
    for rule in spec.get("hydrogen_owners", []):
        h, owner = int(rule["h_1based"]) - 1, int(rule["owner_1based"]) - 1
        if min(h, owner) < 0 or max(h, owner) >= len(atoms) or atoms[h].symbol != "H" or h == owner:
            raise ValueError("hydrogen_owner_index_invalid")
        neighbors = [j for j in range(len(atoms)) if j != h]
        nearest = min(neighbors, key=lambda j: atoms.get_distance(h, j, mic=True))
        distance = float(atoms.get_distance(h, owner, mic=True))
        assignments.append(
            {"h_1based": h + 1, "owner_1based": nearest + 1, "distance_ang": distance}
        )
        if nearest != owner or distance > float(rule["max_ang"]):
            blockers.append(f"hydrogen_owner_changed:{h + 1}")
    return {
        "blockers": blockers,
        "frozen_max_displacement_ang": frozen_motion,
        "bonds": distances,
        "hydrogen_assignments": assignments,
    }


def incar_values(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in text.splitlines():
        for entry in re.split(";", re.split(r"[#!]", line, maxsplit=1)[0]):
            if "=" in entry:
                key, value = entry.split("=", 1)
                result[key.strip().upper()] = value.strip()
    return result


def render_incar_stage(text: str, updates: dict[str, Any]) -> str:
    values = incar_values(text)
    for key, value in updates.items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", key) or any(
            c in str(value) for c in "\r\n;#!"
        ):
            raise ValueError("stage_incar_override_invalid")
        values[key.upper()] = str(value)
    return "\n".join(f"{key} = {value}" for key, value in values.items()) + "\n"


def electronic_and_modes(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "cycles": 0,
        "all_cycles_converged": True,
        "last_cycle_converged": False,
        "energy_sigma0_ev": None,
        "modes": [],
    }
    cycles = ElectronicCycleTracker()
    modes: dict[int, dict[str, Any]] = {}

    def consume(text: str) -> None:
        for line in text.splitlines():
            cycles.consume_line(line)
            for energy in _SIGMA_ENERGY_RECORD.finditer(line):
                # A malformed final sigma record invalidates the old value;
                # neither its numeric prefix nor TOTEN may replace this energy.
                result["energy_sigma0_ev"] = None
                result["energy_sigma0_ev"] = _finite_outcar_energy_number(
                    line[energy.end() :].strip()
                )
            mode = re.search(
                r"^\s*(\d+)\s+(f(?:/i)?)\s*=.*?([+\-\d.Ee]+)\s+cm-1.*?([+\-\d.Ee]+)\s+meV", line
            )
            if mode:
                index = int(mode[1])
                if index in modes:
                    raise ValueError("duplicate_frequency_mode_index")
                modes[index] = {
                    "index": index,
                    "imaginary": mode[2] == "f/i",
                    "cm1": float(mode[3]),
                    "energy_ev": float(mode[4]) / 1000,
                }

    result["source"] = scan_text_log(path, consume)
    result.update(cycles.result())
    result["modes"] = [modes[key] for key in sorted(modes)]
    return result


def assess_directory(
    directory: Path,
    spec: dict[str, Any],
    *,
    stage: str = "relax",
    input_directory: Path | None = None,
) -> dict[str, Any]:
    if stage not in {"relax", "static", "frequency"}:
        raise ValueError("scientific_stage_invalid")
    if not spec.get("method_profile") or not spec.get("method_version"):
        raise ValueError("explicit_method_profile_and_version_required")
    inputs_directory = input_directory if input_directory is not None else directory
    for name, root in (
        ("POSCAR", inputs_directory),
        ("INCAR", inputs_directory),
        ("OUTCAR", directory),
    ):
        if (root / name).is_symlink() or not (root / name).is_file():
            raise ValueError("scientific_input_missing_or_symlink:" + name)
    reference = Path(spec.get("parent_path") or inputs_directory / "POSCAR")
    current = directory / "CONTCAR" if stage == "relax" else inputs_directory / "POSCAR"
    inputs = [reference, current, inputs_directory / "POSCAR", inputs_directory / "INCAR"]
    if spec.get("frozen_parent_path"):
        inputs.append(Path(spec["frozen_parent_path"]))
    hashes = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    geometry = compare_geometry_text(reference.read_text(), current.read_text(), spec)
    summary = stream_outcar_summary(directory / "OUTCAR", poscar_path=inputs_directory / "POSCAR")
    electronic = electronic_and_modes(directory / "OUTCAR")
    blockers = list(geometry["blockers"])
    xml_path = directory / "vasprun.xml"
    require_xml = spec.get("require_vasprun_xml", False)
    if type(require_xml) is not bool:
        raise ValueError("require_vasprun_xml_must_be_boolean")
    xml = {"status": "missing", "required": require_xml}
    if xml_path.is_symlink() or (xml_path.exists() and not xml_path.is_file()):
        xml["status"] = "invalid"
        blockers.append("vasprun_xml_not_regular_file")
    elif xml_path.is_file():
        parsed_xml = stream_vasprun_summary(xml_path)
        complete = bool(
            parsed_xml["status"] == "ok"
            and parsed_xml["source_unchanged"]
            and parsed_xml["xml_root_seen"]
            and parsed_xml["calculation_count"] > 0
        )
        xml.update(
            status="complete" if complete else "invalid",
            source_sha256=parsed_xml["source_sha256"],
            calculation_count=parsed_xml["calculation_count"],
        )
        if not complete:
            blockers.append("vasprun_xml_incomplete_or_changed")
    elif require_xml:
        blockers.append("vasprun_xml_required")
    if (
        not summary["source_unchanged"]
        or not electronic["source"]["source_unchanged"]
        or summary["source_sha256"] != electronic["source"]["source_sha256"]
    ):
        blockers.append("scientific_output_changed_during_assessment")
    if not summary["completed"] or summary["error_markers"]:
        blockers.append("normal_termination_missing_or_error")
    if not electronic["last_cycle_converged"]:
        blockers.append("final_electronic_cycle_not_converged")
    if stage in {"static", "frequency"} and (
        electronic["energy_sigma0_ev"] is None or not math.isfinite(electronic["energy_sigma0_ev"])
    ):
        blockers.append("final_static_energy_missing_or_nonfinite")
    if stage == "relax":
        threshold = float(spec["force_threshold_ev_per_ang"])
        if not math.isfinite(threshold) or threshold <= 0:
            raise ValueError("force_threshold_invalid")
        force = summary["active_max_force_ev_per_ang"]
        if not any(any(row) for row in poscar_free_mask(inputs_directory / "POSCAR")):
            blockers.append("relaxation_has_no_active_degrees_of_freedom")
        if (
            force is None
            or force > threshold
            or not summary["reached_required_accuracy"]
            or not summary["latest_force_block_complete"]
        ):
            blockers.append("ionic_or_active_force_not_converged")
    thermochemistry = None
    if stage == "frequency":
        values = incar_values((inputs_directory / "INCAR").read_text())
        if values.get("IBRION") != "5":
            blockers.append("local_frequency_requires_ibrion_5")
        mask = poscar_free_mask(inputs_directory / "POSCAR")
        expected = sum(sum(row) for row in mask)
        if not expected or len(electronic["modes"]) != expected:
            blockers.append("frequency_mode_count_mismatch")
        if (
            not electronic["all_cycles_converged"]
            or electronic["cycles"] < 1 + int(values.get("NFREE", "2")) * expected
        ):
            blockers.append("frequency_displacement_cycles_incomplete")
        policy = spec["small_imaginary_policy"]
        if policy not in {"reject", "absolute_below_threshold"}:
            raise ValueError("imaginary_policy_invalid")
        maximum = float(spec["small_imaginary_threshold_cm1"])
        temperature = float(spec["temperature_k"])
        if (
            not math.isfinite(temperature)
            or temperature <= 0
            or not math.isfinite(maximum)
            or maximum < 0
        ):
            raise ValueError("thermochemistry_profile_invalid")
        energies, corrections = [], []
        for mode in electronic["modes"]:
            if not all(math.isfinite(mode[key]) for key in ("cm1", "energy_ev")):
                blockers.append("frequency_mode_nonfinite")
                continue
            energy = abs(mode["energy_ev"])
            if mode["imaginary"]:
                if policy == "reject" or abs(mode["cm1"]) > maximum:
                    blockers.append("imaginary_mode_rejected")
                corrections.append({**mode, "policy": policy, "used_energy_ev": energy})
            if energy <= 0:
                blockers.append("zero_frequency_requires_explicit_method")
            energies.append(energy)
        if not blockers:
            thermochemistry = {
                "frequency_correction_ev": harmonic_frequency_correction(
                    energies, temperature
                )["frequency_correction_ev"],
                "temperature_k": temperature,
                "imaginary_corrections": corrections,
                "model": "ASE.HarmonicThermo.adsorbate",
                "expected_modes": expected,
            }
    if any(
        hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest
        for path, digest in hashes.items()
    ):
        blockers.append("scientific_geometry_or_parameters_changed")
    return {
        "status": "accepted" if not blockers else "blocked",
        "blockers": sorted(set(blockers)),
        "input_sha256": hashes,
        "stage": stage,
        "method_profile": spec["method_profile"],
        "method_version": spec["method_version"],
        "geometry": geometry,
        "summary": summary,
        "electronic": electronic,
        "vasprun_xml": xml,
        "thermochemistry": thermochemistry,
        "publication_ready": False,
    }


def free_energy_components(
    states: list[dict[str, Any]],
    stoichiometry: dict[str, Any],
    *,
    method_profile: str,
    temperature_k: float,
) -> dict[str, Any]:
    """Explicit VASP eV components; reference coefficients carry their own signs."""
    if not states or not method_profile or not math.isfinite(temperature_k) or temperature_k <= 0:
        raise ValueError("free_energy_context_required")
    rows, ids = [], set()
    for state in states:
        name = str(state["state_id"])
        if (
            name in ids
            or state.get("unit") != "eV"
            or state.get("method_profile") != method_profile
            or state.get("temperature_k") != temperature_k
        ):
            raise ValueError("free_energy_comparability_or_unit_mismatch")
        ids.add(name)
        parts = [
            float(state[key])
            for key in ("delta_static_ev", "delta_frequency_ev", "delta_reference_ev")
        ]
        if not all(math.isfinite(v) for v in parts):
            raise ValueError("free_energy_nonfinite")
        if name not in stoichiometry or not stoichiometry[name] or not state.get("evidence"):
            raise ValueError("free_energy_reference_and_evidence_required")
        rows.append(
            {**state, "reference_stoichiometry": stoichiometry[name], "delta_g_ev": sum(parts)}
        )
    return {
        "status": "ok",
        "unit": "eV",
        "method_profile": method_profile,
        "temperature_k": temperature_k,
        "rows": rows,
        "publication_ready": False,
    }
