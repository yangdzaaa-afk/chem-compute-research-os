"""Wall-time sizing and ionic force-history review from measured evidence.

Real sessions repeatedly chose 4 h / 8 h / 12 h limits without measuring the
cost of one electronic step, then timed out before the first ionic step or a
few steps short of convergence.  Other runs kept waiting while the maximum
active force oscillated for many steps.  These helpers turn measured numbers
into an explicit sizing statement and pause recommendation.  They do not
submit, cancel or retry anything, and they never widen the user's authorized
resource limits.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any

# VASP prints fixed-width fields; large values can lose the separating blank.
NUM = r"([-+0-9.Ee*]+)"
LOOP_PATTERN = re.compile(r"LOOP:\s*cpu time\s*" + NUM + r"\s*:\s*real time\s*" + NUM)
LOOP_PLUS_PATTERN = re.compile(r"LOOP\+:\s*cpu time\s*" + NUM + r"\s*:\s*real time\s*" + NUM)


def _num(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def measure_outcar_timing(path: str | Path) -> dict[str, Any]:
    """Stream OUTCAR LOOP (electronic) and LOOP+ (ionic) real times, split per ionic step."""
    steps: list[dict[str, Any]] = []
    current: list[float] = []
    current_count = 0
    unparsed = 0
    with Path(path).open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            m = LOOP_PATTERN.search(line)
            if m:
                current_count += 1
                value = _num(m.group(2))
                if value is None:
                    unparsed += 1
                else:
                    current.append(value)
                continue
            m = LOOP_PLUS_PATTERN.search(line)
            if m:
                ionic_real = _num(m.group(2))
                if ionic_real is None:
                    unparsed += 1
                steps.append({"electronic_steps": current_count, "electronic_seconds": sum(current), "ionic_seconds": ionic_real})
                current, current_count = [], 0
    all_loop_seconds = [s["electronic_seconds"] for s in steps] + [sum(current)]
    all_loop_count = sum(s["electronic_steps"] for s in steps) + current_count
    later = steps[1:]
    later_ionic = [s["ionic_seconds"] for s in later if s["ionic_seconds"] is not None]
    later_electronic = [s["electronic_steps"] for s in later]
    per_step_cost = (sum(all_loop_seconds) / max(all_loop_count - unparsed, 1)) if all_loop_count else None
    overhead = []
    for s in steps:
        if s["ionic_seconds"] is not None and s["electronic_steps"]:
            overhead.append(max(s["ionic_seconds"] - s["electronic_seconds"], 0.0))
    return {
        "electronic_steps": all_loop_count,
        "seconds_per_electronic_step": per_step_cost,
        "completed_ionic_steps": len(steps),
        "first_scf_steps": steps[0]["electronic_steps"] if steps else None,
        "first_scf_lower_bound": current_count if not steps else None,
        "electronic_steps_per_later_ionic_step": (sum(later_electronic) / len(later_electronic)) if later_electronic else None,
        "seconds_per_later_ionic_step": (sum(later_ionic) / len(later_ionic)) if later_ionic else None,
        "seconds_per_ionic_step": (sum(s["ionic_seconds"] for s in steps if s["ionic_seconds"] is not None) / len(steps)) if steps else None,
        "per_ionic_overhead_seconds": (sum(overhead) / len(overhead)) if overhead else None,
        "partial_step_electronic_steps": current_count if steps else None,
        "unparsed_time_fields": unparsed,
    }


def estimate_walltime(*, seconds_per_electronic_step: float, expected_ionic_steps: int,
                      electronic_steps_per_ionic: float, first_scf_steps: float | None = None,
                      completed_ionic_steps: int = 0, margin: float = 1.5,
                      per_ionic_overhead_seconds: float = 0.0, seconds_per_ionic_step: float | None = None,
                      requested_hours: float | None = None, measured_on_physical_cores: int | None = None,
                      target_physical_cores: int | None = None, site_max_hours: float | None = None,
                      authorized_max_hours: float | None = None) -> dict[str, Any]:
    """Size a wall-time limit from measured step cost.

    ``expected_ionic_steps`` is the TOTAL for the relaxation; ``completed_ionic_steps``
    is how many of them this same job lineage has already finished (0 for a fresh
    job sized from a pilot).  Measured cost must come from the same system and
    method.  Physical-core scaling is a labelled linear approximation;
    hyperthreads are not physical cores.
    """
    values = [seconds_per_electronic_step, electronic_steps_per_ionic, margin]
    if not all(math.isfinite(v) for v in values) or seconds_per_electronic_step <= 0 or electronic_steps_per_ionic <= 0 or margin < 1 or expected_ionic_steps < 0:
        raise ValueError("step cost and steps per ionic step must be positive and finite; margin >= 1; expected steps >= 0")
    for name, cores in (("measured", measured_on_physical_cores), ("target", target_physical_cores)):
        if cores is not None and cores <= 0:
            raise ValueError(f"{name} physical cores must be positive")
    findings: list[dict[str, Any]] = []
    scale = 1.0
    scaling_note = None
    if measured_on_physical_cores and target_physical_cores:
        if measured_on_physical_cores != target_physical_cores:
            scale = measured_on_physical_cores / target_physical_cores
            scaling_note = f"step cost scaled by {measured_on_physical_cores}/{target_physical_cores} physical cores (linear approximation; re-measure on the target node)"
    elif measured_on_physical_cores or target_physical_cores:
        findings.append({"code": "CORE_SCALING_INCOMPLETE", "severity": "warning",
                         "message": "Only one of measured/target physical cores was given; no scaling applied."})
    cost = seconds_per_electronic_step * scale
    remaining_ionic = max(expected_ionic_steps - completed_ionic_steps, 0)
    if remaining_ionic == 0:
        findings.append({"code": "STEP_BUDGET_EXHAUSTED", "severity": "warning",
                         "message": "Completed steps already reach the expected total; re-estimate the steps still needed from the force history."})
    first_used = first_scf_steps if (first_scf_steps is not None and completed_ionic_steps == 0 and remaining_ionic > 0) else 0.0
    if first_scf_steps is not None and not first_used:
        findings.append({"code": "FIRST_SCF_NOT_APPLIED", "severity": "info",
                         "message": "first_scf_steps ignored: this lineage already completed ionic steps (or none remain)."})
    later_steps = max(remaining_ionic - (1 if first_used else 0), 0)
    electronic_seconds = (first_used + later_steps * electronic_steps_per_ionic) * cost
    overhead_seconds = (later_steps + (1 if first_used else 0)) * per_ionic_overhead_seconds * scale
    by_electronic = electronic_seconds + overhead_seconds
    by_ionic = None
    if seconds_per_ionic_step:
        by_ionic = (later_steps * seconds_per_ionic_step + first_used * seconds_per_electronic_step) * scale
    seconds = max(by_electronic, by_ionic or 0.0)
    hours_central = seconds / 3600.0
    hours_recommended = math.ceil(hours_central * margin * 2) / 2 if hours_central else 0.0
    status = "sized"
    ceilings = [h for h in (site_max_hours, authorized_max_hours) if h is not None]
    ceiling = min(ceilings) if ceilings else None
    if requested_hours is not None:
        if ceiling is not None and requested_hours > ceiling:
            status = "insufficient"
            findings.append({"code": "REQUEST_ABOVE_LIMIT", "severity": "error",
                             "message": "Requested hours exceed the site or user-authorized limit.", "requested_hours": requested_hours, "limit_hours": ceiling})
        elif requested_hours < hours_central:
            status = "insufficient"
            findings.append({"code": "WALLTIME_BELOW_ESTIMATE", "severity": "error",
                             "message": "Requested limit is shorter than the central estimate; the run is expected to time out.",
                             "requested_hours": requested_hours, "central_hours": round(hours_central, 2)})
        elif requested_hours < hours_central * margin:
            status = "tight"
            findings.append({"code": "WALLTIME_WITHOUT_MARGIN", "severity": "warning",
                             "message": "Requested limit covers the central estimate but not the safety margin.",
                             "requested_hours": requested_hours, "recommended_hours": hours_recommended})
    if ceiling is not None and hours_recommended > ceiling:
        findings.append({"code": "ESTIMATE_EXCEEDS_LIMIT", "severity": "warning",
                         "message": "Recommended time exceeds the site or user-authorized limit: one job cannot finish. Plan restart files (LWAVE/LCHARG) and a declared bounded continuation chain within the authorized attempt budget, or more physical cores; a chain beyond the authorized budget is a scope question for the user.",
                         "limit_hours": ceiling, "recommended_hours": hours_recommended,
                         "links_needed": math.ceil(hours_recommended / ceiling) if ceiling else None})
        if requested_hours is not None and abs(requested_hours - ceiling) < 1e-9:
            status = "chain_required"
            findings = [f for f in findings if f["code"] != "WALLTIME_BELOW_ESTIMATE"]
        elif status == "sized":
            status = "tight"
    if not first_scf_steps and completed_ionic_steps == 0:
        findings.append({"code": "FIRST_SCF_UNMEASURED", "severity": "warning",
                         "message": "A cold-start first SCF often needs several times the later per-ionic electronic steps; measure it with a pilot or state the assumption."})
    return {
        "status": status,
        "findings": findings,
        "inputs": {"seconds_per_electronic_step_used": round(cost, 2), "expected_ionic_steps_total": expected_ionic_steps,
                   "completed_ionic_steps": completed_ionic_steps, "remaining_ionic_steps": remaining_ionic,
                   "electronic_steps_per_ionic": electronic_steps_per_ionic, "first_scf_steps_used": first_used,
                   "per_ionic_overhead_seconds": per_ionic_overhead_seconds, "seconds_per_ionic_step": seconds_per_ionic_step,
                   "margin": margin},
        "scaling_note": scaling_note,
        "central_hours": round(hours_central, 2),
        "recommended_hours": hours_recommended,
        "policy": "Healthy but short of time: propose (or, inside an existing bounded recovery authorization, submit) one longer continuation within the user's resource limits. Never exceed authorized limits or the attempt budget without asking.",
    }


def review_force_history(force_max: Sequence[float], *, target: float, window: int = 6,
                         oscillation_reversals: int = 3, min_relative_swing: float = 0.2,
                         progress_ratio: float = 0.8, spike_ratio: float = 1.5) -> dict[str, Any]:
    """Classify an active max-force history; returns a pause recommendation, not an action.

    ``force_max`` must be active-atom maxima in eV/A per completed ionic step.
    Ordinary optimizer noise on a converging trajectory is not oscillation: a
    reversal counts only when the swing exceeds ``min_relative_swing`` of the
    value, and oscillation needs no net progress across the window.
    """
    if not math.isfinite(target) or target <= 0:
        raise ValueError("target must be a positive finite force")
    values = [float(x) for x in force_max]
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("forces must be finite and non-negative")
    findings: list[dict[str, Any]] = []
    if not values:
        return {"status": "no_ionic_steps", "findings": [], "recommendation": "No completed ionic step: review SCF evidence instead."}
    last = values[-1]
    if last <= target:
        return {"status": "below_target", "findings": [], "last": last, "steps": len(values),
                "recommendation": "Below the force target; still check SCF, ionic stop marker, identity and constraints before acceptance."}
    recent = values[-window:]
    deltas = [b - a for a, b in pairwise(recent)]
    big = [d for d, (a, b) in zip(deltas, pairwise(recent), strict=True) if abs(d) > min_relative_swing * max(a, b)]
    reversals = sum(1 for a, b in pairwise(big) if a * b < 0)
    no_progress = len(recent) >= 4 and recent[-1] >= progress_ratio * recent[0]
    if len(recent) >= 4 and reversals >= oscillation_reversals and no_progress:
        findings.append({"code": "FORCE_OSCILLATION", "severity": "error",
                         "message": "Maximum active force alternates up and down with large swings and no net progress.",
                         "reversals": reversals, "recent": [round(x, 4) for x in recent]})
    best_before = min(values[:-1]) if len(values) > 1 else None
    if best_before is not None and last > spike_ratio * best_before and last > 2 * target:
        persistent = len(values) >= 3 and values[-2] > spike_ratio * min(values[:-2])
        findings.append({"code": "FORCE_SPIKE", "severity": "error" if persistent else "warning",
                         "message": "Current maximum force is far above the best value already reached" + (" for two or more steps." if persistent else "; a single step can be a trial/corrector step, recheck next step."),
                         "best_A": round(best_before, 4), "current_A": round(last, 4)})
    if len(values) >= window:
        before = min(values[: len(values) - window + 1])
        reduction = 1 - min(recent) / before if before > 0 else 0.0
        monotone = all(d < 0 for d in deltas)
        if reduction < 0.1 and not monotone:
            findings.append({"code": "FORCE_STALLED", "severity": "warning",
                             "message": f"Less than 10% force reduction over the last {window} ionic steps.",
                             "recent_min_A": round(min(recent), 4), "reduction": round(reduction, 3)})
        elif monotone and reduction < 0.3:
            rate = (recent[-1] / recent[0]) ** (1 / max(len(recent) - 1, 1))
            projected = math.ceil(math.log(target / last) / math.log(rate)) if 0 < rate < 1 else None
            findings.append({"code": "FORCE_SLOW", "severity": "info",
                             "message": "Forces fall every step but slowly; size remaining time from the projected steps.",
                             "per_step_ratio": round(rate, 3), "projected_steps_to_target": projected})
    if len(values) >= 3 and min(values) > 20 * target:
        findings.append({"code": "FORCE_FAR_FROM_TARGET", "severity": "warning",
                         "message": "All steps remain more than 20x above the target; check the starting geometry (close contacts, wrong site) before buying more time.",
                         "min_A": round(min(values), 4), "target_A": target})
    severities = {f["severity"] for f in findings}
    status = "pause_and_diagnose" if "error" in severities else ("requires_review" if "warning" in severities else "progressing")
    recommendation = {
        "pause_and_diagnose": "Report to the user now. Identify the max-force atom per step, check SCF per step, geometry contacts and optimizer settings (IBRION/POTIM) before extending time. Stop/cancel only under an authorized stop rule.",
        "requires_review": "Report the trend at the next update; inspect the max-force atoms before requesting more time.",
        "progressing": "No oscillation, spike or stall detected; size remaining time from measured step cost.",
    }[status]
    return {"status": status, "findings": findings, "last": last, "steps": len(values), "recommendation": recommendation}
