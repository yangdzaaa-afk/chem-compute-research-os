from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from chem_mcp_shared import (
    JsonDict,
    ToolSpec,
    local_command_path,
    object_schema,
    optional_string,
    quote_linux,
    read_audit_text,
    run_process,
    run_remote_process,
)

PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[3]
).resolve()
GAUSSIAN_SRC = PROJECT_ROOT / "packages" / "chem_compute_gaussian" / "src"


def load_gaussian_toolkit():
    if str(GAUSSIAN_SRC) not in sys.path:
        sys.path.insert(0, str(GAUSSIAN_SRC))
    from chem_compute_gaussian import toolkit as gaussian_toolkit

    return gaussian_toolkit


toolkit = load_gaussian_toolkit()


RENDER_TOOLS = {
    "gaussian_render_input": "input",
    "gaussian_render_link1": "link1",
    "gaussian_render_sp": "sp",
    "gaussian_render_opt": "opt",
    "gaussian_render_freq": "freq",
    "gaussian_render_opt_freq": "opt_freq",
    "gaussian_render_ts": "ts",
    "gaussian_render_qst2": "qst2",
    "gaussian_render_qst3": "qst3",
    "gaussian_render_irc": "irc",
    "gaussian_render_scan_modredundant": "scan_modredundant",
    "gaussian_render_td_dft": "td_dft",
    "gaussian_render_nmr": "nmr",
    "gaussian_render_epr": "epr",
    "gaussian_render_counterpoise": "counterpoise",
    "gaussian_render_oniom": "oniom",
    "gaussian_render_genecp": "genecp",
    "gaussian_render_nbo": "nbo",
    "gaussian_render_stability": "stability",
}

AUDIT_TOOLS = {
    "gaussian_audit_input": "input",
    "gaussian_audit_route": "route",
    "gaussian_audit_link1": "link1",
    "gaussian_audit_charge_multiplicity": "charge_multiplicity",
    "gaussian_audit_basis_ecp": "basis_ecp",
    "gaussian_audit_qst_atom_order": "qst_atom_order",
    "gaussian_audit_modredundant": "modredundant",
    "gaussian_audit_oniom": "oniom",
    "gaussian_audit_counterpoise": "counterpoise",
    "gaussian_audit_resource_policy": "resource_policy",
}

PARSE_TOOLS = {
    "gaussian_parse_with_cclib": "generic",
    "gaussian_parse_sp": "sp",
    "gaussian_parse_opt": "opt",
    "gaussian_parse_freq": "freq",
    "gaussian_parse_opt_freq": "opt_freq",
    "gaussian_parse_ts": "ts",
    "gaussian_parse_qst": "qst",
    "gaussian_parse_irc": "irc",
    "gaussian_parse_scan": "scan",
    "gaussian_parse_tddft": "tddft",
    "gaussian_parse_nmr": "nmr",
    "gaussian_parse_population": "population",
    "gaussian_parse_nbo": "nbo",
    "gaussian_parse_oniom": "oniom",
    "gaussian_parse_counterpoise": "counterpoise",
}

GATE_TOOLS = {
    "gaussian_gate_single_point": "single_point",
    "gaussian_gate_minimum": "minimum",
    "gaussian_gate_transition_state": "transition_state",
    "gaussian_gate_qst": "qst",
    "gaussian_gate_irc": "irc",
    "gaussian_gate_scan": "scan",
    "gaussian_gate_open_shell": "open_shell",
    "gaussian_gate_tddft": "tddft",
    "gaussian_gate_nmr": "nmr",
    "gaussian_gate_counterpoise": "counterpoise",
    "gaussian_gate_oniom": "oniom",
    "gaussian_gate_thermochemistry": "thermochemistry",
}

CUBE_TOOLS = {
    "gaussian_cube_density": "density",
    "gaussian_cube_spin_density": "spin",
    "gaussian_cube_mo": "mo",
    "gaussian_cube_esp": "esp",
}


def tools() -> list[ToolSpec]:
    specs: list[ToolSpec] = [
        ToolSpec(
            name="gaussian_profile",
            description="Return audited Gaussian, parser, checkpoint, and cube utility availability.",
            input_schema=object_schema({}),
            handler=gaussian_profile,
        ),
        ToolSpec(
            name="gaussian_route_check",
            description="Check a Gaussian route line for method/basis/job-type risks.",
            input_schema=object_schema({"route": {"type": "string"}}, required=["route"]),
            handler=gaussian_route_check,
        ),
        ToolSpec(
            name="gaussian_render_gjf",
            description="Backward-compatible Gaussian input renderer.",
            input_schema=render_schema(),
            handler=lambda arguments: toolkit.write_gaussian_input("input", arguments),
        ),
        ToolSpec(
            name="gaussian_parse_log_summary",
            description="Backward-compatible Gaussian log parser summary.",
            input_schema=parse_schema(),
            handler=lambda arguments: toolkit.parse_gaussian_file(
                arguments | {"use_cclib": False}, kind="summary"
            ),
        ),
        ToolSpec(
            name="gaussian_remote_version_smoke",
            description="Run a short remote Gaussian executable availability smoke.",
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
        ToolSpec(
            name="gaussian_remote_slurm_smoke",
            description="Submit a minimal Gaussian smoke through Slurm on an explicit compute node; never runs g16 on the login node.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "partition": {"type": "string"},
                    "node": {"type": "string"},
                    "workdir": {"type": "string"},
                    "job_name": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "poll_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["node"],
            ),
            handler=gaussian_remote_slurm_smoke,
        ),
    ]
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Render Gaussian {kind} input through the shared Gaussian renderer.",
            input_schema=render_schema(),
            handler=render_handler(kind),
        )
        for name, kind in RENDER_TOOLS.items()
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Audit Gaussian {kind} input semantics.",
            input_schema=audit_schema(),
            handler=audit_handler(kind),
        )
        for name, kind in AUDIT_TOOLS.items()
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Parse Gaussian {kind} output using cclib when available plus text gates.",
            input_schema=parse_schema(),
            handler=parse_handler(kind),
        )
        for name, kind in PARSE_TOOLS.items()
    )
    specs.append(
        ToolSpec(
            name="gaussian_parse_link1_sections",
            description="Split a Gaussian multi-step Link1 input or log into bounded sections.",
            input_schema=audit_schema(),
            handler=toolkit.split_link1_sections,
        )
    )
    specs.append(
        ToolSpec(
            name="gaussian_parse_failure",
            description="Parse Gaussian failure markers from a log file or text.",
            input_schema=audit_schema(),
            handler=gaussian_classify_error,
        )
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Apply Gaussian scientific gate for {kind}.",
            input_schema=parse_schema(),
            handler=gate_handler(kind),
        )
        for name, kind in GATE_TOOLS.items()
    )
    specs.extend(
        [
            ToolSpec(
                name="gaussian_diagnose_failure",
                description="Diagnose Gaussian failure markers and likely causes.",
                input_schema=audit_schema(),
                handler=toolkit.diagnose_failure,
            ),
            ToolSpec(
                name="gaussian_classify_error",
                description="Classify Gaussian error text or log file.",
                input_schema=audit_schema(),
                handler=gaussian_classify_error,
            ),
            ToolSpec(
                name="gaussian_recovery_plan",
                description="Generate ranked Gaussian recovery options from a failure class or log.",
                input_schema=audit_schema(
                    {"failure_class": {"type": "string"}, "path": {"type": "string"}}
                ),
                handler=toolkit.recovery_plan,
            ),
            ToolSpec(
                name="gaussian_render_recovery_input",
                description="Render a real Gaussian recovery input file from a recovery plan.",
                input_schema=render_schema({"failure_class": {"type": "string"}}),
                handler=toolkit.render_recovery_input,
            ),
            ToolSpec(
                name="gaussian_rank_recovery_options",
                description="Rank Gaussian recovery options for a failure class or log.",
                input_schema=audit_schema({"failure_class": {"type": "string"}}),
                handler=toolkit.recovery_plan,
            ),
            ToolSpec(
                name="gaussian_check_chk",
                description="Check checkpoint file availability locally or remotely with Gaussian chkchk when available.",
                input_schema=checkpoint_schema({"chk_path": {"type": "string"}}, ["chk_path"]),
                handler=gaussian_check_chk,
            ),
            ToolSpec(
                name="gaussian_formchk",
                description="Run formchk locally or remotely to create an fchk file.",
                input_schema=checkpoint_schema(
                    {"chk_path": {"type": "string"}, "fchk_path": {"type": "string"}},
                    ["chk_path", "fchk_path"],
                ),
                handler=gaussian_formchk,
            ),
            ToolSpec(
                name="gaussian_unfchk",
                description="Run unfchk locally or remotely to recreate chk from fchk where available.",
                input_schema=checkpoint_schema(
                    {"fchk_path": {"type": "string"}, "chk_path": {"type": "string"}},
                    ["fchk_path", "chk_path"],
                ),
                handler=gaussian_unfchk,
            ),
            ToolSpec(
                name="gaussian_parse_fchk_with_cclib",
                description="Parse fchk with cclib bridge when supported by the installed cclib.",
                input_schema=parse_schema(),
                handler=lambda arguments: toolkit.parse_gaussian_file(arguments, kind="fchk"),
            ),
            ToolSpec(
                name="gaussian_extract_geometry_from_chk",
                description="Use newzmat/formchk path to extract geometry from checkpoint when available.",
                input_schema=checkpoint_schema({"chk_path": {"type": "string"}}, ["chk_path"]),
                handler=gaussian_extract_geometry_from_chk,
            ),
            ToolSpec(
                name="gaussian_restart_from_chk",
                description="Render Gaussian restart input using geom=check and guess=read.",
                input_schema=render_schema({"checkpoint": {"type": "string"}}),
                handler=gaussian_restart_from_chk,
            ),
            ToolSpec(
                name="gaussian_freq_from_chk",
                description="Render frequency-from-checkpoint Gaussian input.",
                input_schema=render_schema({"checkpoint": {"type": "string"}}),
                handler=lambda arguments: _checkpoint_render(arguments, "freq"),
            ),
            ToolSpec(
                name="gaussian_pop_from_chk",
                description="Render population-analysis-from-checkpoint Gaussian input.",
                input_schema=render_schema({"checkpoint": {"type": "string"}}),
                handler=lambda arguments: _checkpoint_render(arguments, "pop=full"),
            ),
        ]
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Run cubegen for Gaussian {cube_kind} cube generation.",
            input_schema=checkpoint_schema(
                {
                    "fchk_path": {"type": "string"},
                    "cube_path": {"type": "string"},
                    "grid": {"type": "string"},
                    "mo": {"type": "integer"},
                },
                ["fchk_path", "cube_path"],
            ),
            handler=cube_handler(cube_kind),
        )
        for name, cube_kind in CUBE_TOOLS.items()
    )
    return specs


def render_schema(extra: JsonDict | None = None) -> JsonDict:
    properties: JsonDict = {
        "output_path": {"type": "string"},
        "route": {"type": "string"},
        "method": {"type": "string"},
        "basis": {"type": "string"},
        "basis_suffix": {"type": "string"},
        "extra_route": {"type": "string"},
        "title": {"type": "string"},
        "charge": {"type": "integer"},
        "multiplicity": {"type": "integer"},
        "coordinates": {"type": "string"},
        "sections": {"type": "array", "items": {"type": "string"}},
        "raw_text": {"type": "string"},
        "checkpoint": {"type": "string"},
        "memory": {"type": "string"},
        "nprocshared": {"type": "integer", "minimum": 1, "maximum": 256},
        "modredundant": {"type": "string"},
        "basis_block": {"type": "string"},
        "ecp_block": {"type": "string"},
        "oniom_layers": {
            "oneOf": [
                {"type": "string"},
                {"type": "array", "items": {"type": ["string", "object"]}},
            ]
        },
        "nbo_block": {"type": "string"},
        "failure_class": {"type": "string"},
    }
    properties.update(extra or {})
    return object_schema(properties, required=["output_path"])


def audit_schema(extra: JsonDict | None = None) -> JsonDict:
    properties: JsonDict = {
        "path": {"type": "string"},
        "text": {"type": "string"},
        "log_text": {"type": "string"},
        "route": {"type": "string"},
        "charge": {"type": "integer"},
        "multiplicity": {"type": "integer"},
        "electron_count": {"type": "integer"},
        "basis": {"type": "string"},
        "ecp_elements": {"type": "array", "items": {"type": "string"}},
        "max_memory_gb": {"type": "number"},
        "max_nprocshared": {"type": "integer"},
    }
    properties.update(extra or {})
    return object_schema(properties)


def parse_schema() -> JsonDict:
    return object_schema(
        {
            "path": {"type": "string"},
            "log_text": {"type": "string"},
            "parsed": {"type": "object"},
            "max_bytes": {"type": "integer"},
            "use_cclib": {"type": "boolean"},
            "python": {"type": "string"},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
        }
    )


def checkpoint_schema(extra: JsonDict, required: list[str]) -> JsonDict:
    properties: JsonDict = {
        "backend": {"type": "string"},
        "target": {"type": "string"},
        "module": {"type": "string"},
        "workdir": {"type": "string"},
        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 1800},
    }
    properties.update(extra)
    return object_schema(properties, required=required)


def gaussian_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    package_text = read_audit_text("python-packages-main-python.json", max_chars=120000)
    delta_text = read_audit_text("MCP_DEPENDENCY_DELTA_2026-06-27.md", max_chars=120000)
    return toolkit.boundary_payload(
        {
            "remote": {
                "target": "yzw-cluster",
                "module_hints": [
                    item for item in ["Gaussian/16.A03"] if item in audit_text + delta_text
                ],
                "executables_seen": [
                    item
                    for item in ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
                    if re.search(rf"\b{item}\b", audit_text + delta_text)
                ],
            },
            "local": {
                "main_python": toolkit.DEFAULT_MAIN_PYTHON,
                "cclib_seen": "cclib" in package_text + delta_text,
                "rdkit_seen": "rdkit" in package_text.lower(),
            },
            "reuse_mode": "chem_compute_gaussian.toolkit plus audited main-python cclib bridge and remote Gaussian/16.A03 utilities",
        },
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def gaussian_route_check(arguments: JsonDict) -> JsonDict:
    return toolkit.audit_route(arguments)


def render_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        return toolkit.write_gaussian_input(kind, arguments)

    return _handler


def audit_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        if kind == "route":
            return toolkit.audit_route(arguments)
        if kind == "charge_multiplicity":
            return toolkit.audit_charge_multiplicity(arguments)
        payload = toolkit.audit_input_text(arguments)
        payload["audit_kind"] = kind
        if kind == "resource_policy":
            warnings = payload.setdefault("warnings", [])
            max_mem = arguments.get("max_memory_gb")
            max_nproc = arguments.get("max_nprocshared")
            text = str(arguments.get("text") or "")
            if (
                max_mem is not None
                and (match := re.search(r"%mem=(\d+)\s*gb", text, re.I))
                and int(match.group(1)) > float(max_mem)
            ):
                payload.setdefault("blockers", []).append("memory_exceeds_policy")
            if (
                max_nproc is not None
                and (match := re.search(r"%nprocshared=(\d+)", text, re.I))
                and int(match.group(1)) > int(max_nproc)
            ):
                payload.setdefault("blockers", []).append("nprocshared_exceeds_policy")
            if not warnings and not payload.get("blockers"):
                payload["status"] = "PASS"
        return payload

    return _handler


def parse_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        args = dict(arguments)
        if kind != "generic" and "use_cclib" not in args:
            args["use_cclib"] = False
        if arguments.get("log_text") and not arguments.get("path"):
            parsed = toolkit.parse_gaussian_text(str(arguments["log_text"]))
            return toolkit.boundary_payload(
                {"kind": kind, "parsed": parsed},
                status="ok",
                gaussian_normal_termination=bool(parsed["normal_termination"]),
                scientific_gate_status="not_evaluated",
                side_effect_level="P0_readonly",
            )
        return toolkit.parse_gaussian_file(args, kind=kind)

    return _handler


def gate_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        return toolkit.gate_gaussian_result(kind, arguments)

    return _handler


def gaussian_classify_error(arguments: JsonDict) -> JsonDict:
    text = str(arguments.get("log_text") or arguments.get("text") or "")
    if not text and arguments.get("path"):
        text = Path(str(arguments["path"])).resolve().read_text(encoding="utf-8", errors="replace")
    classified = toolkit.classify_error_text(text)
    return toolkit.boundary_payload(
        classified,
        status="ok",
        gaussian_normal_termination="normal termination of gaussian" in text.lower(),
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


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
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )
    return toolkit.boundary_payload(
        result,
        status="ok" if result.get("status") == "completed" else "BLOCK",
        scheduler_completed=None,
        scientific_gate_status="not_evaluated",
        side_effect_level="P3_remote_probe",
    )


def gaussian_remote_slurm_smoke(arguments: JsonDict) -> JsonDict:
    authorization = validate_gaussian_smoke_authorization(arguments)
    if authorization.get("status") != "authorized":
        return toolkit.boundary_payload(
            {
                "blockers": ["authorization_ticket_required"],
                "authorization": authorization,
                "policy": "Gaussian execution smoke must run through Slurm on an explicit compute node.",
            },
            status="BLOCK",
            scheduler_completed=False,
            scientific_gate_status="not_evaluated",
            side_effect_level="P5_remote_scheduler_write",
        )
    target = optional_string(arguments.get("target")) or "yzw-cluster"
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    node = str(arguments["node"]).strip()
    partition = optional_string(arguments.get("partition")) or "compute"
    job_name = optional_string(arguments.get("job_name")) or "g16_mcp_smoke"
    timeout_seconds = int(arguments.get("timeout_seconds") or 180)
    poll_seconds = int(arguments.get("poll_seconds") or min(120, timeout_seconds))
    workdir = optional_string(arguments.get("workdir")) or (
        f"/home/$USER/chem_compute_gaussian_slurm_smoke_{int(time.time())}"
    )
    script = "\n".join(
        [
            "set -euo pipefail",
            f"workdir={quote_linux(workdir)}",
            'workdir="${workdir/#\\$HOME/$HOME}"',
            'workdir="${workdir/#\\~/$HOME}"',
            'workdir="${workdir//\\$USER/$USER}"',
            'mkdir -p "$workdir"',
            'cd "$workdir"',
            "cat > smoke.gjf <<'GJF'",
            "%chk=smoke.chk",
            "#p hf/sto-3g sp",
            "",
            "Chem Compute Gaussian Slurm smoke",
            "",
            "0 1",
            "H 0.0 0.0 0.0",
            "H 0.0 0.0 0.74",
            "",
            "GJF",
            "cat > gaussian_mcp_smoke.sbatch <<'SBATCH'",
            "#!/usr/bin/env bash",
            f"#SBATCH -J {job_name}",
            f"#SBATCH -p {partition}",
            f"#SBATCH -w {node}",
            "#SBATCH -N 1",
            "#SBATCH -n 1",
            "#SBATCH -t 00:03:00",
            "#SBATCH -o smoke.%j.out",
            "#SBATCH -e smoke.%j.err",
            "set -euo pipefail",
            "hostname",
            f"module load {module} >/dev/null 2>&1 || true",
            "echo GAUSS_EXEDIR=$GAUSS_EXEDIR",
            "echo g16root=$g16root",
            "test -w /tmp && echo TMP_WRITE=ok || echo TMP_WRITE=fail",
            f"{executable} < smoke.gjf > smoke.log",
            "SBATCH",
            "jid=$(sbatch --parsable gaussian_mcp_smoke.sbatch)",
            'echo "JOB_ID=$jid"',
            f"deadline=$((SECONDS + {poll_seconds}))",
            'while [ "$SECONDS" -lt "$deadline" ]; do',
            '  state=$(squeue -h -j "$jid" -o "%T" || true)',
            '  [ -z "$state" ] && break',
            '  echo "STATE=$state"',
            "  sleep 2",
            "done",
            'sacct -j "$jid" --format=JobID,JobName,State,ExitCode,NodeList -P 2>/dev/null || true',
            'echo "WORKDIR=$workdir"',
            "tail -80 smoke.log 2>/dev/null || true",
        ]
    )
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        tool_id="gaussian-slurm-smoke",
        side_effect_level="P5_remote_scheduler_write",
    )
    stdout = str(result.get("stdout") or "")
    normal = "normal termination of gaussian" in stdout.lower()
    job_id_match = re.search(r"JOB_ID=(\d+)", stdout)
    workdir_match = re.search(r"WORKDIR=(.+)", stdout)
    status = "ok" if result.get("status") == "completed" and normal else "BLOCK"
    blockers = [] if status == "ok" else ["gaussian_slurm_smoke_failed"]
    return toolkit.boundary_payload(
        {
            "target": target,
            "node": node,
            "partition": partition,
            "job_id": job_id_match.group(1) if job_id_match else None,
            "workdir": workdir_match.group(1).strip() if workdir_match else workdir,
            "execution": result,
            "authorization": authorization,
            "blockers": blockers,
            "policy": "Gaussian execution was submitted through Slurm to a compute node.",
        },
        status=status,
        scheduler_completed=normal,
        gaussian_normal_termination=normal,
        scientific_gate_status="not_evaluated",
        side_effect_level="P5_remote_scheduler_write",
    )


def validate_gaussian_smoke_authorization(arguments: JsonDict) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    if token:
        return {"status": "authorized", "mode": "inline", "ticket": token}
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if ticket_path and Path(ticket_path).resolve().exists():
        return {
            "status": "authorized",
            "mode": "file",
            "ticket_path": str(Path(ticket_path).resolve()),
        }
    return {"status": "missing"}


def gaussian_check_chk(arguments: JsonDict) -> JsonDict:
    backend = optional_string(arguments.get("backend")) or "local"
    chk_path = str(arguments["chk_path"])
    if backend in {"remote", "ssh"}:
        module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
        command = "\n".join(
            [
                f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
                f"test -f {quote_linux(chk_path)}",
                f"chkchk {quote_linux(chk_path)} >/dev/null",
            ]
        )
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            tool_id="chkchk",
            side_effect_level="P3_remote_read",
        )
        return toolkit.boundary_payload(
            result,
            status="ok" if result.get("status") == "completed" else "BLOCK",
            side_effect_level="P3_remote_read",
        )
    path = Path(chk_path).resolve()
    if not path.exists():
        return _block("missing_input", {"path": str(path), "tool": "chkchk"})
    return toolkit.boundary_payload(
        {"path": str(path), "size": path.stat().st_size},
        status="ok",
        side_effect_level="P0_readonly",
    )


def gaussian_formchk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="formchk",
        inputs=[str(arguments["chk_path"])],
        outputs=[str(arguments["fchk_path"])],
        remote_args=[str(arguments["chk_path"]), str(arguments["fchk_path"])],
        local_args=[str(arguments["chk_path"]), str(arguments["fchk_path"])],
    )


def gaussian_unfchk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="unfchk",
        inputs=[str(arguments["fchk_path"])],
        outputs=[str(arguments["chk_path"])],
        remote_args=[str(arguments["fchk_path"]), str(arguments["chk_path"])],
        local_args=[str(arguments["fchk_path"]), str(arguments["chk_path"])],
    )


def gaussian_extract_geometry_from_chk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="newzmat",
        inputs=[str(arguments["chk_path"])],
        outputs=[],
        remote_args=["-ichk", str(arguments["chk_path"]), "-oxyz", "-"],
        local_args=["-ichk", str(arguments["chk_path"]), "-oxyz", "-"],
    )


def cube_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        cube_arg = {
            "density": "density=scf",
            "spin": "spin=scf",
            "esp": "potential=scf",
            "mo": f"mo={int(arguments.get('mo') or 1)}",
        }[kind]
        return _gaussian_file_utility(
            arguments,
            utility="cubegen",
            inputs=[str(arguments["fchk_path"])],
            outputs=[str(arguments["cube_path"])],
            remote_args=[
                "0",
                cube_arg,
                str(arguments["fchk_path"]),
                str(arguments["cube_path"]),
                optional_string(arguments.get("grid")) or "0",
                "h",
            ],
            local_args=[
                "0",
                cube_arg,
                str(arguments["fchk_path"]),
                str(arguments["cube_path"]),
                optional_string(arguments.get("grid")) or "0",
                "h",
            ],
        )

    return _handler


def gaussian_restart_from_chk(arguments: JsonDict) -> JsonDict:
    args = dict(arguments)
    args["route"] = optional_string(args.get("route")) or "# opt restart geom=check guess=read"
    args["raw_text"] = "\n".join(
        [
            str(args["route"]),
            "",
            optional_string(args.get("title")) or "Chem Compute Gaussian restart from checkpoint",
            "",
            "",
        ]
    )
    return toolkit.write_gaussian_input("input", args)


def _checkpoint_render(arguments: JsonDict, job_keyword: str) -> JsonDict:
    args = dict(arguments)
    method = optional_string(args.get("method")) or "B3LYP"
    basis = optional_string(args.get("basis")) or "6-31G(d)"
    args["route"] = (
        optional_string(args.get("route"))
        or f"# {job_keyword} {method}/{basis} geom=check guess=read"
    )
    args["raw_text"] = "\n".join(
        [
            str(args["route"]),
            "",
            optional_string(args.get("title"))
            or f"Chem Compute Gaussian {job_keyword} from checkpoint",
            "",
            "",
        ]
    )
    return toolkit.write_gaussian_input("input", args)


def _gaussian_file_utility(
    arguments: JsonDict,
    *,
    utility: str,
    inputs: list[str],
    outputs: list[str],
    remote_args: list[str],
    local_args: list[str],
) -> JsonDict:
    backend = optional_string(arguments.get("backend")) or "local"
    missing = [path for path in inputs if not _input_exists(path, backend)]
    if missing:
        return _block("missing_input", {"missing_inputs": missing, "tool": utility})
    if backend in {"remote", "ssh"}:
        module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
        workdir = optional_string(arguments.get("workdir"))
        cd = f"cd {quote_linux(workdir)}" if workdir else ":"
        command = "\n".join(
            [
                f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
                cd,
                "command -v " + quote_linux(utility),
                f"{quote_linux(utility)} " + " ".join(quote_linux(arg) for arg in remote_args),
            ]
        )
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 300),
            tool_id=utility,
            side_effect_level="P4_remote_file_write" if outputs else "P3_remote_read",
        )
        return toolkit.boundary_payload(
            result,
            status="ok" if result.get("status") == "completed" else "BLOCK",
            scheduler_completed=None,
            side_effect_level="P4_remote_file_write" if outputs else "P3_remote_read",
        )
    executable = local_command_path(utility)
    if executable == utility and not _command_found(utility):
        return _block("missing_command", {"tool": utility})
    result = run_process(
        command=[executable, *local_args],
        workdir=optional_string(arguments.get("workdir")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 300),
        expected_outputs=outputs,
        tool_id=utility,
        env_id="local",
        side_effect_level="P2_local_file_write" if outputs else "P0_readonly",
        qualification_boundary="Gaussian utility execution only",
    )
    return toolkit.boundary_payload(
        result,
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P2_local_file_write" if outputs else "P0_readonly",
    )


def _input_exists(path: str, backend: str) -> bool:
    if backend in {"remote", "ssh"}:
        return True
    return Path(path).resolve().exists()


def _command_found(command: str) -> bool:
    from shutil import which

    return which(command) is not None


def _block(reason: str, payload: JsonDict | None = None) -> JsonDict:
    return toolkit.boundary_payload(
        {**(payload or {}), "blockers": [reason]},
        status="BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )
