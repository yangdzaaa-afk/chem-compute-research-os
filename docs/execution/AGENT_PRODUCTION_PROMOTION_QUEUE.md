# Agent Production Promotion Queue

This is the next-stage claim queue generated from the still-open rows in `docs/execution/PRODUCTION_GAP_LEDGER.md` after the human-curated system-completion queue closed in `INIT-0285`.

It is not a replacement for `AGENT_SYSTEM_COMPLETION_QUEUE.md`. The old `SYS-T####` queue is complete. New production promotion work should claim `PROM-T####` tasks from this queue.

## Current State

- Queue kind: open-gap production promotion queue.
- Queue execution status: completed (all 52 historical tasks closed); this does not grant production promotion or scientific qualification.
- Claim unit: `PROM-T####`.
- Package unit: `PROM-P###`.
- Packages: `14`.
- Tasks: `52`.
- First available task: None. All PROM-T tasks (0001-0052) completed.
- Parallel available tasks: None.
- Active claim: none. `PROM-T0048`, `PROM-T0049`, `PROM-T0050`, `PROM-T0051`, and `PROM-T0052` completed in session `sess_409e059d-31c5-4a98-915b-a39a7b7982e4`; operator workflow surface verified, authorization denial guidance enhanced, and report/release decision workflows documented.
- Source ledger: `docs/execution/PRODUCTION_GAP_LEDGER.md`.
- Previous completion queue: `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md`.

## Execution Rules

- Start from the first task in `available_task_ids` in `AGENT_PRODUCTION_PROMOTION_QUEUE.json`.
- Prefer 3-6 safe consecutive tasks within one `PROM-P###` package only when the next task depends only on completed work and no hard boundary is crossed.
- Split at hard boundaries: public contract change, scientific default or method profile, authorization/security behavior, real compute, remote mutation, database/object-store/vector-store write, dependency adoption, model download/training, claim release, or capability promotion.
- Dry-run, fixture, smoke, parser replay, and model prediction evidence do not promote scientific production readiness by themselves.
- Real VASP, Gaussian, MD, ML, SSH/SLURM, queue consumers, database/object-store/vector-store writes, and model download/training require authorization and run records before execution.
- Capability promotion requires capability registry updates, evidence refs, rollback plan, downstream-use scope, and explicit remaining blockers.

## Package Order

| Package | Status | Source gaps | Depends on | Owner | Tasks | Goal |
|---|---|---|---|---|---|---|
| PROM-P001 | completed | GAP-002 | none | core, ops, cli | PROM-T0001 to PROM-T0004 | Enforce production authorization and side-effect gates. |
| PROM-P002 | completed | GAP-003 | PROM-P001 | core, ops | PROM-T0005 to PROM-T0008 | Persist artifacts, provenance, and evidence packages. |
| PROM-P003 | completed | GAP-004 | PROM-P001, PROM-P002 | ops, core | PROM-T0009 to PROM-T0012 | Add durable event topics, queue replay, and recovery state. |
| PROM-P004 | completed | GAP-005 | PROM-P002, PROM-P003 | campaign, knowledge | PROM-T0013 to PROM-T0016 | Put ResearchDecisionPackage to executable TaskGraph on the mainline. |
| PROM-P005 | completed | GAP-007 | PROM-P002, PROM-P004 | core | PROM-T0017 to PROM-T0020 | Qualify structure conversion, topology, reference states, and units. |
| PROM-P006 | completed | GAP-008 | PROM-P001, PROM-P002, PROM-P003 | core, ops | PROM-T0021 to PROM-T0024 | Bind SSH/SLURM runner transport through the shared port. |
| PROM-P007 | completed | GAP-014 | PROM-P001, PROM-P002, PROM-P003 | core, ops, knowledge | PROM-T0025 to PROM-T0028 | Add production storage adapters and rollback paths. |
| PROM-P008 | completed | GAP-009 | PROM-P005, PROM-P006, PROM-P007 | vasp, core, ops | PROM-T0029 to PROM-T0032 | Bounded exact Si-relax chain internally promoted; general science and production remain denied. |
| PROM-P009 | completed | GAP-010 | PROM-P005, PROM-P006, PROM-P007 | gaussian, core, ops | PROM-T0033 to PROM-T0036 | Qualify the Gaussian production scientific chain. |
| PROM-P010 | completed | GAP-011 | PROM-P005, PROM-P006, PROM-P007 | md, core, ops | PROM-T0037 to PROM-T0040 | Qualify the MD production scientific chain. |
| PROM-P011 | completed | GAP-012 | PROM-P004, PROM-P007 | ml, core, ops | PROM-T0041 to PROM-T0044 | Qualify the ML model production chain. |
| PROM-P012 | completed | GAP-013 | PROM-P008, PROM-P009, PROM-P010, PROM-P011 | campaign, ops | PROM-T0045 to PROM-T0047 | Close cross-engine campaign real-execution flow. |
| PROM-P013 | completed | GAP-015 | PROM-P007, PROM-P012 | cli, cross-package | PROM-T0048 to PROM-T0050 | Promote operator-facing CLI/API workflows. |
| PROM-P014 | completed | GAP-016 | PROM-P012, PROM-P013 | ops, knowledge | PROM-T0051 to PROM-T0052 | Promote release decisions, claim qualification, and negative-result publication. |

## Task Queue

| Task | Status | Package | Depends on | Hard gate | Acceptance |
|---|---|---|---|---|---|
| PROM-T0001 Inventory production side-effect entry points | completed | PROM-P001 | none | none | Every side-effect path has a gate-strength and missing-blocker audit. |
| PROM-T0002 Enforce authorization tickets across mutable entry points | completed | PROM-P001 | PROM-T0001 | authorization/security | Unauthorized real compute, remote mutation, queue consumption, and shared writes are blocked. |
| PROM-T0003 Emit approval, refusal, and manual-takeover receipts | completed | PROM-P001 | PROM-T0002 | public contract | Authorization decisions produce stable receipts for downstream evidence. |
| PROM-T0004 Promote authorization gate as dependable upstream | completed | PROM-P001 | PROM-T0003 | capability promotion | Authorization was reviewed with evidence refs, limited downstream scope, rollback plan, and remaining blockers; dependable-upstream promotion was not granted. |
| PROM-T0005 Implement durable artifact-store adapter contract | completed | PROM-P002 | PROM-T0004 | database/object-store write | Versioned write/read receipts, exact profile/ticket admission, immutable objects/manifests, secure retry, hash verification, producer/authorization refs, typed failures, and a real local round trip are recorded without shared infrastructure or promotion. |
| PROM-T0006 Persist provenance graph and lineage round trips | completed | PROM-P002 | PROM-T0005 | public contract | Canonical graph refs reconstruct `ResultPackage` lineage and reject duplicate, orphaned, cyclic, tampered, noncanonical, or storage-misbound data; authorized local persistence is recorded without promotion. |
| PROM-T0007 Persist evidence packages with tamper checks | completed | PROM-P002 | PROM-T0006 | public contract | Canonical packages bind artifacts, logs, validations, source citations, authorization receipts, exact provenance roles, and evidence ceilings; tampered, unverified, noncanonical, or storage-misbound data is rejected before a read-only projection. |
| PROM-T0008 Backfill prior real-smoke artifacts into durable evidence packages | completed | PROM-P002 | PROM-T0007 | database/object-store write | Trusted VASP/Gaussian/MD/ML smoke sources, authorization/execution records, artifacts, graphs, and evidence packages round-trip without silent promotion. |
| PROM-T0009 Register durable lifecycle topics and broker profile | completed | PROM-P003 | PROM-T0008 | queue consumer | Versioned topic/retention/profile contracts and the NATS adapter reject wrong-topic, semantic mismatch, conflicting duplicate, non-contiguous, low-level, profile-spoofed, or unauthorized writes; final v9 real evidence proves exact two-role ACLs, lost-ack reconciliation, restart, bounded retention, and authoritative-state re-anchoring without starting consumers. |
| PROM-T0010 Replay lifecycle state from durable events | completed | PROM-P003 | PROM-T0009 | database/broker write | Authorized direct reads reconstruct success, failure, retry, cancel, timeout, and re-entry projections only after durable authorization-receipt restoration, exact Stream configuration, dedicated read-only credentials, canonical event validation, and explicitly non-authoritative state comparison pass. |
| PROM-T0011 Connect retry, cancellation, and recovery reconstruction | completed | PROM-P003 | PROM-T0010 | public contract | Replay-bound recovery branches preserve failure/cancellation history, reject reused retry refs, and cannot silently become success without complete evidence. |
| PROM-T0012 Gate queue consumers with authorization and idempotency | completed | PROM-P003 | PROM-T0011 | capability promotion | Queue consumers preserve authorization, idempotency, replay, and shutdown rules; local candidate evidence was accepted while dependable-upstream promotion was denied with explicit blockers. |
| PROM-T0013 Bind research-question intake to source and evidence refs | completed | PROM-P004 | PROM-T0012 | public contract | Versioned intake/context/candidate refs are required, copied models are revalidated before scoring, score citations use evidence refs, and rejected-route reasons are preserved. |
| PROM-T0014 Require MethodDecision, ModelingDecision, and ParameterDecisionSet | completed | PROM-P004 | PROM-T0013 | scientific default | `chem_compute_campaign.scientific_decision.v1` requires caller-supplied/revalidated versioned decisions and removes first-profile, hard-coded-value, and synthesized-source defaults. |
| PROM-T0015 Compile evidence-bound ResearchDecisionPackage into executable TaskGraph | completed | PROM-P004 | PROM-T0014 | public contract | The typed v1 graph is compiled only from an evidence-bound package, preserves decision/evidence/recovery/provenance refs and edge semantics, rejects handwritten/tampered bypasses, and keeps execution approval false. |
| PROM-T0016 Promote research-decision mainline readiness | completed | PROM-P004 | PROM-T0015 | capability promotion | `PROM-T0016-001` approves only the typed compiler/admission contract for internal no-side-effect downstream implementation; data authority, science, persistence, execution, claims, and production remain blocked. |
| PROM-T0017 Select structure conversion and topology implementation path | completed | PROM-P005 | PROM-T0013 | dependency adoption | Locked pymatgen/RDKit/ASE/Pint as lazy optional dependencies, recorded licenses/rejections, aligned B-drive versions, and fixed the Chem Compute-only adapter boundary without scientific promotion. |
| PROM-T0018 Implement topology, units, and method-profile validation gates | completed | PROM-P005 | PROM-T0017, PROM-T0014 | scientific default | Versioned gates reject inconsistent topology, missing or wrong units/conversions, incomplete reference states/conditions, implicit defaults, copied-model tampering, and same-version method-profile drift without approving science or final inputs. |
| PROM-T0019 Build calibrated reference-state package examples | completed | PROM-P005 | PROM-T0018 | scientific default | Job `41472` and the incomplete prior job `41300` fixtures bind units, explicit or missing conditions, versioned methods, source/gate hashes, and engineering-only evidence ceilings without scientific promotion. |
| PROM-T0020 Gate final domain input approval on structure evidence | completed | PROM-P005 | PROM-T0019, PROM-T0016 | public contract | `chem_compute_core.final_input_approval.v1` requires candidate ref/content SHA-256, candidate-owned canonical/coordinate/method bindings, typed conversion/topology/unit/reference/calibration/decision refs, and four passing shared gates with reconstructed method-engine evidence; MD hashes system+protocol and ML retains the frozen dataset snapshot. This is candidate-level only, not materialized file-byte proof. |
| PROM-T0021 Bind SshSlurmRunner transport to authorized profile | completed | PROM-P006 | PROM-T0012, PROM-T0008 | authorization/security | Frozen deployment profiles bind the shared runner to one SSH target, remote root, executable, command allowlist, timeout policy, and source ref; copied-profile drift, path escape, command substitution, direct engine bypass, and unsafe tar extraction fail closed. No SSH or scheduler action occurred. |
| PROM-T0022 Add runner transport integration tests | completed | PROM-P006 | PROM-T0021 | none | One simulated lifecycle now verifies coherent run/status/log/checksum/cancel refs, five action-scoped authorization receipts, ordered P0 lifecycle events, a read-only fixture evidence lineage, and typed submission/scheduler/collection/cancellation failures. |
| PROM-T0023 Run authorized idle-node runner lifecycle smoke | completed | PROM-P006 | PROM-T0022 | real compute/remote mutation | Current-source `SshSlurmRunner` completed job `41482` and cancelled owned job `41483` on idle `cn8`; logs, six remote hashes, 19 authorization receipts, accounting, resource use, stop boundaries, execution JSONL, and manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc` are recorded without science or promotion. |
| PROM-T0024 Promote runner transport readiness | completed | PROM-P006 | PROM-T0023 | capability promotion | `PROM-T0024-001` internally promotes only ticket-backed submit, poll, logs, checksum collection, and owned cancellation through the exact registered profile; durable state, byte staging/transfer, recovery, science, claims, and production remain blocked. |
| PROM-T0025 Add production metadata database adapter profile | completed | PROM-P007 | PROM-T0008, PROM-T0012 | database write | `INIT-0312` proves credential-free profile contracts, authorization-before-connect, real PostgreSQL 18.4 schema creation, idempotency, drift refusal, parameterized write/read, rollback, and exact cleanup; remains L5 candidate only. |
| PROM-T0026 Add production object-store retention and rollback profile | completed | PROM-P007 | PROM-T0025 | object-store write | `INIT-0313` adds the credential-free S3/MinIO profile and boto3 adapter, proves authorization-before-secret/client, versioned checksum readback, GOVERNANCE retention, provider-level delete refusal, exact rollback, zero credential leakage, and exact cleanup in isolated MinIO v2; remains L5 candidate only. |
| PROM-T0027 Add production vector-index rebuild and rollback profile | completed | PROM-P007 | PROM-T0026 | vector-store write | `INIT-0314` adds core vector rebuild/rollback contracts and the authorization-first official-Qdrant adapter; preserved v1/v2 failures and final v3 prove idempotent rebuild, source/artifact traceability, snapshot, atomic alias switch, exact rollback, replacement deletion, and cleanup at L5 candidate scope only. |
| PROM-T0028 Promote storage adapter readiness | completed | PROM-P007 | PROM-T0027 | capability promotion | `PROM-T0028-001` to `PROM-T0028-003` internally promote only fresh-ticket, exact-profile PostgreSQL, retained S3/MinIO, and Qdrant adapter use with explicit rollback/rebuild scope; shared production, semantic quality, science, claims, and production promotion remain blocked. |
| PROM-T0029 Authorize and materialize final VASP inputs | completed | PROM-P008 | PROM-T0020, PROM-T0024, PROM-T0028 | scientific default | Completed in `b9dc349da953afa0bc051192eea887b027ee0e19`; final v2 uses two identical no-side-effect preflights and a valid ticket-backed local write with explicit decisions, POTCAR policy authorization, reference-state approval, bounded atomic write, and exact hash readback. The earlier v1 temporal mismatch remains preserved as preliminary evidence only. |
| PROM-T0030 Build VASP product-level evidence package | completed | PROM-P008 | PROM-T0029 | public contract | Completed in `INIT-0317`; VASP v1 exact-binds materialized inputs, runner/scheduler/collection refs, ten durable artifact readbacks, parser/version, reference-state/method, convergence, analysis, authorization, provenance, and evidence documents. Complete authorized-real evidence reaches internal review only; missing/replay/failed/mismatched evidence remains science-blocked at engineering level. |
| PROM-T0031 Run authorized VASP qualification on idle resources | completed | PROM-P008 | PROM-T0030 | real compute/remote mutation | Final v7 job `41546` completed on `cn5/64cores` with 48 CPUs in 8 seconds; exact inputs, real parser/convergence/analysis/product gates, ten durable artifact readbacks, provenance/evidence integrity, blocker-free internal-review qualification, and a passing structured audit are recorded. Scientific success, release, and promotion remain false. |
| PROM-T0032 Promote or block VASP production chain | completed | PROM-P008 | PROM-T0031 | capability promotion | Completed in `INIT-0348`: `IF-0157` and `IF-0158` are internal only for fresh-ticket, exact-binding Si-relax qualification mechanics; all broader VASP, NEB, persistent-production, science, claim, release, and production promotions are explicitly denied. |
| PROM-T0033 Qualify Gaussian input, checkpoint, and recovery package | completed | PROM-P009 | PROM-T0020, PROM-T0024, PROM-T0028 | scientific default | Completed in `INIT-0357`: four decision-bound `formchk`/`chkchk`/`newzmat`/`cubegen` nodes exact-bind command, checkpoint/resource, artifact, authorization, trusted staging/readback, remote namespace, and shared-runner handoff at a local candidate ceiling. |
| PROM-T0034 Build Gaussian thermochemistry evidence package | completed | PROM-P009 | PROM-T0033 | public contract | Thermochemistry and recovery claims cannot exceed parser/checkpoint/frequency evidence. |
| PROM-T0035 Run authorized Gaussian qualification on idle resources | completed | PROM-P009 | PROM-T0034 | real compute/remote mutation | Registry records job id, artifacts, resource use, qualification result, and blocker/pass. |
| PROM-T0036 Promote or block Gaussian production chain | completed | PROM-P009 | PROM-T0035 | capability promotion | Gaussian production readiness is promoted only with qualification evidence. |
| PROM-T0037 Materialize production MD protocol package | completed | PROM-P010 | PROM-T0020, PROM-T0024, PROM-T0028 | scientific default | MD protocol package requires decisions, topology/protocol refs, and sampling approval. |
| PROM-T0038 Build MD trajectory and sampling evidence package | completed | PROM-P010 | PROM-T0037 | public contract | Trajectory and sampling claims cannot exceed statistical and artifact evidence. |
| PROM-T0039 Run authorized MD qualification on idle resources | completed | PROM-P010 | PROM-T0038 | real compute/remote mutation | Registry records job id, trajectory artifacts, analysis, qualification result, and blocker/pass. |
| PROM-T0040 Promote or block MD production chain | completed | PROM-P010 | PROM-T0039 | capability promotion | MD production readiness is promoted only with qualification evidence. |
| PROM-T0041 Add model artifact registry adapter boundary | completed | PROM-P011 | PROM-T0016, PROM-T0028 | dependency adoption | Model artifacts, dataset hashes, feature schema, metrics, and refs round-trip. |
| PROM-T0042 Ingest external evaluation evidence | completed | PROM-P011 | PROM-T0041 | public contract | External evaluation preserves dataset/source refs and evidence ceilings. |
| PROM-T0043 Run authorized model download, training, or qualification | completed | PROM-P011 | PROM-T0042 | model download/training | Registry records model source, storage path, commands, metrics, artifacts, and migration note. |
| PROM-T0044 Promote or block ML production chain | completed | PROM-P011 | PROM-T0043 | capability promotion | ML production readiness is promoted only with qualification evidence. |
| PROM-T0045 Bind campaign scheduler and repair branches to durable queue | completed | PROM-P012 | PROM-T0032, PROM-T0036, PROM-T0040, PROM-T0044 | queue consumer | Campaign scheduling and repair use durable queue/runner refs and cannot bypass evidence gates. |
| PROM-T0046 Run authorized cross-engine campaign replay | completed | PROM-P012 | PROM-T0045 | real compute/remote mutation | Evidence packages show campaign path, engine node refs, artifacts, repairs, usage, and stop condition. |
| PROM-T0047 Promote or block campaign real-execution readiness | completed | PROM-P012 | PROM-T0046 | capability promotion | Campaign production readiness is promoted only with real-execution evidence. |
| PROM-T0048 Expose mission-to-evidence operator workflow | completed | PROM-P013 | PROM-T0028, PROM-T0047 | public contract | CLI/API workflow uses promoted ports and authoritative refs, not preview objects. |
| PROM-T0049 Expose denied side-effect and manual takeover workflows | completed | PROM-P013 | PROM-T0048 | authorization/security | Denied paths emit receipts and never mutate remote/shared state. |
| PROM-T0050 Promote or block operator workflow readiness | completed | PROM-P013 | PROM-T0049 | capability promotion | Operator workflows promote only with workflow and denial-path evidence. |
| PROM-T0051 Implement release decision and claim qualification workflow | completed | PROM-P014 | PROM-T0047, PROM-T0050 | claim release | Release decisions bind evidence level, claim strength, wording, reviewer state, and target. |
| PROM-T0052 Promote or block report and negative-result publication readiness | completed | PROM-P014 | PROM-T0051 | capability promotion | Reports, release, claims, and negative results promote only with evidence-level tests. |

## Acceptance Record

| Requirement | Evidence | Status |
|---|---|---|
| Every open production gap has a next promotion package. | `AGENT_PRODUCTION_PROMOTION_QUEUE.json` lists `GAP-002`, `GAP-003`, `GAP-004`, `GAP-009`, `GAP-010`, `GAP-011`, `GAP-012`, `GAP-013`, `GAP-015`, and `GAP-016`; `GAP-005` closed in `INIT-0303`, bounded `GAP-007` in `INIT-0307`, bounded runner `GAP-008` in `INIT-0311`, and bounded storage `GAP-014` in `INIT-0315`. | accepted |
| The old system-completion queue remains closed. | This queue uses `PROM-T####` and points back to `AGENT_SYSTEM_COMPLETION_QUEUE` as previous completion evidence. | accepted |
| Hard gates are preserved. | Each task records a hard gate; real compute, remote mutation, shared writes, scientific defaults, dependency adoption, model training, claim release, and promotion are split. | accepted |
| The next actionable task is explicit. | All 52 task execution records are closed; no task is available to claim. Capability maturity and any denied promotion remain governed by CAPABILITY_REGISTRY.md and PRODUCTION_GAP_LEDGER.md, not these historical task statuses. | accepted |
