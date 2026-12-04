"""Shared native input checks and batch rendering for daily project use."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

from chem_compute_core.runtime_support import JsonDict, quote_linux

from chem_compute_vasp.text_output import collect_outcar_error_markers, detect_nelm_reached


def build_vasp_submit_runtime(
    arguments: JsonDict, node_strategy: JsonDict, *, family: str
) -> JsonDict:
    resources = dict(arguments.get("resources") or {})
    policy = vasp_submit_resource_policy(family)
    cpus = positive_int(node_strategy.get("cpus"), default=32)
    return {
        "nodes": positive_int(resources.get("nodes"), default=int(policy["default_nodes"])),
        "ntasks": positive_int(resources.get("ntasks") or resources.get("cores"), default=cpus),
        "walltime": str(resources.get("walltime") or policy["default_walltime"]),
        "resource_policy": policy,
    }

def render_vasp_slurm_script(
    *,
    workdir: str,
    job_name: str,
    partition: str,
    node: str,
    runtime: JsonDict,
    module: str,
    executable: str,
) -> str:
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#SBATCH --job-name={job_name}",
            f"#SBATCH --partition={partition}",
            f"#SBATCH --nodes={runtime['nodes']}",
            f"#SBATCH --ntasks={runtime['ntasks']}",
            f"#SBATCH --nodelist={node}",
            f"#SBATCH --chdir={workdir}",
            f"#SBATCH --time={runtime['walltime']}",
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            "test -s INCAR",
            "test -s POSCAR",
            "test -s KPOINTS",
            "test -s POTCAR",
            f"module load {module}",
            f"srun {executable}",
            "",
        ]
    )

def parse_potcar_metadata(path: Path) -> JsonDict:
    if not path.exists() or not path.is_file():
        return {
            "byte_size": None,
            "sha256": None,
            "symbols": [],
            "entry_count": 0,
            "dataset_end_count": 0,
            "potential_family": None,
            "potential_mapping": None,
            "family_source": "unknown",
            "mapping_source": "unknown",
        }
    return parse_potcar_metadata_bytes(path.read_bytes())

def parse_potcar_metadata_bytes(raw: bytes) -> JsonDict:
    text = raw.decode("latin-1")
    symbols = [
        match.group(1) for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text)
    ]
    titles = re.findall(
        r"(?m)^\s*TITEL\s*=\s*(PAW(?:_[A-Z0-9]+)*)\s+([A-Za-z][A-Za-z0-9_]*)\b",
        text,
    )
    dataset_end_count = len(re.findall(r"(?im)^\s*End of Dataset\s*$", text))
    if not symbols and titles:
        symbols = [match.group(0) for _, name in titles if (match := re.match(r"[A-Za-z]+", name)) is not None]
    families = sorted({family.upper() for family, _ in titles})
    family = families[0] if len(families) == 1 else None
    mapping = None
    if titles and len(titles) == len(symbols):
        mapping = [
            {"element": symbol, "potential": title[1]}
            for symbol, title in zip(symbols, titles)  # noqa: B905
        ]
    return {
        "byte_size": len(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "symbols": symbols,
        "entry_count": len(symbols),
        "dataset_end_count": dataset_end_count,
        "potential_family": family,
        "potential_mapping": mapping,
        "family_source": "potcar_title" if family else "unknown",
        "mapping_source": "potcar_title" if mapping else "unknown",
    }


def vasp_submit_resource_policy(family: str) -> JsonDict:
    policies: dict[str, JsonDict] = {
        "static": {
            "priority_class": "standard",
            "default_walltime": "08:00:00",
            "default_nodes": 1,
            "min_cpus": 32,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "relax": {
            "priority_class": "expensive",
            "default_walltime": "24:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "neb": {
            "priority_class": "very_expensive",
            "default_walltime": "48:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "dos_band": {
            "priority_class": "standard",
            "default_walltime": "12:00:00",
            "default_nodes": 1,
            "min_cpus": 32,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "phonon": {
            "priority_class": "expensive",
            "default_walltime": "48:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "aimd": {
            "priority_class": "very_expensive",
            "default_walltime": "72:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "soc_magnetism": {
            "priority_class": "expensive",
            "default_walltime": "24:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "charge_post": {
            "priority_class": "standard",
            "default_walltime": "04:00:00",
            "default_nodes": 1,
            "min_cpus": 32,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "defect": {
            "priority_class": "expensive",
            "default_walltime": "36:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores"],
        },
        "hybrid": {
            "priority_class": "very_expensive",
            "default_walltime": "72:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "elastic_eos": {
            "priority_class": "expensive",
            "default_walltime": "48:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores"],
        },
        "restart": {
            "priority_class": "standard",
            "default_walltime": "24:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
    }
    normalized = normalize_task_family(family)
    policy = dict(policies.get(normalized, policies["relax"]))
    policy["family"] = normalized
    return policy

def positive_int(value: object, *, default: int) -> int:
    try:
        parsed = int(str(value))
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def normalize_task_family(family: str) -> str:
    aliases = {
        "band": "dos_band",
        "dos": "dos_band",
        "dosband": "dos_band",
        "continuation": "restart",
        "continue": "restart",
        "cont": "restart",
        "recover": "restart",
        "recovery": "restart",
        "ci_neb": "neb",
        "cineb": "neb",
        "md": "aimd",
        "molecular_dynamics": "aimd",
        "soc": "soc_magnetism",
        "magnetism": "soc_magnetism",
        "charge": "charge_post",
        "bader": "charge_post",
        "elf": "charge_post",
        "locpot": "charge_post",
        "eos": "elastic_eos",
        "elastic": "elastic_eos",
        "hse": "hybrid",
        "gw": "hybrid",
        "rpa": "hybrid",
        "adsorption_relax": "adsorption",
        "adsorbate_relax": "adsorption",
        "surface_adsorption_relax": "adsorption",
    }
    return aliases.get(family, family)


def summarize_outcar_tail(text: str) -> JsonDict:
    lower = text.lower()
    return {
        "completed": "general timing and accounting informations" in lower
        or "voluntary context switches" in lower,
        "reached_required_accuracy": "reached required accuracy" in lower,
        "nelm_reached": detect_nelm_reached(text),
        "error_markers": collect_outcar_error_markers(text),
    }

def parse_toten_energy(text: str) -> float | None:
    return last_finite_record_float(text, r"free[ \t]+energy[ \t]+TOTEN[ \t]*=")

def last_finite_record_float(text: str, marker_pattern: str) -> float | None:
    """Select the last record, then validate its whole numeric token on that line."""
    token = None
    for match in re.finditer(marker_pattern + r"[ \t]*(?P<record_value>\S*)", text, re.I):
        token = match.group("record_value")
    if token is None or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?", token):
        return None
    value = float(token)
    return value if math.isfinite(value) else None

def check_static(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if int_or_none(incar.get("NSW")) not in {0, None}:
        blockers.append("static_requires_nsw_zero")
    if mode != "preflight" and "OSZICAR" not in files:
        blockers.append("missing_oszicar")
    if mode != "preflight" and "OUTCAR" not in files and "vasprun.xml" not in files:
        blockers.append("missing_static_output")
    outcar_text = (
        files["OUTCAR"].read_text(encoding="utf-8", errors="replace") if "OUTCAR" in files else ""
    )
    outcar_summary = summarize_outcar_tail(outcar_text) if outcar_text else {}
    energy = parse_toten_energy(outcar_text) if outcar_text else None
    if mode != "preflight" and "OUTCAR" in files and not outcar_summary.get("completed"):
        blockers.append("static_outcar_not_normally_terminated")
    if mode != "preflight" and "OUTCAR" in files and energy is None:
        blockers.append("static_energy_unparseable")
    if diagnosis.get("failure_class") not in {
        "converged",
        "not_enough_output",
        "converged_missing_contcar",
        "completed_without_required_accuracy",
    }:
        warnings.append("static_diagnosis_not_clean")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "outputs": existing_names(
                files, ["OUTCAR", "OSZICAR", "vasprun.xml", "CHGCAR", "WAVECAR"]
            ),
            "normal_termination": bool(outcar_summary.get("completed")),
            "energy_ev": energy,
        },
    }

def check_relax(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if int_or_none(incar.get("NSW")) in {None, 0}:
        blockers.append("relax_requires_ionic_steps")
    if mode != "preflight" and "CONTCAR" not in files:
        blockers.append("missing_contcar")
    if mode != "preflight" and "OSZICAR" not in files:
        blockers.append("missing_oszicar")
    if diagnosis.get("failure_class") not in {"converged", "not_enough_output"}:
        warnings.append("relax_diagnosis_not_clean")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "outputs": existing_names(files, ["CONTCAR", "OUTCAR", "OSZICAR", "vasprun.xml"])
        },
    }

def existing_names(files: dict[str, Path], names: list[str]) -> list[str]:
    return [name for name in names if name in files]

def int_or_none(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value.split()[0]))
    except (ValueError, IndexError):
        return None
