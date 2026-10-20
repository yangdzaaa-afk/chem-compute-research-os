"""Gaussian family evidence extraction; checks data presence, never claim release."""

from __future__ import annotations

import math
import re
from typing import Any

NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[DEde][+-]?\d+)?"


def finite_numbers(text: str) -> list[float]:
    values = [
        float(value.replace("D", "E").replace("d", "e")) for value in re.findall(NUMBER, text)
    ]
    return [value for value in values if math.isfinite(value)]


def _extract_chunk_evidence(text: str) -> dict[str, Any]:
    lower = text.lower()
    excited = re.findall(
        rf"Excited State\s+(\d+)\s*:.*?({NUMBER})\s+eV.*?f=\s*({NUMBER})", text, re.I
    )
    shieldings = re.findall(rf"\bIsotropic\s*=\s*({NUMBER})", text, re.I)
    tensor_components = re.findall(rf"\b(?:XX|YX|ZX|XY|YY|ZY|XZ|YZ|ZZ)\s*=\s*({NUMBER})", text)
    multiplicity = re.findall(r"Multiplicity\s*=\s*(\d+)", text, re.I)
    scan_energies = []
    for line in text.splitlines():
        if "Eigenvalues --" in line:
            scan_energies.extend(finite_numbers(line.split("--", 1)[1]))
    return {
        "irc_forward_points": len(re.findall(r"Point Number\s+\d+\s+in\s+FORWARD", text, re.I)),
        "irc_reverse_points": len(re.findall(r"Point Number\s+\d+\s+in\s+REVERSE", text, re.I)),
        "irc_completion_count": len(re.findall(r"reaction path calculation complete", lower)),
        "scan_summary": "summary of optimized potential surface scan" in lower
        or "summary of the potential surface scan" in lower,
        "scan_energy_count": len(scan_energies),
        "scan_energy_preview_hartree": scan_energies[-12:],
        "excited_state_count": len(excited),
        "invalid_excited_state_count": sum(
            not math.isfinite(float(e.replace("D", "E").replace("d", "e")))
            or not math.isfinite(float(f.replace("D", "E").replace("d", "e")))
            or float(e.replace("D", "E").replace("d", "e")) <= 0
            or float(f.replace("D", "E").replace("d", "e")) < 0
            for _, e, f in excited
        ),
        "excited_state_preview": [
            {
                "state": int(i),
                "energy_ev": float(e.replace("D", "E")),
                "oscillator_strength": float(f.replace("D", "E")),
            }
            for i, e, f in excited[-12:]
        ],
        "nmr_shielding_header": "magnetic shielding" in lower and "ppm" in lower,
        "nmr_isotropic_count": len(shieldings),
        "nmr_tensor_component_count": len(tensor_components),
        "counterpoise_corrected_energy_hartree": _last_value(
            text, rf"Counterpoise corrected energy\s*=\s*({NUMBER})"
        ),
        "bsse_energy_hartree": _last_value(text, rf"BSSE energy\s*=\s*({NUMBER})"),
        "oniom_extrapolated_energy_hartree": _last_value(
            text, rf"ONIOM:\s*extrapolated energy\s*=\s*({NUMBER})"
        ),
        "oniom_layer_energy_count": len(
            re.findall(rf"ONIOM:\s*gridpoint.*?energy:\s*{NUMBER}", text, re.I)
        ),
        "multiplicity": int(multiplicity[-1]) if multiplicity else None,
    }


def _last_value(text: str, pattern: str) -> float | None:
    matches = re.findall(pattern, text, re.I)
    if not matches:
        return None
    value = float(matches[-1].replace("D", "E").replace("d", "e"))
    return value if math.isfinite(value) else None


def merge_family_evidence(total: dict[str, Any], part: dict[str, Any]) -> None:
    for key, value in part.items():
        if isinstance(value, bool):
            total[key] = total.get(key, False) or value
        elif key.endswith("_count") or key.endswith("_points"):
            total[key] = total.get(key, 0) + value
        elif isinstance(value, list):
            total[key] = (total.get(key, []) + value)[-12:]
        elif value is not None:
            total[key] = value


class FamilyEvidenceScanner:
    """Keep scan/tensor context across buffers without retaining the full log."""

    def __init__(self) -> None:
        self.evidence: dict[str, Any] = {}
        self._scan_table = False
        self._tensor: set[str] | None = None
        self._tensor_invalid = False
        self._incomplete_tensors = 0

    def consume(self, text: str) -> None:
        part = _extract_chunk_evidence(text)
        # Only count energies in a scan summary, not unrelated orbital eigenvalues.
        part["scan_energy_count"] = 0
        part["scan_energy_preview_hartree"] = []
        for line in text.splitlines():
            lower = line.lower()
            if "summary of" in lower and "scan" in lower:
                self._scan_table = True
            elif self._scan_table:
                values = []
                if "eigenvalues --" in lower:
                    values = finite_numbers(line.split("--", 1)[1])
                elif re.match(r"^\s*\d+\s+", line):
                    # Unrelaxed scan: point, scanned coordinates, energy (last column).
                    row = finite_numbers(line)
                    if len(row) >= 3:
                        values = row[-1:]
                elif not line.strip() or "normal termination" in lower:
                    self._scan_table = False
                part["scan_energy_count"] += len(values)
                part["scan_energy_preview_hartree"] = (
                    part["scan_energy_preview_hartree"] + values
                )[-12:]
            if "isotropic" in lower and "=" in line:
                self._finish_tensor()
                self._tensor = set()
                self._tensor_invalid = not bool(
                    re.search(rf"Isotropic\s*=\s*({NUMBER})", line, re.I)
                    and finite_numbers(line.split("=", 1)[1])
                )
            if self._tensor is not None:
                for name, value in re.findall(
                    rf"\b(XX|YX|ZX|XY|YY|ZY|XZ|YZ|ZZ)\s*=\s*({NUMBER})", line
                ):
                    if not math.isfinite(float(value.replace("D", "E").replace("d", "e"))):
                        self._tensor_invalid = True
                    self._tensor.add(name)
        merge_family_evidence(self.evidence, part)

    def _finish_tensor(self) -> None:
        if self._tensor is not None and (len(self._tensor) != 9 or self._tensor_invalid):
            self._incomplete_tensors += 1
        self._tensor = None

    def result(self) -> dict[str, Any]:
        result = dict(self.evidence)
        result["nmr_incomplete_tensor_count"] = self._incomplete_tensors + int(
            self._tensor is not None and (len(self._tensor) != 9 or self._tensor_invalid)
        )
        return result


def extract_family_evidence(text: str) -> dict[str, Any]:
    scanner = FamilyEvidenceScanner()
    scanner.consume(text)
    return scanner.result()


def family_blockers(kind: str, parsed: dict[str, Any], arguments: dict[str, Any]) -> list[str]:
    evidence = parsed.get("family_evidence") or {}
    blockers = []
    if kind == "irc":
        directions = arguments.get("irc_directions") or ["forward", "reverse"]
        if not directions or any(
            direction not in {"forward", "reverse"} for direction in directions
        ):
            return ["invalid_irc_directions"]
        for direction in directions:
            if evidence.get(f"irc_{direction}_points", 0) < 2:
                blockers.append(f"irc_{direction}_path_points_missing")
        if evidence.get("irc_completion_count", 0) < 1:
            blockers.append("irc_path_completion_missing")
    elif kind == "scan":
        if not evidence.get("scan_summary") or evidence.get("scan_energy_count", 0) < 2:
            blockers.append("scan_point_energy_summary_missing")
    elif kind == "tddft":
        states = evidence.get("excited_state_preview", [])
        if (
            not states
            or evidence.get("invalid_excited_state_count", 0)
            or any(
                not math.isfinite(s["energy_ev"])
                or not math.isfinite(s["oscillator_strength"])
                or s["energy_ev"] <= 0
                or s["oscillator_strength"] < 0
                for s in states
            )
        ):
            blockers.append("excitation_energies_and_strengths_missing_or_invalid")
    elif kind == "nmr":
        count = evidence.get("nmr_isotropic_count", 0)
        if (
            not evidence.get("nmr_shielding_header")
            or not count
            or evidence.get("nmr_incomplete_tensor_count", 0)
            or evidence.get("nmr_tensor_component_count", 0) < 9 * count
        ):
            blockers.append("nmr_shielding_tensor_incomplete")
    elif kind == "counterpoise":
        if any(
            evidence.get(field) is None
            for field in ("counterpoise_corrected_energy_hartree", "bsse_energy_hartree")
        ):
            blockers.append("counterpoise_corrected_energy_or_bsse_missing")
    elif kind == "oniom":
        if (
            evidence.get("oniom_extrapolated_energy_hartree") is None
            or evidence.get("oniom_layer_energy_count", 0) < 3
        ):
            blockers.append("oniom_layer_or_extrapolated_energy_missing")
    elif kind == "open_shell":
        spin = parsed.get("spin_diagnostics") or {}
        multiplicity = evidence.get("multiplicity")
        if not multiplicity or multiplicity < 2 or not spin.get("available"):
            blockers.append("open_shell_multiplicity_or_spin_missing")
        else:
            expected = (multiplicity - 1) * (multiplicity + 1) / 4
            tolerance = arguments.get("spin_tolerance")
            if tolerance is None:
                blockers.append("spin_tolerance_required")
            elif not math.isfinite(float(tolerance)) or float(tolerance) < 0:
                blockers.append("spin_tolerance_invalid")
            elif abs(float(spin["s2_after"]) - expected) > float(tolerance):
                blockers.append("spin_contamination_exceeds_tolerance")
    return blockers
