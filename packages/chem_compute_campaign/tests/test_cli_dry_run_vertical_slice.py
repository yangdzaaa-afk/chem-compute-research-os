from __future__ import annotations

import json
from pathlib import Path

from chem_compute_campaign import (
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
)


def test_campaign_cli_payload_wires_lit_run_evidence_claim_and_projection(tmp_path) -> None:
    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.alpha",
        hypothesis_id="hypothesis.helper.alpha",
        hypothesis_text="Candidate alpha may improve a dry-run objective.",
        claim_text="Candidate alpha dry-run command wiring is inspectable.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.alpha",
        workdir=tmp_path,
    )

    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["literature"]["provider_id"] == "provider.crossref"
    assert payload["engine"] == {
        "engine_id": "vasp.default",
        "family": "vasp",
        "method_profile_id": "vasp.dry_run.skeleton.v1",
    }
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["run"]["status"] == "succeeded"
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["claim"]["state"] == "draft"
    assert payload["knowledge_projection"]["claim_support_gate"]["status"] == "pass"
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["persistent_writes"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_from_spec_wires_end_to_end_receipt(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))

    payload = build_campaign_dry_run_cli_payload_from_spec(spec, workdir=tmp_path)

    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["campaign_id"] == "campaign.example.plan.alpha"
    assert payload["hypothesis"]["id"] == "hypothesis.example.plan.alpha"
    assert payload["literature"]["request"]["params"]["query"] == "dry run oxide catalysis"
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["run"]["status"] == "succeeded"
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["claim"]["state"] == "draft"
    assert payload["knowledge_projection"]["claim_support_gate"]["status"] == "pass"
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["persistent_writes"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_from_spec_uses_literature_row_budget(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    spec["literature_query"]["rows"] = 3

    payload = build_campaign_dry_run_cli_payload_from_spec(spec, workdir=tmp_path)

    assert payload["literature"]["request"]["params"]["rows"] == "3"


def test_campaign_cli_payload_from_spec_uses_requested_properties(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    spec["task"]["requested_properties"] = ["formation_energy", "band_gap"]

    payload = build_campaign_dry_run_cli_payload_from_spec(spec, workdir=tmp_path)

    assert payload["task"]["requested_properties"] == ["formation_energy", "band_gap"]


def test_campaign_cli_payload_preserves_empty_requested_properties(tmp_path) -> None:
    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.empty",
        hypothesis_id="hypothesis.helper.empty",
        hypothesis_text="Candidate empty may improve a dry-run objective.",
        claim_text="Candidate empty dry-run command wiring is inspectable.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.empty",
        requested_properties=[],
        workdir=tmp_path,
    )

    assert payload["task"]["requested_properties"] == []
