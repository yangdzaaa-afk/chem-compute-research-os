"""Expose Gaussian environment discovery and the existing authorized smoke operation."""

from __future__ import annotations

import re

from chem_mcp_shared import (
    JsonDict,
    gaussian_module_probe_command,
    normalize_remote_target,
    optional_string,
    parse_gaussian_module_probe,
    quote_linux,
    read_audit_text,
    run_remote_process,
)

from servers.authorization import validate_authorization_ticket_scope
from servers.gaussian_toolkit_runtime import _gaussian_remote_path_blocker, toolkit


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


def gaussian_remote_version_smoke(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    command = gaussian_module_probe_command(module=module, utilities=[executable])
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )
    probe = parse_gaussian_module_probe(result, utilities=[executable])
    return toolkit.boundary_payload(
        {
            **{key: value for key, value in result.items() if key != "status"},
            "module": module,
            "executable": executable,
            **probe,
            "execution": result,
            "claim_release_performed": False,
        },
        status="ok" if probe["probe_status"] == "probe_ok" else "BLOCK",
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
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    node = str(arguments["node"]).strip()
    partition = optional_string(arguments.get("partition")) or "compute"
    job_name = optional_string(arguments.get("job_name")) or "g16_mcp_smoke"
    timeout_seconds = int(arguments.get("timeout_seconds") or 180)
    poll_seconds = int(arguments.get("poll_seconds") or min(120, timeout_seconds))
    workdir = optional_string(arguments.get("workdir"))
    workdir_blocker = _gaussian_remote_path_blocker(workdir)
    if workdir_blocker:
        return toolkit.boundary_payload(
            {
                "blockers": [
                    workdir_blocker,
                    "legacy_gaussian_smoke_requires_canonical_task_layout",
                ],
                "policy": "Gaussian smoke requires an explicit task workdir below CHEM_REMOTE_PROJECT_ROOT.",
            },
            status="BLOCK",
            scheduler_completed=False,
            scientific_gate_status="not_evaluated",
            side_effect_level="P5_remote_scheduler_write",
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
            'jid=$(sbatch --parsable --chdir="$workdir" gaussian_mcp_smoke.sbatch)',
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
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "blockers": ["authorization_ticket_path_required"],
        }
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if ticket_path:
        return validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=["gaussian_remote_slurm_smoke", "submit_gaussian", "sbatch"],
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_paths=[str(arguments["workdir"])] if arguments.get("workdir") else [],
            resources=dict(arguments.get("resources") or {}),
            require_remote_namespace=True,
        )
    return {"status": "missing"}
