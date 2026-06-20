from __future__ import annotations

import json
from pathlib import Path

from chem_compute_cli.main import app
from typer.testing import CliRunner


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


def test_campaign_plan_cli_emits_json_plan_from_spec_file(tmp_path: Path) -> None:
    runner = CliRunner()
    spec_file = tmp_path / "campaign_plan_spec.json"
    spec_file.write_text(
        json.dumps(
            {
                "schema_version": "chem_compute.campaign_plan_spec.v1",
                "campaign_id": "campaign.cli.file.alpha",
                "hypothesis": {
                    "id": "hypothesis.cli.file.alpha",
                    "text": "Candidate alpha may improve file-based plan selectivity.",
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
                    "task_id": "task.cli.file.vasp.alpha",
                    "requested_properties": ["dry_run_input_wiring"],
                },
            }
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["campaign", "plan", "--spec-file", str(spec_file)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_plan.v1"
    assert payload["campaign_id"] == "campaign.cli.file.alpha"
    assert payload["task"]["task_id"] == "task.cli.file.vasp.alpha"
    assert payload["safety"]["runner_submission"] is False


def test_campaign_plan_cli_rejects_non_object_spec_file(tmp_path: Path) -> None:
    runner = CliRunner()
    spec_file = tmp_path / "campaign_plan_spec.json"
    spec_file.write_text("[]", encoding="utf-8")

    result = runner.invoke(app, ["campaign", "plan", "--spec-file", str(spec_file)])

    assert result.exit_code == 2
    assert "--spec-file must contain a JSON object" in result.output


def test_campaign_plan_example_spec_is_runnable() -> None:
    runner = CliRunner()
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"

    result = runner.invoke(app, ["campaign", "plan", "--spec-file", str(spec_file)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_plan.v1"
    assert payload["campaign_id"] == "campaign.example.plan.alpha"
    assert payload["evidence"] == {
        "level": "dry_run",
        "claim_eligibility": "engineering_validation",
        "claim_release": "none",
    }


def test_validate_campaign_spec_cli_emits_machine_readable_validation_payload() -> None:
    runner = CliRunner()
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"

    result = runner.invoke(app, ["validate", "campaign-spec", "--spec-file", str(spec_file)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_spec_validation.v1"
    assert payload["valid"] is True
    assert payload["status"] == "pass"
    assert payload["campaign_id"] == "campaign.example.plan.alpha"
    assert payload["hypothesis"] == {"id": "hypothesis.example.plan.alpha"}
    assert payload["literature_query"] == {
        "provider_id": "provider.crossref",
        "rows": 5,
    }
    assert payload["engine"] == {
        "engine_id": "vasp.default",
        "family": "vasp",
        "method_profile_id": "vasp.dry_run.skeleton.v1",
    }
    assert payload["task"]["task_id"] == "task.example.plan.vasp.alpha"
    assert payload["evidence"]["claim_eligibility"] == "engineering_validation"
    assert payload["safety"] == {
        "literature_provider_call": False,
        "plugin_renderer_call": False,
        "runner_submission": False,
        "external_compute": False,
        "persistent_writes": False,
        "claim_release": "none",
    }


def test_validate_campaign_spec_cli_emits_validation_payload_from_inline_spec() -> None:
    runner = CliRunner()
    spec = {
        "schema_version": "chem_compute.campaign_plan_spec.v1",
        "campaign_id": "campaign.cli.validate.inline",
        "hypothesis": {
            "id": "hypothesis.cli.validate.inline",
            "text": "Candidate alpha may improve inline validation.",
        },
        "literature_query": {
            "query": "dry run oxide catalysis",
            "provider_id": "provider.crossref",
            "rows": 3,
        },
        "engine": {
            "engine_id": "chem_compute_vasp.dry_run",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "task": {
            "task_id": "task.cli.validate.inline",
            "requested_properties": ["dry_run_input_wiring"],
        },
    }

    result = runner.invoke(app, ["validate", "campaign-spec", "--spec", json.dumps(spec)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_spec_validation.v1"
    assert payload["valid"] is True
    assert payload["status"] == "pass"
    assert payload["campaign_id"] == "campaign.cli.validate.inline"
    assert payload["hypothesis"] == {"id": "hypothesis.cli.validate.inline"}
    assert payload["literature_query"] == {
        "provider_id": "provider.crossref",
        "rows": 3,
    }
    assert payload["engine"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["task"]["task_id"] == "task.cli.validate.inline"
    assert payload["safety"]["plugin_renderer_call"] is False


def test_validate_campaign_spec_cli_requires_exactly_one_spec_source(tmp_path: Path) -> None:
    runner = CliRunner()
    spec_file = tmp_path / "campaign_plan_spec.json"
    spec_file.write_text("{}", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "validate",
            "campaign-spec",
            "--spec",
            "{}",
            "--spec-file",
            str(spec_file),
        ],
    )

    assert result.exit_code == 2
    assert "provide exactly one of --spec or --spec-file" in result.output
