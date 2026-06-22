# 03 Codex Execution Protocol

## Purpose

Codex must be able to work across a very large project without losing architectural context or wasting context on irrelevant documents. This protocol defines how every agent task is routed, executed, verified, and recorded.

## Read when

- Starting any non-trivial task.
- Creating or updating a task in `docs/execution/TASK_REGISTRY.md`.
- Preparing a PR/change report.
- Choosing which ledgers to update.

## Do not use for

- Detailed package ownership. Use `docs/04_PACKAGE_BOUNDARIES.md`.
- Full route selection. Use `docs/ARCHITECTURE_MAP.md`.
- Current task status. Use `docs/execution/TASK_REGISTRY.md`.
- Execution evidence. Use `docs/execution/*_LEDGER.md`.

## Start-of-task Protocol

For every substantial task, Codex must:

1. Read `AGENTS.md`.
2. Read `docs/ARCHITECTURE_MAP.md`.
3. Find or create the task row in `docs/execution/TASK_REGISTRY.md`.
4. Read the task row and its required reading pack.
5. Read relevant package-level `AGENTS.md`.
6. Read relevant ADRs and registries named by the task row or route.
7. Search existing internal abstractions before adding new ones.
8. Determine whether legacy code, open-source reuse, provider/source governance, or real compute rules apply.
9. Identify required ledger updates before editing.

Do not default to reading every architecture document. The task registry's required reading pack is the primary context budget control.

## Task Registration Rules

Each non-trivial task must have one row in `docs/execution/TASK_REGISTRY.md` with:

- task ID
- title
- owner
- status
- phase
- architecture area
- real compute impact
- required ledgers
- concise notes

Each ready or active task must also have:

- required reading pack
- completion standard
- verification commands
- risk gate

Use the status model from `TASK_REGISTRY.md`. Do not invent new status values in other documents.

## Task Admission Protocol

Codex must not jump directly from a task title to implementation. Before any non-trivial code or contract change, complete a Task Readiness Report and record the result in the task row or linked template.

### 1. Task Readiness Report

Each non-trivial task must produce a Task Readiness Report with:

- task ID and title;
- requested change and task type;
- affected packages and candidate capabilities;
- required upstream capabilities and downstream consumers;
- dependency gate, closure gate, mock/dry-run debt gate, and mainline eligibility decision;
- allowed action mode;
- closure level before and expected after;
- closed-loop distance effect;
- required validation and promotion target;
- ledger updates and stop conditions.

Use `docs/templates/TASK_READINESS_REPORT.md`.

### 2. Dependency Gate

Before implementation, identify required upstream capabilities and verify for each one:

- capability ID;
- required promotion level;
- current status;
- current validation level;
- whether it is usable as a dependency;
- evidence or promotion refs;
- blocker note if missing.

If any required upstream capability is missing, under-promoted, or only mock-backed when a real edge is required, the task fails the dependency gate.

### 3. Closure Gate

Before implementation, identify the closure path the task touches and classify:

- closure path ID;
- closure level before;
- closure level after expected;
- mock edges before and after;
- dry-run edges before and after;
- critical-path effect.

Dry-run closure is engineering validation only. It is not equivalent to closed scientific workflow verification or promotion for accepted/external claims.

### 4. Mock/Dry-run Debt Gate

All mock, replay, and dry-run edges on a mainline path must be explicit. Record:

- debt ID;
- debt type;
- reason;
- allowed scope;
- promotion ceiling it blocks;
- replacement capability;
- expiration condition.

Tasks that add or preserve unresolved mock debt without declaring it fail this gate.

### 5. Mainline Eligibility Decision

A task is mainline-eligible only if it does at least one of the following:

1. Implements a missing upstream capability on the current critical path.
2. Replaces a mock edge with a real edge.
3. Replaces a dry-run-only edge with fixture replay, integration validation, or stronger evidence.
4. Connects promoted upstream capabilities into a higher closure level.
5. Repairs a confirmed blocker in a promoted or integration-ready capability.
6. Promotes a capability after required validation evidence exists.

A task is not mainline-eligible if it depends on missing or under-promoted upstream capability, only adds receipt fields or wording without reducing closure distance, only works against mocks without declared debt, or cannot state a before/after closure-path effect.

### 6. Allowed Action Mode

Every non-trivial task must be classified into exactly one allowed action mode before implementation:

- `analysis_only`
- `design_only`
- `scaffold_only`
- `implementation_allowed`
- `integration_allowed`
- `promotion_allowed`
- `repair_allowed`

Blocked downstream tasks may not be treated as `implementation_allowed`.

### 7. Verification Plan

The Task Readiness Report must choose the minimum validation needed for the requested promotion target:

- local implementation success;
- contract validation;
- fixture replay;
- integration replay;
- closed-loop verification;
- authorized real-compute validation.

Local success alone is never enough to infer promotion.

### 8. Promotion Plan

If the task changes capability maturity, record a promotion plan with:

- capability ID;
- current status and target status;
- current promotion level and target promotion level;
- required validation level and expected evidence refs;
- remaining mock/dry-run debt;
- rollback plan;
- whether downstream use is approved after completion.

Promotion is stricter than task completion and must be tracked in `docs/execution/CAPABILITY_REGISTRY.md`.

## Implementation Discipline

- Prefer modifying or extending existing core abstractions over adding new systems.
- Keep engine-specific code in engine packages.
- Keep cross-engine orchestration in campaign.
- Keep knowledge/memory/literature logic in knowledge/lit packages.
- Keep operational deployment concerns in ops.
- Never add production imports from `tools`, `examples`, `docs`, `scratch`, or legacy repositories.
- Reuse mature open-source implementations when they are licensed, maintained, scientifically appropriate, and compatible with the target architecture.
- Prefer dependency, optional dependency, adapter, or behavior-reference reuse over from-scratch implementation.
- Reuse legacy tools only by extraction, adaptation, adoption, fixture migration, or behavioral reimplementation under the new package boundaries.
- Do not treat old project code as automatically preferred. It is a candidate source that must be compared against official APIs/SDKs, maintained open-source packages, existing Chem Compute abstractions, and narrow new implementation.
- Choose the best implementation path for production correctness, maintainability, security, scientific traceability, package-boundary fit, testability, and dependency impact.
- Record open-source reuse checks in `docs/execution/OSS_REUSE_LEDGER.md`.
- Record legacy reuse in `docs/execution/LEGACY_REUSE_LEDGER.md`.

## High-Speed Capability Slices

Codex should prefer real capability slices over field-by-field receipt or ledger increments. A capability slice must advance observable behavior in at least one of these areas: parser, renderer, validator, provider, runner, campaign orchestration, knowledge projection, CLI/API, fixture replay, dry-run evidence, or authorized compute flow.

Do not register standalone tasks for JSON field exposure, receipt prettification, metadata alignment, ledger wording, renames, or process documentation unless the work blocks a capability's acceptance test. If a receipt field, metadata item, registry row, or doc update is required, include it in the capability task that needs it.

Each capability task should include:

- a concrete capability outcome;
- current Chem Compute abstraction, official/OSS, legacy, and narrow-implementation selection when relevant;
- fixture, replay, dry-run, mock, or authorized real-compute acceptance;
- evidence, provenance, gate, CLI, or API observability;
- narrow tests and minimal ledgers.

Execution loop:

1. Locate the task row and architecture route.
2. Read the smallest necessary context.
3. Inspect current abstractions before adding code.
4. Do only the reuse comparison required by the task's risk and implementation type.
5. Add a failing test, fixture, replay assertion, or dry-run assertion.
6. Implement the smallest code change.
7. Run narrow validation first: touched tests, affected package tests, and repo verifier.
8. Add the observable dry-run/evidence/provenance/gate/CLI/API result.
9. Update only required ledgers and registries.

Full-suite validation is not the default inner-loop action. Run full `uv run pytest`, `uv run pre-commit run --all-files`, and other broad checks when preparing to commit, closing a batch, changing public contracts, crossing package boundaries, or when the task row explicitly requires them.

Ledger content should be concise:

- `TASK_LOG`: short outcome, selected reuse path, validation, and risk.
- `PR_LEDGER`: one row.
- `TEST_EVIDENCE`: command, result, and short note.
- `OSS_REUSE_LEDGER` / `LEGACY_REUSE_LEDGER`: only when official/OSS or legacy alternatives were actually compared or reused.
- Component, interface, source, dependency, and compute registries: only when public contracts, providers, dependencies, or compute records change.

## Decision Levels

| Change type | Required decision record |
|---|---|
| Routine reversible implementation | Task registry row, task log, PR ledger, test evidence |
| Dependency selection or official SDK choice | OSS reuse ledger and external dependency registry when dependency changes |
| Legacy extraction, adaptation, or rejection | Legacy reuse ledger |
| New shared core contract or ownership boundary | ADR plus component/interface registry |
| Real compute or infrastructure side effect | Compute authorization and compute run registry |
| Irreversible governance/process change | ADR plus decision log |

## Required Ledger Updates

Every PR/change must update at least:

- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`

Depending on the task, also update:

- `docs/execution/TASK_REGISTRY.md`
- `COMPONENT_REGISTRY.md`
- `INTERFACE_REGISTRY.md`
- `EXTERNAL_DEPENDENCY_REGISTRY.md`
- `COMPUTE_RUN_REGISTRY.md`
- `DATASET_REGISTRY.md`
- `DUPLICATION_LEDGER.md`
- `DECISION_LOG.md`
- `RISK_REGISTER.md`
- `LEGACY_REUSE_LEDGER.md`
- `OSS_REUSE_LEDGER.md`
- an ADR

## PR Report Requirements

Every PR description must include:

```text
Task ID:
Task registry status:
Required reading pack followed:
Architecture docs read:
Files changed:
New abstractions:
Reused abstractions:
Forbidden duplicates checked:
Real compute impact:
Database/object-store impact:
CLI impact:
Scientific default impact:
Legacy reuse impact:
Open-source reuse impact:
Projects considered:
Legacy alternatives considered:
Selected option and reason:
License evidence:
Validation commands:
Validation result:
Execution ledger updates:
Remaining risk:
Follow-up task suggestions:
```

## Subagent Protocol

Subagents may be used for parallel exploration. Typical subagents:

- architecture-reviewer
- vasp-domain-reviewer
- gaussian-domain-reviewer
- md-domain-reviewer
- ml-domain-reviewer
- data-platform-reviewer
- open-source-reuse-reviewer
- license-compliance-reviewer
- knowledge-reviewer
- test-and-ci-reviewer
- security-reviewer

Subagents may inspect and propose. Open-source-reuse subagents should search current maintained implementations, compare licenses, and recommend dependency/adapter/from-scratch choices. Legacy-code subagents should inventory reusable tools, classify them, and identify rejected workflow/infrastructure duplication. The main agent integrates and edits. If a subagent finding changes implementation or architecture, summarize it under `docs/execution/SUBAGENT_REPORTS/`.

## Failure Handling

If validation fails, Codex must record:

- command
- failure summary
- suspected cause
- whether failure is introduced by this task
- next corrective action

Do not hide failing tests. Do not mark a task complete if the failure is unexplained.
