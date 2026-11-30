"""Existing VASP failure classification and measured error evidence."""

from __future__ import annotations

import re
from itertools import pairwise
from pathlib import Path

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.text_output import detect_nelm_reached, read_bounded
from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string


def diagnose_vasp_stage_failure(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_classification import infer_campaign_task_family
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_recovery import vasp_recovery_advice
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    workdir = str(arguments["workdir"])
    if is_remote_backend(backend):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_failure_",
        )
        result = diagnose_vasp_stage_failure(
            {**arguments, "backend": "local", "workdir": str(snapshot["local_workdir"])}
        )
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        return result
    path = Path(workdir).resolve()
    failure = fatal_vasp_stage_failure(path)
    if vasp_failure_is_running_monitor_state(arguments, path, failure):
        failure = {
            "failure_family": "running",
            "severity": "RUNNING",
            "auto_recoverable": False,
            "recommended_action": "monitor_running_job",
            "required_human_review": False,
            "numeric_anomalies": failure.get("numeric_anomalies", {}),
        }
    advice = vasp_recovery_advice(path)
    evidence = vasp_failure_evidence(path, failure)
    return {
        "status": "ok",
        "backend": "local",
        "workdir": str(path),
        "task_family": normalize_task_family(
            str(arguments.get("task_family") or infer_campaign_task_family(path, {}))
        ),
        "failure_family": failure["failure_family"],
        "severity": failure["severity"],
        "auto_recoverable": failure["auto_recoverable"],
        "recommended_action": failure["recommended_action"],
        "required_human_review": failure["required_human_review"],
        "numeric_anomalies": failure.get("numeric_anomalies", {}),
        "evidence": evidence,
        "recovery_advice": advice,
        "can_promote_to_success": False,
    }


def fatal_vasp_stage_failure(workdir: Path) -> JsonDict:
    stderr_text = (
        read_bounded(workdir / "vasp.err", 200_000) if (workdir / "vasp.err").exists() else ""
    )
    outcar_text = read_vasp_failure_text(workdir, "OUTCAR", 400_000)
    oszicar_text = read_vasp_failure_text(workdir, "OSZICAR", 200_000)
    lower = f"{stderr_text}\n{outcar_text}".lower()
    contcar_ok = (workdir / "CONTCAR").exists() and (workdir / "CONTCAR").stat().st_size > 0
    numeric_anomalies = analyze_vasp_numeric_anomalies(
        outcar_text=outcar_text,
        oszicar_text=oszicar_text,
    )
    if "out of memory" in lower or "oom" in lower or "oom-kill" in lower:
        return {
            "failure_family": "resource_oom",
            "severity": "BLOCK",
            "auto_recoverable": contcar_ok,
            "recommended_action": "increase_memory_or_reduce_parallelism_then_continue",
            "required_human_review": not contcar_ok,
            "numeric_anomalies": numeric_anomalies,
        }
    if "zbrent" in lower:
        return {
            "failure_family": "runtime_zbrent",
            "severity": "BLOCK",
            "auto_recoverable": False,
            "recommended_action": "inspect_geometry_reduce_potim_or_change_optimizer",
            "required_human_review": True,
            "numeric_anomalies": numeric_anomalies,
        }
    if detect_nelm_reached(outcar_text):
        return {
            "failure_family": "electronic_nonconvergence",
            "severity": "REVIEW",
            "auto_recoverable": contcar_ok,
            "recommended_action": "increase_nelm_review_algo_mixing_then_continue",
            "required_human_review": False,
            "numeric_anomalies": numeric_anomalies,
        }
    if "no incar" in lower or "no poscar" in lower or "no potcar" in lower:
        return {
            "failure_family": "missing_input",
            "severity": "BLOCK",
            "auto_recoverable": False,
            "recommended_action": "restore_required_inputs_before_submit",
            "required_human_review": False,
            "numeric_anomalies": numeric_anomalies,
        }
    if has_vasp_runtime_crash_marker(lower):
        return {
            "failure_family": "runtime_mpi_or_crash",
            "severity": "BLOCK",
            "auto_recoverable": contcar_ok,
            "recommended_action": "review_parallel_layout_binary_and_restart_artifacts",
            "required_human_review": True,
            "numeric_anomalies": numeric_anomalies,
        }
    if numeric_anomalies.get("has_numeric_anomaly"):
        return {
            "failure_family": "numeric_divergence",
            "severity": "REVIEW",
            "auto_recoverable": contcar_ok,
            "recommended_action": "monitor_or_review_structure_electronic_stability",
            "required_human_review": True,
            "numeric_anomalies": numeric_anomalies,
        }
    return {
        "failure_family": "none" if not lower.strip() else "unknown",
        "severity": "PASS" if not lower.strip() else "REVIEW",
        "auto_recoverable": False,
        "recommended_action": "no_failure_detected"
        if not lower.strip()
        else "inspect_outputs_manually",
        "required_human_review": bool(lower.strip()),
        "numeric_anomalies": numeric_anomalies,
    }


def has_vasp_runtime_crash_marker(lower_text: str) -> bool:
    if "segmentation fault" in lower_text:
        return True
    explicit_markers = [
        "mpi_abort",
        "mpi abort",
        "application called mpi_abort",
        "mpirun noticed",
        "mpich abort",
        "openmpi detected",
    ]
    if any(marker in lower_text for marker in explicit_markers):
        return True
    return bool(re.search(r"\bmpi\s+(?:fatal\s+)?error\b", lower_text))


def vasp_failure_is_running_monitor_state(
    arguments: JsonDict, workdir: Path, failure: JsonDict
) -> bool:
    from servers.vasp_compute_audit import vasp_relax_has_incomplete_progress

    scheduler_state = str(arguments.get("scheduler_state") or arguments.get("job_state") or "")
    scheduler_running = scheduler_state.upper() in {
        "RUNNING",
        "PENDING",
        "CONFIGURING",
        "COMPLETING",
    }
    stage_running = str(arguments.get("stage") or "").lower() in {"running", "pending", "monitor"}
    if not (scheduler_running or stage_running or vasp_relax_has_incomplete_progress(workdir)):
        return False
    if failure.get("has_numeric_anomaly") or failure.get("numeric_anomalies", {}).get(
        "has_numeric_anomaly"
    ):
        return False
    return str(failure.get("failure_family") or "") in {"none", "unknown"}


def read_vasp_failure_text(workdir: Path, name: str, max_bytes: int) -> str:
    path = workdir / name
    if path.exists():
        return read_bounded(path, max_bytes)
    tail_path = workdir / f"{name}.tail"
    if tail_path.exists():
        return read_bounded(tail_path, max_bytes)
    return ""


def analyze_vasp_numeric_anomalies(*, outcar_text: str, oszicar_text: str) -> JsonDict:
    from servers.vasp_output_routes import parse_max_force

    energies = parse_oszicar_free_energies(oszicar_text)
    jumps = [abs(current - previous) for previous, current in pairwise(energies)]
    max_jump = max(jumps) if jumps else None
    max_force = parse_max_force(outcar_text) if outcar_text else None
    warnings: list[str] = []
    if max_jump is not None and max_jump >= 50.0:
        warnings.append("large_oszicar_energy_jump")
    if max_force is not None and max_force >= 50.0:
        warnings.append("large_force_spike")
    return {
        "has_numeric_anomaly": bool(warnings),
        "warnings": warnings,
        "max_energy_jump_ev": max_jump,
        "max_force_ev_per_ang": max_force,
        "energy_samples": energies[-5:],
    }


def parse_oszicar_free_energies(text: str) -> list[float]:
    values: list[float] = []
    pattern = r"\bF=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)"
    for match in re.finditer(pattern, text):
        try:
            values.append(float(match.group(1)))
        except ValueError:
            continue
    return values


def vasp_failure_evidence(workdir: Path, failure: JsonDict) -> list[JsonDict]:
    evidence = []
    for name in ["vasp.err", "OUTCAR", "OSZICAR", "CONTCAR"]:
        path = workdir / name
        if path.exists():
            evidence.append(
                {
                    "path": str(path),
                    "exists": True,
                    "size": path.stat().st_size if path.is_file() else None,
                    "role": "primary_failure_log" if name == "vasp.err" else "supporting_artifact",
                }
            )
    if not evidence:
        evidence.append({"path": str(workdir), "exists": workdir.exists(), "role": "workdir"})
    evidence[0]["failure_family"] = failure["failure_family"]
    return evidence
