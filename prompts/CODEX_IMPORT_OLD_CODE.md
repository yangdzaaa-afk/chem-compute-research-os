# Codex Prompt: Reuse Legacy Tools Correctly

Old code is not merely background reading. The legacy repositories contain many tools that should be reused when valuable. However, the old workflow architecture, package graph, import paths, CLIs, and duplicated infrastructure must not be carried forward.

Before editing, read:

1. `AGENTS.md`
2. `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
3. `docs/execution/LEGACY_REUSE_LEDGER.md`
4. `docs/execution/COMPONENT_REGISTRY.md`
5. `docs/execution/INTERFACE_REGISTRY.md`
6. `docs/adr/ADR-0009-legacy-tool-reuse-without-legacy-architecture.md`

Allowed actions:

- inspect legacy repositories
- inventory reusable tools
- extract isolated utilities
- adapt parsers, builders, validators, recovery rules, and fixtures
- reimplement valuable behavior against new contracts
- migrate golden tests and known failure cases

Forbidden actions:

- import legacy packages from production code
- recreate legacy package trees
- preserve old CLI names
- preserve old import paths
- copy old workflow service architecture
- copy duplicated CAS, artifact, provenance, runner, validator, approval, or knowledge frameworks

For every candidate, classify it:

- A: direct adoption of isolated utility
- B: extract and adapt
- C: reimplement from behavior
- D: test oracle or fixture only
- E: reject as legacy architecture or duplicated infrastructure

Every PR using legacy material must update:

- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`
- `docs/execution/DUPLICATION_LEDGER.md` when rejecting old duplicate infrastructure

Report:

```text
Legacy paths inspected:
Legacy tools reused:
Reuse classification:
New target package:
Old coupling removed:
Tests or fixtures migrated:
Rejected duplicate infrastructure:
Ledger updates:
```
