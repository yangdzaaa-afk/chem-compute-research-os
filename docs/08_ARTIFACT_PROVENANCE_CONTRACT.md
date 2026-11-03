# 08 Artifact and Provenance Contract

## Original-submission staging cleanup journal / TASK-0212

Daily `vasp_submission_materialization` accepts explicit `cleanup_staging` and
read-only `inspect_cleanup`. Both pin the complete current main record and keep
the original source/collection/archive plan and finite file/record budgets.
Directories, database, staging/final names and preparation come from the original
fixed journal; caller replacements are rejected. Preview performs no source I/O.

The existing exact two-link plan and authorized cleanup primitive are reused.
A separate cleanup key depends only on the main materialization ID, so changing
plan ctime, ticket or operator cannot evade an unresolved intent. Each cleanup
payload contains the complete original pending main snapshot, complete cleanup
request and optional actual receipt. A confirmed CREATED intent must precede the
single cleanup call; completion requires UPDATED and verified readback. The main
record is never changed by cleanup. Its normal writer can still race; changed
main or cleanup state stops the operation without compensation or stale writes.

File budget and current storage scope apply before unlink. Caller/current record
budgets independently cap each complete canonical ASCII JSON payload, including
its retained snapshot/request/receipt; the main payload read is also checked.
This is a per-payload cap, not their sum, physical DB pages/history, envelope or
internal authorization-log overhead. Receipt bytes are checked before the final
write; an oversized result after unlink leaves the original intent and reports
actual deletion facts without fabricating completion.

Unknown intent commits forbid unlink. Any retained unresolved intent forbids
another cleanup call or new deletion ticket, even after a known pre-unlink error.
Unknown unlink replies preserve attempted/returned/may-have-occurred facts and
actual latest records when readable; absence of staging never becomes a fabricated
cleanup receipt. Inspection of unresolved history reports no verified cleanup.
Final single-link files may still use the separate record-authorized reconcile.

Completed replay needs the exact cleanup-record pin and caller's explicit current
main pin. Read-only inspection can discover the latest cleanup pin. Historical
receipt/file verification permits normal main confirmation while preserving its
immutable owner/request/preparation/source/collection baseline; a staging alias
that reappears is rejected. No current deletion ticket, writable DB, unlink or
publication occurs during replay/inspection. Current signed original source and
the trusted-directory POSIX race boundary remain required. Scientific/backend
acceptance, malicious owner isolation, offline recovery and promotion are separate.

## Confirm an originally published file after lost completion / TASK-0212

Daily `vasp_submission_materialization` explicitly accepts `operation=reconcile`
with the original source/collection/archive pins, `materialization_id`, the full
latest `expected_record_sha256`, strict file `max_bytes` and strict
`max_total_record_bytes` (0..128000000), current record lease, operator and purpose.
It accepts no caller directory, database, preparation or replacement receipt.
Preview performs no source I/O; controlled mode is not admitted by this daily tool.

The fixed original journal supplies the retained preparation. Existing read-only
reconciliation must verify original archive/historical admission, directory,
staged device/inode/mode/size/mtime, original bytes and a single final hard link.
No file is published, adopted, overwritten or cleaned. An absent file, remaining
staging link, replacement inode, missing preparation or changed first observation
keeps the operation blocked. Ordinary materialization still refuses pending state.

Under independent current `artifact.materialization.record` authority, the durable
materializer updates only receipt/active/publication_pending using the exact
original revision. Owner, request, preparation and historical publication receipt
remain unchanged; the v1 state schema is preserved. Its record budget measures
canonical ASCII JSON bytes of the complete candidate payload; record-envelope
metadata, database pages/history and internal authorization logs are outside this
logical byte count. Current ticket storage budget independently caps the payload.

Concurrent writers/confirmers, idempotent store replies, uncertain commits and
post-write drift stop without retry or compensation, returning actual latest
state when readable. Filesystem and journal do not form an atomic transaction.
Successful `status=reconciled` reports a verified complete original receipt and
new full `record_sha256`, which the existing materialized parser consumes. Exact
latest completed replay only reads history/files and enforces current caller byte
budgets; it issues no ticket and opens no writable store. Current original signed
source/runtime remains required. Unprepared abandoned claims, staging cleanup,
offline source recovery, scientific qualification and production promotion remain
separate boundaries.

## Ordinary original-submission durable local materialization / TASK-0212

The daily `vasp_submission_materialization` tool consumes the latest confirmed
`vasp_submission_archive` record in the original fixed submission database. It
requires the original submission locator, full saved collection plan, exact
source/collection/archive-checkpoint pins, original filename and strict per-file
`max_bytes` (0..8 MiB). It accepts no caller checkpoint, preparation, receipt,
database path, transport configuration or run identity. Preview performs no I/O.

New publication uses independent current local/materialize/vasp authority and an
explicit existing dedicated directory within the original external evidence
scope, separate from archive storage. It never creates directories or overwrites
or adopts an existing name. The existing exclusive publisher and pinned-directory
reader preserve original bytes, artifact/run/role and file identity. Multiple
original filenames may share a directory; this is no multi-file transaction.

Schema `chem_compute_ops.durable_artifact_materialization.v1` uses scope
`ops.artifact_materializations.vasp_submission` in the original database. The
stable `materialization_id` binds physical directory and original filename,
independently of source, archive, ticket, operator, purpose or budgets. Unique
owner acquisition requires actual compare-and-set creation/update and exact
latest readback. A synchronous preparation callback persists the complete original
preparation and `publication_pending` before final publication; current source,
archive, authority and latest owner/revision are checked around this boundary.
The verified final receipt is durably confirmed before completion is reported.

Active claims, prepared publications and uncertain state writes are not taken
over or retried. Only an invocation's own confirmed claim with no preparation can
be released after a known failure. Inspection reports latest pending state without
adopting a file. Completed replay/inspection recheck the original historical
receipt, bytes and full identity using only read-only database/object/file access;
no ticket issuance, transport, object write or publication is permitted. A smaller
current byte budget is still enforced. Current signed source/runtime validity
remains necessary. Explicit confirmation of an already published original file
uses the separate record-authorized recovery above; the original materialize
action never clears pending state. Cleanup, expired-source offline recovery and
scientific promotion are separate boundaries. The existing explicit materialized
parser route consumes confirmed complete records. This is engineering recovery,
not malicious-owner/whole-history rollback protection or a cross-store/power-loss
transaction.

## Ordinary original-submission durable archive / TASK-0212

The daily `vasp_submission_archive` tool archives one file from the original
signed VASP service submission and its already saved native collection. Its
`archive` operation requires exact source/collection pins, the original full
collection plan, a filename, strict `max_bytes` (0..8 MiB), strict
`max_total_archive_bytes` (0..16 MiB), an immutable local destination and an
independent current local/archive project lease. The issuer derives the exact
internal ticket; callers cannot supply tickets, transport, run identity,
database paths or checkpoints. Preview does not read sources or create records.

Progress uses the existing durable state store in the original fixed submission
database, with schema `chem_compute_ops.durable_artifact_archive.v1` and scope
`ops.artifact_archives.vasp_submission`. The stable `archive_id` binds physical
base location, namespace and object key independently of mutable request metadata.
Unique ownership is acquired by a confirmed compare-and-set before byte transfer.
Each pending/confirmed checkpoint is durably read back; actual writes recheck
the latest owner/revision, current permission and original source. An active
claim, unknown write or uncertain state commit stops without automatic takeover,
adoption or reissue. A known failure with no pending write can release only its
own claim; failed cleanup confirmation stays uncertain.

Raw bytes, original receipts, historical admission and the provenance descriptor
reuse the existing archival and ArtifactStore readers. A confirmed inactive raw
prefix resumes only the descriptor under current write permission and cumulative
payload budget, without another remote read. The `inspect` operation accepts an
original `archive_id`; completed archive replay also opens the database read-only
and issues no ticket, transport, object write or state write. Current archive
lease expiry does not invalidate historical admission. Current signed original
source/runtime/profile and source/collection pins remain necessary.

The total budget counts raw plus descriptor payload, including a confirmed raw
prefix; records, manifests and filesystem overhead are outside that payload cap.
This is local engineering recovery, without a cross-store transaction, malicious
owner/wholesale-history rollback protection, abandoned-claim reconciliation,
materialized parser directory, expired-source recovery or scientific promotion.

## 原物化暂存别名清理与恢复 / TASK-0457

物化发布在最终文件 hard-link 已建立、暂存名尚未 unlink 时，会留下同一 inode 的
两个名字。原有单链接读取继续拒绝 `st_nlink != 1`；只有持有原始
`ArtifactMaterializationPreparation` 的调用者可以先生成仅读清理计划，计划绑定
准确暂存名、最终名、目录 identity、原始七元文件 identity、内容 SHA-256 和预算。

清理 receipt 保留独立当前删除授权、完整 preparation、unlink attempted/returned
事实及清理后的完整 reconciliation。清理只删除计划中的准确暂存名，最终文件和无关
文件继续由固定目录描述符保护；它不扫描 staging、不按内容采用、不重发原 payload，
也不把历史票据当作当前删除权。`unlink` 回复丢失或后验验证失败时，receipt 不会假定
结果、不自动重试；调用者必须显式恢复检查。历史 receipt 的恢复是仅读的，在当前
授权过期后也不会再次删除。

该边界验证的是可信目录句柄下的工程恢复事实。POSIX `stat`/`unlink` 不是恶意目录
owner 的原子条件删除，不提供跨源事务、断电回滚、issuer 认证、科学资格或生产晋升。

## Artifact storage

All files produced or consumed by compute workflows must be registered as artifacts. Artifacts include:

- input bundles
- raw outputs
- logs
- checkpoints
- trajectories
- parsed JSON
- reports
- datasets
- model weights
- literature PDFs/text
- evidence packets

## Content addressing

Artifacts must record:

- SHA-256 or stronger content hash
- byte size
- media type
- logical role
- source event
- storage URI

## Immutability

Registered artifacts are immutable. A corrected artifact receives a new ID and a provenance edge to the prior artifact if relevant.

### Empty payload admission revision / TASK-0446

The v1 write request accepts an explicitly supplied empty byte string. Empty
logs and other zero-byte artifacts retain the standard SHA-256 of empty content,
`byte_size=0`, and the original media type, role, producer and run metadata.
The `content` field remains required. No placeholder byte or alternate encoded
payload is introduced, and the persisted manifest schema and port version stay
unchanged. This is an additive correction to request admission.

Empty writes still require current object-store authorization and the original
profile, namespace, command, budget, retention and immutable-pair checks. A
zero-byte payload does not waive metadata or storage operations. Reads and
idempotent retries require the original content and manifest hashes; existing
objects and manifests are never replaced. Local synthetic and in-memory S3
acceptance does not qualify a live service or scientific result.

## ArtifactStore v1 design

### Durable daily reconciliation records / TASK-0456

The explicit source tool
`ml_train_persist_vasp_state_materialization_reconciliation` accepts the original
reconciliation inputs plus a fresh external `operation_dir`, current
`materialization_project_lease_path`, `operator`, `purpose` and strict integer
`max_total_record_bytes` (0..128000000). It reconciles the original preparation,
then saves the original complete wrapper without hand-written JSON. The optional
`expected_reconciliation_sha256` binds a prior read-only observation. Every
subsequent guard reads that fixed complete observation rather than reconciling
again and silently refreshing its first identity.

The original project issuer derives an independent
`artifact.materialization.record` action within the current local/materialize
scope. Its exact JSON command binds source/preparation, original artifact,
original output directory, new record directory, complete observation ID/hash/
size and record budget. The operation saves only `reconciliation-intent.json`
and `materialization-reconciliation.json`. Their combined canonical JSON size
must fit both the caller budget and current parent storage limit; issuer and
directory overhead are outside that two-record byte budget. The record directory
is fresh, separate from original output/store/preparation directories and pinned
with the existing core directory descriptor. Both publications use that same
descriptor with exclusive creation; rename/replacement cannot redirect writes.
Source, original file identity, checkpoint, preparation, current authority and
directory identity are checked around both saves. No unsupported-platform path
fallback is permitted for this pinned write.

Success returns a `receipt` path/SHA accepted unchanged by the original inspector
and seven-file source recovery. A later failed guard retains an actually returned
pin while reporting BLOCK. Unknown save replies preserve `record_attempts` with
unconfirmed publication and no automatic adoption, overwrite or repeat. An
explicit inspector can validate an existing candidate pin. Failures add no third
record. This tool never republishes/deletes the original payload or clears staged
aliases. The original v1 and read-only tools remain available, including historical
inspection after current write authority expires. This is engineering recovery,
not a cross-source transaction, issuer authentication or scientific qualification.

### Daily prepared-publication recovery / TASK-0455

The existing daily materializer now retains a complete, immutable
`materialization-prepared.json` before final publication, within the already
authorized operation record scope. Its wrapper version is
`chem.compute.ml.state-artifact-materialization-preparation.v1`; it binds the
original source and archive checkpoint to the full ops preparation. Failure to
save it prevents final publication. Current authority, sources and pinned
directory are rechecked after persistence. The returned `preparation` pin is
available independently of a completed receipt. No automatic reconciliation or
repeat is introduced.

Explicit source tool `ml_train_reconcile_vasp_state_materialization` requires
the original preparation path/SHA, original state/runtime/collection and archive
pins, filename and strict byte budget. It reuses the ops historical, read-only
reconciler. Current write leases and environment write permission are unnecessary.
It returns `reconciliation_document` with wrapper version
`chem.compute.ml.state-artifact-materialization-reconciliation.v1`, binding the
original source/archive and complete ops preparation-plus-receipt document.
`reconciliation_sha256` hashes canonical JSON bytes: sorted keys, compact
separators, ASCII escapes, finite JSON, no trailing newline. The tool writes no
record. The caller retains/persists this complete document and its trusted pin;
an unsaved response is not a persistent record.

The original inspector, read-only `resume_from`, and seven-file materialized
source preparation accept either an unchanged v1 receipt wrapper or the full
reconciliation wrapper. The latter always revalidates the original preparation
and complete first observation; it is never flattened into an unchecked receipt.
Seven-file recovery admits the collected-file read scope before payload reads,
keeps the complete record pins in its recovery identity and replay request, and
reuses original energy/label/dataset/next-round preparation. Synthetic reviews
remain explicit; recovery cannot create scientific review or execute training.
Missing preparation, stale pins, different inode/directory, aliases and later
identity drift block. Residual staging cleanup and all scientific/production
qualification remain outside this read-only contract.

### Prepared local publication and explicit reconciliation / TASK-0454

The pinned-directory form of shared `publish_new_bytes` accepts optional
synchronous `on_staged(staging_filename, file_identity)`. It runs after complete
staging and file sync, before the exclusive final hard link, and must return
`None`. No descriptor or mutable identity object is passed. The staged handle
and name must retain their complete identity after the callback. A callback
requires `parent_fd`; ordinary path publication cannot silently provide it.
The staging and final names must differ. Default publication is unchanged.

Ops `materialize_archived_artifact` accepts optional `on_prepared`. It supplies
a detached `ArtifactMaterializationPreparation` with version
`chem_compute_ops.artifact_materialization_preparation.v1`. This binds the full
original request, archive/collection hashes, original and archived artifacts,
directory identity, exact staging filename and stat identity, and the actual
historical materialization admission. The caller must retain it in trusted
storage and return `None` before final publication. Current ticket admission,
the application revalidation guard and directory binding are checked again
after preparation persistence. These callbacks introduce no record store or
implicit write authority. Omitting them keeps existing v1 receipts unchanged.

Explicit `reconcile_materialized_artifact` reads the retained preparation,
original archive/history and final file without publishing or modifying anything.
It reconstructs historical admission at the recorded time, requires the original
directory and the exact staged device/inode/mode/size/mtime plus original bytes,
and rejects links, aliases, nonfiles, missing targets and over-budget reads.
Identical content in a different inode is insufficient. Link/unlink changes
ctime and link count; those fields are newly observed during reconciliation,
then bound by the returned full receipt. This is not authentication against a
malicious owner rewriting trusted preparation and filesystem history.

The new `ArtifactMaterializationReconciliation` document, version
`chem_compute_ops.artifact_materialization_reconciliation.v1`, binds that original
preparation and a complete ordinary v1 materialization receipt.
`read_materialization_reconciliation` revalidates the complete original document
and refuses to refresh its identity after later changes. Callers must preserve
the composite document for recovery provenance. The nested receipt remains
readable through the existing materialization reader.

No missing preparation is reconstructed from matching bytes, no old unknown
file is automatically adopted, and no staging name is scanned or deleted.
A killed process can leave both staging and final hard links; read-only
reconciliation refuses that alias and grants no cleanup authority. The exact
staging name is retained for a separately authorized future cleanup operation.
Daily source persistence and read-only integration are specified in TASK-0455 above. Synthetic
local recovery supports engineering consistency only, not real backend,
power-loss/cross-store transactions, scientific qualification or production use.

### Explicit current collected-file read scope / TASK-0453

Daily collected-energy context, binding, restoration and label tools, published
and materialized state collection preparation, collected-label preparation and
materialization, collected feedback and next-round preparation accept optional
top-level `collected_read_root`. It must be an existing absolute directory within
the current `CHEM_COMPUTE_EVIDENCE_ROOT`, admitted by the shared worker artifact
read-root guard. Links, traversal, control characters and source-tree overlap
are rejected. Omitting it preserves project-local collected-file reads without
requiring the environment evidence root.

The declaration admits only `output_directory` and its four collected files, or
all seven files when input-bound. Every collected path is checked before
constructing collected-energy domain models or reading collected-file payloads.
Original archive/materialization
records and historical evidence scope remain independently checked. Dataset CSV,
pool, queue, publication and model/prediction scopes are unchanged, and this
declaration grants no write authority. `artifact_read_root` does not replace it.

Each call, including materialization and replay, must declare the current scope
at the top level. Receipts, manifests, saved preparations and nested feedback
cannot grant scope. Canonical scope participates in materialized recovery,
collected-label preparation and next-round preparation identities and their
replays. Published source hashes continue to identify scientific source content;
their replays carry the canonical current scope separately. Scientific energy
receipts, dataset snapshots and persisted v1 artifact schemas are unchanged.

This is bounded read admission and engineering consistency, not scientific
review, issuer authentication, process isolation or an atomic snapshot across
files, history and later label writes. Synthetic external two-state acceptance
supports the engineering path through label freezing and next-round preparation;
it does not qualify real execution or production use.

### Saved materializations to collected energy source / TASK-0452

The read-only daily tool `ml_train_prepare_materialized_state_collection`
consumes the original fixed-state inspection request, pinned runtime and first
complete collection, task identity, and exactly seven archive/materialization
record pairs keyed by original filename. Each pair requires explicit paths and
SHA-256 pins. Record paths must be admitted to the original project-scoped
external evidence root before opening runtime readers. Pins never grant scope.

The caller supplies an explicit integer total payload budget (0..256 MiB;
each original file <=128 MiB), energy kind, reference states, and optional
correction terms. The tool derives the run, state, structure, method, atom count,
complete original artifact bundle and file maps from saved original history.
It rejects missing/extra files, mixed collections, changed pins or local file
identities, and materializations from different output directories. It reuses
published-state preparation to bind the original fixed inputs, then rechecks
original history, archives and local files before returning a pinned replay.

Collected files default to the project-local read policy; TASK-0453 adds an
explicit current `collected_read_root` for external collected files. Both paths
must also remain inside the original materialization evidence scope. Optional
`artifact_read_root` only preserves historical model/prediction scope. Historical
reads need no current lease or environment write root; the optional external
collected read declaration does require the current environment evidence root.
This tool issues no ticket, performs no transport or write,
changes no queue, creates no scientific review and performs no training. Explicit
independent reviews remain necessary for energy/label binding. Hashes and repeated
observations do not authenticate issuers, detect whole-store rollback or provide
a transaction across history, files and later label operations.

### Current-source publication guard / TASK-0451

`materialize_archived_artifact` accepts an optional synchronous `revalidate`
callback. It must return `None` or raise; any other return value fails closed.
After static admission, the callback runs before exclusive publication and again
after content readback, while the original output directory descriptor remains
open. Directory-name identity is checked again after the callback. Applications
can therefore recheck their original source history and current project parent
authority at the actual publication boundary without adding a second publisher.
The default call and persisted v1 request/receipt schemas remain unchanged.

A guard failure before publication carries the actual admission receipt and
`publication_may_have_occurred=False`; failure after publication preserves the
file and reports `True`. Failures outside those known boundaries may remain
unknown. Historical `read_materialized_artifact` never invokes this callback or
renews current authority. These checks do not make source stores, project leases,
filesystem publication and receipt persistence one atomic transaction.

### Original archive local materialization / TASK-0448

The optional `chem_compute_ops.artifact_local_materialization` composition reads
a complete confirmed SSH/Slurm archive through its original reader, preserving
the complete collection and the original-to-archive artifact mapping. It writes
one original filename into an explicitly selected, existing absolute directory.
It requires independent current `artifact.materialize` authority for the local
target and `ops.artifact_materialization.v1` profile, the exact JSON command scope
(directory, original filename and full original artifact), and a finite storage
budget covering the payload. This command is data, never executed as shell text.
Read or object-store write authority does not grant local materialization.

Shared core `PinnedOutputDirectory` opens each existing directory component with
no symlink following and retains its descriptor. `publish_new_bytes(parent_fd=...)`
stages complete bytes, flushes and syncs, then hard-links to an exclusive final
name relative to that same descriptor. No existing name is adopted, including an
identical file. Changed directory names cannot redirect writes into a replacement
target. Unsupported descriptor-relative operations or hard links fail without
path/copy fallback. Readback checks regular-file status, absence of hard-link
aliases, identity, original hash and size. Staging cleanup only considers the
known name and inode; no unknown staging scan or final-file deletion occurs.

The v1 materialization receipt binds the full request, archive checkpoint and
collection digests, original and archive artifacts, directory device/inode, file
stat identity and actual historical write-admission receipt. Callers retain it
in their trusted scope. `read_materialized_artifact` only reads: it revalidates
the original archive/history, evaluates historical write authority at its original
receipt time, and rejects any changed file or directory identity. An expired
ticket does not prevent historical readback and does not permit another write.
A missing receipt or uncertain publication requires explicit inspection; retry
does not adopt an existing file. Receipt hashes establish consistency, not issuer
authentication or protection against wholesale rewriting of trusted history.

This is one-file atomic visibility and descriptor-bound I/O in a caller-controlled
directory, not a multi-file transaction, power-loss guarantee, malicious directory
owner isolation or a lock held for a later engine parser. Detected drift can leave
an already published file, which is retained. Parsers continue to read and verify
their own bytes. Synthetic seven-file VASP acceptance preserves original input
and output roles and feeds the existing prepared-input/energy binding; it does
not qualify real transport, execution, scientific convergence or production.

### Original SSH/Slurm byte archival / TASK-0447

The optional ops composition `archive_ssh_slurm_artifact` connects the original
saved terminal collection and `SshSlurmRunner.read_artifact_bytes` to the existing
`ArtifactStore`. It writes the exact payload at an explicitly supplied object key
and a canonical source descriptor at `<object_key>.archive.json`. It preserves
the original artifact, filename, role, hash, size, full collection, original read
request and historical read authorization; the descriptor also binds the raw
store receipt and the wrapper's actual write-admission receipt. The original
artifact and content-addressed archive artifact remain distinct mapped identities.
No placeholder encoding, new store, runner, queue or engine dependency is added.

`SshSlurmArtifactArchiveDestination` scopes both objects to the existing profile,
namespace policy, ticket, actor, purpose, idempotency key, optional authorization
command and retention deadline. Each new write passes current admission and the
store's own admission. The optional command is passed unchanged, never inferred
as a permission. The raw object uses the original role/media type; its producer
ref is the collection request ID and its run ref is the original producing run.
The descriptor uses the versioned archive media type and `artifact_archive` role.
Both writes and their readbacks retain original store hashes/version/retention
rules. This operation does not issue tickets or enlarge existing permissions.

The required synchronous `on_checkpoint` callback must persist every latest
detached `SshSlurmArtifactArchiveCheckpoint` in the caller's trusted scope before
returning. A pending intent is emitted before each write; confirmed progress is
emitted only after exact readback and original-history revalidation. Serialization
keeps binary payloads in the ArtifactStore, with JSON-only evidence in checkpoints.
Exceptions retain the latest checkpoint and any returned last write receipt.
Pending writes are unknown, including a lost callback confirmation, and resume
never automatically reissues them. Caller checkpoint rollback/loss cannot be
detected here; use the current checkpoint rather than an older saved prefix.

`read_ssh_slurm_artifact_archive` verifies and reads a confirmed raw prefix or
complete archive without transport, writes, or renewing historical write authority.
The supplied store still enforces its own current read authority (including S3
read tickets). A complete resume is read-only. A confirmed raw prefix may finish
the descriptor with current write permission; the new destination authority is
retained separately while immutable original source/raw history stays intact.
Changing original collection/plan, destination scope, content or evidence fails.
The caller owns store/history read scope. Hashes do not authenticate a new issuer
or a fully rewritten trusted database/checkpoint. Cross-system atomicity, unknown
write reconciliation, local no-overwrite materialization and MCP download wiring
remain separate boundaries. Synthetic/local acceptance is engineering evidence,
not live backend, science or production qualification.

`chem_compute_core.ArtifactStore` is the only artifact persistence port. Its current contract version is `chem_compute_core.artifact_store.v1`; engines and campaign code must call this port rather than write artifact payloads directly.

The v1 port provides:

- `write(ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt`
- `read(ObjectStoreReadRequest) -> ObjectStoreReadReceipt`
- content SHA-256 and immutable metadata-manifest SHA-256
- media type, logical role, producer ref, producing run ref, object key, byte size, and authorization receipt ref
- typed missing-artifact and integrity failures

The checked-in persisted-manifest schema is `schemas/artifact_store_manifest.schema.json`. Contract fields or behavior may evolve only with a version record and contract tests. This is a greenfield v1 contract; the removed `register_file` shape and legacy VASP/Gaussian/MD artifact APIs have no compatibility layer.

`chem_compute_ops.LocalArtifactStoreAdapter` is the authorized local profile. It writes content-addressed object bytes and a canonical JSON metadata manifest under an adapter-owned absolute `file://` root. The configured adapter profile, caller profile, namespace policy, object-size budget, ticket scope, producer ref, and idempotency key are checked before any directory or file is created. Existing object or manifest bytes are never overwritten. An idempotent retry for an existing pair must supply the prior receipt's manifest SHA-256; a blind retry cannot establish integrity and is rejected.

Reads require the expected content and manifest hashes from a prior receipt. Missing pairs raise `ArtifactStoreNotFoundError`; content, manifest, profile, path, or metadata mismatches raise `ArtifactStoreIntegrityError`. S3/MinIO, shared database writes, retention/deletion, durable provenance graphs, and evidence-package persistence remain separately gated.

### Local file URI behavior revision / TASK-0405

The v1 fields and manifest schema remain unchanged. New local object and manifest
references use `Path.as_uri()` so literal percent characters, spaces, Unicode,
`#` and `?` in supported filesystem names round-trip through the existing core
decoder. The profile builder's existing literal local-root convention is not
migrated by this revision.

Hash-pinned reads and authorized idempotent retries also accept the exact
historical `file://` plus literal-path spelling for the same located object.
No other equivalent URI spelling is inferred. The original object URI, manifest
bytes/hash, artifact ID and provenance are retained; the returned manifest
location uses the new encoded spelling. Neither a read nor a retry rewrites an
existing manifest. A historical ambiguous URI can still be unusable for generic
URI consumers; accepting its hash-pinned store read is not an automatic repair
or migration of that reference. New URI spelling does not relax authorization,
profile, namespace, expected hash, size, metadata or immutability checks.

## Execution checklist

| Action | Completion standard | Verification | Status |
|---|---|---|---|
| Version the shared port | One write/read contract, no `register_file` compatibility surface | Core contract-introspection test | completed in `PROM-T0005` |
| Gate local writes | Missing ticket, spoofed profile, unsafe namespace, shared profile, and budget mismatch write nothing | Core/ops negative tests | completed in `PROM-T0005` |
| Preserve immutable metadata | Object and canonical manifest preserve hashes, roles, producer/run refs, authorization ref, and idempotency key | Round-trip, retry, schema, and tamper tests | completed in `PROM-T0005` |
| Prove a real local round trip | Current source writes, securely retries, and reads under the declared B-drive authorization root | `run.prom-t0005.local-artifact-store-20260713-v3` | completed in `PROM-T0005` |
| Persist lineage | Canonical stored refs reconstruct a `ResultPackage` and required lineage roles while duplicate, orphaned, cyclic, tampered, or misidentified storage is rejected | `PROM-T0006` contract, local round-trip, tamper, and reconstruction tests | completed in `PROM-T0006` |
| Persist evidence packages | Stored refs reconstruct provenance-bound evidence packages with stable serialization, artifact/log/validation/citation/authorization bindings, evidence ceilings, and read-only projections | `PROM-T0007` contract, local round-trip, tamper, schema, and projection tests | completed in `PROM-T0007` |
| Backfill prior smoke evidence | Existing VASP/Gaussian/MD/ML smoke outputs receive durable evidence refs without qualification escalation | `PROM-T0008` acceptance | pending |

## Acceptance record

`PROM-T0005` accepts the v1 port and the local adapter at `L5 local_real_execution_validated` / `candidate`. The accepted evidence covers content addressing, authorized local write, read-back, content and manifest hash verification, missing-artifact errors, tamper rejection, immutable retry behavior, profile binding, and no unauthorized/shared write. It does not promote a production artifact service, S3/MinIO adapter, provenance store, evidence store, claim-release path, or scientific result.

## ProvenanceStore v1 design

`chem_compute_core.ProvenanceStore` is the only persisted provenance graph port. Its current contract version is `chem_compute_core.provenance_store.v1`; callers use `write(ProvenanceGraphWriteRequest)` and `read(ProvenanceGraphReadRequest)`. The external canonical graph schema is `schemas/provenance_graph.schema.json`. Contract fields or behavior may change only with contract tests and version records; no legacy graph or engine-local provenance compatibility layer exists.

The v1 graph contains exactly one result-package root plus typed refs and edges for inputs, outputs, logs, validation gates, authorization receipts, producing nodes, evidence records/packages, and optional claims. It requires input, output, log, validation, authorization, producer, and evidence roles; rejects duplicate nodes or edges, orphaned endpoints, directed cycles, wrong ref types, malformed authorization-receipt refs, ambiguous non-root edges, and relation/role mismatches; and revalidates nested refs at canonicalization and reconstruction trust boundaries. The external JSON Schema enforces serializable shape, identical-item uniqueness, required roles/relations, role/ref-type bindings, relation/source/target bindings, and authorization-ref format. Cross-item ref-key uniqueness, endpoint membership, graph-ID equality, edge cardinality, and cycle checks remain normative runtime validation because JSON Schema cannot express those cross-array graph invariants.

Canonical serialization sorts nodes and edges before emitting ASCII JSON with stable field ordering. The content hash determines the only valid object key, `provenance/<sha256>.json`. `chem_compute_ops.ArtifactBackedProvenanceStore` performs no direct file I/O: it delegates graph bytes and metadata to the configured `ArtifactStore`, preserves its authorization decision, immutable manifest, secure-retry requirement, and content/manifest integrity checks, and additionally verifies the provenance media type, logical role, profile, namespace, object key, graph ID, and canonical bytes before reconstructing `ResultPackage` and `ResultPackageLineage`.

`ResultPackage` records `result_package_id`, `result_state`, evidence refs, optional claim refs, and limitations. Reconstruction is read-only and performs no evidence-package persistence, claim creation, claim release, scientific qualification, or capability promotion. Shared S3/MinIO adapters, prior-smoke backfill, retention/deletion/recovery, and production promotion remain separately gated.

## ProvenanceStore v1 acceptance record

`PROM-T0006` accepts the core graph/store contract and the ArtifactStore-backed local adapter at `L5 local_real_execution_validated` / `candidate`. Current-source run `run.prom-t0006.local-provenance-store-20260715-v1` persisted a 2596-byte canonical graph, securely retried it with the prior manifest hash, read it with both hashes verified, and reconstructed `result.prom-t0006.local.001`. The graph SHA-256 is `9268cce535d08e19e37f254b192b5534cb6eaa90d314e0f9f1495ea6ede81bb9`; the manifest SHA-256 is `20b20e2045316694c004f12373ae566b69c7d3979e4947a626315e929cc71d8c`. This evidence does not promote a production provenance service or any scientific result.

## EvidenceStore v1 design

`chem_compute_core.EvidenceStore` is the only persisted evidence-package port. Its current contract version is `chem_compute_core.evidence_store.v1`; callers use `write(EvidencePackageWriteRequest)` and `read(EvidencePackageReadRequest)`. `EvidencePackageDocument` reuses the existing `EvidencePackageAssemblyModel` and binds it to log refs, source citation refs, and a tamper-verifiable `ProvenanceGraphStorageRef`. The external schema is `schemas/evidence_package_document.schema.json`. Contract fields or behavior may change only with contract tests and version records; no legacy evidence/CAS compatibility layer exists.

The document requires output artifacts, logs, validation refs with aligned statuses, authorization receipts, source citations, a provenance graph that uniquely cites the evidence package, evidence level, claim-eligibility ceiling, and limitations. Runtime validation rejects missing, empty, duplicate, mismatched, malformed, or wrong-role refs and revalidates the nested `EvidencePackage` ceiling at construction, serialization, projection, and read-receipt trust boundaries. Canonical serialization sorts unordered refs while keeping validation refs paired with their statuses, then emits ASCII JSON with stable field ordering. The content hash determines the only valid object key, `evidence/<sha256>.json`.

`chem_compute_ops.ArtifactBackedEvidenceStore` performs no direct file I/O. It denies unauthorized writes before reading provenance, delegates bytes and manifests to `ArtifactStore`, reads the linked graph through `ProvenanceStore`, and requires a verified graph receipt bound to the exact requested storage ref. Input, output, log, validation, and authorization-receipt refs must match the graph role-for-role. Profile, namespace, object key, byte size, content/manifest hashes, media type, logical role, package ID, canonical bytes, nested read/write receipts, graph integrity, and graph-to-package linkage are checked before returning `EvidencePackageProjection`. The projection is explicitly read-only, has no side effects, and reports `claim_release_performed=false`; persistence does not raise evidence level, claim eligibility, scientific qualification, or capability maturity.

## EvidenceStore v1 acceptance record

`PROM-T0007` accepts the core document/store contract and the ArtifactStore/ProvenanceStore-backed local adapter at `L5 local_real_execution_validated` / `candidate`. Current-source run `run.prom-t0007.local-evidence-store-20260715-v1` persisted a 2598-byte graph plus an 1830-byte evidence package, securely retried both with their prior manifest hashes, verified the graph cites `evidence.package.prom-t0007.local.001`, read the package, and reconstructed a read-only `fixture` / `engineering_validation` projection. Graph SHA-256 is `26423c0c2efed2653ac199983e2d3dd679fa127f206d529939dd12ba7242df8b`; graph manifest SHA-256 is `142dc35a30ad1596aa8287b721fbd202d8889167d9150350f298c5c72cd355ec`; evidence SHA-256 is `c1c1843a4699fc46c448047a6e8dcfe6dfcfc9022a53375df757dd3044eb1441`; evidence manifest SHA-256 is `a49ca04ba5d5296be313fd9670cc63f781230a2b637b89252ffeb5ab7e8edfa7`. This evidence does not backfill prior scientific smokes, release a claim, or promote a production evidence service.

## Provenance events

Every state transition emits a `ProvenanceEvent`.

Event types include:

```text
task.created
task.validated
inputs.materialized
compute.authorized
compute.submitted
compute.started
compute.observed
compute.completed
compute.failed
artifact.registered
parser.executed
analysis.executed
gate.evaluated
claim.created
claim.reviewed
knowledge.updated
```

## Lineage

Lineage must answer:

- What input produced this output?
- Which code version produced it?
- Which method profile was used?
- Which runner and environment were used?
- Which gates passed or failed?
- Which claims depend on it?

## Evidence packets

A released scientific claim must have an evidence packet containing:

- claim text
- claim release state
- claim release policy decision
- source artifact IDs
- parsed result IDs
- gate results
- evidence level and claim eligibility for every evidence record
- method profile
- scientific rule kernel and reference state
- limitations
- citations or source records
- review decision
