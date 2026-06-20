from __future__ import annotations

import pytest

from chem_compute_campaign import (
    build_campaign_plan_cli_payload,
    build_campaign_spec_validation_cli_payload,
)


def _plan_spec() -> dict[str, object]:
    return {
        "schema_version": "chem_compute.campaign_plan_spec.v1",
        "campaign_id": "campaign.plan.alpha",
        "hypothesis": {
            "id": "hypothesis.plan.alpha",
            "text": "Candidate alpha may improve dry-run selectivity.",
        },
        "literature_query": {
            "query": "dry run oxide catalysis",
            "provider_id": "provider.crossref",
            "rows": 5,
        },
        "engine": {
            "engine_id": "vasp.default",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "task": {
            "task_id": "task.plan.vasp.alpha",
            "requested_properties": ["dry_run_input_wiring"],
        },
    }


def test_campaign_plan_payload_builds_inspectable_dry_run_plan_from_json_spec() -> None:
    payload = build_campaign_plan_cli_payload(_plan_spec())

    assert payload["schema_version"] == "chem_compute.cli.campaign_plan.v1"
    assert payload["campaign_id"] == "campaign.plan.alpha"
    assert payload["hypothesis"] == {
        "id": "hypothesis.plan.alpha",
        "text": "Candidate alpha may improve dry-run selectivity.",
    }
    assert payload["literature_query"] == {
        "query": "dry run oxide catalysis",
        "provider_id": "provider.crossref",
        "rows": 5,
    }
    assert payload["engine"] == {
        "engine_id": "vasp.default",
        "family": "vasp",
        "method_profile_id": "vasp.dry_run.skeleton.v1",
    }
    assert payload["task"] == {
        "task_id": "task.plan.vasp.alpha",
        "method_profile_id": "vasp.dry_run.skeleton.v1",
        "requested_properties": ["dry_run_input_wiring"],
    }
    assert payload["workflow"]["graph_id"] == "campaign.plan.alpha.plan.workflow"
    assert payload["workflow"]["node_ids"] == [
        "hypothesis_refine",
        "literature_query_plan",
        "engine_task_plan",
        "claim_review",
    ]
    assert payload["workflow"]["edges"] == [
        {
            "source": "hypothesis_refine",
            "target": "literature_query_plan",
            "relation": "hypothesis_to_literature_query",
        },
        {
            "source": "literature_query_plan",
            "target": "engine_task_plan",
            "relation": "literature_context_to_engine_task",
        },
        {
            "source": "engine_task_plan",
            "target": "claim_review",
            "relation": "planned_task_to_claim_review",
        },
    ]
    assert payload["evidence"] == {
        "level": "dry_run",
        "claim_eligibility": "engineering_validation",
        "claim_release": "none",
    }
    assert payload["safety"] == {
        "literature_provider_call": False,
        "plugin_renderer_call": False,
        "runner_submission": False,
        "external_compute": False,
        "persistent_writes": False,
        "claim_release": "none",
    }


def test_campaign_plan_payload_rejects_missing_required_json_spec_fields() -> None:
    spec = _plan_spec()
    engine = dict(spec["engine"])  # type: ignore[arg-type]
    engine.pop("method_profile_id")
    spec["engine"] = engine

    with pytest.raises(ValueError, match=r"engine\.method_profile_id"):
        build_campaign_plan_cli_payload(spec)


def test_campaign_spec_validation_payload_reports_valid_dry_run_spec() -> None:
    payload = build_campaign_spec_validation_cli_payload(_plan_spec())

    assert payload == {
        "schema_version": "chem_compute.cli.campaign_spec_validation.v1",
        "valid": True,
        "status": "pass",
        "campaign_id": "campaign.plan.alpha",
        "hypothesis": {"id": "hypothesis.plan.alpha"},
        "literature_query": {
            "provider_id": "provider.crossref",
            "rows": 5,
        },
        "engine": {
            "engine_id": "vasp.default",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "task": {
            "task_id": "task.plan.vasp.alpha",
            "requested_properties": ["dry_run_input_wiring"],
        },
        "evidence": {
            "level": "dry_run",
            "claim_eligibility": "engineering_validation",
            "claim_release": "none",
        },
        "safety": {
            "literature_provider_call": False,
            "plugin_renderer_call": False,
            "runner_submission": False,
            "external_compute": False,
            "persistent_writes": False,
            "claim_release": "none",
        },
    }


def test_campaign_spec_validation_rejects_noncanonical_vasp_engine_id() -> None:
    spec = _plan_spec()
    engine = dict(spec["engine"])  # type: ignore[arg-type]
    engine["engine_id"] = "chem_compute_vasp.dry_run"
    spec["engine"] = engine

    with pytest.raises(ValueError, match=r"engine\.engine_id must be 'vasp.default'"):
        build_campaign_spec_validation_cli_payload(spec)


def test_campaign_spec_validation_rejects_unsupported_vasp_method_profile_id() -> None:
    spec = _plan_spec()
    engine = dict(spec["engine"])  # type: ignore[arg-type]
    engine["method_profile_id"] = "vasp.relax.legacy.v1"
    spec["engine"] = engine

    with pytest.raises(
        ValueError,
        match=r"engine\.method_profile_id must be 'vasp\.dry_run\.skeleton\.v1'",
    ):
        build_campaign_spec_validation_cli_payload(spec)


def test_campaign_spec_validation_rejects_unsupported_literature_provider_id() -> None:
    spec = _plan_spec()
    literature_query = dict(spec["literature_query"])  # type: ignore[arg-type]
    literature_query["provider_id"] = "provider.openalex"
    spec["literature_query"] = literature_query

    with pytest.raises(
        ValueError,
        match=r"literature_query\.provider_id must be 'provider\.crossref'",
    ):
        build_campaign_spec_validation_cli_payload(spec)


def test_campaign_spec_validation_rejects_zero_literature_rows() -> None:
    spec = _plan_spec()
    literature_query = dict(spec["literature_query"])  # type: ignore[arg-type]
    literature_query["rows"] = 0
    spec["literature_query"] = literature_query

    with pytest.raises(
        ValueError,
        match=r"literature_query\.rows must be a positive integer",
    ):
        build_campaign_spec_validation_cli_payload(spec)
