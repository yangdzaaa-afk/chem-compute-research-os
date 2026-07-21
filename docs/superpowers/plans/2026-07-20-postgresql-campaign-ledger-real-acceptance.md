# PostgreSQL Campaign Ledger Real Acceptance Plan

## Design

Use the committed TASK-0172 adapter without production redesign. Add one environment-gated real integration selector and one task-owned parameterized Python orchestrator. Reuse the current authorization/profile/migration abstractions, pinned PostgreSQL image, Docker CLI, psycopg, and PROM-T0025 runtime-normalization lessons. Do not add testcontainers, Docker SDK, pytest-postgresql, a second migration tool, or any new dependency.

## Execution Checklist

### Task 1: Freeze admission and evidence contracts

- [ ] Create the exact v1 authorization YAML and append-only execution JSONL.
- [ ] Freeze planned requests and canonical read/write/trigger-probe/migration/rollback command scopes.
- [ ] Add pure deterministic preflight and runtime-profile checker assertions.

### Task 2: Add the real selector and orchestrator

- [ ] Add the environment-gated campaign-ledger PostgreSQL selector.
- [ ] Add the parameterized preflight/execute/audit harness under the disposable task staging root.
- [ ] Run syntax, focused collection, Ruff/format, Mypy, PowerShell safety when applicable, and zero-connect preflight checks.

### Task 3: Execute one authorized v1 acceptance

- [ ] Produce two byte-identical preflight reports.
- [ ] Execute one final orchestrator with the exact hash and preserve immutable evidence.
- [ ] Stop and version the next attempt if any post-side-effect blocker occurs.

### Task 4: Audit and close

- [ ] Verify provider state, rollback, redaction, resource bounds, and exact cleanup independently.
- [ ] Update the required ledgers and capability/interface validation evidence without promotion.
- [ ] Run final focused/static/repository checks, obtain two-stage review, and commit one scoped TASK-0173 change.

## Acceptance Record

- Status: in progress; authorization and harness not yet created.
- Completion standard: one blocker-free authorized attempt plus independent cleanup audit.
- Verification method: deterministic preflight, source-backed real selector, structured audit, and repository closeout checks.
- Deferred boundary: no Redis, scheduler, installed MCP, shared database, science, claim release, or promotion.
