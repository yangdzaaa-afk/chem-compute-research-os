# 09 Data Platform Contract

## Deployment choice

The production data plane is:

```text
PostgreSQL      authoritative metadata, facts, provenance, workflow state
MinIO / S3      immutable artifact lake
Qdrant          vector retrieval index
NATS JetStream  durable event stream and worker coordination
Redis           short-lived cache, leases, throttles, locks
```

## Source of truth

PostgreSQL and MinIO are the recovery base. Qdrant, Redis, search indexes, and optional graph projections must be rebuildable.

## PostgreSQL responsibilities

- entity IDs
- task and campaign state
- plugin registry snapshots
- artifact receipt metadata
- provenance events
- claims and hypotheses
- knowledge graph nodes/edges
- method profiles
- compute authorization records
- execution ledgers if mirrored from docs

## MinIO/S3 responsibilities

- raw input bundles
- raw output bundles
- logs
- trajectories
- model weights
- datasets
- source documents
- evidence packets
- immutable reports

## Qdrant responsibilities

- semantic search over literature chunks
- semantic search over logs/reports
- hypothesis memory retrieval
- claim/evidence retrieval
- candidate similarity search when appropriate

Qdrant records must include back-pointers to authoritative PostgreSQL IDs and artifact IDs.

## NATS JetStream responsibilities

- workflow event publication
- worker queues
- retryable asynchronous processing
- artifact processing events
- ingest events
- status broadcasts

### Lifecycle event bus v1

- The formal port is `chem_compute_core.lifecycle_event_bus.v1`; logical topic ownership remains in `LifecycleEventTopic` and `LifecycleEventStream`.
- Each broker profile explicitly versions its subject namespace, stream-name prefix, retention age, message count, byte limit, duplicate window, maximum message size, storage type, replica count, target environment, authorization reference, and side-effect level.
- Wire subjects use the registered namespace, lifecycle stream, and a SHA-256-derived ordering-key token. The full logical topic, object reference, authorization refs, and event content remain in the canonical envelope and headers rather than leaking the raw ordering key into the subject.
- Registration and publication require exact adapter-profile binding and an authorization ticket at or above the profile's side-effect level. Registration reserves bounded stream/message/storage capacity; publication binds its authorization receipt to the exact event content hash.
- NATS message IDs enforce duplicate refusal within the configured window. Expected-last-subject-sequence headers plus contiguous envelope sequence numbers enforce optimistic per-object ordering; wrong topic/stream, object kind, lifecycle state, ordering key, profile, ticket, resource budget, or sequence is rejected before a write.
- Stream registration is create-or-verify only. Existing configuration drift is rejected; server-owned `_nats.*` metadata may be normalized, but Chem Compute or other user metadata may not change. Streams deny direct delete and purge through their registered config.
- `SecretRef` is the only credential-reference shape. The built-in local profile requires separate provisioner, publisher, and replay-reader user/password references and six pairwise-distinct runtime values; the reader receives only Stream-info/direct-get/inbox permissions. Shared profiles require TLS, environment-backed credentials, explicit shared-infrastructure admission, and `P4` or higher. The local profile is `P3`, `127.0.0.1` only, one replica, and cannot claim shared readiness.
- JetStream remains durable transport, not workflow or scientific state authority. `PROM-T0009` starts no consumer, performs no replay, mutates no authoritative state, and grants no claim release or capability promotion. `PROM-T0010` may perform an authorization-gated direct-read projection rebuild and divergence check without starting a consumer, acknowledging messages, replaying side effects, or mutating authoritative state. Durable recovery/re-entry and consumer lifecycle remain owned by `PROM-T0011` and `PROM-T0012`.

### Durable recovery reconstruction v1

- The formal shared contract is `chem_compute_core.durable_recovery_reconstruction.v1`. Core owns the failure-family enum, versioned retry-policy binding, complete repair-verification evidence, and immutable per-branch recovery facts; ops reconstructs those facts from validated durable envelopes and campaign consumes only the core branch model.
- A durable replay receipt now carries a read-only recovery reconstruction bound to its replay receipt ref, broker event-set SHA-256, canonical reconstruction-event SHA-256, and explicit per-object retry policy/version. The policy set is part of the replay authorization-request hash. Missing classification, failure evidence, retry policy, recovery proposal, one distinct authorization ref per retry, repair admission, reproduce/focused/contract evidence, patch, rollback plan, capability-restore decision, re-entry decision, or completion evidence is a blocker.
- `COMPLETED` after failure or cancellation is only `completion_observed` until the recovery branch proves its retry limit, authorization, evidence, and re-entry bindings. Failed, cancelled, timed-out, and repair history is retained; `mainline_state_replacement_allowed` is always false.
- This contract reconstructs and gates metadata only. It starts no consumer, acknowledges no message, dispatches no runner, retries no task, writes no authoritative state, releases no claim, and promotes no capability. Consumer admission, idempotency, shutdown/rollback, shared broker operation, and promotion remain under `PROM-T0012`.

## Redis responsibilities

- non-authoritative cache
- run leases
- rate limits
- short-lived locks
- API/session cache

Redis must not be required for disaster recovery.

## Optional graph projection

If graph analytics outgrow PostgreSQL edges, the project may add Neo4j or another graph engine as a projection. This requires an ADR. The authoritative graph still remains in PostgreSQL unless a future ADR changes the rule.

## Schema migration

All database schema changes require:

- migration file
- rollback statement or recovery procedure
- data backfill plan if needed
- test evidence
- update to `docs/execution/INTERFACE_REGISTRY.md` when interfaces change
