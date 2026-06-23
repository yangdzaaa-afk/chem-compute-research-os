from __future__ import annotations

import json
import re
from pathlib import Path

from chem_mcp_shared import (
    DEFAULT_AUDIT_ROOT,
    JsonDict,
    ToolSpec,
    object_schema,
    optional_string,
    quote_linux,
    read_audit_text,
    run_remote_process,
)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_profile",
            description="Return audited VASP, parser, and helper-tool availability.",
            input_schema=object_schema({}),
            handler=vasp_profile,
        ),
        ToolSpec(
            name="vasp_validate_input_set",
            description="Validate a VASP input directory for required files and basic risks.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=vasp_validate_input_set,
        ),
        ToolSpec(
            name="vasp_parse_oszicar",
            description="Parse VASP OSZICAR ionic energy summary.",
            input_schema=object_schema({"path": {"type": "string"}}, required=["path"]),
            handler=vasp_parse_oszicar,
        ),
        ToolSpec(
            name="vasp_parse_outcar_summary",
            description="Parse a bounded VASP OUTCAR completion and error summary.",
            input_schema=object_schema(
                {"path": {"type": "string"}, "max_bytes": {"type": "integer"}}, required=["path"]
            ),
            handler=vasp_parse_outcar_summary,
        ),
        ToolSpec(
            name="vasp_parse_vasprun",
            description="Parse a bounded vasprun.xml summary using lightweight XML inspection.",
            input_schema=object_schema(
                {"path": {"type": "string"}, "max_bytes": {"type": "integer"}}, required=["path"]
            ),
            handler=vasp_parse_vasprun,
        ),
        ToolSpec(
            name="vasp_diagnose_convergence",
            description="Classify VASP convergence or runtime failure from output files.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "oszicar": {"type": "string"},
                    "outcar": {"type": "string"},
                }
            ),
            handler=vasp_diagnose_convergence,
        ),
        ToolSpec(
            name="vasp_remote_version_smoke",
            description="Run a short remote VASP module/executable availability smoke without submitting a job.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=vasp_remote_version_smoke,
        ),
    ]


def vasp_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    packages = load_main_python_packages()
    return {
        "status": "ok",
        "audit_root": str(DEFAULT_AUDIT_ROOT),
        "remote": {
            "target": "yzw-cluster",
            "module_hints": [
                module
                for module in ["VASP/6.2.1", "VASP/5.4.4-jcpack", "VASPKIT/1.4.0"]
                if module in audit_text
            ],
            "executables_seen": [
                exe for exe in ["vasp_std", "vasp_gam", "vasp_ncl", "vaspkit"] if exe in audit_text
            ],
        },
        "python_packages": {
            "pymatgen": packages.get("pymatgen"),
            "cclib": packages.get("cclib"),
            "custodian": packages.get("custodian"),
        },
        "reuse_mode": "wrap audited tools and use lightweight fixture parsers; no new dependency installed",
    }


def vasp_validate_input_set(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    required = ["INCAR", "POSCAR", "KPOINTS", "POTCAR"]
    files = {name: workdir / name for name in required}
    missing = [name for name, path in files.items() if not path.exists()]
    problems: list[str] = []
    warnings: list[str] = []
    if missing:
        problems.append("missing_required_files")
    if files["POTCAR"].exists():
        potcar_size = files["POTCAR"].stat().st_size
        if potcar_size <= 0:
            problems.append("empty_potcar")
        warnings.append("POTCAR is licensed material; verify provenance and do not commit it")
    if files["INCAR"].exists():
        incar = files["INCAR"].read_text(encoding="utf-8", errors="replace")
        if "ENCUT" not in incar.upper():
            warnings.append("INCAR missing explicit ENCUT")
        if "EDIFF" not in incar.upper():
            warnings.append("INCAR missing explicit EDIFF")
    if files["KPOINTS"].exists():
        kpoints = files["KPOINTS"].read_text(encoding="utf-8", errors="replace").strip()
        if not kpoints:
            problems.append("empty_kpoints")
    if files["POSCAR"].exists():
        lines = files["POSCAR"].read_text(encoding="utf-8", errors="replace").splitlines()
        if len(lines) < 8:
            problems.append("poscar_too_short")
    return {
        "status": "ok" if not problems else "invalid",
        "workdir": str(workdir),
        "files": {
            name: {"path": str(path), "exists": path.exists()} for name, path in files.items()
        },
        "problems": problems,
        "warnings": warnings,
    }


def vasp_parse_oszicar(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    steps = []
    electronic_steps = 0
    for line in lines:
        if re.match(r"^\s*\d+\s+F=", line):
            step_match = re.match(r"^\s*(\d+)", line)
            free_match = re.search(r"\bF=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)", line)
            e0_match = re.search(r"\bE0=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)", line)
            de_match = re.search(r"d E\s*=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)", line)
            steps.append(
                {
                    "step": int(step_match.group(1)) if step_match else len(steps) + 1,
                    "free_energy": float(free_match.group(1)) if free_match else None,
                    "e0": float(e0_match.group(1)) if e0_match else None,
                    "delta_e": float(de_match.group(1)) if de_match else None,
                    "raw": line.strip(),
                }
            )
        elif re.match(r"^\s*(DAV|RMM|CG)\s*:", line):
            electronic_steps += 1
    return {
        "status": "ok",
        "path": str(path),
        "ionic_steps": steps,
        "ionic_step_count": len(steps),
        "electronic_step_count": electronic_steps,
        "last_free_energy": steps[-1]["free_energy"] if steps else None,
    }


def vasp_parse_outcar_summary(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    text = read_bounded(path, int(arguments.get("max_bytes") or 2_000_000))
    lower = text.lower()
    errors = []
    for marker in ["zbrent", "eddrmm", "sub-space-matrix", "error", "very serious problems"]:
        if marker in lower:
            errors.append(marker)
    return {
        "status": "ok",
        "path": str(path),
        "completed": "general timing and accounting informations" in lower
        or "voluntary context switches" in lower,
        "reached_required_accuracy": "reached required accuracy" in lower,
        "nelm_reached": "nelm" in lower and "reached" in lower,
        "error_markers": errors,
        "version_line": first_matching_line(text, "vasp."),
    }


def vasp_parse_vasprun(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    text = read_bounded(path, int(arguments.get("max_bytes") or 2_000_000))
    root_match = re.search(r"<modeling[^>]*>", text)
    generator_match = re.search(
        r"<generator>.*?<i[^>]*name=\"version\"[^>]*>(.*?)</i>.*?</generator>", text, re.S
    )
    calculation_count = len(re.findall(r"<calculation>", text))
    return {
        "status": "ok",
        "path": str(path),
        "xml_root_seen": bool(root_match),
        "generator_version": generator_match.group(1).strip() if generator_match else None,
        "calculation_count": calculation_count,
        "truncated": path.stat().st_size > int(arguments.get("max_bytes") or 2_000_000),
    }


def vasp_diagnose_convergence(arguments: JsonDict) -> JsonDict:
    workdir = optional_string(arguments.get("workdir"))
    oszicar_path = Path(
        str(arguments.get("oszicar") or (Path(workdir) / "OSZICAR" if workdir else ""))
    )
    outcar_path = Path(
        str(arguments.get("outcar") or (Path(workdir) / "OUTCAR" if workdir else ""))
    )
    oszicar = vasp_parse_oszicar({"path": str(oszicar_path)}) if oszicar_path.exists() else None
    outcar = (
        vasp_parse_outcar_summary({"path": str(outcar_path), "max_bytes": 2_000_000})
        if outcar_path.exists()
        else None
    )
    failure_class = "unknown"
    action = "inspect OUTCAR/OSZICAR and rerun parser with full files"
    if outcar and outcar["reached_required_accuracy"]:
        failure_class = "converged"
        action = "collect final artifacts and run qualification gates"
    elif outcar and outcar["error_markers"]:
        failure_class = "runtime_error_marker"
        action = "open repair branch and inspect OUTCAR error markers"
    elif oszicar and oszicar["ionic_step_count"] > 0:
        failure_class = "partial_progress"
        action = "check NELM/EDIFF/geometry settings before restart"
    elif not oszicar and not outcar:
        failure_class = "missing_outputs"
        action = "verify run directory and scheduler stdout/stderr"
    return {
        "status": "ok",
        "failure_class": failure_class,
        "suggested_next_action": action,
        "oszicar_summary": oszicar,
        "outcar_summary": outcar,
    }


def vasp_remote_version_smoke(arguments: JsonDict) -> JsonDict:
    target = optional_string(arguments.get("target")) or "yzw-cluster"
    module = optional_string(arguments.get("module")) or "VASP/6.2.1"
    executable = optional_string(arguments.get("executable")) or "vasp_std"
    command = "\n".join(
        [
            "set -e",
            f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
            f"command -v {quote_linux(executable)}",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )


def load_main_python_packages() -> dict[str, str]:
    path = DEFAULT_AUDIT_ROOT / "python-packages-main-python.json"
    if not path.exists():
        return {}
    packages = json.loads(path.read_text(encoding="utf-8"))
    return {str(row.get("name", "")).lower(): str(row.get("version", "")) for row in packages}


def read_bounded(path: Path, max_bytes: int) -> str:
    with path.open("rb") as handle:
        data = handle.read(max_bytes)
    return data.decode("utf-8", errors="replace")


def first_matching_line(text: str, needle: str) -> str | None:
    needle_lower = needle.lower()
    for line in text.splitlines():
        if needle_lower in line.lower():
            return line.strip()
    return None
