"""Small POSCAR/KPOINTS and pseudopotential metadata parsers."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PoscarMetadata:
    comment: str = ""
    scale: float | list[float] | None = None
    lattice: list[list[float]] = field(default_factory=list)
    species: list[str] = field(default_factory=list)
    counts: list[int] = field(default_factory=list)
    selective_dynamics: bool = False
    coordinate_mode: str = "unknown"
    atom_count: int = 0
    valid: bool = False
    issues: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class KpointsMetadata:
    comment: str = ""
    mode: str = "unknown"
    mesh: list[int] = field(default_factory=list)
    shift: list[float] = field(default_factory=list)
    points: list[list[float]] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    valid: bool = False
    issues: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class PseudopotentialMetadata:
    species: list[str] = field(default_factory=list)
    titles: list[str] = field(default_factory=list)
    enmax: list[float | None] = field(default_factory=list)
    enmin: list[float | None] = field(default_factory=list)
    metadata_only: bool = True
    issues: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _floats(line: str) -> list[float]:
    return [float(token.replace("D", "E").replace("d", "e")) for token in line.split()]


def parse_poscar_text(text: str) -> PoscarMetadata:
    lines = [line.strip() for line in text.splitlines()]
    result = PoscarMetadata(comment=lines[0] if lines else "")
    if len(lines) < 8:
        result.issues.append("POSCAR has fewer than eight lines")
        return result
    try:
        scales = _floats(lines[1])
        if len(scales) not in {1, 3} or any(not math.isfinite(x) or x == 0 for x in scales) or (len(scales) == 3 and any(x < 0 for x in scales)):
            raise ValueError("scale must be one nonzero value or three positive values")
        result.scale = scales[0] if len(scales) == 1 else scales
        result.lattice = [_floats(lines[index]) for index in range(2, 5)]
        if any(len(vector) != 3 for vector in result.lattice):
            raise ValueError("lattice vectors must have three components")
        a, b, c = result.lattice
        determinant = a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0])
        if not all(math.isfinite(x) for row in result.lattice for x in row) or not math.isfinite(determinant) or determinant == 0:
            raise ValueError("lattice must be finite and nonsingular")
        cursor = 5
        candidate = lines[cursor].split()
        if all(re.fullmatch(r"[+-]?\d+", token) for token in candidate):
            result.counts = [int(token) for token in candidate]
        else:
            result.species = candidate
            cursor += 1
            result.counts = [int(token) for token in lines[cursor].split()]
        cursor += 1
        if cursor < len(lines) and lines[cursor].lower().startswith("s"):
            result.selective_dynamics = True
            cursor += 1
        if cursor >= len(lines):
            raise ValueError("missing coordinate mode")
        if not lines[cursor].lower().startswith(("c", "k", "d")):
            raise ValueError("unrecognized coordinate mode")
        result.coordinate_mode = "cartesian" if lines[cursor].lower().startswith(("c", "k")) else "direct"
        cursor += 1
        result.atom_count = sum(result.counts)
        if result.atom_count <= 0 or not result.counts or any(n < 0 for n in result.counts):
            raise ValueError("atom counts must be nonnegative with positive total")
        if result.species and len(result.species) != len(result.counts):
            raise ValueError("species/count lengths differ")
        if len(lines) < cursor + result.atom_count:
            raise ValueError("coordinate rows are incomplete")
        for row in lines[cursor:cursor + result.atom_count]:
            tokens = row.split()
            coords = _floats(" ".join(tokens[:3]))
            if len(coords) != 3 or not all(math.isfinite(x) for x in coords):
                raise ValueError("coordinates must contain three finite numbers")
            if result.selective_dynamics and (len(tokens) < 6 or any(t.upper() not in {"T", "F"} for t in tokens[3:6])):
                raise ValueError("selective dynamics requires three T/F flags")
        result.valid = True
    except (ValueError, IndexError) as exc:
        result.issues.append(str(exc))
    return result


def parse_poscar_file(path: str | Path) -> PoscarMetadata:
    return parse_poscar_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def parse_kpoints_text(text: str) -> KpointsMetadata:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    result = KpointsMetadata(comment=lines[0] if lines else "")
    if len(lines) < 3:
        result.issues.append("KPOINTS has too few lines")
        return result
    try:
        count = int(lines[1])
        mode_line = lines[2].lower()
        result.mode = "line" if mode_line.startswith("l") else ("gamma" if mode_line.startswith("g") else ("monkhorst-pack" if mode_line.startswith("m") else ("auto" if mode_line.startswith("a") else "explicit")))
        if result.mode in {"gamma", "monkhorst-pack"}:
            result.mesh = [int(value) for value in lines[3].split("!")[0].split()]
            result.shift = _floats(lines[4].split("!")[0]) if len(lines) > 4 else [0.0, 0.0, 0.0]
            result.valid = count <= 0 and len(result.mesh) == 3 and all(value > 0 for value in result.mesh) and len(result.shift) == 3 and all(math.isfinite(x) for x in result.shift)
        elif result.mode == "line":
            result.points = [_floats(" ".join(line.split("!")[0].split()[:3])) for line in lines[4:]]
            result.labels = [line.split("!")[-1].strip() for line in lines[4:] if "!" in line]
            result.valid = count > 0 and lines[3].lower().startswith(("r", "c", "k")) and len(result.points) >= 2 and len(result.points) % 2 == 0 and all(len(p) == 3 and all(math.isfinite(x) for x in p) for p in result.points)
        elif result.mode == "auto":
            length = float(lines[3])
            result.valid = count <= 0 and math.isfinite(length) and length > 0
        else:
            result.points = [_floats(" ".join(line.split("!")[0].split()[:4])) for line in lines[3:3 + max(count, 0)]]
            result.valid = mode_line.startswith(("r", "c", "k")) and count == len(result.points) and count > 0 and all(len(p) == 4 and all(math.isfinite(x) for x in p) for p in result.points)
        if not result.valid:
            result.issues.append("KPOINTS content is incomplete or inconsistent")
    except (ValueError, IndexError) as exc:
        result.issues.append(str(exc))
    return result


def parse_kpoints_file(path: str | Path) -> KpointsMetadata:
    return parse_kpoints_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def parse_pseudopotential_metadata(text: str) -> PseudopotentialMetadata:
    result = PseudopotentialMetadata()
    current_title: str | None = None
    current_enmax: float | None = None
    current_enmin: float | None = None
    title_pattern = re.compile(r"TITEL\s*=\s*(.*)", re.IGNORECASE)
    value_pattern = re.compile(r"(ENMAX|ENMIN)\s*=\s*([-+]?\d+(?:\.\d*)?(?:[EeDd][-+]?\d+)?)", re.IGNORECASE)
    for line in text.splitlines():
        title_match = title_pattern.search(line)
        if title_match:
            if current_title is not None:
                result.titles.append(current_title)
                result.enmax.append(current_enmax)
                result.enmin.append(current_enmin)
            current_title = title_match.group(1).strip()
            current_enmax = current_enmin = None
            tokens = current_title.split()
            element = next((token.split("_")[0] for token in tokens if re.fullmatch(r"[A-Z][a-z]?(?:_[A-Za-z0-9]+)*", token)), None)
            result.species.append(element or "unknown")
            continue
        for value_match in value_pattern.finditer(line):
            if current_title is None:
                continue
            value = float(value_match.group(2).replace("D", "E").replace("d", "e"))
            if value_match.group(1).upper() == "ENMAX":
                current_enmax = value
            else:
                current_enmin = value
    if current_title is not None:
        result.titles.append(current_title)
        result.enmax.append(current_enmax)
        result.enmin.append(current_enmin)
    if not result.titles:
        result.issues.append("no TITEL records found; only local metadata can be checked")
    return result


def parse_pseudopotential_file(path: str | Path) -> PseudopotentialMetadata:
    return parse_pseudopotential_metadata(Path(path).read_text(encoding="utf-8", errors="replace"))
