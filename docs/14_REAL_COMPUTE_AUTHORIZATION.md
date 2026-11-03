# 14 Real Compute Authorization

## Original-submission cleanup execution authority / TASK-0212

Explicit `cleanup_staging` reuses current local/materialize/vasp project scope
covering `artifact.materialization.staging_cleanup`, profile
`ops.artifact_materialization.staging_cleanup.v1`, the original filename and no
remote paths. Historical publication, archive or record tickets cannot substitute.
The issuer automatically derives the operation ticket from valid existing scope.
The exact command remains `materialization_staging_cleanup_command(plan)` so the
existing ops admission independently verifies identical action/profile/plan data.
The intent additionally retains the original main snapshot, complete plan and
ticket, operator and purpose in the fixed original database.

Durable intent and receipt writes are the required internal execution trail of
this cleanup operation. Its current scope must cover actual logical record bytes
as well as the file-byte budget; no independent public record-write operation or
main-record confirmation is implicitly granted. Source/archive, explicit current
environment evidence root, current ticket/parent, directory and both latest
records are checked at mutation boundaries. A cleanup operation removes only the
original staging alias through the existing primitive; main completion remains a
separate `artifact.materialization.record` action.

An unresolved intent is never retried, including after a known failure before
unlink. Unknown commits or unlink outcomes return actual latest facts when
readable; unreadable latest state must not be replaced by cached records.
Completed exact cleanup-pin replay and `inspect_cleanup` require caller's current
main pin and budgets, but issue no current ticket or deletion. Normal main
confirmation is permitted if its immutable baseline and historical cleanup
receipt still agree. Source validity, trusted directory ownership and engineering
qualification limits remain unchanged; no remote or scientific permission follows.

## Original-submission publication confirmation authority / TASK-0212

Explicit `vasp_submission_materialization operation=reconcile` only confirms an
already published original file from its retained preparation and exact latest
record. A state update needs independent current `artifact.materialization.record`
authority under local/materialize/vasp scope, profile
`ops.artifact_materialization.v1`, the original filename and no remote paths.
Neither historical `artifact.materialize` admission nor archive/collection
permission grants this confirmation write. Existing project authorization is
reused; the internal issuer derives the ticket automatically.

The exact canonical JSON command is data, not an executable command. It binds
the original fixed database, key/revision/full-record pin, source/collection,
preparation/directory/file identity, first reconciliation and receipt digests,
candidate payload digest/byte count, caller file/record budgets and operator/purpose.
Current ticket identity, parent/revocation, command, profile, filename, storage
budget, original source/archive and first file observation are rechecked around
the one compare-and-set. The explicit environment evidence root must resolve
through current project scope to the original evidence root before issuance and
at subsequent guards. No caller database or directory override is accepted.

Only the receipt and active/pending flags change; the original owner, request,
preparation and historical publication authorization stay intact. Unknown replies
return actual latest state without undoing, republishing, cleanup or taking over
an unprepared claim. Completed exact-latest replay is read-only without current
write permission; caller byte budgets and original signed-source validity still
apply. Logical record budget covers candidate payload JSON bytes, excluding
envelope/database/history and authorization-log overhead. No remote operation,
engine computation, scientific qualification or production permission is granted.

## Ordinary original-submission local materialization authority / TASK-0212

`vasp_submission_materialization` operates in daily `assist`/`reproducible` mode
without research admission. A new file needs independent current project scope
for target `local`, operation `materialize`, engine `vasp`, profile
`ops.artifact_materialization.v1` and the exact original filename. Archive or
collection authority does not grant this publication. The existing issuer derives
an `artifact.materialize` ticket whose exact JSON command binds the physical
destination directory, filename and complete original artifact receipt. The
command is data and is never executed. Current parent/revocation, command, profile,
file scope, finite storage budget and original source/archive are rechecked before
and after publication. The explicitly configured environment evidence root is
resolved through the existing project context and must match the original scope.

The same bounded authority covers the original fixed database's exclusive claim,
pre-publication preparation and verified final receipt. It cannot redirect state,
adopt existing files, take over abandoned claims, clear an uncertain publication
or delete staging/final files. Known-error cleanup only releases that invocation's
own confirmed unprepared claim. A latest active/prepared state remains locked for
explicit future reconciliation; a completion actually committed before a lost
reply may only be recovered through verified read-only history. Completed replay
and inspection
need no current materialization write lease, issue no ticket and open no writable
database; historical write admission is evaluated at its original receipt time.
Current signed original runtime/source still must be valid. No computation,
scientific qualification, shared-infrastructure permission or promotion is granted.

## Ordinary original-submission archive authority / TASK-0212

`vasp_submission_archive` is a daily `assist`/`reproducible` operation over an
original signed submission and saved collection, independent of research
admission. New local archival requires current project scope for target `local`,
operation `archive`, engine `vasp`, the exact store profile, original filename
and its `.archive.json` descriptor. Existing collect/read permission does not
grant this write. The existing issuer derives an `object_store.write` ticket
whose exact JSON command binds source, collection, filename and destination;
the command is data and is never executed. The explicit environment evidence
root must equal the accepted original external scope. Current parent, command,
profile, artifact scope, finite storage budget and original source are checked
around actual writes. Internal ticket issuance attempts are reported separately
from byte transport, archive database writes and object writes.

The original fixed submission database retains latest progress and unique owner
claims through the existing compare-and-set port; callers cannot redirect it or
replace it with older checkpoints. Current authority permits this bounded local
execution journal. A known-error cleanup only releases the claim already owned
by that invocation, without object writes or adoption of unconfirmed progress;
unknown checkpoint replies or pending objects never trigger automatic cleanup,
retry or takeover. Confirmed raw-prefix continuation needs current archive
authority, but completed replay and explicit inspection need no current archive
write lease and never issue tickets or open the database writable. Historical
admission is checked at original receipt time. Current signed source/runtime
validity is still required; this capability neither renews original authority
nor grants materialization, submission, cleanup or scientific qualification.

## 原物化暂存别名的显式清理 / TASK-0457

`plan_materialization_staging_cleanup` 是仅读计划入口：它只接受已有的
`ArtifactMaterializationPreparation`，重新核对原归档、历史授权、collection、
固定目录以及准确的暂存名/最终名双链接，冻结原始 inode identity、内容摘要和
有限字节预算。计划不发行票据，也不改变目录。

`cleanup_materialization_staging_alias` 使用独立当前
`artifact.materialization.staging_cleanup` action、profile 和精确 JSON 命令。
现有 `materialize`、`record`、`archive` 或历史票据不能替代该删除权限。执行只在
可信固定目录描述符中对准确的原暂存名调用一次 `unlink`，保留最终文件和无关文件；
不扫描 `.chem-publish-*`、不按内容猜测、不删除最终名、不重发 payload。清理完成后
复用原完整 reconciliation，并返回带当前授权、原 preparation、删除结果和对账的
cleanup receipt。

删除回复可能在目录项已移除后丢失，因此 core 原语会区分尚未调用、调用但回复未知、
调用已返回而后验或目录同步失败三种状态。ops 层保留这些事实，不自动重试、采用或
覆盖；调用者必须显式读取原最终文件/对账。历史 cleanup receipt 只读恢复，不发行新票、
不再次 unlink。固定目录句柄阻止普通改名/替换重定向，但 POSIX `stat`/`unlink` 不是
对恶意目录 owner 的原子 compare-and-delete，也不提供跨源事务、断电回滚或生产资格。
本能力仅为 `candidate` / `engineering_validation_only`。

## Explicit daily reconciliation record write / TASK-0456

`ml_train_persist_vasp_state_materialization_reconciliation` is an explicit daily
record write, separate from the existing read-only reconciler. It reuses current
local/materialize/vasp project authority covering
`ops.artifact_materialization.v1` and the original filename. Historical
preparations or receipts, archive/read leases, expired or revoked leases and
different profile/artifact scope cannot authorize this write. Existing valid
scope is reused without another user authorization question. The original issuer
projects a distinct `artifact.materialization.record` ticket bound to an exact
JSON descriptor; no command is executed. Independent current authority is
rechecked before and after intent and complete-record persistence.

The environment evidence root must match the accepted original external scope.
The fresh independent record directory is pinned through existing core directory
descriptors, with no path fallback; replacing or renaming it blocks confirmation
and cannot redirect a publication to a replacement directory. Intent plus full
reconciliation bytes must fit caller and parent storage limits. The caller may
pin an earlier observation hash; write-time guards retain that complete first
observation and reject identity drift. Current write authority never grants
permission to rewrite original files, clear staging aliases or execute transport,
queue consumers, training or scientific review.

The returned complete-record pin is usable by the existing read-only inspector
and seven-file chain. A post-save guard failure reports BLOCK but preserves any
actual returned pin. An unknown record save retains an unconfirmed attempt and
is never adopted or retried automatically; the original inspector can explicitly
check the candidate path/hash. No failure record is appended outside the planned
two-record budget. These are engineering recovery facts only. Residual staging
cleanup needs a separately scoped write operation; no scientific or production
qualification is added.

## Daily prepared-publication recovery / TASK-0455

The original current local/materialize project scope and exact internally
issued ticket remain necessary for a new materialization. Within that existing
operation record scope, the tool saves its full original preparation before
final publication; saving it grants no additional file/object/remote authority.
The original current-parent/source guard and ops admission run again after the
save. A failed save/guard stops publication. Existing targets still block fresh
writes, even if they match the source. Original completed receipt replay stays
read-only.

`ml_train_reconcile_vasp_state_materialization` is an explicitly selected read
from a trusted `preparation_path`/`preparation_sha256` and original source/archive
pins, all within the accepted evidence scope. It uses historical admission and
exact original staged identity, with caller byte budget; it never renews a lease,
issues a ticket, invokes transport or writes/cleans/retries. It returns a full
versioned reconciliation document and canonical byte digest without persisting
it. Callers own retaining/saving that complete document and pin. The original
inspector and seven-file source recovery accept the complete saved wrapper and
revalidate its original preparation and full observation. Record pins do not
grant collected-file read scope; the current explicit scope rules still apply.

This closes source-tool recovery only for publications with a retained original
preparation and no remaining hard-link aliases. Older unknown writes, process
death leaving a staging alias, independent cleanup authority, real execution,
scientific qualification and production promotion remain separate boundaries.

## Prepared materialization recovery / TASK-0454

The optional ops `on_prepared` callback observes the original materialization
request, archive and collection, directory, exact staged filename/stat identity
and actual write-admission receipt after staging/fsync and before final
publication. Callers own trusted preparation persistence and its write scope.
After the callback returns `None`, current materialization ticket admission,
the application source/parent-authority guard and directory identity are checked
again before the exclusive link. A failed callback/guard cannot authorize a
fallback publish. The ordinary no-callback path and v1 receipt remain unchanged.

The explicit `reconcile_materialized_artifact` and
`read_materialization_reconciliation` operations perform reads only. They require
an explicitly retained original preparation, verify its historical admission at
the actual recorded receipt time, and revalidate original archive/history and
the same staged file identity under its original final name. Expired current
write authority does not prevent this historical read and is never renewed.
There is no ticket issuance, remote transport, object/file/record write, queue
change, cleanup or automatic repeat. A composite reconciliation preserves the
preparation and full newly observed receipt; its reader rejects later drift.

Same bytes alone, a different inode/directory, missing preparation, links,
multiple hard links, over-budget content or inconsistent original evidence must
block. Link/unlink necessarily changes ctime/link count, so initial reconciliation
compares stable staged fields plus content and then records the full current
identity. Trusted pins remain the caller's responsibility; this does not
authenticate issuers or resist wholesale history/owner rewriting. Retained
staging aliases require a separate explicitly authorized write operation, which
is not provided here. Daily source persistence and read-only integration are
specified in TASK-0455 above; no scientific or production qualification is implied.

## Daily original-archive local materialization / TASK-0451

The source tools `ml_train_materialize_vasp_state_artifact` and
`ml_train_inspect_vasp_state_materialization` connect a complete hash-pinned
archive to the existing exclusive local materializer. They restore the original
completed state, published inputs, runtime and full first collection. They are
daily `assist`/`reproducible` operations, with no research admission, transport,
queue update, training or scientific qualification.

A new write requires an independent current
`materialization_project_lease_path` covering target `local`, operation
`materialize`, engine `vasp`, profile `ops.artifact_materialization.v1` and the
original filename. Read and archive leases do not grant this permission. The
existing issuer derives an exact `artifact.materialize` ticket whose JSON command
binds the existing destination directory, filename and full original artifact.
The command is data, never shell code. Current parent identity, exact projection,
expiry/revocation, finite storage budget, original sources and archive checkpoint
are checked before and after publication through the pinned directory guard.

The explicit normalized absolute destination must already exist inside the
accepted project's external evidence scope. It must be separate from the archive
store and a fresh operation directory with an existing parent. Links, overlap,
and every existing target name are rejected, including identical content.
New writes require an environment evidence root resolving to the accepted scope.
The strict integer `max_bytes` is 0..128 MiB; both it and the current storage
budget bound payload bytes, excluding records and filesystem overhead.

Immutable records retain the intent, observed receipt and final receipt, with
actual available admission evidence on failure. A detected post-publication
failure leaves the file in place. An unexpected failure may leave publication
unknown; no automatic adoption, overwrite or retry is permitted. If the final
record fails after an observed receipt was saved, a caller may explicitly pin
that observed receipt for inspection. The caller retains trusted receipt pins.

Inspection and completed `resume_from` replay use reads only. They revalidate
original history, historical write admission, archive objects and unchanged
directory/file identity; replay also checks the requested destination. Current
leases and environment write permission are unnecessary, and no ticket or
attempt is created. The receipt version is
`chem.compute.ml.state-artifact-materialization-receipt.v1`. Single-file atomic
visibility does not provide a multi-file or power-loss transaction, malicious
directory-owner isolation, rollback detection, issuer authentication or a lock
for a later parser. Parsers verify their own inputs. Synthetic seven-file energy
binding establishes engineering continuity only; full label/next-round
composition, unknown-write reconciliation and live/scientific/production
qualification remain separate work.

## Daily original-artifact archive and read-only recovery / TASK-0450

The source tools `ml_train_archive_vasp_state_artifact` and
`ml_train_inspect_vasp_state_archive` compose the original completed-state
sources, byte reader, checkpointed ops archive and local ArtifactStore. They
are daily `assist`/`reproducible` operations, not research admission or scientific
qualification. The original inspection/runtime/collection digests and filename
remain required; a single raw payload is limited to 128 MiB.

A new archive write needs two independent current project scopes. The original
`project_lease_path` grants the precise original-file `run.collect` operation.
The explicit `archive_project_lease_path` must cover target `local`, operation
`archive`, engine `vasp`, the destination store profile, and both the original
filename and its `.archive.json` descriptor (or the literal `*`). The existing
issuer derives an internal `object_store.write` ticket; its exact JSON command
binds the original source digest and complete destination configuration. It is
data, not shell code. Callers cannot inject the destination ticket or command.
Default manifest/remote collect scopes grant no local archive write permission.
Current parent identity, projection, expiry/revocation, profile, artifact scope
and finite storage budget are checked before and after each actual store write.

The store and fresh operation directory must be separate descendants of the
accepted project's external evidence scope, without links or overwrite.
New writes also require an explicit environment evidence root resolving to that
scope. The strict `max_total_archive_bytes` bounds cumulative raw plus descriptor
payload (including an already confirmed raw prefix); its maximum is 256 MiB.
It and `max_storage_gb * 1024**3` are payload limits, excluding manifest/record
overhead, and do not provide hard memory or filesystem-quota isolation.

Immutable records retain each write intent, reply and latest hash-pinned
checkpoint. Confirmed raw bytes can resume the descriptor under new current
archive permission, without remote transport or present byte-read permission.
Unknown pending writes are never adopted or retried automatically. Observed
post-write replies retained after a failed current-source/authority check do not
confirm that prefix. Failures report attempts, available actual read/admission
receipts and pinned records, while withholding unverified exception payloads.
If a resumed attempt fails before publishing a new checkpoint, it retains the
prior pinned checkpoint pointer.

Inspection and completed replay revalidate original source history, historical
admissions, object/manifest bytes and original-to-archive identity, using reads
only; current read/write leases may have expired. Completed replay still checks
the caller's requested source/destination binding. They issue no ticket, create
no attempt directory and perform no transport, repair, queue update, training or
local materialization. Callers retain trusted checkpoints; these tools do not
detect whole-store rollback or authenticate a new issuer, and source/authority/
store operations are not a single transaction. Synthetic source validation is
not live-backend, scientific or production qualification. The separate daily
materialization boundary is documented above under TASK-0451.

## Current project tool for one original artifact / TASK-0449

The source-backed daily tool `ml_train_read_vasp_state_artifact` composes the
existing byte reader and project operation issuer. It requires the original
state inspection request, explicit external runtime and its digest, the first
persisted complete collection digest, completed task ID, original filename,
strict `max_bytes` (0..8 MiB) and current `project_lease_path`. It restores and
revalidates original publication/input/queue/adapter/dispatcher/run/collection
identity. The application's current transport profile chooses executables;
request data cannot supply one. Missing history or changed sources block the
read without fetching a replacement manifest or repairing state stores.

The existing issuer automatically derives or reuses a separate exact single-file
`run.collect` ticket in the current project's external authority root. The
explicit resolver method `for_artifact_bytes` checks the current parent, exact
filename/hash/size command, artifact scope, profile, target, workdir and byte
storage limit. Default observation/manifest projections retain their existing
commands. Manifest and byte tickets cannot substitute for each other. Empty
files may fit a zero payload storage budget; authorization remains required.

The tool returns verified base64, the unchanged original artifact/collection
identity and actual authorization receipt. Sources and current authority are
checked again before returning content. Failed transport output is withheld,
including stdout/stderr embedded in runner exceptions. Timeout/exit failures
retain the actual decision receipt when supplied by the reader; malformed
response errors do not fabricate one. Attempt flags distinguish no operation
from possible local ticket/store work or a failed transport attempt. No failed
read retries automatically. Ticket issuance is a possible local write, so the
tool does not advertise read-only or idempotent behavior.

This is an `assist`/`reproducible` memory-read operation. It does not update the
queue, submit/observe jobs, archive bytes, materialize local files, train, or
qualify science. Archive and local write authority remain independent. Source,
authority and remote reads are not one transaction; the logical response limit
is not hard process-memory isolation. Synthetic source-router/fake-executor
validation is not live backend or production qualification.

## Explicit current permission for collected byte reads / TASK-0445

The optional ops `read_artifact_bytes` method uses the existing `run.collect`
action with a distinct fixed command from `artifact_bytes_command(filename,
expected_sha256=..., byte_size=...)`. The command binds the exact original
filename/hash/size, while the accepted run binds profile/target/workdir. Current
authorization must cover that command, target, plugin/profile, expiry, stop
conditions and resource limits; the selected original size also must fit its
storage cap. Reads use the original staging/lifecycle storage conversion
(`max_storage_gb * 1024**3`),
including the exact byte boundary; no different unit is introduced for reads.
A saved collection receipt grants no present permission. Tickets restricted to
the original manifest command remain insufficient, including
the default manifest projection of the fixed-state project lifecycle resolver.
TASK-0445 added no issuer, action enum, implicit ticket expansion or MCP transfer
entrypoint; TASK-0449 supplies the explicit independently checked tool above.

The method revalidates the saved submission/terminal collection before and
after reading, returns verified memory bytes and the current action receipt ref,
and writes no local file/store or queue. The caller owns trusted history read
scope and must explicitly retain returned evidence if needed. Subsequent
ArtifactStore writes and local materialization are separate operations with
their existing/current authorization and path/overwrite rules. TASK-0445 tests
only synthetic authority, fake transport and the fixed read-only program on
local fixtures, with no real SSH/Slurm/remote or scientific qualification.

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

### Current project authority for fixed VASP states

Project leases optionally accept `resource_limits` with exactly `max_nodes`,
`max_cpus`, `max_gpus`, `max_walltime_minutes`, and `max_storage_gb`, and an
explicit nonempty `runner_profile_refs` list. Counts and minutes are strict
integers; storage is a finite number; GPU and storage caps may be zero. Old
text-only leases retain their existing daily-operation contract. They do not
implicitly authorize the new fixed-state route.

The trusted application can configure
`ProjectLeaseFixedStateAuthorizationResolver` with complete original task specs,
matching `PublishedVaspStateRunConfiguration` values, explicit project/evidence
context and an existing internal submit ticket path. Use the existing
`issue_project_operation_ticket` with action `submit_canonical_vasp_task`, engine
`vasp`, operation `submit`, the exact target, the unique configured remote
workdirs, the seven required collection files and exact commands from
`fixed_vasp_submission_command`. The independently supplied remote binding must
carry the resulting internal ticket ID. This sequence does not establish that
files were staged or authorize a transfer.

Every resolver call rereads the internal ticket and current parent lease,
checks their original issuer identity, project/root/path/engine/operation,
timestamps, revocation, exact command/artifact scope and full resource/profile
limits. Required artifacts must be explicitly named by the parent, or covered
by its explicit `*`; substring matches do not grant this route's permission.
Exact commands reject glob metacharacters. Resource sums conservatively cover
the complete bound group, including sequential walltime and storage; original
text CPU/node/walltime and concurrent-node bounds also apply. This is admission
validation, not accounting for other jobs or enforcement of scheduler quotas.

The narrowed result authorizes only `queue.dispatch`, `runner.dispatch` and
`run.submit`. P2 classifies the local dispatch projection; the concrete
materializer and runner still enforce the actual submission's command, target,
budget and execution gates. Observation, collection, cancellation, staging and
enqueue permission are not inferred. A final reread rejects changes observed
during resolution; it is not a transaction spanning authority files and the
later side effect. The resolver creates no directories, tickets or records.
Persisted bindings remain historical context and cannot renew current authority.

TASK-0432 validates this composition only with synthetic leases, fixture inputs,
fake runners and external temporary SQLite. No MCP execution tool, live backend
qualification, scientific claim or production promotion is enabled by it.

### Current project observation and collection on accepted states

The application may configure `ProjectLeaseFixedStateLifecycleAuthorizationResolver`
as the existing durable adapter's `(RunHandle, action)` lifecycle callback. Supply
the complete original task specs and materialization configurations, explicit
project/evidence context, a trusted read-only `AdapterRunEntry` reader over the
original adapter journal, and separate existing internal ticket paths keyed by
`run.observe` and/or `run.collect`. No new issuer or storage is introduced.

Derive each ticket with the original `issue_project_operation_ticket`, engine
`vasp`, matching `observe`/`collect` operation, the accepted run's exact target
and remote workdir. Observation uses both exact commands from
`slurm_observation_commands` and no artifact list. Collection uses the exact
`artifact_manifest_command` for the original seven files and byte budget, and
those seven names as expected artifacts. The current parent must explicitly
permit the operation, target, path and profile; collection must also fit its
storage cap and named artifacts or explicit `*`. Observation allocates no new
compute resources and does not require renewing an old submission budget.

Every call validates the accepted handle, positive scheduler job ID, complete
original task/dispatch source binding, original remote binding and the complete
original collection plan shared through `fixed_vasp_collection_package`.
Saved submission authority may have expired or been revoked: a separate current
ticket grants only the requested observation or collection action. The remote
binding retains its historical submission authorization reference. Exact
manifest command text is escaped for the runner's existing glob matcher rather
than granting wildcard command authority. All source callbacks precede the
final current-ticket/parent reread. Changes observed during these reads are
rejected; this is not an atomic transaction across stores or a later operation.

TASK-0433 validates this route with fake transport, external temporary SQLite,
both persistence layers restarted, and the original queue completed from a
synthetic seven-file hash/byte manifest. No files are downloaded by that test.
TASK-0434 exposes this observation/collection composition through the explicit
accepted-state tool below. Ticket issuance, cancellation, logs, remote staging,
live backend behavior, scientific qualification and production promotion remain
separate boundaries. A trusted reader and hashes do not authenticate an issuer
or prevent replacement of a whole historical store.

### Explicit first submission of one fixed VASP state

The source `ml-train` tool `ml_train_submit_vasp_state` first-submits exactly one
original `READY` state in daily `assist` or `reproducible` mode. Supply the pinned
inspection/admission fields, selected `task_id`, explicit `runtime` and
`expected_runtime_sha256`. Runtime has the same three database paths, three
namespaces, original adapter capacity, original run configuration and explicit
current project/evidence context shown in the reconciliation example below,
but uses one `ticket_path` instead of lifecycle `ticket_paths`. It consumes the
existing project issuer's exact `submit_canonical_vasp_task` ticket; it does not
issue or renew authority. Raw and validated runtime canonical JSON digests must
both match the expected digest.

The original complete state group, candidate/data sources, published inputs and
fixed script are revalidated before opening stores and at each current-authority
callback. The application transport profile supplies the executable, profile,
target and remote root. Requests cannot choose a local executable or runner.
Current project submit authority is checked before any store is opened or
created. All three SQLite paths and sidecars must be within the explicit
external evidence scope, with no reparse paths. New files require existing
parents; existing files require current durable schema and current-revision
history, checked read-only before the original store initializer. Unrelated or
incomplete databases are refused rather than migrated or repaired.

First submission freezes the same derived application transport profile as
accepted-state continuation, including the fixed manifest program. This does
not grant collection authority; the exact independent command/action gate
still applies. Durable profile identity remains strict, with no implicit edits
to an older saved transport profile.

The original campaign dispatcher claims only the selected task and reuses the
original published-state materializer, durable adapter and lower runner. Full
staged-manifest, remote-binding, source and resource checks occur in that
materializer before remote submission. Runtime, script and staged declaration
must be supplied by the trusted application; matching hashes do not establish
that remote staging actually occurred. This tool does not stage, download or
probe remote inputs. It retains the original queue spec and source references.

An existing run returns `next_tool="ml_train_reconcile_vasp_state"` without
opening runtime stores, observing or submitting. An existing claim, non-ready
state or task with a retry count is blocked for separate inspection/recovery.
An unknown submission retains its original claim; this entrypoint never
releases it or resubmits automatically. Repeating a successful request is thus
a refusal with a continuation hint, not another dispatch.

Responses report store-opening and dispatch attempts and the current selected
queue record where available. A failure after acceptance or source drift can
leave a run, durable intent or claim: it must not be interpreted as absence of
side effects. Source files, authority, SQLite stores and remote execution are
not one transaction. Observation/collection require the independent current
permissions and original stores used by the reconciliation tool below; submit
authority grants no lifecycle operation. Cancellation, logs, unknown-claim
recovery, staging/transfer, training, label approval and next-round admission
remain separate operations.

TASK-0436 validates current source with synthetic declarations/authority, fake
transport and external temporary SQLite, including separate Python processes
and the original seven-file reconciliation gate. This evidence does not prove
real staging, backend execution, scientific qualification or production readiness.

### Explicit reconciliation of one accepted fixed VASP state

The source `ml-train` tool `ml_train_reconcile_vasp_state` continues one original
accepted state in daily `assist` or `reproducible` mode. It does not dispatch a
task or resolve an unknown dispatch claim. Supply the same pinned admission
request used by `ml_train_inspect_vasp_states`, a selected `task_id`, and an
explicit `runtime` plus its `expected_runtime_sha256`. Hashes commit to canonical
JSON using `durable_state_payload_sha256`; the raw runtime and validated runtime
must have the same digest. The inner admission request omits `project_root`.

The caller constructs the request from existing records, for example:

```python
runtime = {
    "runner_database_path": runner_database_path,
    "adapter_database_path": adapter_database_path,
    "dispatcher_database_path": dispatcher_database_path,
    "runner_state_namespace": runner_state_namespace,
    "adapter_state_namespace": adapter_state_namespace,
    "dispatcher_state_namespace": dispatcher_state_namespace,
    "max_concurrent": original_adapter_capacity,
    "configuration": original_published_vasp_state_run_configuration,
    "authorization_context": explicit_current_project_and_evidence_context,
    "ticket_paths": {"run.observe": observe_ticket_path, "run.collect": collect_ticket_path},
}
request = {
    "project_root": project_root,
    "admission_request": original_admission_without_project_root,
    "admission_request_sha256": sha(original_admission_without_project_root),
    "task_id": original_task_id,
    "runtime": runtime,
    "expected_runtime_sha256": sha(runtime),
}
```

All three SQLite files must already exist beneath the explicit project's
external evidence scope; paths and SQLite sidecars reject symlinks/reparse
points. The tool checks the current durable-store schema and current revision
history read-only before constructing the original stores. It refuses unrelated
databases and missing history instead of creating or migrating them. Explicit
namespaces and adapter capacity must restore the original accepted context.
The current application `remote_cluster_profile()` supplies the transport
profile and local SSH executable; requests cannot select a program. Its profile,
target and remote root must match the saved binding. This route derives a
profile allowing the fixed `python3` manifest program while retaining the
runner's exact current-authority command check.

Before continuation, every lifecycle authorization callback, and successful
return, the tool revalidates the complete original state group, candidate/data
sources, published input binding, pinned input bytes and submission script.
It checks the selected queue run against the saved adapter, dispatcher and
lower runner records, then uses the original campaign reconciliation and
seven-file collection gate. Each actual observation/collection uses the
independent current project authority described above. Terminal replay
revalidates saved context without another runner observation or collection.

The tool returns queue progress and whether local store opening or lifecycle
work was attempted. A failure can follow a successful remote observation or
local queue update; `side_effects_executed` is unknown after store opening,
rather than claiming no effects. Source files, authorization, SQLite stores and
remote reads are not one transaction. A failed continuation may be retried
against the same accepted run after its blocker is resolved; it never submits
a replacement. No cancellation, log retrieval, staging, byte download, training,
label approval or next-round admission is performed by this entrypoint.

TASK-0434 validates only current-source routing, synthetic authorization/input
fixtures, fake transport and external temporary SQLite, including a new Python
process. A seven-file hash/byte manifest is not downloaded output or scientific
qualification. Live backend qualification and production promotion require
separate evidence.

### Local recovery of one already accepted fixed-state claim

The source `ml-train` tool `ml_train_recover_vasp_state` reconnects exactly one
original unresolved queue claim to saved acceptance. Its inspection/admission
fields, `task_id`, three existing external database paths, namespaces, original
adapter capacity, run configuration and runtime digest use the same contracts
above. Runtime supplies `observe_ticket_path` for an existing exact
`run.observe` ticket instead of submission or collection tickets. No replacement
run ID, scheduler job ID, claim or execution program is accepted from the request.

The original complete state group and published bytes are revalidated. The
current application profile must match the saved lower transport identity.
Existing database paths and sidecars reject reparse paths and must have current
schema/history before the original store initializer; missing stores are not
created or repaired. Complete lower and adapter submit requests and accepted
results must agree. The original adapter source, remote binding, full collection
plan and original dispatcher intent must match the unchanged queue spec/claim.
The original dispatcher request is compared as canonical JSON, excluding only
its request timestamp (`requested_at`), on each accepted-source read. Boolean and numeric
values remain distinct even where ordinary language equality conflates them.
Missing acceptance or conflicting context leaves the claim unresolved.

The existing lifecycle resolver validates independent current project observe
authority, including exact job commands, current parent, profile, target and
path. For this local recovery operation only, the application projects that
authority into a complete original-task binding with `queue.dispatch` and
`runner.dispatch`, an empty command list and no `run.submit` or remote action.
The resource hints in this projection match the immutable original record for
the existing local queue gate; they do not renew CPU/GPU/walltime/storage
allocation. A current observe scope need not renew an expired or revoked old
submit scope. This projection is configured only on the local recovery path;
the original materializer and runner continue to refuse new execution without
independent actual submit authority.

The tool invokes the original campaign single-claim recovery, which reads an
existing accepted dispatcher result or repairs its existing intent from the
verified adapter acceptance, then atomically binds the original queue claim.
It performs no runner submission, status query, collection, cancellation, log
retrieval, staging or download. Unknown outcomes are never retried or released.
An already bound replay validates the original context and current permission
without writing another binding. Successful local repair returns
`ml_train_reconcile_vasp_state` as the separate fresh-observation/collection step;
historical acceptance is not a current scheduler state or scientific result.

Source files, current authority and the local stores are not one transaction.
A failure can leave a repaired dispatcher route while the queue remains claimed,
or a bound queue after a later source change. The response reports local attempt
and progress rather than implying rollback. Hashes do not authenticate an issuer
or prevent whole-store rollback. TASK-0437 uses synthetic inputs/authority,
fake submission transport and external temporary SQLite only; live backend,
scientific qualification and production readiness remain unproven.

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
