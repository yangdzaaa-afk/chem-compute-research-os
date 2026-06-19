# ADR-0004-data-platform-postgres-minio-qdrant-nats-redis

## Status

Accepted

## Title

Production Data Platform

## Decision

Use PostgreSQL, MinIO/S3, Qdrant, NATS JetStream, and Redis.

## Context

The system needs durable metadata/provenance, immutable artifact storage, vector retrieval, durable worker events, and short-lived coordination.

## Consequences

PostgreSQL and MinIO are authoritative. Qdrant and Redis are rebuildable. NATS carries durable workflow events.

## Codex instruction

Do not re-litigate this decision in ordinary implementation tasks. If a task discovers strong evidence that this ADR is wrong, create a new ADR that supersedes it and record the reason in `docs/execution/DECISION_LOG.md`.
