"""Pure parsing of existing VASPKIT and VTST text outputs."""
from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_operation_values import parse_float_values as parse_float_values


def parse_vaspkit_doscar(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "point_count": 0, "fermi_energy": None}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header_values = parse_float_values(lines[5]) if len(lines) > 5 else []
    point_count = int(header_values[2]) if len(header_values) >= 3 else max(0, len(lines) - 6)
    fermi = header_values[3] if len(header_values) >= 4 else None
    numeric_rows = [line for line in lines[6:] if len(parse_float_values(line)) >= 2]
    return {
        "exists": True,
        "path": str(path),
        "point_count": min(point_count, len(numeric_rows)) if point_count else len(numeric_rows),
        "fermi_energy": fermi,
    }


def parse_vaspkit_eigenval(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "band_gap": None}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    rows = [values for line in lines[6:] if len(values := parse_float_values(line)) >= 3]
    occupied = [values[1] for values in rows if values[-1] > 0.5]
    unoccupied = [values[1] for values in rows if values[-1] <= 0.5]
    band_gap = min(unoccupied) - max(occupied) if occupied and unoccupied else None
    return {"exists": True, "path": str(path), "row_count": len(rows), "band_gap": band_gap}


def parse_vtst_neb(workdir: Path) -> JsonDict:
    image_dirs = sorted(
        path for path in workdir.iterdir() if path.is_dir() and re.fullmatch(r"\d{2}", path.name)
    )
    neb_path = workdir / "neb.dat"
    if not neb_path.exists():
        neb_path = workdir / "NEB.dat"
    neb_points = []
    if neb_path.exists():
        for line in neb_path.read_text(encoding="utf-8", errors="replace").splitlines():
            values = parse_float_values(line)
            if len(values) >= 2:
                neb_points.append({"reaction_coordinate": values[0], "energy": values[1]})
    energies = [point["energy"] for point in neb_points]
    barrier = max(energies) - energies[0] if energies else None
    images = []
    for image_dir in image_dirs:
        force = None
        outcar = image_dir / "OUTCAR"
        if outcar.exists():
            force = parse_max_force_from_text(outcar.read_text(encoding="utf-8", errors="replace"))
        images.append(
            {
                "image": image_dir.name,
                "has_poscar": (image_dir / "POSCAR").exists(),
                "has_oszicar": (image_dir / "OSZICAR").exists(),
                "has_outcar": outcar.exists(),
                "max_force": force,
            }
        )
    return {
        "workdir": str(workdir),
        "image_count": len(image_dirs),
        "images": images,
        "neb_dat": {"path": str(neb_path), "exists": neb_path.exists(), "points": neb_points},
        "barrier": barrier,
    }


def parse_max_force_from_text(text: str) -> float | None:
    max_force = None
    for line in text.splitlines():
        values = parse_float_values(line)
        if len(values) >= 6:
            fx, fy, fz = values[-3:]
            norm = (fx * fx + fy * fy + fz * fz) ** 0.5
            max_force = norm if max_force is None else max(max_force, norm)
    return max_force
