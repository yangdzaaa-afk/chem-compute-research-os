# 16 Observability and Operations

## Runtime observability

Every long-running operation should emit:

- structured logs
- provenance events
- status events
- metrics where available
- artifact receipts for logs and outputs

## Health checks

`chem-compute ops health` must check:

- PostgreSQL connection
- MinIO/S3 bucket access
- Qdrant availability
- NATS JetStream availability
- Redis availability
- plugin discovery
- runner profiles
- configured secrets presence without printing secrets

## Run status

Run status must be queryable by:

- campaign ID
- task ID
- run ID
- runner profile
- plugin
- hypothesis
- artifact

## SSH/Slurm transport profiles

Production runner transport uses the frozen
`chem_compute_ops.ssh_slurm_transport_profile.v1` profile. A profile binds the
runner profile ID, OpenSSH target, bounded remote root, actual `ssh` executable,
allowed lifecycle commands, connect/command timeout ceilings, plugin ID, and
source profile ref. `SshSlurmRunner` reconstructs the profile, requires any
injected executor to expose the same complete profile, and otherwise creates the
profile-bound `OpenSshRemoteCommandExecutor` itself.

The OpenSSH executor uses an argument list with `shell=False`, POSIX-quotes the
remote workdir and command arguments, rejects target/path/command/timeout drift,
and enables non-interactive, no-TTY, no-forwarding, no-local-command, and strict
host-key options. Submit admission additionally requires `sbatch`; observation,
logs, checksum collection, and cancellation use the fixed `squeue`, `sacct`,
`tail`, `sha256sum`, and `scancel` lifecycle commands.

The current-source `remote_cluster_profile` MCP tool exposes the same profile as
read-only deployment metadata. Generic MCP remote shell, scheduler, transfer,
and staging tools remain developer/operator surfaces; they are not product
`RunnerPort` implementations or execution evidence. Engine packages must use the
shared runner port and cannot import or invoke SSH/Slurm directly.

Profile construction and no-network tests remain regression evidence only.
`PROM-T0023` additionally proved the current-source product runner through one
authorized completion and one owned cancellation on idle Slurm resources, with
logs, artifact hashes, receipts, accounting, and a preserved manifest.
`PROM-T0024-001` therefore permits bounded internal use of the exact registered
profile for separately authorized submit, poll, log, checksum collection, and
owned cancellation. It does not promote persistent run state, restart takeover,
input or artifact byte transfer, recovery dispatch, other clusters, engine
science, claim release, or production readiness.

## Incident recording

Operational incidents must be recorded in `docs/execution/RISK_REGISTER.md` or a future incident ledger with:

- impact
- root cause
- mitigation
- affected artifacts/runs
- follow-up task IDs
