# ADR-0012 Scientific evidence and repair governance contracts

## Status

Accepted

## Context

The repository can support real implementation only if scientific claims and self-repair decisions have one shared governance model before engine packages begin producing results. Without this layer, VASP, Gaussian, MD, ML, literature, and campaign code could each interpret evidence strength, claim release, repair validation, and capability promotion differently.

External references shape the decision but do not become application architecture:

- W3C PROV and AiiDA reinforce that data, activities, agents, and provenance links must remain explicit.
- RO-Crate reinforces that evidence packets should remain packageable research objects.
- MLflow registry concepts reinforce that capability promotion must be explicit and auditable.

## Decision

Chem Compute will treat the following as first-class `chem_compute_core` governance contracts:

- `EvidenceRecord` and `EvidenceLedger`;
- `EvidenceLevel` and `ClaimEligibility`;
- `Claim`, `ClaimReleasePolicy`, and `ClaimReleaseDecision`;
- `ScientificRuleKernel` and `ReferenceState`;
- `DiffRecord`, `RollbackPlan`, `RepairAttempt`, and `CapabilityPromotion`.

Dry-runs, fixtures, parser replays, remote receipts, model predictions, and background literature cannot be silently promoted into accepted or externally released scientific results. They can support engineering validation, background context, or internal review only according to their eligibility ceiling.

Verified repair and capability promotion require a diff record, rollback plan, post-repair validation level, validation evidence refs, and explicit promotion target.

## Consequences

- Engine packages must emit evidence through core evidence contracts, not local claim/evidence schemas.
- Claim release state transitions must pass through `ClaimReleasePolicy`.
- Self-repair workflows remain auditable and reversible before any capability is promoted.
- Repository verification must check that these governance contracts are present, schema-backed, and registered.
- This ADR does not implement storage, UI review workflows, automatic repair agents, or real scientific claim release.
