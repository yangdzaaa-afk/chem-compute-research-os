"""Deterministic input compatibility checks that never edit user files."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .incar import IncarParseResult, as_float, as_int, parse_incar_file, parse_value, truthy
from .structure import parse_kpoints_file, parse_poscar_file, parse_pseudopotential_file

REQUIRED_FILES = ("INCAR", "POSCAR", "KPOINTS", "POTCAR")


def version_tuple(version: str | None) -> tuple[int, ...] | None:
    if not version:
        return None
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", version)
    return tuple(int(part) for part in match.groups() if part is not None) if match else None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _finding(code: str, severity: str, message: str, **details: Any) -> dict[str, Any]:
    return {"code": code, "severity": severity, "message": message, **details}


def _check_incar(incar: IncarParseResult, version: str | None) -> list[dict[str, Any]]:
    values = incar.values
    findings = [_finding(issue.code.upper(), "error" if issue.severity == "error" else issue.severity, issue.message, line=issue.line) for issue in incar.issues]
    if truthy(values.get("LNONCOLLINEAR")) and as_int(values.get("ISPIN")) == 2:
        parsed = version_tuple(version)
        severity = "error" if parsed and parsed >= (6, 5) else "warning"
        findings.append(_finding("NONCOLLINEAR_ISPIN_GATE", severity, "Verify version-specific noncollinear syntax; VASP 6.5.0 rejects the old ISPIN=2/MAGMOM combination."))
    if as_int(values.get("ICHARG")) == 11 and (truthy(values.get("LHFCALC")) or (as_float(values.get("AEXX"), 0.0) or 0.0) != 0.0):
        findings.append(_finding("HYBRID_FIXED_CHARGE_DENSITY", "error", "Do not transfer ordinary-DFT ICHARG=11 to a hybrid band workflow without the official hybrid path."))
    if as_int(values.get("IBRION")) == 0 and "EDIFFG" in values:
        findings.append(_finding("EDIFFG_IN_MD", "warning", "EDIFFG is not an MD structural stopping criterion."))
    if truthy(values.get("LDAU")) and "LMAXMIX" not in values:
        findings.append(_finding("LMAXMIX_UNDECLARED", "warning", "Check LMAXMIX for d/f DFT+U restarts and band calculations."))
    if truthy(values.get("LDIPOL")) and "IDIPOL" not in values:
        findings.append(_finding("DIPOLE_DIRECTION_UNKNOWN", "warning", "LDIPOL is set without an explicit IDIPOL direction."))
    if as_int(values.get("ISPIN")) == 2 and "MAGMOM" not in values:
        findings.append(_finding("MAGMOM_NOT_EXPLICIT", "warning", "Record the magnetic initialization or explain why the default is appropriate."))
    if "ENCUT" not in values:
        findings.append(_finding("ENCUT_UNDECLARED", "warning", "Record the effective cutoff before making an energy comparison."))
    return findings


def check_input_directory(directory: str | Path, *, vasp_version: str | None = None) -> dict[str, Any]:
    root = Path(directory)
    files = {name: root / name for name in REQUIRED_FILES}
    findings: list[dict[str, Any]] = []
    incar = parse_incar_file(files["INCAR"]) if files["INCAR"].exists() else IncarParseResult()
    kspacing = as_float(incar.values.get("KSPACING"))
    missing = [name for name, path in files.items() if not path.exists() and not (name == "KPOINTS" and kspacing is not None and kspacing > 0)]
    findings.extend(_finding("MISSING_INPUT", "error", f"Required input file is missing: {name}", file=name) for name in missing)
    poscar = parse_poscar_file(files["POSCAR"]) if files["POSCAR"].exists() else None
    kpoints = parse_kpoints_file(files["KPOINTS"]) if files["KPOINTS"].exists() else None
    potcar = parse_pseudopotential_file(files["POTCAR"]) if files["POTCAR"].exists() else None
    findings.extend(_check_incar(incar, vasp_version))
    if poscar and not poscar.valid:
        findings.append(_finding("INVALID_POSCAR", "error", "; ".join(poscar.issues)))
    if kpoints and not kpoints.valid:
        findings.append(_finding("INVALID_KPOINTS", "error", "; ".join(kpoints.issues)))
    if potcar and not potcar.species:
        findings.append(_finding("POTCAR_METADATA_UNAVAILABLE", "warning", "No TITEL metadata was found; species/order cannot be checked."))
    if potcar:
        encut = as_float(incar.values.get("ENCUT"))
        known_enmax = [value for value in potcar.enmax if value is not None]
        if encut is not None and known_enmax and encut < max(known_enmax):
            findings.append(_finding("ENCUT_BELOW_ENMAX", "warning", "Declared ENCUT is below the largest PAW ENMAX; require target-observable convergence evidence."))
    if poscar and potcar and poscar.species and potcar.species and poscar.species != potcar.species:
        findings.append(_finding("POTCAR_POSCAR_ORDER_MISMATCH", "error", "POSCAR species order differs from local pseudopotential metadata.", poscar=poscar.species, potcar=potcar.species))
    if poscar and poscar.valid:
        for tag in ("LDAUL", "LDAUU", "LDAUJ", "MAGMOM"):
            if tag not in incar.values:
                continue
            value = incar.values[tag]
            size = len(value) if isinstance(value, list) else 1
            expected = poscar.atom_count * (3 if truthy(incar.values.get("LNONCOLLINEAR")) or truthy(incar.values.get("LSORBIT")) else 1) if tag == "MAGMOM" else len(poscar.counts)
            if size != expected:
                findings.append(_finding("INPUT_ARRAY_LENGTH", "error", f"{tag} has {size} entries; expected {expected}", tag=tag))
    hashes = {name: sha256(path) for name, path in files.items() if path.exists()}
    blocking_unknowns = []
    if not vasp_version:
        blocking_unknowns.append("VASP version")
    if not incar.supported:
        blocking_unknowns.append("unsupported INCAR syntax")
    if poscar and not poscar.species:
        blocking_unknowns.append("VASP4 POSCAR species labels; validate against local POTCAR order")
    if potcar and any(value is None for value in potcar.enmax):
        blocking_unknowns.append("POTCAR ENMAX metadata")
    return {
        "directory": str(root.resolve()),
        "version": vasp_version or "unknown",
        "files": {name: path.exists() for name, path in files.items()},
        "hashes": hashes,
        "incar": incar.as_dict(),
        "poscar": poscar.as_dict() if poscar else None,
        "kpoints": kpoints.as_dict() if kpoints else None,
        "pseudopotential_metadata": potcar.as_dict() if potcar else None,
        "findings": findings,
        "blocking_unknowns": blocking_unknowns,
    }


def _comparison_value(field: str, value: Any) -> Any:
    """Conservative declared-value normalization; never infer missing defaults."""
    if field == "DIPOL":
        # A manifest may use INCAR text while the parser returns a numeric list.
        parsed = parse_value(value) if isinstance(value, str) else value
        if isinstance(parsed, (list, tuple)):
            return tuple(_comparison_value("IDIPOL", item) for item in parsed)
        return parsed
    if type(value) in (int, float):
        from decimal import Decimal
        return Decimal(str(value))
    if not isinstance(value, str):
        return value
    text = value.strip()
    if field == "LREAL":
        return {"a": "auto", "auto": "auto", "o": "on", "on": "on",
                "t": True, ".true.": True, "true": True,
                "f": False, ".false.": False, "false": False}.get(text.casefold(), text)
    if field in {"LDAU", "LSORBIT", "LNONCOLLINEAR", "LHFCALC", "LASPH", "LUSE_VDW", "KGAMMA", "LDIPOL"}:
        return {"t": True, ".true.": True, "true": True,
                "f": False, ".false.": False, "false": False}.get(text.casefold(), text)
    if field in {"ENCUT", "ISMEAR", "SIGMA", "EDIFF", "ISPIN", "LDAUTYPE", "ISIF", "AEXX", "HFSCREEN", "NELECT", "IVDW", "ISTART", "ICHARG", "KSPACING", "IDIPOL", "charge"}:
        try:
            from decimal import Decimal, InvalidOperation
            result = Decimal(text.replace("D", "E").replace("d", "e"))
            return result if result.is_finite() else text
        except InvalidOperation:
            return text
    if field in {"PREC", "GGA", "METAGGA"}:
        return text.casefold()
    return value


def compare_input_metadata(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Compare only declared invariants; absence remains unknown."""
    fields = ("ENCUT", "ISMEAR", "SIGMA", "EDIFF", "ISPIN", "LDAU", "LDAUTYPE", "LDAUL", "LDAUU", "LDAUJ", "LSORBIT", "LNONCOLLINEAR", "ISIF", "GGA", "METAGGA", "LHFCALC", "AEXX", "HFSCREEN", "NELECT", "PREC", "LREAL", "LASPH", "IVDW", "LUSE_VDW", "LDIPOL", "IDIPOL", "DIPOL", "ISTART", "ICHARG", "POTCAR", "KPOINTS", "KSPACING", "KGAMMA", "structure_provenance", "charge", "restart_provenance")
    def normalize(data):
        if "incar" not in data:
            return data
        values = dict((data.get("incar") or {}).get("values", {}))
        values["POTCAR"] = (data.get("hashes") or {}).get("POTCAR")
        values["KPOINTS"] = data.get("kpoints")
        values["structure_provenance"] = (data.get("hashes") or {}).get("POSCAR")
        return values
    left, right = normalize(left), normalize(right)
    differences: list[dict[str, Any]] = []
    unknowns: list[str] = []
    for field in fields:
        left_value = left.get(field)
        right_value = right.get(field)
        if left_value is None or right_value is None:
            unknowns.append(field)
        elif _comparison_value(field, left_value) != _comparison_value(field, right_value):
            differences.append({"field": field, "left": left_value, "right": right_value})
    return {"comparable": not differences and not unknowns, "status": "different" if differences else ("unknown" if unknowns else "equal"), "differences": differences, "unknowns": unknowns, "policy": "Strict metadata identity only; differences require an observable-specific convergence/provenance review. Different structures may be intentional."}
