"""Collinear MAGMOM seeds from the teacher-authorized MAGMOM.py lookup table."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from importlib.resources import files
from typing import Any

_TABLE = "DFT+U-5-7.csv"
_TABLE_SHA256 = "16228fddc96a928459c340d4ea3ba2d6739829b73a2bf661a277e5b2e0e4b822"


def element_table_magmom(symbols: Sequence[str], counts: Sequence[int]) -> dict[str, Any]:
    with files("chem_compute_vasp").joinpath(_TABLE).open(encoding="gbk", newline="") as stream:
        rows = csv.DictReader(stream)
        moments: dict[str, str] = {}
        for row in rows:
            for symbol in row["元素"].split():
                moments.setdefault(symbol, row["MAGMOM"].strip())

    source = {"source": _TABLE, "sha256": _TABLE_SHA256, "requires_review": True}
    if not symbols or len(symbols) != len(counts):
        return {"status": "unavailable", "reason": "poscar_element_counts_unavailable", **source}
    missing = sorted({symbol for symbol in symbols if not moments.get(symbol)})
    if missing:
        return {"status": "unavailable", "missing_elements": missing, **source}
    recommended = " ".join(
        f"{count}*{moments[symbol]}" for symbol, count in zip(symbols, counts, strict=True)
    )
    return {"status": "candidate", "recommended": recommended, "spin_mode": "collinear", **source}
