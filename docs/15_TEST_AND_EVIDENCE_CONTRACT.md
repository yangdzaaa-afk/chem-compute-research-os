# 15 Test and Evidence Contract

## Test layers

```text
contract tests       import and protocol stability
unit tests           pure logic
schema tests         JSON schema and Pydantic compatibility
plugin tests         engine plugin behavior with fixtures
integration tests    local services via docker compose
real_compute tests   authorized HPC/software execution
campaign tests       end-to-end DAG behavior
knowledge tests      ingestion/retrieval/evidence behavior
```

## Test evidence ledger

Every PR must update `docs/execution/TEST_EVIDENCE.md` with:

- command
- environment
- result
- failures
- whether failures are pre-existing
- artifact/log references when relevant

## Real compute tests

Real compute tests must be marked `real_compute` and require authorization. They must not run in default CI.

## Evidence levels

Test and development evidence must declare what it can support:

```text
background_only
engineering_validation
internal_review
accepted_claim
external_release
```

Dry-runs, fixtures, parser replays, remote receipts, model predictions, and background literature are useful engineering or review evidence. They are not accepted scientific-result evidence unless combined with eligible primary evidence and released through `ClaimReleasePolicy`.

## Fixtures

Fixtures must be:

- small
- license-safe
- artifact-registered when used for scientific evidence
- documented with source and expected behavior

## Acceptance for scientific changes

A scientific workflow change requires:

- benchmark or fixture
- expected outputs or sanity ranges
- method profile update
- gate update
- evidence log update

## Repair and capability promotion evidence

Self-repair records must include a `RepairAttempt` with:

- diff record
- rollback plan
- post-repair validation level
- validation commands
- validation evidence refs
- capability promotion record when a parser, validator, runner, method profile, or policy is promoted

Promotion to internal or production capability requires fixture replay or stronger validation.
