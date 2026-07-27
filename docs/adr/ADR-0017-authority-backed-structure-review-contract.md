# ADR-0017: Authority-backed structure review contract

## Status

Accepted

## Context

The existing shared final-input approval contract validates caller-supplied objects for internal consistency, but there is no engine-neutral contract that resolves structure-review requirements from trusted authority snapshots, verifies typed evidence read receipts, preserves reviewer authority, or deterministically reduces backend and reviewer findings. Implementing this separately in VASP would duplicate shared evidence and gate ownership and would let manual and pre-submit entrypoints drift.

The immediate approved scope is a side-effect-free Core contract. It does not parse or render engine files, invoke reviewers, persist evidence, materialize inputs, authorize compute, or submit scheduler jobs.

## Decision

`chem_compute_core` owns one versioned structure-review contract family with:

- immutable request, resolved-requirement, authority-resolution, typed evidence-envelope, render/reviewer receipt, composite receipt, and consumption-result models;
- resolver protocols that obtain required task family, profiles, reviewer roster, issuer trust, revisions, and actual content hashes from trusted sources rather than caller claims;
- a pure deterministic reducer that fails closed for missing backend, view, reviewer, authority, or evidence and permanently fails any receipt containing a `high` or `critical` finding;
- a pure consumer that revalidates receipt integrity against current subject, candidate, requirements, authority, runtime, and time bindings and derives `stale` without rewriting history;
- permanent P0 boundaries: structure review never authorizes execution, materialization, runner dispatch, scientific success, claim release, or capability promotion.

`chem_compute_vasp` and other engine packages own raw parsing, rendering, task-family rules, profiles, and application services. MCP handlers remain thin adapters and cannot issue authoritative review decisions.

The implementation reuses the repository's Pydantic v2 model and trust-boundary reconstruction patterns. Canonical content uses the established sorted compact JSON convention, while structure floating-point semantics are first quantized to integer units. OCI descriptors, in-toto, TUF, W3C PROV, RO-Crate, and AiiDA are behavior references only. RFC 8785 is not adopted in this slice because adding a dependency is a separate hard boundary and the approved payload avoids unquantized floating-point canonicalization.

## Consequences

- Engine packages can share one review receipt and consumption contract without importing each other or duplicating evidence infrastructure.
- Caller-provided task family, profile, issuer, revision, and hash values remain comparison-only claims.
- Corrected inputs or authority state require a new immutable receipt; a prior failure cannot be waived, downgraded, or rewritten.
- Fixture validation can prove contract behavior only. Product authority stores, renderer processes, reviewer providers, local artifact writes, immutable staging, scheduler admission, and real integration remain separately gated.
- The receipt may support engineering input review but cannot establish adsorption stability, defect charge state, NEB barriers, VASP success, scientific success, or claim eligibility.

## Related documents

- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`
- `docs/12_VALIDATION_AND_GATE_CONTRACT.md`
- `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- `docs/execution/readiness/TASK-0191.md`
- `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\04_SLICE_CARDS\SLICE-CORE-004-structure-review-contract.md`
