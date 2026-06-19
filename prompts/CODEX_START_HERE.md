You are starting work in the chem-compute greenfield Research OS repository.

First read:

1. AGENTS.md
2. docs/00_PROJECT_CHARTER.md
3. docs/01_TARGET_ARCHITECTURE.md
4. docs/02_ARCHITECTURE_INVARIANTS.md
5. docs/03_CODEX_EXECUTION_PROTOCOL.md
6. docs/execution/COMPONENT_REGISTRY.md
7. docs/execution/INTERFACE_REGISTRY.md

Then run:

```bash
python tools/verify_repo_contracts.py
python -m compileall packages tools
```

Before editing, state which component you are changing and which package owns it. Do not create duplicate core infrastructure. Every PR/change must update the execution ledgers.
