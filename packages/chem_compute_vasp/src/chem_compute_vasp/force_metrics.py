"""Final complete force blocks; historical peaks are distinct from final forces."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any


class ForceMetrics:
    def __init__(self, mask: Sequence[Sequence[bool]] | None = None):
        self.mask = tuple(tuple(row) for row in mask) if mask is not None else None
        if self.mask is not None and (
            not self.mask
            or any(len(row) != 3 or any(type(v) is not bool for v in row) for row in self.mask)
        ):
            raise ValueError("force_mask_invalid")
        self.rows: list[tuple[float, float, float]] | None = None
        self.last: list[tuple[float, float, float]] | None = None
        self.steps = 0
        self.peak: float | None = None
        self.summary_force: float | None = None
        self.atom_count = len(self.mask) if self.mask else None
        self.latest_complete = False
        self.history: list[dict[str, float | int | None]] = []

    def finish_block(self) -> None:
        rows, self.rows = self.rows, None
        self.latest_complete = False
        if rows and (self.atom_count is None or len(rows) == self.atom_count):
            self.last = rows
            self.latest_complete = True
            self.steps += 1
            values = [math.hypot(*row) for row in rows]
            value = max(values)
            self.peak = max(self.peak or 0, value)
            active = (
                [
                    math.hypot(*(v if free else 0 for v, free in zip(row, flags, strict=True)))
                    for row, flags in zip(rows, self.mask, strict=True)
                ]
                if self.mask is not None
                else []
            )
            self.history.append(
                {
                    "step": self.steps,
                    "max_force_ev_per_ang": value,
                    "max_force_atom_1based": values.index(value) + 1,
                    "active_max_force_ev_per_ang": max(active) if active else None,
                    "active_max_force_atom_1based": active.index(max(active)) + 1
                    if active
                    else None,
                }
            )

    def consume(self, text: str) -> None:
        for line in text.splitlines():
            count = re.search(r"\bNIONS\s*=\s*(\d+)", line)
            if count and self.mask is None:
                self.atom_count = int(count[1])
            if "TOTAL-FORCE" in line.upper():
                # A new header cannot complete a truncated previous block.
                self.rows = []
                self.latest_complete = False
                self.summary_force = None
                continue
            if self.rows is not None:
                parts = line.split()
                if len(parts) == 7 and parts[0].isdigit() and int(parts[0]) == len(self.rows) + 1:
                    parts = parts[1:]
                if len(parts) == 6:
                    try:
                        values = tuple(float(v) for v in parts)
                    except ValueError:
                        values = ()
                    if len(values) == 6 and all(math.isfinite(v) for v in values):
                        self.rows.append(values[3:])
                        continue
                if self.rows:
                    self.finish_block()
                elif not line.strip() or set(line.strip()) <= {"-"}:
                    continue
                else:
                    self.rows = None
            match = re.search(r"FORCES\s+max\s+atom\s+([+\-\d.Ee]+)", line, re.I)
            if match:
                value = float(match[1])
                if math.isfinite(value):
                    self.summary_force = value

    def result(self) -> dict[str, Any]:
        # Never accept an unterminated table at EOF as a complete ionic step.
        values = [math.hypot(*row) for row in self.last or []]
        active = (
            [
                math.hypot(*(v if free else 0 for v, free in zip(row, flags, strict=True)))
                for row, flags in zip(self.last, self.mask, strict=True)
            ]
            if self.last and self.mask is not None
            else []
        )
        return {
            "max_force_ev_per_ang": max(values) if values else self.summary_force,
            "active_max_force_ev_per_ang": max(active) if active else None,
            "max_force_atom_1based": values.index(max(values)) + 1 if values else None,
            "active_max_force_atom_1based": active.index(max(active)) + 1 if active else None,
            "historical_max_force_ev_per_ang": self.peak,
            "complete_force_blocks": self.steps,
            "force_row_count": len(self.last or []),
            "latest_force_block_complete": self.latest_complete,
            "force_scope": "final_complete_block",
            "active_force_available": bool(active),
            "active_atom_count": sum(any(row) for row in self.mask) if self.mask is not None else None,
            "active_degrees_of_freedom": sum(sum(row) for row in self.mask) if self.mask is not None else None,
            "force_history_schema_version": "chem.compute.vasp.outcar-force-history.v1",
            "force_history": list(self.history),
        }


def parse_force_metrics(text: str, mask: Sequence[Sequence[bool]] | None = None) -> dict[str, Any]:
    parser = ForceMetrics(mask)
    parser.consume(text)
    return parser.result()


def poscar_free_mask(path: Path) -> tuple[tuple[bool, bool, bool], ...]:
    # Read only the existing VASP mask contract; geometry remains owned by ASE.
    return poscar_mask_text(path.read_text(encoding="utf-8"))


def poscar_mask_text(text: str) -> tuple[tuple[bool, bool, bool], ...]:
    lines = text.splitlines()
    if len(lines) < 8:
        raise ValueError("poscar_force_mask_incomplete")
    counts_line = 5 if all(v.isdigit() for v in lines[5].split()) else 6
    count = sum(int(v) for v in lines[counts_line].split())
    cursor = counts_line + 1
    selective = lines[cursor].strip().lower().startswith("s")
    cursor += int(selective) + 1
    rows = lines[cursor : cursor + count]
    if count <= 0 or len(rows) != count:
        raise ValueError("poscar_force_mask_atom_count_invalid")
    flags = [[True] * 3 for _ in rows]
    if selective:
        for i, row in enumerate(rows):
            values = [v.upper() for v in row.split()[3:6]]
            if len(values) != 3 or any(v not in {"T", "F"} for v in values):
                raise ValueError("poscar_force_mask_flags_invalid")
            flags[i] = [v == "T" for v in values]
    # Mixed direct-coordinate constraints require a lattice projection. Full
    # frozen/free atoms are independent of the cell orientation.
    if any(len(set(row)) > 1 for row in flags):
        cell = [[float(v) for v in line.split()[:3]] for line in lines[2:5]]
        if any(len(row) != 3 for row in cell) or any(
            abs(cell[i][j]) > 1e-12 for i in range(3) for j in range(3) if i != j
        ):
            raise ValueError("mixed_direct_constraints_require_axis_aligned_cell")
    return tuple((row[0], row[1], row[2]) for row in flags)
