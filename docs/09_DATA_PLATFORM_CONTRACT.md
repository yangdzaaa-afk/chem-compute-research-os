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
