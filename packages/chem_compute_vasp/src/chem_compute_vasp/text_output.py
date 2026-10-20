from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any
from xml.parsers import expat

from chem_compute_core.log_stream import scan_text_log

JsonDict = dict[str, Any]


def stream_outcar_summary(path: Path, buffer_bytes: int = 2_000_000) -> JsonDict:
    summary: JsonDict = {
        "completed": False,
        "reached_required_accuracy": False,
        "nelm_reached": False,
        "error_markers": [],
        "version_line": None,
        "total_energy_ev": None,
        "max_force_ev_per_ang": None,
    }
    tail = ""
    in_force_block = False
    force_seen = False
    current_force = None

    def consume(text: str) -> None:
        nonlocal tail, in_force_block, force_seen, current_force
        window = tail + text
        lower = window.lower()
        summary["completed"] |= (
            "general timing and accounting informations" in lower
            or "voluntary context switches" in lower
        )
        summary["reached_required_accuracy"] |= "reached required accuracy" in lower
        summary["nelm_reached"] |= detect_nelm_reached(window)
        summary["error_markers"] = sorted(
            set(summary["error_markers"] + collect_outcar_error_markers(window))
        )
        if summary["version_line"] is None:
            summary["version_line"] = first_matching_line(text, "vasp.")
        for line in text.splitlines():
            energy = re.search(r"free\s+energy\s+TOTEN\s*=\s*([+\-\d.Ee]+)", line)
            if energy:
                summary["total_energy_ev"] = float(energy[1])
            if "TOTAL-FORCE" in line.upper():
                in_force_block, force_seen, current_force = True, False, None
                continue
            if in_force_block:
                parts = line.split()
                if len(parts) == 6:
                    try:
                        values = [float(value) for value in parts]
                    except ValueError:
                        values = []
                    if len(values) == 6 and all(math.isfinite(value) for value in values):
                        norm = math.hypot(*values[3:])
                        current_force = max(current_force or 0, norm)
                        force_seen = True
                        summary["max_force_ev_per_ang"] = current_force
                        continue
                if force_seen:
                    in_force_block = False
            force = re.search(r"FORCES\s+max\s+atom\s+([+\-\d.Ee]+)", line, re.I)
            if force:
                summary["max_force_ev_per_ang"] = float(force[1])
        tail = window[-512:]

    summary.update(scan_text_log(path, consume, buffer_bytes=buffer_bytes))
    return summary


def stream_vasprun_summary(path: Path, buffer_bytes: int = 2_000_000) -> JsonDict:
    """Parse XML events, keeping no calculation trees in memory."""
    parser = expat.ParserCreate()
    result: JsonDict = {
        "xml_root_seen": False,
        "calculation_count": 0,
        "generator_version": None,
        "xml_well_formed": True,
    }
    stack: list[str] = []
    version_parts: list[str] = []
    reading_version = False

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal reading_version
        if not stack:
            result["xml_root_seen"] = name == "modeling"
        stack.append(name)
        if len(stack) > 256:
            raise ValueError("vasprun_xml_depth_exceeds_limit")
        if name == "i" and attributes.get("name") == "version" and "generator" in stack:
            version_parts.clear()
            reading_version = True

    def end(name: str) -> None:
        nonlocal reading_version
        if name == "calculation":
            result["calculation_count"] += 1
        if name == "i" and reading_version:
            result["generator_version"] = "".join(version_parts).strip()
            reading_version = False
        stack.pop()

    def characters(text: str) -> None:
        if reading_version:
            if sum(map(len, version_parts)) + len(text) > 1024:
                raise ValueError("vasprun_version_exceeds_limit")
            version_parts.append(text)

    def reject_doctype(*_args: object) -> None:
        raise ValueError("vasprun_doctype_forbidden")

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = characters
    parser.StartDoctypeDeclHandler = reject_doctype
    parse_error = False

    def consume(text: str) -> None:
        nonlocal parse_error
        if not parse_error:
            try:
                parser.Parse(text, False)
            except expat.ExpatError:
                parse_error = True

    result.update(scan_text_log(path, consume, buffer_bytes=buffer_bytes))
    if not parse_error:
        try:
            parser.Parse("", True)
        except expat.ExpatError:
            parse_error = True
    result["xml_well_formed"] = not parse_error
    result["status"] = "ok" if not parse_error and not result["truncated"] else "BLOCK"
    return result


def read_bounded(path: Path, max_bytes: int) -> str:
    if max_bytes < 128:
        raise ValueError("max_bytes must be at least 128")
    with path.open("rb") as handle:
        if path.stat().st_size > max_bytes:
            head = handle.read(max_bytes // 2)
            handle.seek(-(max_bytes - len(head)), 2)
            data = (
                head.rsplit(b"\n", 1)[0]
                + b"\n[log middle omitted]\n"
                + handle.read(max_bytes - len(head)).split(b"\n", 1)[-1]
            )
        else:
            data = handle.read(max_bytes)
    return data.decode("utf-8", errors="replace")


def first_matching_line(text: str, needle: str) -> str | None:
    needle_lower = needle.lower()
    for line in text.splitlines():
        if needle_lower in line.lower():
            return line.strip()
    return None


OUTCAR_ERROR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("zbrent_fatal_error", re.compile(r"\bZBRENT:\s*fatal error\b", re.I)),
    ("edddav_error", re.compile(r"\bERROR\s+EDDDAV\b|\bError\s+EDDDAV\b")),
    ("eddrmm_error", re.compile(r"\bERROR\s+EDDRMM\b|\bError\s+EDDRMM\b")),
    ("very_bad_news", re.compile(r"\bVERY BAD NEWS!\b", re.I)),
    ("brmix_serious", re.compile(r"\bBRMIX:\s+very serious problems\b", re.I)),
    ("zhegv_failed", re.compile(r"\b(call to\s+)?ZHEGV\s+failed\b", re.I)),
    ("internal_error", re.compile(r"\binternal error in subroutine\b", re.I)),
    ("segmentation_fault", re.compile(r"\bsegmentation fault\b|\bSIGSEGV\b", re.I)),
    ("walltime_stop", re.compile(r"\bwall\s*time\b.*\bexceeded\b|\btime limit\b", re.I)),
    ("out_of_memory", re.compile(r"\bout of memory\b|\bOOM\b|\bcannot allocate memory\b", re.I)),
    ("mpi_abort", re.compile(r"\bMPI_Abort\b|\bMPI_ABORT\b|\bmpirun noticed\b", re.I)),
    ("forrtl_error", re.compile(r"\bforrtl:\s*(severe|error)\b", re.I)),
)


NELM_REACHED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bNELM\b[^\n]{0,80}\breached\b", re.I),
    re.compile(r"\breached\b[^\n]{0,80}\bNELM\b", re.I),
    re.compile(r"\baborting loop because\b[^\n]{0,80}\bNELM\b", re.I),
)


def collect_outcar_error_markers(text: str) -> list[str]:
    markers: list[str] = []
    for marker, pattern in OUTCAR_ERROR_PATTERNS:
        if pattern.search(text):
            markers.append(marker)
    return markers


def detect_nelm_reached(text: str) -> bool:
    if re.search(
        r"electronic self-consistency was not achieved.{0,240}\bNELM\b", text, re.I | re.S
    ):
        return True
    for line in text.splitlines():
        if any(pattern.search(line) for pattern in NELM_REACHED_PATTERNS):
            return True
    return False


STDERR_ERROR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("traceback", re.compile(r"\bTraceback \(most recent call last\):", re.I)),
    ("segmentation_fault", re.compile(r"\bsegmentation fault\b|\bSIGSEGV\b", re.I)),
    ("mpi_abort", re.compile(r"\bMPI_Abort\b|\bMPI_ABORT\b|\bmpirun noticed\b", re.I)),
    ("slurm_cancelled", re.compile(r"\bCANCELLED\b|\bDUE TO TIME LIMIT\b", re.I)),
    ("walltime_stop", re.compile(r"\bwall\s*time\b.*\bexceeded\b|\btime limit\b", re.I)),
    ("out_of_memory", re.compile(r"\bout of memory\b|\bOOM\b|\bcannot allocate memory\b", re.I)),
    ("forrtl_error", re.compile(r"\bforrtl:\s*(severe|error)\b", re.I)),
    ("zbrent_fatal_error", re.compile(r"\bZBRENT:\s*fatal error\b", re.I)),
    ("vasp_error", re.compile(r"\bERROR\s+(EDDDAV|EDDRMM)\b", re.I)),
)


def parse_vasp_stderr(path: Path, max_bytes: int = 1_000_000) -> JsonDict:
    markers: set[str] = set()
    nonempty_tail: list[str] = []

    def consume(text: str) -> None:
        markers.update(marker for marker, pattern in STDERR_ERROR_PATTERNS if pattern.search(text))
        nonempty_tail[:] = (
            nonempty_tail + [line.strip() for line in text.splitlines() if line.strip()]
        )[-10:]

    receipt = scan_text_log(path, consume, buffer_bytes=max_bytes)
    return {
        "path": str(path),
        "size": path.stat().st_size,
        "markers": sorted(markers),
        "tail": nonempty_tail,
        **receipt,
    }


def parse_runbook_summary(path: Path) -> JsonDict:
    text = read_bounded(path, 200_000)
    lower = text.lower()
    return {
        "path": str(path),
        "lower_text": lower,
        "mentions_restart": "restart" in lower or "rerun" in lower,
        "mentions_acceptance": "accept" in lower or "验收" in lower,
        "mentions_adsorption": "adsorption" in lower or "adsorb" in lower or "吸附" in lower,
    }


def parse_poscar_summary(path: Path) -> JsonDict | None:
    if not path.exists() or path.stat().st_size == 0:
        return None
    lines = [
        line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
    ]
    if len(lines) < 8:
        return None
    scale = parse_float(lines[1])
    symbols_line_index = 5
    counts_line_index = 6
    symbols = lines[symbols_line_index].split()
    counts = [int(float(part)) for part in lines[counts_line_index].split()]
    if not symbols or not counts or len(symbols) != len(counts):
        return None
    return {
        "path": str(path),
        "title": lines[0],
        "scale": scale,
        "symbols": symbols,
        "counts": counts,
        "atom_count": sum(counts),
        "coordinate_mode": lines[7],
    }


def parse_float(text: str) -> float | None:
    try:
        return float(text.split()[0])
    except (IndexError, ValueError):
        return None
