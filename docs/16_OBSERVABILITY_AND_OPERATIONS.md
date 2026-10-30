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

### Optional local run recovery / TASK-0424

`SshSlurmRunner` accepts the optional pair `state_store: DurableStateStorePort`
and `state_namespace: str`. The caller selects a trusted store in its explicit
project/evidence scope; the runner creates no database or default directory.
Omitting the pair retains process-local behavior. The private stored payload is
versioned as `chem_compute_ops.ssh_slurm_run_state.v1` in scope
`ops.ssh_slurm_runs.<state_namespace>`, keyed by the deterministic run ID.

Before transport, a create-only CAS records the full original submit request,
exact transport profile and original submission authorization receipt. Only the
creator may submit. A successful reply is validated and saved as the second,
final revision, then read back before success is returned. Exact replay of an
accepted request (ignoring only `requested_at`) returns its historical reply
without another submission. A pending intent, timeout, malformed reply, write
conflict or interruption remains unresolved and cannot trigger an automatic
resubmit. No-store mode gains no backend idempotency guarantee.

Each lifecycle action rereads and validates the record, payload hash, schema,
revision, complete caller handle, original request/result/canonical execution
bindings, numeric scheduler ID, current transport and bounded remote workdir.
Missing or conflicting persistent state cannot be bypassed by a cached handle.
The original submit receipt becomes available through the existing journal
after handle resolution; this journal is not a general per-action archive.
Completed collection history is stored separately as described below.
Recovery begins with the original submitted state: callers must freshly poll
before treating a job as terminal or collecting completion evidence.

TASK-0442 additionally preserves each complete original submission already
observed by this runner instance. Subsequent reads must keep its original
request, transport and authorization receipt unchanged. Only that same pending
intent may acquire its first accepted result; an observed acceptance cannot
change or return to pending, and a missing observed record cannot trigger a
new submission. This compares persisted JSON before model conversion, including
the original request and acceptance times. Reordered object keys are equivalent;
the replay caller's new `requested_at` remains separate from the stored original.
The create/update confirmation and independent readback must also match the
original JSON digest captured before invoking the store, with detached write
arguments. A failed confirmation does not roll back a write or remote action
that already occurred. These process-local observations do not authenticate an
unseen record or protect a restarted process against a fully rewritten store.

Every new action still supplies its current `ComputeAuthorization` and passes
the existing action/profile/target/command/resource gates. Durable mode uses the
current host clock, so a historical request timestamp cannot revive an expired
ticket. The old submit gate is reconstructed only at its original receipt time;
it grants no present action permission. Independently supplied current action
authority may outlive the original submission authority.

### Completed collection history / TASK-0443

With the same optional durable store, a successful terminal collection saves its
complete request, artifact manifest, original collect authorization receipt and
original submission payload digest before returning completion evidence. The
private schema is `chem_compute_ops.ssh_slurm_collection.v1`, in scope
`ops.ssh_slurm_collections.<state_namespace>`. The key hashes the complete
collection request except its current `authorization`: the original handle,
request ID and collection plan remain part of the identity. Create-only revision
1 freezes the first receipt. Confirmation and independent readback must match
the digest captured before writing; a concurrent winner is accepted only for
the same complete artifact bundle. A failed confirmation preserves any write
or remote read that already occurred and prevents premature queue completion.

`SshSlurmRunner.read_artifact_collection(request)` reads this history without
transport, writes or a current authorization decision. The caller owns current
project/store read scope; the supplied ticket grants no new operation authority.
Reading revalidates the original submission, handle, plan, manifest bindings and
historical authorization at its original receipt time. Observed history cannot
disappear or change within that runner instance. Returned models are detached.
`collect_artifacts` still checks current `run.collect` authority before reusing
saved history; running, failed or cancelled observations do not become completed
history. This does not authenticate an unseen record or a fully rewritten store.

The original fixed-state reconciliation tool returns
`collection_receipt_available`, `collection_result` and
`collection_result_sha256`. Terminal replay restores the first saved result
without remote commands. Old completed tasks without this history return
`false`/`null`/`null`; no hashes are fabricated or remotely recollected. The
manifest attests neither downloaded local bytes nor scientific qualification.
Original artifact roles are preserved. TASK-0444 bridges the fixed-state `input`
role to the collected-energy consumer only with its complete prepared-input
binding and existing hash/size/run/local-byte checks. Unbound POSCAR still
requires `rendered_input`; outputs require `raw_output`. History is not
relabelled. See the engine contract for this conditional compatibility boundary.

### Exact artifact bytes from completed history / TASK-0445

`SshSlurmRunner.read_artifact_bytes(request, filename=..., max_bytes=...)`
selects one declared filename from the original saved terminal collection.
The complete original handle/request/plan and saved submission/collection
bindings are revalidated. Missing old history is an error, never a reason to
invent a manifest, poll or recollect. The caller supplies a strict nonnegative
integer byte ceiling; the selected size must fit it and the current ticket's
storage budget. An empty original file may use a zero byte ceiling.

The method requires current `run.collect` permission for the distinct command
returned by `remote_artifact_bytes.artifact_bytes_command`. The existing
manifest-only project lifecycle resolver does not grant that command. The same
bound executor/profile/target/workdir and authorization journal are reused;
no new runner or permission issuer is introduced. Original history is checked
again after authorization and after reading. Refused and failed transport
operations raise `SshSlurmArtifactReadError` with the current action receipt ref;
invalid requests, history or byte responses raise `ValueError`.

The fixed Python program receives filename, original size and SHA-256 as
separate arguments. It reads a regular file through a no-follow, nonblocking
descriptor, checks path/descriptor identity before and after the bounded read,
and refuses size/hash changes. Its `chem.compute.remote-artifact-bytes.v1`
JSON envelope contains exactly schema version, filename, hash, strict integer
size and canonical base64. The caller bounds response length, rejects duplicate
keys/non-finite values/identity drift and rechecks decoded bytes against the
original hash and size. Filenames never become executable source.

The returned `SshSlurmArtifactBytes` contains detached original artifact
metadata, immutable bytes, the original complete collection-result digest and
current authorization receipt ref. It does not change original roles, state,
queue or history. This returns bytes in memory only; it does not write a local
collection directory, persist an artifact, or enable an MCP transfer tool.
Persistent payloads must use the existing authorized `ArtifactStore`, and later
local materialization needs its own destination/no-overwrite recovery contract.
The text transport and base64 require extra memory: logical payload bounds are
not hard process-RAM or hostile-remote isolation. Source/fake-transport and local
fixture-program tests do not qualify live OpenSSH, science or production.

Local SQLite/fake-transport acceptance is candidate engineering evidence only.
The selected store is trusted: hashes detect inconsistency, not issuer identity
or a fully rewritten/rolled-back database. A remote acceptance lost before the
final local write remains a manual reconciliation case. Upper campaign adapter
context and saved acceptance recovery into an unresolved queue claim have their
own candidate engineering coverage in TASK-0425/TASK-0427/TASK-0428 and subsequent
integrity repairs; they do not recover an unknown remote acceptance.
Deployment/independent identities, shared operational durability, historical
receipt archival, scientific qualification and production promotion remain
separate boundaries. No real SSH,
scheduler action, compute, installed runtime or user data was exercised here.

## Incident recording

Operational incidents must be recorded in `docs/execution/RISK_REGISTER.md` or a future incident ledger with:

- impact
- root cause
- mitigation
- affected artifacts/runs
- follow-up task IDs
