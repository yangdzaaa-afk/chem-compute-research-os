# Codex Prompt: Open-Source Reuse Check

Use this prompt before implementing any non-trivial feature.

Read:

1. `AGENTS.md`
2. `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
3. `docs/execution/OSS_REUSE_LEDGER.md`
4. `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`
5. relevant package `AGENTS.md`

Task:

1. Define the feature precisely.
2. Search the web for mature open-source implementations, official libraries, and maintained scientific packages.
3. Check licenses and maintenance status.
4. Compare options against Chem Compute package boundaries.
5. Prefer dependency, optional dependency, or adapter reuse over from-scratch implementation.
6. Reject options that impose incompatible architecture, unknown license, or poor provenance.
7. Update `OSS_REUSE_LEDGER.md`.
8. If adding a dependency, update `EXTERNAL_DEPENDENCY_REGISTRY.md` and the appropriate `pyproject.toml`.
9. If copying code, update notices and add an ADR or explicit task authorization.

PR report must include:

```text
Open-source reuse check performed:
Search terms:
Projects considered:
Selected option:
Reuse mode:
License evidence:
Dependency registry updated:
OSS reuse ledger updated:
Reason for from-scratch implementation, if any:
```
