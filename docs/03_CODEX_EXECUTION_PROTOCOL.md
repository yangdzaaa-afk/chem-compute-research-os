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

Daily-use correction (TASK-0246): requirements below to consume research-decision
objects apply to `controlled` research orchestration and formal scientific
qualification. They do not block `assist`/`reproducible` calculation tools.
Operation-level authorization, resource, input and destination checks still
apply. Do not recreate research paperwork for ordinary Codex tool use.

Use the lightest protocol level that still protects architecture, evidence, and real-compute safety:

| Level | Applies to | Required startup | Required closeout | Ledger updates |
|---|---|---|---|---|
| `L0_trivial` | Typo, comment, formatting, prompt-only answer, or read-only investigation | `git status --short`; relevant file read | State no code change, or run only the directly relevant check | Commit message only |
| `L1_repair` | Focused bug fix, test fix, MCP wrapper repair, fixture repair, source-backed MCP test, pure model definition, or local developer-tool repair that does not change product contracts | `git status --short`; `AGENTS.md`; exact affected files/tests; design KB only if design intent is unclear | Affected tests plus directly relevant static checks; no new task row unless no existing row covers it | Commit message only; no TASK_LOG/PR_LEDGER/CAPABILITY_REGISTRY/TEST_EVIDENCE unless real side effects, public contract change, authorization/security change, or scientific default change |
| `L2_capability_slice` | New or changed product capability, public interface, package contract, parser/renderer/provider/runner/campaign/knowledge behavior, or MCP tool with product-development impact | Full substantial-task protocol below; use capability milestone batch mode when the checkpoints qualify | Affected tests and static checks during development; broader validation only at batch/package closeout or when crossing public boundaries | No side effects: commit message + concise TASK_LOG entry; with side effects: add PR_LEDGER; CAPABILITY_REGISTRY only when capability status or usable boundary actually changes |
| `L3_real_compute_or_infra` | Chem Compute product runs, formal scientific results, or persistent shared-infrastructure mutations | Full protocol plus product authorization/evidence controls; durable evidence must stay outside the source repository | Product execution record, artifact manifest, parser receipt, and applicable task closeout | Required records for the product run or shared mutation |

Do not escalate a task to a heavier level just to satisfy process. Do escalate immediately if a supposedly small task changes public contracts, cross-package boundaries, capability maturity, scientific defaults, real infrastructure, or authorization behavior.

## Developer direct validation

The developer agent has standing project-owner authorization to run bounded
local and remote validation against user-owned infrastructure. Product
authorization tickets, research-decision records, task-graph admission, and
promotion gates govern Chem Compute product behavior; they are not permission
checks for developer diagnosis or integration testing.

Use a user-named project or isolated validation namespace, the smallest useful
resource/time scope, and a concise external validation receipt containing the
target, command, code/version, input summary, observed result, and conclusion.
Remote-capable behavior requires a narrow live smoke when the relevant backend
is available; dry-run, parser replay, scheduler completion, and hash equality
cannot replace it. Do not alter unrelated projects, users' jobs, or shared
production data.

Developer validation establishes only the behavior tested. It does not by
itself establish scientific success, product authorization, claim release, or
production promotion. Those product outcomes use the relevant product controls.

## 用户可见汇报语言（User-Facing Reporting Language）

Codex 面向用户的进度、计划、风险、任务总结和最终汇报必须中文优先。代码、命令、文件路径、包名、接口名（API names）、标识符（identifiers）和结构字段（schema fields）保持原始英文拼写。需要保留英文技术词以便追踪时，先写中文解释，再把英文放在括号里，例如 `开源复用门禁（OSS reuse gate）`、`任务编号（task ID）`、`收尾阻塞项（closeout blocker）`。解释项目状态时，不要在聊天汇报里使用英文堆叠的工程缩写。
面向用户的执行汇报必须先解释功能、业务影响、风险边界和验证结论；内部类名、函数名、字段名、命令范围等只在用户要求、审计追溯或定位文件时补充。不要把内部实现名称当作汇报主语或主要结论。对非编程用户，先用自然语言说明新增了什么检查、阻止了什么风险、下一步还不能做什么，再按需给出括号中的原始追踪名。

For every `L2_capability_slice` or `L3_real_compute_or_infra` task or capability milestone batch, Codex must:

1. Read `AGENTS.md`.
2. Read `docs/ARCHITECTURE_MAP.md`.
3. Run `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py` with the task ID or capability ID when available; use the output to confirm design-index health, implementation-queue entry, code graph freshness, target files, and focused tests.
4. Query the development-only design KB through `chem-design-kb` MCP or `tools/design_kb.py` before broad manual reading; use returned document pointers to minimize token use and avoid missing current design constraints.
5. Find or create the task row in `docs/execution/TASK_REGISTRY.md`.
6. Read the task row and its required reading pack.
7. Read relevant package-level `AGENTS.md`.
8. Read relevant ADRs and registries named by the task row or route.
9. Use `code-review-graph` for architecture overview, changed-file impact, review context, and hotspot checks before broad source reading.
10. Use Serena for symbol overview, declarations, references, and precise symbol edits.
11. Search existing internal abstractions before adding new ones.
12. Determine whether legacy code, open-source reuse, provider/source governance, or real compute rules apply.
13. Identify required ledger updates before editing, and whether they are checkpoint-local or batch-closeout records.
14. For explicitly `controlled` research workflows and formal scientific claims, verify the required research decision context. Daily `assist`/`reproducible` preparation, input generation, execution and inspection require valid inputs, project scope, resource budgets and current operation authorization, not ResearchDecisionPackage or TaskCenter admission. Developer validation follows the standing authority above.

Do not default to reading every architecture document. The fast-start context, design KB retrieval result, code graph context, and the task registry's required reading pack are the primary context budget controls. Developer-local design KB, code graph, Serena, and MCP results are navigation aids; after they point to relevant documents or symbols, read the original source documents or symbol bodies before changing product behavior.

### Project-Owned Chem MCP Freshness Boundary

- Chem Compute MCP routers and domain servers implemented in this repository, including source under `tools/mcp`, are mutable project runtime. Their installed or already running copies may be stale until explicitly synced and restarted.
- Validate changes to those servers through current repository source entrypoints or source-backed subprocesses. An installed Chem MCP copy must not be cited as evidence for current source behavior unless the copy was intentionally synced and restarted and the tested commit was recorded.
- An installed-copy smoke may supplement, but may not replace, source-backed implementation tests.
- This boundary does not restrict independent MCPs or development tools not implemented by this repository. `code-review-graph`, Serena, browser automation, and external research connectors may be used normally under their own safety rules.

### Windows Command Construction Gate

PowerShell statement syntax is part of the execution surface. A statement-form `foreach` block is not a pipeline expression; placing a pipe immediately after its closing brace produces the parser error `EmptyPipeElement` before any useful command output is produced.

- Use the fixed collection form `$rows = @(foreach (...) { ... })`, then consume `$rows` in a later statement.
- Use `ForEach-Object` only when the input is already a pipeline and statement-level loop control is not needed.
- Put JSON, Windows paths, multiple statements, and generated commands in a temporary `.ps1` file. Run `tools/check_powershell_safety.py` on that file before `powershell.exe -NoProfile -File`.
- Never retry the same inline `foreach ... } | ...` shape after a parser error. Correct the source form first and preserve the original error in the task notes when it caused a validation retry.
- The repository pre-commit hook and `tools/verify_repo_contracts.py` scan tracked PowerShell scripts for this pattern; interactive or temporary scripts still require the explicit check.

## Task Registration Rules

Each non-trivial standalone task or capability milestone batch must have one row in `docs/execution/TASK_REGISTRY.md` with:

- task ID
- title
- owner
- status
- phase
- architecture area
- real compute impact
- required ledgers
- concise notes

Each ready or active task or batch must also have:

- required reading pack
- completion standard
- verification commands
- risk gate
- batch goal and internal checkpoints when batch mode is used

Use the status model from `TASK_REGISTRY.md`. Do not invent new status values in other documents.

## Task Admission Protocol

Codex must not jump directly from a task title to implementation. For `L2_capability_slice` and `L3_real_compute_or_infra`, complete a Task Readiness Report or concise readiness note and record the result in the task row or linked template. In capability milestone batch mode, the readiness note covers the whole batch and lists internal checkpoints. For `L1_repair`, a short dependency/closure statement in the final report is enough unless the repair changes capability maturity or public contracts.

### 0. Research Decision Gate

This gate applies only to explicitly selected `controlled` research workflows and formal scientific claims. It does not admit or block ordinary `assist`/`reproducible` calculation operations, developer implementation or bounded validation. For controlled route/method/model/parameter decisions and controlled executable nodes, prove one of these is true:

- the task implements one of the C2 research-decision capabilities;
- the task consumes `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, and `ParameterDecisionSet` refs;
- the task is explicitly `manual_reproduction_mode`, with user-supplied parameter refs, parameter source refs, qualification ceiling, and forbidden auto-upgrade fields.

If none is true, the product path is not ready for product promotion. Implement,
repair, and directly validate the affected component in an isolated developer
lane; do not use MCP tools, parser replay, dry-run previews, model predictions,
literature metadata, CLI specs, web forms, or fixed engine templates to claim
that the product research-decision gate is satisfied.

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
- batch mode, batch goal, internal checkpoints, and batch closeout validation when applicable;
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

Blocked downstream tasks may not be promoted as product-ready, but may be
implemented, repaired, and directly validated when doing so reduces the
blocker.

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
- Do not hand-write commodity structure conversion, VASP/Gaussian parsing, MD trajectory analysis, ML tracking/snapshot/HPO, literature metadata retrieval, notebook/report rendering, vector indexing, or durable workflow infrastructure unless the OSS reuse ledger records why mature libraries or official tools were rejected.
- Treat the design document tree, `DOC_INDEX.yaml`, `.kb` vector database, and `chem-design-kb` MCP as development-time retrieval infrastructure only; production packages must not import them, require them, or depend on developer-local embeddings API keys at runtime.
- Reuse legacy tools only by extraction, adaptation, adoption, fixture migration, or behavioral reimplementation under the new package boundaries.
- Do not treat old project code as automatically preferred. It is a candidate source that must be compared against official APIs/SDKs, maintained open-source packages, existing Chem Compute abstractions, and narrow new implementation.
- Choose the best implementation path for production correctness, maintainability, security, scientific traceability, package-boundary fit, testability, and dependency impact.
- Record open-source reuse checks in `docs/execution/OSS_REUSE_LEDGER.md`.
- Record legacy reuse in `docs/execution/LEGACY_REUSE_LEDGER.md`.
- Treat MCP servers as development and operations tool surfaces. Build or expand MCP tools only when a current capability slice needs direct tool access, verification, or developer retrieval. Do not make MCP completeness a substitute for product runtime capability, and do not pause product capability work to perfect unused MCP tools.

## High-Speed Capability Slices

Codex should prefer real capability slices over field-by-field receipt or ledger increments. A capability slice must advance observable behavior in at least one of these areas: parser, renderer, validator, provider, runner, campaign orchestration, knowledge projection, CLI/API, fixture replay, dry-run evidence, or authorized compute flow.

Do not register standalone tasks for JSON field exposure, receipt prettification, metadata alignment, ledger wording, renames, or process documentation unless the work blocks a capability's acceptance test. If a receipt field, metadata item, registry row, or doc update is required, include it in the capability task that needs it.

### Capability Milestone Batch Mode

Use capability milestone batch mode by default when one capability objective contains 3-6 strongly related queue items or internal checkpoints that share the same closure path, reading pack, main risk class, implementation surface, and acceptance path. The batch must fit a 2-4 hour implementation window and have one observable batch-level result. A batch has one registry row, one readiness report or readiness note, one required ledger update set, one broad closeout validation pass, and one commit unless the operator explicitly requests otherwise.

Task intake is batch-first. For system-completion work, use `docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.md` / `docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.json` as the authoritative human-curated production completion plan, and use `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md` / `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json` as the detailed claim queue. Claim the next available `SYS-T####` task in that queue and update its claim fields. `SYS-P###` entries are continuous task packages; an agent may continue through consecutive tasks in the same package when each next task depends only on the task just completed and no hard gate is crossed. After the `SYS-T####` queue is fully completed, next-stage production promotion work uses `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.md` / `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.json`; claim the next available `PROM-T####` task, update its claim fields, and continue within the same `PROM-P###` package only when the next task depends only on the task just completed and no hard gate is crossed. The older `docs/execution/AGENT_EXECUTION_PLAN.md` / `docs/execution/AGENT_EXECUTION_PLAN.json` is only a design coverage index that maps `PLAN-B###` batches to source document and section anchors; completed `PLAN-B###` status is not production completion evidence. Use `docs/execution/AGENT_TASK_QUEUE.md` / `docs/execution/AGENT_TASK_QUEUE.json` as the precision queue and `docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.md` / `docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.json` as the complete design-derived backlog. Stop the window at the first hard boundary: public contract change, scientific default, authorization/security behavior, real-compute boundary, remote mutation, dependency adoption, capability promotion, database/object-store/vector-store write, model download/training, claim release, or unrelated dominant risk. If only one item is selected, the readiness note or final report must say which boundary prevented batching.

Batch mode is not allowed when any checkpoint independently changes a public contract, scientific default, authorization or security behavior, real-compute boundary, remote mutation, database/object-store/vector-store write, capability promotion, dependency adoption, or irreversible architecture decision. Split such checkpoints into separately gated tasks.

Batch-internal checkpoints are feedback units, not task, ledger, or commit units. They should each name the local risk, expected behavior change, focused assertion, and rollback or split condition. If a checkpoint fails twice for different causes, expands beyond the batch's declared scope, or reveals a new dominant risk, stop batch execution and split the remaining work into a new task or batch.

### Design-Backed Fill-In Mode

When a task is covered by already-written target design, Codex should implement against that design instead of repeatedly proving that the design exists. Use the design documents, task row, and architecture route to identify missing implementation surfaces, then choose the largest safe batch that can be verified through one observable capability result. The pre-implementation research pass should cover:

- the authoritative design route and acceptance target;
- existing Chem Compute abstractions and package boundaries;
- mature official or open-source behavior when semantics, formats, protocols, or dependencies are involved;
- legacy behavior references only when they reduce implementation risk or fixture ambiguity.

The research pass must produce implementation choices, file surfaces, selected batch window, and focused validation commands. It should not create standalone process documents, extra task rows, or ledger entries. Use read-only subagents for broad investigation when that is faster. Split the work only for public contract changes, scientific defaults, authorization/security behavior, real compute or remote mutation, dependency adoption, capability promotion, or unrelated dominant risks.

### Resumed-Task and Real-Run Fast Path

For a resumed task with a structured handoff, first compare the handoff against live `git status`, `HEAD`, the authoritative queue row, and the exact runtime target. If they agree, continue from the named pending command. The handoff replaces repeated navigation; it does not replace live verification. Reopen architecture, reuse, graph, or symbol discovery only when a live mismatch or unexplained failure makes that context necessary.

For a closeout-only resume where implementation and focused tests are already present, use this fixed sequence:

1. Verify the scoped diff, task claim, authorization expiry, and exact process/port/job state.
2. Run the pending no-side-effect harness preflight.
3. Start the authorized real validation or state one concrete blocker within ten minutes of takeover.
4. Read and structurally audit the resulting receipt; preserve any real-run failure.
5. Update the required closeout records once.
6. Run the task-required suite and static/contract checks once, then commit and restore a clean tree.

Real-run harnesses must be staged before the final evidence namespace exists. The staging preflight must prove:

- current repository source is imported, not an installed Chem MCP copy;
- every payload passes its model, semantic, authorization-request, and resource-admission checks without connecting to the real target;
- Python, PowerShell, shell/config, and generated files parse or compile;
- authorization ID, profile ID, namespace, paths, ports, resource ceilings, commands, and stop conditions are exact;
- expected markers exist and stale version/path/profile tokens do not;
- generated content is deterministic or hash-recorded.

Use a parameterized helper or structured template. Broad string replacement of an earlier run script is forbidden for final harness generation. If a narrow substitution is unavoidable, perform it outside the final namespace, normalize line endings first, validate replacement counts and stale-token absence, parse the complete output, and only then write the authorized final copy.

The final orchestrator owns the final preflight and executes or verifies it exactly once immediately before the first side effect. A staging-only failure may be repaired in place. Once the final authorized namespace is created or any broker, scheduler, remote, database, object-store, vector-store, or queue side effect occurs, preserve that attempt and move the next attempt to a fresh authorized namespace.

Validation containment is mandatory. Focused RED/GREEN checks belong to implementation. If the required closeout package suite contains those selectors and no code changed afterward, the package suite supersedes a repeated focused GREEN run. A normal real-infrastructure closeout consists of one final orchestrator, one structured post-run audit, one required test suite, and one static/contract pass. Repeat only for a newly observed failure, a relevant post-check edit, or a separately required hard gate.

Default implementation priority is:

1. Research-decision chain: `ResearchQuestion`, `ResearchContextPackage`, `CandidateWorkflowSet`, `WorkflowScoreMatrix`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, and `ResearchDecisionPackage`.
2. Single authoritative state, task graph compilation, authorization, artifact/provenance, evidence, and repair reentry.
3. One narrow end-to-end domain closure at a time, using mature OSS, existing local/WSL/remote tools, and legacy behavior references before new code.
4. MCP expansion, UI/API projection, reports, and production hardening only as they unblock or expose the current capability slice.

Each capability task or milestone batch should include:

- a concrete capability outcome;
- batch goal and internal checkpoints when batch mode is used;
- current Chem Compute abstraction, official/OSS, legacy, and narrow-implementation selection when relevant;
- fixture, replay, dry-run, mock, or authorized real-compute acceptance;
- evidence, provenance, gate, CLI, or API observability;
- focused checkpoint tests and one minimal batch ledger set.

Break implementation into 15-30 minute or independently verifiable internal feedback units. These units are for fast correction and do not imply separate task registration, ledger entries, broad validation, commits, or PR reports. Each unit must name one local risk, the before/after closure-path effect, and one focused check that can prove the result. If the unit touches multiple dominant risks or cannot be verified independently, split it before editing.

Use an eval-first loop for implementation and repair: capture the baseline or failing signature when practical, add or identify the focused assertion, implement, then rerun the same focused check before broader closeout.

Execution loop:

1. Locate the task row and architecture route.
2. Read the smallest necessary context.
3. Inspect current abstractions before adding code.
4. Do only the reuse comparison required by the task's risk and implementation type.
5. Add a failing test, fixture, replay assertion, dry-run assertion, or batch checkpoint assertion.
6. Implement the smallest verifiable checkpoint.
7. Run narrow checkpoint validation first: touched tests and affected package tests; run the repo verifier inside the loop only when package boundaries can be affected.
8. Add the observable dry-run/evidence/provenance/gate/CLI/API result.
9. At task or batch closeout, update only required ledgers and registries.

Full-suite validation is not the default inner-loop action. Close out each change at the narrowest tier that still proves the claim:

- Micro-slice/process-rule tier: documentation, prompt, ledger hygiene, or operator-process fixes with no product behavior, public contract, capability maturity, infrastructure, or scientific-default impact. Finish all edits first; run `git diff --check` and any directly relevant parser/contract check; commit without adding task rows or execution ledger churn unless the batch/PR requires it.
- Focused implementation tier: code or fixture changes inside one bounded surface. Run touched tests through `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py ...` by default so the managed Python, local pytest fallback, package `src` paths, command, and environment are captured consistently. Then run affected package tests, `tools/verify_repo_contracts.py` when package boundaries can be affected, and only the hooks relevant to touched file types. Use hand-built `PYTHONPATH` only when the focused runner itself fails, and record that runner failure.
- Capability milestone batch tier: run focused validation at each internal checkpoint, defer ledger updates and broad checks until all checkpoints and required docs are complete, then run the batch row's required closeout commands once. Repeat a broad check only when a later edit can affect that check.
- Broad closeout tier: public contract changes, cross-package behavior, batch/PR/stage closeout, task-registry-required verification, installer/runtime routing changes, or real infrastructure. Run the task or batch row's required commands plus full `uv run pre-commit run --all-files`, full `uv run pytest`, slow installer selectors, design KB refreshes, or integration checks only where relevant.

Do not run a broad check, edit evidence or ledger text afterward, and then rerun the same broad check by habit. Order closeout as: finish implementation and required records, run the chosen verification once, stage, commit, then inspect `git status --short`. Repeat a slow check only when the post-check edit can affect that check's result.

Ledger content should be concise:

- `TASK_LOG`: short outcome, selected reuse path, validation, and risk.
- `PR_LEDGER`: one row.
- `TEST_EVIDENCE`: command, result, and short note.
- `OSS_REUSE_LEDGER` / `LEGACY_REUSE_LEDGER`: only when official/OSS or legacy alternatives were actually compared or reused.
- Component, interface, source, dependency, and compute registries: only when public contracts, providers, dependencies, or compute records change.

Design-tree synchronization should be tiered:

- Ordinary implementation slice: update code/tests, required repository ledgers, and only the matching design-tree queue status when that state changes.
- Contract, path, fixture, or acceptance change: update the directly affected design-tree spec file only.
- Document add/delete/rename, capability mapping change, or index metadata change: refresh `DOC_INDEX.yaml` and rebuild the design KB.
- Stage closeout: update overview/audit summaries once, then refresh the design KB once.

## Decision Levels

| Change type | Required decision record |
|---|---|
| L0 trivial change, operator-process rule, or prompt/doc hygiene with no product impact | Commit message and final report evidence only, unless requested by the operator |
| L1 focused repair inside one existing behavior path | Commit message and final report evidence by default; task registry or ledgers only when public contracts, capability maturity, scientific defaults, authorization/security behavior, real side effects, PR/stage closeout, or operator request require them |
| L2 routine capability slice or milestone batch | One task registry row, one closeout task log, one PR ledger row, and one test evidence row at the task or batch boundary |
| Dependency selection or official SDK choice | OSS reuse ledger and external dependency registry when dependency changes |
| Legacy extraction, adaptation, or rejection | Legacy reuse ledger |
| New shared core contract or ownership boundary | ADR plus component/interface registry |
| Real compute or infrastructure side effect | Compute authorization and compute run registry |
| Irreversible governance/process change | ADR plus decision log |

## Required Ledger Updates

Ledger updates are tiered. They are required once for each `L2_capability_slice`, `L3_real_compute_or_infra`, capability milestone batch, or PR/stage closeout. They are not required for `L0_trivial`, fast-lane `L1_repair`, small-source, fixture-only, prompt-only, or operator-directed process-rule changes unless one of the escalation conditions below applies.

The default `L2`/`L3` closeout set is:

- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`

For `L0`/small `L1` work, put the verification command and result in the commit message and final report instead of adding ledger rows. Escalate to the default closeout set only when the change:

- performs real side effects;
- changes a public contract, capability maturity, authorization/security behavior, or scientific default;
- changes or adopts an external dependency;
- extracts, adapts, or rejects legacy code as part of the implementation path;
- is part of a PR/stage closeout; or
- is explicitly requested by the operator.

Depending on the escalated task, also update:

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
