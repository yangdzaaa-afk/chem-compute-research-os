# 07 Workflow DAG Contract

## DAG requirements

A workflow DAG must be:

- deterministic from a versioned campaign spec
- serializable
- resumable
- inspectable before execution
- linked to hypotheses and expected evidence
- bounded by compute authorization and resource budgets

## Node types

```text
normalize_structure
literature_ingest
hypothesis_refine
screen_candidate
render_engine_inputs
compute_run
collect_artifacts
parse_outputs
analyze_results
validate_science
update_knowledge
active_learning_select
claim_review
```

## Edges

Edges represent data and decision dependencies. An edge must define:

- producer node
- consumer node
- artifact/evidence role
- readiness condition
- invalidation condition

## Idempotency

A node may be retried only if:

- its inputs are content-addressed
- previous side effects are known
- artifact writes are idempotent or versioned
- compute authorization still permits retry

### ML candidate queue binding identity / TASK-0440

The existing proposal binder isolates the original task spec before queue I/O
and checks returned records on existing lookup, concurrent-insert recovery and
successful enqueue. It revalidates the queue model and compares the complete
spec using core's existing canonical JSON hash, excluding only the original
top-level `enqueued_at` exception. Nested boolean, integer and floating values
remain distinct; JSON object key order does not change identity. The returned
record is detached from port-owned nested data and retains current execution
state, run and evidence. A bad successful reply is refused without a second
enqueue or a fallback lookup that could conceal the conflict.

This preserves v1 fields, model conversion and operation authority. It does not
authenticate the queue issuer, independently prove storage commit, undo writes
already performed by a port, or make source/authority/storage atomic. Existing
history is neither migrated nor repaired; acceptance is engineering validation.

## Current dispatch authority for an unchanged queue source

The queue's original authorization reference can be an enqueue-only provenance
reference. It does not grant execution permission. A trusted application
resolver may explicitly return `QueueTaskAuthorizationBinding` with complete
original task specs and an independent current operation ticket. Queue dispatch
compares the whole spec; runner dispatch additionally requires the original
claim, full queue-spec digest and all projected source fields. Every consumer
still evaluates the ticket's action, configured environment, profile, expiry
and budgets. Bindings cannot authorize enqueue or be loaded from task JSON.

The published fixed-state materializer may consume this explicit binding,
project its current ticket through the existing core compute-authorization
helper and independently check the real submit configuration. The original
queue spec and dispatch request stay unchanged. The materialization and adapter
journal preserve the binding with the full runnable context. Historical reads
check integrity and identity, without treating the saved ticket as current
permission. Current dispatch and lifecycle resolvers remain necessary for new
operations; unknown submissions never retry. Plain tickets/compute authority
retain the original same-ID rule. This contract does not issue project leases,
authenticate an issuer, stage remote inputs or enable an execution endpoint.

### Persisted dispatch JSON identity / TASK-0438

The local dispatch journal uses the existing durable-state canonical JSON hash
for request replay, observed immutable prefixes, completion, write receipts and
readback. Nested boolean, integer and floating-point values remain distinct;
object key order does not affect identity. Replay excludes only `requested_at`,
while completion and saved-prefix checks require the full persisted values.
The dispatcher also checks the second accepted-result observation and later
route confirmations with that same JSON identity. Conflicts do not release or
resubmit unresolved tasks. Existing v1 fields and hash algorithm stay unchanged;
no database migration or automatic history repair is performed. This is a
bounded dispatcher repair, not a global equality audit or issuer authentication.

### Persisted adapter context identity / TASK-0439

The campaign runner adapter compares validated model JSON with the existing
core state hash for explicit dispatch arguments, accepted lookup, replay,
cached context, completion and storage confirmations. Request replay keeps its
top-level `requested_at` exception; original saved context remains exact.
The adapter journal also retains its observed prefix, including pending intents,
the complete `authorization_binding` and any already saved acceptance. Appending
tasks and accepting a pending intent are permitted; replacing or removing an
observed context is refused. Live observations do not rewrite saved acceptance.

This preserves nested JSON types in unconstrained source data. Existing model
validation/coercion, v1 fields, hash algorithm and independent current operation
authority remain in effect. No migration, history repair or resubmission follows
a conflict. The observation prefix is not issuer authentication, whole-store
rollback detection or a transaction across source files, authority and stores.

## Exact task selection for queue dispatch

`CampaignQueueOrchestrator.dispatch_ready_tasks` accepts an optional exact
`task_id`. A supplied value must be a nonempty string; it is compared literally,
without trimming, glob matching or falling back to another ready task. The
selection intersects any supplied campaign/engine scope before `limit` applies.
Omitting it preserves the original campaign/engine dispatch behavior.

Selection uses the original queue's ready set, including dependency and current
authority checks. Claiming, dispatch, acceptance binding and result handling
retain their original transaction and authorization gates. Missing, unready,
already dispatched or out-of-scope tasks produce no dispatch; an existing claim
on the selected task is read by identity and reported as a conflict even if
unrelated claims exceed the requested limit. No other claim is released or
recovered. A selection grants no authority and is not an automatic retry or an
MCP execution endpoint. If the original submission outcome is unknown, its
claim remains held and subsequent calls do not resubmit it.

TASK-0435 verifies memory/SQLite queues, exact selection, unrelated-task
preservation, current authority, two competing controllers, lost responses and
SQLite reconstruction using synthetic tickets and fake runners. These are
engineering tests, not live backend, scientific or production qualification.

## Daily project-tool branch failures

Daily autonomous tool plans retain successful-data edges in `depends_on`.
The additive `after_terminal` resource edge references a status monitor with
one submit parent. It requires confirmed scheduler termination and matching
job identity, or a provably unsubmitted skipped branch whose preceding
resource condition is also satisfied. Submission/query errors never release
a slot. Both edge types participate in graph validation and ordering.

Failures retain original results; dependent data steps are recorded as
skipped with causal parents while independent branches advance. Waiting
receipts retain failure/skip lists and a current continuation token. History
validation accepts an original failed causal parent even if another parent
fails later; successful dependencies, skipped causes and resource evidence
are rechecked before continuation. Successful, failed and skipped operations
are never replayed. A final mixed outcome is `partial_failed`, not completed;
the same initial request returns the saved mixed outcome. Existing plans are
not rewritten to adopt new edges.

## Per-material daily quantum plans

Daily generated VASP/Gaussian chains accept exact material-keyed configuration
in `available_resources.material_settings`. Branch fields replace shared fields
at the top level, with independent deep copies; nested scientific/resource maps
are not recursively merged. Project, target, remote root, engine and execution
controls remain common. Missing/extra keys, unsupported fields and noncanonical
Gaussian relative handles block planning before any tool invocation.

Each branch has a distinct remote workdir strictly inside the common root.
Remote workdirs and effective local task/input/output directories must not be
equal or nested across branches, including facade-generated defaults. Gaussian
material handles select exact branch settings; only the basename becomes the
input name, without deriving remote locations from the handle.

All preparations precede execution and persist the existing task authority.
`max_concurrent_tasks` is a positive integer, defaulting to one; existing
`after_terminal` edges constrain submissions within this plan and do not replace
project resource authorization. Later stages hydrate remote scope from task
authority, so redacted persisted plans can resume pending branches. Confirmed
failed jobs release resource slots without enabling dependent result analysis;
unconfirmed jobs do not. Mixed outcomes and submission idempotency retain the
existing independent-branch semantics. This contract adds no method selection,
scientific qualification, scheduler array or offline daemon.

## Dynamic workflows

Dynamic expansion is allowed, but the expansion event must be recorded as a provenance event with the policy and data that caused it.

## Campaign planner

`chem_compute_campaign` converts a `CampaignSpec` into a `TaskGraph`. The planner may ask plugins for capabilities, but must not call engine-specific renderers directly. It creates tasks; plugins materialize tasks.

## Research-decision TaskGraph v2

The public research-decision compiler contract is `chem_compute_campaign.research_decision_task_graph.v2`.

The compiler accepts only:

- a freshly revalidated `ResearchDecisionPackageModel` whose evidence binding includes source routes, captured decision sources, evidence packages and records, recovery refs, provenance refs, and a canonical binding digest;
- a freshly revalidated `CampaignSpecModel` bound to the same package, selected workflow, and qualification ceiling.

It returns a deterministic, serializable `ResearchDecisionTaskGraphModel`. Every node must carry the complete package-level `decision_refs`, `evidence_refs`, `recovery_refs`, and `provenance_refs`. Only the single `engine_task_plan` node is executable; package, preflight, artifact/evidence, and qualification nodes are non-executable planning or gate records. The engine-plan node additionally retains the selected workflow, method, modeling, parameter, approval, preflight, artifact-expectation, and evidence-expectation refs.

Each `ResearchDecisionTaskEdgeModel` records the producer, consumer, artifact-or-evidence role, readiness condition, and invalidation condition. Edge pairs must exactly match node dependencies. The graph records the source-package SHA-256 and a canonical graph SHA-256. It also records each ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet ref, authority version, and content SHA-256; parameter-set versions and hashes are ordered exactly like the package refs. Authority-provided bindings are checked against package refs. Fixture compilation marks deterministic projection bindings as `fixture_projection`; they cannot satisfy persistent execution authority, which requires `durable_authority` plus matching independently resolved records. These bindings are included in the graph digest; copied or serialized content must be revalidated before downstream use.

The typed graph may expose a read-only `graph_id` semantic property to generic TaskCenter readers, but the public compiler must not convert it into a metadata-losing core `WorkflowGraph`. A valid graph is still only a planning contract: `final_input_compilation_approved` and `execution_approved` remain false, and no runner, remote write, claim release, or capability promotion is implied.

## Submission response acceptance

The campaign runner adapter captures a validated, independent request snapshot
before calling `RunnerPort.submit`. Core `validate_runner_submit_result` then
reconstructs the typed reply and binds its request ID, handle task/profile and
remote execution binding to that snapshot before the adapter saves a handle.
Failure replies and malformed or foreign identities cannot enter later control
or collection calls. A supplied canonical execution context and submission-stage
chain must be preserved in both envelope and handle; daily submissions without
controlled research context remain supported.

An existing run ID cannot overwrite a different handle, request, authorization
or collection plan. An identical reply preserves the existing observation;
the generated request timestamp alone is excluded from this identity comparison.
Without explicit durable configuration, adapter handles remain in memory. The
adapter does not make submission idempotent at the backend. Any error after the
underlying submit call remains an uncertain submission, retaining the queue
claim until reconciliation. This
binding checks declarations, not actual execution, runner trust or scientific
qualification. TASK-0407 and TEST-1008 record synthetic engineering acceptance.

### Optional durable campaign adapter context

The adapter and its factory accept `state_store`, `state_namespace` and
`lifecycle_authorization_resolver` together. They reuse the core durable-state
port: an exclusive CAS records the full submission and collection intent before
calling the runner, then saves and reads back the validated accepted result.
The same namespace must retain its engine, profiles and capacity configuration.
An exact accepted request, ignoring only its generated timestamp, returns its
original run ID without submitting again or replacing a newer observation.
An unresolved intent, uncertain reply or failed write cannot trigger an
automatic retry. Concurrent tasks preserve the aggregate's existing entries;
pending intents occupy capacity.

A new adapter reconstructs the original handle, request and full collection
plan, and delegates status, logs, cancellation and artifact collection to the
runner. The application callback receives a copied handle and action and must
resolve current authorization; historical tickets cannot authorize new calls.
The adapter checks the current ticket, action, profile, target and expiry and
revalidates saved context after resolution. The underlying runner independently
enforces its original durable context, authorization, resource, command and
remote binding rules. Both layers must be configured for recovery.

Restored runs conservatively occupy capacity until this adapter obtains a fresh
terminal observation without an error. Terminal observations with errors also
block completion collection. Mutable callback inputs and returned observations
cannot change the saved context or free a capacity slot. Missing, conflicting or
malformed saved context fails closed, including when a process has cached it.

TASK-0425 and TEST-1027 cover synthetic transport and external temporary SQLite,
including a fresh source process. This is engineering validation only. Optional
local dispatcher routing and accepted-only queue-claim recovery are described
below. Remote acceptance lost before the final local write, historical
per-operation receipts and shared
operational durability remain separate work. No cross-system transaction,
issuer authentication, scientific qualification or production promotion is
established by these records.

### Optional durable local dispatch routing

The existing local dispatcher accepts `state_store` and `state_namespace`
together, with `skip_authorization=False`. Without those arguments it retains
its in-memory behavior. The application supplies its current ticket resolver
and target environment and re-registers trusted engine runners after restart;
registrations are not serialized or inferred from a run ID. Each registered
runner independently restores its execution context and enforces current
lifecycle authority.

Before calling an engine runner, the dispatcher uses the core durable-state
port to CAS an exclusive full request intent. It records the accepted run route
and original dispatch receipt only after validating the returned identifier and
reading the completed record back. An exact saved request, excluding only
`requested_at`, can read its original receipt before capacity checks, with fresh
dispatch authorization and a recheck after resolver I/O. The original receipt
is historical; status calls obtain a fresh observation. Explicit pre-submit
rejections are preserved. Pending intents, ambiguous identifiers, exceptions or
uncertain writes cannot authorize automatic resubmission.

The aggregate binds task, campaign, engine, profile, complete payload, resource
hints, authorization reference, evidence and decision references, and target
environment. Concurrent updates preserve existing entries and accepted outcomes,
and two tasks cannot adopt the same run ID. Every lifecycle route is re-read and
validated, including after capability resolution; a cached entry cannot bypass
missing, corrupt or changed records. The current registration must support the
saved engine and profile. Dispatcher status and cancel replies retain the
original response binding checks; collection delegates to the restored adapter
and its complete saved plan.

TASK-0426 and TEST-1028 cover local synthetic engineering validation with an
external temporary SQLite store, including concurrent instances, interrupted
writes and all three source layers restored in a fresh process. Accepted-only
queue-claim recovery is described below; remote acceptance without its final
local record, shared operational durability, historical per-operation receipts,
issuer authentication and
scientific or production qualification remain outside this acceptance.

### Recovering an accepted dispatch into its original queue claim

Campaign dispatch requests and accepted receipts carry optional
`dispatch_claim_id` and `queue_task_spec_sha256`. Campaign dispatch binds the
actual claim and the complete serialized queue specification, including graph,
node, dependencies, priority, source/evidence and enqueue time. Existing records
without these fields remain readable, but cannot recover a queue claim.

The optional `RunnerDispatchRecoveryPort.recover_dispatch` performs only an
exact historical lookup. The local dispatcher reads its durable journal and
matches the whole original request, excluding only `requested_at`. It neither
resolves a new dispatch ticket nor calls a runner, submits, or writes durable
state. A historical receipt grants no new authority. Missing records, pending
intents and saved rejections cannot establish an accepted run; corrupt scope,
version, hash or request/receipt bindings fail closed.

During explicit campaign reconciliation, a matching accepted result may bind
the run through the optional `QueueDispatchRecoveryPort`. The memory and SQLite
queues compare the complete original READY claim record under their existing
lock or write transaction, check current `queue.dispatch` authority, and
recheck the snapshot after ticket resolution. Only then can they clear the
claim and record the accepted run. A competing successful binding or lost
write acknowledgment is accepted only after independent readback confirms the
same full specification and run. Older backends without either optional port
leave the claim unresolved.

TASK-0441 makes these original snapshot and readback checks use core's existing
canonical JSON identity. Nested boolean, integer and floating values in source
payloads and resource hints remain distinct. The entire claim snapshot is
required, including its timestamps; there is no enqueue-time replay exception
at this recovery boundary. Object key order alone does not change identity.
Each historical lookup gets a separate deep copy of its request so callbacks
cannot replace the expected claim or alter a later reconciliation lookup.
Conflicting readback prevents polling or collecting that recovered binding;
already committed local writes remain facts and are not rolled back by refusal.
This changes no v1 fields, model coercion, hash algorithm or current permission.
It is not issuer authentication, whole-store rollback detection or an atomic
transaction across source, authority and stores.

The restored task follows the original fresh-status, response-binding and
complete-evidence collection checks. A poll failure reports the already-bound
queue state truthfully; it does not release dependents. A competing terminal
readback must also satisfy the original evidence-coverage rule before it can be
reported as reconciled completion. Only a completed task with sufficient
collected evidence can release its dependent tasks. No age
based claim release, unknown-result adoption, new submission or retry is part
of recovery. Runner lifecycle operations retain their independent current
authorization checks.

TASK-0427 and TEST-1029 cover synthetic engineering validation with external
temporary SQLite, competing reconcilers, interrupted writes and a fresh source
process rebuilding the queue and all three runner layers with submission and
real subprocess calls forbidden. Remote acceptance without a confirmed local
result, legacy attempts without claim identity, shared operational durability,
issuer authentication, whole-store rollback, scientific qualification and
production promotion remain outside this acceptance.

### Repairing a pending dispatch from saved adapter acceptance

The optional `EngineDispatchRecoveryPort` pairs `submit_dispatch` with the
read-only `recover_accepted_submission`. For a durable claim-bound dispatch,
the local dispatcher uses this optional submission path to save the complete
original dispatch request in the adapter intent before the underlying submit.
The adapter compares the claim, complete queue-specification digest, campaign,
engine, profile, resolved authorization, resource hints and all source/evidence
context. It also reconstructs and compares the original materialized submission
and complete collection plan. Only the top-level dispatch `requested_at` is
ignored for matching; identities from different attempts cannot be adopted just
because their materialized input matches. Original required runner interfaces
retain their signatures, and callers without the optional capability keep the
original submission path.

If adapter acceptance was saved but the dispatcher's final write was
interrupted, `recover_accepted_submission` can return that exact historical
acceptance without submit, poll, current lifecycle-authority resolution or
durable-state writes. Its source version and accepted-result digest identify
the local evidence; `acceptance_observation="historical"` and
`initial_status_verified=False` explicitly distinguish it from a fresh status.
This evidence grants no new authority and does not authenticate an issuer or
protect against whole-store rollback.

The separate optional `RunnerDispatchReconciliationPort.reconcile_dispatch`
may repair only an existing complete original dispatch intent under current
`runner.dispatch` authority. It checks the current trusted runner registration,
validates the accepted receipt, rechecks authority, acceptance and original
intent after resolution, and uses the original compare-and-set journal with
independent readback. Conflicts, damaged sources, missing context and
unconfirmed writes cannot report successful repair. It never creates a missing
intent or calls dispatch/submit to discover what happened. The existing
`recover_dispatch` remains strictly read-only.

Explicit campaign reconciliation first uses the read-only lookup, then this
optional repair when no final result exists. Queue binding still independently
requires current `queue.dispatch` authority and the complete original claim
snapshot. A permitted dispatcher repair may persist while queue binding is
denied; later reconciliation can resume from that saved result after queue
authority is restored. Subsequent status and collection operations retain their
own current lifecycle authority, fresh observations, complete evidence and
dependency-release gates.

TASK-0428 and TEST-1030 cover synthetic local engineering validation, including
an independent new source process rebuilding the queue and all three runner
layers after the dispatcher's final-write interruption. Adapter records add an
optional `dispatch_request`; new readers accept its absence, but old records
without full context cannot repair a pending dispatcher. Strict older readers
need updating before consuming this optional field. If the adapter also lacks
confirmed acceptance, the result remains unresolved. Actual MCP execution-entry
wiring, unknown remote-result reconciliation, shared operational durability,
true runs, scientific qualification and production promotion remain open.

### Materializing an unchanged queue source for runner submission

Fixed candidate-state queue specifications contain prepared inputs and source
lineage; they need not embed execution packages, credentials or mutable runtime
configuration. In durable mode the application may explicitly configure a
`RunnerDispatchMaterializerPort` on the existing runner adapter. Its
`materialize_dispatch` receives a copied complete claim-bound dispatch and
returns `RunnerDispatchMaterialization`: the original dispatch SHA-256, a
complete `RunnerSubmitRequest` and `CollectionPackage`. The source digest
excludes only the top-level call time. The adapter reconstructs the result and
checks source, task, profile, authorization and collection-attempt bindings
before reserving or submitting. The queue specification remains unchanged.

This is a trusted application dependency, never code selected or loaded from a
task payload. Its implementation must validate original sources, published
inputs, paths, resources and scientific method requirements, resolve appropriate
operation authority and perform no runner, queue or remote mutation. The generic
adapter does not prove these application-specific checks, create authority or
infer a scientific method. Current dispatcher and queue authorization gates
remain independent. A digest binds content; it does not authenticate the
materializer or certify scientific equivalence.

The adapter stores the original dispatch, complete resolved submission and
collection context, and optional `materialized_dispatch_sha256` in its existing
intent before the lower submit. Existing compare-and-set, response binding,
accepted-result persistence and independent readback rules apply. Accepted or
pending materialized attempts never call the materializer again; uncertain
submission remains unresolved. An existing embedded-payload attempt cannot be
switched to a newly configured materializer. The original embedded path retains
its full reconstruction and conflict checks.

For a saved materialized attempt, read-only accepted lookup validates its
persisted source commitment and context instead of reconstructing a runnable
payload from the original source or invoking a current materializer. A fresh
adapter can therefore recover acceptance and continue lifecycle operations
without the materializer installed. Pending-dispatch repair still requires
current dispatcher authority, queue binding requires current queue authority,
and fresh status/complete collection retain their original gates. New readers
accept older records with the optional marker absent; strict older readers need
updating for the new field. Missing or damaged commitments fail closed.

TASK-0429 / TEST-1031 cover a synthetic application materializer, current-source
MCP-generated fixed-state queues in both daily modes, fake lower execution,
collection, competing adapters, interrupted dispatch acceptance and independent
source-process recovery. This establishes the integration contract; an actual
production materializer, MCP execution-entry wiring, remote staging/input
verification, shared durability, real runs and scientific/production
qualification remain open.

## Execution Checklist

- [x] Require an evidence-bound and digest-validated `ResearchDecisionPackageModel`.
- [x] Require a package-bound `CampaignSpecModel`; reject handwritten domain-node mappings.
- [x] Preserve decision, evidence, recovery, and provenance refs on every executable node.
- [x] Reject execution scheduling for non-engine planning and gate nodes.
- [x] Preserve artifact/evidence role, readiness, and invalidation semantics on every edge.
- [x] Revalidate copied package, graph, and downstream VASP bridge objects.
- [x] Keep final-input, execution, claim-release, and promotion boundaries false.

## Acceptance Record

| Requirement | Verification | Status |
|---|---|---|
| Evidence-bound package to typed TaskGraph fixture replay | `packages/chem_compute_campaign/tests/test_research_decision.py` validates the adsorption fixture and deterministic JSON round trip. | accepted |
| Every node retains all four reference classes and only the engine plan is executable | Contract tests iterate every node and reject missing refs or copied execution-role changes. | accepted |
| Every dependency edge retains role/readiness/invalidation semantics | Contract tests inspect all edges and reject missing readiness metadata. | accepted |
| No handwritten or metadata-losing mainline bypass | The low-level compiler requires `CampaignSpecModel`; the public compiler returns `ResearchDecisionTaskGraphModel`. | accepted |
| No execution or promotion claim | Graph, VASP preview, and TaskCenter compatibility tests keep final-input and execution approval false. | accepted |

## Joint daily VASP output inspection

An existing-output request for both DOS and convergence uses the existing VASP
DOS facade once. That facade retains general diagnostics and source-bound
OSZICAR observations while adding DOS from the same verified output snapshot.
An explicit incompatible single analysis kind remains a planning conflict;
other independent scientific goals and mixed engines are not silently dropped.
One persisted analysis identity binds the observed outputs and options. Missing
observations and scientific review stay visible; completion of the read does
not establish convergence or scientific qualification.

### Concrete application materialization of published fixed VASP states

TASK-0430 implements `PublishedVaspStateMaterializer` in the application layer
(`tools/mcp/servers/ml_state_dispatch.py`). Configure it explicitly on the
existing durable adapter with a task-to-configuration mapping and a current
authorization resolver. Each configuration pins the project, publication path
and digest, daily execution mode, optional current artifact read scope, trusted
submission script and digest, partition, independently supplied staged manifest
and remote execution binding, and finite collection budget. Queue payloads
select no code and provide no execution authority.

The materializer reuses the collection operation's historical publication
reconstruction and original ranking/structure input validation. It verifies the
whole admitted group, the selected READY claim and complete dispatch source, all
seven published files and the pinned script, exact staged file hashes and
structure/script/profile/namespace/authority bindings. The current resolver's
authority must cover the original reference, action, target, command, plugins,
expiry, stop conditions and resource caps. Sources, paths, files and the claim
are checked again after the callback. These are repeated observations, not an
atomic cross-file/queue snapshot or issuer authentication.

The resulting request uses the original task/graph/node and explicit remote
workdir, never an inferred local-to-remote path. The command declares the task's
resource caps. Its collection plan requires POSCAR, INCAR, KPOINTS, POTCAR,
OUTCAR, vasprun.xml and CONTCAR with sensitive scanning and a bounded transfer.
The existing adapter journals the complete result before submission; accepted
and pending recovery still never rematerializes. Daily use does not acquire
controlled research approval requirements through this path.

TEST-1032 uses current source, synthetic staging identities and fake executors.
This closes the example-only provider gap in TASK-0429, not the MCP execution
entry or independent staging/remote-input verification gap. The application
script remains trusted executable configuration; actual backend compatibility,
software/environment/method checks, hard resource isolation, true computation,
scientific qualification and production promotion remain open. No new MCP tool,
persistent format, remote mutation or authority issuer is introduced.
