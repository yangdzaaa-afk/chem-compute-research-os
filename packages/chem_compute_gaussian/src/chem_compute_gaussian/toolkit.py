from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chem_compute_core.file_output import write_new_text
from chem_compute_core.log_stream import scan_text_log

from chem_compute_gaussian.family_evidence import (
    FamilyEvidenceScanner,
    extract_family_evidence,
    family_blockers,
)
from chem_compute_gaussian.geometry_convergence import GaussianGeometryScanner
from chem_compute_gaussian.log_metadata import (
    NUMBER_PATTERN,
    GaussianMetadataScanner,
    finite_number,
    frequency_observations,
    frequency_values,
    parse_log_metadata,
)
from chem_compute_gaussian.log_segments import GaussianLogBoundary

JsonDict = dict[str, Any]

DEFAULT_MAIN_PYTHON = r"B:\Chem_Compute\.venv-main\Scripts\python.exe"

RENDER_KIND_OPTIONS: dict[str, dict[str, Any]] = {
    "input": {},
    "link1": {},
    "sp": {"jobs": ["sp"]},
    "opt": {"jobs": ["opt"]},
    "freq": {"jobs": ["freq"]},
    "opt_freq": {"jobs": ["opt", "freq"]},
    "ts": {"jobs": ["opt=(ts,calcfc,noeigentest)", "freq"]},
    "qst2": {"jobs": ["opt=(qst2,calcfc)"], "needs_sections": 2},
    "qst3": {"jobs": ["opt=(qst3,calcfc)"], "needs_sections": 3},
    "irc": {"jobs": ["irc=(calcfc,forward,reverse)"]},
    "scan_modredundant": {"jobs": ["opt=modredundant"]},
    "td_dft": {"jobs": ["td"]},
    "nmr": {"jobs": ["nmr"]},
    "epr": {"jobs": ["epr"]},
    "counterpoise": {"jobs": ["counterpoise=2"]},
    "oniom": {"jobs": ["oniom"]},
    "genecp": {"suffix": "genecp"},
    "nbo": {"jobs": ["pop=nbo"]},
    "stability": {"jobs": ["stable=opt"]},
}

GATE_EXPECTATIONS: dict[str, dict[str, Any]] = {
    "single_point": {"require_normal": True, "require_energy": True},
    "minimum": {
        "require_normal": True,
        "require_energy": True,
        "require_optimization": True,
        "require_stationary_point": True,
        "imaginary": 0,
    },
    "transition_state": {"require_normal": True, "require_energy": True, "imaginary": 1},
    "qst": {"require_normal": True, "require_energy": True, "imaginary": 1},
    "irc": {"require_normal": True, "require_energy": True},
    "scan": {"require_normal": True, "require_energy": True},
    "open_shell": {"require_normal": True, "require_energy": True},
    "tddft": {"require_normal": True},
    "nmr": {"require_normal": True},
    "counterpoise": {"require_normal": True, "require_energy": True},
    "oniom": {"require_normal": True, "require_energy": True},
    "thermochemistry": {
        "require_normal": True,
        "require_freq": True,
        "require_optimization": True,
        "require_stationary_point": True,
        "require_thermochemistry": True,
        "require_conditions": True,
    },
}


@dataclass(frozen=True)
class RenderedInput:
    text: str
    route: str
    title: str


def boundary_payload(
    payload: JsonDict,
    *,
    status: str,
    scheduler_completed: bool | None = None,
    gaussian_normal_termination: bool | None = None,
    scientific_gate_status: str = "unknown",
    publication_ready: bool = False,
    side_effect_level: str = "P1_local_file_write",
    evidence_ceiling: str = "developer_tool_gaussian_only",
) -> JsonDict:
    base: JsonDict = {
        "status": status,
        "scheduler_completed": scheduler_completed,
        "gaussian_normal_termination": gaussian_normal_termination,
        "scientific_gate_status": scientific_gate_status,
        "evidence_ceiling": evidence_ceiling,
        "publication_ready": publication_ready,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "side_effect_level": side_effect_level,
        "warnings": [],
        "blockers": [],
        "input_refs": [],
        "output_refs": [],
        "provenance": {
            "engine": "chem_compute_gaussian.toolkit",
            "boundary": "tool result only; product evidence/gate remains authoritative",
        },
    }
    base.update(payload)
    base.setdefault("warnings", [])
    base.setdefault("blockers", [])
    base.setdefault("input_refs", [])
    base.setdefault("output_refs", [])
    base.setdefault("provenance", {})
    base["can_promote_to_success"] = False
    base["can_promote_to_claim_evidence"] = False
    base.setdefault("evidence_ceiling", evidence_ceiling)
    base["publication_ready"] = publication_ready
    return base


def route_for_kind(kind: str, arguments: JsonDict) -> str:
    explicit = _optional_string(arguments.get("route"))
    if explicit:
        return explicit if explicit.startswith("#") else f"# {explicit}"
    method = _optional_string(arguments.get("method")) or "B3LYP"
    basis = _optional_string(arguments.get("basis")) or "6-31G(d)"
    options = RENDER_KIND_OPTIONS.get(kind, {})
    jobs = [str(item) for item in arguments.get("job_keywords") or options.get("jobs") or []]
    suffix = _optional_string(arguments.get("basis_suffix")) or _optional_string(
        options.get("suffix")
    )
    method_basis = f"{method}/{basis}{' ' + suffix if suffix else ''}"
    route_parts = [*jobs, method_basis]
    extra = _optional_string(arguments.get("extra_route"))
    if extra:
        route_parts.append(extra)
    return "# " + " ".join(route_parts).strip()


def render_gaussian_input(kind: str, arguments: JsonDict) -> RenderedInput:
    if "raw_text" in arguments and _optional_string(arguments.get("raw_text")):
        text = str(arguments["raw_text"])
        return RenderedInput(text=text if text.endswith("\n") else text + "\n", route="", title="")

    route = route_for_kind(kind, arguments)
    title = _optional_string(arguments.get("title")) or f"Chem Compute Gaussian {kind}"
    charge = int(arguments.get("charge") or 0)
    multiplicity = int(arguments.get("multiplicity") or 1)
    coordinates = str(arguments.get("coordinates") or "").strip()
    route_lower = route.lower()
    uses_checkpoint_geometry = "geom=check" in route_lower
    if not coordinates and kind not in {"link1"} and not uses_checkpoint_geometry:
        raise ValueError("coordinates are required unless raw_text is supplied")

    header: list[str] = []
    if checkpoint := _optional_string(arguments.get("checkpoint")):
        header.append(f"%chk={checkpoint}")
    if memory := _optional_string(arguments.get("memory")):
        header.append(f"%mem={memory}")
    if nproc := arguments.get("nprocshared"):
        header.append(f"%nprocshared={int(nproc)}")

    sections = [str(section).strip() for section in arguments.get("sections") or []]
    if sections:
        body = "\n--Link1--\n".join(section + "\n" for section in sections)
        return RenderedInput(
            text=body if body.endswith("\n") else body + "\n", route=route, title=title
        )

    lines: list[str] = []
    lines.extend(header)
    lines.extend([route, "", title, ""])
    if uses_checkpoint_geometry and not coordinates:
        lines.append("")
    else:
        lines.append(f"{charge} {multiplicity}")
        lines.extend(coordinates.splitlines())
        lines.append("")

    extras = []
    for key in ["modredundant", "basis_block", "ecp_block", "oniom_layers", "nbo_block"]:
        value = _render_extra_block(arguments.get(key))
        if value:
            extras.append(value)
    for extra in extras:
        lines.extend(["", extra.strip(), ""])
    return RenderedInput(text="\n".join(lines).rstrip() + "\n\n", route=route, title=title)


def write_gaussian_input(kind: str, arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).absolute()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = render_gaussian_input(kind, arguments)
    write_new_text(output_path, rendered.text, encoding="utf-8")
    route_audit = audit_route({"route": rendered.route}) if rendered.route else {}
    return boundary_payload(
        {
            "path": str(output_path),
            "bytes": output_path.stat().st_size,
            "kind": kind,
            "route": rendered.route,
            "title": rendered.title,
            "route_audit": route_audit,
            "output_refs": [str(output_path)],
        },
        status="ok",
        side_effect_level="P1_local_file_write",
    )


def _render_extra_block(value: Any) -> str | None:
    if isinstance(value, list):
        lines: list[str] = []
        for item in value:
            if isinstance(item, dict):
                lines.append(" ".join(f"{key}={val}" for key, val in item.items()))
            else:
                lines.append(str(item))
        text = "\n".join(line.strip() for line in lines if line.strip())
        return text or None
    return _optional_string(value)


def audit_route(arguments: JsonDict) -> JsonDict:
    route = str(arguments.get("route") or "").strip()
    normalized = route if route.startswith("#") else f"# {route}" if route else ""
    lower = normalized.lower()
    warnings: list[str] = []
    blockers: list[str] = []
    if not normalized:
        blockers.append("route_missing")
    if "/" not in normalized and "gen" not in lower and "oniom" not in lower:
        warnings.append("route_lacks_explicit_basis_separator")
    if not any(token in lower for token in ["opt", "freq", "sp", "irc", "td", "nmr", "epr"]):
        warnings.append("route_lacks_obvious_job_type")
    has_checkpoint_geometry = bool(
        re.search(r"\bgeom\s*=\s*(?:\(\s*)?(?:allcheck|check|checkpoint)\b", lower)
    )
    if "guess=read" in lower and not has_checkpoint_geometry:
        warnings.append("guess_read_without_geom_check")
    return boundary_payload(
        {"route": normalized, "warnings": warnings, "blockers": blockers},
        status="PASS" if not blockers else "BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def audit_input_text(arguments: JsonDict) -> JsonDict:
    text = _load_text_from_args(arguments)
    lower = text.lower()
    warnings: list[str] = []
    blockers: list[str] = []
    route_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("#")]
    checkpoint_geometry = uses_checkpoint_geometry(lower)
    checkpoint_charge_multiplicity = checkpoint_geometry and "guess=read" in lower
    if not route_lines:
        blockers.append("route_missing")
    if not checkpoint_charge_multiplicity and not re.search(
        r"^\s*-?\d+\s+\d+\s*$", text, flags=re.MULTILINE
    ):
        blockers.append("charge_multiplicity_missing")
    if "counterpoise" in lower and "fragment" not in lower:
        warnings.append("counterpoise_fragment_labels_not_detected")
    if "oniom" in lower and not re.search(r"\b[HLM]\b", text):
        warnings.append("oniom_layer_markers_not_detected")
    modredundant_findings = audit_modredundant_scan_lines(text)
    if modredundant_findings:
        blockers.append("modredundant_scan_initial_value_missing")
    return boundary_payload(
        {
            "route_lines": route_lines,
            "warnings": warnings,
            "blockers": blockers,
            "modredundant_findings": modredundant_findings,
            "checkpoint_geometry": checkpoint_geometry,
            "checkpoint_charge_multiplicity": checkpoint_charge_multiplicity,
            "input_refs": [str(arguments["path"])] if arguments.get("path") else [],
        },
        status="ok" if not blockers else "BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def audit_charge_multiplicity(arguments: JsonDict) -> JsonDict:
    charge = int(arguments.get("charge") or 0)
    multiplicity = int(arguments.get("multiplicity") or 1)
    electron_count = arguments.get("electron_count")
    warnings: list[str] = []
    blockers: list[str] = []
    if multiplicity < 1:
        blockers.append("invalid_multiplicity")
    if electron_count is not None:
        parity = (int(electron_count) - charge) % 2
        if (multiplicity % 2) == parity:
            warnings.append("charge_multiplicity_parity_unusual")
    return boundary_payload(
        {
            "charge": charge,
            "multiplicity": multiplicity,
            "warnings": warnings,
            "blockers": blockers,
        },
        status="PASS" if not blockers else "BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def _parse_gaussian_segment(text: str, *, source: str | None = None) -> JsonDict:
    lower = text.lower()
    scf_records = re.findall(r"^[ \t]*SCF Done:([^\r\n]*)", text, re.M)
    scf_values = []
    for record in scf_records:
        energy = re.match(rf"\s+E\([^)]+\)\s+=\s*({NUMBER_PATTERN})(?=\s|$)", record)
        scf_values.append(finite_number(energy[1]) if energy else None)
    freq_values, invalid_frequency_count = frequency_observations(text)
    errors = classify_error_text(text)
    failure_context = gaussian_failure_context(text)
    spin_diagnostics = parse_spin_diagnostics(text)
    normal_termination = "normal termination of gaussian" in lower
    error_termination = "error termination" in lower
    if normal_termination and not error_termination:
        errors = {"failure_class": "none", "markers": []}
    parsed: JsonDict = {
        "source": source,
        "normal_termination": normal_termination,
        "error_termination": error_termination,
        "last_scf_energy_hartree": scf_values[-1] if scf_values else None,
        "scf_energy_count": len(scf_records),
        "frequency_count": len(freq_values),
        "invalid_frequency_count": invalid_frequency_count,
        "frequencies_cm1": freq_values[-12:],
        "imaginary_frequency_count": sum(1 for value in freq_values if value < 0),
        "optimization_completed": "optimization completed" in lower,
        "stationary_point_found": "stationary point found" in lower,
        "error_markers": errors["markers"],
        "failure_class": errors["failure_class"],
        "spin_diagnostics": spin_diagnostics,
        "job_type": infer_gaussian_job_type(lower),
        **parse_log_metadata(text),
        "wavefunction_stability": parse_wavefunction_stability(lower),
        "family_evidence": extract_family_evidence(text),
        **failure_context,
    }
    return parsed


class GaussianLogScanner:
    """Current-step observations and bounded history; no inherited scientific values."""

    def __init__(self, *, source: str | None = None, all_frequencies: bool = False) -> None:
        self.source = source
        self.all_frequencies = all_frequencies
        self.boundary = GaussianLogBoundary()
        self.history: list[JsonDict] = []
        self.history_truncated = False
        self.route_history: list[JsonDict] = []
        self.route_history_truncated = False
        self._reset()

    def _reset(self) -> None:
        self.parsed = _parse_gaussian_segment("", source=self.source)
        self.metadata = GaussianMetadataScanner()
        self.family = FamilyEvidenceScanner()
        self.geometry = GaussianGeometryScanner(start_line=self.boundary.start_line)

    def _archive(self, *, end_line: int) -> None:
        current = self._current_result()
        self.history.append(
            {
                "segment_index": self.boundary.segment_count - 2,
                "start_line": self._start_line,
                "end_line": end_line,
                "geometry_convergence": {
                    key: current["geometry_convergence"][key] for key in ("latest", "table_count")
                },
                **{
                    key: current[key]
                    for key in (
                        "normal_termination",
                        "error_termination",
                        "last_scf_energy_hartree",
                        "frequency_count",
                        "imaginary_frequency_count",
                        "optimization_completed",
                        "route_metadata",
                    )
                },
            }
        )
        if len(self.history) > 64:
            del self.history[0]
            self.history_truncated = True
        self.route_history += current["route_history"]
        self.route_history_truncated |= current["route_history_truncated"]
        if len(self.route_history) > 64:
            self.route_history = self.route_history[-64:]
            self.route_history_truncated = True
        self._reset()

    def consume(self, text: str) -> None:
        # Shared file reader supplies complete lines, including the last partial line.
        block: list[str] = []
        self._start_line = self.boundary.start_line
        for line in text.splitlines(keepends=True):
            if self.boundary.consume_line(line):
                self._consume_part("".join(block))
                block = []
                self._archive(end_line=self.boundary.line_number - 1)
                self._start_line = self.boundary.start_line
            block.append(line)
        self._consume_part("".join(block))

    def _consume_part(self, text: str) -> None:
        if not text:
            return
        self.metadata.consume(text)
        self.family.consume(text)
        self.geometry.consume(text)
        part = _parse_gaussian_segment(text, source=self.source)
        parsed = self.parsed
        for key in (
            "normal_termination",
            "error_termination",
            "optimization_completed",
            "stationary_point_found",
        ):
            parsed[key] |= part[key]
        for key in (
            "scf_energy_count",
            "frequency_count",
            "imaginary_frequency_count",
            "invalid_frequency_count",
        ):
            parsed[key] += part[key]
        if part["scf_energy_count"]:
            parsed["last_scf_energy_hartree"] = part["last_scf_energy_hartree"]
        frequencies = frequency_values(text) if self.all_frequencies else part["frequencies_cm1"]
        parsed["frequencies_cm1"] += frequencies
        if not self.all_frequencies:
            parsed["frequencies_cm1"] = parsed["frequencies_cm1"][-12:]
        parsed["error_markers"] = sorted(set(parsed["error_markers"] + part["error_markers"]))
        if part["failure_class"] != "none":
            parsed["failure_class"] = part["failure_class"]
        priorities = {None: 0, "optimization": 1, "frequency": 2, "stability": 3}
        if priorities[part["job_type"]] > priorities[parsed["job_type"]]:
            parsed["job_type"] = part["job_type"]
        for key in (
            "failure_stage",
            "failure_link",
            "error_link",
            "offending_token",
            "suggested_fix",
        ):
            if part.get(key) is not None:
                parsed[key] = part[key]
        if part["spin_diagnostics"].get("available"):
            parsed["spin_diagnostics"] = part["spin_diagnostics"]
        if part["wavefunction_stability"].get("checked"):
            parsed["wavefunction_stability"] = part["wavefunction_stability"]

    def _current_result(self) -> JsonDict:
        current = dict(self.parsed)
        current.update(self.metadata.result())
        current["family_evidence"] = self.family.result()
        current["geometry_convergence"] = self.geometry.result()
        if current["normal_termination"] and not current["error_termination"]:
            current.update(failure_class="none", error_markers=[])
        return current

    def result(self) -> JsonDict:
        current = self._current_result()
        routes = self.route_history + current["route_history"]
        current["route_history"] = routes[-64:]
        current["route_history_truncated"] |= self.route_history_truncated or len(routes) > 64
        current["log_scope"] = {
            "policy": "current_segment_only",
            "segment_count": self.boundary.segment_count,
            "segment_index": self.boundary.segment_count - 1,
            "start_line": self.boundary.start_line,
            "end_line": self.boundary.line_number,
            "history": list(self.history),
            "history_truncated": self.history_truncated,
        }
        return current


def parse_gaussian_text(text: str, *, source: str | None = None) -> JsonDict:
    scanner = GaussianLogScanner(source=source)
    scanner.consume(text)
    return scanner.result()


def parse_gaussian_file(arguments: JsonDict, *, kind: str = "generic") -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    limit = int(arguments.get("max_bytes", 4_000_000))
    scanner = GaussianLogScanner(source=str(path))
    readback = scan_text_log(path, scanner.consume, buffer_bytes=limit)
    parsed = scanner.result()
    parsed.update(readback)
    cclib_data = (
        parse_with_cclib_bridge(
            path,
            arguments,
            segment_start_line=parsed["log_scope"]["start_line"],
            source_sha256=parsed["source_sha256"],
        )
        if arguments.get("use_cclib", True)
        else {}
    )
    if cclib_data:
        parsed["cclib_status"] = {
            "status": cclib_data.get("status"),
            "version": cclib_data.get("version"),
            "blockers": cclib_data.get("blockers", []),
            "python": cclib_data.get("python"),
            "segment_start_line": parsed["log_scope"]["start_line"],
        }
    if "cclib_source_changed" in cclib_data.get("blockers", []):
        parsed.update(source_unchanged=False, truncated=True)
    if cclib_data.get("status") == "ok":
        parsed["cclib"] = cclib_data.get("data", {})
    return boundary_payload(
        {"kind": kind, "path": str(path), "parsed": parsed, "input_refs": [str(path)]},
        status="ok",
        gaussian_normal_termination=bool(parsed["normal_termination"]),
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def parse_with_cclib_bridge(
    path: Path,
    arguments: JsonDict | None = None,
    *,
    segment_start_line: int | None = None,
    source_sha256: str | None = None,
) -> JsonDict:
    if segment_start_line is None:
        boundary = GaussianLogBoundary()

        def observe(text: str) -> None:
            for line in text.splitlines(keepends=True):
                boundary.consume_line(line)

        readback = scan_text_log(path, observe)
        if not readback["source_unchanged"]:
            return {"status": "BLOCK", "blockers": ["cclib_source_changed"]}
        segment_start_line = boundary.start_line
        source_sha256 = readback["source_sha256"]
    python = _optional_string((arguments or {}).get("python")) or (
        DEFAULT_MAIN_PYTHON if Path(DEFAULT_MAIN_PYTHON).is_file() else sys.executable
    )
    if not Path(python).exists():
        return {"status": "BLOCK", "blockers": ["cclib_python_missing"], "python": python}
    code = r"""
import json
import sys

def jsonable(value):
    if hasattr(value, "tolist"):
        return jsonable(value.tolist())
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): jsonable(val) for key, val in value.items()}
    return value

try:
    import cclib
    import hashlib
    import tempfile
    # cclib rewinds file objects; isolate this step with bounded temporary spooling.
    with tempfile.NamedTemporaryFile(mode="w+", suffix=".log", encoding="utf-8") as segment:
        digest = hashlib.sha256()
        with open(sys.argv[1], "rb") as source:
            for number, raw in enumerate(source, 1):
                digest.update(raw)
                if number >= int(sys.argv[2]):
                    segment.write(raw.decode("utf-8", errors="replace"))
        if sys.argv[3] and digest.hexdigest() != sys.argv[3]:
            print(json.dumps({"status": "BLOCK", "blockers": ["cclib_source_changed"]}))
            sys.exit(0)
        segment.seek(0)
        data = cclib.parser.Gaussian(segment.file, loglevel=50).parse()
    if data is None:
        print(json.dumps({"status": "BLOCK", "blockers": ["cclib_parse_returned_none"]}))
    else:
        attrs = {}
        for name in ["scfenergies", "atomnos", "atomcoords", "vibfreqs", "homos", "moenergies"]:
            if hasattr(data, name):
                value = getattr(data, name)
                try:
                    attrs[name] = jsonable(value)
                except Exception:
                    attrs[name] = str(value)
        try:
            import numpy as np
            if not 0 < len(data.atomnos) <= 10000:
                raise ValueError("geometry_atom_limit")
            frame = data.atomcoords[-1]
            if frame.shape != (len(data.atomnos), 3) or not np.isfinite(frame).all():
                raise ValueError("geometry_incomplete_or_nonfinite")
            xyz = cclib.io.ccwrite(data, outputtype="xyz", indices=[len(data.atomcoords)-1], returnstr=True)
            lines = xyz.splitlines()
            lines[1] = "Last observed Gaussian geometry (angstrom)"
            attrs["geometry_xyz"] = "\n".join(lines) + "\n"
        except (AttributeError, ValueError, IndexError, TypeError):
            attrs["geometry_diagnostic"] = "complete_geometry_unavailable"
        print(json.dumps({"status": "ok", "version": getattr(cclib, "__version__", "unknown"), "data": attrs}))
except Exception as exc:
    print(json.dumps({"status": "BLOCK", "blockers": ["cclib_exception"], "error": type(exc).__name__ + ": " + str(exc)}))
"""
    try:
        completed = subprocess.run(
            [python, "-c", code, str(path), str(segment_start_line), source_sha256 or ""],
            text=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=int((arguments or {}).get("timeout_seconds") or 60),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "BLOCK",
            "blockers": ["cclib_timeout"],
            "error": str(exc),
            "python": python,
        }
    stdout = completed.stdout.strip()
    try:
        payload = json.loads(stdout) if stdout else {}
    except json.JSONDecodeError:
        payload = {"status": "BLOCK", "blockers": ["cclib_invalid_json"], "stdout": stdout}
    payload["exit_code"] = completed.returncode
    payload["stderr"] = completed.stderr[-4000:]
    payload["python"] = python
    if payload.get("status") == "ok" and not (arguments or {}).get("include_cclib_arrays"):
        payload["data"] = summarize_cclib_data(dict(payload.get("data") or {}))
    return payload


def summarize_cclib_data(data: JsonDict) -> JsonDict:
    summary: JsonDict = {}
    for name in ("geometry_xyz", "geometry_diagnostic"):
        if name in data:
            summary[name] = data[name]
    if data.get("scfenergies"):
        values = data["scfenergies"]
        summary["scfenergies_count"] = len(values)
        summary["last_scfenergy_ev"] = values[-1]
    if data.get("atomnos"):
        summary["atom_count"] = len(data["atomnos"])
        summary["atomnos"] = data["atomnos"][:20]
    if data.get("atomcoords"):
        coords = data["atomcoords"]
        summary["geometry_steps"] = len(coords)
        summary["last_atomcoords"] = coords[-1][:20] if coords else []
    if data.get("vibfreqs"):
        freqs = data["vibfreqs"]
        summary["vibfreq_count"] = len(freqs)
        summary["vibfreqs_preview"] = freqs[:20]
    if data.get("homos"):
        summary["homos"] = data["homos"]
    if data.get("moenergies"):
        energies = data["moenergies"]
        summary["moenergy_sets"] = len(energies)
        summary["moenergies_preview"] = [values[:20] for values in energies[:2]]
    return summary


def gate_gaussian_result(gate_kind: str, arguments: JsonDict) -> JsonDict:
    if arguments.get("parsed"):
        parsed = dict(arguments["parsed"])
        source = _optional_string(arguments.get("path"))
    elif arguments.get("log_text"):
        parsed = parse_gaussian_text(str(arguments["log_text"]))
        source = None
    else:
        parse_arguments = dict(arguments)
        parse_arguments.setdefault("use_cclib", False)
        parsed_payload = parse_gaussian_file(parse_arguments, kind=gate_kind)
        parsed = dict(parsed_payload["parsed"])
        source = parsed_payload.get("path")
    expectation = GATE_EXPECTATIONS.get(gate_kind, {})
    blockers: list[str] = []
    warnings: list[str] = []
    if gate_kind not in GATE_EXPECTATIONS:
        blockers.append("unknown_gate_kind")
    blockers.extend(family_blockers(gate_kind, parsed, arguments))
    if parsed.get("error_termination"):
        blockers.append("gaussian_error_termination")
    if parsed.get("truncated"):
        blockers.append("incomplete_log_evidence")
    if parsed.get("invalid_frequency_count"):
        blockers.append("frequency_values_invalid_or_nonfinite")
    if expectation.get("require_normal") and not parsed.get("normal_termination"):
        blockers.append("gaussian_normal_termination_missing")
    if expectation.get("require_energy") and parsed.get("last_scf_energy_hartree") is None:
        blockers.append("scf_energy_missing")
    if expectation.get("require_optimization") and not parsed.get("optimization_completed"):
        blockers.append("optimization_completion_missing")
    if expectation.get("require_stationary_point") and not parsed.get("stationary_point_found"):
        blockers.append("stationary_point_missing")
    if expectation.get("require_freq") and not parsed.get("frequency_count"):
        blockers.append("frequencies_missing")
    if expectation.get("require_thermochemistry") and not parsed.get("thermochemistry_available"):
        blockers.append("thermochemistry_data_missing")
    if expectation.get("require_conditions"):
        conditions = parsed.get("conditions") or {}
        if conditions.get("temperature_kelvin") is None:
            blockers.append("temperature_condition_missing")
        if conditions.get("pressure_atm") is None:
            blockers.append("pressure_condition_missing")
    if "imaginary" in expectation and parsed.get("frequency_count"):
        expected_imag = int(expectation["imaginary"])
        actual_imag = int(parsed.get("imaginary_frequency_count") or 0)
        if actual_imag != expected_imag:
            blockers.append(f"imaginary_frequency_count_{actual_imag}_expected_{expected_imag}")
    elif "imaginary" in expectation:
        blockers.append("frequency_data_missing")
    if parsed.get("failure_class") not in {None, "none"}:
        warnings.append(f"failure_marker:{parsed['failure_class']}")
    if gate_kind == "scan" and parsed.get("failure_stage") == "input_parsing":
        blockers.append("scan_input_parse_error")
    status = "PASS" if not blockers else "BLOCK"
    return boundary_payload(
        {
            "gate_kind": gate_kind,
            "validation_scope": "required_family_output_evidence_only",
            "parsed": parsed,
            "warnings": warnings,
            "blockers": blockers,
            "input_refs": [source] if source else [],
        },
        status=status,
        gaussian_normal_termination=bool(parsed.get("normal_termination")),
        scientific_gate_status=status,
        side_effect_level="P0_readonly",
    )


def classify_error_text(text: str) -> JsonDict:
    lower = text.lower()
    marker_map = {
        "scf_convergence": ["convergence failure", "scf has not converged"],
        "opt_convergence": ["optimization stopped", "maximum number of optimization cycles"],
        "input_parse_error": [
            "wanted a floating point number as input",
            "found an integer as input",
        ],
        "basis_error": ["basis set data is not found", "wanted an integer as input"],
        "memory_error": ["galloc", "malloc failed", "out-of-memory"],
        "syntax_error": ["qpeerr", "end of file in zsymb"],
    }
    markers = [
        name for name, needles in marker_map.items() if any(needle in lower for needle in needles)
    ]
    if (
        "error termination" in lower
        and ("l9999" in lower or "link 9999" in lower)
        and "link9999" not in markers
    ):
        markers.append("link9999")
    if "error termination" in lower and not markers:
        markers.append("error_termination")
    return {"failure_class": markers[0] if markers else "none", "markers": markers}


def audit_modredundant_scan_lines(text: str) -> list[JsonDict]:
    atom_count = gaussian_cartesian_atom_count(text)
    findings: list[JsonDict] = []
    for line_number, line in enumerate(text.splitlines()):
        tokens = line.split()
        if len(tokens) < 5 or tokens[0].upper() not in {"B", "A", "D", "L", "O"}:
            continue
        scan_index = next((index for index, token in enumerate(tokens) if token.upper() == "S"), -1)
        if scan_index < 0 or scan_index + 2 >= len(tokens):
            continue
        atom_tokens = tokens[1:scan_index]
        atom_indices = [int(token) for token in atom_tokens if token.isdigit()]
        after_scan = tokens[scan_index + 1 :]
        integer_then_float = (
            len(after_scan) >= 2 and token_is_int(after_scan[0]) and token_is_float(after_scan[1])
        )
        if integer_then_float:
            if scan_line_has_explicit_initial_value(tokens, scan_index):
                continue
            findings.append(
                {
                    "line_number": line_number,
                    "line": line,
                    "offending_token": after_scan[0],
                    "atom_count": atom_count,
                    "atom_indices": atom_indices,
                    "finding": "modredundant_scan_initial_value_missing",
                    "severity": "BLOCK",
                    "suggested_fix": (
                        "Verify ModRedundant scan atom indices and field order; Gaussian l101 "
                        "reports this pattern as a floating-point parse error when the scan "
                        "record is interpreted in the wrong slot."
                    ),
                }
            )
    return findings


def uses_checkpoint_geometry(lower_text: str) -> bool:
    compact = re.sub(r"\s+", "", lower_text)
    return "geom=check" in compact or "geom=allcheck" in compact


def scan_line_has_explicit_initial_value(tokens: list[str], scan_index: int) -> bool:
    atom_index_counts = {"B": 2, "A": 3, "D": 4, "L": 4, "O": 4}
    coordinate = tokens[0].upper()
    expected_atoms = atom_index_counts.get(coordinate)
    if expected_atoms is None:
        return False
    return scan_index == expected_atoms + 2 and token_is_float(tokens[scan_index - 1])


def infer_gaussian_job_type(lower_text: str) -> str | None:
    if "stable=opt" in lower_text or " stable" in lower_text:
        return "stability"
    if "frequencies --" in lower_text:
        return "frequency"
    if "optimization completed" in lower_text:
        return "optimization"
    return None


def parse_wavefunction_stability(lower_text: str) -> JsonDict:
    stable_phrase = "wavefunction is stable under the perturbations considered" in lower_text
    unstable_phrase = (
        "wavefunction has an internal instability" in lower_text
        or "wavefunction has an external instability" in lower_text
        or "wavefunction is unstable" in lower_text
    )
    instability_type = None
    if "internal instability" in lower_text:
        instability_type = "internal"
    elif "external instability" in lower_text:
        instability_type = "external"
    return {
        "checked": stable_phrase or unstable_phrase,
        "stable": True if stable_phrase else False if unstable_phrase else None,
        "instability_type": instability_type,
    }


def gaussian_cartesian_atom_count(text: str) -> int:
    lines = text.splitlines()
    charge_line_index = next(
        (index for index, line in enumerate(lines) if re.fullmatch(r"\s*-?\d+\s+\d+\s*", line)),
        -1,
    )
    if charge_line_index < 0:
        return 0
    count = 0
    for line in lines[charge_line_index + 1 :]:
        stripped = line.strip()
        if not stripped:
            break
        parts = stripped.split()
        if len(parts) >= 4 and re.match(r"^[A-Za-z]{1,3}$", parts[0]):
            count += 1
    return count


def token_is_int(value: str) -> bool:
    return bool(re.fullmatch(r"[+-]?\d+", value.strip()))


def token_is_float(value: str) -> bool:
    return bool(re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[Ee][+-]?\d+)?", value.strip()))


def gaussian_failure_context(text: str) -> JsonDict:
    context: JsonDict = {
        "failure_stage": None,
        "failure_link": None,
        "error_link": None,
        "offending_token": None,
        "suggested_fix": None,
    }
    lower = text.lower()
    link_match = re.search(r"error termination via lnk1e in\s+([A-Za-z0-9_.-]+)", text, re.I)
    if link_match:
        context["failure_link"] = link_match.group(1).lower()
        context["error_link"] = context["failure_link"]
    if "wanted a floating point number as input" in lower and "found an integer as input" in lower:
        context["failure_stage"] = "input_parsing"
        if not context["failure_link"]:
            context["failure_link"] = "l101.exe"
            context["error_link"] = "l101.exe"
        for line in text.splitlines():
            tokens = line.split()
            if "S" in [token.upper() for token in tokens]:
                scan_index = next(
                    (index for index, token in enumerate(tokens) if token.upper() == "S"),
                    -1,
                )
                if scan_index >= 0 and scan_index + 1 < len(tokens):
                    context["offending_token"] = tokens[scan_index + 1]
                    break
        context["suggested_fix"] = (
            "Inspect the ModRedundant scan line around S nsteps stepsize; verify atom "
            "indices, scan field order, and any required starting value for the selected "
            "Gaussian scan mode."
        )
    return context


def parse_spin_diagnostics(text: str) -> JsonDict:
    matches = re.findall(
        r"S\*\*2\s+before\s+annihilation\s+([+-]?\d+(?:\.\d+)?),\s+after\s+([+-]?\d+(?:\.\d+)?)",
        text,
        flags=re.I,
    )
    if not matches:
        return {"available": False}
    before, after = (float(item) for item in matches[-1])
    return {
        "available": True,
        "s2_before": before,
        "s2_after": after,
        "spin_contamination": before - after,
    }


def diagnose_failure(arguments: JsonDict) -> JsonDict:
    text = _load_text_from_args(arguments)
    classified = classify_error_text(text)
    return boundary_payload(
        {**classified, "diagnosis": recovery_options(classified["failure_class"])},
        status="ok",
        gaussian_normal_termination="normal termination of gaussian" in text.lower(),
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def recovery_plan(arguments: JsonDict) -> JsonDict:
    failure_class = _optional_string(arguments.get("failure_class"))
    if not failure_class or failure_class == "auto":
        failure_class = classify_error_text(_load_text_from_args(arguments))["failure_class"]
    options = recovery_options(failure_class)
    return boundary_payload(
        {"failure_class": failure_class, "options": options},
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def recovery_options(failure_class: str) -> list[JsonDict]:
    options: dict[str, list[JsonDict]] = {
        "scf_convergence": [
            {"rank": 1, "action": "add_scf_xqc", "route_patch": "scf=(xqc,maxcycle=512)"},
            {"rank": 2, "action": "read_guess_if_checkpoint_valid", "route_patch": "guess=read"},
        ],
        "opt_convergence": [
            {
                "rank": 1,
                "action": "continue_opt_from_checkpoint",
                "route_patch": "geom=check guess=read opt=restart",
            },
            {"rank": 2, "action": "increase_opt_cycles", "route_patch": "opt=(maxcycles=200)"},
        ],
        "link9999": [
            {
                "rank": 1,
                "action": "inspect_final_geometry_and_restart",
                "route_patch": "geom=check guess=read",
            },
        ],
        "basis_error": [{"rank": 1, "action": "audit_basis_ecp_block", "route_patch": "genecp"}],
        "memory_error": [
            {"rank": 1, "action": "reduce_parallelism_or_increase_mem", "route_patch": "%mem"}
        ],
        "none": [{"rank": 1, "action": "no_failure_detected", "route_patch": ""}],
    }
    return options.get(
        failure_class, [{"rank": 1, "action": "manual_log_review", "route_patch": ""}]
    )


def render_recovery_input(arguments: JsonDict) -> JsonDict:
    plan = recovery_plan(arguments)
    route_patch = plan["options"][0].get("route_patch", "") if plan["options"] else ""
    next_args = dict(arguments)
    next_args["extra_route"] = " ".join(
        part for part in [str(arguments.get("extra_route") or ""), route_patch] if part
    )
    if "output_path" not in next_args:
        raise ValueError("output_path is required for gaussian_render_recovery_input")
    rendered = write_gaussian_input("input", next_args)
    rendered["recovery_plan"] = plan
    return rendered


def split_link1_sections(arguments: JsonDict) -> JsonDict:
    text = _load_text_from_args(arguments)
    sections = [
        section.strip() for section in re.split(r"^\s*--Link1--\s*$", text, flags=re.MULTILINE)
    ]
    sections = [section for section in sections if section]
    return boundary_payload(
        {"section_count": len(sections), "sections": sections},
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def _load_text_from_args(arguments: JsonDict) -> str:
    if arguments.get("text"):
        return str(arguments["text"])
    if arguments.get("log_text"):
        return str(arguments["log_text"])
    if arguments.get("path"):
        return Path(str(arguments["path"])).resolve().read_text(encoding="utf-8", errors="replace")
    return ""


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
