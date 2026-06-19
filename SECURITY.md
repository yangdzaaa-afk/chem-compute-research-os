# Security Policy

This project is internal and proprietary. Do not commit secrets, hostnames, HPC accounts, tokens, passwords, private keys, object-store credentials, or personal access tokens.

## Reporting

Report security issues privately to the repository owner. Do not open public issues containing credentials, exploit details, or infrastructure identifiers.

## Required Practices

- Keep `.env` and local credential files untracked.
- Use `.env.example` for non-secret key names only.
- Route all real compute through compute authorization records.
- Treat dependency changes as supply-chain changes and review license, maintenance, and security impact.
- Do not bypass the artifact, provenance, or compute authorization contracts in `chem_compute_core`.

## Local Checks

Before pushing security-sensitive changes, run:

```powershell
uv run python tools/verify_repo_contracts.py
uv run pytest
uv run ruff check .
uv run mypy
```
