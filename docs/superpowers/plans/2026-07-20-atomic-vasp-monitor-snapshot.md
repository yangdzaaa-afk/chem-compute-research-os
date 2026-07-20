# Atomic Slurm/VASP Monitor Snapshot Implementation Plan

**Goal:** Add one versioned monitor observation and one canonical `remote_vasp_monitor_snapshot` call that replaces independently timed VASP scheduler/progress calls without changing authorization or scientific gates.

**Architecture:** `chem_compute_core.monitor_snapshot` owns immutable observation models and invariants. `tools/mcp/servers/remote_cluster.py` owns the read-only Slurm/VASP batch command, frame decoding, existing parser composition, warning classification, and monitor-only NEB layout observations. `tools/mcp/chem_mcp_server.py` publishes the strict schema and migrates VASP real-run status to one delegated call. A single client `observed_at` and one transport receipt bind the response; raw remote timestamps remain diagnostic and explicitly non-transactional.

**Reuse decision:** Reuse the current OpenSSH transport, WP-03 receipt, Slurm text parsers, VASP progress framing, and VASP fatal-marker vocabulary. Official Slurm CLI JSON/YAML and `slurmrestd` are behavior references only because target-version parity is not yet proven. Reject PySlurm as a new dependency because it is GPL-2.0 and tightly coupled to Slurm major versions. Add no dependency and copy no external code.

## Design

- Contract version: `chem_compute_core.monitor_snapshot.v1`.
- Canonical tool: `remote_vasp_monitor_snapshot` on `remote-cluster`.
- Snapshot status: `completed`, `partial`, `failed`, or `blocked`; public MCP result maps these without hiding source errors.
- One `observed_at` is created before the batch. Each source preserves raw remote timing and clock domain; no cross-command transaction claim is permitted.
- `lookup_by_job` and `errors_by_job` cover every requested job ID. A job has either a non-null lookup or an error; accounting is a separate observation.
- Physical nodes are deduplicated and expose `physical_node_id`, partitions, allocated/idle/other/total CPUs, and exact full-node-idle evidence.
- Logs and progress remain bounded raw observations. Warning classes are counted with bounded samples and kept separate from fatal markers.
- NEB roots are containers. WP-04 may discover numeric image directories and their file/tail observations, but it must not emit energy, force, convergence, structure-hash, local-moment, or scientific qualification fields.
- `can_promote_to_success` is permanently false.

## Execution Checklist

### Task 1: Freeze the core observation contract

- [x] Add RED tests for timestamp awareness, source clock domains, snapshot status, job lookup/error coverage, immutable warning/fatal samples, and permanent no-promotion.
- [x] Implement `chem_compute_core.monitor_snapshot.v1` and exports without importing engine or tool modules.
- [x] Run the exact core selector GREEN.

### Task 2: Parse one framed monitor batch

- [x] Add RED fixture tests for queue, partition topology, nodes, `scontrol`, `sacct`, VASP progress, logs, partial source failure, marker-like opaque log text, and malformed frames.
- [x] Implement a bounded frame decoder and reuse existing queue/node/job/progress parsers.
- [x] Normalize canonical job and named node-resource projections; never emit `failed_by_job` from the new tool.
- [x] Aggregate repeated OMP/KMP warnings and VASP fatal markers with counts and bounded samples.

### Task 3: Build one read-only remote command

- [x] Add RED assertions that one `run_remote_snapshot_process` call contains fixed queue/node/partition/job/accounting/progress commands and guarded POSIX workdirs.
- [x] Build one Bash batch with source-level status/timing frames, bounded tails, and no remote file writes.
- [x] Preserve WP-03 requested/resolved/missing/failed path semantics and emit the one transport receipt.
- [x] Discover NEB numeric image directories as monitor-only child observations.

### Task 4: Publish and migrate the canonical MCP surface

- [x] Add the strict `remote_vasp_monitor_snapshot` input schema, output annotations/examples, and source-backed discovery/call tests.
- [x] Migrate `chem_compute_real_run_status(engine="vasp")` from separate scheduler/progress delegation to exactly one snapshot delegation.
- [x] Keep legacy `scheduler` and `progress` response fields as projections of that same result; add the canonical snapshot field and preserve existing authorization requirements.
- [x] Add regressions proving framed fixture mode invokes no SSH, ambiguous legacy fixtures fail closed, and live-shaped mode is blocked without the existing remote-read authorization.

### Task 5: Close WP-04 current-source evidence

- [x] Update README, full-closure design, ADR/decision record, task/test/PR/OSS/component/interface/risk records once.
- [x] Run the frozen focused matrix, affected lifecycle selectors, touched Ruff/format, targeted Mypy/compile, repository contracts, and diff check after the final quality-review fixes.
- [x] Run specification review, then code-quality review; fix and re-review any blocker.
- [ ] Commit one scoped `TASK-0170` public-contract slice without installed MCP sync, live SSH/Slurm, durable-state work, WP-05 parsing, or scientific promotion.

## Acceptance Record

- Status: current-source implementation completed; scoped commit pending.
- Completion standard: one source-backed tool call returns a validated snapshot with one `observed_at`, one transport receipt, queue/nodes/jobs/accounting/progress/log/image-layout observations, canonical partial errors, warning/fatal classes, and permanent no-promotion; VASP lifecycle status delegates exactly once.
- Verification method: pure models, deterministic framed fixtures, mocked bounded transport, source-backed MCP stdio, and lifecycle call-count regressions. No live or scientific evidence is claimed.
- Current evidence: `TEST-0724`, `IF-0162`, `INIT-0322`, final specification approval, and final code-quality approval. The quality review's include-scope, raw-byte framing, and request-cardinality findings are fixed with RED/GREEN regressions; the final 39-test and static/repository validation pass. Evidence is fixture/source-backed only and does not close WP-05 or WP-11.
