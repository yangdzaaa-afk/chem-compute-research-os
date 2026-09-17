from __future__ import annotations

from pathlib import Path

from chem_compute_core.contracts import (
    ClaimEligibility,
    EvidenceLevel,
    ProviderCapabilityKind,
)

from chem_compute_lit import CrossrefDryRunAdapter, CrossrefRecordedFixtureAdapter

_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "lit" / "crossref_works_recorded.json"
)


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
    assert result.records == [
        {
            "record_id": "crossref:10.1038/s41929-023-01008-0",
            "doi": "10.1038/s41929-023-01008-0",
            "title": "Electrochemical CO2 reduction with single-atom catalysts",
            "container_title": "Nature Catalysis",
            "published_year": 2023,
            "author_count": 2,
            "authors": ["Jane Q. Researcher", "Alex T. Chemist"],
            "source_type": "journal-article",
            "primary_evidence_candidate": True,
            "quality_notes": [],
        },
        {
            "record_id": "crossref:10.1021/example-editorial",
            "doi": "10.1021/example-editorial",
            "title": "Editorial: Perspectives on CO2 electrocatalysis",
            "container_title": "ACS Energy Letters",
            "published_year": 2022,
            "author_count": 1,
            "authors": ["Taylor Editor"],
            "source_type": "editorial",
            "primary_evidence_candidate": False,
            "quality_notes": [
                "Source type editorial is background-only and not primary claim evidence."
            ],
        },
    ]
    assert result.record_count == 2
    assert result.record_summary == {
        "record_count": 2,
        "primary_evidence_candidate_count": 1,
        "background_only_record_count": 1,
    }
    assert result.quality_notes == [
        "Normalized 2 Crossref fixture records without a live provider call.",
        "1 fixture record is marked background-only because its source type is editorial.",
    ]
    assert result.evidence.metadata["record_count"] == 2
    assert result.evidence.metadata["primary_evidence_candidate_count"] == 1
    assert result.evidence.metadata["background_only_record_count"] == 1


def test_crossref_dry_run_adapter_does_not_require_or_store_secret_values() -> None:
    adapter = CrossrefDryRunAdapter(mailto_env_var="CHEM_COMPUTE_CROSSREF_MAILTO")

    result = adapter.search_works(query="water oxidation")

    assert result.provider.secret_refs[0].secret_value is None
    assert "${CHEM_COMPUTE_CROSSREF_MAILTO}" in result.request.params.values()
    assert all("@" not in value for value in result.request.params.values())


def test_crossref_recorded_fixture_replay_returns_records_without_secrets() -> None:
    adapter = CrossrefRecordedFixtureAdapter(mailto_env_var="CHEM_COMPUTE_CROSSREF_MAILTO")

    result = adapter.replay_works_fixture(
        fixture_path=_FIXTURE_PATH,
        query="CO2 reduction catalyst",
        rows=2,
    )

    assert result.provider.provider_id == "provider.crossref"
    assert result.request.url == "https://api.crossref.org/works"
    assert result.request.params == {
        "query": "CO2 reduction catalyst",
        "rows": "2",
        "mailto": "${CHEM_COMPUTE_CROSSREF_MAILTO}",
    }
    assert result.fixture_ref == "fixtures/lit/crossref_works_recorded.json"
    assert result.fixture_sha256.startswith("sha256:")
    assert result.network_accessed is False
    assert result.secret_values_exposed is False
    assert result.evidence.level == EvidenceLevel.FIXTURE
    assert result.evidence.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert result.evidence.metadata["fixture_ref"] == result.fixture_ref
    assert result.evidence.metadata["fixture_sha256"] == result.fixture_sha256
    assert result.record_count == 2
    assert result.record_summary == {
        "record_count": 2,
        "primary_evidence_candidate_count": 1,
        "background_only_record_count": 1,
    }
    assert result.records[0]["record_id"] == "crossref:10.1038/s41929-023-01008-0"
    assert result.records[0]["primary_evidence_candidate"] is True
    assert result.records[1]["record_id"] == "crossref:10.1021/example-editorial"
    assert result.records[1]["primary_evidence_candidate"] is False
    assert all("@" not in str(record) for record in result.records)
