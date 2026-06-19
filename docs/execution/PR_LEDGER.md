# PR Ledger

| PR/Change ID | Task ID | Summary | Files changed | Real compute impact | Scientific default impact | Validation | Ledger updates |
|---|---|---|---|---|---|---|---|
| INIT-0000 | TASK-0000 | Initial generated workspace | repository scaffold | none | none | verify + compileall + pytest | initial ledgers created |
| INIT-0002 | TASK-0002 | Added search-first OSS reuse governance | AGENTS.md; docs/03; docs/19; docs/23; ADR-0010; OSS_REUSE_LEDGER; OSS_REUSE_RECORD; prompt; verification script | none | none | verify + compileall + pytest | task/test/pr/OSS ledgers updated |
| INIT-0003 | TASK-0003 | Bootstrapped GitHub repository and development tooling | Git metadata/remote; uv.lock; pre-commit; GitHub security workflows; contributor/security docs; bootstrap docs; Serena/CRG setup | none | none | lock check + pre-commit + verify + compileall + pytest + ruff + mypy + compose config | task/test/pr ledgers updated |
| INIT-0006 | TASK-0004 | Registered local legacy tool reference source | docs/22; LEGACY_REUSE_LEDGER; task/test/pr ledgers | none | none | verify + pre-commit | task/test/pr/legacy ledgers updated |
| INIT-0007 | TASK-0005 | Added core foundation contracts and architecture guardrails | core contracts/tests; repo verifier/tests; ADR-0011; component/interface/OSS/task/test/pr ledgers | none | explicit method profile contracts added; no engine defaults chosen | foundation tests + verifier tests + core tests + full pytest + verify + ruff + mypy + lock check + pre-commit | task/test/pr/OSS/component/interface/ADR/task-registry/duplication ledgers updated |
