from __future__ import annotations

from chem_compute_ops import build_projection_surface_from_dry_run_payload


def test_final_report_projection_rejects_wording_above_evidence_level() -> None:
    receipt = _dry_run_receipt_payload()
    receipt["claim"] = receipt["claim"] | {
        "text": (
            "The calculation succeeded and this accepted scientific conclusion "
            "is externally released."
        )
    }

    projection = build_projection_surface_from_dry_run_payload(receipt)

    final_report = projection["final_report_projection"]
    assert final_report["schema_version"] == "chem_compute.ops.final_report_projection.v1"
    assert final_report["report_id"] == "report.campaign.ops.projection.alpha.final_projection"
    assert final_report["report_publication_allowed"] is False
    assert final_report["result_wording_level"] == "dry_run"
    assert final_report["claim_eligibility_ceiling"] == "engineering_validation"
    assert (
        final_report["authoritative_refs"] == projection["report_projection"]["authoritative_refs"]
    )
    assert final_report["source_citations"] == [
        {
            "id": "evidence.campaign.ops.projection.alpha.task.ops.projection.vasp.alpha.dry_run",
            "type": "evidence_record",
            "usage": "primary_evidence",
        },
        {
            "id": "vasp.default.validate",
            "type": "gate_result",
            "usage": "validation_gate",
        },
        {
            "id": "artifact.run.noop.task.ops.projection.vasp.alpha.local.noop.noop_log",
            "type": "artifact",
            "usage": "supporting_artifact",
        },
        {
            "id": "prov.run.noop.task.ops.projection.vasp.alpha.local.noop.completed",
            "type": "provenance_event",
            "usage": "provenance",
        },
    ]
    assert final_report["prohibited_phrase_guard"] == {
        "status": "blocked",
        "checked_fields": [
            "claim.text",
            "claim.limitations",
            "evidence.summary",
            "evidence.limitations",
            "result_wording.recommended_wording",
        ],
        "blocked_phrases": [
            "calculation succeeded",
            "accepted",
            "scientific conclusion",
            "externally released",
        ],
        "reason": "Draft wording exceeds dry_run evidence level.",
    }
    assert final_report["allowed_report_sections"] == [
        "engineering_summary",
        "evidence_summary",
        "limitations",
        "negative_result_status",
        "next_actions",
    ]
    assert final_report["forbidden_report_sections"] == [
        "accepted_result",
        "scientific_conclusion",
        "external_release_statement",
    ]


def test_projection_gap_audit_lists_overclaim_and_negative_result_gaps() -> None:
    projection = build_projection_surface_from_dry_run_payload(_dry_run_receipt_payload())

    audit = projection["projection_gap_audit"]

    assert audit["schema_version"] == "chem_compute.ops.projection_gap_audit.v1"
    assert audit["current_mapping"] == {
        "report_type": "dry_run_report",
        "result_state": "report_engineering_only",
        "evidence_level": "dry_run",
        "claim_eligibility_ceiling": "engineering_validation",
        "claim_state": "draft",
        "release_decision": "not_release_eligible",
    }
    assert audit["knowledge_mapping"] == {
        "projection_present": True,
        "claim_support_gate_status": "pass",
        "claim_support_gate_ref": (
            "knowledge.claim_support.claim.campaign.ops.projection.alpha."
            "hypothesis.ops.projection.alpha.draft"
        ),
    }
    assert [risk["code"] for risk in audit["overclaim_risks"]] == [
        "dry_run_report_misread_as_final_success",
        "engineering_evidence_misread_as_accepted_claim",
        "draft_claim_misread_as_release_decision",
        "missing_release_decision_gate",
        "optional_module_nonparticipation_misread_as_success",
    ]
    assert [gap["field"] for gap in audit["release_decision_gaps"]] == [
        "approval_decision_ref",
        "review_decision_ref",
        "release_decision_state",
        "external_release_authorization_ref",
    ]
    assert audit["negative_result_structure"]["present_fields"] == [
        "negative_result_package_id",
        "trigger_ref",
        "negative_result_kind",
        "artifact_refs",
        "failure_refs",
        "recovery_proposal_refs",
        "what_is_still_usable",
        "what_is_forbidden_to_claim",
    ]
    assert audit["negative_result_path_gaps"] == []
    assert audit["safe_automatic_actions"] == [
        "blocked_report",
        "dry_run_report",
        "engineering_validation_report",
        "negative_result_report",
    ]
    assert audit["requires_human_review_for"] == [
        "internal_scientific_report",
        "external_release_packet",
    ]


def test_projection_gap_audit_consumes_release_decision_payload() -> None:
    receipt = _dry_run_receipt_payload()
    receipt["release_decision"] = {
        "release_decision_id": "release.decision.ops.projection.001",
        "target_ref": "claim.campaign.ops.projection.alpha.hypothesis.ops.projection.alpha.draft",
        "requested_decision": "publishable",
        "decision": "draft",
        "max_claim_eligibility": "engineering_validation",
        "blockers": ["claim_state_exceeds_evidence_eligibility"],
        "release_eligible": False,
        "claim_release_performed": False,
    }

    projection = build_projection_surface_from_dry_run_payload(receipt)

    audit = projection["projection_gap_audit"]
    assert audit["current_mapping"]["release_decision"] == "draft"
    assert audit["release_decision_gaps"] == []
    assert "missing_release_decision_gate" not in [
        risk["code"] for risk in audit["overclaim_risks"]
    ]


def test_negative_result_surface_preserves_reason_evidence_and_next_action() -> None:
    non_promotable = build_projection_surface_from_dry_run_payload(_dry_run_receipt_payload())[
        "negative_result_surface"
    ]

    assert non_promotable["negative_result_class"] == "non_promotable"
    assert non_promotable["negative_result_kind"] == "insufficient_evidence"
    assert non_promotable["reason"] == (
        "Dry-run projection is not promotable without a release decision gate."
    )
    assert non_promotable["evidence_refs"] == [
        {
            "id": "evidence.campaign.ops.projection.alpha.task.ops.projection.vasp.alpha.dry_run",
            "type": "evidence_record",
        }
    ]
    assert non_promotable["next_actions"] == [
        "Attach a release decision before internal or external reporting.",
        "Collect stronger evidence or route this as a negative result.",
    ]
    assert non_promotable["claim_release_performed"] is False

    failed_receipt = _dry_run_receipt_payload()
    failed_receipt["run"] = failed_receipt["run"] | {"status": "failed"}
    failed_receipt["validation_gate"] = failed_receipt["validation_gate"] | {
        "status": "fail",
        "message": "SCF failed to converge.",
    }
    failed_receipt["failure_refs"] = [{"id": "failure.ops.scf.001", "type": "failure_record"}]
    failed = build_projection_surface_from_dry_run_payload(failed_receipt)[
        "negative_result_surface"
    ]
    assert failed["negative_result_class"] == "failed"
    assert failed["negative_result_kind"] == "nonconverged"
    assert failed["reason"] == "SCF failed to converge."
    assert failed["failure_refs"] == [{"id": "failure.ops.scf.001", "type": "failure_record"}]

    rejected_receipt = _dry_run_receipt_payload()
    rejected_receipt["release_decision"] = {
        "release_decision_id": "release.decision.rejected.001",
        "target_ref": "claim.campaign.ops.projection.alpha.hypothesis.ops.projection.alpha.draft",
        "requested_decision": "publishable",
        "decision": "rejected",
        "max_claim_eligibility": "background_only",
        "blockers": ["rejected_source_requires_rejected_decision"],
        "release_eligible": False,
        "claim_release_performed": False,
    }
    rejected = build_projection_surface_from_dry_run_payload(rejected_receipt)[
        "negative_result_surface"
    ]
    assert rejected["negative_result_class"] == "rejected"
    assert rejected["negative_result_kind"] == "contradictory"
    assert rejected["reason"] == "rejected_source_requires_rejected_decision"

    inconclusive_receipt = _dry_run_receipt_payload()
    inconclusive_receipt["release_decision"] = {
        "release_decision_id": "release.decision.negative.001",
        "target_ref": "claim.campaign.ops.projection.alpha.hypothesis.ops.projection.alpha.draft",
        "requested_decision": "publishable",
        "decision": "negative",
        "max_claim_eligibility": "background_only",
        "blockers": ["negative_evidence_requires_negative_result"],
        "release_eligible": False,
        "claim_release_performed": False,
    }
    inconclusive = build_projection_surface_from_dry_run_payload(inconclusive_receipt)[
        "negative_result_surface"
    ]
    assert inconclusive["negative_result_class"] == "inconclusive"
    assert inconclusive["negative_result_kind"] == "inconclusive"
    assert inconclusive["what_is_forbidden_to_claim"] == [
        "Do not claim accepted or externally released scientific conclusions from this result."
    ]


def _dry_run_receipt_payload() -> dict[str, object]:
    evidence_id = "evidence.campaign.ops.projection.alpha.task.ops.projection.vasp.alpha.dry_run"
    claim_id = "claim.campaign.ops.projection.alpha.hypothesis.ops.projection.alpha.draft"
    return {
        "schema_version": "chem_compute.cli.campaign_dry_run.v1",
        "campaign_id": "campaign.ops.projection.alpha",
        "hypothesis": {
            "id": "hypothesis.ops.projection.alpha",
            "text": "Candidate alpha may improve projection audit wiring.",
        },
        "engine": {
            "engine_id": "vasp.default",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "workflow": {
            "graph_id": "workflow.campaign.ops.projection.alpha",
            "node_ids": ["compute_run", "claim_review"],
            "nodes": [
                {
                    "node_id": "compute_run",
                    "ref": {"id": "task.ops.projection.vasp.alpha", "type": "calculation_task"},
                    "depends_on": [],
                }
            ],
        },
        "task": {
            "task_id": "task.ops.projection.vasp.alpha",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
            "requested_properties": ["dry_run_input_wiring"],
        },
        "validation_gate": {
            "gate_id": "vasp.default.validate",
            "status": "pass",
            "severity": "info",
            "message": "VASP dry-run plugin skeleton validation passed.",
            "evidence_refs": ["vasp.dry_run.skeleton.v1"],
            "blockers": [],
            "recommendations": [],
            "metrics": {},
        },
        "run": {
            "run_id": "run.noop.task.ops.projection.vasp.alpha.local.noop",
            "runner_profile": "local.noop",
            "status": "succeeded",
        },
        "evidence": {
            "evidence_id": evidence_id,
            "level": "dry_run",
            "claim_eligibility": "engineering_validation",
            "summary": "Local dry-run preview evidence only.",
            "limitations": [
                "Dry-run evidence cannot support accepted or externally released scientific claims."
            ],
            "gate_refs": [{"id": "vasp.default.validate", "type": "gate_result"}],
            "artifact_refs": [
                {
                    "id": "artifact.run.noop.task.ops.projection.vasp.alpha.local.noop.noop_log",
                    "type": "artifact",
                }
            ],
            "provenance_event_refs": [
                {
                    "id": "prov.run.noop.task.ops.projection.vasp.alpha.local.noop.completed",
                    "type": "provenance_event",
                }
            ],
        },
        "claim": {
            "claim_id": claim_id,
            "state": "draft",
            "text": "Candidate alpha dry-run wiring is inspectable.",
            "evidence_refs": [{"id": evidence_id, "type": "evidence_record"}],
            "limitations": [
                "Claim is not eligible for accepted or external release without stronger evidence and review gates."
            ],
        },
        "knowledge_projection": {
            "projection_id": (
                "knowledge.dry_run_projection.hypothesis.ops.projection.alpha."
                "claim.campaign.ops.projection.alpha.hypothesis.ops.projection.alpha.draft"
            ),
            "claim_support_gate": {
                "gate_id": f"knowledge.claim_support.{claim_id}",
                "status": "pass",
                "severity": "info",
                "message": "Knowledge dry-run claim evidence projection passed.",
                "evidence_refs": [evidence_id],
                "blockers": [],
                "recommendations": [],
                "metrics": {},
            },
            "limitations": [
                "In-memory projection only; no persistent knowledge store was written."
            ],
        },
        "safety": {
            "external_compute": False,
            "network_provider_call": False,
            "persistent_writes": False,
            "claim_release": "draft_only",
        },
    }
