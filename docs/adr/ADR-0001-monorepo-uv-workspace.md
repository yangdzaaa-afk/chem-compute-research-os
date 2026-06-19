# ADR-0001-monorepo-uv-workspace

## Status

Accepted

## Title

Monorepo uv Workspace

## Decision

Use one greenfield monorepo with uv workspace and multiple packages.

## Context

The system requires strong cross-package contracts and one shared lockfile while keeping package boundaries explicit.

## Consequences

All development occurs in one repository. Each package owns a bounded context. Dependency direction is enforced by AGENTS.md, docs, tests, and review.

## Codex instruction

Do not re-litigate this decision in ordinary implementation tasks. If a task discovers strong evidence that this ADR is wrong, create a new ADR that supersedes it and record the reason in `docs/execution/DECISION_LOG.md`.
