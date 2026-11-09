"""Bounded, shared observations from Gaussian output, without scientific qualification."""

from __future__ import annotations

import math
import re
from typing import Any

NUMBER_PATTERN = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?"
THERMAL_LABELS = {
    "zero_point_correction_hartree": "Zero-point correction",
    "thermal_correction_energy_hartree": "Thermal correction to Energy",
    "thermal_correction_enthalpy_hartree": "Thermal correction to Enthalpy",
    "thermal_correction_gibbs_hartree": "Thermal correction to Gibbs Free Energy",
    "sum_electronic_zero_point_hartree": "Sum of electronic and zero-point Energies",
    "sum_electronic_thermal_energy_hartree": "Sum of electronic and thermal Energies",
    "sum_electronic_thermal_enthalpy_hartree": "Sum of electronic and thermal Enthalpies",
    "sum_electronic_thermal_gibbs_hartree": "Sum of electronic and thermal Free Energies",
}
_THERMAL_PATTERNS = {
    key: re.compile(rf"^\s*{re.escape(label)}\s*=\s*({NUMBER_PATTERN})(?=\s|$)", re.I)
    for key, label in THERMAL_LABELS.items()
}
_CONDITIONS = re.compile(
    rf"Temperature\s+({NUMBER_PATTERN})\s+Kelvin\.\s+Pressure\s+({NUMBER_PATTERN})\s+Atm",
    re.I,
)
_CHARGE = re.compile(r"Charge\s*=\s*([+-]?\d+)\s+Multiplicity\s*=\s*(\d+)", re.I)
_METHOD_BASIS = re.compile(r"[A-Za-z][A-Za-z0-9+().,-]*/[A-Za-z0-9+*(),.\-]+")
_OUTPUT_START = re.compile(
    r"^(?:SCF Done:|Frequencies --|Temperature\b|Charge\s*=|(?:Normal|Error) termination\b|"
    r"Optimization completed\b|Zero-point correction|Thermal correction|Sum of electronic)",
    re.I,
)


def finite_number(value: str) -> float:
    number = float(value.replace("D", "E").replace("d", "e"))
    if not math.isfinite(number):
        raise ValueError("gaussian_nonfinite_number")
    return number


def frequency_observations(text: str) -> tuple[list[float], int]:
    values: list[float] = []
    invalid_count = 0
    for line in text.splitlines():
        if "Frequencies --" not in line:
            continue
        tokens = line.split("Frequencies --", 1)[1].split()
        if not tokens:
            invalid_count += 1
            continue
        for token in tokens:
            if re.fullmatch(NUMBER_PATTERN, token) is None:
                invalid_count += 1
                continue
            try:
                values.append(finite_number(token))
            except ValueError:
                invalid_count += 1
    return values, invalid_count


def frequency_values(text: str) -> list[float]:
    return frequency_observations(text)[0]


def _route_metadata(route: str) -> dict[str, Any]:
    tokens = route.lstrip("#").strip().split()
    if tokens and tokens[0].lower() in {"p", "n", "t"}:
        tokens = tokens[1:]
    # Only identify one unambiguous method/basis pair. ONIOM and option slashes
    # remain in the original route rather than being guessed as a single method.
    pairs = [token for token in tokens if _METHOD_BASIS.fullmatch(token)]
    if any(token.lower().startswith("oniom") for token in tokens):
        pairs = []
    pair = pairs[0] if len(pairs) == 1 else None
    method, basis = pair.split("/", 1) if pair else (None, None)
    return {
        "route_line": route,
        "method": method,
        "basis": basis,
        "job_keywords": [token for token in tokens if token != pair],
    }


class GaussianMetadataScanner:
    """Consume complete lines; retain the latest route's latest thermal block."""

    def __init__(self) -> None:
        self.history: list[dict[str, Any]] = []
        self.history_truncated = False
        self.route_lines: list[str] = []
        self.route_size = 0
        self.collecting_route = False
        self.thermal: dict[str, float | None] = dict.fromkeys(THERMAL_LABELS)
        self.conditions: dict[str, float | None] = dict.fromkeys(
            ("temperature_kelvin", "pressure_atm")
        )
        self.charge: int | None = None
        self.multiplicity: int | None = None

    def _finish_route(self) -> None:
        if not self.collecting_route:
            return
        self.history.append(_route_metadata(" ".join(self.route_lines)))
        if len(self.history) > 64:
            del self.history[0]
            self.history_truncated = True
        self.collecting_route = False

    def consume(self, text: str) -> None:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                self._finish_route()
                self.route_lines = []
                self.route_size = 0
                self.collecting_route = True
                self.thermal = dict.fromkeys(THERMAL_LABELS)
                self.conditions = dict.fromkeys(self.conditions)
                self.charge = self.multiplicity = None
            if self.collecting_route:
                if not stripped or set(stripped) <= {"-"} or _OUTPUT_START.match(stripped):
                    self._finish_route()
                else:
                    self.route_size += len(stripped) + 1
                    if self.route_size > 16_384:
                        raise ValueError("gaussian_route_metadata_exceeds_limit")
                    self.route_lines.append(stripped)
                    continue
            conditions = _CONDITIONS.search(line)
            if conditions:
                self.thermal = dict.fromkeys(THERMAL_LABELS)
                self.conditions = {
                    "temperature_kelvin": finite_number(conditions[1]),
                    "pressure_atm": finite_number(conditions[2]),
                }
            charge = _CHARGE.search(line)
            if charge:
                self.charge, self.multiplicity = int(charge[1]), int(charge[2])
            for key, pattern in _THERMAL_PATTERNS.items():
                match = pattern.search(line)
                if match:
                    self.thermal[key] = finite_number(match[1])
                    break

    def result(self) -> dict[str, Any]:
        self._finish_route()
        route = self.history[-1] if self.history else _route_metadata("")
        return {
            "route": route["route_line"] or None,
            "route_metadata": route,
            "route_history": list(self.history),
            "route_history_truncated": self.history_truncated,
            "thermochemistry": dict(self.thermal),
            "thermochemistry_available": any(value is not None for value in self.thermal.values()),
            "thermochemistry_requested": any(
                re.match(r"^freq(?:\b|=|\()", token, re.I) for token in route["job_keywords"]
            ),
            "conditions": dict(self.conditions),
            "charge": self.charge,
            "multiplicity": self.multiplicity,
        }


def parse_log_metadata(text: str) -> dict[str, Any]:
    scanner = GaussianMetadataScanner()
    scanner.consume(text)
    return scanner.result()
