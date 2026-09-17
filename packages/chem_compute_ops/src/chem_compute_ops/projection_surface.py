from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

_OPTIONAL_PROGRAMS = ("vasp", "gaussian", "md", "ml")
_PARTICIPATED = "已参与"
_NOT_PARTICIPATED = "未参与"
_ENGINEERING_ONLY_ELIGIBILITY = {"background_only", "engineering_validation"}
_RELEASE_DECISION_FIELDS = (
    "approval_decision_ref",
    "review_decision_ref",
    "release_decision_state",
    "external_release_authorization_ref",
)
_NEGATIVE_RESULT_PACKAGE_FIELDS = (
    "negative_result_package_id",
    "trigger_ref",
    "negative_result_kind",
    "artifact_refs",
    "failure_refs",
    "recovery_proposal_refs",
    "what_is_still_usable",
    "what_is_forbidden_to_claim",
)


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
    result_wording = _result_wording(evidence_level)
    negative_result_template = _negative_result_template(authoritative_refs)
    negative_result_surface = build_negative_result_surface_from_dry_run_payload(
        receipt_payload,
        authoritative_refs,
    )
    final_report_projection = _build_final_report_projection_from_dry_run_payload(
        receipt_payload=receipt_payload,
        report_projection=report_projection,
        result_wording=result_wording,
        negative_result_surface=negative_result_surface,
    )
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
        "result_wording": result_wording,
        "negative_result_template": negative_result_template,
        "negative_result_surface": negative_result_surface,
        "final_report_projection": final_report_projection,
        "projection_gap_audit": build_projection_gap_audit(
            receipt_payload=receipt_payload,
            report_projection=report_projection,
            result_wording=result_wording,
            negative_result_surface=negative_result_surface,
            optional_module_status=optional_module_status,
        ),
        "api_projection": _api_projection(),
    }


def _build_final_report_projection_from_dry_run_payload(
    *,
    receipt_payload: Mapping[str, object],
    report_projection: Mapping[str, object],
    result_wording: Mapping[str, object],
    negative_result_surface: Mapping[str, object],
) -> dict[str, object]:
    """Build final-report preview metadata without publishing or upgrading claims."""
    campaign_id = _string_field(receipt_payload, "campaign_id")
    evidence = _object_field(receipt_payload, "evidence")
    claim = _object_field(receipt_payload, "claim")
    evidence_level = _string_field(evidence, "level")
    claim_eligibility = _string_field(evidence, "claim_eligibility")
    prohibited_phrase_guard = _prohibited_phrase_guard(
        claim=claim,
        evidence=evidence,
        result_wording=result_wording,
    )
    return {
        "schema_version": "chem_compute.ops.final_report_projection.v1",
        "report_id": f"report.{campaign_id}.final_projection",
        "report_publication_allowed": False,
        "result_wording_level": evidence_level,
        "claim_eligibility_ceiling": claim_eligibility,
        "source_citations": _source_citations(evidence),
        "authoritative_refs": _ref_sequence(report_projection.get("authoritative_refs")),
        "prohibited_phrase_guard": prohibited_phrase_guard,
        "allowed_report_sections": [
            "engineering_summary",
            "evidence_summary",
            "limitations",
            "negative_result_status",
            "next_actions",
        ],
        "forbidden_report_sections": [
            "accepted_result",
            "scientific_conclusion",
            "external_release_statement",
        ],
        "negative_result_ref": _string_field(
            negative_result_surface,
            "negative_result_package_id",
        ),
        "claim_release_performed": False,
    }


def build_projection_gap_audit(
    *,
    receipt_payload: Mapping[str, object],
    report_projection: Mapping[str, object],
    result_wording: Mapping[str, object],
    negative_result_surface: Mapping[str, object],
    optional_module_status: Mapping[str, str],
) -> dict[str, Any]:
    """Map a read-only projection to result, release, and negative-result gaps."""
    evidence = _object_field(receipt_payload, "evidence")
    claim = _object_field(receipt_payload, "claim")
    report_level = _string_field(report_projection, "report_level")
    evidence_level = _string_field(evidence, "level")
    claim_eligibility = _string_field(evidence, "claim_eligibility")
    claim_state = _string_field(claim, "state")
    release_decision_payload = _release_decision_payload(receipt_payload)
    release_decision_gaps = _release_decision_gaps(receipt_payload)
    negative_result_path_gaps = _negative_result_path_gaps(negative_result_surface)
    return {
        "schema_version": "chem_compute.ops.projection_gap_audit.v1",
        "current_mapping": {
            "report_type": _report_type(report_level),
            "result_state": _result_state(report_level, claim_eligibility, claim_state),
            "evidence_level": evidence_level,
            "claim_eligibility_ceiling": claim_eligibility,
            "claim_state": claim_state,
            "release_decision": _release_decision_status(
                claim_eligibility,
                claim_state,
                release_decision_gaps,
                release_decision_payload,
            ),
        },
        "knowledge_mapping": _knowledge_mapping(receipt_payload),
        "overclaim_risks": _overclaim_risks(
            report_level=report_level,
            claim_eligibility=claim_eligibility,
            claim_state=claim_state,
            release_decision_gaps=release_decision_gaps,
            optional_module_status=optional_module_status,
            result_wording=result_wording,
        ),
        "release_decision_gaps": release_decision_gaps,
        "negative_result_structure": _negative_result_structure(negative_result_surface),
        "negative_result_path_gaps": negative_result_path_gaps,
        "safe_automatic_actions": [
            "blocked_report",
            "dry_run_report",
            "engineering_validation_report",
            "negative_result_report",
        ],
        "requires_human_review_for": [
            "internal_scientific_report",
            "external_release_packet",
        ],
    }


def build_negative_result_surface_from_dry_run_payload(
    receipt_payload: Mapping[str, object],
    authoritative_refs: Sequence[Mapping[str, str]],
) -> dict[str, object]:
    """Build a reportable negative-result surface without releasing claims."""
    campaign_id = _string_field(receipt_payload, "campaign_id")
    task = _object_field(receipt_payload, "task")
    evidence = _object_field(receipt_payload, "evidence")
    claim = _object_field(receipt_payload, "claim")
    release_decision = _release_decision_payload(receipt_payload)
    classification = _negative_result_classification(receipt_payload, release_decision)
    trigger_id = (
        _string_field(task, "task_id")
        if classification["negative_result_class"] == "failed"
        else _string_field(claim, "claim_id")
    )
    trigger_type = "calculation_task" if classification["negative_result_class"] == "failed" else "claim"
    evidence_refs = [{"id": _string_field(evidence, "evidence_id"), "type": "evidence_record"}]
    artifact_refs = _ref_sequence(evidence.get("artifact_refs"))
    failure_refs = _ref_sequence(receipt_payload.get("failure_refs"))
    recovery_proposal_refs = _ref_sequence(receipt_payload.get("recovery_proposal_refs"))
    return {
        "schema_version": "chem_compute.ops.negative_result_surface.v1",
        "negative_result_package_id": (
            f"negative.{campaign_id}.{classification['negative_result_class']}"
        ),
        "trigger_ref": {"id": trigger_id, "type": trigger_type},
        "negative_result_kind": classification["negative_result_kind"],
        "negative_result_class": classification["negative_result_class"],
        "reason": classification["reason"],
        "evidence_refs": evidence_refs,
        "artifact_refs": artifact_refs,
        "failure_refs": failure_refs,
        "recovery_proposal_refs": recovery_proposal_refs,
        "what_is_still_usable": _negative_result_usable_outputs(
            classification["negative_result_class"],
            evidence_refs,
            artifact_refs,
        ),
        "what_is_forbidden_to_claim": [
            "Do not claim accepted or externally released scientific conclusions from this result."
        ],
        "next_actions": _negative_result_next_actions(classification["negative_result_class"]),
        "authoritative_refs": [dict(ref) for ref in authoritative_refs],
        "reportable": True,
        "claim_release_performed": False,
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


def _source_citations(evidence: Mapping[str, object]) -> list[dict[str, str]]:
    citations = [
        {
            "id": _string_field(evidence, "evidence_id"),
            "type": "evidence_record",
            "usage": "primary_evidence",
        }
    ]
    citations.extend(
        _refs_with_usage(evidence.get("gate_refs"), usage="validation_gate")
    )
    citations.extend(
        _refs_with_usage(evidence.get("artifact_refs"), usage="supporting_artifact")
    )
    citations.extend(
        _refs_with_usage(evidence.get("provenance_event_refs"), usage="provenance")
    )
    return citations


def _refs_with_usage(value: object, *, usage: str) -> list[dict[str, str]]:
    return [ref | {"usage": usage} for ref in _ref_sequence(value)]


def _prohibited_phrase_guard(
    *,
    claim: Mapping[str, object],
    evidence: Mapping[str, object],
    result_wording: Mapping[str, object],
) -> dict[str, object]:
    checked_fields = [
        "claim.text",
        "claim.limitations",
        "evidence.summary",
        "evidence.limitations",
        "result_wording.recommended_wording",
    ]
    text_values = [
        _string_field(claim, "text"),
        _string_field(evidence, "summary"),
        _string_field(result_wording, "recommended_wording"),
    ]
    haystack = "\n".join(text_values).lower()
    blocked_phrases = [
        phrase
        for phrase in _string_list(result_wording.get("forbidden_wording"))
        if phrase.lower() in haystack
    ]
    evidence_level = _string_field(evidence, "level")
    if blocked_phrases:
        return {
            "status": "blocked",
            "checked_fields": checked_fields,
            "blocked_phrases": blocked_phrases,
            "reason": f"Draft wording exceeds {evidence_level} evidence level.",
        }
    return {
        "status": "passed",
        "checked_fields": checked_fields,
        "blocked_phrases": [],
        "reason": f"Draft wording stays within {evidence_level} evidence level.",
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


def _report_type(report_level: str) -> str:
    return {
        "blocked": "blocked_report",
        "dry_run": "dry_run_report",
        "parser_replay": "parser_replay_report",
        "engineering_validation": "engineering_validation_report",
        "negative_result": "negative_result_report",
        "internal": "internal_scientific_report",
        "external": "external_release_packet",
    }.get(report_level, f"{report_level}_report")


def _result_state(report_level: str, claim_eligibility: str, claim_state: str) -> str:
    if report_level == "external" and claim_state == "external_release":
        return "report_external_release_ready"
    if report_level == "internal" or claim_eligibility == "internal_review":
        return "report_internal_review_ready"
    if claim_eligibility in _ENGINEERING_ONLY_ELIGIBILITY:
        return "report_engineering_only"
    return "report_preview_only"


def _release_decision_status(
    claim_eligibility: str,
    claim_state: str,
    release_decision_gaps: Sequence[Mapping[str, str]],
    release_decision_payload: Mapping[str, object] | None,
) -> str:
    if release_decision_payload is not None:
        decision = release_decision_payload.get("decision")
        if isinstance(decision, str) and decision:
            return decision
    if release_decision_gaps:
        return "not_release_eligible"
    if claim_eligibility == "external_release" and claim_state == "external_release":
        return "external_release_ready"
    if claim_eligibility in {"accepted_claim", "external_release"} and claim_state == "accepted":
        return "accepted_claim_ready"
    if claim_eligibility == "internal_review":
        return "internal_review_ready"
    return "not_release_eligible"


def _knowledge_mapping(receipt_payload: Mapping[str, object]) -> dict[str, object]:
    projection = receipt_payload.get("knowledge_projection")
    if not isinstance(projection, Mapping):
        return {
            "projection_present": False,
            "claim_support_gate_status": "missing",
            "claim_support_gate_ref": None,
        }
    gate = projection.get("claim_support_gate")
    if not isinstance(gate, Mapping):
        return {
            "projection_present": True,
            "claim_support_gate_status": "missing",
            "claim_support_gate_ref": None,
        }
    status = gate.get("status")
    gate_id = gate.get("gate_id")
    return {
        "projection_present": True,
        "claim_support_gate_status": status if isinstance(status, str) else "unknown",
        "claim_support_gate_ref": gate_id if isinstance(gate_id, str) else None,
    }


def _overclaim_risks(
    *,
    report_level: str,
    claim_eligibility: str,
    claim_state: str,
    release_decision_gaps: Sequence[Mapping[str, str]],
    optional_module_status: Mapping[str, str],
    result_wording: Mapping[str, object],
) -> list[dict[str, str]]:
    risks: list[dict[str, str]] = []
    forbidden_wording = set(_string_list(result_wording.get("forbidden_wording")))
    if report_level in {"dry_run", "parser_replay"}:
        risks.append(
            {
                "code": "dry_run_report_misread_as_final_success",
                "field": "report_projection.report_level",
                "risk": "Preview reports can be misread as final calculation success.",
                "required_guard": "Keep final-success language in forbidden_wording.",
                "guard_present": str("calculation succeeded" in forbidden_wording),
            }
        )
    if claim_eligibility in _ENGINEERING_ONLY_ELIGIBILITY:
        risks.append(
            {
                "code": "engineering_evidence_misread_as_accepted_claim",
                "field": "evidence.claim_eligibility",
                "risk": "Engineering-only evidence cannot support accepted claims.",
                "required_guard": "Require accepted-claim review before promotion.",
                "guard_present": str("accepted" in forbidden_wording),
            }
        )
    if claim_state != "accepted":
        risks.append(
            {
                "code": "draft_claim_misread_as_release_decision",
                "field": "claim.state",
                "risk": "A draft or review claim is not a release decision.",
                "required_guard": "Show claim state separately from release state.",
                "guard_present": "True",
            }
        )
    if release_decision_gaps:
        risks.append(
            {
                "code": "missing_release_decision_gate",
                "field": "release_decision",
                "risk": "Projection has no approval or review decision for release.",
                "required_guard": "Block internal scientific and external release reports.",
                "guard_present": "True",
            }
        )
    if _NOT_PARTICIPATED in optional_module_status.values():
        risks.append(
            {
                "code": "optional_module_nonparticipation_misread_as_success",
                "field": "optional_module_status",
                "risk": "A module marked 未参与 must not be implied as successful.",
                "required_guard": "Display non-participation and keep qualification downgraded.",
                "guard_present": "True",
            }
        )
    return risks


def _release_decision_gaps(receipt_payload: Mapping[str, object]) -> list[dict[str, str]]:
    release_decision = _release_decision_payload(receipt_payload)
    if release_decision is not None:
        required_fields = (
            "release_decision_id",
            "target_ref",
            "requested_decision",
            "decision",
            "max_claim_eligibility",
            "release_eligible",
            "claim_release_performed",
        )
        missing = [field for field in required_fields if field not in release_decision]
        if not missing:
            return []
        return [
            {
                "field": field,
                "reason": "Release decision payload is present but incomplete.",
                "blocks": "internal_scientific_report, external_release_packet",
            }
            for field in missing
        ]

    gaps: list[dict[str, str]] = []
    for field in _RELEASE_DECISION_FIELDS:
        if receipt_payload.get(field):
            continue
        gaps.append(
            {
                "field": field,
                "reason": "No release decision input was present in the projection source.",
                "blocks": "internal_scientific_report, external_release_packet",
            }
        )
    return gaps


def _release_decision_payload(
    receipt_payload: Mapping[str, object],
) -> Mapping[str, object] | None:
    release_decision = receipt_payload.get("release_decision")
    if isinstance(release_decision, Mapping):
        return release_decision
    return None


def _negative_result_classification(
    receipt_payload: Mapping[str, object],
    release_decision_payload: Mapping[str, object] | None,
) -> dict[str, str]:
    validation_gate = _object_value(receipt_payload.get("validation_gate"), "validation_gate")
    run = _object_value(receipt_payload.get("run"), "run")
    gate_status = _string_field(validation_gate, "status")
    run_status = _string_field(run, "status")
    failure_refs = _object_sequence(receipt_payload.get("failure_refs"))
    if failure_refs or gate_status in {"fail", "failed", "blocked"} or run_status == "failed":
        return {
            "negative_result_class": "failed",
            "negative_result_kind": "nonconverged",
            "reason": _string_field(validation_gate, "message"),
        }

    if release_decision_payload is not None:
        decision = release_decision_payload.get("decision")
        blockers = _string_list(release_decision_payload.get("blockers"))
        reason = "; ".join(blockers) if blockers else "Release decision blocked publication."
        if decision == "rejected":
            return {
                "negative_result_class": "rejected",
                "negative_result_kind": "contradictory",
                "reason": reason,
            }
        if decision == "negative":
            return {
                "negative_result_class": "inconclusive",
                "negative_result_kind": "inconclusive",
                "reason": reason,
            }

    return {
        "negative_result_class": "non_promotable",
        "negative_result_kind": "insufficient_evidence",
        "reason": "Dry-run projection is not promotable without a release decision gate.",
    }


def _negative_result_usable_outputs(
    negative_result_class: str,
    evidence_refs: Sequence[Mapping[str, str]],
    artifact_refs: Sequence[Mapping[str, str]],
) -> list[str]:
    usable = [
        "Evidence refs remain usable for engineering triage: "
        + ", ".join(ref["id"] for ref in evidence_refs)
    ]
    if artifact_refs:
        usable.append(
            "Artifact refs remain inspectable but not publishable: "
            + ", ".join(ref["id"] for ref in artifact_refs)
        )
    if negative_result_class == "failed":
        usable.append("Failure context can seed recovery planning after authorization.")
    return usable


def _negative_result_next_actions(negative_result_class: str) -> list[str]:
    if negative_result_class == "failed":
        return [
            "Attach recovery proposal refs before retry planning.",
            "Keep report qualification downgraded until fresh evidence is collected.",
        ]
    if negative_result_class == "rejected":
        return [
            "Bind rejected source or review refs to the report.",
            "Prevent publishable wording unless a new review decision supersedes rejection.",
        ]
    if negative_result_class == "inconclusive":
        return [
            "Attach negative evidence refs and explain the uncertainty.",
            "Collect stronger evidence before requesting publishable status.",
        ]
    return [
        "Attach a release decision before internal or external reporting.",
        "Collect stronger evidence or route this as a negative result.",
    ]


def _negative_result_structure(
    negative_result_template: Mapping[str, object],
) -> dict[str, list[str]]:
    present = [
        field
        for field in _NEGATIVE_RESULT_PACKAGE_FIELDS
        if field in negative_result_template
    ]
    missing = [
        field
        for field in _NEGATIVE_RESULT_PACKAGE_FIELDS
        if field not in negative_result_template
    ]
    return {
        "present_fields": present,
        "missing_fields": missing,
    }


def _negative_result_path_gaps(
    negative_result_template: Mapping[str, object],
) -> list[dict[str, str]]:
    gaps: list[dict[str, str]] = []
    for field in _negative_result_structure(negative_result_template)["missing_fields"]:
        gaps.append(
            {
                "field": field,
                "reason": "Negative result template is not yet a complete NegativeResultPackage.",
                "blocks": "first_class_negative_result_surface",
            }
        )
    return gaps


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
