from __future__ import annotations

import math
import re
from collections import deque
from pathlib import Path
from statistics import median
from typing import Any
from xml.parsers import expat

from chem_compute_core.log_stream import scan_text_log

from chem_compute_vasp.force_metrics import ForceMetrics, poscar_free_mask
from chem_compute_vasp.walltime_monitor import parse_outcar_loop_seconds

JsonDict = dict[str, Any]

AIMD_TEMPERATURE_HISTORY_SCHEMA_VERSION = "chem.compute.vasp.outcar-aimd-temperature.v1"
AIMD_TEMPERATURE_PATTERN = re.compile(
    r"^\s*(?:\d+\s+)?(?:temperature\s+)?T\s*=\s*"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)\s*(?:K\b)?",
    re.IGNORECASE,
)
_OUTCAR_TOTAL_ENERGY_RECORD = re.compile(r"free[ \t]+energy[ \t]+TOTEN[ \t]*=[ \t]*(\S*)")
_OUTCAR_OTHER_ENERGIES = {
    "energy_without_entropy_ev": re.compile(r"energy\s+without\s+entropy\s*=\s*(\S*)"),
    "energy_sigma0_ev": re.compile(r"energy\(sigma->0\)\s*=\s*(\S*)"),
}
_XML_ENERGIES = {
    "e_fr_energy": "free_energy_ev",
    "e_0_energy": "energy_sigma0_ev",
    "e_wo_entrp": "energy_without_entropy_ev",
}
_OUTCAR_ENERGY_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?")
_OUTCAR_NIONS_RECORD = re.compile(r"\bNIONS\s*=\s*(\d+)", re.IGNORECASE)
_OUTCAR_TIMING_RECORD = re.compile(r"(Total CPU time used|Elapsed time) \(sec\):\s*(\S+)")
_OUTCAR_TIMING_FIELDS = {
    "Total CPU time used": "cpu_seconds",
    "Elapsed time": "elapsed_seconds",
}
_VASP_FREQUENCY_MODE_RECORD = re.compile(
    r"^\s*(\d+)\s+f\s*=\s*"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)\s+THz\b"
    r"(.*)$",
    re.IGNORECASE,
)
_VASP_FREQUENCY_CM_RECORD = re.compile(
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)\s*cm\s*[-^]?\s*1\b",
    re.IGNORECASE,
)
_THZ_TO_CM1 = 33.3564095198152


def _finite_outcar_energy_number(token: str) -> float | None:
    """Parse one complete finite OUTCAR energy number without suffix recovery."""
    if not _OUTCAR_ENERGY_NUMBER.fullmatch(token):
        return None
    value = float(token)
    return value if math.isfinite(value) else None


class ElectronicCycleTracker:
    """Track the existing OUTCAR cycle/EDIFF observations from the consumed text."""

    def __init__(self) -> None:
        self.cycles = 0
        self.all_cycles_converged = True
        self.current = False
        self.converged = False

    def consume_line(self, line: str) -> None:
        iteration = re.search(r"Iteration\s+\d+\(\s*(\d+)\)", line)
        if iteration and int(iteration[1]) == 1:
            if self.current:
                self.all_cycles_converged &= self.converged
            self.cycles += 1
            self.current, self.converged = True, False
        if "EDIFF is reached" in line and self.current:
            self.converged = True

    def result(self) -> JsonDict:
        last = bool(self.current and self.converged)
        return {
            "cycles": self.cycles,
            "all_cycles_converged": self.all_cycles_converged and last,
            "last_cycle_converged": last,
        }


def stream_outcar_summary(
    path: Path, buffer_bytes: int = 2_000_000, *, poscar_path: Path | None = None
) -> JsonDict:
    summary: JsonDict = {
        "completed": False,
        "reached_required_accuracy": False,
        "nelm_reached": False,
        "error_markers": [],
        "version_line": None,
        "total_energy_ev": None,
        "free_energy_ev": None,
        "energy_sigma0_ev": None,
        "energy_without_entropy_ev": None,
        "energy_sources": {
            "total_energy_ev": "OUTCAR.free energy TOTEN",
            "free_energy_ev": "OUTCAR.free energy TOTEN",
            "energy_sigma0_ev": "OUTCAR.energy(sigma->0)",
            "energy_without_entropy_ev": "OUTCAR.energy without entropy",
        },
        "max_force_ev_per_ang": None,
        "aimd_temperature_history_schema_version": AIMD_TEMPERATURE_HISTORY_SCHEMA_VERSION,
        "aimd_temperature_history": [],
        "nions": None,
        "frequency_mode_count": 0,
        "frequency_imaginary_mode_count": 0,
        "frequency_imaginary_modes_cm1": [],
    }
    timing: JsonDict = dict.fromkeys(_OUTCAR_TIMING_FIELDS.values())
    recent_electronic_seconds: deque[float] = deque(maxlen=20)
    loop_counts = {"LOOP": 0, "LOOP+": 0}
    loop_totals = {"LOOP": 0.0, "LOOP+": 0.0}
    frequency_modes: dict[int, float] = {}
    tail = ""
    structure = poscar_path or path.parent / "POSCAR"
    mask = None
    try:
        mask = poscar_free_mask(structure) if structure.is_file() else None
    except (ValueError, IndexError, OSError) as exc:
        summary["force_mask_warning"] = str(exc)
    forces = ForceMetrics(mask)

    def consume(text: str) -> None:
        nonlocal tail
        forces.consume(text)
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
            if (sample := parse_outcar_loop_seconds(line)) is not None:
                tag, seconds = sample
                loop_counts[tag] += 1
                loop_totals[tag] += seconds
                if tag == "LOOP":
                    recent_electronic_seconds.append(seconds)
            if (record := _OUTCAR_TIMING_RECORD.search(line)) is not None:
                timing[_OUTCAR_TIMING_FIELDS[record[1]]] = _finite_outcar_energy_number(record[2])
            nions_match = _OUTCAR_NIONS_RECORD.search(line)
            if nions_match:
                summary["nions"] = int(nions_match[1])
            frequency_match = _VASP_FREQUENCY_MODE_RECORD.match(line)
            if frequency_match:
                try:
                    mode_index = int(frequency_match[1])
                    frequency_thz = float(frequency_match[2])
                except ValueError:
                    mode_index = 0
                    frequency_thz = math.nan
                if mode_index > 0 and math.isfinite(frequency_thz):
                    cm_match = _VASP_FREQUENCY_CM_RECORD.search(frequency_match[3])
                    frequency_cm1 = (
                        float(cm_match[1])
                        if cm_match is not None
                        else frequency_thz * _THZ_TO_CM1
                    )
                    if math.isfinite(frequency_cm1):
                        frequency_modes[mode_index] = frequency_cm1
            for energy in _OUTCAR_TOTAL_ENERGY_RECORD.finditer(line):
                # The last record is authoritative even if it is empty or
                # malformed: never retain an older energy or a numeric prefix.
                summary["total_energy_ev"] = _finite_outcar_energy_number(energy[1])
                summary["free_energy_ev"] = summary["total_energy_ev"]
                summary["energy_sigma0_ev"] = None
                summary["energy_without_entropy_ev"] = None
            for key, pattern in _OUTCAR_OTHER_ENERGIES.items():
                for energy in pattern.finditer(line):
                    summary[key] = _finite_outcar_energy_number(energy[1])
            temperature = AIMD_TEMPERATURE_PATTERN.search(line)
            if temperature:
                try:
                    value = float(temperature[1])
                except ValueError:
                    continue
                if math.isfinite(value) and value >= 0:
                    summary["aimd_temperature_history"].append(
                        {
                            "observation": len(summary["aimd_temperature_history"]) + 1,
                            "temperature_k": value,
                        }
                    )
        tail = window[-512:]

    summary.update(scan_text_log(path, consume, buffer_bytes=buffer_bytes))
    summary.update(forces.result())
    if any(loop_counts.values()) or any(value is not None for value in timing.values()):
        timing.update(
            electronic_samples=loop_counts["LOOP"],
            ionic_samples=loop_counts["LOOP+"],
            median_electronic_step_seconds=(
                median(recent_electronic_seconds) if recent_electronic_seconds else None
            ),
        )
        if loop_counts["LOOP"] and loop_totals["LOOP+"] > 1e-6:
            ratio = loop_totals["LOOP"] / loop_totals["LOOP+"]
            timing["loop_to_ionic_time_ratio"] = ratio
            timing["loop_time_cross_check"] = 0.7 <= ratio <= 1.3
        summary["timing"] = timing
    frequencies = [frequency_modes[index] for index in sorted(frequency_modes)]
    imaginary = [value for value in frequencies if value < 0]
    summary["frequency_mode_count"] = len(frequencies)
    summary["frequency_imaginary_mode_count"] = len(imaginary)
    summary["frequency_imaginary_modes_cm1"] = imaginary[:20]
    return summary


def stream_vasprun_summary(path: Path, buffer_bytes: int = 2_000_000) -> JsonDict:
    """Parse XML events, keeping no calculation trees in memory."""
    parser = expat.ParserCreate()
    result: JsonDict = {
        "xml_root_seen": False,
        "calculation_count": 0,
        "generator_version": None,
        "xml_well_formed": True,
        **dict.fromkeys(_XML_ENERGIES.values()),
        "energy_sources": {
            key: "vasprun.xml.calculation.energy." + name
            for name, key in _XML_ENERGIES.items()
        },
    }
    stack: list[str] = []
    version_parts: list[str] = []
    reading_version = False
    energy_key: str | None = None
    energy_parts: list[str] = []
    calculation_energies: JsonDict = {}

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal reading_version, energy_key
        if not stack:
            result["xml_root_seen"] = name == "modeling"
        stack.append(name)
        if stack == ["modeling", "calculation"]:
            calculation_energies.clear()
            calculation_energies.update(dict.fromkeys(_XML_ENERGIES.values()))
        if stack == ["modeling", "calculation", "energy", "i"]:
            energy_key = _XML_ENERGIES.get(attributes.get("name", ""))
            energy_parts.clear()
        if len(stack) > 256:
            raise ValueError("vasprun_xml_depth_exceeds_limit")
        if name == "i" and attributes.get("name") == "version" and "generator" in stack:
            version_parts.clear()
            reading_version = True

    def end(name: str) -> None:
        nonlocal reading_version, energy_key
        if name == "calculation":
            result["calculation_count"] += 1
            result.update(calculation_energies)
        if name == "i" and energy_key is not None:
            calculation_energies[energy_key] = _finite_outcar_energy_number(
                "".join(energy_parts).strip()
            )
            energy_key = None
        if name == "i" and reading_version:
            result["generator_version"] = "".join(version_parts).strip()
            reading_version = False
        stack.pop()

    def characters(text: str) -> None:
        if energy_key is not None:
            if sum(map(len, energy_parts)) + len(text) > 1024:
                raise ValueError("vasprun_energy_exceeds_limit")
            energy_parts.append(text)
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
    ("launcher_missing", re.compile(r"\bvasp_launcher_missing\b|\b(?:mpirun|srun): command not found\b", re.I)),
    (
        "module_missing",
        re.compile(
            r"\bmodule:\s*command not found\b|"
            r"\b(?:Lmod|Environment Modules).{0,240}"
            r"\b(?:unknown|not found|cannot locate|is not loaded)\b",
            re.I | re.S,
        ),
    ),
    ("executable_missing", re.compile(r"\bvasp_executable_missing\b", re.I)),
    ("mpi_library_missing", re.compile(r"\bvasp_mpi_library_missing\b", re.I)),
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
    summary = parse_poscar_summary_text(
        path.read_text(encoding="utf-8", errors="replace")
    )
    if summary is None:
        return None
    return {"path": str(path), **summary}


def parse_poscar_summary_text(text: str) -> JsonDict | None:
    lines = [line.strip() for line in text.splitlines()]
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
