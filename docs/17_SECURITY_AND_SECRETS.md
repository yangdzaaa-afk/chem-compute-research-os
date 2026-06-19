# 17 Security and Secrets

## Secret policy

Never commit:

- passwords
- API keys
- private SSH keys
- tokens
- HPC account credentials
- object-store access keys
- database URLs with real passwords

## Secret access

Production code reads secrets from environment variables or approved secret managers. The project may later add Vault, cloud secret manager, or HPC-specific secret adapters through `chem_compute_ops`.

## Redaction

Logs and artifacts must be scanned or redacted for:

- tokens
- passwords
- private keys
- internal hostnames when configured
- personally identifying operator metadata when configured

## Real compute safety

Before executing real compute, Codex must show the command/submission descriptor in the compute authorization record and after execution record the actual command.

## External code

When borrowing architecture or code from open-source projects:

- record the source
- check the license
- avoid copying code unless license-compatible and approved
- prefer interface inspiration over code copying
