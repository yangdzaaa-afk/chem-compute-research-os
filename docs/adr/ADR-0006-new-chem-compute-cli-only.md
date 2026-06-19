# ADR-0006-new-chem-compute-cli-only

## Status

Accepted

## Title

Single New CLI

## Decision

Use only `chem-compute` as public CLI.

## Context

Multiple CLIs caused duplicated behavior and inconsistent validation.

## Consequences

All public commands are grouped under `chem-compute`. CLI remains thin and delegates to application services.

## Codex instruction

Do not re-litigate this decision in ordinary implementation tasks. If a task discovers strong evidence that this ADR is wrong, create a new ADR that supersedes it and record the reason in `docs/execution/DECISION_LOG.md`.
