# AGENTS.md for chem_compute_core

## Package responsibility

Core contracts, models, and registries.

## Rules

- Follow root `AGENTS.md` first.
- Do not create duplicate common infrastructure.
- Do not import from sibling engine packages unless this package is `chem_compute_campaign` and the import is through approved plugin interfaces.
- Do not import from `tools`, `examples`, `docs`, or legacy packages.
- Update execution ledgers when changing this package.

## Validation

Run package-level tests plus root verification:

```bash
uv run pytest packages/chem_compute_core
uv run python tools/verify_repo_contracts.py
```

For a dependency-adoption-only task that changes package metadata, the lockfile,
dependency smoke tests, and ledgers without changing production source, a public
contract, or scientific behavior, use the focused dependency test, `uv lock
--check`, touched-file Ruff, and root contract verification. Do not run the full
core package suite for that narrow case; the full suite remains required when an
adapter or other production source changes.
