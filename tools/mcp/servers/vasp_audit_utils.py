from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

JsonDict = dict[str, Any]


def normalize_family(family: str) -> str:
    value = family.strip().lower().replace("-", "_")
    aliases = {
        "band": "dos_band",
        "dos": "dos_band",
        "dosband": "dos_band",
        "ci_neb": "neb",
        "cineb": "neb",
        "md": "aimd",
        "molecular_dynamics": "aimd",
        "soc": "soc_magnetism",
        "magnetism": "soc_magnetism",
        "hse": "hybrid",
        "hse06": "hybrid",
        "gw": "hybrid",
        "rpa": "hybrid",
    }
    return aliases.get(value, value)


def inventory_files(workdir: Path) -> JsonDict:
    names = [
        "INCAR",
        "POSCAR",
        "POTCAR",
        "KPOINTS",
        "OUTCAR",
        "OSZICAR",
        "CONTCAR",
        "vasprun.xml",
        "vasp.err",
        "WAVECAR",
        "CHGCAR",
        "STOPCAR",
        "AECCAR0",
        "AECCAR2",
        "DOSCAR",
        "EIGENVAL",
        "PROCAR",
        "XDATCAR",
        "FORCE_CONSTANTS",
        "LOCPOT",
        "ELFCAR",
    ]
    remote_manifest = read_remote_snapshot_manifest(workdir)
    files = {}
    for name in names:
        path = workdir / name
        files[name] = file_record(path, remote_manifest.get(name))
    return files


def read_remote_snapshot_manifest(workdir: Path) -> JsonDict:
    path = workdir / ".chem_remote_snapshot_manifest.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {}
    files = data.get("files") if isinstance(data, dict) else {}
    return files if isinstance(files, dict) else {}


def file_record(path: Path, remote_metadata: JsonDict | None = None) -> JsonDict:
    if not path.exists():
        if remote_metadata and remote_metadata.get("exists"):
            return {
                "path": str(path),
                "exists": True,
                "size": remote_metadata.get("size") or 0,
                "sha256": None,
                "fetched": False,
                "remote_reason": remote_metadata.get("reason"),
            }
        return {"path": str(path), "exists": False, "size": 0, "sha256": None}
    size = path.stat().st_size
    digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return {"path": str(path), "exists": True, "size": size, "sha256": digest, "fetched": True}


def read_runbook(workdir: Path, raw: object) -> str:
    if raw:
        candidate = Path(str(raw))
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="replace")
        return str(raw)
    for name in ["runbook.md", "README.md", "metadata.md"]:
        path = workdir / name
        if path.exists():
            return path.read_text(encoding="utf-8", errors="replace")
    return ""


def read_metadata(workdir: Path, raw: object) -> JsonDict:
    candidates = []
    if raw:
        candidates.append(Path(str(raw)))
    candidates.extend([workdir / "metadata.json", workdir / "run_metadata.json"])
    for path in candidates:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8", errors="replace"))
            except json.JSONDecodeError:
                return {"_parse_error": str(path)}
    return {}


def parse_incar(path: Path) -> JsonDict:
    settings: dict[str, str] = {}
    if not path.exists():
        return {"exists": False, "settings": settings}
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.split("#", 1)[0].split("!", 1)[0].strip()
        if "=" in line:
            key, value = line.split("=", 1)
            settings[key.strip().upper()] = value.strip()
    return {"exists": True, "settings": settings}


def parse_kpoints(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "parseable": False, "mesh": None, "line_mode": False}
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    mesh = None
    for line in lines:
        parts = line.split()
        if len(parts) >= 3 and all(re.fullmatch(r"[+-]?\d+", part) for part in parts[:3]):
            mesh = [int(part) for part in parts[:3]]
            break
    line_mode = any("line" in line.lower() for line in lines[:4])
    return {
        "exists": True,
        "parseable": bool(lines),
        "mode": lines[2] if len(lines) > 2 else None,
        "mesh": mesh,
        "line_mode": line_mode,
    }


def parse_poscar(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "parseable": False, "problems": ["missing"]}
    problems = []
    try:
        raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        lines = [line.strip() for line in raw_lines if line.strip()]
        if len(lines) < 8:
            return {"exists": True, "parseable": False, "problems": ["too_short"]}
        scale = float(lines[1].split()[0])
        lattice = [
            [float(value) * scale for value in lines[index].split()[:3]] for index in range(2, 5)
        ]
        volume = determinant(lattice)
        symbols = lines[5].split()
        counts = [int(float(value)) for value in lines[6].split()]
        if len(symbols) != len(counts):
            problems.append("symbol_count_length_mismatch")
        cursor = 7
        selective = lines[cursor].lower().startswith("s")
        if selective:
            cursor += 1
        coordinate_mode = lines[cursor].lower()
        cursor += 1
        atom_count = sum(counts)
        coord_lines = lines[cursor : cursor + atom_count]
        if len(coord_lines) != atom_count:
            problems.append("coordinate_count_mismatch")
        coordinates = [[float(value) for value in line.split()[:3]] for line in coord_lines]
        if any(not math.isfinite(value) for coord in coordinates for value in coord):
            problems.append("nonfinite_coordinate")
        selective_flags_ok = True
        if selective:
            for line in coord_lines:
                parts = line.split()
                if len(parts) < 6 or not all(part[0].upper() in {"T", "F"} for part in parts[3:6]):
                    selective_flags_ok = False
        if coordinate_mode.startswith("d"):
            fractional = coordinates
            cartesian = [frac_to_cart(coord, lattice) for coord in coordinates]
        else:
            cartesian = [[value * scale for value in coord] for coord in coordinates]
            fractional = [cart_to_frac(coord, lattice) for coord in cartesian]
        return {
            "exists": True,
            "parseable": not problems,
            "path": str(path),
            "symbols": symbols,
            "counts": counts,
            "atom_count": atom_count,
            "coordinate_mode": "Direct" if coordinate_mode.startswith("d") else "Cartesian",
            "selective_dynamics": selective,
            "selective_flags_ok": selective_flags_ok,
            "volume": volume,
            "lattice": lattice,
            "fractional": fractional,
            "cartesian": cartesian,
            "min_distance": min_distance(cartesian),
            "z_span": z_span(cartesian),
            "vacuum_thickness": vacuum_thickness(lattice, cartesian),
            "problems": problems,
        }
    except Exception as exc:
        return {
            "exists": True,
            "parseable": False,
            "path": str(path),
            "problems": [f"parse_error:{type(exc).__name__}"],
        }


def parse_potcar(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "symbols": [], "entry_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = [
        match.group(1) for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text)
    ]
    if not symbols:
        symbols = [
            match.group(1)
            for match in re.finditer(r"TITEL\s*=\s*PAW(?:_[A-Z]+)?\s+([A-Za-z][A-Za-z]?)\b", text)
        ]
    enmax = [
        float(match.group(1)) for match in re.finditer(r"ENMAX\s*=\s*([+-]?(?:\d+\.\d+|\d+))", text)
    ]
    enmin = [
        float(match.group(1)) for match in re.finditer(r"ENMIN\s*=\s*([+-]?(?:\d+\.\d+|\d+))", text)
    ]
    titles = re.findall(r"^\s*TITEL\s*=\s*(.+)$", text, flags=re.I | re.M)
    return {
        "exists": True,
        "path": str(path),
        "symbols": symbols,
        "entry_count": len(symbols),
        "enmax": enmax,
        "enmin": enmin,
        "titles": titles,
    }


def parse_outcar(path: Path) -> JsonDict:
    if not path.exists() and (path.parent / f"{path.name}.tail").exists():
        path = path.parent / f"{path.name}.tail"
    if not path.exists():
        return {"exists": False}
    text = read_bounded(path, 2_000_000)
    lower = text.lower()
    return {
        "exists": True,
        "completed": "general timing and accounting informations" in lower
        or "voluntary context switches" in lower,
        "reached_required_accuracy": "reached required accuracy" in lower,
        "nelm_reached": bool(
            re.search(r"\bNELM\b.*(?:reached|exceeded)|reached.*\bNELM\b", text, re.I)
        ),
        "fatal_markers": fatal_markers(text),
        "toten": last_float(
            text, r"free\s+energy\s+TOTEN\s*=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)"
        ),
        "max_force": parse_max_force(text),
    }


def parse_oszicar(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "ionic_step_count": 0, "electronic_step_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    ionic = re.findall(r"^\s*\d+\s+F=", text, flags=re.M)
    electronic = re.findall(r"^\s*(?:DAV|RMM|CG)\s*:", text, flags=re.M)
    temperatures = [
        float(match.group(1)) for match in re.finditer(r"\bT=\s*([+-]?\d+(?:\.\d+)?)", text)
    ]
    energies = [
        float(match.group(1))
        for match in re.finditer(
            r"\b(?:F|E0|E)=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)", text
        )
    ]
    return {
        "exists": True,
        "ionic_step_count": len(ionic),
        "electronic_step_count": len(electronic),
        "last_energy": energies[-1] if energies else None,
        "temperature_first": temperatures[0] if temperatures else None,
        "temperature_last": temperatures[-1] if temperatures else None,
    }


def parse_scheduler_script(workdir: Path) -> JsonDict:
    candidates = [workdir / name for name in scheduler_script_names()]
    if workdir.exists():
        for pattern in scheduler_script_globs():
            candidates.extend(sorted(workdir.glob(pattern)))
    seen: set[Path] = set()
    candidates = [
        candidate for candidate in candidates if not (candidate in seen or seen.add(candidate))
    ]
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None:
        return {"exists": False, "path": None}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {
        "exists": True,
        "path": str(path),
        "script_kind": scheduler_script_kind(path),
        "has_sbatch": "#SBATCH" in text,
        "has_module": bool(re.search(r"\bmodule\s+load\b", text)),
        "has_vasp_executable": bool(re.search(r"\bvasp_(?:std|gam|ncl)\b|\bvasp\b", text)),
        "has_walltime": bool(re.search(r"#SBATCH\s+(?:-t|--time)", text)),
        "has_ntasks": bool(re.search(r"#SBATCH\s+(?:-n|--ntasks)", text)),
        "has_nodes": bool(re.search(r"#SBATCH\s+(?:-N|--nodes)", text)),
    }


def scheduler_script_names() -> list[str]:
    return [
        "sub.vasp",
        "slurm.sh",
        "submit.sh",
        "job.sh",
        "run.sh",
        "submit.slurm",
        "job.slurm",
        "run.slurm",
        "submit.sbatch",
        "job.sbatch",
    ]


def scheduler_script_globs() -> list[str]:
    return ["*.slurm", "*.sbatch", "*.vasp"]


def scheduler_script_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".vasp":
        return "vasp_submit"
    if suffix in {".slurm", ".sbatch"}:
        return "slurm_submit"
    return "shell_submit"


def text_key_hits(text: str) -> JsonDict:
    lower = text.lower()
    keys = [
        "stage_id",
        "logical_item",
        "parent_stage",
        "input_source",
        "job_id",
        "node",
        "submitted_at",
        "completed_at",
        "runtime",
        "method_profile",
        "task_family",
        "site",
        "site_id",
        "anchor",
        "miller",
        "layers",
        "fixed_layer",
        "clean_parent",
        "gas_reference",
        "adsorption_energy_formula",
        "energy_unit",
        "energy_source",
    ]
    return {key: key in lower for key in keys}


def read_bounded(path: Path, max_bytes: int) -> str:
    data = path.read_bytes()
    return data[-max_bytes:].decode("utf-8", errors="replace")


def fatal_markers(text: str) -> list[str]:
    patterns = {
        "zbrent_fatal_error": r"\bZBRENT\b.*\bfatal\b",
        "mpi_abort": r"\bMPI_Abort\b",
        "edddav": r"\bEDDDAV\b",
        "eddrmm": r"\bEDDRMM\b",
        "brmix": r"\bBRMIX\b",
        "node_fail": r"\bNODE_FAIL\b",
        "oom": r"\bout\s+of\s+memory\b|\bOOM\b",
        "timeout": r"\bTIMEOUT\b|time\s+limit",
    }
    return [marker for marker, pattern in patterns.items() if re.search(pattern, text, flags=re.I)]


def fatal_stderr(context: JsonDict) -> bool:
    err = context["workdir"] / "vasp.err"
    if not err.exists() or err.stat().st_size == 0:
        return False
    return bool(fatal_markers(read_bounded(err, 200_000)))


def determinant(matrix: list[list[float]]) -> float:
    return (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    )


def invert_3x3(matrix: list[list[float]], det: float) -> list[list[float]]:
    a = matrix
    return [
        [
            (a[1][1] * a[2][2] - a[1][2] * a[2][1]) / det,
            (a[0][2] * a[2][1] - a[0][1] * a[2][2]) / det,
            (a[0][1] * a[1][2] - a[0][2] * a[1][1]) / det,
        ],
        [
            (a[1][2] * a[2][0] - a[1][0] * a[2][2]) / det,
            (a[0][0] * a[2][2] - a[0][2] * a[2][0]) / det,
            (a[0][2] * a[1][0] - a[0][0] * a[1][2]) / det,
        ],
        [
            (a[1][0] * a[2][1] - a[1][1] * a[2][0]) / det,
            (a[0][1] * a[2][0] - a[0][0] * a[2][1]) / det,
            (a[0][0] * a[1][1] - a[0][1] * a[1][0]) / det,
        ],
    ]


def frac_to_cart(frac: list[float], lattice: list[list[float]]) -> list[float]:
    return [
        frac[0] * lattice[0][axis] + frac[1] * lattice[1][axis] + frac[2] * lattice[2][axis]
        for axis in range(3)
    ]


def cart_to_frac(cart: list[float], lattice: list[list[float]]) -> list[float]:
    det = determinant(lattice)
    if abs(det) < 1e-12:
        raise ValueError("singular lattice")
    inverse = invert_3x3(lattice, det)
    return [
        cart[0] * inverse[0][axis] + cart[1] * inverse[1][axis] + cart[2] * inverse[2][axis]
        for axis in range(3)
    ]


def min_distance(cartesian: list[list[float]]) -> float | None:
    nearest = None
    for index, a in enumerate(cartesian):
        for b in cartesian[index + 1 :]:
            distance = math.sqrt(sum((a[axis] - b[axis]) ** 2 for axis in range(3)))
            nearest = distance if nearest is None else min(nearest, distance)
    return nearest


def z_span(cartesian: list[list[float]]) -> float | None:
    if not cartesian:
        return None
    values = [coord[2] for coord in cartesian]
    return max(values) - min(values)


def vacuum_thickness(lattice: list[list[float]], cartesian: list[list[float]]) -> float | None:
    span = z_span(cartesian)
    if span is None:
        return None
    return lattice_length(lattice[2]) - span


def lattice_length(row: list[float]) -> float:
    return math.sqrt(sum(value * value for value in row))


def last_float(text: str, pattern: str) -> float | None:
    matches = re.findall(pattern, text, flags=re.I)
    return float(matches[-1]) if matches else None


def parse_max_force(text: str) -> float | None:
    max_force = None
    in_force_block = False
    for line in text.splitlines():
        summary_match = re.search(
            r"FORCES\s+max\s+atom\s+([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
            line,
            flags=re.I,
        )
        if summary_match:
            try:
                value = float(summary_match.group(1))
            except ValueError:
                continue
            if not math.isfinite(value):
                continue
            max_force = value if max_force is None else max(max_force, value)
            continue
        if "TOTAL-FORCE" in line.upper():
            in_force_block = True
            continue
        if not in_force_block:
            continue
        stripped = line.strip()
        if not stripped:
            in_force_block = False
            continue
        if set(stripped) <= {"-"}:
            continue
        values = [
            float(match)
            for match in re.findall(r"[+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?", line)
        ]
        if len(values) >= 6:
            fx, fy, fz = values[3:6]
            if not all(math.isfinite(value) for value in (fx, fy, fz)):
                continue
            norm = math.sqrt(fx * fx + fy * fy + fz * fz)
            max_force = norm if max_force is None else max(max_force, norm)
    return max_force


def int_or_none(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value.split()[0]))
    except (ValueError, IndexError):
        return None


def normalized_value(value: str | None) -> str | None:
    if value is None:
        return None
    return value.split()[0].strip().strip(".").upper()


def truthy(value: str | None) -> bool:
    return normalized_value(value) in {"T", "TRUE", "1", "YES"}


def recommended_followup_tools(sections: dict[str, JsonDict]) -> list[JsonDict]:
    routes = {
        "structure_format": {
            "mcp": "chem-structure",
            "tools": [
                "structure_scientific_preflight_by_task_family",
                "structure_adsorption_preflight",
                "structure_build_slab",
            ],
        },
        "geometry_reasonableness": {
            "mcp": "chem-structure",
            "tools": ["structure_scientific_preflight_by_task_family"],
        },
        "adsorption_site": {
            "mcp": "chem-structure",
            "tools": ["structure_adsorption_preflight", "structure_adsorption_batch_preflight"],
        },
        "slab_surface": {
            "mcp": "chem-structure",
            "tools": ["structure_build_slab", "structure_scientific_preflight_by_task_family"],
        },
        "interface_heterostructure": {
            "mcp": "chem-structure",
            "tools": ["structure_build_interface", "structure_scientific_preflight_by_task_family"],
        },
        "defect_dopant": {
            "mcp": "chem-defect",
            "tools": ["defect_python_probe", "defect_run_tool"],
        },
        "kpoints": {
            "mcp": "chem-vaspkit-vtst",
            "tools": ["vaspkit_run"],
        },
        "slurm_submit": {
            "mcp": "chem-remote-cluster",
            "tools": ["remote_cluster_profile", "remote_cluster_scheduler"],
        },
        "neb": {
            "mcp": "chem-vaspkit-vtst",
            "tools": ["vtst_neb_smoke", "vaspkit_run"],
        },
        "dos_band": {
            "mcp": "chem-electronic-post",
            "tools": ["sumo_band_dos_render", "pyprocar_band_dos_render"],
        },
        "aimd": {
            "mcp": "chem-md-analysis",
            "tools": ["md_analysis_profile", "md_rdf_or_msd"],
        },
        "phonon": {
            "mcp": "chem-electronic-post",
            "tools": ["phonopy_run_and_parse"],
        },
        "postprocess_readiness": {
            "mcp": "chem-electronic-post",
            "tools": [
                "bader_run_and_parse",
                "lobster_run_and_parse",
                "phonopy_run_and_parse",
                "sumo_band_dos_render",
            ],
        },
        "energy_analysis": {
            "mcp": "chem-knowledge-claim",
            "tools": ["knowledge_claim_packet"],
        },
    }
    followups = []
    for section_id, section in sections.items():
        if section.get("status") == "PASS" or section_id not in routes:
            continue
        route = routes[section_id]
        followups.append(
            {
                "section": section_id,
                "status": section["status"],
                "owner_mcp": route["mcp"],
                "tools": route["tools"],
                "reason": "section has non-PASS findings owned by a specialized MCP",
            }
        )
    return followups


def compact_parsed(parsed: JsonDict) -> JsonDict:
    poscar = parsed["poscar"]
    contcar = parsed["contcar"]
    return {
        "incar": parsed["incar"],
        "kpoints": parsed["kpoints"],
        "poscar": {
            key: poscar.get(key)
            for key in [
                "exists",
                "parseable",
                "symbols",
                "counts",
                "atom_count",
                "coordinate_mode",
                "selective_dynamics",
                "volume",
                "min_distance",
                "vacuum_thickness",
                "problems",
            ]
        },
        "contcar": {
            key: contcar.get(key)
            for key in [
                "exists",
                "parseable",
                "symbols",
                "counts",
                "atom_count",
                "coordinate_mode",
                "volume",
                "min_distance",
                "problems",
            ]
        },
        "potcar": parsed["potcar"],
        "outcar": parsed["outcar"],
        "oszicar": parsed["oszicar"],
        "scheduler": parsed["scheduler"],
        "runbook_keys": parsed["runbook_keys"],
    }
