# 08 Artifact and Provenance Contract

## Artifact storage

All files produced or consumed by compute workflows must be registered as artifacts. Artifacts include:

- input bundles
- raw outputs
- logs
- checkpoints
- trajectories
- parsed JSON
- reports
- datasets
- model weights
- literature PDFs/text
- evidence packets

## Content addressing

Artifacts must record:

- SHA-256 or stronger content hash
- byte size
- media type
- logical role
- source event
- storage URI

## Immutability

Registered artifacts are immutable. A corrected artifact receives a new ID and a provenance edge to the prior artifact if relevant.

## Provenance events

Every state transition emits a `ProvenanceEvent`.

Event types include:

```text
task.created
task.validated
inputs.materialized
compute.authorized
compute.submitted
compute.started
compute.observed
compute.completed
compute.failed
artifact.registered
parser.executed
analysis.executed
gate.evaluated
claim.created
claim.reviewed
knowledge.updated
```

## Lineage

Lineage must answer:

- What input produced this output?
- Which code version produced it?
- Which method profile was used?
- Which runner and environment were used?
- Which gates passed or failed?
- Which claims depend on it?

## Evidence packets

A released scientific claim must have an evidence packet containing:

- claim text
- claim release state
- claim release policy decision
- source artifact IDs
- parsed result IDs
- gate results
- evidence level and claim eligibility for every evidence record
- method profile
- scientific rule kernel and reference state
- limitations
- citations or source records
- review decision
