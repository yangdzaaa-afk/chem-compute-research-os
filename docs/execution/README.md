# Execution Ledgers

## Purpose

These files are durable execution memory for Codex. They keep current task state, execution evidence, reuse decisions, risks, and registries in repository files instead of chat history.

## Read when

- Starting or finishing a task.
- Checking implementation sequence or status.
- Recording validation evidence.
- Recording reuse, dependency, risk, compute, or registry updates.

## File Responsibilities

| File | Responsibility | Current state? | Historical evidence? |
|---|---|---|---|
| `TASK_REGISTRY.md` | Task queue, roadmap phases, task status, required reading packs, completion standards, risk gates | yes | concise completion row only |
| `AGENT_TASK_QUEUE.md` / `AGENT_TASK_QUEUE.json` | Generated batch-first agent task table compiled from the target design implementation queue | yes | no |
| `AGENT_FULL_IMPLEMENTATION_TASKS.md` / `AGENT_FULL_IMPLEMENTATION_TASKS.json` | Generated full implementation backlog from the design document index and filesystem | yes | no |
| `CAPABILITY_REGISTRY.md` | Capability maturity, promotion readiness, closure level, mock debt, and downstream usability | yes | concise promotion history only |
| `TASK_LOG.md` | Narrative task outcome after work is completed | no | yes |
| `PR_LEDGER.md` | Change/commit/PR summary and validation headline | no | yes |
| `TEST_EVIDENCE.md` | Commands, environments, pass/fail results, failure notes | no | yes |
| `DECISION_LOG.md` | Short index of accepted decisions and ADR links | no | yes |
| `RISK_REGISTER.md` | Active and mitigated project risks | yes | yes |
| `COMPONENT_REGISTRY.md` | Owned components and high-level responsibility | yes | yes |
| `INTERFACE_REGISTRY.md` | Public contracts and interfaces | yes | yes |
| `SOURCE_REGISTRY.md` | Provider/source candidates, auth schemes, secret references, selected rationale | yes | yes |
| `OSS_REUSE_LEDGER.md` | Open-source and official API reuse checks | no | yes |
| `LEGACY_REUSE_LEDGER.md` | Legacy inspection, reuse, rejection, and migration evidence | no | yes |
| `COMPUTE_RUN_REGISTRY.md` | Real compute authorization and run outcomes | yes | yes |

Status synchronization rule: when files disagree, use `TASK_REGISTRY.md` for task queue/status/priority, `CAPABILITY_REGISTRY.md` for maturity/downstream usability, `TEST_EVIDENCE.md` for validation facts, ADRs plus `DECISION_LOG.md` for durable decisions, and the stricter or blocking source until the stale source is corrected.

## Minimum Batch / PR Updates

Every `L2_capability_slice`, `L3_real_compute_or_infra`, capability milestone batch, or PR/stage closeout must update one closeout record set:

- `TASK_REGISTRY.md`
- `CAPABILITY_REGISTRY.md` when capability maturity, dependency usability, or promotion classification changes
- `TASK_LOG.md`
- `PR_LEDGER.md`
- `TEST_EVIDENCE.md`

For `L0_trivial`, fast-lane `L1_repair`, small-source, fixture-only, prompt-only, and operator-directed process-rule changes, do not add task rows or ledger rows by default. Record the focused verification in the commit message and final report unless the change performs real side effects, changes public contracts, changes authorization/security behavior, changes scientific defaults, changes capability maturity, participates in PR/stage closeout, or the operator explicitly asks for ledger records.

Batch-internal checkpoints do not require separate `TASK_LOG.md`, `PR_LEDGER.md`, or `TEST_EVIDENCE.md` rows unless they are independently committed, change capability maturity, trigger real compute, or change public contracts. Record checkpoint results in the batch closeout summary and cite the actual focused commands in the batch evidence row.

Architecture-affecting PRs must also update:

- `COMPONENT_REGISTRY.md`
- `INTERFACE_REGISTRY.md`
- `DECISION_LOG.md` or ADRs
- `DUPLICATION_LEDGER.md`
- `RISK_REGISTER.md`

Reuse-affecting PRs must also update:

- `OSS_REUSE_LEDGER.md` for open-source or official API/SDK checks.
- `LEGACY_REUSE_LEDGER.md` for any extraction, adaptation, adoption, fixture migration, or rejection from legacy repositories.

Provider/source PRs must update:

- `SOURCE_REGISTRY.md`
- `EXTERNAL_DEPENDENCY_REGISTRY.md` if a dependency changes.

Real compute PRs must update:

- `COMPUTE_RUN_REGISTRY.md`
- a compute authorization file or registry entry
- `TEST_EVIDENCE.md` when the run is validation-related

## Anti-Bloat Rules

- Do not put detailed design prose in ledgers.
- Do not put task status anywhere except `TASK_REGISTRY.md`.
- Do not keep obsolete roadmap paragraphs after tasks are completed.
- Prefer compact rows and links to ADRs, registries, source files, and tests.
- Prefer one concise row per capability batch over repeated near-identical checkpoint rows.
