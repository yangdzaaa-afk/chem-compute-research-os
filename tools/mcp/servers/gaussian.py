from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import (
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
            name="gaussian_profile",
            description="Return audited Gaussian module and executable availability.",
            input_schema=object_schema({}),
            handler=gaussian_profile,
        ),
        ToolSpec(
            name="gaussian_route_check",
            description="Check a Gaussian route line for basic method/basis/job-type risks.",
            input_schema=object_schema({"route": {"type": "string"}}, required=["route"]),
            handler=gaussian_route_check,
        ),
        ToolSpec(
            name="gaussian_render_gjf",
            description="Render a Gaussian .gjf/.com input file from explicit fields.",
            input_schema=object_schema(
                {
                    "output_path": {"type": "string"},
                    "route": {"type": "string"},
                    "title": {"type": "string"},
                    "charge": {"type": "integer"},
                    "multiplicity": {"type": "integer"},
                    "coordinates": {"type": "string"},
                    "checkpoint": {"type": "string"},
                    "memory": {"type": "string"},
                    "nprocshared": {"type": "integer", "minimum": 1, "maximum": 256},
                },
                required=["output_path", "route", "coordinates"],
            ),
            handler=gaussian_render_gjf,
        ),
        ToolSpec(
            name="gaussian_parse_log_summary",
            description="Parse bounded Gaussian log status, SCF energy, frequencies, and error markers.",
            input_schema=object_schema(
                {"path": {"type": "string"}, "max_bytes": {"type": "integer"}}, required=["path"]
            ),
            handler=gaussian_parse_log_summary,
        ),
        ToolSpec(
            name="gaussian_remote_version_smoke",
            description="Run a short remote Gaussian module/executable availability smoke without submitting a job.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=gaussian_remote_version_smoke,
        ),
    ]


def gaussian_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    return {
        "status": "ok",
        "remote": {
            "target": "yzw-cluster",
            "module_hints": [item for item in ["Gaussian/16.A03"] if item in audit_text],
            "executables_seen": [
                item for item in ["g16", "g09"] if re.search(rf"\b{item}\b", audit_text)
            ],
        },
        "reuse_mode": "remote module probe plus local input/log helpers; no new dependency installed",
    }


def gaussian_route_check(arguments: JsonDict) -> JsonDict:
    route = str(arguments["route"]).strip()
    normalized = route if route.startswith("#") else f"# {route}"
    lower = normalized.lower()
    warnings: list[str] = []
    problems: list[str] = []
    if "/" not in normalized:
        warnings.append("route lacks explicit basis separator '/'")
    if not any(
        token in lower for token in [" opt", "#opt", " freq", "#freq", " sp", "#sp", "irc", "td"]
    ):
        warnings.append("route lacks an obvious job type such as opt/freq/sp/td")
    if "guess=read" in lower and "geom=check" not in lower:
        warnings.append("guess=read without geom=check often needs checkpoint continuity")
    if len(normalized) < 4:
        problems.append("route_too_short")
    return {
        "status": "ok" if not problems else "invalid",
        "route": normalized,
        "problems": problems,
        "warnings": warnings,
    }


def gaussian_render_gjf(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    route = str(arguments["route"]).strip()
    if not route.startswith("#"):
        route = f"# {route}"
    lines: list[str] = []
    if checkpoint := optional_string(arguments.get("checkpoint")):
        lines.append(f"%chk={checkpoint}")
    if memory := optional_string(arguments.get("memory")):
        lines.append(f"%mem={memory}")
    if nproc := arguments.get("nprocshared"):
        lines.append(f"%nprocshared={int(nproc)}")
    title = optional_string(arguments.get("title")) or "Chem Compute Gaussian input"
    charge = int(arguments.get("charge") or 0)
    multiplicity = int(arguments.get("multiplicity") or 1)
    lines.extend([route, "", title, "", f"{charge} {multiplicity}"])
    lines.extend(str(arguments["coordinates"]).strip().splitlines())
    lines.append("")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "status": "ok",
        "path": str(output_path),
        "bytes": output_path.stat().st_size,
        "route_check": gaussian_route_check({"route": route}),
    }


def gaussian_parse_log_summary(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    text = read_bounded(path, int(arguments.get("max_bytes") or 2_000_000))
    scf_matches = re.findall(r"SCF Done:\s+E\([^)]+\)\s+=\s+([+-]?\d+\.\d+)", text)
    freq_values: list[float] = []
    for line in text.splitlines():
        if "Frequencies --" in line:
            freq_values.extend(float(item) for item in re.findall(r"[+-]?\d+\.\d+", line))
    lower = text.lower()
    return {
        "status": "ok",
        "path": str(path),
        "normal_termination": "normal termination of gaussian" in lower,
        "error_termination": "error termination" in lower,
        "last_scf_energy_hartree": float(scf_matches[-1]) if scf_matches else None,
        "frequency_count": len(freq_values),
        "imaginary_frequency_count": sum(1 for value in freq_values if value < 0),
        "error_markers": [
            marker for marker in ["l9999", "link 9999", "convergence failure"] if marker in lower
        ],
    }


def gaussian_remote_version_smoke(arguments: JsonDict) -> JsonDict:
    target = optional_string(arguments.get("target")) or "yzw-cluster"
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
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


def read_bounded(path: Path, max_bytes: int) -> str:
    with path.open("rb") as handle:
        return handle.read(max_bytes).decode("utf-8", errors="replace")
