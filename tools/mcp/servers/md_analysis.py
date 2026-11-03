from __future__ import annotations

import csv
import json
import math
import re
import tempfile
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import (
    B_DRIVE_MAIN_PYTHON,
    JsonDict,
    ToolSpec,
    object_schema,
    optional_string,
    run_process,
)

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="md_analysis_profile",
            description="Return available MD analysis libraries and fallback lightweight analyzers.",
            input_schema=object_schema({}),
            handler=md_analysis_profile,
        ),
        ToolSpec(
            name="md_analysis_python_probe",
            description="Probe numpy/pandas and optional MDAnalysis/MDTraj imports.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=md_analysis_python_probe,
        ),
        ToolSpec(
            name="md_analysis_energy_table",
            description="Summarize a small CSV/whitespace energy table column.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "column": {"type": "string"},
                    "delimiter": {"type": "string"},
                    "topology_ref": {"type": "string"},
                    "force_field_ref": {"type": "string"},
                    "method_profile_ref": {"type": "string"},
                    "sampling_ref": {"type": "string"},
                },
                required=["path", "column"],
            ),
            handler=md_analysis_energy_table,
        ),
        ToolSpec(
            name="md_analysis_rdf_from_distances",
            description="Count pair distances into a raw histogram; no RDF density/shell normalization.",
            input_schema=object_schema(
                {
                    "distances": {"type": "array", "items": {"type": "number"}},
                    "bin_width": {"type": "number"},
                    "r_max": {"type": "number"},
                    "topology_ref": {"type": "string"},
                    "force_field_ref": {"type": "string"},
                    "method_profile_ref": {"type": "string"},
                    "sampling_ref": {"type": "string"},
                },
                required=["distances", "bin_width", "r_max"],
            ),
            handler=md_analysis_rdf_from_distances,
        ),
        ToolSpec(
            name="md_analysis_diffusion_from_msd",
            description="Fit an explicit lag window with declared units/dimensions; descriptive MSD diagnostics and candidate D only, no diffusion or sampling qualification.",
            input_schema=object_schema(
                {
                    "time": {"type": "array", "items": {"type": "number"}},
                    "msd": {"type": "array", "items": {"type": "number"}},
                    "dimensions": {"type": "integer", "minimum": 1, "maximum": 3},
                    "time_unit": {"type": "string", "enum": ["fs", "ps", "ns", "s"]},
                    "msd_unit": {"type": "string", "enum": ["nm^2", "angstrom^2", "m^2"]},
                    "fit_start": {"type": "number", "minimum": 0},
                    "fit_end": {"type": "number", "exclusiveMinimum": 0},
                    "topology_ref": {"type": "string"},
                    "force_field_ref": {"type": "string"},
                    "method_profile_ref": {"type": "string"},
                    "sampling_ref": {"type": "string"},
                },
                required=[
                    "time",
                    "msd",
                    "dimensions",
                    "time_unit",
                    "msd_unit",
                    "fit_start",
                    "fit_end",
                ],
            ),
            handler=md_analysis_diffusion_from_msd,
        ),
    ]


def md_analysis_profile(_arguments: JsonDict) -> JsonDict:
    return md_boundary_payload(
        {
            "status": "ok",
            "python": MAIN_PYTHON,
            "libraries": {
                "numpy": "main-python",
                "pandas": "main-python",
                "MDAnalysis": "optional probe",
                "MDTraj": "optional probe",
            },
            "fallback_tools": [
                "energy table summary",
                "distance histogram",
                "MSD slope diffusion estimate",
            ],
        }
    )


def md_analysis_python_probe(arguments: JsonDict) -> JsonDict:
    code = """
import importlib, json
mods = {}
for name in ["numpy", "pandas", "MDAnalysis", "mdtraj"]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(mods, ensure_ascii=False))
"""
    result = run_process(
        command=[MAIN_PYTHON, "-c", code],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="md-analysis-python-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="MD analysis import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return md_boundary_payload(result, evidence_ceiling="developer_tool_md_import_probe_only")


def md_analysis_energy_table(arguments: JsonDict) -> JsonDict:
    readiness = md_analysis_readiness_gate(arguments)
    if readiness["status"] != "PASS":
        return md_analysis_blocked_payload(readiness)
    path = Path(str(arguments["path"])).resolve()
    column = str(arguments["column"])
    delimiter = arguments.get("delimiter")
    rows = read_rows(path, str(delimiter) if delimiter else None, required_column=column)
    values = []
    for row in rows:
        if not row[column].strip():
            raise ValueError("energy_table_value_missing")
        values.append(float(row[column]))
    if any(not math.isfinite(value) for value in values):
        raise ValueError("energy table values must be finite")
    return md_boundary_payload(
        {
            "status": "ok",
            "path": str(path),
            "column": column,
            "row_count": len(rows),
            "value_count": len(values),
            "min": min(values) if values else None,
            "max": max(values) if values else None,
            "mean": sum(values) / len(values) if values else None,
            "last": values[-1] if values else None,
            "readiness": readiness,
            "units_validated": False,
            "warnings": ["Descriptive statistics only; units and sampling are unverified."],
        }
    )


def md_analysis_rdf_from_distances(arguments: JsonDict) -> JsonDict:
    readiness = md_analysis_readiness_gate(arguments)
    if readiness["status"] != "PASS":
        return md_analysis_blocked_payload(readiness)
    if len(arguments["distances"]) > 100_000:
        raise ValueError("distance count exceeds local analysis limit of 100000")
    distances = [float(value) for value in arguments["distances"]]
    bin_width = float(arguments["bin_width"])
    r_max = float(arguments["r_max"])
    if not all(math.isfinite(value) and value > 0 for value in (bin_width, r_max)):
        raise ValueError("bin_width and r_max must be finite and positive")
    if any(not math.isfinite(value) or value < 0 for value in distances):
        raise ValueError("distances must be finite and nonnegative")
    ratio = r_max / bin_width
    if not math.isfinite(ratio) or ratio > 100_000:
        raise ValueError("histogram exceeds local bin limit of 100000")
    bin_count = max(1, math.ceil(ratio))
    counts = [0 for _ in range(bin_count)]
    for distance in distances:
        if 0 <= distance < r_max:
            counts[min(int(distance / bin_width), bin_count - 1)] += 1
    bins = [
        {"r_min": i * bin_width, "r_max": min((i + 1) * bin_width, r_max), "count": counts[i]}
        for i in range(bin_count)
    ]
    return md_boundary_payload(
        {
            "status": "ok",
            "distance_count": len(distances),
            "analysis_kind": "pair_distance_histogram",
            "normalized": False,
            "units_validated": False,
            "warnings": [
                "Raw counts only; no density/shell normalization, particle selection or PBC validation."
            ],
            "bins": bins,
            "readiness": readiness,
        }
    )


def md_analysis_diffusion_from_msd(arguments: JsonDict) -> JsonDict:
    readiness = md_analysis_readiness_gate(arguments)
    if readiness["status"] != "PASS":
        return md_analysis_blocked_payload(readiness)
    from chem_compute_md.msd_fit import MsdFitParameters, fit_msd

    fields = MsdFitParameters.model_fields
    parameters = MsdFitParameters.model_validate(
        {k: arguments[k] for k in fields if k in arguments}
    )
    if max(len(arguments["time"]), len(arguments["msd"])) > 100_000:
        raise ValueError("MSD point count exceeds local analysis limit of 100000")
    diagnostic = fit_msd(arguments["time"], arguments["msd"], parameters)
    if diagnostic["status"] != "estimated":
        raise ValueError(diagnostic["reason"])
    return md_boundary_payload(
        {
            "status": "ok",
            "analysis_kind": "msd_fit_diagnostics",
            "estimate_only": True,
            "units_validated": False,
            "declared_unit_conversion_validated": True,
            "readiness": readiness,
            "msd_fit_diagnostics": diagnostic,
            "warnings": [
                "Declared units converted; source unit correctness, diffusion regime, PBC, "
                "correlation, uncertainty and finite-size corrections are unverified."
            ],
        }
    )


def md_analysis_readiness_gate(arguments: JsonDict) -> JsonDict:
    required_ref_fields = [
        "topology_ref",
        "force_field_ref",
        "method_profile_ref",
        "sampling_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    mode = active_execution_mode() or configured_execution_mode()
    blockers = (
        ["md_analysis_readiness_refs_missing"]
        if missing and mode is ExecutionMode.CONTROLLED
        else []
    )
    return md_boundary_payload(
        {
            "status": "PASS" if not blockers else "BLOCK",
            "execution_mode": mode.value,
            **refs,
            "missing_refs": missing,
            "references_validated": False,
            "blockers": blockers,
            "qualification_boundary": (
                "Local arithmetic only; controlled mode checks reference presence, not validity. "
                "Units, trajectory/PBC handling, sampling and scientific qualification are unverified."
            ),
        }
    )


def md_analysis_blocked_payload(readiness: JsonDict) -> JsonDict:
    return md_boundary_payload(
        {
            "status": "BLOCK",
            "readiness": readiness,
            "missing_refs": readiness.get("missing_refs", []),
            "blockers": readiness.get("blockers", []),
        }
    )


def md_boundary_payload(
    payload: JsonDict, *, evidence_ceiling: str = "developer_tool_md_analysis_only"
) -> JsonDict:
    result = dict(payload)
    result.setdefault("evidence_ceiling", evidence_ceiling)
    result.setdefault("qualification_boundary", "MD MCP developer-tool evidence only")
    result["can_promote_to_success"] = False
    result["can_promote_to_claim_evidence"] = False
    result["publication_ready"] = False
    result.setdefault("blockers", [])
    return result


def read_rows(
    path: Path, delimiter: str | None, *, required_column: str | None = None
) -> list[dict[str, str]]:
    raw_text = path.read_text(encoding="utf-8", errors="replace")
    text = raw_text.splitlines()
    if required_column is not None:
        # Energy summaries must account for every nonempty data record. Keep
        # the helper's original permissive mode for any other callers.
        record_start = True

        def data_lines():
            nonlocal record_start
            for line in raw_text.splitlines(keepends=True):
                if record_start and (not line.strip() or line.lstrip().startswith("#")):
                    continue
                record_start = False
                yield line

        records = (
            csv.reader(data_lines(), delimiter=delimiter, strict=True)
            if delimiter
            else (re.split(r"\s+", line.strip()) for line in data_lines())
        )
        header = None
        rows = []
        try:
            for values in records:
                # csv.reader has finished a logical record. Until it yields
                # again, continuation lines belong to the same quoted field.
                record_start = True
                if not values:
                    continue
                if header is None:
                    header = values
                    if header.count(required_column) != 1:
                        raise ValueError("energy_table_column_missing")
                    continue
                if len(values) != len(header):
                    raise ValueError("energy_table_row_incomplete")
                rows.append(dict(zip(header, values, strict=True)))
        except csv.Error as exc:
            raise ValueError("energy_table_row_incomplete") from exc
        if header is None:
            raise ValueError("energy_table_column_missing")
        return rows
    if delimiter:
        return list(csv.DictReader(text, delimiter=delimiter))
    header = re.split(r"\s+", text[0].strip())
    rows = []
    for line in text[1:]:
        values = re.split(r"\s+", line.strip())
        if len(values) == len(header):
            rows.append(dict(zip(header, values, strict=True)))
    return rows
