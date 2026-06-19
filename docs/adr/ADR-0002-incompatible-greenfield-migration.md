# ADR-0002-incompatible-greenfield-migration

## Status

Accepted

## Title

Incompatible Greenfield Migration

## Decision

Legacy import paths and CLIs are not preserved.

## Context

The old systems contain duplicated infrastructure and unstable boundaries. Compatibility shims would preserve accidental architecture.

## Consequences

The new project uses only `chem_compute_*` packages and the `chem-compute` CLI.

## Codex instruction

Do not re-litigate this decision in ordinary implementation tasks. If a task discovers strong evidence that this ADR is wrong, create a new ADR that supersedes it and record the reason in `docs/execution/DECISION_LOG.md`.
