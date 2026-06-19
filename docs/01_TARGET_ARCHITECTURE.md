# 01 Target Architecture

## Architecture style

The target architecture is a monorepo-based, plugin-oriented Research OS:

```text
chem-compute
  packages/
    chem_compute_core/         # shared domain model, runtime, policy, provenance, plugins
    chem_compute_cli/          # single public CLI: chem-compute
    chem_compute_vasp/         # VASP engine plugin
    chem_compute_gaussian/     # Gaussian engine plugin
    chem_compute_md/           # MD engine plugins and trajectory analysis
    chem_compute_ml/           # ML training/inference/active learning
    chem_compute_campaign/     # cross-engine DAG and campaign planning
    chem_compute_knowledge/    # literature, memory, claim graph, hypothesis evidence
    chem_compute_lit/          # literature connectors and ingestion adapters
    chem_compute_ops/          # deployment, health, runner profiles, admin workflows
```

## Dependency direction

```text
chem_compute_cli          -> core, campaign, ops
chem_compute_campaign     -> core, engine plugin interfaces, knowledge
chem_compute_knowledge    -> core
chem_compute_lit          -> core, knowledge
engine packages           -> core only
chem_compute_ops          -> core
chem_compute_core         -> no project package dependency
```

Engine packages must not import each other. Cross-engine composition belongs only in `chem_compute_campaign`.

## Core ownership

`chem_compute_core` owns the abstractions that must exist exactly once:

- domain identifiers
- task specs
- workflow graph primitives
- engine plugin protocol
- artifact references and receipts
- provenance events and lineage edges
- validation gate models
- compute authorization models
- policy decisions
- runner interfaces
- remote execution ports
- queue/event abstractions
- schema registry
- plugin registry
- error taxonomy

## Engine ownership

Each engine package owns only engine-specific behavior:

- input rendering
- output parsing
- engine-specific recovery detection and fixes
- scientific validators for that engine
- analysis routines
- method profiles
- capability probes

## Research OS layers

```text
User / Codex / API / CLI
        |
chem_compute_cli
        |
Campaign and Hypothesis Orchestration
        |
Workflow DAG and Engine Plugin Registry
        |
Runners / Queues / Real Compute Authorization
        |
VASP / Gaussian / MD / ML / Literature / Knowledge plugins
        |
Artifact Lake + Metadata DB + Vector Retrieval + Event Stream
        |
Provenance / Evidence / Claim / Memory Graph
```

## Storage plane

The deployment storage plane is:

- PostgreSQL: authoritative metadata, workflow state, provenance tables, claims, hypotheses, structured facts, source registry.
- MinIO/S3: immutable artifact lake for input bundles, logs, outputs, parsed artifacts, model weights, reports, and evidence packets.
- Qdrant: vector retrieval for literature chunks, reports, logs, hypotheses, and semantic memory.
- NATS JetStream: durable event stream for workflow events, run status, ingest events, and asynchronous workers.
- Redis: short-lived leases, rate limits, caches, and non-authoritative coordination.

PostgreSQL remains the source of truth. Qdrant, Redis, and graph/vector projections are rebuildable from PostgreSQL and MinIO.

## Compute plane

The compute plane is adapter-based:

- local runner
- subprocess runner
- SSH runner
- SLURM runner
- container runner
- cloud/HPC runner adapters

A runner cannot execute real compute unless it receives a valid `ComputeAuthorization`.

## Knowledge plane

The knowledge plane connects:

- literature sources
- datasets
- structures and molecules
- calculations
- artifacts
- parsed results
- evidence records
- claims
- hypotheses
- campaigns
- decisions

Knowledge is not only vector retrieval. It is a typed, provenance-bound claim and evidence graph with vector search as an access path.
