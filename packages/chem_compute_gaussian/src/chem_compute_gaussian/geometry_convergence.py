"""Printed optimizer criteria, without replacing Gaussian's convergence rules."""

from __future__ import annotations

import math
import re
from typing import Any

from chem_compute_gaussian.log_metadata import finite_number

_HEADER = re.compile(r"^\s*Item\s+Value\s+Threshold\s+Converged\?\s*$", re.I)
_ROW = re.compile(
    r"^\s*(Maximum\s+Force|RMS\s+Force|Maximum\s+Displacement|RMS\s+Displacement)\s+(.*)$", re.I
)
_FIELDS = {"maximum_force", "rms_force", "maximum_displacement", "rms_displacement"}


class GaussianGeometryScanner:
    """Read complete lines, retaining the latest 128 tables of this segment."""

    def __init__(self, *, start_line: int = 1) -> None:
        self.line_number = start_line - 1
        self.table_count = 0
        self.tables: list[dict[str, Any]] = []
        self._open = False

    def consume(self, text: str) -> None:
        for line in text.splitlines():
            self.line_number += 1
            if _HEADER.match(line):
                self.tables.append(
                    {
                        "table_index": self.table_count,
                        "start_line": self.line_number,
                        "rows": {},
                        "issues": [],
                    }
                )
                self.table_count += 1
                self.tables = self.tables[-128:]
                self._open = True
                continue
            if not self._open:
                continue
            match = _ROW.match(line)
            if not match:
                if line.strip():
                    self._open = False
                continue
            table = self.tables[-1]
            key = "_".join(match[1].lower().split())
            tokens = match[2].split()
            row: dict[str, Any] = {
                "value": None,
                "threshold": None,
                "reported_converged": None,
                "ratio": None,
                "line": self.line_number,
            }
            try:
                if len(tokens) != 3 or tokens[2].upper() not in {"YES", "NO"}:
                    raise ValueError("invalid_row")
                value, threshold = finite_number(tokens[0]), finite_number(tokens[1])
                if value < 0 or threshold <= 0 or not math.isfinite(value / threshold):
                    raise ValueError("invalid_value_or_threshold")
                row.update(
                    value=value,
                    threshold=threshold,
                    reported_converged=tokens[2].upper() == "YES",
                    ratio=value / threshold,
                )
            except ValueError:
                issue = f"invalid:{key}"
                if issue not in table["issues"]:
                    table["issues"].append(issue)
            if key in table["rows"]:
                issue = f"duplicate:{key}"
                if issue not in table["issues"]:
                    table["issues"].append(issue)
                row.update(value=None, threshold=None, reported_converged=None, ratio=None)
            table["rows"][key] = row

    def result(self) -> dict[str, Any]:
        tables = []
        for source in self.tables:
            rows = {key: dict(value) for key, value in source["rows"].items()}
            status = (
                "invalid"
                if source["issues"]
                else "incomplete"
                if set(rows) != _FIELDS
                else "all_reported_yes"
                if all(row["reported_converged"] for row in rows.values())
                else "some_reported_no"
            )
            tables.append(
                {**source, "rows": rows, "issues": list(source["issues"]), "status": status}
            )
        return {
            "schema_version": "chem.compute.gaussian.geometry-convergence.v1",
            "table_count": self.table_count,
            "latest": tables[-1] if tables else None,
            "tables": tables,
            "history_truncated": self.table_count > len(tables),
            "value_basis": "printed_optimizer_coordinates",
            "qualification": "observations_only",
        }
