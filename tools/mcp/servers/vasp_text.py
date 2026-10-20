from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import JsonDict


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
    text = read_bounded(path, max_bytes)
    markers = [marker for marker, pattern in STDERR_ERROR_PATTERNS if pattern.search(text)]
    nonempty_tail = [line.strip() for line in text.splitlines() if line.strip()][-10:]
    return {
        "path": str(path),
        "size": path.stat().st_size,
        "markers": markers,
        "tail": nonempty_tail,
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
