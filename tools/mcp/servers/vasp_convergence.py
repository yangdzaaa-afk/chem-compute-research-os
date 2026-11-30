"""Existing output summaries and explicit convergence evaluation."""

from __future__ import annotations

from pathlib import Path

from chem_compute_vasp.daily_inputs import int_or_none as int_or_none
from chem_compute_vasp.daily_inputs import positive_int as positive_int
from chem_compute_vasp.diagnostic_trends import summarize_output_trends
from chem_compute_vasp.text_output import (
    parse_poscar_summary,
    parse_runbook_summary,
    parse_vasp_stderr,
    stream_outcar_summary,
    stream_vasprun_summary,
)
from chem_mcp_shared import JsonDict, optional_string


def vasp_parse_outcar_summary(arguments: JsonDict) -> JsonDict:
    from servers.vasp_parser_snapshots import (
        _remote_parser_result,
        _remote_parser_snapshot,
        local_vasp_parser_input,
        project_local_vasp_parser_result,
    )

    raw_path = str(arguments["path"])
    remote_path, transport_payload, remote_blocker = _remote_parser_snapshot(
        arguments, logical_name="OUTCAR"
    )
    if remote_blocker is not None:
        return remote_blocker
    if remote_path is not None and transport_payload is not None:
        local_payload = vasp_parse_outcar_summary(
            {"path": str(remote_path), "max_bytes": arguments.get("max_bytes")}
        )
        return _remote_parser_result(
            local_payload,
            raw_path=raw_path,
            transport_payload=transport_payload,
        )
    path, blocker = local_vasp_parser_input(raw_path, logical_name="OUTCAR")
    if blocker is not None:
        return blocker
    assert path is not None
    return project_local_vasp_parser_result(
        {
            "status": "ok",
            "path": str(path),
            **stream_outcar_summary(path, int(arguments.get("max_bytes") or 2_000_000)),
        },
        raw_path=raw_path,
        path=path,
        logical_name="OUTCAR",
    )


def vasp_parse_vasprun(arguments: JsonDict) -> JsonDict:
    from servers.vasp_parser_snapshots import (
        _remote_parser_result,
        _remote_parser_snapshot,
        local_vasp_parser_input,
        project_local_vasp_parser_result,
    )

    raw_path = str(arguments["path"])
    remote_path, transport_payload, remote_blocker = _remote_parser_snapshot(
        arguments, logical_name="vasprun.xml"
    )
    if remote_blocker is not None:
        return remote_blocker
    if remote_path is not None and transport_payload is not None:
        local_payload = vasp_parse_vasprun(
            {"path": str(remote_path), "max_bytes": arguments.get("max_bytes")}
        )
        return _remote_parser_result(
            local_payload,
            raw_path=raw_path,
            transport_payload=transport_payload,
        )
    path, blocker = local_vasp_parser_input(raw_path, logical_name="vasprun.xml")
    if blocker is not None:
        return blocker
    assert path is not None
    return project_local_vasp_parser_result(
        {
            "path": str(path),
            **stream_vasprun_summary(path, int(arguments.get("max_bytes") or 2_000_000)),
        },
        raw_path=raw_path,
        path=path,
        logical_name="vasprun.xml",
    )


def vasp_diagnose_convergence(arguments: JsonDict) -> JsonDict:
    from servers.vasp_family_checks import parse_incar, parse_incar_text
    from servers.vasp_incar_profiles import normalize_incar_value, normalize_profile
    from servers.vasp_parser_snapshots import vasp_parse_oszicar

    workdir = optional_string(arguments.get("workdir"))
    oszicar_path = Path(
        str(arguments.get("oszicar") or (Path(workdir) / "OSZICAR" if workdir else ""))
    )
    outcar_path = Path(
        str(arguments.get("outcar") or (Path(workdir) / "OUTCAR" if workdir else ""))
    )
    err_path = Path(
        str(arguments.get("vasp_err") or (Path(workdir) / "vasp.err" if workdir else ""))
    )
    contcar_path = Path(
        str(arguments.get("contcar") or (Path(workdir) / "CONTCAR" if workdir else ""))
    )
    runbook_path = Path(
        str(arguments.get("runbook") or (Path(workdir) / "runbook.md" if workdir else ""))
    )
    oszicar = vasp_parse_oszicar({"path": str(oszicar_path)}) if oszicar_path.exists() else None
    outcar = (
        vasp_parse_outcar_summary({"path": str(outcar_path), "max_bytes": 2_000_000})
        if outcar_path.exists()
        else None
    )
    stderr_summary = parse_vasp_stderr(err_path) if err_path.exists() else None
    contcar_summary = parse_poscar_summary(contcar_path) if contcar_path.exists() else None
    runbook_summary = parse_runbook_summary(runbook_path) if runbook_path.exists() else None
    incar = parse_incar(Path(workdir) / "INCAR") if workdir else {}
    if not incar and arguments.get("incar_text"):
        incar = parse_incar_text(str(arguments["incar_text"]))
    convergence = classify_vasp_convergence(
        task_type=optional_string(arguments.get("task_type")),
        incar=incar,
        oszicar_summary=oszicar or {},
        outcar_summary=outcar or {},
    )
    normalized_task_type = normalize_profile(optional_string(arguments.get("task_type")) or "")
    inferred_frequency = (
        normalize_incar_value(incar["IBRION"])
        in {
            "5",
            "6",
            "7",
            "8",
        }
        if "IBRION" in incar
        else False
    )
    frequency_review = frequency_science_review(
        arguments,
        outcar or {},
        is_frequency=normalized_task_type in {"phonon", "frequency", "freq"} or inferred_frequency,
    )
    requires_contcar = normalized_task_type not in {"phonon"} and not inferred_frequency
    failure_class = "unknown"
    action = "inspect OUTCAR/OSZICAR and rerun parser with full files"
    if stderr_summary and stderr_summary["markers"]:
        failure_class = "stderr_runtime_error"
        action = "inspect vasp.err/stdout before restarting or accepting outputs"
    elif outcar and outcar["error_markers"]:
        failure_class = "runtime_error_marker"
        action = "open repair branch and inspect OUTCAR error markers"
    elif outcar and outcar["nelm_reached"]:
        failure_class = "electronic_nonconvergence"
        action = "inspect NELM/ALGO/MIXING/EDIFF settings and restart policy"
    elif convergence["status"] == "converged" and outcar and outcar["completed"]:
        failure_class = "converged"
        action = "collect final artifacts and run acceptance check"
        if requires_contcar and not contcar_summary:
            failure_class = "converged_missing_contcar"
            action = "verify final structure artifact before accepting the run"
    elif outcar and outcar["completed"] and convergence["status"] == "not_converged":
        failure_class = "completed_without_required_accuracy"
        action = "inspect convergence criteria and final ionic/electronic state"
    elif outcar and outcar["completed"]:
        failure_class = "convergence_unknown"
        action = "collect the missing convergence evidence before qualification"
    elif oszicar and oszicar["ionic_step_count"] > 0:
        failure_class = "partial_progress"
        action = "check NELM/EDIFF/geometry settings before restart"
    elif not oszicar and not outcar:
        failure_class = "missing_outputs"
        action = "verify run directory and scheduler stdout/stderr"
    return {
        "status": "ok",
        "failure_class": failure_class,
        "convergence": convergence,
        "suggested_next_action": action,
        "oszicar_summary": oszicar,
        "outcar_summary": outcar,
        "stderr_summary": stderr_summary,
        "contcar_summary": contcar_summary,
        "runbook_summary": runbook_summary,
        "frequency_review": frequency_review,
        "output_trends": summarize_output_trends(outcar, oszicar),
        "iteration_limits": vasp_iteration_limits(incar, oszicar),
    }


def vasp_iteration_limits(incar: dict[str, str], oszicar: JsonDict | None) -> JsonDict:
    oszicar = oszicar or {}
    history = oszicar.get("electronic_history") or {}
    cycles = history.get("cycles") or []
    last_iterations = [cycle["steps"][-1]["N"] for cycle in cycles if cycle["steps"]]
    last_ionic = (oszicar.get("ionic_steps") or [])[-1:]
    nelm = int_or_none(incar.get("NELM", ""))
    return {
        "configured_nelm": nelm,
        "configured_nsw": int_or_none(incar.get("NSW", "")),
        "last_electronic_iteration": (
            last_iterations[-1]
            if last_iterations
            else (oszicar.get("last_electronic_step") or {}).get("iteration")
        ),
        "last_ionic_step": last_ionic[0]["step"] if last_ionic else None,
        "nelm_limit_contacts": (
            sum(iteration == nelm for iteration in last_iterations if iteration is not None)
            if nelm is not None and any(iteration is not None for iteration in last_iterations)
            else None
        ),
    }


def frequency_science_review(
    arguments: JsonDict,
    outcar_summary: JsonDict,
    *,
    is_frequency: bool,
) -> JsonDict | None:
    from servers.vasp_incar_profiles import float_or_none

    if not is_frequency:
        return None
    expected = int_or_none(
        str(arguments["expected_frequency_modes"])
        if arguments.get("expected_frequency_modes") is not None
        else None
    )
    allowed_imaginary = int_or_none(
        str(arguments["allowed_imaginary_mode_count"])
        if arguments.get("allowed_imaginary_mode_count") is not None
        else None
    )
    tolerance = float_or_none(
        str(arguments["imaginary_mode_tolerance_cm1"])
        if arguments.get("imaginary_mode_tolerance_cm1") is not None
        else None
    )
    if tolerance is None:
        tolerance = 1.0
    observed = int(outcar_summary.get("frequency_mode_count") or 0)
    imaginary_modes = [
        float(value)
        for value in outcar_summary.get("frequency_imaginary_modes_cm1") or []
        if isinstance(value, (int, float))
    ]
    significant_imaginary = [value for value in imaginary_modes if value < -tolerance]
    mode_count_complete = None if expected is None else observed == expected
    imaginary_within_policy = (
        None if allowed_imaginary is None else len(significant_imaginary) <= allowed_imaginary
    )
    blockers: list[str] = []
    if expected is not None and mode_count_complete is False:
        blockers.append("frequency_mode_count_mismatch")
    if allowed_imaginary is not None and imaginary_within_policy is False:
        blockers.append("frequency_imaginary_mode_limit_exceeded")
    # A frequency result is scientifically qualified only when both policy
    # dimensions are explicit: expected mode count and tolerated imaginary
    # modes. Supplying one leaves the physical acceptance decision incomplete.
    configured = expected is not None and allowed_imaginary is not None
    if not configured:
        blockers.append("frequency_acceptance_policy_missing")
    return {
        "status": "pass" if configured and not blockers else "needs_review",
        "policy_configured": configured,
        "expected_mode_count": expected,
        "observed_mode_count": observed,
        "mode_count_complete": mode_count_complete,
        "allowed_imaginary_mode_count": allowed_imaginary,
        "imaginary_mode_tolerance_cm1": tolerance,
        "imaginary_mode_count": len(significant_imaginary),
        "imaginary_modes_cm1": significant_imaginary[:20],
        "imaginary_modes_within_policy": imaginary_within_policy,
        "blockers": blockers,
    }


def classify_vasp_convergence(
    *,
    task_type: str | None,
    incar: dict[str, str],
    oszicar_summary: JsonDict,
    outcar_summary: JsonDict,
) -> JsonDict:
    """Classify electronic and ionic convergence using task-appropriate evidence."""
    from servers.vasp_incar_profiles import float_or_none, normalize_incar_value, normalize_profile

    normalized_task = normalize_profile(task_type) if task_type else ""
    nsw = positive_int(incar.get("NSW"), default=-1)
    is_static = normalized_task in {"static", "single_point", "singlepoint"} or nsw == 0
    ibrion = normalize_incar_value(incar["IBRION"]) if "IBRION" in incar else None
    is_frequency = normalized_task in {"phonon", "frequency", "freq"} or ibrion in {
        "5",
        "6",
        "7",
        "8",
    }
    ediff = float_or_none(incar.get("EDIFF"))
    ionic_marker = bool(outcar_summary.get("reached_required_accuracy"))
    completed = bool(outcar_summary.get("completed"))
    if outcar_summary.get("truncated"):
        return {
            "status": "unknown",
            "mode": "incomplete_log",
            "reason": "OUTCAR was sampled; full evidence is required for qualification.",
        }
    if ionic_marker and completed and not outcar_summary.get("nelm_reached"):
        return {
            "status": "converged",
            "mode": "ionic_and_electronic",
            "criterion": "OUTCAR reached required accuracy marker",
            "thresholds": {"EDIFF": ediff, "EDIFFG": float_or_none(incar.get("EDIFFG"))},
            "evidence": {"outcar_completed": True, "reached_required_accuracy": True},
            "reason": "VASP emitted its required-accuracy completion marker.",
        }
    if bool(outcar_summary.get("nelm_reached")):
        return {
            "status": "not_converged",
            "mode": "electronic",
            "criterion": "electronic iteration limit or eigensolver failure",
            "thresholds": {"EDIFF": ediff},
            "evidence": {"nelm_reached": True},
            "reason": "OUTCAR reports that electronic convergence did not finish normally.",
        }
    if is_frequency:
        if completed:
            return {
                "status": "converged",
                "mode": "frequency_output",
                "criterion": "OUTCAR completed without electronic nonconvergence",
                "thresholds": {"EDIFF": ediff, "IBRION": ibrion, "NFREE": incar.get("NFREE")},
                "evidence": {
                    "outcar_completed": True,
                    "reached_required_accuracy": ionic_marker,
                    "nelm_reached": False,
                },
                "reason": "Frequency/phonon tasks do not emit the ionic relaxation accuracy marker; completion is assessed from the raw OUTCAR and electronic error markers.",
            }
        return {
            "status": "unknown",
            "mode": "frequency_output",
            "criterion": "OUTCAR completion marker is required for frequency qualification",
            "thresholds": {"EDIFF": ediff, "IBRION": ibrion, "NFREE": incar.get("NFREE")},
            "evidence": {"outcar_completed": completed, "nelm_reached": False},
            "reason": "Frequency output is incomplete or lacks the raw OUTCAR completion marker.",
        }
    if is_static and ediff is not None and ediff > 0:
        last_step = oszicar_summary.get("last_electronic_step")
        if isinstance(last_step, dict):
            delta_energy = float_or_none(str(last_step.get("delta_energy_ev")))
            delta_eigenvalue = float_or_none(str(last_step.get("delta_eigenvalue_ev")))
            evidence = {
                "outcar_completed": completed,
                "nelm_reached": False,
                "electronic_step_count": oszicar_summary.get("electronic_step_count"),
                "last_delta_energy_ev": delta_energy,
                "last_delta_eigenvalue_ev": delta_eigenvalue,
            }
            if (
                completed
                and delta_energy is not None
                and delta_eigenvalue is not None
                and abs(delta_energy) < ediff
                and abs(delta_eigenvalue) < ediff
            ):
                return {
                    "status": "converged",
                    "mode": "electronic_only",
                    "criterion": "both final OSZICAR electronic energy changes are below EDIFF",
                    "thresholds": {"EDIFF": ediff},
                    "evidence": evidence,
                    "reason": "Static task has no ionic relaxation; both final electronic changes satisfy EDIFF.",
                }
            return {
                "status": "unknown",
                "mode": "electronic_only",
                "criterion": "both final OSZICAR electronic energy changes must be below EDIFF",
                "thresholds": {"EDIFF": ediff},
                "evidence": evidence,
                "reason": "Available output does not prove the static electronic stopping criterion.",
            }
    return {
        "status": "unknown",
        "mode": "ionic" if not is_static else "electronic_only",
        "criterion": "task-specific convergence evidence",
        "thresholds": {"EDIFF": ediff, "EDIFFG": float_or_none(incar.get("EDIFFG"))},
        "evidence": {
            "outcar_completed": completed,
            "reached_required_accuracy": ionic_marker,
            "nelm_reached": bool(outcar_summary.get("nelm_reached")),
        },
        "reason": "Required task-specific convergence evidence is incomplete.",
    }
