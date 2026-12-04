"""Small, JSON-safe execution-stage response projection.

This is a response helper, not a persisted execution or evidence entity.  It keeps
operation progress, parsed output, scientific qualification, and claim release as
independent facts.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

STAGE_RESPONSE_VERSION = "chem_compute.stage_response.v1"

_SOURCE_MODES = {
    "preview",
    "dry_run",
    "fixture",
    "mock",
    "local.fake",
    "local.fake_runner",
    "real.local",
    "real.remote",
    "workbench.projection",
    "mcp.handler",
}
_SIMULATED_MODES = {"fixture", "mock", "local.fake", "local.fake_runner"}
_REAL_MODES = {"real.local", "real.remote"}
_BACKENDS = {
    "local",
    "remote",
    "remote.cluster",
    "remote.slurm",
    "ssh",
    "local.fake",
    "local.file",
    "local.process",
    "fixture",
    "mock",
    "slurm",
    "ssh.slurm",
    "pymatgen",
    "ase.emt",
    "chem.structure.local.builder",
    "chem.structure.poscar.parser",
    "vasp",
    "local.neb-review",
    "vaspkit",
    "gaussian",
    "md",
    "ml",
    "gromacs",
    "lammps",
}


def build_stage_response(
    *,
    source_mode: object = "unknown",
    backend: object = None,
    execution_requested: bool = False,
    execution_performed: bool = False,
    files_written: bool = False,
    process_started: bool = False,
    scheduler_accepted: bool = False,
    execution_completed: bool = False,
    output_collected: bool = False,
    output_parsed: bool = False,
    integrity_passed: bool = False,
    scientific_qualification_passed: bool = False,
    evidence_recorded: bool = False,
    claim_release_allowed: bool = False,
    qualification_ceiling: str | None = None,
    blockers: Iterable[object] = (),
    run_id: object = None,
    attempt_id: object = None,
    input_hash: object = None,
    output_hash: object = None,
    output_size_bytes: int | None = None,
    output_well_formed: bool | None = None,
    stage: str | None = None,
) -> dict[str, Any]:
    """Build a conservative stage response while preserving explicit old facts."""

    mode = _normalize_token(source_mode)
    reasons = _blockers(blockers)
    if mode not in _SOURCE_MODES:
        mode = "unknown"
        reasons.append("unknown_source_mode")
    backend_name = _optional_text(backend) if backend is not None else None
    backend_name = {
        "ase_emt": "ase.emt",
        "local.fake_runner": "local.fake",
    }.get(backend_name or "", backend_name)
    backend_unknown = backend_name is not None and backend_name not in _BACKENDS
    if backend_unknown:
        reasons.append("unknown_backend")

    simulated = mode in _SIMULATED_MODES
    preview = mode in {"preview", "dry_run"}
    execution_performed = bool(execution_performed)
    files_written = bool(files_written)
    process_started = bool(process_started)
    scheduler_accepted = bool(scheduler_accepted)
    execution_completed = bool(execution_completed)
    output_collected = bool(output_collected)
    output_parsed = bool(output_parsed)
    integrity_passed = bool(integrity_passed)
    scientific_qualification_passed = bool(scientific_qualification_passed)
    evidence_recorded = bool(evidence_recorded)
    claim_release_allowed = bool(claim_release_allowed)

    if preview:
        execution_performed = files_written = process_started = False
        scheduler_accepted = execution_completed = output_collected = False
        output_parsed = integrity_passed = scientific_qualification_passed = False
        evidence_recorded = claim_release_allowed = False
        reasons.append("preview_does_not_execute")
        stage = stage if stage in {"plan_created", "command_generated"} else "plan_created"

    if simulated:
        execution_performed = files_written = process_started = False
        scheduler_accepted = execution_completed = False

    if output_size_bytes is not None and output_size_bytes <= 0:
        output_parsed = integrity_passed = False
        scientific_qualification_passed = claim_release_allowed = False
        reasons.append("empty_output")
    if output_well_formed is False:
        output_parsed = integrity_passed = False
        scientific_qualification_passed = claim_release_allowed = False
        reasons.append("malformed_output")
    if output_parsed and not output_collected:
        output_parsed = integrity_passed = scientific_qualification_passed = False
        claim_release_allowed = False
        reasons.append("output_not_collected")
    if output_parsed and not integrity_passed:
        scientific_qualification_passed = claim_release_allowed = False
    if scientific_qualification_passed and not (
        execution_completed and output_collected and output_parsed and integrity_passed
    ):
        scientific_qualification_passed = claim_release_allowed = False
        reasons.append("scientific_prerequisites_incomplete")
    if simulated:
        scientific_qualification_passed = claim_release_allowed = False
        reasons.append("simulated_evidence_only")
    if mode not in _REAL_MODES:
        scientific_qualification_passed = False
        claim_release_allowed = False
    if backend_unknown:
        scientific_qualification_passed = claim_release_allowed = False
    if not scientific_qualification_passed:
        claim_release_allowed = False
    if claim_release_allowed and not evidence_recorded:
        claim_release_allowed = False
        reasons.append("evidence_receipt_missing")
    if claim_release_allowed and not (
        execution_performed
        and execution_completed
        and process_started
        and output_collected
        and output_parsed
        and integrity_passed
        and scientific_qualification_passed
    ):
        claim_release_allowed = False
        reasons.append("claim_prerequisites_incomplete")
    lineage = (run_id, attempt_id, input_hash, output_hash)
    if claim_release_allowed and any(
        not isinstance(item, str) or not item.strip() for item in lineage
    ):
        claim_release_allowed = False
        reasons.append("claim_lineage_incomplete")

    if stage is None:
        if claim_release_allowed:
            stage = "claim_release_allowed"
        elif evidence_recorded:
            stage = "evidence_recorded"
        elif scientific_qualification_passed:
            stage = "scientific_qualification_passed"
        elif integrity_passed:
            stage = "integrity_passed"
        elif output_parsed:
            stage = "output_parsed"
        elif output_collected:
            stage = "output_collected"
        elif execution_completed:
            stage = "execution_completed"
        elif process_started:
            stage = "process_started"
        elif scheduler_accepted:
            stage = "scheduler_accepted"
        elif execution_performed or files_written:
            stage = "execution_performed"
        elif execution_requested:
            stage = "execution_requested"
        else:
            stage = "request_received"

    if preview:
        ceiling = "dry_run"
    elif simulated:
        ceiling = "fixture_only"
    elif mode == "unknown" or backend_unknown:
        ceiling = "not_qualified"
    elif mode in _REAL_MODES and claim_release_allowed:
        ceiling = qualification_ceiling or "claim_release"
    elif mode in _REAL_MODES and scientific_qualification_passed:
        ceiling = qualification_ceiling or "scientific_qualification"
    elif mode in _REAL_MODES and (output_parsed or integrity_passed):
        ceiling = "engineering_validation"
    else:
        ceiling = "not_qualified"

    return {
        "stage_response_version": STAGE_RESPONSE_VERSION,
        "stage": stage,
        "source_mode": mode,
        "backend": backend_name,
        "execution_requested": bool(execution_requested),
        "execution_performed": execution_performed,
        "files_written": files_written,
        "process_started": process_started,
        "scheduler_accepted": scheduler_accepted,
        "execution_completed": execution_completed,
        "output_collected": output_collected,
        "output_parsed": output_parsed,
        "integrity_passed": integrity_passed,
        "scientific_qualification_passed": scientific_qualification_passed,
        "evidence_recorded": evidence_recorded,
        "claim_release_allowed": claim_release_allowed,
        "qualification_ceiling": ceiling,
        "blockers": list(dict.fromkeys(reasons)),
        "run_id": _optional_text(run_id),
        "attempt_id": _optional_text(attempt_id),
        "input_hash": _optional_text(input_hash),
        "output_hash": _optional_text(output_hash),
    }


def stage_response_from_payload(
    payload: object,
    *,
    default_source_mode: str = "unknown",
) -> dict[str, Any]:
    """Project an existing response into the shared stage schema conservatively."""

    values = payload if isinstance(payload, Mapping) else {}
    nested = values.get("stage_response")
    source = nested if isinstance(nested, Mapping) else values
    source_mode = source.get("source_mode")
    if source_mode is None and str(source.get("status") or "").strip().lower() in {
        "preview",
        "dry_run",
        "dry-run",
    }:
        source_mode = str(source.get("status")).strip().lower()
    blockers = source.get("blockers")
    blocker_values = list(blockers) if isinstance(blockers, (list, tuple)) else []
    for key in ("parser_blockers", "integrity_blockers"):
        additional = source.get(key)
        if isinstance(additional, list):
            blocker_values.extend(additional)
    size = source.get("output_size_bytes")
    well_formed = source.get("output_well_formed")
    ceiling = source.get("qualification_ceiling")
    stage = source.get("stage")
    return build_stage_response(
        source_mode=source_mode or default_source_mode,
        backend=source.get("backend"),
        execution_requested=(
            source.get("execution_requested") is True or source.get("execute_requested") is True
        ),
        execution_performed=source.get("execution_performed") is True,
        files_written=source.get("files_written") is True,
        process_started=source.get("process_started") is True,
        scheduler_accepted=source.get("scheduler_accepted") is True,
        execution_completed=source.get("execution_completed") is True,
        output_collected=source.get("output_collected") is True,
        output_parsed=source.get("output_parsed") is True,
        integrity_passed=source.get("integrity_passed") is True,
        scientific_qualification_passed=(source.get("scientific_qualification_passed") is True),
        evidence_recorded=source.get("evidence_recorded") is True,
        claim_release_allowed=source.get("claim_release_allowed") is True,
        qualification_ceiling=ceiling if isinstance(ceiling, str) else None,
        blockers=blocker_values,
        run_id=source.get("run_id"),
        attempt_id=source.get("attempt_id"),
        input_hash=source.get("input_hash"),
        output_hash=source.get("output_hash"),
        output_size_bytes=size if isinstance(size, int) else None,
        output_well_formed=well_formed if isinstance(well_formed, bool) else None,
        stage=stage if isinstance(stage, str) else None,
    )


def _normalize_token(value: object) -> str:
    if not isinstance(value, str):
        return "unknown"
    token = value.strip().lower().replace("_", ".").replace("-", ".")
    aliases = {
        "real.local": "real.local",
        "real.remote": "real.remote",
        "dry.run": "dry_run",
        "local.fake.runner": "local.fake",
    }
    return aliases.get(token, token)


def _blockers(values: Iterable[object]) -> list[str]:
    return [value.strip() for value in values if isinstance(value, str) and value.strip()]


def _optional_text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


__all__ = ["STAGE_RESPONSE_VERSION", "build_stage_response", "stage_response_from_payload"]
