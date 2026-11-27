"""Shared native input checks and batch rendering for daily project use."""

from __future__ import annotations

import re
from pathlib import Path

from chem_compute_core.runtime_support import JsonDict, quote_linux

from chem_compute_gaussian import toolkit


def _memory_mb(value: str) -> int:
    match = re.fullmatch(r"(\d+)([KMGT])B?", value.strip(), re.I)
    return (
        int(int(match[1]) * {"K": 1 / 1024, "M": 1, "G": 1024, "T": 1048576}[match[2].upper()])
        if match
        else 0
    )

def _input_checks(text: str, resources: JsonDict) -> tuple[JsonDict, list[str], list[str]]:
    audit = toolkit.audit_input_text({"text": text})
    blockers = list(audit.get("blockers") or [])
    directives: dict[str, str] = {}
    for line in text.splitlines():
        if line.strip().startswith("%"):
            match = re.fullmatch(r"\s*%([A-Za-z0-9_]+)\s*=\s*(.+?)\s*", line)
            if not match or match[1].lower() in directives:
                blockers.append("invalid_or_duplicate_link0")
            else:
                directives[match[1].lower()] = match[2]
    if set(directives) - {"nprocshared", "mem", "chk"}:
        blockers.append("daily_unsupported_link0_use_specialized_path")
    if directives.get("nprocshared") != str(resources["ntasks"]):
        blockers.append("link0_cpu_mismatch")
    if not re.fullmatch(r"\d+[KMGT]B", directives.get("mem", ""), re.I):
        blockers.append("gaussian_memory_requires_byte_unit")
    if not _memory_mb(directives.get("mem", "")) or _memory_mb(directives["mem"]) != _memory_mb(
        str(resources["mem"])
    ):
        blockers.append("link0_memory_mismatch")
    checkpoint = directives.get("chk")
    if checkpoint and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.chk", checkpoint, re.I):
        blockers.append("checkpoint_must_be_task_local_basename")
    if re.search(
        r"--link1--|\bexternal\s*=|\b(?:geom|guess)\s*=\s*(?:\(\s*)?(?:check|allcheck|read)",
        text,
        re.I,
    ) or any(line.strip().startswith("@") for line in text.splitlines()):
        blockers.append("daily_external_or_restart_input_requires_specialized_path")
    lines = text.splitlines()
    route: list[str] = []
    for line in lines:
        if line.strip().startswith("#") or route:
            if not line.strip():
                break
            route.append(line)
    if re.search(r"\boutput\b", " ".join(route), re.I):
        blockers.append("daily_explicit_output_requires_specialized_path")
    charge_index = next(
        (index for index, line in enumerate(lines) if re.fullmatch(r"\s*-?\d+\s+\d+\s*", line)),
        None,
    )
    geometry: list[str] = []
    if charge_index is not None:
        charge, multiplicity = map(int, lines[charge_index].split())
        if multiplicity < 1:
            blockers.append("invalid_multiplicity")
        spin = toolkit.audit_charge_multiplicity(
            {"charge": charge, "multiplicity": multiplicity}
        )
        blockers.extend(spin.get("blockers") or [])
        for line in lines[charge_index + 1 :]:
            if not line.strip():
                break
            geometry.append(line)
    if (
        not geometry
        or toolkit.gaussian_cartesian_atom_count(text) != len(geometry)
        or any(
            len(line.split()) != 4
            or not all(toolkit.token_is_float(token) for token in line.split()[1:])
            for line in geometry
        )
    ):
        blockers.append("daily_explicit_cartesian_geometry_required")
    if any(
        len(line.split()) == 4 and toolkit.token_is_int(line.split()[1])
        for line in geometry
    ):
        blockers.append("gaussian_cartesian_first_coordinate_requires_float")
        audit["geometry_hint"] = (
            "Gaussian can interpret an integer first coordinate as a freeze flag. "
            "Use an explicit floating-point coordinate such as 0.0 or 1e-3; the input was not rewritten."
        )
    return audit, blockers, [checkpoint] if checkpoint else []


def render_gaussian_batch_sbatch(
    *,
    task_name: str,
    input_file: str,
    partition: str | None,
    node: str | None,
    cpus: int,
    mem: str,
    scratch_root: str,
) -> str:
    lines = [
        "#!/bin/bash",
        f"#SBATCH --job-name={task_name}",
        f"#SBATCH --partition={partition}" if partition else None,
        "#SBATCH --nodes=1",
        "#SBATCH --ntasks=1",
        f"#SBATCH --cpus-per-task={cpus}",
        f"#SBATCH --mem={mem}" if mem and mem != "0" else None,
        "#SBATCH --exclusive",
        f"#SBATCH --nodelist={node}" if node else None,
        f"#SBATCH --output={task_name}.%j.out",
        f"#SBATCH --error={task_name}.%j.err",
        "",
        "set -euo pipefail",
        f"export GAUSS_SCRDIR={quote_linux(scratch_root)}/$SLURM_JOB_ID",
        'mkdir -p "$GAUSS_SCRDIR"',
        f"g16 < {quote_linux(input_file)} > {quote_linux(Path(input_file).stem + '.log')}",
    ]
    return "\n".join(line for line in lines if line is not None) + "\n"
