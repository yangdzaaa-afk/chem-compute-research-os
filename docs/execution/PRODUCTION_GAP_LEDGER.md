# Production Gap Ledger

## Purpose

This ledger separates design coverage from production completion. `PLAN-B001` through `PLAN-B016` are historical implementation and audit evidence, but they do not prove the Research OS is production-complete. Production completion is tracked through `AGENT_SYSTEM_COMPLETION_PLAN.md` and claimed through `AGENT_SYSTEM_COMPLETION_QUEUE.md`.

## Design

| Gap ID | Capability package | Owner | Current maturity | Missing production behavior | Next SYS task | Status |
|---|---|---|---|---|---|---|
| GAP-001 | Production authoritative models and schema governance | `chem_compute_core` | local implementation plus contract evidence from `PLAN-B001` and `PLAN-B005` | Complete model coverage, schema version registry, authoritative reference graph validation, and projection-safe serialization. | `SYS-T0005` to `SYS-T0008` | closed by `INIT-0209` |
| GAP-002 | Authorization and side-effect gate enforcement | `chem_compute_core`, `chem_compute_ops` | local authorization/no-op evidence only | Enforce authorization, approvals, side-effect tickets, and manual takeover gates across CLI/API/runner entry points. | `SYS-T0009` to `SYS-T0012` | open |
| GAP-003 | Durable artifact, provenance, and evidence packages | `chem_compute_core`, `chem_compute_ops` | local artifact/provenance contract evidence from `PLAN-B002` and `PLAN-B005` | Add durable artifact store, provenance graph, evidence package, content-addressed references, tamper checks, and lineage round trips. | `SYS-T0013` to `SYS-T0016` | open |
| GAP-004 | Event bus, queue, lifecycle replay, and recovery state | `chem_compute_ops` | contract-only lifecycle/replay planning from `PLAN-B013` | Add durable event topics, queue replay, retry, cancellation, recovery transitions, and state reconstruction. | `SYS-T0017` to `SYS-T0020` | open |
| GAP-005 | Research decision package to TaskGraph mainline | `chem_compute_campaign`, `chem_compute_knowledge` | local implementation evidence from `PLAN-B004` | Integrate research question, method/model/parameter decisions, decision package, and executable TaskGraph without handwritten shortcuts. | `SYS-T0021` to `SYS-T0024` | open |
| GAP-006 | Literature/source retrieval, quality gate, and claim binding | `chem_compute_lit`, `chem_compute_knowledge` | local source-quality and draft-claim evidence from `PLAN-B002` and `PLAN-B003` | Add real or recorded-fixture source retrieval, citation/evidence persistence, rejection policy, and claim binding. | `SYS-T0025` to `SYS-T0028` | closed by `INIT-0229` |
| GAP-007 | Structure preparation, conversion, reference states, and units | `chem_compute_core` | common contract evidence from `PLAN-B006` | Add cross-format conversion behavior, topology checks, reference-state calibration, units, and consistency validation. | `SYS-T0029` to `SYS-T0032` | open |
| GAP-008 | Production remote runner abstraction | `chem_compute_core`, `chem_compute_ops` | v1 core runner port contract, deterministic local fake-runner, and authorization-enforcing SSH/Slurm adapter skeleton; current-source MCP smoke `41293` proved authorized submit, status, log read, checksum receipt, cancellation, and accounting on `cn7` | Bind the `SshSlurmRunner` deployment transport to the authorized MCP/SSH path and prove the runner adapter itself performs the same lifecycle without bypassing the shared port. | `SYS-T0037`; later adapter-transport task | open |
| GAP-009 | VASP production chain | `chem_compute_vasp` | `SYS-T0038` audit classifies task/structure/input as preview, runner delegation as contract-only, parser/analysis/recovery as fixture-only; no VASP capability is production-ready | Implement the explicit method-profile-bound renderer, runner-ready preflight/submit package, real-output parsing/analysis, and recovery policy before authorized VASP validation. | `SYS-T0039` to `SYS-T0042` | open |
| GAP-010 | Gaussian production chain | `chem_compute_gaussian` | preview evidence from `PLAN-B007` and `PLAN-B009` | Add molecule prep, route compile, input rendering, submit package, parser, thermochemistry, recovery, qualification, and authorized smoke evidence. | `SYS-T0043` to `SYS-T0047` | open |
| GAP-011 | MD production chain | `chem_compute_md` | preview evidence from `PLAN-B007` and `PLAN-B010` | Add system prep, backend selection, protocol compile, trajectory ingest, analysis, recovery, qualification, and authorized backend smoke evidence. | `SYS-T0048` to `SYS-T0052` | open |
| GAP-012 | ML production chain | `chem_compute_ml` | preview evidence from `PLAN-B007` and `PLAN-B011` | Add dataset freeze, feature generation, training/evaluation job, model registry, active-learning bridge, and external evaluation. | `SYS-T0053` to `SYS-T0057` | open |
| GAP-013 | Cross-engine campaign orchestration | `chem_compute_campaign` | local decision and preview evidence from `PLAN-B004`, `PLAN-B007`, and domain preview batches | Add DAG scheduling, active learning loop, hypothesis routing, repair branches, and re-entry to mainline. | `SYS-T0058` to `SYS-T0061` | open |
| GAP-014 | Durable storage profiles and migrations | `chem_compute_core`, `chem_compute_ops` | contract-only storage placement planning from `PLAN-B013` | Add metadata database, object store, vector index profiles, migrations, rollback, and local dev profile without unauthorized shared writes. | `SYS-T0062` to `SYS-T0065` | open |
| GAP-015 | Operator-facing CLI/API workflows | `chem_compute_cli`, cross-package | preview and read-only projection evidence from `PLAN-B012` | Add mission creation, decision review, run submit, monitor, evidence inspect, report, and recovery workflows with denied side-effect paths. | `SYS-T0066` to `SYS-T0069` | open |
| GAP-016 | Reports, projections, wording, release decisions, and negative results | `chem_compute_ops`, `chem_compute_knowledge` | read-only projection evidence from `PLAN-B012` | Add release decision surface, result wording enforcement, negative-result handling, and claim qualification that cannot exceed evidence. | `SYS-T0070` to `SYS-T0073` | open |
| GAP-017 | Production acceptance packs | cross-package | fixture evidence from `PLAN-B015` and audit evidence from `PLAN-B016` | Add replayable fixture packs, end-to-end payload library, and regression selectors for every production chain. | `SYS-T0074` to `SYS-T0077` | open |
| GAP-018 | Authorized real-compute validation wave | cross-package | no production real-compute validation from completed `PLAN-B###` rows | Record compute authorizations, commands, run IDs, artifact IDs, resource usage, failures, and outcomes for VASP, Gaussian, MD, and ML. | `SYS-T0078` to `SYS-T0082` | open |
| GAP-019 | Capability promotion and production readiness closeout | cross-package | no capability promotion from completed `PLAN-B###` rows | Promote only capabilities with evidence, update registries, release notes, and next-operation runbook. | `SYS-T0083` to `SYS-T0086` | open |

## Execution Checklist

| Item | Action | Completion standard | Verification method | Status |
|---|---|---|---|---|
| SYS-P001-A | Inventory completed `PLAN-B001` through `PLAN-B016` evidence maturity. | Every completed batch has one maturity classification and stable evidence refs. | `TASK_LOG.md` maturity inventory cites `TEST-####` and `INIT-####` refs. | completed |
| SYS-P001-B | Record production gaps by capability package. | Each gap row lists owner, current maturity, missing production behavior, next SYS task, and status. | `tools/check_text_files.py docs/execution/PRODUCTION_GAP_LEDGER.md`. | completed |
| SYS-P001-C | Keep false-completion guard active. | Repository verifier requires the system completion plan, system queue, and production gap ledger while preserving `AGENT_EXECUTION_PLAN` as design coverage only. | `tools/verify_repo_contracts.py`. | completed |
| SYS-P001-D | Release the next production implementation windows. | `SYS-P002` and `SYS-P003` first tasks are available after `SYS-P001` completion. | `tools/check_structured_files.py docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json`. | completed |

## Acceptance Record

| Requirement | Evidence | Status |
|---|---|---|
| Completed `PLAN-B001` through `PLAN-B016` rows are classified by evidence maturity. | `TASK_LOG.md` section `SYS-P001 reality audit and production gap ledger`. | accepted |
| Production gaps separate system completion from design coverage closure. | This ledger maps `GAP-001` through `GAP-019` to `SYS-T0005` through `SYS-T0086`. | accepted |
| False completion is blocked by repository checks. | `tools/verify_repo_contracts.py` checks system completion artifacts and this ledger. | accepted |
| No production completion, real compute validation, or capability promotion is claimed by this audit. | All gap rows remain `open` and no row is classified as `real validation` or `promotion`. | accepted |
