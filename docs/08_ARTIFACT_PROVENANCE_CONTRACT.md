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

## ArtifactStore v1 design

`chem_compute_core.ArtifactStore` is the only artifact persistence port. Its current contract version is `chem_compute_core.artifact_store.v1`; engines and campaign code must call this port rather than write artifact payloads directly.

The v1 port provides:

- `write(ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt`
- `read(ObjectStoreReadRequest) -> ObjectStoreReadReceipt`
- content SHA-256 and immutable metadata-manifest SHA-256
- media type, logical role, producer ref, producing run ref, object key, byte size, and authorization receipt ref
- typed missing-artifact and integrity failures

The checked-in persisted-manifest schema is `schemas/artifact_store_manifest.schema.json`. Contract fields or behavior may evolve only with a version record and contract tests. This is a greenfield v1 contract; the removed `register_file` shape and legacy VASP/Gaussian/MD artifact APIs have no compatibility layer.

`chem_compute_ops.LocalArtifactStoreAdapter` is the authorized local profile. It writes content-addressed object bytes and a canonical JSON metadata manifest under an adapter-owned absolute `file://` root. The configured adapter profile, caller profile, namespace policy, object-size budget, ticket scope, producer ref, and idempotency key are checked before any directory or file is created. Existing object or manifest bytes are never overwritten. An idempotent retry for an existing pair must supply the prior receipt's manifest SHA-256; a blind retry cannot establish integrity and is rejected.

Reads require the expected content and manifest hashes from a prior receipt. Missing pairs raise `ArtifactStoreNotFoundError`; content, manifest, profile, path, or metadata mismatches raise `ArtifactStoreIntegrityError`. S3/MinIO, shared database writes, retention/deletion, durable provenance graphs, and evidence-package persistence remain separately gated.

## Execution checklist

| Action | Completion standard | Verification | Status |
|---|---|---|---|
| Version the shared port | One write/read contract, no `register_file` compatibility surface | Core contract-introspection test | completed in `PROM-T0005` |
| Gate local writes | Missing ticket, spoofed profile, unsafe namespace, shared profile, and budget mismatch write nothing | Core/ops negative tests | completed in `PROM-T0005` |
| Preserve immutable metadata | Object and canonical manifest preserve hashes, roles, producer/run refs, authorization ref, and idempotency key | Round-trip, retry, schema, and tamper tests | completed in `PROM-T0005` |
| Prove a real local round trip | Current source writes, securely retries, and reads under the declared B-drive authorization root | `run.prom-t0005.local-artifact-store-20260713-v3` | completed in `PROM-T0005` |
| Persist lineage | Canonical stored refs reconstruct a `ResultPackage` and required lineage roles while duplicate, orphaned, cyclic, tampered, or misidentified storage is rejected | `PROM-T0006` contract, local round-trip, tamper, and reconstruction tests | completed in `PROM-T0006` |
| Persist evidence packages | Stored refs reconstruct evidence packages with stable serialization and evidence ceilings | `PROM-T0007` to `PROM-T0008` acceptance | pending |

## Acceptance record

`PROM-T0005` accepts the v1 port and the local adapter at `L5 local_real_execution_validated` / `candidate`. The accepted evidence covers content addressing, authorized local write, read-back, content and manifest hash verification, missing-artifact errors, tamper rejection, immutable retry behavior, profile binding, and no unauthorized/shared write. It does not promote a production artifact service, S3/MinIO adapter, provenance store, evidence store, claim-release path, or scientific result.

## ProvenanceStore v1 design

`chem_compute_core.ProvenanceStore` is the only persisted provenance graph port. Its current contract version is `chem_compute_core.provenance_store.v1`; callers use `write(ProvenanceGraphWriteRequest)` and `read(ProvenanceGraphReadRequest)`. The external canonical graph schema is `schemas/provenance_graph.schema.json`. Contract fields or behavior may change only with contract tests and version records; no legacy graph or engine-local provenance compatibility layer exists.

The v1 graph contains exactly one result-package root plus typed refs and edges for inputs, outputs, logs, validation gates, authorization receipts, producing nodes, evidence records/packages, and optional claims. It requires input, output, log, validation, authorization, producer, and evidence roles; rejects duplicate nodes or edges, orphaned endpoints, directed cycles, wrong ref types, malformed authorization-receipt refs, ambiguous non-root edges, and relation/role mismatches; and revalidates nested refs at canonicalization and reconstruction trust boundaries. The external JSON Schema enforces serializable shape, identical-item uniqueness, required roles/relations, role/ref-type bindings, relation/source/target bindings, and authorization-ref format. Cross-item ref-key uniqueness, endpoint membership, graph-ID equality, edge cardinality, and cycle checks remain normative runtime validation because JSON Schema cannot express those cross-array graph invariants.

Canonical serialization sorts nodes and edges before emitting ASCII JSON with stable field ordering. The content hash determines the only valid object key, `provenance/<sha256>.json`. `chem_compute_ops.ArtifactBackedProvenanceStore` performs no direct file I/O: it delegates graph bytes and metadata to the configured `ArtifactStore`, preserves its authorization decision, immutable manifest, secure-retry requirement, and content/manifest integrity checks, and additionally verifies the provenance media type, logical role, profile, namespace, object key, graph ID, and canonical bytes before reconstructing `ResultPackage` and `ResultPackageLineage`.

`ResultPackage` records `result_package_id`, `result_state`, evidence refs, optional claim refs, and limitations. Reconstruction is read-only and performs no evidence-package persistence, claim creation, claim release, scientific qualification, or capability promotion. Shared S3/MinIO adapters, evidence-package persistence, prior-smoke backfill, retention/deletion/recovery, and production promotion remain separately gated.

## ProvenanceStore v1 acceptance record

`PROM-T0006` accepts the core graph/store contract and the ArtifactStore-backed local adapter at `L5 local_real_execution_validated` / `candidate`. Current-source run `run.prom-t0006.local-provenance-store-20260715-v1` persisted a 2596-byte canonical graph, securely retried it with the prior manifest hash, read it with both hashes verified, and reconstructed `result.prom-t0006.local.001`. The graph SHA-256 is `9268cce535d08e19e37f254b192b5534cb6eaa90d314e0f9f1495ea6ede81bb9`; the manifest SHA-256 is `20b20e2045316694c004f12373ae566b69c7d3979e4947a626315e929cc71d8c`. This evidence does not promote a production provenance service or any scientific result.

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
