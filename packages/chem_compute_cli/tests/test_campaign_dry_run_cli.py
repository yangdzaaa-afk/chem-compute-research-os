from __future__ import annotations

import json

from typer.testing import CliRunner

from chem_compute_cli.main import app


def test_campaign_dry_run_cli_emits_machine_readable_dry_run_receipt() -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "campaign",
            "dry-run",
            "--campaign-id",
            "campaign.cli.alpha",
            "--hypothesis-id",
            "hypothesis.cli.alpha",
            "--hypothesis-text",
            "Candidate alpha may improve a dry-run objective.",
            "--claim-text",
            "Candidate alpha dry-run command wiring is inspectable.",
            "--literature-query",
            "dry run oxide catalysis",
            "--task-id",
            "task.cli.vasp.alpha",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["campaign_id"] == "campaign.cli.alpha"
    assert payload["hypothesis"] == {
        "id": "hypothesis.cli.alpha",
        "text": "Candidate alpha may improve a dry-run objective.",
    }
    assert payload["literature"]["provider_id"] == "provider.crossref"
    assert payload["literature"]["request"]["method"] == "GET"
    assert payload["literature"]["request"]["redacted"] is True
    assert payload["workflow"]["node_ids"] == [
        "hypothesis_refine",
        "render_engine_inputs",
        "compute_run",
        "update_knowledge",
        "claim_review",
    ]
    assert payload["run"]["runner_profile"] == "local.noop"
    assert payload["run"]["status"] == "succeeded"
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["evidence"]["claim_eligibility"] == "engineering_validation"
    assert payload["claim"]["state"] == "draft"
    assert payload["knowledge_projection"]["claim_support_gate"]["status"] == "pass"
    assert payload["knowledge_projection"]["node_count"] == 5
    assert payload["knowledge_projection"]["edge_count"] == 4
    assert payload["safety"] == {
        "external_compute": False,
        "network_provider_call": False,
        "persistent_writes": False,
        "claim_release": "draft_only",
    }
