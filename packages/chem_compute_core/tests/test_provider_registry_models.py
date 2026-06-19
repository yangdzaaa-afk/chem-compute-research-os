from __future__ import annotations

import pytest
from chem_compute_core.contracts import (
    AuthScheme,
    DomainRef,
    ProviderCapability,
    ProviderCapabilityKind,
    ProviderSourceKind,
    SecretRef,
    SecretScope,
    SourceProvider,
    SourceRegistry,
)
from pydantic import ValidationError


def test_secret_ref_uses_environment_reference_without_secret_value() -> None:
    secret = SecretRef(
        secret_id="secret.crossref.mailto",
        env_var="CHEM_COMPUTE_CROSSREF_MAILTO",
        scope=SecretScope.LOCAL_DEV,
        description="Contact email for polite Crossref access.",
    )

    assert secret.ref() == DomainRef(ref_id="secret.crossref.mailto", ref_type="secret_ref")
    with pytest.raises(ValidationError):
        SecretRef(
            secret_id="secret.bad",
            env_var="CHEM_COMPUTE_BAD_TOKEN",
            scope=SecretScope.LOCAL_DEV,
            secret_value="do-not-store-this",
        )


def test_source_provider_records_capabilities_without_binding_secret_values() -> None:
    provider = SourceProvider(
        provider_id="provider.crossref",
        name="Crossref",
        kind=ProviderSourceKind.LITERATURE_METADATA,
        base_url="https://api.crossref.org",
        capabilities=[
            ProviderCapability(
                capability_id="crossref.works.query",
                kind=ProviderCapabilityKind.LITERATURE_SEARCH,
                description="Search publication metadata.",
            )
        ],
        auth_scheme=AuthScheme.OPTIONAL_API_KEY,
        secret_refs=[
            SecretRef(
                secret_id="secret.crossref.mailto",
                env_var="CHEM_COMPUTE_CROSSREF_MAILTO",
                scope=SecretScope.LOCAL_DEV,
            )
        ],
        license_note="Metadata terms must be checked before production ingestion.",
        rate_limit_note="Respect polite pool and provider terms.",
        selected_option="official API adapter",
        selection_reason="Official API is the canonical integration path.",
    )

    assert provider.ref() == DomainRef(ref_id="provider.crossref", ref_type="source_provider")
    assert provider.capabilities[0].kind == ProviderCapabilityKind.LITERATURE_SEARCH


def test_source_registry_rejects_duplicate_providers_and_secret_values() -> None:
    provider = SourceProvider(
        provider_id="provider.materials-project",
        name="Materials Project",
        kind=ProviderSourceKind.STRUCTURE_DATABASE,
        base_url="https://api.materialsproject.org",
        capabilities=[
            ProviderCapability(
                capability_id="materials.summary.search",
                kind=ProviderCapabilityKind.STRUCTURE_RETRIEVAL,
                description="Retrieve crystal structure summaries.",
            )
        ],
        auth_scheme=AuthScheme.API_KEY,
        secret_refs=[
            SecretRef(
                secret_id="secret.materials-project.api-key",
                env_var="CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
                scope=SecretScope.LOCAL_DEV,
            )
        ],
        license_note="Check Materials Project API terms before production use.",
        rate_limit_note="Respect provider quotas.",
        selected_option="official API adapter",
        selection_reason="Official API is better than scraping or legacy endpoint wrappers.",
    )

    registry = SourceRegistry(registry_id="source-registry.default", providers=[provider])

    assert registry.ref() == DomainRef(ref_id="source-registry.default", ref_type="source_registry")
    with pytest.raises(ValidationError):
        SourceRegistry(registry_id="source-registry.duplicate", providers=[provider, provider])


def test_provider_requires_source_selection_reason() -> None:
    with pytest.raises(ValidationError):
        SourceProvider(
            provider_id="provider.incomplete",
            name="Incomplete",
            kind=ProviderSourceKind.STRUCTURE_DATABASE,
            capabilities=[
                ProviderCapability(
                    capability_id="incomplete.fetch",
                    kind=ProviderCapabilityKind.STRUCTURE_RETRIEVAL,
                    description="Incomplete provider.",
                )
            ],
            auth_scheme=AuthScheme.NONE,
            license_note="Unknown",
            selected_option="",
            selection_reason="",
        )
