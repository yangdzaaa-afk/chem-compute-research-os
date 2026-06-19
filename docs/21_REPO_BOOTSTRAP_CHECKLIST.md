# 21 Repository Bootstrap Checklist

This checklist is not a phased migration plan. It is the minimum state a Codex task should establish or verify when starting new implementation work.

## Repository

- [ ] Root `AGENTS.md` exists.
- [ ] Package-level `AGENTS.md` exists for every package.
- [ ] `pyproject.toml` defines uv workspace members.
- [ ] `tools/verify_repo_contracts.py` passes.
- [ ] CI uses the same validation commands as local development.

## Architecture

- [ ] Core contracts exist.
- [ ] Plugin protocol exists.
- [ ] Artifact/provenance model exists.
- [ ] Compute authorization model exists.
- [ ] Gate model exists.
- [ ] CLI command surface exists.

## Execution memory

- [ ] Task log exists.
- [ ] PR ledger exists.
- [ ] Test evidence ledger exists.
- [ ] Component registry exists.
- [ ] Interface registry exists.
- [ ] Dependency registry exists.

## Deployment

- [ ] PostgreSQL profile exists.
- [ ] MinIO/S3 profile exists.
- [ ] Qdrant profile exists.
- [ ] NATS JetStream profile exists.
- [ ] Redis profile exists.
- [ ] Secrets are represented only by environment variables or placeholders.
