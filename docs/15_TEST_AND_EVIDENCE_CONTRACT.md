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

Dry-runs, fixtures, parser replays, remote receipts, model predictions, and background literature are useful engineering or review evidence. They are not accepted scientific-result evidence unless combined with eligible primary evidence and released through `ClaimReleasePolicy`. Policy-specific `background_only_levels` and `engineering_only_levels` cap the effective eligibility used by release decisions; a caller cannot bypass those ceilings by placing a stronger `claim_eligibility` value on the record.

## Persisted evidence package v1

`chem_compute_core.evidence_store.v1` persists the existing `EvidencePackage` boundary without changing its evidence level or claim-eligibility ceiling. A persisted `EvidencePackageDocument` must bind output artifact refs, log refs, validation refs and statuses, authorization receipt refs, source citation refs, limitations, and a verified provenance graph ref. `chem_compute_ops.ArtifactBackedEvidenceStore` may persist only through `ArtifactStore`, must reject unauthorized writes before provenance reads, and must verify the exact input/output/log/validation/authorization role refs plus package node through `ProvenanceStore` before write and after read.

Stable serialization, content and manifest hashes, canonical bytes, non-empty and unique refs, evidence-ceiling revalidation, lower-store read/write receipt identity and integrity, media/role identity, exact provenance storage-ref binding, and provenance-package linkage are contract-tested. Read helpers recompute and revalidate a projection with `read_only=true`, empty side effects, and `claim_release_performed=false`. Persistence alone cannot create a claim, release a claim, qualify a scientific result, or promote a capability.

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

Durable repair re-entry additionally requires one content-bound recovery branch with the trigger failure, repair admission and attempt, patch artifact, rollback plan, reproduce evidence, focused-fix evidence, contract/regression evidence, validation commands/result, capability-restore decision, and re-entry decision. The same re-entry decision must bind the resumed execution event and any later completion event. A completed event without these bindings remains `completion_observed`, not verified success.

Repair approval permits resume only. It must preserve prior failure/cancellation history and cannot replace mainline state or imply capability promotion.

Promotion to internal or production capability requires fixture replay or stronger validation.
