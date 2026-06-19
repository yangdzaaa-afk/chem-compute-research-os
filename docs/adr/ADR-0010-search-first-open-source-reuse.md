# ADR-0010: Search-First Open-Source Reuse

## Status

Accepted

## Context

Chem Compute Research OS is a large greenfield rewrite. Many required capabilities already exist in mature scientific and infrastructure projects. Rebuilding standard parsers, adapters, data handling utilities, trajectory analysis tools, or validation primitives wastes effort and increases maintenance risk.

At the same time, ungoverned copying creates license, attribution, security, and architecture risks. The system must reuse external work deliberately while preserving Chem Compute's package boundaries and provenance model.

## Decision

Codex must perform an open-source reuse check before implementing any non-trivial feature.

Codex may reuse open-source work through dependencies, optional dependencies, adapters, behavior references, test fixtures/oracles, or vendor-copy. Vendor-copy requires explicit approval, compatible license evidence, attribution, and notice updates.

Every reuse check must be recorded in `docs/execution/OSS_REUSE_LEDGER.md`. Accepted dependencies must be recorded in `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`.

## Consequences

- Commodity functionality should come from mature maintained projects when possible.
- Chem Compute code should focus on Research OS-specific integration, provenance, policy, campaign logic, and scientific decision governance.
- License and attribution obligations become explicit review items.
- Codex cannot silently invent a new implementation when a proven library exists without recording the rationale.

## Related documents

- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
- `docs/execution/OSS_REUSE_LEDGER.md`
- `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`
