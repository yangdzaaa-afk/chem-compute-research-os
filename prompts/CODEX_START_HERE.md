You are starting work in the chem-compute greenfield Research OS repository.

First read:

1. AGENTS.md
2. docs/ARCHITECTURE_MAP.md
3. docs/execution/TASK_REGISTRY.md
4. docs/03_CODEX_EXECUTION_PROTOCOL.md
5. the task's required reading pack from TASK_REGISTRY.md
6. relevant package AGENTS.md
7. relevant ADRs and registries named by the task route

Then run:

```bash
python tools/verify_repo_contracts.py
python -m compileall packages tools
```

Before editing, state which task row you are executing, which component you are changing, and which package owns it. Do not create duplicate core infrastructure. Every PR/change must update the execution ledgers.
