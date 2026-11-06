from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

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
    record_count: int
    record_summary: dict[str, int]
    quality_notes: list[str]


@dataclass(frozen=True, slots=True)
class CrossrefRecordedFixtureReplayResult:
    provider: SourceProvider
    request: DryRunRequest
    evidence: EvidenceRecord
    records: list[dict[str, object]]
    record_count: int
    record_summary: dict[str, int]
    quality_notes: list[str]
    fixture_ref: str
    fixture_sha256: str
    network_accessed: bool
    secret_values_exposed: bool


class CrossrefDryRunAdapter:
    """Crossref metadata adapter that only emits a dry-run request preview."""

    def __init__(self, *, mailto_env_var: str = "CHEM_COMPUTE_CROSSREF_MAILTO") -> None:
        self.mailto_env_var = mailto_env_var
        self.provider = _crossref_provider(mailto_env_var=mailto_env_var)

    def search_works(self, *, query: str, rows: int = 5) -> CrossrefDryRunResult:
        rendered_query = query.strip()
        rendered_rows = str(int(rows))
        records = _normalize_fixture_records(_CROSSREF_WORKS_FIXTURE[: int(rows)])
        record_summary = _record_summary(records)
        quality_notes = _quality_notes(record_summary)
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
                "record_count": record_summary["record_count"],
                "primary_evidence_candidate_count": record_summary[
                    "primary_evidence_candidate_count"
                ],
                "background_only_record_count": record_summary["background_only_record_count"],
            },
        )
        return CrossrefDryRunResult(
            provider=self.provider,
            request=request,
            evidence=evidence,
            records=records,
            record_count=record_summary["record_count"],
            record_summary=record_summary,
            quality_notes=quality_notes,
        )


class CrossrefRecordedFixtureAdapter:
    """Crossref works replay adapter backed by a recorded local fixture."""

    def __init__(self, *, mailto_env_var: str = "CHEM_COMPUTE_CROSSREF_MAILTO") -> None:
        self.mailto_env_var = mailto_env_var
        self.provider = _crossref_provider(mailto_env_var=mailto_env_var)

    def replay_works_fixture(
        self,
        *,
        fixture_path: str | Path,
        query: str,
        rows: int = 5,
    ) -> CrossrefRecordedFixtureReplayResult:
        path = Path(fixture_path)
        fixture_bytes = path.read_bytes()
        fixture_sha256 = f"sha256:{hashlib.sha256(fixture_bytes).hexdigest()}"
        payload = json.loads(fixture_bytes.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Crossref fixture payload must be a JSON object")
        if payload.get("provider_id") != CROSSREF_PROVIDER_ID:
            raise ValueError("Crossref fixture provider_id must be provider.crossref")
        raw_items = payload.get("items")
        if not isinstance(raw_items, list):
            raise ValueError("Crossref fixture items must be a list")
        items: list[dict[str, object]] = []
        for index, item in enumerate(raw_items):
            if not isinstance(item, dict):
                raise ValueError(f"Crossref fixture items[{index}] must be an object")
            items.append(item)

        rendered_query = query.strip()
        rendered_rows = str(int(rows))
        records = _normalize_fixture_records(items[: int(rows)])
        record_summary = _record_summary(records)
        quality_notes = _quality_notes(record_summary)
        request = DryRunRequest(
            method="GET",
            url=CROSSREF_WORKS_URL,
            params={
                "query": rendered_query,
                "rows": rendered_rows,
                "mailto": f"${{{self.mailto_env_var}}}",
            },
            redacted=True,
        )
        fixture_ref = _fixture_ref(path)
        artifact_ref = DomainRef(
            ref_id=f"fixture.crossref.works.{_slug(rendered_query)}.recorded",
            ref_type="artifact",
        )
        evidence = EvidenceRecord(
            evidence_id=f"evidence.fixture.crossref.works.{_slug(rendered_query)}",
            level=EvidenceLevel.FIXTURE,
            claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
            artifact_refs=[artifact_ref],
            extraction_method="recorded-fixture.replay",
            summary="Crossref works fixture replay normalized recorded metadata without network access.",
            limitations=[
                "Recorded fixture replay is engineering validation only and cannot support claim release.",
                "No live Crossref request, source retrieval, or protected fulltext access was executed.",
            ],
            metadata={
                "provider_id": CROSSREF_PROVIDER_ID,
                "request_url": CROSSREF_WORKS_URL,
                "query": rendered_query,
                "rows": rendered_rows,
                "fixture_ref": fixture_ref,
                "fixture_sha256": fixture_sha256,
                "network_accessed": False,
                "secret_values_exposed": False,
                "record_count": record_summary["record_count"],
                "primary_evidence_candidate_count": record_summary[
                    "primary_evidence_candidate_count"
                ],
                "background_only_record_count": record_summary["background_only_record_count"],
            },
        )
        return CrossrefRecordedFixtureReplayResult(
            provider=self.provider,
            request=request,
            evidence=evidence,
            records=records,
            record_count=record_summary["record_count"],
            record_summary=record_summary,
            quality_notes=quality_notes,
            fixture_ref=fixture_ref,
            fixture_sha256=fixture_sha256,
            network_accessed=False,
            secret_values_exposed=False,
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


def _fixture_ref(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.name


_CROSSREF_WORKS_FIXTURE: tuple[dict[str, object], ...] = (
    {
        "DOI": "10.1038/s41929-023-01008-0",
        "title": ["Electrochemical CO2 reduction with single-atom catalysts"],
        "container-title": ["Nature Catalysis"],
        "type": "journal-article",
        "published": {"date-parts": [[2023, 10, 1]]},
        "author": [
            {"given": "Jane Q.", "family": "Researcher"},
            {"given": "Alex T.", "family": "Chemist"},
        ],
    },
    {
        "DOI": "10.1021/example-editorial",
        "title": ["Editorial: Perspectives on CO2 electrocatalysis"],
        "container-title": ["ACS Energy Letters"],
        "type": "editorial",
        "published": {"date-parts": [[2022, 6, 15]]},
        "author": [{"given": "Taylor", "family": "Editor"}],
    },
)

_BACKGROUND_ONLY_SOURCE_TYPES = {"editorial", "comment", "news", "news-item", "review"}


def _normalize_fixture_records(
    records: Sequence[dict[str, object]],
) -> list[dict[str, object]]:
    normalized_records: list[dict[str, object]] = []
    for record in records:
        doi = str(record["DOI"]).lower()
        source_type = str(record.get("type", "unknown"))
        quality_notes: list[str] = []
        primary_evidence_candidate = source_type not in _BACKGROUND_ONLY_SOURCE_TYPES
        if not primary_evidence_candidate:
            quality_notes.append(
                f"Source type {source_type} is background-only and not primary claim evidence."
            )
        normalized_records.append(
            {
                "record_id": f"crossref:{doi}",
                "doi": doi,
                "title": _first_string(record.get("title")),
                "container_title": _first_string(record.get("container-title")),
                "published_year": _published_year(record.get("published")),
                "author_count": len(_authors(record.get("author"))),
                "authors": _authors(record.get("author")),
                "source_type": source_type,
                "primary_evidence_candidate": primary_evidence_candidate,
                "quality_notes": quality_notes,
            }
        )
    return normalized_records


def _record_summary(records: list[dict[str, object]]) -> dict[str, int]:
    record_count = len(records)
    primary_evidence_candidate_count = sum(
        1 for record in records if bool(record["primary_evidence_candidate"])
    )
    background_only_record_count = record_count - primary_evidence_candidate_count
    return {
        "record_count": record_count,
        "primary_evidence_candidate_count": primary_evidence_candidate_count,
        "background_only_record_count": background_only_record_count,
    }


def _quality_notes(record_summary: dict[str, int]) -> list[str]:
    return [
        f"Normalized {record_summary['record_count']} Crossref fixture records without a live provider call.",
        (
            f"{record_summary['background_only_record_count']} fixture record is marked "
            "background-only because its source type is editorial."
        ),
    ]


def _first_string(value: object) -> str:
    if isinstance(value, list) and value:
        first = value[0]
        if isinstance(first, str):
            return first
    return ""


def _authors(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    authors: list[str] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        given = str(item.get("given", "")).strip()
        family = str(item.get("family", "")).strip()
        full_name = " ".join(part for part in (given, family) if part)
        if full_name:
            authors.append(full_name)
    return authors


def _published_year(value: object) -> int | None:
    if not isinstance(value, dict):
        return None
    date_parts = value.get("date-parts")
    if not isinstance(date_parts, list) or not date_parts:
        return None
    first = date_parts[0]
    if not isinstance(first, list) or not first:
        return None
    year = first[0]
    return int(year) if isinstance(year, int) else None
