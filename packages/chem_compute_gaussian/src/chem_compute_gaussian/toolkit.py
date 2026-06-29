from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

JsonDict = dict[str, Any]

DEFAULT_MAIN_PYTHON = r"D:\ProgramData\PyCharm\python\python3.12\python.exe"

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
    "minimum": {"require_normal": True, "require_energy": True, "imaginary": 0},
    "transition_state": {"require_normal": True, "require_energy": True, "imaginary": 1},
    "qst": {"require_normal": True, "require_energy": True, "imaginary": 1},
    "irc": {"require_normal": True, "require_energy": True},
    "scan": {"require_normal": True, "require_energy": True},
    "open_shell": {"require_normal": True, "require_energy": True},
    "tddft": {"require_normal": True},
    "nmr": {"require_normal": True},
    "counterpoise": {"require_normal": True, "require_energy": True},
    "oniom": {"require_normal": True, "require_energy": True},
    "thermochemistry": {"require_normal": True, "require_freq": True},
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
) -> JsonDict:
    base: JsonDict = {
        "status": status,
        "scheduler_completed": scheduler_completed,
        "gaussian_normal_termination": gaussian_normal_termination,
        "scientific_gate_status": scientific_gate_status,
        "publication_ready": publication_ready,
        "can_promote_to_success": False,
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
    return RenderedInput(text="\n".join(lines).rstrip() + "\n", route=route, title=title)


def write_gaussian_input(kind: str, arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = render_gaussian_input(kind, arguments)
    output_path.write_text(rendered.text, encoding="utf-8")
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
    if "guess=read" in lower and "geom=check" not in lower:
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
    if not route_lines:
        blockers.append("route_missing")
    if not re.search(r"^\s*-?\d+\s+\d+\s*$", text, flags=re.MULTILINE):
        blockers.append("charge_multiplicity_missing")
    if "counterpoise" in lower and "fragment" not in lower:
        warnings.append("counterpoise_fragment_labels_not_detected")
    if "oniom" in lower and not re.search(r"\b[HLM]\b", text):
        warnings.append("oniom_layer_markers_not_detected")
    return boundary_payload(
        {
            "route_lines": route_lines,
            "warnings": warnings,
            "blockers": blockers,
            "input_refs": [str(arguments["path"])] if arguments.get("path") else [],
        },
        status="PASS" if not blockers else "BLOCK",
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


def parse_gaussian_text(text: str, *, source: str | None = None) -> JsonDict:
    lower = text.lower()
    scf_matches = re.findall(r"SCF Done:\s+E\([^)]+\)\s+=\s+([+-]?\d+(?:\.\d+)?)", text)
    freq_values: list[float] = []
    for line in text.splitlines():
        if "Frequencies --" in line:
            freq_values.extend(float(item) for item in re.findall(r"[+-]?\d+(?:\.\d+)?", line))
    errors = classify_error_text(text)
    parsed: JsonDict = {
        "source": source,
        "normal_termination": "normal termination of gaussian" in lower,
        "error_termination": "error termination" in lower or bool(errors["markers"]),
        "last_scf_energy_hartree": float(scf_matches[-1]) if scf_matches else None,
        "scf_energy_count": len(scf_matches),
        "frequency_count": len(freq_values),
        "frequencies_cm1": freq_values[-12:],
        "imaginary_frequency_count": sum(1 for value in freq_values if value < 0),
        "optimization_completed": "optimization completed" in lower,
        "stationary_point_found": "stationary point found" in lower,
        "error_markers": errors["markers"],
        "failure_class": errors["failure_class"],
    }
    return parsed


def parse_gaussian_file(arguments: JsonDict, *, kind: str = "generic") -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    text = path.read_bytes()[: int(arguments.get("max_bytes") or 4_000_000)].decode(
        "utf-8", errors="replace"
    )
    parsed = parse_gaussian_text(text, source=str(path))
    cclib_data = (
        parse_with_cclib_bridge(path, arguments) if arguments.get("use_cclib", True) else {}
    )
    if cclib_data:
        parsed["cclib_status"] = {
            "status": cclib_data.get("status"),
            "version": cclib_data.get("version"),
            "blockers": cclib_data.get("blockers", []),
            "python": cclib_data.get("python"),
        }
    if cclib_data.get("status") == "ok":
        parsed["cclib"] = cclib_data.get("data", {})
    return boundary_payload(
        {"kind": kind, "path": str(path), "parsed": parsed, "input_refs": [str(path)]},
        status="ok",
        gaussian_normal_termination=bool(parsed["normal_termination"]),
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def parse_with_cclib_bridge(path: Path, arguments: JsonDict | None = None) -> JsonDict:
    python = _optional_string((arguments or {}).get("python")) or DEFAULT_MAIN_PYTHON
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
    data = cclib.io.ccread(sys.argv[1])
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
        print(json.dumps({"status": "ok", "version": getattr(cclib, "__version__", "unknown"), "data": attrs}))
except Exception as exc:
    print(json.dumps({"status": "BLOCK", "blockers": ["cclib_exception"], "error": type(exc).__name__ + ": " + str(exc)}))
"""
    try:
        completed = subprocess.run(
            [python, "-c", code, str(path)],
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
    if expectation.get("require_normal") and not parsed.get("normal_termination"):
        blockers.append("gaussian_normal_termination_missing")
    if expectation.get("require_energy") and parsed.get("last_scf_energy_hartree") is None:
        blockers.append("scf_energy_missing")
    if expectation.get("require_freq") and not parsed.get("frequency_count"):
        blockers.append("frequencies_missing")
    if "imaginary" in expectation and parsed.get("frequency_count"):
        expected_imag = int(expectation["imaginary"])
        actual_imag = int(parsed.get("imaginary_frequency_count") or 0)
        if actual_imag != expected_imag:
            blockers.append(f"imaginary_frequency_count_{actual_imag}_expected_{expected_imag}")
    elif "imaginary" in expectation:
        blockers.append("frequency_data_missing")
    if parsed.get("failure_class") not in {None, "none"}:
        warnings.append(f"failure_marker:{parsed['failure_class']}")
    status = "PASS" if not blockers else "BLOCK"
    return boundary_payload(
        {
            "gate_kind": gate_kind,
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
        "link9999": ["link 9999"],
        "scf_convergence": ["convergence failure", "scf has not converged"],
        "opt_convergence": ["optimization stopped", "maximum number of optimization cycles"],
        "basis_error": ["basis set data is not found", "wanted an integer as input"],
        "memory_error": ["galloc", "malloc failed", "out-of-memory"],
        "syntax_error": ["qpeerr", "end of file in zsymb"],
    }
    markers = [
        name for name, needles in marker_map.items() if any(needle in lower for needle in needles)
    ]
    if "error termination" in lower and "l9999" in lower and "link9999" not in markers:
        markers.append("link9999")
    if "error termination" in lower and not markers:
        markers.append("error_termination")
    return {"failure_class": markers[0] if markers else "none", "markers": markers}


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
