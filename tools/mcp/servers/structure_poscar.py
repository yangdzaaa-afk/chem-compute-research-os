"""Existing POSCAR parsing and exact coordinate transformations."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import JsonDict


def parse_poscar(path: Path) -> JsonDict:
    return _parse_poscar_bytes(path.read_bytes())


def _parse_poscar_bytes(source: bytes) -> JsonDict:
    lines = source.decode("utf-8", errors="replace").splitlines()
    if len(lines) < 8:
        raise ValueError("poscar_too_short")
    scale_fields = lines[1].split()
    if len(scale_fields) not in {1, 3}:
        raise ValueError("poscar_scale_invalid")
    scale_factors = [float(value) for value in scale_fields]
    if any(not math.isfinite(value) or value == 0 for value in scale_factors):
        raise ValueError("poscar_scale_invalid")
    if len(scale_factors) == 3 and any(value < 0 for value in scale_factors):
        raise ValueError("poscar_scale_invalid")
    raw_lattice = [[float(value) for value in lines[index].split()[:3]] for index in range(2, 5)]
    if any(len(row) != 3 or not all(math.isfinite(value) for value in row) for row in raw_lattice):
        raise ValueError("poscar_lattice_invalid")
    if len(scale_factors) == 1 and scale_factors[0] < 0:
        raw_volume = abs(
            raw_lattice[0][0]
            * (raw_lattice[1][1] * raw_lattice[2][2] - raw_lattice[1][2] * raw_lattice[2][1])
            - raw_lattice[0][1]
            * (raw_lattice[1][0] * raw_lattice[2][2] - raw_lattice[1][2] * raw_lattice[2][0])
            + raw_lattice[0][2]
            * (raw_lattice[1][0] * raw_lattice[2][1] - raw_lattice[1][1] * raw_lattice[2][0])
        )
        if not math.isfinite(raw_volume) or raw_volume <= 1e-12:
            raise ValueError("cannot apply negative POSCAR scale to a singular lattice")
        scale_factors = [(abs(scale_factors[0]) / raw_volume) ** (1.0 / 3.0)]
    scale_xyz = scale_factors * 3 if len(scale_factors) == 1 else scale_factors
    lattice = [[value * scale_xyz[axis] for axis, value in enumerate(row)] for row in raw_lattice]
    determinant = (
        lattice[0][0] * (lattice[1][1] * lattice[2][2] - lattice[1][2] * lattice[2][1])
        - lattice[0][1] * (lattice[1][0] * lattice[2][2] - lattice[1][2] * lattice[2][0])
        + lattice[0][2] * (lattice[1][0] * lattice[2][1] - lattice[1][1] * lattice[2][0])
    )
    if not math.isfinite(determinant) or abs(determinant) <= 1e-12:
        raise ValueError("poscar_lattice_singular")
    symbols = lines[5].split()
    if not symbols or any(not re.fullmatch(r"[A-Z][a-z]?", symbol) for symbol in symbols):
        raise ValueError("poscar_element_symbols_invalid")
    counts_fields = lines[6].split()
    if not counts_fields or any(not re.fullmatch(r"\d+", value) for value in counts_fields):
        raise ValueError("poscar_atom_counts_invalid")
    counts = [int(value) for value in counts_fields]
    if len(symbols) != len(counts) or any(count < 0 for count in counts) or sum(counts) < 1:
        raise ValueError("poscar_symbol_count_mismatch")
    cursor = 7
    selective = lines[cursor].strip().lower().startswith("s")
    if selective:
        cursor += 1
    mode_fields = lines[cursor].strip().lower().split()
    coordinate_mode = mode_fields[0] if mode_fields else ""
    if coordinate_mode not in {"d", "direct", "c", "cartesian", "k"}:
        raise ValueError("poscar_coordinate_mode_invalid")
    cursor += 1
    atom_count = sum(counts)
    if len(lines) < cursor + atom_count:
        raise ValueError("poscar_coordinate_count_mismatch")
    atom_symbols = [
        symbol
        for symbol, count in zip(symbols, counts)
        for _ in range(count)  # noqa: B905
    ]
    coordinates: list[list[float]] = []
    selective_flags = []
    for index in range(atom_count):
        parts = lines[cursor + index].split()
        if len(parts) < 3:
            raise ValueError("poscar_coordinate_invalid")
        try:
            coordinate = [float(value) for value in parts[:3]]
        except ValueError as exc:
            raise ValueError("poscar_coordinate_invalid") from exc
        if not all(math.isfinite(value) for value in coordinate):
            raise ValueError("poscar_nonfinite_coordinate")
        coordinates.append(coordinate)
        if selective:
            flags = parts[3:6]
            if len(flags) != 3 or any(flag.upper() not in {"T", "F"} for flag in flags):
                raise ValueError("poscar_selective_flags_invalid")
            selective_flags.append([flag.upper() == "T" for flag in flags])
    if any(line.strip() for line in lines[cursor + atom_count :]):
        raise ValueError("poscar_nonempty_trailing_content")
    if coordinate_mode in {"d", "direct"}:
        cartesian = [frac_to_cart(coord, lattice) for coord in coordinates]
        fractional = coordinates
    else:
        cartesian = [
            [value * scale_xyz[axis] for axis, value in enumerate(coord)] for coord in coordinates
        ]
        fractional = [cart_to_frac(coord, lattice) for coord in cartesian]
    return {
        "source_poscar_sha256": hashlib.sha256(source).hexdigest(),
        "symbols": symbols,
        "counts": counts,
        "atom_symbols": atom_symbols,
        "lattice": lattice,
        "cartesian": cartesian,
        "fractional": fractional,
        "coordinate_mode": coordinate_mode,
        "selective_dynamics": selective,
        "selective_flags": selective_flags,
    }


def frac_to_cart(frac: list[float], lattice: list[list[float]]) -> list[float]:
    return [
        frac[0] * lattice[0][axis] + frac[1] * lattice[1][axis] + frac[2] * lattice[2][axis]
        for axis in range(3)
    ]


def cart_to_frac(cart: list[float], lattice: list[list[float]]) -> list[float]:
    determinant = (
        lattice[0][0] * (lattice[1][1] * lattice[2][2] - lattice[1][2] * lattice[2][1])
        - lattice[0][1] * (lattice[1][0] * lattice[2][2] - lattice[1][2] * lattice[2][0])
        + lattice[0][2] * (lattice[1][0] * lattice[2][1] - lattice[1][1] * lattice[2][0])
    )
    if abs(determinant) < 1e-12:
        raise ValueError("lattice matrix is singular")
    inverse = invert_3x3(lattice, determinant)
    return [
        cart[0] * inverse[0][axis] + cart[1] * inverse[1][axis] + cart[2] * inverse[2][axis]
        for axis in range(3)
    ]


def invert_3x3(matrix: list[list[float]], determinant: float) -> list[list[float]]:
    a = matrix
    return [
        [
            (a[1][1] * a[2][2] - a[1][2] * a[2][1]) / determinant,
            (a[0][2] * a[2][1] - a[0][1] * a[2][2]) / determinant,
            (a[0][1] * a[1][2] - a[0][2] * a[1][1]) / determinant,
        ],
        [
            (a[1][2] * a[2][0] - a[1][0] * a[2][2]) / determinant,
            (a[0][0] * a[2][2] - a[0][2] * a[2][0]) / determinant,
            (a[0][2] * a[1][0] - a[0][0] * a[1][2]) / determinant,
        ],
        [
            (a[1][0] * a[2][1] - a[1][1] * a[2][0]) / determinant,
            (a[0][1] * a[2][0] - a[0][0] * a[2][1]) / determinant,
            (a[0][0] * a[1][1] - a[0][1] * a[1][0]) / determinant,
        ],
    ]


def parse_potcar_symbols(path: Path) -> JsonDict:
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = []
    for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text):
        symbols.append(match.group(1))
    if not symbols:
        for match in re.finditer(r"TITEL\s*=\s*PAW(?:_[A-Z]+)?\s+([A-Za-z][A-Za-z]?)\b", text):
            symbols.append(match.group(1))
    return {"path": str(path), "symbols": symbols, "entry_count": len(symbols)}


def clone_structure(structure: JsonDict) -> JsonDict:
    selective_dynamics = bool(structure.get("selective_dynamics"))
    selective_flags = [list(flags) for flags in structure.get("selective_flags") or []]
    if selective_dynamics and len(selective_flags) != len(structure["atom_symbols"]):
        raise ValueError("selective dynamics flags must match atom count")
    cloned = {
        "symbols": list(structure["symbols"]),
        "counts": list(structure["counts"]),
        "atom_symbols": list(structure["atom_symbols"]),
        "lattice": [list(row) for row in structure["lattice"]],
        "cartesian": [list(row) for row in structure["cartesian"]],
        "fractional": [list(row) for row in structure["fractional"]],
        "coordinate_mode": "cartesian",
        "selective_dynamics": selective_dynamics,
        "selective_flags": selective_flags,
    }
    if structure.get("atom_identity") is not None:
        cloned["atom_identity"] = [dict(item) for item in structure["atom_identity"]]
    return cloned


def stretch_c_to_vacuum(structure: JsonDict, vacuum: float) -> None:
    z_values = [coord[2] for coord in structure["cartesian"]]
    thickness = max(z_values) - min(z_values) if z_values else 0.0
    structure["lattice"][2] = [0.0, 0.0, max(structure["lattice"][2][2], thickness + vacuum)]
    structure["fractional"] = [
        cart_to_frac(coord, structure["lattice"]) for coord in structure["cartesian"]
    ]


def write_poscar(path: Path, structure: JsonDict, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if structure.get("selective_dynamics") and len(structure.get("selective_flags") or []) != len(
        structure["atom_symbols"]
    ):
        raise ValueError("selective dynamics flags must match atom count")
    normalized = normalize_structure_order(structure)
    lines = [title, "1.0"]
    lines.extend(" ".join(f"{value:.10g}" for value in row) for row in normalized["lattice"])
    lines.append(" ".join(normalized["symbols"]))
    lines.append(" ".join(str(count) for count in normalized["counts"]))
    if normalized["selective_dynamics"]:
        lines.append("Selective dynamics")
    lines.append("Cartesian")
    if normalized["selective_dynamics"]:
        for coord, flags in zip(
            normalized["cartesian"], normalized["selective_flags"], strict=True
        ):
            line = " ".join(f"{value:.10g}" for value in coord)
            line += " " + " ".join("T" if flag else "F" for flag in flags)
            lines.append(line)
    else:
        lines.extend(
            " ".join(f"{value:.10g}" for value in coord) for coord in normalized["cartesian"]
        )
    write_new_text(path, "\n".join(lines) + "\n", encoding="utf-8")


def normalize_structure_order(structure: JsonDict) -> JsonDict:
    symbols: list[str] = []
    grouped: dict[str, list[tuple[int, list[float]]]] = {}
    for source_index, (symbol, coord) in enumerate(
        zip(structure["atom_symbols"], structure["cartesian"], strict=True)
    ):
        if symbol not in grouped:
            grouped[symbol] = []
            symbols.append(symbol)
        grouped[symbol].append((source_index, coord))
    source_indices = [source_index for symbol in symbols for source_index, _ in grouped[symbol]]
    cartesian = [coord for symbol in symbols for _, coord in grouped[symbol]]
    selective_dynamics = bool(structure.get("selective_dynamics"))
    source_flags = structure.get("selective_flags") or []
    if selective_dynamics and len(source_flags) != len(structure["atom_symbols"]):
        raise ValueError("selective dynamics flags must match atom count")
    selective_flags = (
        [list(source_flags[index]) for index in source_indices] if selective_dynamics else []
    )
    normalized = {
        "symbols": symbols,
        "counts": [len(grouped[symbol]) for symbol in symbols],
        "atom_symbols": [symbol for symbol in symbols for _ in grouped[symbol]],
        "lattice": structure["lattice"],
        "cartesian": cartesian,
        "source_indices": source_indices,
        "selective_dynamics": selective_dynamics,
        "selective_flags": selective_flags,
    }
    if structure.get("atom_identity") is not None:
        atom_identity = structure["atom_identity"]
        if len(atom_identity) != len(structure["atom_symbols"]):
            raise ValueError("atom identity records must match structure atom count")
        normalized["atom_identity"] = [dict(atom_identity[index]) for index in source_indices]
    return normalized


def add_cartesian_atom(structure: JsonDict, symbol: str, coord: list[float]) -> None:
    structure["atom_symbols"].append(symbol)
    structure["cartesian"].append(coord)
    structure["fractional"].append(cart_to_frac(coord, structure["lattice"]))
    if structure.get("selective_dynamics"):
        structure.setdefault("selective_flags", []).append([True, True, True])
    if symbol not in structure["symbols"]:
        structure["symbols"].append(symbol)
        structure["counts"].append(0)
    structure["counts"][structure["symbols"].index(symbol)] += 1


def remove_atom(structure: JsonDict, site_index: int) -> None:
    if site_index < 0 or site_index >= len(structure["atom_symbols"]):
        raise ValueError(f"site_index out of range: {site_index}")
    symbol = structure["atom_symbols"].pop(site_index)
    structure["cartesian"].pop(site_index)
    structure["fractional"].pop(site_index)
    if structure.get("selective_dynamics"):
        structure["selective_flags"].pop(site_index)
    if structure.get("atom_identity") is not None:
        structure["atom_identity"].pop(site_index)
    symbol_index = structure["symbols"].index(symbol)
    structure["counts"][symbol_index] -= 1
    if structure["counts"][symbol_index] == 0:
        structure["symbols"].pop(symbol_index)
        structure["counts"].pop(symbol_index)


def replace_atom(structure: JsonDict, site_index: int, symbol: str) -> None:
    if site_index < 0 or site_index >= len(structure["atom_symbols"]):
        raise ValueError(f"site_index out of range: {site_index}")
    old_symbol = structure["atom_symbols"][site_index]
    structure["atom_symbols"][site_index] = symbol
    old_index = structure["symbols"].index(old_symbol)
    structure["counts"][old_index] -= 1
    if structure["counts"][old_index] == 0:
        structure["symbols"].pop(old_index)
        structure["counts"].pop(old_index)
    if symbol not in structure["symbols"]:
        structure["symbols"].append(symbol)
        structure["counts"].append(0)
    structure["counts"][structure["symbols"].index(symbol)] += 1
