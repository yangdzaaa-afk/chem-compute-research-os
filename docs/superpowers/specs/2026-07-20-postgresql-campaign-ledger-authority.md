# PostgreSQL Campaign Ledger Authority Design

## Design

### Scope and boundary

`TASK-0172` implements the current-source contract and adapter half of WP-06. `TASK-0173` will separately authorize and validate a real isolated PostgreSQL namespace. This split is mandatory because a database connection, service/container startup, migration, or write is a real-infrastructure hard gate.

The ledger is authoritative only for operational campaign-task facts. It cannot assert submission permission, scheduler truth that was not supplied as evidence, scientific qualification, claim release, publication readiness, or capability promotion.

### Ownership and reuse

- `chem_compute_core` owns immutable `chem_compute_core.campaign_ledger.v1` models and pure transition, hashing, merge, and replay rules.
- `chem_compute_ops` owns PostgreSQL migrations and the authorized adapter.
- Existing `MetadataStoreProfile`, SecretRef resolution, schema scoping, migration-history hashing, authorization-before-connect, and psycopg 3.3.4 behavior are reused.
- Existing P0 lifecycle events and replay reducers are behavior references, not durable authority.
- The generic `metadata_records` table is not expanded into an implicit campaign database.
- No SQLAlchemy, Alembic, event-sourcing framework, Redis, or second migration/control plane is added.

### Aggregate and lifecycle

The authoritative aggregate key is `(campaign_id, task_key)`. Its operational lifecycle is monotonic:

`registered -> authorized -> submitted -> running -> scheduler_completed -> collected -> parsed`

The adapter also accepts `submitted -> scheduler_completed` when a short job was never observed in `running`. `failed` and `cancelled` are terminal. Recovery or continuation creates a new task aggregate and exact-binds its parent campaign/task/event hash; a terminal aggregate is never reopened.

The contract does not contain `qualified`, `claim_released`, `scientifically_successful`, `publication_ready`, or a submit-permission state. A `parsed` projection has no ledger-owned next action; later scientific and claim services must perform their own independently versioned gates.

### Immutable evidence and lineage

Each transition binds:

- campaign ID, task key, expected/current aggregate version, previous/current operational state, action, actor, reason, and explicit occurrence time;
- idempotency key and canonical request SHA-256;
- previous event SHA-256 and current event SHA-256;
- parent campaign/task/event references for continuation;
- scheduler job lineage and runner/submission receipt references;
- typed input and output SHA-256 references;
- authorization and evidence references;
- the derived allowed operational actions.

Existing lineage, hashes, and authorization/evidence references are append-only. A stable reference cannot be removed or rebound to a different value. Input bindings cannot change after submission; output bindings can only be added by collection/parsing transitions. Event hashes bind canonical JSON, the contract version, aggregate/version/state/action data, all cumulative refs, and the previous event hash.

Every operational advance also has a minimum evidence shape. Registration requires task/plan lineage. Authorization adds a new authorization decision or receipt. Submission requires cumulative authorization and input hashes plus new runner, submission, and scheduler-job receipts. Running or scheduler completion requires cumulative submission evidence plus a new scheduler observation. Collection adds output hashes. Parsing requires collected output plus new parser evidence. Failure and cancellation remain reasoned terminal facts and do not fabricate missing evidence.

After the first event, the transition API requires the exact prior event. It revalidates the prior event's canonical hash, derives the expected projection from that event, and compares the full cached projection before accepting a new transition. Replay locks the aggregate key, rejects any repeated idempotency key event, and applies the same evidence/ref rules to the first and later events. A child aggregate rejects self-parenting; the PostgreSQL adapter requires the declared parent event to exist with the exact campaign/task/event hash before registering the child.

### PostgreSQL authority

Dedicated tables are used:

- `campaign_transition_events`: append-only events with deterministic `event_id=event_sha256`, unique `(campaign_id, task_key, aggregate_version)` and `(campaign_id, task_key, idempotency_key)` constraints, request/event hash fields, and a database-level trigger or equivalent role policy that rejects `UPDATE` and `DELETE`.
- `campaign_current_projection`: one rebuildable row with primary key `(campaign_id, task_key)` and current version/state, allowed actions, last event ID/hash, lineage, hashes, and authorization/evidence refs.

The adapter uses `READ COMMITTED`. In one transaction it obtains an aggregate-scoped transaction advisory lock derived from canonical, length-unambiguous `(contract_version, campaign_id, task_key)` text, reads the projection with `SELECT ... FOR UPDATE`, exact-loads its prior event, validates any declared parent event, checks idempotency and expected version, applies the pure transition rule, inserts the event, and inserts/updates the projection. The advisory lock serializes first-row creation and same-aggregate writers only; it is not durable fencing. Unique constraints, the projection row lock, and expected-version checks remain the final correctness boundary. The projection is a cache of the event authority and must be reproducible byte-for-byte from ordered events.

For an existing `(campaign_id, task_key, idempotency_key)`:

- equal `request_sha256` returns the existing event/projection as an idempotent replay without a write;
- different `request_sha256` returns `idempotency_key_conflict` and performs no write.

An expected-version mismatch returns `aggregate_version_conflict`. Illegal state/action/ref changes fail before event insertion. Authorization denial or secret resolution failure occurs before any database connection where the existing boundary permits it.

### Read projections

The adapter exposes exact aggregate read, event-chain read/reconstruction, and active-task discovery. Active tasks are only projections in `submitted` or `running`; the result carries job lineage and evidence but is not a scheduler-status assertion or submit permission. Authorization refusal remains an empty read, while secret, PostgreSQL, JSON, contract, or replay corruption raises a typed sanitized read failure and can never masquerade as “no active task.” WP-11 will migrate heartbeats to use this projection together with a fresh queue observation.

### Verification and hard limits

`TASK-0172` uses pure and stateful fake-PostgreSQL tests only. The tests prove the append-only trigger is present in migration DDL, but do not execute PostgreSQL `UPDATE`/`DELETE`; that provider-level rejection is a mandatory `TASK-0173` assertion. Adapter restart means constructing a new adapter/client over the same persisted fake rows and reconstructing the projection; it does not mean restarting a PostgreSQL server. `TASK-0173` must create a fresh authorization, namespace, deterministic two-pass preflight, real migration/write/read/client-restart/replay/rollback audit, trigger mutation refusal, and preserved evidence before WP-06 can be accepted against real infrastructure.

## Execution Checklist

### Contract and pure rules

- [x] Add immutable aggregate, transition request/event/result, lineage/hash, and projection models.
- [x] Add a strict operational transition matrix and derived allowed actions.
- [x] Add canonical request/event hashes, append-only ref merging, prior-event validation, and event-chain reconstruction.
- [x] Add RED/GREEN tests for legal paths, direct short-job completion, terminal states, regressions, forbidden science/claim fields, stale versions, ref rebinding, broken hash chains, parent lineage, and evidence-free advancement.

### PostgreSQL adapter

- [x] Add dedicated event/projection migrations through the existing migration contract.
- [x] Prove duplicate `event_id` refusal in the stateful fake and assert the append-only `UPDATE`/`DELETE` trigger DDL; execute the real trigger refusal in TASK-0173.
- [x] Add one authorized transaction path with advisory lock, projection row lock, prior/parent event checks, idempotency check, event append, and projection update.
- [x] Add exact aggregate/event reads, projection reconstruction, active-task discovery, and typed sanitized read failures.
- [x] Preserve generic metadata-store semantics and fail before connection on denied authorization or unresolved secrets.

### Validation and closeout

- [x] Pass focused core and ops tests, touched Ruff/format, focused Mypy/compile, repository contracts, and diff check.
- [x] Record the official PostgreSQL/psycopg/internal reuse decision and affected interface/capability/risk records once.
- [x] Run specification review and then code-quality review; fix every blocker and re-review.
- [x] Commit one scoped `TASK-0172` slice without database/container/network activity, Redis, submission, science, claim release, installed MCP sync, or promotion.
- [ ] Open `TASK-0173` only after `TASK-0172` is clean and committed, with a fresh real-compute/database authorization and isolated namespace.

## Acceptance Record

- Status: completed for current repository source in `INIT-0324`; `TASK-0173` remains a separate closeout boundary.
- Completion standard for `TASK-0172`: current repository source can deterministically validate and prepare monotonic campaign transitions, persist them through one authorized PostgreSQL transaction contract, reconstruct projections from ordered events, discover active operational tasks, and reject stale/conflicting/illegal/rebinding requests without exposing science, claim, or submit authority.
- Verification method: pure contract fixtures, stateful fake-PostgreSQL connection/cursor fixtures, source imports, and focused static/repository checks. No installed or real infrastructure evidence is admissible for this task.
- Current evidence: `TEST-0726` records `42 passed, 1 skipped`; the expected skip is the isolated real-PostgreSQL acceptance reserved for `TASK-0173`. Touched static checks, repository contracts, and final specification/public-API/code-quality re-reviews pass.
- Remaining WP-06 boundary: real isolated PostgreSQL migration/write/read/client-restart/idempotency/trigger-refusal/concurrency/rollback evidence remains `TASK-0173`; WP-06 and audit items 19/21/22/29 must remain partial until that task passes.
