# 14 Real Compute Authorization

## Principle

Real compute is allowed in this repository, including VASP, Gaussian, MD, ML training, SSH, SLURM, object-store writes, database migrations, and queue workers. Product runs and persistent shared-infrastructure mutations are not unmanaged: they must be authorized, budgeted, and logged. Bounded developer validation follows `ADR-0018` and uses a concise external validation receipt instead of a product authorization ticket.

The developer agent has standing project-owner authorization to run bounded
checks against user-owned local and remote infrastructure. Use an isolated
validation namespace or user-named project, the smallest useful resource and
walltime scope, and do not alter unrelated projects, users' jobs, or shared
production data. This lane proves implementation and backend behavior; it does
not create product claims or promotion evidence.

## ComputeAuthorization

Daily MCP operation uses one reusable project authorization scope. The router
derives legacy engine tickets and records automatically; users and agents do
not create a research-decision package, task admission, state snapshot or
per-command approval packet for ordinary `assist`/`reproducible` work. Read-only
observation and supported bounded operations use their published no-ticket
paths. Explicit `controlled` execution keeps the complete research chain.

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

Queued task admission and execution can use different current tickets.
`QueueTaskAuthorizationBinding` explicitly links complete unchanged queue specs
to a current operation ticket supplied by the trusted application resolver.
It never broadens the original enqueue ticket or derives authority from saved
history. Queue and dispatcher independently enforce their configured operation
scope. Published-state materialization uses the existing ticket-to-compute
projection and verifies the actual remote binding, commands, plugins, expiry
and budgets; the original adapter retains the complete source/authority link.
Persisted links are historical evidence only. Project-scope validation/issuance
remains the existing application authorization responsibility; this binding is
not an authority issuer or an enabled execution tool.

## Required gates before product execution

- schema gate
- authorization gate
- resource budget gate
- secret redaction gate
- artifact destination gate
- runner readiness gate

For developer validation, replace the product authorization gate with a
developer validation receipt containing the target, command, code/version,
material input summary, observed output, resource scope, and conclusion. Keep
the other technical checks proportional to the validation being run.

## Pre-side-effect harness preflight

Validate real-run helpers before creating the authorization-scoped final evidence namespace or contacting the target. Use a disposable staging location that is not later presented as run evidence. This preflight must not start a broker, submit or cancel a job, connect to a remote service, consume a queue, or write a database, object store, vector store, or shared runtime.

The preflight must verify:

- current repository source entrypoints and dependency versions;
- schema, semantic, idempotency, authorization-request, and resource admission for every planned payload;
- Python and PowerShell syntax plus broker/scheduler/config validation;
- exact authorization ID, runner/broker/storage profile, target namespace, paths, ports, commands, budgets, expiry, and stop conditions;
- required output markers, deterministic hashes when applicable, and absence of stale version/path/profile tokens;
- cleanup commands target only the exact process, job, consumer, or namespace created by the authorized run.

Prefer a parameterized helper and structured configuration. Do not create a final harness by broadly replacing text in a prior run script. Any unavoidable narrow transformation must normalize line endings, validate expected replacement counts, reject stale tokens, and parse the complete transformed output before the final namespace is written.

A failed staging-only preflight is not a compute run and may be repaired in place. After the final authorized namespace is created or the first external side effect occurs, the attempt becomes immutable execution evidence: preserve its logs and receipts, record the failure, and use a fresh authorized namespace for another attempt. The final orchestrator must execute or verify the complete preflight exactly once immediately before its first side effect and record its result or hash.

## Required records after product execution

- command or job submission descriptor
- scheduler job ID if any
- timestamps
- return code/status
- stdout/stderr artifact IDs
- output artifact IDs
- resource usage if available
- error classification if failed
- recovery proposal if applicable

Developer validation records only the concise receipt above, stored outside the
source repository. If the authorization or evidence path is the feature under
test, use the full product records as the test subject.

## Dangerous operations

These require explicit authorization text:

- deleting artifacts
- dropping database tables
- changing production schemas
- submitting large queue arrays
- running paid cloud compute
- overwriting model registries
- publishing claims externally
