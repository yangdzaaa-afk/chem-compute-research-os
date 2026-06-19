# 14 Real Compute Authorization

## Principle

Real compute is allowed in this repository, including VASP, Gaussian, MD, ML training, SSH, SLURM, object-store writes, database migrations, and queue workers. It is not unmanaged. Every real execution must be authorized, budgeted, and logged.

## ComputeAuthorization

A compute authorization must declare:

- authorization ID
- operator
- purpose
- allowed task families
- allowed plugins
- allowed runner profiles
- allowed commands or command templates
- maximum walltime
- maximum CPU/GPU/node count
- maximum storage writes
- budget notes
- allowed environment
- expiration
- stop conditions
- audit destination

## Required gates before execution

- schema gate
- authorization gate
- resource budget gate
- secret redaction gate
- artifact destination gate
- runner readiness gate

## Required records after execution

- command or job submission descriptor
- scheduler job ID if any
- timestamps
- return code/status
- stdout/stderr artifact IDs
- output artifact IDs
- resource usage if available
- error classification if failed
- recovery proposal if applicable

## Dangerous operations

These require explicit authorization text:

- deleting artifacts
- dropping database tables
- changing production schemas
- submitting large queue arrays
- running paid cloud compute
- overwriting model registries
- publishing claims externally
