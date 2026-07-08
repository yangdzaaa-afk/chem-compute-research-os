from __future__ import annotations

from chem_mcp_shared import (
    B_DRIVE_MAIN_PYTHON,
    JsonDict,
    ToolSpec,
    object_schema,
    optional_string,
    quote_linux,
    read_audit_text,
    run_process,
    run_remote_process,
)

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="md_engine_profile",
            description="Return audited MD engine availability for OpenMM, GROMACS, LAMMPS, and CP2K.",
            input_schema=object_schema({}),
            handler=md_engine_profile,
        ),
        ToolSpec(
            name="md_engine_openmm_probe",
            description="Probe local OpenMM import and version in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=md_engine_openmm_probe,
        ),
        ToolSpec(
            name="md_engine_gromacs_remote_smoke",
            description="Run short remote GROMACS module/executable smoke.",
            input_schema=remote_schema("GROMACS/2022", "gmx"),
            handler=md_engine_gromacs_remote_smoke,
        ),
        ToolSpec(
            name="md_engine_lammps_remote_smoke",
            description="Run short remote LAMMPS module/executable smoke.",
            input_schema=remote_schema("LAMMPS/2Jul2021", "lmp"),
            handler=md_engine_lammps_remote_smoke,
        ),
        ToolSpec(
            name="md_engine_cp2k_remote_smoke",
            description="Run short remote CP2K module/executable smoke.",
            input_schema=remote_schema("CP2K/8.2-toolchain", "cp2k"),
            handler=md_engine_cp2k_remote_smoke,
        ),
    ]


def remote_schema(_module: str, _executable: str) -> JsonDict:
    return object_schema(
        {
            "target": {"type": "string"},
            "module": {"type": "string"},
            "executable": {"type": "string"},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
        }
    )


def md_engine_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    return md_engine_boundary_payload(
        {
            "status": "ok",
            "local": {"python": MAIN_PYTHON, "openmm": "main-python audit"},
            "remote": {
                "target": "yzw-cluster",
                "module_hints": [
                    item
                    for item in ["GROMACS/2022", "LAMMPS/2Jul2021", "CP2K/8.2-toolchain"]
                    if item in audit_text
                ],
                "executables_seen": [
                    item
                    for item in ["gmx", "gmx_mpi", "lmp", "lmp_mpi", "cp2k", "cp2k.psmp"]
                    if item in audit_text
                ],
            },
        }
    )


def md_engine_openmm_probe(arguments: JsonDict) -> JsonDict:
    code = """
import json
import openmm
print(json.dumps({"openmm": getattr(openmm, "__version__", "unknown")}))
"""
    result = run_process(
        command=[MAIN_PYTHON, "-c", code],
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="openmm-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="OpenMM import/version probe only",
    )
    return md_engine_boundary_payload(result, evidence_ceiling="developer_tool_md_import_probe_only")


def md_engine_gromacs_remote_smoke(arguments: JsonDict) -> JsonDict:
    return remote_engine_probe(
        arguments, default_module="GROMACS/2022", default_executable="gmx_mpi"
    )


def md_engine_lammps_remote_smoke(arguments: JsonDict) -> JsonDict:
    return remote_engine_probe(
        arguments, default_module="LAMMPS/2Jul2021", default_executable="lmp"
    )


def md_engine_cp2k_remote_smoke(arguments: JsonDict) -> JsonDict:
    return remote_engine_probe(
        arguments, default_module="CP2K/8.2-toolchain", default_executable="cp2k.psmp"
    )


def remote_engine_probe(
    arguments: JsonDict, *, default_module: str, default_executable: str
) -> JsonDict:
    target = optional_string(arguments.get("target")) or "yzw-cluster"
    module = optional_string(arguments.get("module")) or default_module
    executable = optional_string(arguments.get("executable")) or default_executable
    command = "\n".join(
        [
            "set -e",
            f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
            f"command -v {quote_linux(executable)}",
        ]
    )
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )
    return md_engine_boundary_payload(result, evidence_ceiling="developer_tool_md_remote_probe_only")


def md_engine_boundary_payload(
    payload: JsonDict, *, evidence_ceiling: str = "developer_tool_md_engine_probe_only"
) -> JsonDict:
    result = dict(payload)
    result.setdefault("evidence_ceiling", evidence_ceiling)
    result.setdefault("qualification_boundary", "MD engine availability probe only")
    result["can_promote_to_success"] = False
    result["can_promote_to_claim_evidence"] = False
    result["publication_ready"] = False
    result.setdefault("blockers", [])
    return result
