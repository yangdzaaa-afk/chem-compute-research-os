# ADR-0007-real-compute-allowed-with-authorization

## Status

Accepted

## Title

Real Compute Authorization

## Decision

Real compute is allowed when authorized and logged.

## Context

The user wants Codex to be able to run real compute during reconstruction, but reproducibility and safety require auditable authorization.

## Consequences

All real compute requires ComputeAuthorization and ComputeRun registry updates.

## Codex instruction

Do not re-litigate this decision in ordinary implementation tasks. If a task discovers strong evidence that this ADR is wrong, create a new ADR that supersedes it and record the reason in `docs/execution/DECISION_LOG.md`.
