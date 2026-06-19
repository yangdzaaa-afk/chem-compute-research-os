# Codex Prompt: Reuse Legacy Tools Correctly

Old code is not merely background reading. The legacy repositories contain many tools that should be reused when valuable. However, the old workflow architecture, package graph, import paths, CLIs, and duplicated infrastructure must not be carried forward.

Legacy code is a candidate source, not an automatic preference. If a maintained open-source package, official API/SDK, existing Chem Compute abstraction, or narrow new implementation is better for production correctness, maintenance, security, scientific traceability, and architecture fit, choose that path and record why.

Before editing, read:

1. `AGENTS.md`
2. `docs/ARCHITECTURE_MAP.md`
3. `docs/execution/TASK_REGISTRY.md`
4. `docs/03_CODEX_EXECUTION_PROTOCOL.md`
5. `docs/22_LEGACY_TOOL_REUSE_POLICY.md`
6. `docs/execution/LEGACY_REUSE_LEDGER.md`
7. `docs/execution/COMPONENT_REGISTRY.md`
8. `docs/execution/INTERFACE_REGISTRY.md`
9. `docs/23_OPEN_SOURCE_REUSE_POLICY.md`
10. `docs/execution/OSS_REUSE_LEDGER.md`
11. `docs/adr/ADR-0009-legacy-tool-reuse-without-legacy-architecture.md`

Allowed actions:

- inspect legacy repositories
- inventory reusable tools
- extract isolated utilities
- adapt parsers, builders, validators, recovery rules, and fixtures
- reimplement valuable behavior against new contracts
- migrate golden tests and known failure cases
- reject legacy code when a better current implementation path exists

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

Before choosing, compare:

- existing Chem Compute abstraction
- official API/SDK or standard
- maintained open-source package
- user-owned legacy implementation/configuration
- narrow new implementation

Every PR using legacy material must update:

- `docs/execution/LEGACY_REUSE_LEDGER.md`
- `docs/execution/OSS_REUSE_LEDGER.md` when external or official alternatives were compared
- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`
- `docs/execution/DUPLICATION_LEDGER.md` when rejecting old duplicate infrastructure

Report:

```text
Legacy paths inspected:
Legacy tools reused:
Alternatives compared:
Selected option and reason:
Reuse classification:
New target package:
Old coupling removed:
Tests or fixtures migrated:
Rejected duplicate infrastructure:
Ledger updates:
```
