from __future__ import annotations

import json

from chem_compute_cli.main import app
from typer.testing import CliRunner


def _dry_run_receipt_payload() -> dict[str, object]:
    return {
        "schema_version": "chem_compute.cli.campaign_dry_run.v1",
        "campaign_id": "campaign.cli.projection.alpha",
        "hypothesis": {
            "id": "hypothesis.cli.projection.alpha",
            "text": "Candidate alpha may improve projection wiring.",
        },
        "engine": {
            "engine_id": "vasp.default",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "workflow": {
            "graph_id": "workflow.campaign.cli.projection.alpha",
            "node_ids": [
                "hypothesis_refine",
                "render_engine_inputs",
                "compute_run",
                "update_knowledge",
                "claim_review",
            ],
            "nodes": [
                {
                    "node_id": "compute_run",
                    "ref": {"id": "task.cli.projection.vasp.alpha", "type": "calculation_task"},
                    "depends_on": ["render_engine_inputs"],
                }
            ],
        },
        "task": {
            "task_id": "task.cli.projection.vasp.alpha",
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
        "runner_admission": {
            "admission_id": "runner.admission_preview.task.cli.projection.vasp.alpha.local.noop",
            "admission_state": "admitted_for_noop_receipt_only",
            "dispatch_permitted": False,
        },
        "run": {
            "run_id": "run.noop.task.cli.projection.vasp.alpha.local.noop",
            "runner_profile": "local.noop",
            "status": "succeeded",
        },
        "evidence": {
            "evidence_id": "evidence.campaign.cli.projection.alpha.task.cli.projection.vasp.alpha.dry_run",
            "level": "dry_run",
            "claim_eligibility": "engineering_validation",
            "summary": "Local dry-run preview evidence only.",
            "limitations": [
                "Dry-run evidence cannot support accepted or externally released scientific claims."
            ],
            "gate_refs": [{"id": "vasp.default.validate", "type": "gate_result"}],
            "artifact_refs": [
                {
                    "id": "artifact.run.noop.task.cli.projection.vasp.alpha.local.noop.noop_log",
                    "type": "artifact",
                }
            ],
            "provenance_event_refs": [
                {
                    "id": "prov.run.noop.task.cli.projection.vasp.alpha.local.noop.completed",
                    "type": "provenance_event",
                }
            ],
        },
        "claim": {
            "claim_id": "claim.campaign.cli.projection.alpha.hypothesis.cli.projection.alpha.draft",
            "state": "draft",
            "text": "Candidate alpha dry-run wiring is inspectable.",
            "evidence_refs": [
                {
                    "id": "evidence.campaign.cli.projection.alpha.task.cli.projection.vasp.alpha.dry_run",
                    "type": "evidence_record",
                }
            ],
            "limitations": [
                "Claim is not eligible for accepted or external release without stronger evidence and review gates."
            ],
        },
        "knowledge_projection": {
            "projection_id": (
                "knowledge.dry_run_projection.hypothesis.cli.projection.alpha."
                "claim.campaign.cli.projection.alpha.hypothesis.cli.projection.alpha.draft"
            ),
            "claim_support_gate": {
                "gate_id": "knowledge.claim_support.claim.campaign.cli.projection.alpha.hypothesis.cli.projection.alpha.draft",
                "status": "pass",
                "severity": "info",
                "message": "Knowledge dry-run claim evidence projection passed.",
                "evidence_refs": [
                    "evidence.campaign.cli.projection.alpha.task.cli.projection.vasp.alpha.dry_run"
                ],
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


def test_ops_projection_cli_emits_authoritative_projection_and_report_surface() -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        ["ops", "projection", "--receipt", json.dumps(_dry_run_receipt_payload())],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.ops.projection_surface.v1"

    mission = payload["mission_projection"]
    assert mission == {
        "mission_id": "campaign.cli.projection.alpha",
        "title": "Candidate alpha may improve projection wiring.",
        "state": "projection_served",
        "current_phase": "dry_run_report",
        "selected_programs": ["vasp"],
        "blocked_reasons": [],
        "next_actions": [
            "Use this dry-run projection for engineering review only.",
            "Collect stronger evidence and review decisions before any accepted or external claim.",
        ],
        "qualification_ceiling": "engineering_validation",
        "authoritative_refs": [
            {"id": "campaign.cli.projection.alpha", "type": "campaign"},
            {
                "id": "task.cli.projection.vasp.alpha",
                "type": "calculation_task",
            },
            {
                "id": "evidence.campaign.cli.projection.alpha.task.cli.projection.vasp.alpha.dry_run",
                "type": "evidence_record",
            },
            {
                "id": "claim.campaign.cli.projection.alpha.hypothesis.cli.projection.alpha.draft",
                "type": "claim",
            },
        ],
    }

    assert payload["node_projections"][0]["optional_participant_status"] == "已参与"
    assert payload["optional_module_status"] == {
        "vasp": "已参与",
        "gaussian": "未参与",
        "md": "未参与",
        "ml": "未参与",
    }

    report = payload["report_projection"]
    assert report["report_level"] == "dry_run"
    assert report["claim_state"] == "draft"
    assert report["evidence_level_summary"] == [
        "dry_run evidence; claim eligibility ceiling: engineering_validation"
    ]
    assert report["optional_module_status"]["gaussian"] == "未参与"
    assert report["authoritative_refs"] == mission["authoritative_refs"]

    wording = payload["result_wording"]
    assert wording["recommended_wording"] == "Dry-run preview completed for engineering review."
    assert "calculation succeeded" in wording["forbidden_wording"]
    assert "accepted" in wording["forbidden_wording"]
    assert "scientific conclusion" in wording["forbidden_wording"]

    negative = payload["negative_result_template"]
    assert set(negative) == {
        "negative_result_kind",
        "what_is_still_usable",
        "what_is_forbidden_to_claim",
        "next_actions",
        "authoritative_refs",
    }
    assert negative["what_is_forbidden_to_claim"] == [
        "Do not claim accepted or externally released scientific conclusions from this dry-run projection."
    ]

    api = payload["api_projection"]
    assert api["mission_status_endpoint"] == "GET /missions/:id"
    assert api["report_endpoint"] == "GET /reports/:id"
    assert api["side_effects"] == {
        "authoritative_state_write": False,
        "runner_dispatch": False,
        "claim_release": False,
    }
