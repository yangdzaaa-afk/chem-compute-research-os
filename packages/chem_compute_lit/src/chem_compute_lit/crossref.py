from __future__ import annotations

from dataclasses import dataclass
import re

from chem_compute_core.contracts import (
    AuthScheme,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    ProviderCapability,
    ProviderCapabilityKind,
    ProviderSourceKind,
    SecretRef,
    SecretScope,
    SourceProvider,
)


CROSSREF_PROVIDER_ID = "provider.crossref"
CROSSREF_WORKS_URL = "https://api.crossref.org/works"


@dataclass(frozen=True, slots=True)
class DryRunRequest:
    method: str
    url: str
    params: dict[str, str]
    redacted: bool


@dataclass(frozen=True, slots=True)
class CrossrefDryRunResult:
    provider: SourceProvider
    request: DryRunRequest
    evidence: EvidenceRecord
    records: list[dict[str, object]]


class CrossrefDryRunAdapter:
    """Crossref metadata adapter that only emits a dry-run request preview."""

    def __init__(self, *, mailto_env_var: str = "CHEM_COMPUTE_CROSSREF_MAILTO") -> None:
        self.mailto_env_var = mailto_env_var
        self.provider = _crossref_provider(mailto_env_var=mailto_env_var)

    def search_works(self, *, query: str, rows: int = 5) -> CrossrefDryRunResult:
        rendered_query = query.strip()
        rendered_rows = str(int(rows))
        params = {
            "query": rendered_query,
            "rows": rendered_rows,
            "mailto": f"${{{self.mailto_env_var}}}",
        }
        request = DryRunRequest(
            method="GET",
            url=CROSSREF_WORKS_URL,
            params=params,
            redacted=True,
        )
        artifact_ref = DomainRef(
            ref_id=f"dry-run.crossref.works.{_slug(rendered_query)}.request",
            ref_type="artifact",
        )
        evidence = EvidenceRecord(
            evidence_id=f"evidence.dry-run.crossref.works.{_slug(rendered_query)}",
            level=EvidenceLevel.DRY_RUN,
            claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
            artifact_refs=[artifact_ref],
            extraction_method="dry-run.request-preview",
            summary="Crossref works query preview generated without network access or secret values.",
            limitations=[
                "Dry-run provider metadata is not a scientific result and cannot support claim release.",
                "No live Crossref request, source retrieval, or source quality gate was executed.",
            ],
            metadata={
                "provider_id": CROSSREF_PROVIDER_ID,
                "request_url": CROSSREF_WORKS_URL,
                "query": rendered_query,
                "rows": rendered_rows,
                "dry_run": True,
            },
        )
        return CrossrefDryRunResult(
            provider=self.provider,
            request=request,
            evidence=evidence,
            records=[],
        )


def _crossref_provider(*, mailto_env_var: str) -> SourceProvider:
    return SourceProvider(
        provider_id=CROSSREF_PROVIDER_ID,
        name="Crossref",
        kind=ProviderSourceKind.LITERATURE_METADATA,
        base_url="https://api.crossref.org",
        capabilities=[
            ProviderCapability(
                capability_id="crossref.works.search",
                kind=ProviderCapabilityKind.LITERATURE_SEARCH,
                description="Preview Crossref works metadata search requests.",
            ),
            ProviderCapability(
                capability_id="crossref.works.citation-metadata",
                kind=ProviderCapabilityKind.CITATION_METADATA,
                description="Preview Crossref citation metadata retrieval requests.",
            ),
        ],
        auth_scheme=AuthScheme.OPTIONAL_API_KEY,
        secret_refs=[
            SecretRef(
                secret_id="secret.crossref.mailto",
                env_var=mailto_env_var,
                scope=SecretScope.LOCAL_DEV,
                description="Optional contact email reference for Crossref polite pool requests.",
            )
        ],
        license_note="Crossref metadata and API terms must be checked before production ingestion.",
        rate_limit_note="Use Crossref polite pool guidance when live requests are enabled.",
        terms_url="https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        docs_url="https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        selected_option="official REST API dry-run adapter",
        selection_reason=(
            "Crossref official REST API is the canonical metadata source; a small dry-run "
            "adapter avoids adding a dependency before live network ingestion exists."
        ),
        metadata={
            "mode": "dry_run_only",
            "live_network_enabled": False,
        },
    )


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "query"
