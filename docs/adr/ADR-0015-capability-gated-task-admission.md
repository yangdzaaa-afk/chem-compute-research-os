# ADR-0015 Capability-gated task admission

## Status

Accepted

## Context

The repository already has foundation contracts, evidence ceilings, dry-run orchestration, fixture replay, and a route-based task registry. The remaining governance gap is that downstream implementation work can still appear "ready" or "completed" even when required upstream capabilities are only dry-run, fixture-only, or otherwise not promotable for downstream dependency use.

Historical task execution, local implementation success, dry-run receipts, fixture replay, integration wiring, and capability promotion are not the same thing. Without an explicit task-admission layer, Codex can continue to advance locally writable downstream tasks that do not shorten the real critical path and later require refactoring once missing upstream capability clusters are connected.

## Decision

The repository will add a capability-gated task admission layer on top of the existing task registry and execution protocol.

This layer requires every non-trivial task to record:

- dependency analysis;
- closure analysis;
- mock and dry-run debt analysis;
- mainline eligibility;
- allowed action mode;
- verification requirement;
- promotion target.

The repository will track capability maturity in `docs/execution/CAPABILITY_REGISTRY.md` and require Task Readiness Reports plus promotion-aware registry updates before a capability may be treated as a dependable upstream for mainline work.

## Consequences

- `TASK_REGISTRY.md` remains the execution-history source of truth, but no longer implies capability maturity by itself.
- `CAPABILITY_REGISTRY.md` becomes the source of truth for dependency usability, closure level, mock debt, and promotion readiness.
- Completed P7 or receipt/detail tasks must not be mistaken for promoted upstream capability.
- Dry-run, no-op, fixture, and parser replay paths remain engineering validation unless stronger evidence is recorded.
- Repository verification will check the presence of the admission protocol, capability registry, and readiness templates, but will stay lightweight rather than becoming a full markdown schema engine.
