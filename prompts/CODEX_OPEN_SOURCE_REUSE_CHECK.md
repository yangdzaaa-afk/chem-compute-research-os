# Codex Prompt: Open-Source Reuse Check

Use this prompt before implementing any non-trivial feature.

Read:

1. `AGENTS.md`
2. `docs/ARCHITECTURE_MAP.md`
3. `docs/execution/TASK_REGISTRY.md`
4. `docs/03_CODEX_EXECUTION_PROTOCOL.md`
5. `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
6. `docs/execution/OSS_REUSE_LEDGER.md`
7. `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`
8. relevant package `AGENTS.md`

Task:

1. Define the feature precisely.
2. Search the web for mature open-source implementations, official libraries, and maintained scientific packages.
3. Check licenses and maintenance status.
4. Compare options against Chem Compute package boundaries.
5. If user-owned legacy code exists for the same feature, compare it against official/open-source/current-repo/new implementation options.
6. Prefer dependency, optional dependency, or adapter reuse over from-scratch implementation when it is the best production path.
7. Reject options that impose incompatible architecture, unknown license, poor provenance, weak maintenance, unsafe secret handling, or worse scientific traceability than another option.
8. Update `OSS_REUSE_LEDGER.md`.
9. If adding a dependency, update `EXTERNAL_DEPENDENCY_REGISTRY.md` and the appropriate `pyproject.toml`.
10. If copying code, update notices and add an ADR or explicit task authorization.

PR report must include:

```text
Open-source reuse check performed:
Search terms:
Projects considered:
Legacy alternatives considered:
Selected option:
Selected option reason:
Reuse mode:
License evidence:
Dependency registry updated:
OSS reuse ledger updated:
Reason for from-scratch implementation, if any:
```
