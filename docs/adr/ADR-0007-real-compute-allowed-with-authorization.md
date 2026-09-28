# ADR-0007-real-compute-allowed-with-authorization

## Status

Accepted for product execution; superseded for developer validation by ADR-0018

## Title

Real Compute Authorization

## Decision

Real compute is allowed when authorized and logged.

## Context

The user wants Codex to be able to run real compute during reconstruction, but reproducibility and safety require auditable authorization.

## Consequences

All Chem Compute product runs and persistent shared-infrastructure mutations
require `ComputeAuthorization` and `ComputeRun` registry updates. Bounded
developer validation is governed by ADR-0018 and uses an external concise
validation receipt.

## Codex instruction

Do not re-litigate this decision in ordinary product-execution tasks. ADR-0018
defines the developer-validation exception and its evidence boundary.
