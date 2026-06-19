# ADR-0013 Provider, secret, and source registry foundation

## Status

Accepted

## Context

Future literature, structure, molecule, dataset, and model integrations need a shared registry before adapters are implemented. The legacy project contains configured sources and tools, but those entries must be inventoried as candidate sources and compared against official APIs, maintained open-source clients, existing Chem Compute abstractions, and narrow new implementations.

The registry must not store credentials. It should record provider metadata, source capabilities, authentication scheme, environment variable names, license/rate-limit notes, and selected-option rationale.

## Decision

Chem Compute will add first-class core contracts for:

- `SecretRef`;
- `ProviderCapability`;
- `SourceProvider`;
- `SourceRegistry`.

The repository will keep `docs/execution/SOURCE_REGISTRY.md` as the human-readable source registry. `.env.example` may list optional provider environment variable names, but values must remain blank placeholders. Provider adapters remain future package-specific implementation work.

## Consequences

- Literature and structure provider integrations must register source metadata and secret references before implementation.
- Secret values remain outside the repository and are read only through approved environment variables or future secret-manager adapters.
- Old project provider configurations can be inventoried and compared, but not copied as authority or committed with secret values.
- Repository verification checks the registry, schemas, interface/component registration, and required provider environment placeholders.
