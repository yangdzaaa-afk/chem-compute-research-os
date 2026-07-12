from __future__ import annotations

from chem_compute_ops import build_projection_surface_from_dry_run_payload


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
        "negative_result_kind",
        "what_is_still_usable",
        "what_is_forbidden_to_claim",
    ]
    assert [gap["field"] for gap in audit["negative_result_path_gaps"]] == [
        "negative_result_package_id",
        "trigger_ref",
        "artifact_refs",
        "failure_refs",
        "recovery_proposal_refs",
    ]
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
            "limitations": ["In-memory projection only; no persistent knowledge store was written."],
        },
        "safety": {
            "external_compute": False,
            "network_provider_call": False,
            "persistent_writes": False,
            "claim_release": "draft_only",
        },
    }
