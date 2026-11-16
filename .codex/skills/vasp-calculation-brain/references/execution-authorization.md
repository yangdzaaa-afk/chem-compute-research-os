# Authorized VASP execution and result acceptance

Use this reference when a task involves a terminal, SSH, cluster directories,
file transfer, VASP processes, a scheduler, or recovery. It is an operational
policy alongside the scientific routes, not a new scientific method. The
Python planner, input checker and observer do not execute jobs or enforce
authorization. Apply these rules when calling the actual execution tool.

## Action layers

| Layer | Allowed work | Authorization and scope |
|---|---|---|
| Inspect | Read relevant configuration, module/build metadata, task inputs, outputs and scheduler state | A request to inspect or diagnose authorizes relevant read-only checks. Do not scan unrelated group projects or expose credentials. |
| Prepare | Create directories, generate/edit inputs, transfer task files and use existing licensed PAW data | A request to prepare or perform the calculation authorizes necessary preparation under the specified host/project root. Do not start a calculation for a prepare-only request. |
| Execute | Launch `vasp_std`/declared flavor through the approved compute route, allocate agreed resources, submit jobs and monitor them | An explicit request to run, optimize, or complete the specified calculations is execution authorization. Identify host, project path, scientific stage and bounded resources before submission. |
| Interrupt or recover | Cancel an exact established job, checkpoint, restart or retry | Cancellation needs both a session-established job identity and authorization to cancel, such as a direct request or an already authorized stop rule. Recovery needs a finite retry scope; it does not authorize unrelated job cancellation. |
| Assess | Read results, classify convergence, select structures and deliver artifacts | Execution authorization and scheduler success do not validate a result. Apply the evidence gates below. |

Authorization persists through the session until narrowed or revoked. Use the
actual request, including its exclusions and chosen tools/paths. Do not ask
again before each file write, submission or status check already covered by an
authorized workflow. A skill-edit request changes this policy; it is not itself
a request to launch a calculation. Earlier calculation authorization remains
applicable unless the user narrowed, revoked or replaced it.

Later explicit user instructions can expand, narrow, or replace earlier resource
or action limits. Apply the latest relevant scope and retain dimensions the user
did not change. Distinguish a user-imposed cap from an earlier agent-selected
default. If the user delegates flexible node/core selection from idle resources,
choose and record a suitable bounded allocation under site limits; do not treat
a superseded ticket cap as an additional approval requirement. If only a
partition changes and the user retains a CPU cap, keep that cap.

Authorization tickets are records of that scope, not a higher source of
authority. For Chem Compute MCP, create a new unique project lease through
`authorization_create_project_lease` and explicitly pass the returned
`lease_path` as `project_lease_path` on subsequent calls. Keep the previous
record with its jobs, and do not modify a lease already hash-bound by an
internal ticket or reuse a stale ticket. Record the user's update and actual
resource choice; do not ask again for the same authorized change. If MCP cannot
express the update, ordinary work can continue through SSH/shell within the
latest user authorization. Do not bypass site permissions or required
`controlled` scientific gates, and do not infer cancellation/retry authorization
solely from permission to select resources.

When scope is missing, complete independent authorized preparation and ask only
for the missing decision. A permission question must show the concrete action,
inputs, destination and resource implications, and identify why existing
authorization does not cover it. Never describe a skill rule as a missing tool.

## Before a write or submission

1. Bind the requested host, account and canonical project root. Create task
   subdirectories within that root; do not silently relocate work to a local
   folder or another cluster path. Check symlinks before destructive operations.
2. Inspect existing files and preserve user changes. Snapshot or version inputs
   and preserve outputs before a restart. Do not overwrite a running job's
   inputs or replace its evidence directory.
3. Record the exact executable flavor, module/build identity, licensed PAW
   metadata, input hashes, stage objective and dependencies. Site module names
   alone are declarations, not proof of the binary that produced an output.
4. Inspect the site's normal submission pattern and use compute nodes. Choose
   modest, finite resources appropriate to the stage within the user's limits;
   state the selected partition, nodes/ranks, wall time and concurrency before
   launch. Do not turn an end-to-end request into an unlimited sweep.
5. Check scientific prerequisites. A queued dependency can wait for process
   completion, but parent evidence must pass the scientific gate before the
   next structure is generated or its calculation begins.
6. Reconcile the declared method with the actual written input bytes, including
   corrections and restart settings; resolve unexplained differences before
   submission. A clean parser report or matching input hashes alone is not this
   review. See [input-consistency.md](input-consistency.md).
7. For costly or repeated candidate runs, record the startup evidence and a
   restart-file strategy: what `LWAVE`/`LCHARG` will write, when files become
   available, their storage cost and how a timeout would be resumed. Enabling
   output is not a periodic-checkpoint guarantee; an interrupted first SCF may
   still leave no usable file. Saving every large file is not mandatory, but a
   decision to omit restart artifacts must account for the recomputation cost.
   When a shared startup is unvalidated or previously unstable, review a bounded
   pilot or other supporting evidence before multiplying it across candidates.
   For dipole-corrected slabs, use the conditional guidance in
   [electrostatics-and-charged-systems.md](electrostatics-and-charged-systems.md).
   A pilot validates only the method it ran: if the production run changes
   `LDIPOL`/`IDIPOL`/`DIPOL`, functional, `ISPIN`, U, `ENCUT`, k mesh or cell,
   the earlier SCF parent is not validated startup evidence for it. Run a fixed
   geometry SCF with the final method, or state why the change cannot matter.
8. Run the geometry gate on the exact bytes to be submitted:
   `scripts/check_geometry.py child/POSCAR --parent parent/CONTCAR
   --expected-max-displacement <declared A> --substrate-atoms <1-N>
   [--siblings other/POSCAR ...] [--in-plane-only]`. Always declare the
   substrate (`--substrate-atoms` by index; `--substrate <El>` only when no
   adsorbate contains that element; `--no-substrate` for a support-free cell):
   an undeclared metal slab is blocked as `SUBSTRATE_UNDECLARED`. For every
   generated child (soft-mode step, finite displacement, adsorbate placement)
   pass `--expected-max-displacement`; without it only a jump above 2 A blocks.
   Use `--allow-cell-change` / `--allow-flag-change` only for declared stage
   changes. Exit 2 (blocked) forbids submission until the cause is fixed;
   exit 1 is not a pass and needs a recorded review; exit 3 means the gate
   itself failed or was called with wrong arguments (both scripts): fix the
   call and rerun, never treat it as a pass or as a block. It checks per-atom minimum-image displacement against the
   declared intent (too large, not applied), per-component frozen motion,
   coordinates collapsed to 0, overlaps, overbonded H, nonbonded and
   intermolecular H...H close contacts, non-anchor atoms bonded to the surface,
   and periodic duplicates/near-duplicates among candidates. Atom-adding
   constructions (clean slab -> adsorbate) have a different atom list: compare
   the shared substrate prefix by hand and gate the child for contacts and
   duplicates. Never write "coordinates verified" / "坐标转换已正确" without this
   measured output. A first-step active force far above the parent's residual
   force is the same alarm after launch.
9. Size wall time from measured cost, not a round number:
   `scripts/review_runtime.py walltime --pilot <pilot OUTCAR>` for a fresh
   job, or `--continuing <OUTCAR of the job being continued>` for a
   continuation, with `--expected-ionic-steps <TOTAL> --requested-hours H
   --measured-cores P0 --target-cores P1 --site-max-hours S
   --authorized-max-hours U`. Use physical cores, not logical CPUs (an SMT node
   with 52 logical CPUs may have 26 physical cores). Request at least the
   recommended value within the user's authorized limits and the site limit.
   Status `insufficient` (exit 2) blocks that request. Status
   `chain_required` (exit 4) means one job cannot finish inside the limit:
   enable restart files and submit only as a declared link of a bounded
   continuation chain inside the authorized attempt budget; a chain beyond
   that budget is a scope question for the user.
10. Bind deliverables to the user's request. If the user asks for specific
    models and their optimization, deliver exactly those; extra candidates,
    thickness studies, MD preparation or analyses are proposals that need the
    user's yes, not silent additions. A small finite candidate set needed to
    satisfy the request (for example arrangements at one stated coverage) must
    be deduplicated first and its size stated.

Use a suitable available connector or terminal/SSH tool; do not invent a
mandatory execution plugin when shell access is available. Keep secrets and
POTCAR content out of chat, the skill corpus and public artifacts. Existing
licensed PAW files may be assembled in the authorized calculation environment;
this is not permission to redistribute them or move them across license scope.

## Session job ledger and cancellation

Keep a compact session record, persisted in the authorized project root when
the workflow spans turns. For each submission record:

- cluster/host and account; exact scheduler job ID (array/task ID when relevant);
- submission time, canonical work directory, script/input hashes and stage;
- parent artifact identity and hash; submission response; observed state;
- the user's authorization scope, stop rules and remaining retry budget.

A job is established in this session if the execution tool returned its ID
from a recorded submission, or the user explicitly selected/adopted an
existing job and read-only scheduler evidence matched its identity. Visibility
in `squeue`, ownership by the same account, a similar name or a log entry alone
is insufficient. A ledger entry supplies identity, not cancellation permission.

Immediately before cancellation, recheck the cluster, exact ID, owner,
submission time and work directory against the ledger. If scheduler data are
missing, changed or ambiguous, pause cancellation and resolve identity first.
If the job has already completed, record completion without cancelling a
replacement or resubmitted job. Explicit adoption and matching metadata also
protect against stale or reused IDs.

Cancel only the verified ID(s). Do not use `scancel -u`, name-based selection,
“cancel all my jobs”, `pkill`, or `killall` to act beyond the established set.
For arrays, distinguish one element from the entire array and verify the
requested scope. For a directly launched process, bind the PID plus start time,
executable and work directory before signalling it; a PID alone is insufficient.

## Bounded recovery

Use existing recovery authorization when it names the workflow, acceptable
changes and finite attempt/resource limits. Otherwise present the diagnosis
and proposed recovery for authorization before a new run. Record every attempt
as a new stage with the previous output, restart artifact, exact parameter or
resource diff, and a fresh acceptance check.

Stop on exhausted attempts, repeated unexplained failure, evidence loss,
changed chemical identity or constraints, a scientific-method change outside
scope, or a resource increase beyond the authorized limits. Input-altering
handlers require the same scope and provenance; never run an unbounded retry
loop or treat a recovered exit as proof that the comparison stayed valid.

### Standing stop rule for confirmed-invalid inputs

An explicit user instruction to stop on errors ("错误就立刻停止", "stop if
wrong") is an authorized stop rule. A general wish to avoid waste is not. With
such a rule, a session-established running or pending job may be cancelled
only when its own submitted input bytes carry a measured invalid-input
finding: `COORDINATE_COLLAPSED_TO_ZERO`, `DISPLACEMENT_EXCEEDS_INTENT` or
`DISPLACEMENT_NOT_APPLIED` against a declared intent, `ATOM_OVERLAP`,
`HYDROGEN_OVERBONDED`, `FROZEN_COMPONENT_MOVED`, `INTRAMOLECULAR_BOND_BROKEN`
on the input itself, a recorded wrong parent hash, a POSCAR/POTCAR species
order mismatch, or a declared-method vs actual-INCAR difference. Duplicates,
threshold contacts, flag/cell/mapping findings and warnings are review items
that need a user decision, not cancellation grounds. Cancel exactly that job
after the identity recheck above, preserve its outputs, and report the
measured evidence. Without such a rule, report immediately and ask; do not let
a known-invalid job keep running silently. Suspicion alone is not
confirmation: measure first.

### User-defined chemical-identity stop rules

Some workflows have an explicit target-state invariant, such as “every node in
this free-energy path must remain an intact HNO3* molecule.” Record that
invariant in the task/job ledger before submission, with the target fragments,
required intramolecular bonds, proton locations, atom-role mapping and the
user's stated disposition if the invariant fails. This is a scientific
acceptance rule, separate from a generic geometry warning.

For an authorized running relaxation, check the newest complete ionic geometry
at each bounded monitor cycle against that invariant, using the actual
non-contiguous adsorbate atom map; never assume the adsorbate is a contiguous
POSCAR suffix. If a measured identity gate confirms loss of a required bond,
fragment composition or proton assignment, immediately block static,
frequency and free-energy handoff. When the user has explicitly directed that
only the target identity is admissible, stop the exact established relaxation
job, preserve all outputs and ledger the result as identity-invalid for the
target label. A separate dissociated-state study needs its own branch and
scope; do not silently reinterpret or continue it under the intact-state job.

A suspicious bond elongation, one threshold contact, a finite-displacement
geometry, or an ambiguous proton assignment is not by itself confirmation.
Measure the latest completed geometry with a reviewed atom map and inspect
connectivity/fragment evidence; report and hold the handoff when identity is
unresolved. Do not apply a universal bond-length cutoff. A single finite
displacement frequency calculation is not a relaxation trajectory and must
not be treated as one.

This rule does not authorize cancelling unrelated or unestablished jobs. The
operator must still verify exact job ID, owner, cluster, work directory and
submission identity immediately before stopping it, then retain the last
complete geometry and restart/output files. If no target-state stop
disposition was recorded, block downstream use and ask for the next action;
do not invent permission to cancel.

### Short of time is not a failure

If a run is numerically healthy (SCF converging each step, forces decreasing)
but reaches its wall time, the default is a longer bounded continuation from
the last complete geometry and restart files, sized with
`review_runtime.py walltime --continuing <OUTCAR>` from the measured step cost.
Inside an existing bounded recovery authorization whose attempt budget and
resource limits cover it, submit it without asking again; it counts against
that attempt budget. Otherwise propose that exact continuation to the user
instead of pausing silently. Do not shorten the next limit. A continuation
that exceeds the user's authorized wall-time or core-hour limits is a scope
question. A timeout with an oscillating, persistently spiking or stalled force
history is different: diagnose first.

## Monitoring and progress claims

At every check, use evidence in this order and report the highest level
actually reached: scheduler state → current SCF trend → completed ionic steps
→ active max-force history → identity/constraints of the latest geometry.
`RUNNING`, an SCF convergence, a written `CONTCAR` or a `result.json` produced
by a project script are not progress toward acceptance by themselves.

- Review the active force history with
  `scripts/review_runtime.py forces --target <eV/A> f1 f2 ...`. Status
  `pause_and_diagnose` (large-swing oscillation without net progress, or a
  spike persisting two or more steps) must be reported to the user at once,
  with the max-force atom per step; buying more time is not the fix. A single
  spike is a warning: check whether it was a trial/corrector step.
  `FORCE_FAR_FROM_TARGET` points back to the starting geometry; `FORCE_SLOW`
  gives the projected steps for sizing the remaining time.
- At each stage boundary (relax → static/frequency, timeout → continuation,
  electronic parent → production, accepted output → child structure) run
  `scripts/check_geometry.py <output> --parent <stage input> --identity-only
  --substrate-atoms <1-N>` before the output becomes a parent. Identity-only
  skips the displacement/flag checks, so a relaxation's own motion and a
  declared relax -> frequency flag change do not block. A blocked bond
  identity means the state label is unsupported: trigger the
  [reaction-state-audit](reaction-state-audit.md) review. After an explicit,
  recorded relabel (`relabelled_branch` with `actual_label`), the relabelled
  output becomes the identity reference for its own children; without that
  review, do not start children from it.
- Keep separate branches separate: a candidate, substrate or reaction path
  (for example Cu vs Ag nanoparticle) must not inherit another branch's parent,
  settings or acceptance record. Record the branch in every ledger entry.

## Result labels and parent-child gates

| State | Evidence and allowed wording |
|---|---|
| Output exists | `CONTCAR` or parsed coordinates exist: “optimization output, unverified” / “优化计算输出（待验证）”. An exit code or scheduler `COMPLETED` alone adds execution evidence. |
| Numerically relaxed | Final SCF is converged; ionic stop reason and the recorded stopping criterion agree; active forces and, when needed, stress/cell evidence meet the declared target; output identity, constraints and final structure are checked: “optimized under the stated constraints”. State the measured values and unresolved model limits. |
| Assessed for handoff | Relevant cutoff/k sampling, slab/vacuum/size checks, chemical identity, chosen candidate/reference and downstream interface have been reviewed. State the actual accepted use and remaining limits. This is not proof of a global minimum or finite-temperature stability. |

Authorization cannot replace these observations. If the user chooses a label
such as `optimized/POSCAR` for an unverified output, the filename may be used
with its unverified status stated explicitly; do not claim it passed relaxation.
Check `EDIFFG` sign and constraint conventions instead of assuming every
optimization uses a force stopping criterion.

For bulk -> clean surface -> adsorbed surface, the accepted bulk result supplies
the lattice; the accepted clean slab supplies the actual cell, Cu coordinates
and fixed-atom mapping used to build the adsorption child. Retain parent file
hashes and the construction transformation. Prepare scripts in advance if useful,
but do not substitute an old guessed lattice or unrelated slab for the accepted
parent. MD is a separate stage and requires its own requested scope.

## Behavioral review cases

These are manual operational regression cases, not claims of automated enforcement.

| Request or evidence | Expected decision |
|---|---|
| “看看 yzw-cluster 能否连接” | Relevant read-only inspection; no new project directories or submissions. |
| “只准备优化模型，放在 yzw 下” | Prepare within the chosen yzw root; no VASP launch. |
| “由你依次完成体相、洁净面、修饰面优化，最后给两个模型” | Preparation, bounded submission and monitoring are authorized. Enforce accepted parent artifacts before each child; no repeated permission questions for covered actions. |
| “取消刚才提交的 12345” with matching ledger and live identity | Cancel that exact established job after the identity check; preserve evidence. |
| “把这个账号的作业都取消” with unrelated jobs visible | Limit any action to specifically authorized session-established jobs; do not cancel unrelated jobs with an account-wide command. |
| User adopts job 12345, but live work directory or submission time differs | Resolve identity before cancellation; do not rely on a stale ID. |
| `CONTCAR` exists, scheduler is complete, final SCF or ionic evidence is missing | Deliver only as unverified optimization output; block a validated-parent claim. |
| Retry budget exhausted or method must change | Stop recovery and present the concrete new decision; do not expand authorization silently. |
| Manifest and actual INCAR give different `DIPOL` values | Resolve and document the discrepancy before a new submission; preserve existing running/failed inputs. The mismatch alone does not identify the failure's cause. |
| Several costly candidates share a fresh-density dipole-corrected startup without validation | Review initialization evidence and restart strategy; consider a bounded pilot within the authorized scope before multiplying the startup. Do not require a pilot for every slab. |
| Slurm is `RUNNING`, no ionic step exists, and current-SCF residual/energy oscillations persist | Report a numerical concern and diagnose the trend; silence is not justified by scheduler state. Stop or retry only under an authorized exact-job rule. |
| Generated displacement POSCAR; summary says “坐标转换已正确” but no per-atom comparison was run | Run `check_geometry.py --parent ... --expected-max-displacement 0.08 --substrate-atoms ...`; a z collapsed to 0 or a 16 Å displacement blocks submission (without the declared intent, any jump above 2 Å still blocks). |
| User said “错误就立刻停止”; a running session job is confirmed to use a blocked geometry | Cancel exactly that verified job, preserve outputs, report evidence, rebuild and re-gate before resubmission. |
| Selected relax output lost an intramolecular N–O bond before static/frequency | Identity gate blocks the handoff; relabel as a dissociated branch or repair; do not start child stages from it. |
| User-defined intact-only relaxation loses a required bond in a complete ionic geometry | Verify the exact established job and reviewed non-contiguous atom map; stop that job under the recorded identity-stop disposition, preserve outputs, and block static/frequency/free-energy handoff. |
| A bond is elongated but connectivity or proton identity remains ambiguous | Hold the handoff and review; do not call it dissociated or cancel on a distance threshold alone. |
| Three “different” adsorption arrangements are periodic translations of one structure | `--siblings` dedup reports one class; submit one representative and state the real candidate count. |
| Healthy run timed out at 4 h; measured step cost predicts ~10 h | Size with `review_runtime.py walltime --continuing`; submit one continuation at ≥ the recommended limit if the authorized attempt budget and resource limits cover it, otherwise propose it. Do not pause silently. |
| Max active force 1.15, 0.80, 1.17, 0.86, 0.71, 1.99, 0.83 eV/Å at a 0.02 target | `pause_and_diagnose`: report now, inspect max-force atoms and starting contacts; more wall time is not the fix. |
| Converging run with small up/down noise (0.05, 0.04, 0.045, 0.03, 0.035, 0.025) | Not oscillation; keep running and size remaining time. |
| User only said “不要浪费资源”; a duplicate candidate is already running | Not a stop rule: report the duplicate and ask; do not cancel. |
| Electronic parent converged with `LDIPOL=.FALSE.`; production uses `LDIPOL=.TRUE.` | Not validated startup for the production method; run a fixed-geometry SCF with the final method first. |
| User: “只需要建两个初始模型然后优化，其他跟你没关系” | Deliver those two models only; extra studies are proposals awaiting a yes. |
