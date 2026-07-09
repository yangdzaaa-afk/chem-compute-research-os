from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

_OPTIONAL_PROGRAMS = ("vasp", "gaussian", "md", "ml")
_PARTICIPATED = "已参与"
_NOT_PARTICIPATED = "未参与"


def build_projection_surface_from_dry_run_payload(
    receipt_payload: Mapping[str, object],
) -> dict[str, Any]:
    """Build read-only user-facing projection DTOs from a dry-run receipt."""
    schema_version = _string_field(receipt_payload, "schema_version")
    if schema_version != "chem_compute.cli.campaign_dry_run.v1":
        raise ValueError("receipt must use schema_version chem_compute.cli.campaign_dry_run.v1")

    campaign_id = _string_field(receipt_payload, "campaign_id")
    hypothesis = _object_field(receipt_payload, "hypothesis")
    engine = _object_field(receipt_payload, "engine")
    task = _object_field(receipt_payload, "task")
    evidence = _object_field(receipt_payload, "evidence")
    claim = _object_field(receipt_payload, "claim")

    title = _string_field(hypothesis, "text")
    family = _string_field(engine, "family")
    task_id = _string_field(task, "task_id")
    evidence_id = _string_field(evidence, "evidence_id")
    evidence_level = _string_field(evidence, "level")
    claim_eligibility = _string_field(evidence, "claim_eligibility")
    claim_id = _string_field(claim, "claim_id")
    claim_state = _string_field(claim, "state")
    selected_programs = [family]
    optional_module_status = _optional_module_status(selected_programs)
    authoritative_refs = [
        {"id": campaign_id, "type": "campaign"},
        {"id": task_id, "type": "calculation_task"},
        {"id": evidence_id, "type": "evidence_record"},
        {"id": claim_id, "type": "claim"},
    ]
    mission_projection = {
        "mission_id": campaign_id,
        "title": title,
        "state": "projection_served",
        "current_phase": "dry_run_report",
        "selected_programs": selected_programs,
        "blocked_reasons": [],
        "next_actions": [
            "Use this dry-run projection for engineering review only.",
            (
                "Collect stronger evidence and review decisions before any accepted "
                "or external claim."
            ),
        ],
        "qualification_ceiling": claim_eligibility,
        "authoritative_refs": authoritative_refs,
    }
    report_projection = {
        "report_id": f"report.{campaign_id}.dry_run",
        "report_level": "dry_run",
        "claim_state": claim_state,
        "evidence_level_summary": [
            f"{evidence_level} evidence; claim eligibility ceiling: {claim_eligibility}"
        ],
        "limitations": _string_list(evidence.get("limitations"))
        + _string_list(claim.get("limitations")),
        "optional_module_status": optional_module_status,
        "authoritative_refs": authoritative_refs,
    }
    return {
        "schema_version": "chem_compute.ops.projection_surface.v1",
        "mission_projection": mission_projection,
        "node_projections": _node_projections(
            receipt_payload,
            optional_module_status,
            family,
        ),
        "report_projection": report_projection,
        "optional_module_status": optional_module_status,
        "result_wording": _result_wording(evidence_level),
        "negative_result_template": _negative_result_template(authoritative_refs),
        "api_projection": _api_projection(),
    }


def _node_projections(
    receipt_payload: Mapping[str, object],
    optional_module_status: Mapping[str, str],
    selected_program: str,
) -> list[dict[str, Any]]:
    workflow = _object_field(receipt_payload, "workflow")
    nodes = _object_sequence(workflow.get("nodes"))
    gate_summary = _gate_summary(receipt_payload.get("validation_gate"))
    artifact_refs = _ref_sequence(_object_field(receipt_payload, "evidence").get("artifact_refs"))
    if not nodes:
        task = _object_field(receipt_payload, "task")
        nodes = [
            {
                "node_id": _string_field(task, "task_id"),
                "ref": {
                    "id": _string_field(task, "task_id"),
                    "type": "calculation_task",
                },
            }
        ]
    projections: list[dict[str, Any]] = []
    for node in nodes:
        ref = _object_field(node, "ref")
        projections.append(
            {
                "node_id": _string_field(node, "node_id"),
                "node_type": _node_type(ref),
                "state": "validated",
                "capability_ref": ref,
                "optional_participant_status": optional_module_status.get(
                    selected_program, _NOT_PARTICIPATED
                ),
                "gate_summary": gate_summary,
                "artifact_refs": artifact_refs,
                "failure_ref": None,
            }
        )
    return projections


def _optional_module_status(selected_programs: Sequence[str]) -> dict[str, str]:
    selected = set(selected_programs)
    return {
        program: _PARTICIPATED if program in selected else _NOT_PARTICIPATED
        for program in _OPTIONAL_PROGRAMS
    }


def _result_wording(evidence_level: str) -> dict[str, object]:
    recommended = (
        "Dry-run preview completed for engineering review."
        if evidence_level == "dry_run"
        else "Projection served with explicit qualification limits."
    )
    return {
        "level": evidence_level,
        "recommended_wording": recommended,
        "forbidden_wording": [
            "calculation succeeded",
            "accepted",
            "scientific conclusion",
            "externally released",
        ],
        "claim_ceiling_explanation": (
            "Projection wording is not claim authority; accepted or external language "
            "requires review or release decisions."
        ),
    }


def _negative_result_template(
    authoritative_refs: Sequence[Mapping[str, str]],
) -> dict[str, object]:
    return {
        "negative_result_kind": "insufficient_evidence",
        "what_is_still_usable": [
            "Dry-run receipt, gate refs, and provenance refs remain usable for engineering triage."
        ],
        "what_is_forbidden_to_claim": [
            (
                "Do not claim accepted or externally released scientific conclusions "
                "from this dry-run projection."
            )
        ],
        "next_actions": [
            "Attach failure, recovery, and review refs before publishing a negative result."
        ],
        "authoritative_refs": [dict(ref) for ref in authoritative_refs],
    }


def _api_projection() -> dict[str, object]:
    return {
        "mission_status_endpoint": "GET /missions/:id",
        "report_endpoint": "GET /reports/:id",
        "capability_endpoint": "GET /capabilities",
        "side_effects": {
            "authoritative_state_write": False,
            "runner_dispatch": False,
            "claim_release": False,
        },
    }


def _gate_summary(value: object) -> dict[str, object]:
    gate = _object_value(value, "validation_gate")
    return {
        "gate_id": _string_field(gate, "gate_id"),
        "status": _string_field(gate, "status"),
        "message": _string_field(gate, "message"),
        "evidence_refs": _string_list(gate.get("evidence_refs")),
    }


def _node_type(ref: Mapping[str, object]) -> str:
    ref_type = _string_field(ref, "type")
    if ref_type == "calculation_task":
        return "compute"
    return ref_type


def _object_field(payload: Mapping[str, object], field: str) -> Mapping[str, object]:
    return _object_value(payload.get(field), field)


def _object_value(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be a JSON object")
    return value


def _object_sequence(value: object) -> list[Mapping[str, object]]:
    if value is None:
        return []
    if not isinstance(value, Sequence) or isinstance(value, str):
        raise ValueError("workflow.nodes must be a list")
    return [_object_value(item, "workflow.nodes[]") for item in value]


def _ref_sequence(value: object) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []
    for item in _object_sequence(value):
        refs.append({"id": _string_field(item, "id"), "type": _string_field(item, "type")})
    return refs


def _string_field(payload: Mapping[str, object], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _string_list(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, Sequence) or isinstance(value, str):
        raise ValueError("expected a list of strings")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError("expected a list of strings")
        result.append(item)
    return result
