# PostgreSQL Campaign Ledger Real Acceptance Plan

## Design

Use the committed TASK-0172 adapter without production redesign. Add one environment-gated real integration selector and one task-owned parameterized Python orchestrator. Reuse the current authorization/profile/migration abstractions, pinned PostgreSQL image, Docker CLI, psycopg, and PROM-T0025 runtime-normalization lessons. Do not add testcontainers, Docker SDK, pytest-postgresql, a second migration tool, or any new dependency.

## Execution Checklist

### Task 1: Freeze admission and evidence contracts

- [x] Create the exact authorization YAML and append-only execution JSONL (final v3 after preserved v1/v2).
- [x] Freeze planned requests and canonical read/write/trigger-probe/migration/rollback command scopes.
- [x] Add pure deterministic preflight and runtime-profile checker assertions.

### Task 2: Add the real selector and orchestrator

- [x] Add the environment-gated campaign-ledger PostgreSQL selector.
- [x] Add the parameterized preflight/execute/audit harness under the disposable task staging root.
- [x] Run syntax, focused collection, Ruff/format, and zero-connect preflight checks.

### Task 3: Execute one authorized acceptance

- [x] Produce two byte-identical preflight reports.
- [x] Execute one final orchestrator with the exact hash and preserve immutable evidence.
- [x] Stop and version the next attempt if any post-side-effect blocker occurs.

### Task 4: Audit and close

- [x] Verify provider state, rollback, redaction, resource bounds, and exact cleanup independently.
- [x] Update the required ledgers and capability/interface validation evidence without promotion.
- [x] Run final focused/static checks and commit one scoped TASK-0173 change.

## Acceptance Record

- Status: completed for isolated authorized profile only (`TEST-0727`, final audit sha256 `38e64bbceea8c6327165797a6c18f14ffa24f199c4e65551e49201aa5afe211c`).
- Completion standard: one blocker-free authorized attempt plus independent cleanup audit.
- Verification method: deterministic preflight, source-backed real selector, structured audit, and repository closeout checks.
- Deferred boundary: no Redis, scheduler, installed MCP, shared database, science, claim release, or promotion.
