# ADR-0014 Route-Based Execution Documentation System

## Status

Accepted

## Context

This repository is expected to grow into a large computational chemistry Research OS. A fixed required-reading list for every task does not scale because later tasks would repeatedly load irrelevant architecture, governance, provider, legacy, and compute documents.

Large engineering projects commonly avoid one giant roadmap by using a short navigation entry point, tracked proposals or tasks, status states, scoped reading, and verification gates.

## Decision

Use a route-based documentation and execution system:

- `docs/ARCHITECTURE_MAP.md` is the navigation entry point.
- `docs/execution/TASK_REGISTRY.md` is the single source of truth for implementation sequencing, task status, required reading packs, completion standards, verification commands, and risk gates.
- `docs/03_CODEX_EXECUTION_PROTOCOL.md` defines how agents use the route and registry before editing.
- ADRs record irreversible architecture and governance decisions only.
- Execution ledgers record evidence, not current task state.
- Prompts and templates must reference the route-based flow.
- `tools/verify_repo_contracts.py` must check that the route and registry sections exist.

## Consequences

- Codex should read fewer irrelevant documents per task.
- Roadmap state stays centralized in `TASK_REGISTRY.md`.
- Long-term decisions remain separated from live task status.
- Future tasks must keep reading packs concise.
- Changes to the execution model require an ADR or explicit update to this ADR.

## Alternatives considered

- Create a new long roadmap document. Rejected because it would become another large file to keep in sync.
- Keep a fixed required-reading list in `AGENTS.md`. Rejected because it scales poorly as the project grows.
- Use only GitHub Issues for task state. Rejected for now because repository-local execution memory must work even when Codex is operating from files without live GitHub context.

## Validation/evidence

- Compared public practices from Kubernetes enhancements, Rust RFC/roadmap work, GitLab product flow, Python PEPs, Apache consensus/voting, and OpenStack specs/blueprints.
- Verified locally through repository contract checks.

## Supersedes

None

## Superseded by

None
