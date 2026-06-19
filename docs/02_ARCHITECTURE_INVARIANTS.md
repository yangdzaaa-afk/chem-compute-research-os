# 02 Architecture Invariants

These rules are stronger than ordinary implementation preferences. A PR that violates them is architecturally invalid.

## I. Single ownership of common infrastructure

The following components must have exactly one implementation family in `chem_compute_core`:

- artifact store abstraction
- provenance event model
- content-addressed artifact receipt
- compute authorization model
- gate result model
- plugin registry
- workflow DAG primitives
- remote runner ports
- schema registry
- CLI command registry helpers
- secret redaction and secret scanning interfaces
- error taxonomy

Engine packages may extend these abstractions, but must not duplicate them.

## II. Greenfield incompatibility

Legacy paths, legacy module names, and legacy CLIs are intentionally unsupported. If old code is imported for analysis, it must be placed outside production packages and treated as migration input, not runtime dependency.

Forbidden production imports include:

```text
scripts.*
automation.*
gaussian_automation.*
cas_md_automation.*
vasp_calculDFT.*
machine_learning.*  # old package only; new package is chem_compute_ml
```

## III. Explicit scientific defaults

Every method profile must declare:

- engine family
- software version assumptions
- input parameters
- convergence criteria
- known limitations
- validator gates
- citation/evidence requirements
- version

No hidden scientific default is allowed.

## IV. Provenance completeness

Every released claim must be traceable to:

- source task specification
- exact input bundle artifact IDs
- run authorization ID
- compute runner profile
- raw output artifacts
- parser version
- analysis version
- validation gate results
- human or agent review record
- evidence ledger
- claim release policy decision
- reference state used for release

## IV-A. Evidence eligibility

Dry-run outputs, fixtures, parser replays, remote receipts, model predictions, and background literature are not real scientific-result evidence by themselves. They must be recorded with their evidence level and cannot be promoted to accepted or externally released claims unless paired with eligible primary evidence and approved by `ClaimReleasePolicy`.

## V. Real compute auditability

Real compute may be executed, but every execution must be authorized, budgeted, logged, and attached to artifacts. A failed compute run is still a first-class provenance event.

## VI. Rebuildable projections

Qdrant collections, Redis cache state, and optional graph projections must be rebuildable. PostgreSQL plus MinIO artifacts are the authoritative recovery base.

## VII. CLI single surface

All user-facing commands must be under `chem-compute`. Package-specific CLIs are forbidden unless they are private test fixtures.

## VIII. Agent memory through files

Architectural decisions, execution outcomes, risks, and component ownership must be recorded in repository files. Do not rely on conversation history.
