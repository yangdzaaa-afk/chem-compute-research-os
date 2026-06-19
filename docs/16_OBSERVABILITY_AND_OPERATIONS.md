# 16 Observability and Operations

## Runtime observability

Every long-running operation should emit:

- structured logs
- provenance events
- status events
- metrics where available
- artifact receipts for logs and outputs

## Health checks

`chem-compute ops health` must check:

- PostgreSQL connection
- MinIO/S3 bucket access
- Qdrant availability
- NATS JetStream availability
- Redis availability
- plugin discovery
- runner profiles
- configured secrets presence without printing secrets

## Run status

Run status must be queryable by:

- campaign ID
- task ID
- run ID
- runner profile
- plugin
- hypothesis
- artifact

## Incident recording

Operational incidents must be recorded in `docs/execution/RISK_REGISTER.md` or a future incident ledger with:

- impact
- root cause
- mitigation
- affected artifacts/runs
- follow-up task IDs
