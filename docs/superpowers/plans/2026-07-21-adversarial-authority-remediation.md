# Adversarial Authority Remediation Plan

## Design

Repair the confirmed defects at their existing ownership boundaries. Core remains the only authority for claim release, fencing, submission, and shared contracts; ops supplies atomic Redis implementations; knowledge may assemble qualification inputs but must delegate release to `ClaimReleasePolicy`; VASP may qualify only a complete, unique, method-profile-bound scientific gate set. Preserve prior run files as immutable history and append explicit invalidation or downgrade records instead of deleting or relabeling them. No new dependency, public contract version, scientific default, installed-runtime sync, or real infrastructure action is admitted.

## Execution Checklist

### Task 1: Freeze adversarial regressions

- [x] Prove a different lease owner cannot release with another owner's token.
- [x] Prove submission without both matching fencing tokens is blocked.
- [x] Prove Redis key tuples cannot collide and history/rate-limit updates use atomic provider operations.
- [x] Prove a reused Saga idempotency key cannot bypass request, authorization, profile, or payload validation.

### Task 2: Restore authority and scientific completeness

- [x] Prove a retired alias still exposed as canonical is installed-runtime drift.
- [x] Prove fabricated knowledge qualification data cannot bypass core claim-release policy.
- [x] Prove VASP qualification requires five unique gate kinds bound to one method profile and content hash.

### Task 3: Correct overstated evidence

- [x] Append corrections for TASK-0183 and TASK-0187 authorization-timeline defects while preserving original records.
- [x] Downgrade dependent TASK-0185/TASK-0186, capability/interface, Redis acceptance, and 37-item closure claims only as far as the invalid evidence requires.
- [x] Record the confirmed defects and residual real-validation boundaries in the risk and execution ledgers.

### Task 4: Validate and close

- [x] Run each focused RED selector before production edits and the same selector GREEN afterward.
- [x] Run affected package suites, touched-file Ruff/format checks, and repository contract verification.
- [x] Audit the scoped diff, mark TASK-0188 complete only from recorded evidence, and create one local commit without pushing.

## Acceptance Record

- Status: completed locally in `INIT-0339` / `TEST-0742`.
- Completion standard: all confirmed adversarial paths fail closed; no duplicate claim-release authority remains; historical evidence is preserved with explicit corrections; no unsupported capability or 37-item closure claim survives.
- Verification method: focused adversarial tests, affected package suites, static checks, repository contracts, and append-only evidence audit.
- Deferred boundary: no real Redis, installed-runtime sync, SSH/Slurm, VASP execution, database/object-store write, claim publication, capability promotion, or production readiness claim.
- Verification result: adversarial `29 passed`; affected knowledge/VASP `105 passed`; Redis ops `3 passed, 1 skipped`; touched Ruff/format and repository contracts pass. The broader core run remains non-green at `768 passed, 20 failed, 3 skipped` in untouched areas and is recorded rather than waived.
