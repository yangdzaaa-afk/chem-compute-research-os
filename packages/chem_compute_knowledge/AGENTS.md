# AGENTS.md for chem_compute_knowledge

## Package responsibility

Knowledge, memory, claims, hypotheses.

## Rules

- Follow root `AGENTS.md` first.
- Do not create duplicate common infrastructure.
- Do not import from sibling engine packages unless this package is `chem_compute_campaign` and the import is through approved plugin interfaces.
- Do not import from `tools`, `examples`, `docs`, or legacy packages.
- Update execution ledgers when changing this package.

## Validation

Run package-level tests plus root verification:

```bash
uv run pytest packages/chem_compute_knowledge
uv run python tools/verify_repo_contracts.py
```
