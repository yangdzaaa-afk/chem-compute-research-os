from __future__ import annotations

from chem_compute_campaign import build_campaign_dry_run_cli_payload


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
    assert payload["run"]["status"] == "succeeded"
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["claim"]["state"] == "draft"
    assert payload["knowledge_projection"]["claim_support_gate"]["status"] == "pass"
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["persistent_writes"] is False
    assert list(tmp_path.iterdir()) == []
