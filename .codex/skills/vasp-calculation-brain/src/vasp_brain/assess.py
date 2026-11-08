"""Three-layer assessment of returned execution evidence."""

from __future__ import annotations

from typing import Any

from .model import Assessment, RunFeedback


def assess_run_feedback(feedback: RunFeedback | dict[str, Any]) -> Assessment:
    if isinstance(feedback, dict):
        feedback = RunFeedback.from_dict(feedback)
    execution_data = dict(feedback.execution)
    status = str(execution_data.get("status", "unknown"))
    exit_code = execution_data.get("exit_code")
    missing = list(feedback.files.get("missing", [])) if isinstance(feedback.files, dict) else []
    execution_status = "completed" if status in {"finished", "completed", "success"} and exit_code in {None, 0} else ("failed" if status in {"failed", "error"} or exit_code not in {None, 0} else "unknown")
    execution = {"status": execution_status, "confidence": "high" if status != "unknown" else "low", "missing_files": missing}
    observations = feedback.observations if isinstance(feedback.observations, dict) else {}
    outcar = observations.get("outcar", observations)
    electronic = outcar.get("electronic", {})
    ionic = outcar.get("ionic", {})
    diagnostics = list(feedback.diagnostics)
    diagnostics.extend(outcar.get("diagnostics", []))
    electronic_status = electronic.get("final_status", "unknown") if isinstance(electronic, dict) else "unknown"
    if electronic_status not in {"converged", "not_converged", "unknown"}:
        electronic_status = "unknown"
    force_last = ionic.get("last", {}) if isinstance(ionic, dict) else {}
    ionic_status = "observed" if force_last else "unknown"
    numerical = {"electronic": electronic_status, "ionic": ionic_status, "energy_comparable": "unknown"}
    physical = {"model_adequacy": "unknown", "magnetic_state": "not_checked", "structure_stability": "unknown"}
    findings = []
    for diagnostic in diagnostics:
        if isinstance(diagnostic, dict):
            findings.append({**diagnostic, "status": diagnostic.get("status", "confirmed")})
    next_actions: list[dict[str, Any]] = []
    blockers = list(feedback.files.get("missing", [])) if isinstance(feedback.files, dict) else []
    if electronic_status != "converged":
        next_actions.append({"action": "return electronic residuals and interpreted NELM/EDIFF settings", "reason": "electronic convergence is not established"})
    if missing:
        blockers.extend(f"missing output: {item}" for item in missing)
    return Assessment(run_id=feedback.run_id, execution=execution, numerical=numerical, physical=physical, findings=findings, next_actions=next_actions, blocking_unknowns=blockers)
