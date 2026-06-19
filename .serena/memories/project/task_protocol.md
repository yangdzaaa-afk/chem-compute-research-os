# Task Protocol

For every non-trivial task:
1. Identify authoritative docs and ADRs.
2. Search component/interface registries before adding abstractions.
3. Search mature open-source implementations before implementing non-trivial functionality.
4. Record OSS reuse decisions in `docs/execution/OSS_REUSE_LEDGER.md` and dependency changes in `EXTERNAL_DEPENDENCY_REGISTRY.md`.
5. If legacy code is inspected or adapted, read `docs/22_LEGACY_TOOL_REUSE_POLICY.md` and update `LEGACY_REUSE_LEDGER.md`.
6. Update code and docs together.
7. Run narrow then broader validation.
8. Update `TASK_LOG.md`, `PR_LEDGER.md`, and `TEST_EVIDENCE.md` before completing a change.

Real compute, SSH, SLURM, object-store writes, database migrations, queue consumers, VASP, Gaussian, MD, or ML training require compute authorization records before execution and run ledger updates after execution.
