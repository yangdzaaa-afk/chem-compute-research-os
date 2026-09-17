# PostgreSQL Campaign Ledger Authority Implementation Plan

**Goal:** Implement the current-source `chem_compute_core.campaign_ledger.v1` contract and an authorized PostgreSQL event-plus-projection adapter without crossing the real database hard gate or granting scientific, claim, or submit authority.

**Architecture:** Core owns pure immutable aggregate rules and hash-chain reconstruction. Ops owns migrations and a dedicated adapter that reuses the existing PostgreSQL metadata profile, authorization, SecretRef, psycopg, and migration boundaries. One transaction locks `(campaign_id, task_key)`, validates the expected version and idempotency request hash, appends an event, and updates a rebuildable projection.

**Reuse decision:** Reuse existing Chem Compute PostgreSQL primitives and locked `psycopg[binary] 3.3.4`; follow official PostgreSQL `READ COMMITTED`, row-lock, advisory-lock, unique-constraint, and `ON CONFLICT` semantics. Do not adopt SQLAlchemy/Alembic/event-sourcing frameworks or turn generic `metadata_records` into the ledger.

## Design

- Contract version: `chem_compute_core.campaign_ledger.v1`.
- Aggregate: `(campaign_id, task_key)` with version zero before registration and strictly increasing event versions thereafter.
- Operational states: `registered`, `authorized`, `submitted`, `running`, `scheduler_completed`, `collected`, `parsed`, `failed`, `cancelled`.
- Recovery after a terminal state creates a new aggregate with parent task/event hash lineage; no state rollback or reopen is permitted.
- Lineage, hashes, authorization refs, and evidence refs are append-only and hash-bound. Input hashes freeze at submission.
- Every non-initial transition requires and validates the exact prior event; registration exact-binds an existing non-self parent event when continuation lineage is declared.
- Registration, authorization, submission, scheduler progress, collection, and parsing each require their task/authorization/input/runner/submission/job/output/parser evidence before the corresponding state can be recorded.
- Allowed actions are derived by core rules and stored for audit only; they are not submission, science, or claim authorization.
- `qualified`, `claim_released`, scientific-success, publication-ready, and promotion outputs are forbidden.
- PostgreSQL tables: `campaign_transition_events` with primary-key `event_id`, aggregate version/idempotency uniqueness, and database-level `UPDATE`/`DELETE` rejection; plus rebuildable `campaign_current_projection` with primary key `(campaign_id, task_key)`.
- The transaction-scoped advisory lock key uses canonical unambiguous aggregate text and only serializes first projection creation/same-aggregate writers; row locks, versions, and unique constraints remain authoritative correctness checks rather than a fencing claim.
- Real PostgreSQL acceptance, server durability, concurrent-client behavior, installed MCP parity, Redis fencing, submission saga, and scientific/claim gates are outside `TASK-0172`.

## Execution Checklist

### Task 1: Freeze contract and RED tests

- [x] Add core models and exports.
- [x] Add legal/illegal transition, version, idempotency-hash, ref/evidence, terminal, parent, and forbidden-authority tests.
- [x] Add deterministic request/event golden hashes and replay/rebuild tests.

### Task 2: Add PostgreSQL migrations and adapter tests

- [x] Add migration-plan tests for dedicated event/projection tables, append-only trigger DDL, and rollback.
- [x] Add stateful-fake duplicate event-ID refusal; defer executed PostgreSQL event update/delete refusal to TASK-0173.
- [x] Add stateful fake connection/cursor coverage for authorization-before-connect, advisory/row lock ordering, prior/parent events, append/update, readback, idempotent replay, conflicts, typed read failures, and rollback/error paths.
- [x] Add adapter/client reconstruction and active-task discovery tests.

### Task 3: Implement the smallest production slice

- [x] Implement pure core preparation/rebuild helpers.
- [x] Implement ops migration factory and adapter using the existing PostgreSQL boundaries.
- [x] Keep generic metadata writes and existing public behavior unchanged.

### Task 4: Close current-source evidence

- [x] Update task/test/PR/OSS/capability/component/interface/risk/decision records once.
- [x] Run one focused core+ops matrix, touched Ruff/format, focused Mypy/compile, repository contracts, and diff check.
- [x] Run specification review followed by code-quality review and re-review fixes.
- [x] Commit `TASK-0172`; do not connect to PostgreSQL or start `TASK-0173` in the same commit.

## Acceptance Record

- Status: current-source implementation and evidence completed in `INIT-0324`; `TASK-0173` remains separate.
- Completion standard: one current-source immutable campaign-ledger contract and one authorized PostgreSQL adapter reject illegal/stale/conflicting transitions, preserve append-only lineage/hash evidence, reconstruct the current projection, and list active operational tasks while permanently denying science, claim, submit, and promotion authority.
- Verification method: focused pure and stateful fake-PostgreSQL tests plus touched static and repository checks.
- Deferred evidence: a fresh authorization and isolated real PostgreSQL validation under `TASK-0173` are required before WP-06 is accepted as durable-real.
