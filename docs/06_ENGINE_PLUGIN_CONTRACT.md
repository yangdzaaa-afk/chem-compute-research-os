# 06 Engine Plugin Contract

## Original collected input roles with prepared identity / TASK-0444

`VaspCollectedEnergySource` preserves the original artifact bundle. A source with
a complete valid `VaspCollectedInputBinding` accepts `input` or `rendered_input`
for its four bound POSCAR/INCAR/KPOINTS/POTCAR artifacts. The binding must still
match the original prepared receipt, all four distinct input IDs, hashes, sizes,
run, structure, method and atom count. An unbound POSCAR continues to require
`rendered_input`; OUTCAR/vasprun.xml/CONTCAR require `raw_output` in both paths.
No artifact or accepted collection plan is relabelled or rewritten.

The original published-state collection tool derives that binding from the
committed task/publication, verifies the completed run and seven artifact IDs,
and checks the actual prepared input bytes. Reviewed energy binding then checks
all local input/output bytes and the original parser/review context. Role changes
remain part of the context digest and cannot reuse an old review. Receipt
restoration repeats those checks. This is conditional role compatibility, not a
global equivalence between `input` and `rendered_input`, a new review service or
execution authentication. Existing rendered-input JSON and hashes are unchanged;
older consumers require updating before reading newly admitted input-role sources.
Synthetic validation does not establish real VASP execution, downloaded bytes,
scientific qualification or production promotion.

## Committed state admission after parent progress / TASK-0423

`ml_train_enqueue_vasp_states` resolves the original project-scoped intent path
without creating directories. The internal `configured_authorization_context`
option `create_directories=False` returns validated paths, allowing missing
scoped children; the configured evidence base must exist. It grants no authority,
is not exposed in JSON schemas and leaves default directory creation unchanged.

An existing intent must match the complete original canonical bytes: normalized
request, plan hash, original operation and all admitted specs. Recovery then
rederives the full original ranking/source/structure preparation. Parent and
existing-state progress do not rerun initial planning or reset task state.
Without an intent, the original first-time planner and parent checks still apply.
Changed requests cannot adopt another intent. Intent content is a recovery
commitment, not issuer authentication or execution permission.

Every call still records fresh aggregate-budget enqueue-only authorization and
uses the strict core queue. Revalidate current evidence context, intent, all local
or explicitly external input sources, ranking/queue paths and the entire group
after authorization, before missing insertions, before readback and after outcome
publication. Drift retains actual evidence/task prefixes; explicit repair and
replay resumes without overwriting tasks or evidence. Original operation/intent/
authorization/outcome formats, null scope normalization and exact specs remain.
Individual queue transactions do not make the group or observations atomic.
Synthetic validation does not qualify real dispatch, models, science or production.

## Committed state publication across parent progress / TASK-0422

`ml_train_publish_vasp_state` recovers the original committed plan, preparation
and exact admitted group using the same historical input recovery as inspection
and collection. It verifies the plan's full canonical content/hash, rederives
all original ranking/source/structure inputs and preparation hash, then compares
every persisted state spec under the original admission operation. The initial
planner and enqueue contracts are unchanged; publication does not replay them
against a later parent record. Parent and sibling progress can therefore coexist
with first publication or partial recovery. The selected task must still be
undispatched at each operation boundary; changed group specs remain conflicts.

Project-local and explicitly external sources, all ranking/queue paths and
exact group/selected-task checks run before inputs, before saving the binding
and before success. Source or selected-task drift stops with the actual file
prefix retained; repair may reuse the pinned request without overwriting files.
Original manifest/binding bytes, identities, null normalization and replay
format are preserved. Existing collection and independent review keep the same
publication evidence. No queue mutation, model/runner execution or automatic
review occurs. These checks do not make source/queue/file observations atomic,
authenticate historical content or prove actual parent execution. Synthetic
recovery is engineering evidence only; durable dispatch/lifecycle, hard resource
isolation and scientific/production qualification remain separate work.

## Explicit external scope for fixed next-round evaluation / TASK-0421

`ml_train_evaluate_collected_next_round` accepts optional top-level
`artifact_read_root`, using the existing current caller scope gate before
domain or queue reads. Only historical model/prediction artifacts may be
external; feedback CSVs, collected states, queues and sidecars retain their
project scope. The original preparation is fully rederived before evaluation;
its frozen groups, feature recipe, budget and model output contract remain
authoritative. No dataset or training configuration is inferred from predictions.

The canonical non-null directory enters the evaluation identity and replay
request. Equivalent spellings preserve the full result; changing a valid
directory cannot accept the original pinned evaluation hash. Missing/null
preserves the original complete project-only result and digest. Every replay
requires the current declaration and evidence-root checks; historical receipts
do not grant read permission. The original complete-holdout error and optional
interval evaluator, imported candidate ranking and ranking recovery are reused.
No model is loaded, trained or executed, no files/queue are written, and no
scientific default or qualification changes. Byte/source integrity and imported
metrics do not authenticate model execution or establish scientific calibration.
Cross-source observations are not atomic; independent lifecycle and dispatch
qualification remain open.

## Explicit external scope for completed-state collection / TASK-0420

`ml_train_prepare_published_state_collection` accepts the original optional
top-level `artifact_read_root` as the current caller's read declaration.
The core gate validates it before binding bytes are read; missing/null removes
the field and preserves the complete original project-only result. The saved
preparation directory must equal the canonical current declaration. A manifest
cannot grant scope, and another valid directory cannot adopt that commitment.
Equivalent directory spellings produce the same result and replay request.

After admitting the project-local binding and raw collected-source paths,
the tool verifies canonical manifest bytes/hash and the saved admission.
Ranking paths, queue/sidecars and publication workdir/POTCAR/input paths are
admitted before fixed-plan domain restoration or queue content reads. External
scope applies only to historical model/prediction files. Full source/input
reconstruction explicitly opts in, retaining the original preparation hash.
Original exact group specs, completed run/artifact coverage, both publication
manifests, ordered potentials and collected input copies remain required.
Parent progress does not replay planning, admission or publication.

The returned source keeps the original publication reference, source digest
and independent-review context; its binding digest already commits historical
scope. The canonical caller declaration is returned and saved for explicit
replay under current policy. Collection does not create review gates, repair
files, write a queue or run a model/runner. Independent reviewed state binding,
reaction labels and grouped dataset freezing retain their existing contracts.
Synthetic two-state tests carry publication evidence through those operations;
they do not authenticate an issuer/execution or establish scientific validity.
Observations remain non-atomic. Next-round model evaluation scope is integrated
separately under TASK-0421; independent lifecycle/dispatch qualification remains open.

## External fixed state input publication / TASK-0419

`ml_train_publish_vasp_state` explicitly accepts the original optional
`admission_request.plan_request.preparation_request.artifact_read_root`.
The original core gate normalizes that directory before constructing the
existing enqueue operation identity, task binding and pinned replay request.
Equivalent directory spellings reuse the same binding. Missing/null omits
the field and preserves the original project-only contents and identity;
a different valid directory cannot adopt an existing committed task group.

All paths are admitted before historical fixed-input/domain recovery: external
scope applies only to historical model/prediction files; CSV/pool, queue and
sidecars, ordered POTCAR sources and output workdir remain project-local.
Under TASK-0422 original input recovery revalidates full ranking/source,
structure, role and preparation commitments without replaying initial planning.
The original admission/plan pins budgets and every admitted state spec is compared
exactly; only a selected undispatched task may publish its own prepared inputs.
No caller can inject a replacement receipt or use a saved task as permission.

For project-local and explicit external scope, committed inputs and sources are revalidated
again before the daily publisher call, after that publisher and before the
task binding is saved, and before success is reported. A detected change
stops the operation without deleting or overwriting existing files. The saved
request pins the same binding digest, allowing explicit replay after repair.
The existing exclusive publisher retains identical files and resumes partial
publication; original conflicts, task-progress checks and readback still apply.
These are operation boundaries, not an atomic multi-file/source/queue or
power-loss transaction. A failure may leave zero, partial or complete files.

The shared admission schema keeps its default; collection explicitly opts in
under TASK-0420 with a separate current caller declaration. No queue
mutation/claim/dispatch, model execution, final input approval or scientific
qualification is granted. Synthetic potential bytes and fake models establish
engineering recovery only, without source authentication or production promotion.

## External state group progress inspection / TASK-0418

`ml_train_inspect_vasp_states` explicitly accepts the original optional
`admission_request.plan_request.preparation_request.artifact_read_root`.
It verifies the submitted admission hash before normalizing the directory,
then retains the canonical admission hash and operation identity used by the
original enqueue tool. Missing/null omits the field and preserves the complete
project-only result. Equivalent directory spellings preserve the observation;
a different valid directory cannot reuse the committed preparation or tasks.

The existing scope gate and ranking-path admission run before domain model or
queue content reads. Model/prediction files may use the declared external
directory; original CSV/pool and queue paths/sidecars remain project-local.
The existing input recovery explicitly opts into this scope, revalidates the
original ranking and sources and includes the normalized directory when
reconstructing the committed preparation. It does not replay planning or
admission. Normal parent/state progress is observed through the existing exact
task/dependency snapshot; changed source contents, environment, structures,
roles, commitments or task specs fail closed.

The saved replay request explicitly carries the scope and is revalidated in
each source process. No model execution, artifact write, mutable queue consumer,
authorization issuance, retry or runner is involved. Queue declarations do not
prove live execution or scientific results; source files and queue observations
are not an atomic shared snapshot and SQLite may coordinate WAL sidecars.
The shared recovery helper rejects external scope unless the caller opts in;
collection and publication opt in separately under TASK-0420 and TASK-0419.
Synthetic fixtures establish engineering behavior only,
without scientific or production promotion.

## External state plans in the existing local queue / TASK-0417

`ml_train_enqueue_vasp_states` explicitly opts into the optional
`plan_request.preparation_request.artifact_read_root` accepted by the original
read-only preparation and planning tools. The directory is normalized through
those original validators before it participates in the existing operation ID,
immutable intent, enqueue-only authorization and replay request. Missing/null
omits the declaration and preserves the project-only operation identity.

First admission rederives the complete pinned plan from current sources and
parent observation. TASK-0423 restores an exact durable intent without replaying
that initial parent check, then rederives all original inputs/preparation.
After authorization, before missing insertions and before success, current scope,
intent, sources and exact group specs are rechecked. The original committed plan
and current authorization retain aggregate/individual budget checks. A changed source stops admission;
already written evidence and any exact task prefix remain available for an
explicit retry after the source is repaired. Saved hashes and existing tasks
cannot grant read scope or bypass current provenance validation.

The original core queue owns individual transactions, exact-spec conflicts,
concurrent replay and state preservation. Group admission remains non-atomic;
path/content rechecks are not an OS sandbox or a cross-source transaction.
Normalized equivalent directory spellings reuse the same operation. A different
valid scope changes the preparation/plan and operation binding and cannot adopt
an existing fixed task group. The ticket authorizes `queue.enqueue` only, never
claim, dispatch, model execution, input publication or scientific computation.

The shared admission schema defaults to project-only. Collection retains that
default pending its own integration and acceptance; inspection and publication
opt in separately under TASK-0418 and TASK-0419. No new queue,
authority system, scientific default or dependency is
introduced. Synthetic fixtures/fake models and temporary SQLite establish
engineering behavior only, without scientific or production promotion.

## External rankings in VASP memory preparation and state plans / TASK-0416

`ml_train_prepare_vasp_candidate` accepts the original optional top-level
`artifact_read_root`; `ml_train_plan_vasp_states` accepts it inside its original
`preparation_request`. Both operations are P0 and render/compile only in memory.
Historical references to preparation as a write boundary were an overbroad
inference; state enqueue, input publication and dispatch are separate operations.

Both registrations explicitly opt in. Shared preparation/state-plan schemas
default to the original project-only contract, so later enqueue/publication
callers do not silently accept the new read declaration. The original core
scope gate and full ML ranking restoration validate external model/prediction
files; CSV sources, candidate pool and queue database remain project-local.
Queue paths/sidecars precede ranking reads; ranking/source checks precede queue
content reads and VASP rendering. All canonical structures and label identity
roles, undispatched queue/proposal identity and explicit method inputs remain
subject to the original validators. No geometry or scientific defaults change.

The normalized admitted directory is included in the preparation content/hash
and canonical replay request. The original campaign compiler binds that hash
into its plan and task payloads without a new plan/store/authority. A different
valid declaration changes preparation and plan hashes; pinned replay rejects
that change. Missing/null omits the field and preserves project-only contents,
hashes and return shape. State planning uses the preparation's canonical replay
request. Explicit replay rechecks scope, sources and current queue records;
saved plans or hash matches never grant read or execution permission.

The existing aggregate-budget and per-structure receipt contracts still apply.
No input file, POTCAR content or child queue task is materialized; no model,
VASP or runner is executed. File/queue observations remain non-atomic and WAL
readers may coordinate sidecars. External state enqueue, publication, collection
and round evaluation require their own integration and acceptance. Synthetic
fixtures prove engineering connections only, with no scientific/production
promotion or authentication of declared geometry and source issuers.

## External ranking history inspection / TASK-0415

`ml_train_check_queued_candidates` opts into the existing optional top-level
`artifact_read_root`. One explicit directory applies to historical model and
prediction artifacts in the current and all supplied historical rankings;
CSV sources, candidate pools and the queue database remain project-local.
The original core scope gate, full ranking replay, immutable task-spec hashes,
campaign proposal reconstruction and exact identity/state policy still apply.
All ranking paths are admitted before any ranking is restored or the explicit
task set is read through the original read-only SQLite snapshot.

The normalized admitted directory is returned in the observation and its hash
and in `replay_request`. The original request/ranking hashes remain unchanged;
the observation hash additionally binds an explicit read scope. Missing/null
omits the field and preserves original project-only results. Replay must
explicitly redeclare the scope under the current evidence-root policy; saved
snapshots, queue records and environment variables do not grant it. Original
ranking restoration revalidates the scope and artifact/source content again.

This is advisory history inspection, without queue mutation, reservation,
exhaustive duplicate prevention, reranking, model execution or scientific
equivalence. File and queue observations remain non-atomic; WAL readers may
coordinate sidecars as documented by the existing queue contract. Later input
preparation and feedback tools do not inherit this read scope. Validation uses
synthetic evidence and provides no scientific or production promotion.

## External ML ranking admission to the original queue / TASK-0414

`ml_train_enqueue_candidate` opts its nested `ranking_request` into the same
optional `artifact_read_root` contract as daily ranking. The shared default
ranking schema and other downstream tools are unchanged. Only historical
model/prediction URIs gain the explicit read scope; CSV sources, candidate pools
and the queue database remain project-local. The original source/hash/group and
model/training/evaluation provenance validators still run without loading models.

After successful ranking, the declaration is normalized to the admitted native
directory before deriving the existing operation ID. Missing/null is omitted,
preserving original project-only identities. The full replay request, including
an explicit scope, is bound by the original intent hash and authorization refs.
The existing task points to that operation through its authorization/operation
refs; no queue schema, store or authorization system is added. A changed valid
scope for an already-bound proposal conflicts with its original task identity;
the adapter does not silently adopt or overwrite the task under a new scope.

For explicitly scoped requests, the adapter revalidates the complete ranking
after durable intent/authorization publication and immediately before the queue
write attempt. Scope, source/content or ranking-hash drift leaves the existing
records, reports no queue write attempt and creates no queue task on that path.
Explicit retry uses the original replay request and revalidates sources again;
interruptions after queue commit recover the original task through existing
readback and identity checks. Existing enqueue-only authority never grants
claim/dispatch, model execution or remote effects. Revalidation is not an OS
sandbox, a cross-file atomic snapshot or a transaction with the evidence files.

This closes external ranking-to-local-queue admission only. Historical overlap
inspection, VASP preparation and later feedback have their own read contracts;
their external evidence scope is not implicitly expanded. Scientific and
production promotion remain separate from synthetic engineering validation.

## Daily read-only ML artifact scope / TASK-0413

The five daily tools for prediction evaluation, candidate import, evaluation
preview, ranking and ranking replay accept optional top-level `artifact_read_root`.
It must be an existing absolute native directory within the current explicit
`CHEM_COMPUTE_EVIDENCE_ROOT`, without traversal, symlink ancestors or overlap
with the source checkout/current core package tree or their ancestors. They reuse the core worker path
gates. The environment alone grants no scope. Missing/null retains the original
project-only behavior and result shape. Successful scoped responses (and ranking
responses after scope admission) report the normalized declaration.

This scope admits historical model and prediction artifact URIs only. Original
CSV `source_path` and candidate `pool_artifact` remain project-local. Exact
artifact URIs, hashes, source/structure/reaction groups, method/reference
evidence, model and training/evaluation lineage continue through the original
domain validators. No model is loaded or executed and no file/store is written.
The declared directory may be the common evidence parent of the publication
store and worker output; unlike worker store configuration, this API does not
select a store profile or require its base directory to equal the scope.

Ranking snapshots and their SHA-256 remain the original domain contract: they
bind exact file references, not read permission. Replay requires an explicit
directory declaration again and current evidence-root/path checks before domain
construction; it never inherits permission from a saved snapshot. The envelope
reports the scope so the caller can save the full invocation. Scope is checked
again for each external artifact. These prechecks are not an OS sandbox or an
atomic filesystem snapshot. The shared schemas embedded in queue, preparation
and other mutating workflows retain their original project-only contract;
external ranking-to-queue admission remains separately gated.

## Request-bound external artifact reads / TASK-0412

The existing `chem_compute_core.engine_worker.v1` envelope adds optional
`artifact_read_root` (absolute native directory path). Missing or null preserves
its original v1 request hash and command descriptor. A declared directory is
included in the full request hash and therefore in the existing `run.execute`
command authorization; an old exact-command ticket does not cover the change.
`worker inspect` reports the declaration but performs no path/source preflight.

A declared directory must exist without symlink ancestors, remain within the
current explicit `CHEM_COMPUTE_EVIDENCE_ROOT`, and neither contain nor be inside
the development checkout or running core package. Parent traversal, missing,
relative, non-directory and source-overlapping scopes fail before plugin work.
Core checks again after preflight, before claiming the attempt. This environment
variable alone grants no additional read scope.

CLI injects the original `LocalWorkerArtifactReader` with that same declaration.
For an external store its raw profile base directory must equal the declared
directory, not merely be below a broad declared parent. Every read rechecks the
original root/object/manifest paths and symlink ancestors, then delegates the
original namespace, content/manifest hash and metadata checks. Write remains
unconditionally forbidden; scope declaration confers no store write permission.
The profile's existing literal `file://` base convention is unchanged.

ML candidate preflight admits historical artifact `uri` values in the declared
store; every native `source_path` and the candidate `pool_artifact` stay within
`project_root`. These paths are rechecked before restricted restoration. Original
dataset/group/reference provenance, model trust/version, budgets, evaluation and
ranking remain unchanged. Training's source-only path remains project-scoped.
Saved predictions/ranking can be read in a fresh source process through this
read-only port without model libraries or execution. A post-start drift leaves
started/failure evidence and no completion bundle; retries are never automatic.

This revision connects independent-evidence publication to the original candidate
worker. It is not an OS sandbox, concurrent-source snapshot, hard resource limit,
queue scheduler, actual-model compatibility result or scientific qualification.

日常归档发布接线（TASK-0411）：`ml-train` 的 `ml_train_publish_training_archive` 从固定文件/摘要组合原ML发布与原授权本地产物端口，外部证据目录独占记录逐对象意图/回复及确认检查点；可选原领域 `on_checkpoint` 在原读回成功后通知，不改变默认领域行为。显式恢复绑定同一原请求和新尝试目录，逐项重读，不收养未决写或覆盖现场；`ml_train_validate_training_publication` 只读重建原评估交接，不加载模型或续写权限。工作器端口仍只读，无队列/运行器自动执行、资源沙箱、事务或科学资格。本项仅工程接线，完整参数和边界见接口登记及MCP README，验证见TEST-1012。

## Purpose

All compute backends implement one contract. Engine plugins may vary internally, but the campaign system must interact with all engines through a common protocol.

## Required plugin capabilities

Each engine plugin must provide:

```python
class CalculationEngine(Protocol):
    engine_id: str
    engine_family: EngineFamily

    def probe(self, context: RuntimeContext) -> ProbeResult: ...
    def validate_task(self, task: CalculationTask) -> GateResult: ...
    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle: ...
    def submit(self, bundle: MaterializedInputBundle, runner: Runner, authorization: ComputeAuthorization) -> RunHandle: ...
    def observe(self, handle: RunHandle) -> RunObservation: ...
    def collect(self, handle: RunHandle, artifact_store: ArtifactStore) -> ArtifactBundle: ...
    def parse(self, artifacts: ArtifactBundle) -> ParsedResult: ...
    def analyze(self, parsed: ParsedResult) -> AnalysisResult: ...
    def recover(self, failure: FailureRecord) -> RecoveryPlan: ...
```

## Plugin manifest

Each plugin must ship a manifest matching `schemas/plugin_manifest.schema.json`.

Required manifest fields:

- plugin ID
- engine family
- package name
- version
- capabilities
- supported task types
- method profile IDs
- required binaries
- optional libraries
- artifact roles emitted
- real compute requirements

## Shared final input approval v1

`chem_compute_core.final_input_approval.v1` is the only contract that may state
that a VASP, Gaussian, MD, or ML input candidate has a complete structure-evidence
package. Engine packages may render and inspect no-side-effect previews, but they
must consume this core decision before any final-input materialization or runner
preflight can pass.

The request binds one engine, the input-candidate ref, and a canonical content
SHA-256 to all of the following:

- canonical structure or molecule and coordinate refs
- conversion receipt and unit transformation refs
- topology descriptor and topology review refs
- condition, reference-state, and consistency-check refs
- versioned method-profile ref, declared engine family, and canonical SHA-256 evidence
- calibrated reference-state evidence
- `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, and
  `ParameterDecisionSet` refs
- passing `core.structure.topology.v1`, `core.structure.units.v1`,
  `core.structure.reference_state.v1`, and
  `core.structure.method_profile.v1` results

The decision embeds and reconstructs the complete request, derives a deterministic
approval ID, and remains `P0` with execution, materialization, runner dispatch,
scientific success, claim release, and capability promotion set to false. VASP and
Gaussian submit preflights accept the complete decision rather than a caller-made
`final_input_approval` reference. MD and ML expose the same core-consumption gate at
their input-preview boundaries. Each adapter reconstructs the candidate and
recomputes its content SHA-256, so reusing the same candidate ID after changing its
content fails closed. Candidate ref/content, engine, method-profile engine,
decision, or evidence mismatches also fail closed.

Candidate DTOs must preserve the canonical-object, coordinate-set, method-profile,
and method-decision bindings used to produce them. The MD candidate digest covers
the ordered system-preview plus protocol-preview pair; the ML candidate preserves
the complete frozen `DatasetSnapshot`, including content and source hashes. The
method-profile gate emits the engine family from the reconstructed `MethodProfile`,
so a caller cannot relabel Gaussian method evidence as VASP, MD, or ML evidence.

This candidate-level decision is not a digest of later materialized files. VASP
POSCAR/INCAR/KPOINTS/POTCAR materialization and Gaussian GJF byte equality remain
separate downstream gates under `PROM-T0029` and `PROM-T0033`.

## ML archive publication bridge / TASK-0410

`chem_compute_ml.random_forest_publication.v1` accepts an existing canonical
archive in `archive_write_request` plus explicit archive/model/prediction/dataset
byte limits, row limit and `max_total_payload_bytes`. The latter reserves the
archive bytes, extracted model bytes and the complete prediction byte allowance;
it excludes store manifests and the returned checkpoint/receipt. These are
accepted-payload limits, not hard process-memory or I/O isolation.

`publish_ml_random_forest_validation` uses the original archive writer and
injected `ArtifactStore` to publish archive, opaque model and original-format
validation predictions in that order. Derived writes preserve the original
profile, namespace policy, ticket, operator, purpose, authorization command and
producer; model/prediction keys are `ml/models/<sha256>.skops` and
`ml/validation/<sha256>.json`. No permission is inferred from `run.execute`.
Each actual write passes original `object_store.write` admission. The bridge is
local-only because the original evaluator consumes local artifacts. It does
not load models, create a new store or tracking service, change scientific
profiles, write an external model registry, or connect CLI/MCP/queue execution.

After every write, original hash-pinned readback binds content, manifest,
role/media, producer/run, stored model identity and authorization reference.
The bridge exports the original validation rows, recomputes original MAE/RMSE
and creates `MlRandomForestHandoffReceipt` for existing candidate inference.
Sources, frozen structure/reaction groups and reference evidence are revalidated
by the original archive/evaluator/handoff path. Actual training is not attested.

The three writes are not a transaction. `MlRandomForestPublicationError`
preserves `stage`, confirmed `completed_writes`, `attempted_write` and any
`last_write_receipt`. Callers explicitly save these records outside development
source. Resume accepts an ordered prefix of original confirmed receipts and
re-reads it before executing remaining writes. A response lost after storage or
failed readback is unresolved, never an automatic retry/adoption/overwrite/delete.
Prediction bytes bind the observed stored model ID, so their exact admission is
checked after model readback; later rejection preserves earlier confirmed writes.

The returned `chem_compute_ml.random_forest_publication_receipt.v1` contains
the request, three original write receipts, original handoff and a digest.
`validate_ml_random_forest_publication_receipt` reconstructs the whole result
using only reads, without model libraries or renewing expired write authority.
JSON construction alone does not validate a receipt. Original source files and
objects remain required; no cross-file atomic snapshot or issuer authentication
is added. The ceiling remains `engineering_validation_only`.

## Lifecycle

```text
created
validated
materialized
submitted
running
observed
collected
parsed
analyzed
gated
released | blocked | recoverable_failed | terminal_failed
```

The lifecycle state machine belongs to core. Plugins emit observations and proposed transitions; core decides whether the transition is valid.

## VASP plugin expectations

The VASP plugin must own:

- POSCAR/INCAR/KPOINTS/POTCAR rendering policies
- VASP method profiles
- VASP output parsing
- convergence validation
- custodian-inspired recovery handlers
- slab/adsorption/NEB/phonon/domain-specific analysis when implemented

## Gaussian plugin expectations

The Gaussian plugin must own:

- Gaussian input rendering
- route profiles
- charge/spin validation
- opt/freq/TS/IRC parsing and gates
- log error classification
- recovery and retry proposals

## MD plugin expectations

The MD package may host multiple engine plugins.

It must own:

- system building
- force-field profile validation
- ensemble profiles
- trajectory parsing
- stability, equilibration, and sampling validators
- restart/recovery policy

## ML plugin expectations

The ML package must own:

- dataset construction
- featurization profiles
- training profiles
- evaluation and uncertainty
- model artifacts
- active-learning scoring

MLflow or other external trackers may be adapters, but core artifact/provenance remains authoritative.

### Explicit in-process training worker / TASK-0408

`chem-compute worker inspect --request-file REQUEST` reads only the bounded
worker envelope and reports its canonical request hash, exact logical command
descriptor, `run.execute` action, profile and resource scope. It does not
preflight domain sources, authorize execution, construct a model or write files.
The descriptor binds the complete request and is an authorization scope string,
not an alternate executable command line.

`chem-compute worker execute --request-file REQUEST --authorization-file TICKET`
uses the original plugin registry and core authorization evaluator. The envelope
is `chem_compute_core.engine_worker.v1` with `engine_id`, `workload_kind`,
`task_id`, `run_id`, `runner_profile_id`, absolute `project_root`, `resources`
and `payload`. Resources explicitly name `cpu_cores`, `memory_gb`,
`max_walltime_minutes` and `max_output_bytes`; no training defaults are invented.
For `ml.default` and `random_forest_training_archive.v1`, payload is the JSON
form of the existing `MlRandomForestArchiveSpec`, preserving its frozen manifest,
method parameters, versions, validation identity and model output contract.

The ticket must authorize local `run.execute`, the exact descriptor and profile,
CPU/memory/walltime/storage budgets, stop conditions and a compute-capable
side-effect level. Admission is repeated after domain preflight using the
current worker-host clock. The domain rejects wrong task/run/profile, unsupported
metrics or serialization, source drift and files outside the project (including
symlink ancestors) before fitting. Only explicitly requested MAE/RMSE metrics and
explicit skops output are supported so the output can enter the original collected-training parser.
Daily operation does not require a ResearchDecisionPackage or research review.

An existing absolute `CHEM_COMPUTE_EVIDENCE_ROOT` outside development sources is
mandatory before any write. Core claims a new `worker-runs/SHA256(run_id)`
directory and exclusively publishes `started.json`, containing the request/hash,
ticket hash and original authorization receipt, before the plugin executes.
The ML plugin calls the original fit, archive compiler and canonical encoder;
core exclusively publishes `training-archive.json` and `artifact_bundle.json`.
The returned original `ArtifactBundle` can be reopened and passed to the original
ML `parse`/`analyze` without loading models. Storage admission reserves the output
ceiling plus 4 MB for bounded bookkeeping. This local engine output is not a new
ArtifactStore/CAS or an external model-registry write.

An occupied attempt directory is never executed again, even with identical
inputs. After an error, preserve any output and `failed.json` when writable;
missing completion remains uncertain. There is no automatic retry, cleanup,
rollback or overwrite. New attempts require explicit planning and authorization.

This synchronous worker executes in the caller's process. Process isolation and
hard walltime/memory enforcement must be supplied by its execution environment;
`resource_limits_enforced` remains false in the started record. It does not
implement RunnerPort, queue dispatch, scheduler lifecycle, sandboxing or trusted
executor attestation. TEST-1009 uses fake models only: real model compatibility,
resource isolation, scheduler/candidate-inference wiring, scientific qualification
and production promotion remain open. Source files must remain available for
readback, and concurrent path/source substitution is not an atomic snapshot.

### Explicit candidate inference worker / TASK-0409

The same explicit worker command now supports `ml.default` workload
`random_forest_candidate_inference.v1`. Its payload is
`chem_compute_ml.candidate_inference_workload.v1`, containing `producer_ref`,
`runner_profile_id`, the same four-field `resources`, and the complete original
`MlRandomForestCandidateInferenceRequest` under `inference_request`. Task, run,
profile and resource declarations must match the outer core request. The output
ceiling must exceed the declared prediction-byte ceiling and covers all emitted
files together; it remains an admission budget, not a hard process limit.

Core optionally supplies `EngineWorkerServices` to the engine's existing
`prepare_worker_workload` extension. Its application-injected
`artifact_store_factory` returns the existing ArtifactStore port. CLI composition
uses only `LocalWorkerArtifactReader`: it delegates original hash/manifest and
metadata checks to LocalArtifactStoreAdapter, rejects project escapes and symlink
roots/objects/manifests/ancestors before reading, and refuses every write. The
original profile's literal `base_uri` convention is preserved. No engine imports
ops or constructs a store, and no remote backend or credential lookup is used.
Direct API applications must provide an equivalently scoped trusted port.

Domain preflight checks native source/artifact paths before constructing models
whose validators read files, then replays the original handoff and candidate-pool
checks without loading an estimator. After the original second authorization and
durable started marker, execution calls the original restricted restoration and
per-tree inference once. It emits two files: `candidate-inference.json` carries
the complete original inference receipt with role
`ml_candidate_inference_receipt` and media type
`application/vnd.chem-compute.ml-candidate-inference+json`;
`candidate-predictions.json` contains the original `prediction_bytes`, with
`application/json` and `raw_output`. The latter receipt and former document feed
`import_ml_random_forest_candidate_inference`, then the existing ranking path.
Readback requires no model import or inference and retains dataset/group/recipe,
actual model, training/evaluation, candidate-row, method and source bindings.

Prepared workloads may still return the original single EngineWorkerOutput, or
a tuple of 1–16 outputs. Core validates all names and combined bytes before
publishing any output; names are unique ignoring case, cannot use bookkeeping
names and have a 240-byte UTF-8 ceiling. Single-output artifact IDs are unchanged;
multiple-output IDs additionally bind the filename hash. Files publish
exclusively, followed by one ArtifactBundle. A later publication failure preserves
earlier files and the occupied attempt; there is no cross-file transaction,
cleanup, automatic retry or fabricated completion bundle.

This closes explicit candidate inference wiring only. Ordinary inspection,
import and ranking remain read-only. Original default trust, version and method
constraints are unchanged, and tree dispersion remains uncalibrated.
TEST-1010 uses fake models only. Queue/RunnerPort integration, independent-process
lifecycle recovery, hard resource isolation, trusted execution, actual model
compatibility, scientific qualification and production promotion remain open.

### Collected training validation / TASK-0406

The original ML engine also accepts one canonical
`chem_compute_ml.random_forest_archive.v1` artifact with the existing
`ml_training_archive` role and
`application/vnd.chem-compute.ml-training-archive+json` media type. This additive
parser/analyzer behavior is identified by `ml.collected_training.v1`; the core
port, archive schema and reported-metric behavior remain unchanged.

The archive binds the bundle's run and every artifact's producer/run identity.
The parser verifies collected bytes, rereads the original frozen dataset and
training manifest, retains the structure/reaction grouping and complete fixed
validation rows, and reuses the original unweighted single-target MAE/RMSE
arithmetic. The 128-artifact and 64 MB archive acceptance ceilings apply before
archive parsing, in addition to the archive's own declared limits. Unsupported
metric names, ambiguous archives, mismatched identities and source drift fail.

`ParsedResult.data.training_archives` and the matching analysis summary carry
the recomputed validation metrics, exact artifact/dataset/recipe/manifest/row
identity, declared profiles, original source refs, planned model ref and opaque
embedded model digest. Other JSON outputs stay in `files` as reported numeric
metrics and cannot replace the recomputed values. Reopening an `ArtifactBundle`
and invoking `parse` rereads sources; analyzing a prior `ParsedResult` only
projects that prior parse and does not revalidate source files.

This read-only path does not load a model or write artifacts. It authenticates
neither the executor nor actual training/inference, registers no model and does
not supply the separately stored model/evaluation handoff needed by candidate
ranking. Independent model evaluation, scientific qualification and capability
promotion remain false; execution workers and hard resource isolation remain
separate requirements. Bytes are bounded, but CPU/memory and cross-file atomicity
are not guaranteed by this parser.
