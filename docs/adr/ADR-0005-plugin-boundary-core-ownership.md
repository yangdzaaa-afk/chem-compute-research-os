# ADR-0005-plugin-boundary-core-ownership

## Status

Accepted

## Title

Core Ownership and Engine Plugin Boundaries

## Decision

Core owns common infrastructure; engines own only engine-specific science.

## Context

The old system duplicated CAS, remote runners, validators, and approvals across engines.

## Consequences

All engines implement the core plugin contract. Cross-engine orchestration belongs in campaign.

## Codex instruction

Do not re-litigate this decision in ordinary implementation tasks. If a task discovers strong evidence that this ADR is wrong, create a new ADR that supersedes it and record the reason in `docs/execution/DECISION_LOG.md`.
