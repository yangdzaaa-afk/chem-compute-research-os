# Contributing

This repository is a greenfield computational chemistry Research OS. Contributions must preserve the package boundaries and execution protocol in `AGENTS.md`.

## Before Editing

1. Read `AGENTS.md`.
2. Read the relevant architecture docs and package-level `AGENTS.md`.
3. Check `docs/execution/COMPONENT_REGISTRY.md` and `docs/execution/INTERFACE_REGISTRY.md` before adding abstractions.
4. For non-trivial functionality, perform the open-source reuse check required by `docs/23_OPEN_SOURCE_REUSE_POLICY.md`.
5. Do not run real compute without an authorization record.

## Local Setup

```powershell
uv sync --all-packages --all-extras --dev
uv run pre-commit install
```

## Validation

Run the narrowest meaningful check first. Before opening a PR, run:

```powershell
uv run python tools/verify_repo_contracts.py
uv run pytest
uv run ruff check .
uv run mypy
```

## PR Requirements

Every completed change must update:

- `docs/execution/TASK_LOG.md`
- `docs/execution/PR_LEDGER.md`
- `docs/execution/TEST_EVIDENCE.md`

Update additional registries, ADRs, and reuse ledgers when the change affects architecture, dependencies, real compute, legacy reuse, or scientific defaults.
