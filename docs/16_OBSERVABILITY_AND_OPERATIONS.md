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

Profile construction and no-network tests are local integration evidence only.
They do not prove that SSH credentials, host keys, scheduler access, a remote
workdir, or artifact collection works. `PROM-T0022` owns complete integration
references, `PROM-T0023` owns authorized idle-node lifecycle evidence, and
`PROM-T0024` owns the promotion decision.

## Incident recording

Operational incidents must be recorded in `docs/execution/RISK_REGISTER.md` or a future incident ledger with:

- impact
- root cause
- mitigation
- affected artifacts/runs
- follow-up task IDs
