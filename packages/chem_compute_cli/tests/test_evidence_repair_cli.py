from __future__ import annotations

import json

from chem_compute_cli.main import app
from typer.testing import CliRunner


def test_artifact_and_provenance_cli_emit_evidence_refs() -> None:
    runner = CliRunner()
    assembly = _evidence_assembly_payload()

    artifact = runner.invoke(app, ["artifact", "inspect", "--assembly", json.dumps(assembly)])

    assert artifact.exit_code == 0, artifact.output
    artifact_payload = json.loads(artifact.output)
    assert artifact_payload["schema_version"] == "chem_compute.cli.artifact_inspect.v1"
    assert artifact_payload["status"] == "inspected"
    assert artifact_payload["evidence_refs"] == [
        {"ref_id": "evidence.package.cli.alpha", "ref_type": "evidence_package"}
    ]
    assert artifact_payload["artifact_refs"] == [
        {"ref_id": "artifact.cli.alpha.log", "ref_type": "artifact"}
    ]
    assert artifact_payload["claim_eligibility_ceiling"] == "engineering_validation"
    assert artifact_payload["scientific_success_claimed"] is False

    provenance = runner.invoke(
        app,
        ["provenance", "trace", "--assembly", json.dumps(assembly)],
    )

    assert provenance.exit_code == 0, provenance.output
    provenance_payload = json.loads(provenance.output)
    assert provenance_payload["schema_version"] == "chem_compute.cli.provenance_trace.v1"
    assert provenance_payload["status"] == "traced"
    assert ["artifact.cli.alpha.log", "artifact", "output_artifact"] in provenance_payload[
        "lineage"
    ]["nodes"]
    assert provenance_payload["read_only"] is True


def test_claim_review_cli_preserves_negative_evidence_without_release() -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        ["claim", "review", "--binding", json.dumps(_claim_binding_payload())],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.claim_review.v1"
    assert payload["status"] == "reviewed"
    assert payload["release_eligible"] is False
    assert payload["negative_result"]["negative_evidence_record_refs"] == [
        "evidence.cli.negative.001"
    ]
    assert "negative_or_rejected_source_evidence" in payload["release_blockers"]
    assert payload["claim_release_performed"] is False
    assert payload["scientific_success_claimed"] is False


def test_repair_cli_admit_verify_and_reenter_path_outputs() -> None:
    runner = CliRunner()

    admission = runner.invoke(
        app,
        ["ops", "repair-admit", "--request", json.dumps(_repair_admission_payload())],
    )

    assert admission.exit_code == 0, admission.output
    admission_payload = json.loads(admission.output)
    assert admission_payload["schema_version"] == "chem_compute.cli.repair_admit.v1"
    assert admission_payload["repair_admission"]["repair_state"] == "repair_admitted"
    assert admission_payload["side_effects_performed"] is False

    attempt = runner.invoke(
        app,
        ["ops", "repair-verify", "--request", json.dumps(_repair_attempt_payload())],
    )

    assert attempt.exit_code == 0, attempt.output
    attempt_payload = json.loads(attempt.output)
    assert attempt_payload["schema_version"] == "chem_compute.cli.repair_verify.v1"
    assert attempt_payload["repair_attempt"]["repair_state"] == "reproducing"
    assert attempt_payload["validation_evidence_ref"] == "validation.result.cli.repair.001"

    reentry = runner.invoke(
        app,
        ["ops", "repair-reenter", "--request", json.dumps(_reentry_decision_payload())],
    )

    assert reentry.exit_code == 0, reentry.output
    reentry_payload = json.loads(reentry.output)
    assert reentry_payload["schema_version"] == "chem_compute.cli.repair_reenter.v1"
    assert reentry_payload["reentry_status"] == "approved_for_reentry"
    assert reentry_payload["mainline_reentry_performed"] is False


def _evidence_assembly_payload() -> dict[str, object]:
    return {
        "evidence_package_id": "evidence.package.cli.alpha",
        "input_refs": [{"ref_id": "input.cli.alpha", "ref_type": "materialized_input"}],
        "output_artifact_refs": [
            {"ref_id": "artifact.cli.alpha.log", "ref_type": "artifact"}
        ],
        "parsed_result_refs": [
            {"ref_id": "parsed.cli.alpha", "ref_type": "parsed_result"}
        ],
        "analysis_result_refs": [],
        "gate_refs": [{"ref_id": "gate.cli.alpha", "ref_type": "validation_gate"}],
        "gate_statuses": ["pass"],
        "authorization_receipt_refs": [
            {"ref_id": "auth.receipt.cli.alpha", "ref_type": "authorization_receipt"}
        ],
        "reference_state_ref": {
            "ref_id": "reference.state.cli.alpha",
            "ref_type": "reference_state",
        },
        "source_quality_refs": [
            {"ref_id": "source.quality.cli.alpha", "ref_type": "source_quality"}
        ],
        "evidence_level": "dry_run",
        "claim_eligibility_ceiling": "engineering_validation",
        "limitations": ["CLI fixture evidence only; no scientific success."],
    }


def _claim_binding_payload() -> dict[str, object]:
    return {
        "binding_id": "claim.binding.cli.alpha",
        "claim": {
            "claim_id": "claim.cli.alpha",
            "claim_text": "Candidate alpha remains an engineering-only dry-run claim.",
            "claim_state": "draft",
            "evidence_record_refs": [
                "evidence.cli.positive.001",
                "evidence.cli.negative.001",
            ],
            "qualification_ceiling": "internal_review",
            "limitations": ["No accepted science from CLI review."],
        },
        "evidence_records": [
            {
                "evidence_record_id": "evidence.cli.positive.001",
                "source_ref": "source.cli.fixture.positive",
                "evidence_level": "dry_run",
                "content_summary": "Dry-run evidence supports engineering review only.",
                "artifact_receipt_refs": ["artifact.cli.alpha.log"],
                "provenance_event_refs": ["provenance.cli.alpha"],
                "claim_eligibility": "engineering_validation",
            },
            {
                "evidence_record_id": "evidence.cli.negative.001",
                "source_ref": "source.cli.fixture.negative",
                "evidence_level": "literature_background",
                "content_summary": "Negative/background evidence blocks release.",
                "quality_flags": ["negative_context"],
                "claim_eligibility": "background_only",
            },
        ],
        "knowledge_binding_package_refs": ["knowledge.binding.cli.alpha"],
        "negative_evidence_record_refs": ["evidence.cli.negative.001"],
        "rejected_source_refs": ["source.cli.fixture.negative"],
        "requested_release_state": "internal_review",
        "no_claim_release": True,
    }


def _repair_admission_payload() -> dict[str, object]:
    return {
        "repair_admission_id": "repair.admission.cli.001",
        "source_failure_ref": "failure.cli.parser.001",
        "sandbox_ref": "sandbox.cli.repair.001",
        "admitted_scope": ["parser fixture update"],
        "forbidden_scope": ["remote rerun", "claim release"],
        "authorization_ticket_ref": "authorization.ticket.cli.repair.001",
        "qualification_ceiling": "fixture_replay",
    }


def _repair_attempt_payload() -> dict[str, object]:
    return {
        "repair_attempt_id": "repair.attempt.cli.001",
        "repair_admission_ref": "repair.admission.cli.001",
        "patch_artifact_receipt_ref": "artifact.receipt.repair.patch.001",
        "validation_command": [
            "B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe",
            "tools\\run_focused_tests.py",
            "packages\\chem_compute_cli\\tests\\test_evidence_repair_cli.py",
            "-q",
        ],
        "validation_result_ref": "validation.result.cli.repair.001",
        "limitations": ["CLI repair verification receipt only."],
    }


def _reentry_decision_payload() -> dict[str, object]:
    return {
        "reentry_decision_id": "reentry.decision.cli.001",
        "repair_attempt_ref": "repair.attempt.cli.001",
        "decision": "approved_for_reentry",
        "decided_by": "chem-compute-cli",
        "decision_reason": "repair validation passed",
        "allowed_reentry_targets": ["task.cli.alpha"],
        "post_reentry_monitoring_refs": ["monitoring.cli.alpha"],
    }
