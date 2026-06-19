from __future__ import annotations

from chem_compute_core.contracts import (
    ClaimEligibility,
    EvidenceLevel,
    ProviderCapabilityKind,
)

from chem_compute_lit import CrossrefDryRunAdapter


def test_crossref_dry_run_adapter_emits_provider_metadata_and_non_claim_evidence() -> None:
    adapter = CrossrefDryRunAdapter(mailto_env_var="CHEM_COMPUTE_CROSSREF_MAILTO")

    result = adapter.search_works(query="CO2 reduction catalyst", rows=3)

    assert result.provider.provider_id == "provider.crossref"
    assert result.provider.capabilities[0].kind == ProviderCapabilityKind.LITERATURE_SEARCH
    assert result.provider.secret_refs[0].env_var == "CHEM_COMPUTE_CROSSREF_MAILTO"
    assert result.provider.secret_refs[0].secret_value is None
    assert result.request.method == "GET"
    assert result.request.url == "https://api.crossref.org/works"
    assert result.request.params == {
        "query": "CO2 reduction catalyst",
        "rows": "3",
        "mailto": "${CHEM_COMPUTE_CROSSREF_MAILTO}",
    }
    assert result.request.redacted is True

    assert result.evidence.level == EvidenceLevel.DRY_RUN
    assert result.evidence.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert (
        result.evidence.artifact_refs[0].ref_id
        == "dry-run.crossref.works.co2-reduction-catalyst.request"
    )
    assert "not a scientific result" in result.evidence.limitations[0].lower()
    assert result.records == []


def test_crossref_dry_run_adapter_does_not_require_or_store_secret_values() -> None:
    adapter = CrossrefDryRunAdapter(mailto_env_var="CHEM_COMPUTE_CROSSREF_MAILTO")

    result = adapter.search_works(query="water oxidation")

    assert result.provider.secret_refs[0].secret_value is None
    assert "${CHEM_COMPUTE_CROSSREF_MAILTO}" in result.request.params.values()
    assert all("@" not in value for value in result.request.params.values())
