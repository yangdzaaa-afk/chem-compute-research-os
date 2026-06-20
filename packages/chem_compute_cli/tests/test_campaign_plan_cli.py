from __future__ import annotations

import json

from typer.testing import CliRunner

from chem_compute_cli.main import app


def test_campaign_plan_cli_emits_machine_readable_json_plan_from_spec() -> None:
    runner = CliRunner()
    spec = {
        "schema_version": "chem_compute.campaign_plan_spec.v1",
        "campaign_id": "campaign.cli.plan.alpha",
        "hypothesis": {
            "id": "hypothesis.cli.plan.alpha",
            "text": "Candidate alpha may improve CLI plan selectivity.",
        },
        "literature_query": {
            "query": "dry run oxide catalysis",
            "provider_id": "provider.crossref",
            "rows": 5,
        },
        "engine": {
            "engine_id": "chem_compute_vasp.dry_run",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "task": {
            "task_id": "task.cli.plan.vasp.alpha",
            "requested_properties": ["dry_run_input_wiring"],
        },
    }

    result = runner.invoke(app, ["campaign", "plan", "--spec", json.dumps(spec)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_plan.v1"
    assert payload["campaign_id"] == "campaign.cli.plan.alpha"
    assert payload["hypothesis"] == {
        "id": "hypothesis.cli.plan.alpha",
        "text": "Candidate alpha may improve CLI plan selectivity.",
    }
    assert payload["literature_query"]["query"] == "dry run oxide catalysis"
    assert payload["engine"] == {
        "engine_id": "chem_compute_vasp.dry_run",
        "family": "vasp",
        "method_profile_id": "vasp.dry_run.skeleton.v1",
    }
    assert payload["task"]["task_id"] == "task.cli.plan.vasp.alpha"
    assert payload["workflow"]["node_ids"] == [
        "hypothesis_refine",
        "literature_query_plan",
        "engine_task_plan",
        "claim_review",
    ]
    assert payload["evidence"]["claim_eligibility"] == "engineering_validation"
    assert payload["safety"] == {
        "literature_provider_call": False,
        "plugin_renderer_call": False,
        "runner_submission": False,
        "external_compute": False,
        "persistent_writes": False,
        "claim_release": "none",
    }
