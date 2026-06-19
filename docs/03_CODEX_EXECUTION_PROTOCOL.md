# 03 Codex Execution Protocol

## Purpose

Codex must be able to work across a very large project without losing architectural context. This protocol defines how every agent task is executed and recorded.

## Start-of-task checklist

For every substantial task, Codex must:

1. Read `AGENTS.md`.
2. Read the relevant package-level `AGENTS.md`.
3. Read the target architecture and invariants.
4. Search `docs/execution/COMPONENT_REGISTRY.md` and `INTERFACE_REGISTRY.md` before adding abstractions.
5. If old code is relevant, read `docs/22_LEGACY_TOOL_REUSE_POLICY.md` and `docs/execution/LEGACY_REUSE_LEDGER.md`.
6. Before implementing non-trivial functionality, read `docs/23_OPEN_SOURCE_REUSE_POLICY.md` and perform an open-source reuse check.
7. If legacy code and open-source/official/current options all exist, compare them and choose the best production implementation path.
8. Check ADRs for prior decisions.
9. Determine whether real compute is involved.
10. Identify ledgers that must be updated.

## Implementation discipline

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

## Required ledger updates

Every PR must update at least:

- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`

Depending on the task, also update:

- `COMPONENT_REGISTRY.md`
- `INTERFACE_REGISTRY.md`
- `EXTERNAL_DEPENDENCY_REGISTRY.md`
- `COMPUTE_RUN_REGISTRY.md`
- `DATASET_REGISTRY.md`
- `DUPLICATION_LEDGER.md`
- `RISK_REGISTER.md`
- `LEGACY_REUSE_LEDGER.md`
- `OSS_REUSE_LEDGER.md`
- an ADR

## PR report requirements

Every PR description must include:

```text
Task ID:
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

## Subagent protocol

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

## Failure handling

If validation fails, Codex must record:

- command
- failure summary
- suspected cause
- whether failure is introduced by this task
- next corrective action

Do not hide failing tests. Do not mark a task complete if the failure is unexplained.
