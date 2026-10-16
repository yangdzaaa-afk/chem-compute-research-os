# AGENTS.md

## Mission

### Daily computation priority

The default product is a practical Codex calculation tool. `assist` and
`reproducible` operations must not require ResearchDecisionPackage,
TaskCenter/StateCenter admission, signed research review or capability
promotion merely to read, prepare, execute or inspect a calculation. Those
research-governance requirements apply to explicitly selected `controlled`
workflows and formal scientific claims. This user-directed correction takes
precedence over older universal research-gate wording in this repository.

Daily execution still requires valid inputs, explicit project/remote scope,
resource budgets, existing operation-level authorization for remote mutations,
no unsafe overwrite and truthful results. Reuse a project authorization scope;
generate internal tickets and execution records automatically. Do not request
the same authorization again while it remains valid and covers the action.
Bounded developer validation retains the standing authority below.

This repository is a greenfield monorepo for a fully automated computational chemistry Research OS. It must replace the prior separated VASP / MD / Gaussian / ML codebases with one coherent architecture.

The repository is intentionally incompatible with legacy import paths and legacy CLIs. Do not preserve old names unless an explicitly approved task adds a one-off import bridge for data migration tooling.

The legacy repositories contain many valuable tools. Codex may inspect, extract, adapt, and reuse user-owned legacy tools, but must not import legacy packages as production dependencies or preserve legacy workflow architecture. Legacy code is a candidate source, not an automatic preference. When mature open-source, official APIs/SDKs, existing Chem Compute abstractions, or a narrow new implementation are better for production correctness, maintenance, security, scientific traceability, and architecture fit, choose the better path and record the decision. Read `docs/22_LEGACY_TOOL_REUSE_POLICY.md` before any task that touches old code.

## Windows PowerShell collection guard

- Never pipe directly from a statement-form `foreach (...) { ... }` block. PowerShell parses `} |` after a `foreach` statement as an empty pipeline element.
- Materialize the statement result first, then pipe it: `$rows = @(foreach (...) { ... })` followed by `$rows | ConvertTo-Json` or another consumer. The `@(...)` wrapper is the standard form for a collection, including an empty or one-item result.
- Use pipeline-native `ForEach-Object` only when the input is already a pipeline and no statement-level loop control is required. Before running a generated PowerShell command containing `} |`, inspect and correct this distinction. Do not retry the same shape.
- This is an executable invariant, not a memory hint: run `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_powershell_safety.py <script.ps1>` for every temporary or generated script before executing it. The same check runs in pre-commit and `tools/verify_repo_contracts.py` for repository scripts.
- For JSON, backslash-heavy paths, or multiple statements, write a temporary `.ps1`, run the safety check, and execute it with `powershell.exe -NoProfile -File <script.ps1>`. Do not compose a statement-form loop and its consumer in one inline `-Command` pipeline.
- Use `-LiteralPath` only on cmdlets that actually support it. For literal directory creation, prefer `[System.IO.Directory]::CreateDirectory($path)`; validate the resolved target before any recursive delete or move instead of inventing an unsupported parameter.
- Do not embed JSON, backslash-heavy Windows paths, or nested Python string literals in `python -c`. Write a short temporary `.py` or `.ps1` file, syntax-check it, and run that file once.

## Required reading order for non-trivial work

1. `docs/ARCHITECTURE_MAP.md`
2. `docs/execution/TASK_REGISTRY.md`
3. `docs/03_CODEX_EXECUTION_PROTOCOL.md`
4. The task's required reading pack from `TASK_REGISTRY.md`
5. Relevant package-level `AGENTS.md`
6. Relevant ADRs under `docs/adr/`
7. Relevant registries under `docs/execution/`

If the task is not yet registered, create or update a concise task row in `TASK_REGISTRY.md` and use `ARCHITECTURE_MAP.md` to select the smallest sufficient reading pack. Do not default to reading every architecture document.

Always include these conditional documents when applicable:

- `docs/22_LEGACY_TOOL_REUSE_POLICY.md` if legacy code is inspected, reused, ported, or compared.
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md` before implementing any non-trivial feature.
- `docs/14_REAL_COMPUTE_AUTHORIZATION.md` before real compute, SSH, SLURM, queue consumers, object-store writes, or database migrations.

## Developer validation authority

The project developer agent has standing authorization from the project owner
to use user-owned local and remote infrastructure for bounded development and
scientific workflow validation. Do not treat product authorization tickets,
`ResearchDecisionPackage`, `TaskGraph`, capability promotion, or claim-release
status as developer permission checks.

- Directly probe installed software, MCPs, runners, schedulers, remote paths,
  and scientific executables when that establishes actual behavior.
- For a remote write or computation, use the user-named project or an isolated
  validation namespace, the smallest useful resource and walltime scope, and
  do not touch unrelated projects, users' jobs, or shared production data.
- Record a concise developer validation receipt outside the repository: target,
  command, code/version, material input summary, output/observation, resource
  scope, and conclusion. It is not a product execution record or a scientific
  claim.
- When a capability touches a remote backend, a source-backed test or dry-run
  is insufficient by itself if the relevant behavior can be tested on the
  available backend. Run the narrowest credible live smoke and report its
  actual result.
- Product execution, persistent shared-infrastructure mutations, and released
  scientific claims continue to use their product authorization, evidence, and
  qualification controls. Test those controls when they are the feature under
  development.

## Development directory boundary

This repository is a development workspace. Real compute authorization, execution records, precheck reports, installation readback, and remote run artifacts must not be created here.

**Task level classification:**

- Source code, unit tests, fixtures, fake runners, and source-backed MCP tests default to `L0_trivial` or `L1_repair`.
- Task level is determined by the actual action in this round, not by module names. Do not automatically escalate to `L2` or `L3` merely because a module is named VASP, MCP, runner, or authorization.

**Development directory restrictions:**

- Do not create real compute authorizations, execution JSONL, precheck reports, installation readback, or remote run artifacts in the development directory.
- `examples/compute_authorizations/` may contain only templates and `TEST-AUTH-*.yaml` test fixtures.
- `.gitignore` excludes real authorization patterns, but runtime path validation is the primary guard.

**Real execution evidence root:**

- Real execution must explicitly set `CHEM_COMPUTE_EVIDENCE_ROOT` environment variable (e.g., `B:\Chem_Compute\evidence`).
- When this variable is not set, real execution entrypoints must refuse to run before any side effect.
- All authorization tickets, execution records, precheck hashes, runner logs, collected artifacts, and parser receipts must be written to the external evidence root, never to the source repository.

## Fast lane for focused repairs

When the user reports a concrete operational bug and the fix is limited to one existing behavior path, use the fast lane instead of the full capability-batch workflow.

Fast-lane scope includes scheduler submit wrappers, path/cwd bugs, command quoting, status classification, small parser crashes, fixture regressions, and other clear defects where the desired behavior is already known.

Fast-lane rules:

1. Do not create or expand a broad task batch.
2. Do not update `TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, capability registries, risk ledgers, or OSS/legacy ledgers unless the change performs real side effects, changes a public contract, changes authorization/security behavior, changes scientific defaults, or the user explicitly asks for ledger updates.
3. For real side effects, record only the required authorization and compute-run evidence; do not add duplicate narrative rows across multiple ledgers unless closing a capability milestone.
4. Verify with the shortest credible path: one focused regression test or direct reproducer, one real remote smoke when the bug is remote-only, and a directly relevant lint/compile check.
5. Do not run installed runtime sync, broad pytest selectors, full repository validation, design index refresh, or adjacent engine suites unless the touched code or the user request directly requires it.
6. Commit the focused repair after the narrow checks pass and report the exact evidence. If the narrow check fails, fix that failure directly instead of expanding process.

If a fast-lane repair later proves to affect architecture, public contracts, authorization policy, or scientific defaults, promote it to the normal task workflow at that point. Do not start there by default.

## 用户可见汇报语言（User-facing reporting language）

- 聊天进度、计划、风险、任务总结和最终汇报必须中文优先。
- 代码、命令、文件路径、包名、接口名（API names）、标识符（identifiers）和结构字段（schema fields）保持原始英文拼写。
- 需要保留英文技术词以便追踪时，先写中文解释，再把英文放在括号里，例如 `开源复用门禁（OSS reuse gate）`。
- 不要在面向用户的状态汇报里使用英文堆叠的工程缩写。
- 面向用户的执行汇报必须先解释功能、业务影响、风险边界和验证结论；内部类名、函数名、字段名、命令范围等只在用户要求、审计追溯或定位文件时补充。
- 不要把内部实现名称当作汇报主语或主要结论。对非编程用户，先用自然语言说明新增了什么检查、阻止了什么风险、下一步还不能做什么，再按需给出括号中的原始追踪名。
- 这是一条强制出口规则，不得因任务完成、提交说明、代码审查、工具输出、上下文压缩或自动续跑而跳过。
- 面向用户汇报必须重新组织为用户可读中文，不得直接粘贴提交说明、测试输出、内部状态、对象字段或流水线名称作为正文。
- 收尾汇报必须按顺序回答：做成了什么、对当前目标有什么用、没有做什么或仍受哪些边界限制、验证了什么、提交或未提交状态。
- 每个必须保留的英文内部名出现前都要有中文解释；除命令、路径、提交号、错误原文、接口名和字段追溯外，不得把英文内部名单独作为小标题、主语或结论。
- 如果技术细节难以向非编程用户解释，先写一到两句中文结论，再把必要追踪名放入括号；不能用“任务名或提交说明本来如此”作为跳过理由。
- 发送前若发现正文主要由英文对象名、状态枚举、字段列表或流水线名组成，必须先改写为上面的中文汇报结构。

## Execution source of truth

- Use `docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.md` and `docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.json` as the authoritative human-curated production completion plan. It is organized by real capability deliverables, not by design-section count.
- Use `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md` and `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json` as the detailed claim queue. Agents claim `SYS-T####` tasks from this queue; `SYS-P###` items are continuous task packages, not the smallest work unit.
- After the `SYS-T####` system-completion queue is fully completed, use `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.md` and `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.json` as the next-stage production promotion claim queue generated from still-open `PRODUCTION_GAP_LEDGER.md` rows. Agents claim `PROM-T####` tasks from this queue and keep `SYS-T####` as historical completion evidence.
- Use `docs/execution/AGENT_EXECUTION_PLAN.md` and `docs/execution/AGENT_EXECUTION_PLAN.json` only as the design coverage index for source document and section anchors. Completed `PLAN-B###` status is not proof of production completion.
- For system-completion work, claim the next available `SYS-T####` task from `AGENT_SYSTEM_COMPLETION_QUEUE`, update its claim fields, and continue within the same `SYS-P###` package when the next task depends only on the task just completed and no hard gate is crossed. Do not rediscover or re-register design scope already covered by that queue unless its source-anchor coverage is wrong.
- For production-promotion work after `INIT-0285`, claim the next available `PROM-T####` task from `AGENT_PRODUCTION_PROMOTION_QUEUE`, update its claim fields, and continue within the same `PROM-P###` package only when the next task depends only on the task just completed and no hard gate is crossed. Do not reopen the closed `SYS-T####` queue unless correcting stale metadata.
- Use `docs/execution/TASK_REGISTRY.md` for current task queue, priority lane, task status, required reading, completion standards, and verification commands.
- Use `docs/execution/CAPABILITY_REGISTRY.md` for capability maturity, promotion readiness, closure level, mock debt, and downstream usability.
- Use `docs/execution/TEST_EVIDENCE.md` for validation facts; task logs and PR rows must not claim more than recorded command results.
- Use ADRs and `docs/execution/DECISION_LOG.md` for durable architecture and process decisions.
- If sources conflict, follow the stricter or blocking source and update the stale source in the same scoped change when practical.

## Local language environment and indexes

- The project working tree may live on `D:`, but Python, `uv`, Git wrappers, and scientific Python environments default to `B:\Chem_Compute`.
- Do not use the project `.venv` or old `D:\ProgramData\PyCharm` Python paths as automatic fallbacks.
- Use `tools/start_task_context.py` once at task start to check the design-tree index, implementation queue entry, and code graph freshness.
- Use the design-tree vector index for semantic design retrieval, `code-review-graph` for project structure and impact analysis, and Serena for symbol-level navigation and edits.
- Do not rebuild the design-tree vector index or refresh broad design docs for ordinary code-only progress updates.

## Project-owned Chem MCP runtime freshness

- Treat Chem Compute MCP routers and domain servers whose source lives in this repository, including `tools/mcp`, as mutable project runtime. An already installed or running copy may predate the current source because its process has not been synced or restarted.
- During implementation, debugging, and validation of project-owned Chem MCP behavior, run the current repository source entrypoint or a source-backed subprocess. Do not use an installed Chem MCP copy as evidence for current source behavior unless it was intentionally synced and restarted and the tested commit is recorded.
- Installed-copy smoke is supplemental evidence only after that sync/restart; source-backed tests remain the implementation authority.
- This freshness restriction applies only to Chem MCP servers developed by this repository. Independent MCPs and development tools not owned by this repository, such as `code-review-graph`, Serena, browser automation, and external research connectors, may be used normally.

## Non-negotiable architecture rules

1. `chem_compute_core` owns shared runtime abstractions, domain models, workflow primitives, artifact/provenance contracts, validation gates, policy, compute authorization, remote execution ports, and plugin registration.
2. Engine packages must not implement duplicate CAS, artifact stores, provenance systems, validators, approval systems, remote runners, queue systems, CLI frameworks, or knowledge stores.
3. Engine packages own only domain-specific logic: input rendering, output parsing, recovery handlers, scientific validators, and analysis for that engine family.
4. `chem_compute_campaign` owns cross-engine DAG planning, research campaign orchestration, active learning loops, hypothesis routing, and multi-engine decision policies.
5. `chem_compute_knowledge` owns literature, entity normalization, claim graphs, memory, retrieval policies, and hypothesis evidence binding.
6. Production packages must not import from `scripts`, `tools`, tests, notebooks, examples, or deployment folders.
7. CLI behavior must be exposed only through the `chem-compute` command family.
8. No hard-coded secrets, credentials, hosts, project names, HPC accounts, database passwords, object-store keys, or API tokens.
9. Product computation is allowed only when a valid compute authorization record exists and is logged before execution. Developer validation follows the developer validation authority above.
10. Every completed capability batch or PR must update the execution ledgers.
11. Any reuse of legacy tools must be recorded in `docs/execution/LEGACY_REUSE_LEDGER.md`.
12. Before implementing any non-trivial feature, search for mature open-source implementations and record the decision in `docs/execution/OSS_REUSE_LEDGER.md`.
13. If a capability exists in old code, compare it against official/open-source/current-repo alternatives and choose the best implementation path; do not copy legacy code merely because it exists.

## Scientific workflow rules

Systematic redesign of scientific workflows is allowed, but every scientific default must be explicit, versioned, and traceable to a method profile. Do not silently change a method profile. Add or update a method profile, gate, and evidence record instead.

Reject literature sources classified as Editorial, Comment, News & Views, feature introduction, perspective without original results, or magazine/news item unless an explicitly approved task is about non-primary-source context. Primary research, methods papers, datasets, official software documentation, and official standards are preferred.

## Product execution and developer validation

Before a Chem Compute product run, a persistent shared-infrastructure mutation,
or a formal scientific result, create or update a file under
`examples/compute_authorizations/` or `docs/execution/COMPUTE_RUN_REGISTRY.md`
with:

- purpose
- operator
- code version or commit
- runner profile
- resource budget
- walltime budget
- allowed commands
- expected artifacts
- rollback/stop condition

After product execution, append actual commands, run IDs, artifact IDs, logs,
cost/resource usage, and outcome. Bounded developer validation is governed by
the concise receipt above, unless the product authorization/evidence path is
the behavior being tested.

Product authorization timeline evidence must use one clock domain for ordering. Before
the first side effect, preflight must verify that the ticket's declared
`created_at` is not later than the same-host preflight time and must bind the
ticket hash. Preserve scheduler and remote-host timestamps as raw evidence, but
do not use them to reorder local authorization and submission events unless a
clock-offset or synchronization record is also captured.

## Codex execution protocol

For every task or capability milestone batch:

1. Identify the task row and required reading pack in `docs/execution/TASK_REGISTRY.md`.
2. Identify the authoritative docs and ADRs through `docs/ARCHITECTURE_MAP.md`.
3. Search for existing internal abstractions before adding new ones.
4. Search for mature open-source implementations before building non-trivial functionality from scratch.
5. Check license, maintenance, architecture fit, and dependency impact before reuse.
6. If legacy implementations or configurations exist, compare them with official/open-source/current-repo alternatives and select the best production path.
7. Update code and docs together.
8. Run the smallest meaningful validation first, then broader validation.
9. Update `docs/execution/TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, `OSS_REUSE_LEDGER.md` when applicable, and any affected registry at the task or batch closeout boundary.
10. In the final PR report, list changed files, compatibility impact, validation commands, failures, risks, open-source reuse decision, legacy alternatives considered, selected option, and next recommended task.

## Capability-Gated Task Admission

- Codex must perform dependency and closure analysis before implementation.
- Codex must not implement downstream capabilities as mainline work when upstream capability clusters are missing.
- Codex must distinguish task completion from capability promotion.
- Mock or dry-run success cannot be used as promotion evidence unless the promotion target explicitly allows that level.
- Capability promotion is required before a capability can be treated as a dependable upstream.
- Receipt-field or metadata-only tasks are not mainline unless they reduce closed-loop distance or unblock a capability acceptance test.
- A blocked product dependency blocks promotion or release, not implementation,
  repair, or bounded developer validation of the affected capability.

For each non-trivial task or capability milestone batch, Codex must:

1. Create or refresh a Task Readiness Report before editing production code.
2. Look up required upstream capabilities in `docs/execution/CAPABILITY_REGISTRY.md`.
3. Record the dependency gate, closure gate, mock/dry-run debt gate, mainline eligibility decision, allowed action mode, verification plan, and promotion target.
4. Treat historical task status and phase labels as execution history only; neither is proof that a capability is promoted or usable as a dependency.
5. Update the capability registry and promotion record whenever a task changes capability maturity or downstream usability.

## Validation strategy

Validation must be proportional to change impact:

**Development phase (before commit):**
- Affected tests only
- Directly relevant static checks (Ruff, format, compile for touched files)
- `tools/verify_repo_contracts.py` only when package boundaries or cross-package contracts may be affected

**Batch/package closeout:**
- Affected package test suite
- Full static checks for the package
- Cross-package integration tests only if public interfaces changed

**Never during development:**
- `uv run pre-commit run --all-files` for small changes (use `--files` for task files only)
- Full `uv run pytest` unless the task row requires it or public/package boundaries changed
- Installed runtime sync for source-backed MCP or runner tests
- Design KB refresh for code-only changes
- Adjacent engine test suites

For narrow pytest validation, Codex should run `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py ...` instead of hand-building `PYTHONPATH` or reporting the command as a user follow-up. The focused runner is the default local pytest entry point because it uses the managed B-drive Python, reuses `work\pytest-target`, adds package `src` paths, and prints the exact command/environment for evidence. Fall back to manual `PYTHONPATH` construction only if this runner itself is broken, and record that failure.

Small-source or fixture-only slices must obey a hard speed guard. If the change is not real compute, not a public contract change, not a scientific-default change, not a security boundary expansion, and not a capability-promotion closeout, Codex must finish by the shortest credible path: focused failing test or direct reproducer, minimal implementation, one focused GREEN selector, directly relevant lint/compile check, concise ledger update only when required, then commit. Do not run installed runtime sync, installed wrapper smoke, full repository validation, broad pytest, broad design checks, or repeated validation-after-ledger cycles unless the task row explicitly requires it or the next step is a real side effect. If such a slice reaches about 20 minutes without being ready to commit, stop and report the blocker or the exact remaining command before continuing.

## High-speed capability-slice workflow

Implementation work must prioritize real capability slices over receipt-field or documentation-only increments. A valid implementation task should move at least one observable system capability forward: parser, renderer, validator, provider, runner, campaign, knowledge, CLI, fixture replay, or authorized compute flow.

Do not open standalone tasks for JSON field exposure, receipt prettification, metadata alignment, ledger wording, renames, or process documentation unless that work blocks a registered capability acceptance test. Fold necessary receipt fields, metadata, and docs into the capability task that needs them.

Default to capability milestone batches when 3-6 strongly related queue items or checkpoints advance the same closure path and share the same dominant risk class, reading pack, acceptance path, and closeout validation. The default intake unit is a batch window, not a single task: run `python tools/agent_task_queue.py next --write` and pull the next 3-6 ready or unimplemented queue items from `docs/execution/AGENT_TASK_QUEUE.md` / `docs/execution/AGENT_TASK_QUEUE.json`, with `docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.md` / `docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.json` as the complete design-derived backlog. A batch may share one task row, one readiness report, one ledger update set, one broad validation pass, and one commit. Single-item execution is allowed only when fewer than 3 eligible items exist, the next item hits a hard boundary, or batching would mix unrelated dominant risks; report that reason before proceeding. Batch mode is forbidden when a checkpoint independently changes public contracts, scientific defaults, authorization or security behavior, real compute, remote mutation, database/object-store writes, capability promotion, or another irreversible boundary; split those checkpoints into separately gated tasks.

When the target design is already written, use design-backed fill-in mode. Treat the design as the source of truth, do not relitigate it through repeated readiness paperwork, and select the largest safe implementation batch that fills missing code under that design. Start with a short research pass over the design route, current Chem Compute abstractions, relevant official/OSS behavior, and legacy references only when they can reduce implementation risk. The output of that pass is an implementation map, selected batch window, and test plan, not new process documents. Use subagents for read-only investigation when the surface is broad. Split only at hard boundaries: public contract changes, scientific defaults, authorization/security, real compute or remote mutation, dependency adoption, capability promotion, or unrelated dominant risks.

## Documentation update strategy

Documentation updates must be proportional to actual impact:

| Task type | Commit message | TASK_LOG | PR_LEDGER | CAPABILITY_REGISTRY | TEST_EVIDENCE |
|-----------|----------------|----------|-----------|---------------------|---------------|
| L0/L1 no side effects | Required, complete | No | No | No | No |
| L2 candidate, no side effects | Required, complete | Concise entry | No | Only if capability status or usable boundary changes | No |
| L2 with side effects | Required, complete | Concise entry | One row summary | Only if capability status or usable boundary changes | Only for new validation facts |
| L3 real compute | Required, complete | Full entry | One row summary | When capability maturity changes | Real execution evidence |

**Key principles:**

- `TASK_LOG` is the task narrative source; keep entries concise with selected reuse path, validation, internal checkpoints, and remaining risk.
- `PR_LEDGER` is one row per task or batch; do not duplicate `TASK_LOG` content.
- `CAPABILITY_REGISTRY` updates only when capability status (e.g., candidate → integration_validated) or downstream usability boundary actually changes, not for every code edit.
- `TEST_EVIDENCE` records actual commands and results only; do not add entries when running existing tests without new validation facts.
- For pure model definitions, source-backed MCP tests, fixtures, or focused repairs: commit message is sufficient.

Closeout records must be consolidated by default. `L0_trivial`, fast-lane `L1_repair`, small-source, fixture-only, prompt-only, and operator-directed process-rule changes must not create or update `TASK_REGISTRY.md`, `TASK_LOG.md`, `PR_LEDGER.md`, `TEST_EVIDENCE.md`, capability registries, risk ledgers, reuse ledgers, or design-tree files unless they perform real side effects, change public contracts, change authorization/security behavior, change scientific defaults, change capability maturity, are part of a PR/stage closeout, or the user explicitly asks for those records. Put validation evidence for those small changes in the commit message and final report. For `L2_capability_slice`, `L3_real_compute_or_infra`, and milestone batches, write one closeout record set at the task or batch boundary instead of checkpoint-by-checkpoint ledger churn.

Within a capability task or batch, keep the smallest verifiable internal loop:

1. Select the task row and architecture route.
2. Read only the minimum task-specific context.
3. Check current Chem Compute abstractions first.
4. Compare official/OSS/legacy/narrow implementation options only as far as the task requires.
5. Add a failing test, fixture, replay assertion, or dry-run assertion.
6. Implement the smallest verifiable checkpoint.
7. Run narrow checkpoint validation first.
8. Expose one observable dry-run, evidence, provenance, gate, CLI, or API result.
9. Defer ledger and registry updates to the task or batch closeout boundary unless the checkpoint is independently committed, changes capability maturity, triggers real compute, or changes a public contract.

During implementation, default validation is narrow: touched tests, affected package tests, and `tools/verify_repo_contracts.py` when package boundaries can be affected. Batch-internal checkpoints should run focused validation only and continue while failures are local and understood. Before committing, run the current task or batch required verification commands, but choose the smallest closeout tier that matches the change. For a small-slice commit or milestone batch commit, finish all code/docs/ledger edits first, then run the chosen validation once and commit. Do not validate, edit evidence, and rerun the same broad checks unless the final edit can affect those checks. Run `uv run pre-commit run --all-files`, full `uv run pytest`, slow installer selectors, design KB refreshes, or broad integration checks only when the task row requires them, the change crosses public/package boundaries, product contracts changed, a batch/PR/stage is closing, or the touched files make that broad check directly relevant.

Before any mutating `pre-commit run --all-files`, capture `git status --short` and run the non-mutating baseline probes for text hygiene, `ruff check`, and `ruff format --check`. Format and lint the task files explicitly before the probe. If the all-files probes already fail only on out-of-scope tracked files, do not launch mutating all-files hooks: run `pre-commit run --files <task files>` instead, preserve the baseline failure in evidence, and keep the task commit scoped. If a hook nevertheless edits files outside the captured task set, restore only the hook-created differences after verifying them against the pre-hook status snapshot. Never use an all-files hook as an implicit repository-wide formatter in a dirty worktree.

For narrow pytest validation, Codex should run `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py ...` instead of hand-building `PYTHONPATH` or reporting the command as a user follow-up. The focused runner is the default local pytest entry point because it uses the managed B-drive Python, reuses `work\pytest-target`, adds package `src` paths, and prints the exact command/environment for evidence. Fall back to manual `PYTHONPATH` construction only if this runner itself is broken, and record that failure.

Small-source or fixture-only slices must obey a hard speed guard. If the change is not real compute, not a public contract change, not a scientific-default change, not a security boundary expansion, and not a capability-promotion closeout, Codex must finish by the shortest credible path: focused failing test or direct reproducer, minimal implementation, one focused GREEN selector, directly relevant lint/compile check, concise ledger update only when required, then commit. Do not run installed runtime sync, installed wrapper smoke, full repository validation, broad pytest, broad design checks, or repeated validation-after-ledger cycles unless the task row explicitly requires it or the next step is a real side effect. If such a slice reaches about 20 minutes without being ready to commit, stop and report the blocker or the exact remaining command before continuing.

Ledger entries must stay concise. `TASK_LOG` should be a short task or batch summary with selected reuse path, validation, internal checkpoints, and remaining risk; `PR_LEDGER` should stay one row; `TEST_EVIDENCE` should record actual commands and results only. Update `OSS_REUSE_LEDGER`, `LEGACY_REUSE_LEDGER`, `COMPONENT_REGISTRY`, `INTERFACE_REGISTRY`, `SOURCE_REGISTRY`, and compute registries only when the task or batch actually changes or compares those areas.

For operator-directed process-rule or ledger hygiene fixes that do not change product behavior, capability maturity, public contracts, infrastructure, or scientific defaults, do not open standalone capability tasks or run capability validation. Update the governing rule in place, run document-level checks such as `git diff --check` plus any directly relevant parser/contract check, and commit. Keep the evidence in the commit message or final report unless a batch/PR closeout explicitly requires ledger rows.

### Authorized Production-First Execution

Default to mature production libraries, official tools, current Chem Compute abstractions, and authorized real validation instead of hand-written substitutes. Dependency size, install work, API churn, or the need for cluster validation are not reasons to stay on fixtures or narrow parsers when the capability needs real behavior; pin/register versions and add contract tests instead.

For scientific or program semantics, research official documentation, maintained OSS documentation, or primary methods sources before encoding behavior unless the exact source is already in the repo. Record the source and decision in the relevant ledger, then implement through package-owned adapters that emit Chem Compute contracts; do not leak third-party objects into shared public contracts.

Local parsing, dependency installation, and real compute validation on authorized idle resources are allowed by default when they advance the registered capability. Do not pause to ask unless the action is destructive, consumes non-idle or shared resources, modifies other users' files or jobs, exposes credentials, mutates shared production data, or leaves the current authorization boundary. Public contract or scientific-default changes require contract, test, and ledger updates in the same task, not avoidance of production implementation. Log commands, job IDs, artifacts, and outcomes for every real infrastructure action.

Before final acceptance of a real infrastructure adapter, verify that the authorization ID, exact runner/broker/storage profile ID, target namespace, and resource ceilings match the executed profile; read back the runtime-normalized configuration as well as the payload. If a preliminary real write exposes a mismatch or implementation defect, preserve that evidence, fix the defect, create or amend authorization before the next side effect, and rerun acceptance in a fresh namespace. Do not retroactively relabel preliminary evidence as the final authorized run.

### Resume and Real-Run Speed Guard

When a task resumes from a structured handoff and the repository state matches that handoff, use the handoff as the navigation index. During the first ten minutes, verify only `git status`, `HEAD`, the exact queue/task row, relevant process/port/job state, and the next pending command. Do not reread broad architecture packs, repeat OSS/legacy research, rebuild indexes, or invoke both code-graph and symbol tools for already-located code unless the handoff is missing evidence, conflicts with the live tree, or the pending failure requires new impact analysis. A closeout-only resume must either start the pending authorized validation within ten minutes or report one concrete blocker; it must not restart discovery.

Before creating an authorization-scoped final run directory, broker store, remote namespace, database namespace, or object-store prefix, validate the harness in a disposable non-evidence staging location. The no-side-effect preflight must cover current-source imports, model/admission checks for every planned payload, Python/PowerShell/config syntax, exact profile/authorization/path/port/resource bindings, required output markers, and absence of stale version or path tokens. Prefer one parameterized helper and structured configuration. Do not generate a real-run helper by copying an older script and applying broad text replacements. If a narrow transformation is unavoidable, normalize line endings and validate the complete transformed content in memory before writing the final namespace.

For containerized database validation, the no-side-effect preflight must also inspect the pinned image's runtime configuration, including version, immutable digest, data-directory environment, and declared volumes. Mount ephemeral storage at the image-declared root, keep automatic container removal disabled until logs and sanitized runtime state are preserved, and validate the exact engine-normalized inspect shape with a pure checker shared by preflight and execution. Docker may report tmpfs only through `HostConfig.Tmpfs` while leaving `Mounts` empty; tests must use the observed representation instead of assuming duplicate metadata surfaces.

Use one disposable no-side-effect preflight before a developer validation or a
product run. Repeat it and require byte-identical reports only when diagnosing
non-determinism or accepting a persisted product preflight artifact. Keep
persisted hashed payloads deterministic: resolve short Git refs to full commits,
preserve raw porcelain status columns, bind planned timestamps to the
authorization/configuration, and exclude wall-clock defaults, random IDs, or
other per-run values. A diagnosed mismatch blocks the affected product run,
not unrelated developer investigation.

A failed no-side-effect staging preflight is not a compute run and may be repaired in place without creating a new authorization version. After an authorization-scoped final namespace is created, a broker/service is started, a scheduler/API command is sent, or a database/object/vector-store write occurs, preserve the failed evidence and use a fresh authorized namespace for the next attempt. The final orchestrator must run or verify the complete preflight exactly once immediately before its first real side effect and record the preflight hash/result.

Avoid contained validation duplication. Use a focused selector during implementation; at closeout, if the required package suite contains that selector and no later code edit occurred, do not rerun the focused selector after the package suite. Run one final real orchestrator, one structured post-run audit, the task-required suite, and one static/contract closeout pass. Additional runs require a concrete new failure, a post-check edit that can affect the result, or an independently required hard gate.

### Controlled Self-Evolution

After each completed capability batch, and after a high-risk standalone task, Codex must perform a short process delta and apply the smallest safe improvement when it would speed future tasks without weakening quality gates:

```text
Process delta:
- slow point:
- repeated work:
- reusable automation:
- proposed rule/script change:
- apply now: yes/no
```

Set `apply now: yes` when the same manual step has appeared in at least two completed batches or high-risk standalone tasks, or when a tiny rule/script change clearly removes a current bottleneck with low risk. Prefer, in order: tightening an existing AGENTS.md rule, extending an existing `tools/` script, then adding a small focused `tools/` script. Do not create a framework, add dependencies, broaden scope, reduce testing/verification/evidence/authorization/security standards, or pause the current capability task or batch for speculative process work.

## Duplication ban

If adding code that resembles any of the following, stop and use or extend `chem_compute_core` instead. If similar code exists in a legacy repository, extract only the useful behavior and record the reuse; do not copy the old framework:

- artifact store
- content addressing
- provenance graph
- event log
- compute runner
- SSH/SLURM adapter
- validation gate
- approval/authorization system
- schema registry
- CLI registry
- plugin registry
- long-term memory
- queue abstraction

## Validation commands

Preferred full validation:

```bash
uv sync --all-packages --all-extras --dev
uv run python tools/verify_repo_contracts.py
uv run pytest
uv run ruff check .
uv run mypy packages
```

If dependencies are not yet available, run at minimum:

```bash
python tools/verify_repo_contracts.py
python -m compileall packages tools
```

## Subagent usage

Use subagents to increase throughput only when the task can be split cleanly. For small single-file or ledger-only work, the main agent should work alone. For medium tasks, subagents should usually perform read-only investigation across current abstractions, official/OSS options, legacy behavior, and tests. For larger capability slices, writable subagents are allowed when ownership is isolated by package, file set, fixture set, or test surface; each writable subagent must declare its file scope before editing and must not modify shared ledgers, task registry rows, or the same files as another subagent. The main agent owns interface decisions, conflict resolution, final edits, ledger/registry updates, validation, commit, and push. Legacy-code subagents must classify reusable assets using `docs/22_LEGACY_TOOL_REUSE_POLICY.md`. Subagent findings must be summarized in `docs/execution/SUBAGENT_REPORTS/` only when they affect architecture or implementation.

## Workspace hygiene rules

Keep the working directory clean after every task completion. The workspace is a development environment, not an output storage location.

**Mandatory cleanup after task completion:**

1. **Remove temporary scripts**: Delete any `temp_*.py`, `debug_*.py`, `test_*.py` scripts created for one-time debugging or verification.
2. **Remove test outputs**: Delete `*.txt`, `*.log`, `*_output.*` files produced by test runs, unless they are permanent fixtures or test baselines committed to the repository.
3. **Remove compute artifacts**: Delete calculation output files (`.chk`, `.fchk`, `.edr`, `.gro`, `.xtc`, `.log`, `.out`, `.err`) from the workspace root. Real computation artifacts belong in the external evidence root (`B:\Chem_Compute\evidence\`), not the source repository.
4. **Clean work directories**: Remove temporary files from `work/`, `examples/scratch/`, or any other staging directories used during task execution.
5. **Verify clean state**: Run `git status` after cleanup to confirm no untracked temporary files remain (`.zcode/` session directory is expected and should stay).

**What to keep:**

- Committed source code, tests, fixtures, and documentation
- `.zcode/` session directory (managed by ZCode, already in `.gitignore`)
- Permanent example files explicitly committed to the repository
- Configuration files (`.gitignore`, `.pre-commit-config.yaml`, etc.)

**Evidence archival:**

- Real compute authorization tickets, execution records, collected artifacts, parser outputs, and qualification evidence must be written to the external evidence root specified by `CHEM_COMPUTE_EVIDENCE_ROOT` (e.g., `B:\Chem_Compute\evidence\`).
- Never commit real execution artifacts, logs, or authorization tickets to the source repository.
- Test fixtures and fake runner outputs used for unit/integration tests are allowed in `fixtures/` and `tests/` directories.

**Self-assessment after every task:**

After completing each task, write a brief habit improvement summary covering:

1. What temporary files were created during this task and whether they were properly cleaned.
2. Whether any outputs were mistakenly left in the workspace root that should have been archived elsewhere or deleted.
3. Any workflow improvements identified for future tasks (e.g., using a dedicated staging directory, better naming conventions, or more timely cleanup).
4. Confirmation that `git status` shows a clean working directory (only `.zcode/` untracked).

This self-assessment may be included in the final task summary or recorded in a memory if the improvement applies to future work.
