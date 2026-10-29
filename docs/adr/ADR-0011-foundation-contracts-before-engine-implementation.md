# ADR-0011 Foundation contracts before engine implementation

## Status

Accepted

## Context

The Research OS is intended to become a real operating repository, not only a generated architecture document. The highest-risk failure mode is allowing VASP, Gaussian, MD, ML, campaign, and knowledge packages to grow incompatible domain objects, method-profile formats, workflow nodes, provenance records, and artifact references before the shared core contracts are stable.

The scientific Python ecosystem already contains mature projects for major parts of the lower layers:

- AiiDA for computational workflow management and provenance concepts.
- atomate2/jobflow/custodian for materials workflows, VASP execution patterns, task documents, and recovery/error handling.
- pymatgen and ASE for structures, input/output, and calculator abstractions.
- cclib for computational chemistry log parsing.
- MDAnalysis, MDTraj, and OpenMM for molecular dynamics analysis and execution APIs.

These projects should shape adapters and behavior references. They should not force Chem Compute to abandon its package boundaries, compute authorization, artifact/provenance contracts, or knowledge/evidence model.

## Decision

Chem Compute will establish a minimal foundation contract layer in `chem_compute_core` before deep engine implementation:

- stable `DomainRef` references for cross-component linking;
- `ScientificSystem` and `MethodProfile` contracts for explicit scientific defaults;
- explicit `Quantity` values with units and quantity kinds;
- `ArtifactRole`, `RunStatus`, and `ProvenanceEventKind` enums;
- `WorkflowGraph`, `WorkflowNode`, and `WorkflowEdge` contracts for planning boundaries;
- `ProvenanceEvent` contracts binding tasks, runs, authorizations, artifacts, and gate results.

Chem Compute will also strengthen `tools/verify_repo_contracts.py` so the local and CI validation path rejects production imports that break package boundaries, engine-to-engine dependencies, forbidden legacy/non-production imports, and public CLI entry points outside `chem_compute_cli`.

This foundation is intentionally not a full workflow engine, artifact store, database schema, or real compute runner implementation. It is a set of contracts and guardrails that prevents downstream packages from inventing incompatible local models or bypassing the agreed package graph.

## Consequences

- Engine packages must express work through core task/profile/system/artifact/provenance references.
- Engine packages must depend on `chem_compute_core` only; cross-engine composition remains in future campaign-level code.
- Real execution implementations remain future work and must pass through core authorization, runner, artifact, and provenance ports.
- Heavy scientific dependencies should be added only behind package-owned adapters or optional extras after per-feature reuse decisions.
- Import-boundary rules are enforced by repository verification before implementation work can merge.
- Future ADRs may approve direct dependencies or adapters for AiiDA, atomate2/jobflow/custodian, pymatgen, ASE, cclib, MDAnalysis, MDTraj, OpenMM, or related projects.
- The first production vertical slice should implement one narrow workflow through these contracts instead of expanding architecture documents further.

## Runner submission clarification / TASK-0394 / 2026-10-29

The existing core dispatcher contract owns explicit pre-submission rejection,
uncertain submission and status-response binding. Campaign reuses that status
validation rather than owning a duplicate validator. A valid run identifier
survives an unavailable initial observation; the receipt declares SUBMITTED
with unverified-observation metadata. Ordinary exceptions and post-submission
transaction failures cannot prove that no execution exists. Only
RunnerSubmissionRejectedError guarantees rejection before the submission
side-effect boundary. Campaign retains the existing queue claim for
submission_uncertain regardless of its retryable flag. This introduces no new
runner, storage authority, automatic reconciliation or scientific qualification.

## Lifecycle response clarification / TASK-0395 / 2026-10-29

Core owns reconstruction and request/run binding for subsequent runner status,
cancellation and queue-completion artifact replies. Dispatchers validate status
before returning or updating persistent state; the campaign adapter validates
rich cancellation and collection envelopes before consuming them. A successful
queue collection must bind its request, bundle/status run and every artifact's
producing run, declare COMPLETED and contain no failure or empty references.
Failure-diagnostic collection remains on the underlying rich RunnerPort. These
checks authenticate no file bytes or issuer, and introduce no new runner/store,
scientific defaults, retry policy or load-accounting mechanism.
