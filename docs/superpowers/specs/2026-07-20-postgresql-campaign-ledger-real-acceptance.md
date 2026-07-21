# PostgreSQL Campaign Ledger Real Acceptance

## Design

`TASK-0173` validates the already committed campaign-ledger contract on one ephemeral, loopback-only PostgreSQL 18.4 runtime. It does not redesign the adapter or broaden authority. One task-owned Python orchestrator must build a deterministic preflight report, compare two byte-identical staging runs, re-verify the report immediately before the first side effect, start one exact container, execute one current-source integration selector, preserve sanitized evidence, and remove only the task-owned runtime.

The selector must use the production authorization, migration, adapter, receipt, and replay code. It must not substitute raw SQL for adapter behavior except for explicitly authorized append-only trigger refusal probes and independent audit queries. A fresh adapter instance represents application-client restart. A test-only adapter subclass may inject a failure after the event insert and before projection upsert so the real PostgreSQL transaction can prove rollback without altering production code or schema.

The immutable runtime profile is:

- profile: `campaign-ledger.postgresql.task-0173-v1`
- target: `database:postgresql:task-0173-v1`
- database/schema: `chem_compute_task0173_v1` / `task_0173_v1`
- container/port: `chem-compute-task0173-postgresql-v1` / `127.0.0.1:55428`
- image: `postgres:18-alpine` at `sha256:9a8afca54e7861fd90fab5fdf4c42477a6b1cb7d293595148e674e0a3181de15`
- storage: 256 MiB tmpfs at `/var/lib/postgresql`, zero Docker volumes or binds
- resources: 2 CPUs, 512 MiB memory, 16 MiB database ceiling, 45 minutes

Success remains an isolated validation result. It cannot grant scheduler submission, Redis fencing, scientific qualification, claim release, shared production use, or capability promotion.

## Execution Checklist

### No-side-effect admission

- [ ] Bind the full Git commit, raw porcelain status, source/harness/test hashes, authorization file hash, exact profile/namespace, fixed image configuration, resource limits, expiry, and cleanup target.
- [ ] Reject stale secrets, occupied port, existing container/evidence root, image/config drift, non-loopback routing, volume/bind/auto-remove drift, unauthorized commands, or missing output markers.
- [ ] Validate every planned transition and exact migration/rollback/read/write/trigger-probe command before a connection.
- [ ] Run the same preflight twice and require identical bytes and SHA-256.

### Authorized runtime

- [ ] Create the final evidence root only after the final in-memory preflight matches the approved hash.
- [ ] Start exactly one bounded container and record a sanitized normalized runtime profile before database tests.
- [ ] Apply migration target 2 through `PostgresqlMetadataStoreAdapter` and execute the campaign ledger selector through current source.
- [ ] Prove trigger `UPDATE` and `DELETE` refusal, same-request committed/idempotent race, same-version commit/conflict race, stale/conflicting/terminal refusal, parent lookup, active-task read, fresh-client event rebuild, injected partial-write rollback, and migration rollback to version 0.
- [ ] Preserve pytest output, database audit, normalized runtime state, logs, container events, evidence hashes, and the final structured audit.

### Cleanup and closeout

- [ ] Verify migration history count zero and absence of campaign event/projection tables plus append-only trigger/function after rollback.
- [ ] Verify PostgreSQL 18.4, database below 16 MiB, zero secret occurrences, exact container removal, released port, and zero task-owned volumes.
- [ ] Preserve any failed post-side-effect attempt and require a new versioned authorization/namespace before retry.
- [ ] Record compute/test/task/capability/interface/risk evidence without promoting the capability.

## Acceptance Record

- Status: pending authorization and deterministic preflight.
- Completion standard: all runtime, contract, audit, redaction, resource, and cleanup assertions pass in one immutable authorized attempt.
- Verification method: source-backed integration selector, structured evidence, and independent post-run audit.
- Remaining boundary: WP-07 to WP-11 remain separate hard gates.
