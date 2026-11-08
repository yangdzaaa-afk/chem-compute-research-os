"""Streaming observation of VASP text outputs."""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from typing import Any, Iterable


FLOAT = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][-+]?\d+)?"


def _number(value: str) -> float:
    return float(value.replace("D", "E").replace("d", "e"))


def file_hash(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _recent_append(records: deque[dict[str, Any]], item: dict[str, Any], limit: int) -> None:
    records.append(item)
    while len(records) > limit:
        records.popleft()


def observe_outcar(path: str | Path, *, keep: int = 12, force_context: dict | None = None) -> dict[str, Any]:
    """Parse bounded OUTCAR observations in one pass."""
    source = Path(path)
    electronic: deque[dict[str, Any]] = deque(maxlen=keep)
    ionic: deque[dict[str, Any]] = deque(maxlen=keep)
    energies: deque[dict[str, Any]] = deque(maxlen=keep)
    stresses: deque[dict[str, Any]] = deque(maxlen=keep)
    diagnostics: list[dict[str, Any]] = []
    version = None
    interpreted: dict[str, Any] = {}
    current_ionic_step = 0
    force_rows: list[list[float]] = []
    in_force_table = False
    force_headers_seen = False
    line_count = 0
    convergence_markers = 0
    final_marker = None
    last_electronic_line = None
    final_iteration = None
    explicit_ionic_step = None

    force_context = force_context or {}

    def finish_forces(*, complete: bool = True) -> None:
        nonlocal force_rows, in_force_table
        if force_rows:
            magnitudes = [(row[3] ** 2 + row[4] ** 2 + row[5] ** 2) ** 0.5 for row in force_rows]
            mode = interpreted.get("IBRION")
            kind = "finite_displacement_or_response" if mode in {"5", "6", "7", "8"} else ("relaxation" if mode in {"1", "2", "3"} else "unknown_or_other")
            record = {"ionic_step": current_ionic_step, "force_max": max(magnitudes), "force_rms": (sum(value * value for value in magnitudes) / len(magnitudes)) ** 0.5, "atom_count": len(magnitudes), "force_kind": kind, "table_complete": complete, "residual_force_status": "unknown", "active_force_max": None}
            mask = force_context.get("active_cartesian")
            valid_mask = (isinstance(mask, list) and len(mask) == len(force_rows)
                          and all(isinstance(row, list) and len(row) == 3 and all(type(v) is bool for v in row) for row in mask))
            bound = bool(force_context.get("evidence_ids")) and force_context.get("geometry_binding") == "verified_same_equilibrium_geometry"
            if kind == "finite_displacement_or_response":
                record["residual_force_status"] = "not_equilibrium_residual"
            elif complete and kind == "relaxation" and valid_mask and bound:
                active = [sum(row[j + 3] ** 2 for j in range(3) if flags[j]) ** 0.5 for row, flags in zip(force_rows, mask) if any(flags)]
                record["active_force_max"] = max(active) if active else None
                record["residual_force_status"] = "active_cartesian_summary" if active else "no_active_dofs"
            record["context_requirement"] = "Verified atom order and Cartesian active-direction mask for this geometry; this summary alone is not ionic convergence or physical acceptance."
            _recent_append(ionic, record, keep)
        force_rows = []
        in_force_table = False
    try:
        handle = source.open("r", encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"path": str(source), "error": str(exc), "files": {"missing": [source.name]}}
    with handle:
        for line_number, raw in enumerate(handle, 1):
            line_count = line_number
            line = raw.rstrip("\n")
            lower = line.lower()
            version_match = re.search(r"vasp\s*\.\s*(\d+(?:\.\d+){1,2})", line, re.IGNORECASE)
            if version_match:
                version = version_match.group(1)
            for key in ("NELM", "NSW", "EDIFF", "EDIFFG", "ENCUT", "ISMEAR", "SIGMA", "IBRION", "ISIF"):
                match = re.search(r"\b%s\s*=\s*([^\s]+)" % key, line, re.IGNORECASE)
                if match:
                    interpreted[key] = match.group(1)
            header = re.search(r"Iteration\s+(\d+)\(\s*(\d+)\)", line, re.IGNORECASE)
            if header:
                step, iteration_number = map(int, header.groups())
                if explicit_ionic_step != step:
                    final_marker = None
                explicit_ionic_step = step
                current_ionic_step = step
                last_electronic_line = line_number
                final_iteration = iteration_number
                _recent_append(electronic, {"line": line_number, "ionic_step": step, "algorithm": "OUTCAR", "iteration": iteration_number}, keep)
            if "ediff is reached" in lower:
                convergence_markers += 1
                final_marker = line_number
            iteration = re.search(r"\b(DAV|RMM|Damped|CG):\s*(\d+)\b", line, re.IGNORECASE)
            if iteration:
                if final_marker is not None or int(iteration.group(2)) == 1:
                    final_marker = None
                last_electronic_line = line_number
                final_iteration = int(iteration.group(2))
                _recent_append(electronic, {"line": line_number, "ionic_step": current_ionic_step, "algorithm": iteration.group(1), "iteration": int(iteration.group(2))}, keep)
            if re.search(r"POSITION\s+TOTAL-FORCE", line, re.IGNORECASE):
                if explicit_ionic_step is None:
                    current_ionic_step += 1
                force_rows = []
                in_force_table = True
                force_headers_seen = False
                continue
            if in_force_table:
                if set(line.strip()) <= {"-", " "} and line.strip():
                    if force_rows:
                        finish_forces()
                        continue
                    force_headers_seen = True
                    continue
                if not line.strip():
                    finish_forces()
                    continue
                numeric = line.split()
                if len(numeric) == 6:
                    try:
                        force_rows.append([_number(value) for value in numeric[:6]])
                    except ValueError:
                        finish_forces()
                elif force_rows:
                    finish_forces()
            energy = re.search(r"free\s+energy\s+TOTEN\s*=\s*(%s)" % FLOAT, line, re.IGNORECASE)
            if energy:
                _recent_append(energies, {"line": line_number, "kind": "free_energy_toten", "value": _number(energy.group(1)), "ionic_step": current_ionic_step}, keep)
            sigma = re.search(r"energy\(sigma->0\)\s*=\s*(%s)" % FLOAT, line, re.IGNORECASE)
            if sigma:
                _recent_append(energies, {"line": line_number, "kind": "energy_sigma0", "value": _number(sigma.group(1)), "ionic_step": current_ionic_step}, keep)
            stress = re.search(r"in kB\s+(%s)\s+(%s)\s+(%s)\s+(%s)\s+(%s)\s+(%s)" % ((FLOAT,) * 6), line, re.IGNORECASE)
            if stress:
                _recent_append(stresses, {"line": line_number, "values_kb": [_number(stress.group(index)) for index in range(1, 7)], "ionic_step": current_ionic_step}, keep)
    if in_force_table:
        finish_forces(complete=False)
    final_status = "converged" if final_marker is not None and last_electronic_line is not None and final_marker > last_electronic_line else "unknown"
    if interpreted.get("NELM") and electronic:
        try:
            nelm = int(float(str(interpreted["NELM"])))
            if final_iteration is not None and final_iteration >= nelm and final_status != "converged":
                diagnostics.append({"code": "NELM_REACHED", "severity": "warning", "status": "diagnostic_signal"})
                final_status = "not_converged"
        except ValueError:
            pass
    if electronic and not convergence_markers:
        diagnostics.append({"code": "NO_ELECTRONIC_CONVERGENCE_MARKER", "severity": "warning", "status": "unknown"})
    return {
        "path": str(source),
        "sha256": file_hash(source),
        "line_count": line_count,
        "vasp_version": version,
        "interpreted_settings": interpreted,
        "electronic": {"recent": list(electronic), "convergence_markers": convergence_markers, "final_status": final_status, "final_marker_line": final_marker, "last": electronic[-1] if electronic else None},
        "ionic": {"recent": list(ionic), "last": ionic[-1] if ionic else None},
        "energies": {"recent": list(energies), "last": energies[-1] if energies else None},
        "stresses": {"recent": list(stresses), "last": stresses[-1] if stresses else None},
        "diagnostics": diagnostics,
    }


def observe_oszicar(path: str | Path, *, keep: int = 12) -> dict[str, Any]:
    source = Path(path)
    records: deque[dict[str, Any]] = deque(maxlen=keep)
    electronic: deque[dict[str, Any]] = deque(maxlen=keep)
    scf_cycle = 0
    previous_iteration = None
    after_ionic = False
    unparsed_electronic_lines = 0
    line_count = 0
    try:
        handle = source.open("r", encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"path": str(source), "error": str(exc), "files": {"missing": [source.name]}}
    pattern = re.compile(r"(?:^|\s)(\d+)\s+F=\s*(%s).*?E0=\s*(%s).*?d\s*E\s*=\s*(%s)" % (FLOAT, FLOAT, FLOAT), re.IGNORECASE)
    electronic_pattern = re.compile(
        r"^\s*(DAV|RMM|Damped|CG):\s*(\d+)\s+(%s)\s+(%s)\s+(%s)\s+(\d+)\s+(%s)(?:\s+(%s))?\s*$"
        % ((FLOAT,) * 5), re.IGNORECASE
    )
    with handle:
        for line_count, line in enumerate(handle, 1):
            electronic_match = electronic_pattern.match(line)
            if electronic_match:
                algorithm, iteration, energy, delta_e, delta_eps, ncg, rms, rms_charge = electronic_match.groups()
                iteration_number = int(iteration)
                if previous_iteration is None or after_ionic or iteration_number <= previous_iteration:
                    scf_cycle += 1
                previous_iteration, after_ionic = iteration_number, False
                _recent_append(electronic, {
                    "line": line_count, "scf_cycle": scf_cycle,
                    "algorithm": algorithm, "iteration": iteration_number,
                    "energy": _number(energy), "delta_e": _number(delta_e),
                    "delta_eps": _number(delta_eps), "ncg": int(ncg),
                    "rms": _number(rms),
                    "rms_charge": _number(rms_charge) if rms_charge is not None else None,
                }, keep)
            elif re.match(r"^\s*(DAV|RMM|Damped|CG):", line, re.IGNORECASE):
                unparsed_electronic_lines += 1
            match = pattern.search(line)
            if match:
                _recent_append(records, {"line": line_count, "ionic_step": int(match.group(1)), "free": _number(match.group(2)), "e0": _number(match.group(3)), "delta": _number(match.group(4))}, keep)
                after_ionic = True
    return {
        "path": str(source), "sha256": file_hash(source), "line_count": line_count,
        "records": list(records), "last": records[-1] if records else None,
        "electronic": {
            "recent": list(electronic), "last": electronic[-1] if electronic else None,
            "current_cycle_recent": [item for item in electronic if item["scf_cycle"] == scf_cycle],
            "unparsed_lines": unparsed_electronic_lines,
            "trend_status": "requires_model_review" if electronic else "unknown",
            "scope": "Bounded numeric evidence only; no automatic SCF health, convergence, cancellation or retry decision. Read final-cycle OUTCAR evidence separately.",
        },
    }


def observe_vasprun_xml(path: str | Path, *, keep: int = 12) -> dict[str, Any]:
    """Extract bounded energies and calculation count with streaming ``iterparse``."""
    source = Path(path)
    energies: deque[dict[str, Any]] = deque(maxlen=keep)
    calculations = 0
    parse_warning: str | None = None
    try:
        for _, element in ET.iterparse(source, events=("end",)):
            tag = element.tag.rsplit("}", 1)[-1]
            if tag == "calculation":
                calculations += 1
            if tag == "i" and element.attrib.get("name") in {"e_fr_energy", "e_0_energy", "e_wo_entrp"}:
                text = (element.text or "").strip()
                try:
                    _recent_append(energies, {"name": element.attrib["name"], "value": _number(text), "calculation": calculations}, keep)
                except ValueError:
                    parse_warning = "non-numeric energy value encountered"
            element.clear()
    except (OSError, ET.ParseError) as exc:
        parse_warning = str(exc)
    result: dict[str, Any] = {"path": str(source), "calculations": calculations, "energies": list(energies), "last": energies[-1] if energies else None}
    if source.exists():
        result["sha256"] = file_hash(source)
    else:
        result["error"] = "file does not exist"
    if parse_warning:
        result["parse_warning"] = parse_warning
        result["status"] = "partial_or_invalid"
    else:
        result["status"] = "parsed"
    return result


def observe_calculation(outcar: str | Path | None = None, oszicar: str | Path | None = None, vasprun: str | Path | None = None, *, keep: int = 12, force_context: dict | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"schema_version": "2", "files": {"present": [], "missing": []}}
    if outcar is not None:
        observed = observe_outcar(outcar, keep=keep, force_context=force_context)
        result["outcar"] = observed
        (result["files"]["present"] if "error" not in observed else result["files"]["missing"]).append(Path(outcar).name)
    if oszicar is not None:
        observed = observe_oszicar(oszicar, keep=keep)
        result["oszicar"] = observed
        (result["files"]["present"] if "error" not in observed else result["files"]["missing"]).append(Path(oszicar).name)
    if vasprun is not None:
        observed = observe_vasprun_xml(vasprun, keep=keep)
        result["vasprun"] = observed
        (result["files"]["present"] if "error" not in observed else result["files"]["missing"]).append(Path(vasprun).name)
    return result
