# Task Readiness Report

task_id: TASK-0184
task_title: Shared-production PostgreSQL/Redis promotion review (registry-only)
task_type: L2_capability_slice promotion review only
allowed_action_mode: promotion_review_only
promotion_target: deny shared production; optional bounded promoted_internal for exact isolated profiles

## Scope

- No adapter code changes.
- No new database/Redis containers or shared infrastructure.
- Review only: `capability.campaign.postgresql_ledger_authority` (IF-0164) and `capability.campaign.redis_fenced_lease` (IF-0165), plus relationship to already-promoted `IF-0154` metadata adapter.

## Evidence base

- PostgreSQL campaign ledger: TASK-0172/0173, TEST-0726/0727, INIT-0324/0325, final audit sha256 `38e64bbceea8c6327165797a6c18f14ffa24f199c4e65551e49201aa5afe211c`, isolated loopback PostgreSQL 18.4 only.
- Redis fenced lease: TASK-0174/0175, TEST-0728/0729, INIT-0326/0327, preflight sha256 `75915388cc8bc34274f5bd6bad39318c3879c3673107d97a28f3223f6bcbf5b8`, isolated loopback Redis 7 only.
- Storage metadata foundation already internal: PROM-T0028-001 / IF-0154.

## Decisions

### TASK-0184-001 PostgreSQL campaign ledger

- from: authorized_real_validated / candidate
- to: promoted_internal / internal for **exact isolated profile use only**
- deny: promoted_production, shared-production HA/TLS/backup, multi-tenant authority
- rationale: isolated real trigger/concurrency/rollback/cleanup evidence supports bounded internal reuse under fresh tickets; shared production operational evidence is absent.

### TASK-0184-002 Redis fenced lease

- from: authorized_real_validated / candidate
- to: promoted_internal / internal for **exact isolated profile use only**
- deny: promoted_production, shared Redis cluster, multi-region/HA
- rationale: isolated concurrent fencing and cleanup evidence supports bounded internal reuse; shared production ops absent.

## Acceptance

- Status: completed as registry-only review.
- Shared production promotion: **denied**.
- Bounded internal promotion: **approved** with explicit remaining blockers.
