# ADR-0016 Coherent monitor observation contract

## Status

Accepted

## Context

Chem Compute currently exposes separate queue, node, job-detail, accounting, log-tail, and VASP-progress tools. A monitor caller must assemble them across multiple transports and timestamps. This creates race windows, misleading partial results, duplicated scheduler lookups, and no durable way to distinguish a source failure from a missing optional observation.

Slurm exposes useful structured and JSON/YAML command surfaces, but separate `squeue`, `sinfo`, `scontrol`, and `sacct` calls do not provide one database-style transaction snapshot. `slurmrestd` would add a new deployed service and authentication boundary. PySlurm is GPL-2.0, tracks Slurm major releases, and would couple this developer tool to an unverified cluster version.

## Decision

The repository will define `chem_compute_core.monitor_snapshot.v1` as the single shared contract for a coherent monitoring observation.

- Core owns immutable timestamp, source-status, job-lookup/error, warning/fatal, limitation, and no-promotion invariants.
- The project-owned remote-cluster MCP adapter obtains scheduler and bounded VASP facts through one read-only transport batch and one client `observed_at`.
- Each source retains its own raw remote timing, status, sanitized error, and limitations. The contract explicitly states that scheduler commands are not transactionally atomic or clock-comparable unless separate synchronization evidence exists.
- Current Slurm/VASP parsers and the canonical transport receipt are reused; no scheduler library or service dependency is added.
- VASP lifecycle status consumes the canonical snapshot once and may expose compatibility projections only from that same result.
- Monitoring facts cannot authorize execution, qualify science, release a claim, or promote a capability.

## Consequences

- Later PostgreSQL campaign state, Redis trend detection, submission saga, VASP/NEB parsing, scientific qualification, and claim release can cite one stable observation contract without treating it as their authority.
- A partial source failure no longer discards independent queue, node, job, or progress facts.
- Installed runtime and live Slurm compatibility remain a separately authorized WP-11 acceptance boundary.
- Per-image energies, forces, convergence, structure hashes, local moments, and scientific gates remain outside this ADR and belong to WP-05/WP-09/WP-10.

## Acceptance

`TASK-0170` implements this decision for current repository source with `IF-0162` and `TEST-0724`. Acceptance uses pure contracts, framed fixtures, mocked bounded transport, source-backed MCP discovery/call, and one-call lifecycle regressions only. It does not establish installed/runtime parity, live SSH/Slurm behavior, scheduler transaction isolation, durable campaign truth, scientific qualification, claim release, or capability promotion.
