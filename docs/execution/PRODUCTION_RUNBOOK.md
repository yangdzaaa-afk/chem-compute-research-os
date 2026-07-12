# Chem Compute Production Runbook

This runbook describes the current operator workflow after `SYS-T0084`.
It is a production-readiness runbook, not a claim that every engine chain is production-ready.

Current promoted internal capabilities:

- evidence ceiling governance: `PROM-SYS-T0084-001`
- real-compute authorization and execution-record workflow: `PROM-SYS-T0084-002`
- authorized smoke evidence classifications: `PROM-SYS-T0084-003`

Current blocked production capabilities:

- VASP, Gaussian, MD, and ML scientific production chains remain blocked by `GAP-009` to `GAP-012`.
- Production storage, queue/replay, CLI/API workflow, reporting, claim release, and final closeout remain blocked by `GAP-003`, `GAP-004`, `GAP-014` to `GAP-016`, and `GAP-019`.
- `authorized_remote_smoke` and `authorized_local_smoke` are operator lifecycle evidence only. They do not certify scientific success, artifact promotion, report publication, or claim release.

## Preconditions

Use the managed B-drive Python unless a task-specific record says otherwise:

```powershell
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py
```

Before any real compute, SSH, SLURM, training, remote transfer, cancellation, cleanup, production database/object/vector write, or queue consumer run, create or update an authorization record under `examples/compute_authorizations/` or `docs/execution/COMPUTE_RUN_REGISTRY.md` with:

- purpose
- operator
- code version or explicit working-tree state
- runner profile and target
- allowed commands or command templates
- resource and walltime budget
- allowed roots and expected artifacts
- stop condition and rollback note
- audit destination

Do not use an installed Chem Compute MCP copy to validate newly changed project behavior. Use current source commands or current-source MCP direct calls recorded in the task evidence.

## Mission Creation

Create a local mission seed:

```powershell
chem-compute mission create `
  --mission-id mission.example `
  --campaign-id campaign.example `
  --task-graph-id task-graph.example `
  --goal "Plan a bounded engineering validation run." `
  --node-refs task-node.example
```

Expected evidence:

- JSON schema `chem_compute.cli.mission_create.v1`
- `status=accepted_local_seed`
- `side_effect_level=P0`
- mission, campaign, and planned task-graph refs
- no runner dispatch, remote submit, state-store write, claim release, or scientific success

Stop conditions:

- missing mission/campaign/task graph refs
- output claims dispatch, remote submit, state-store write, claim release, or scientific success

Rollback:

- discard the local seed payload
- do not register it as product state

## Decision Review

Review an already built research decision package:

```powershell
chem-compute decision review `
  --package '{"research_decision_package_id":"research-decision.example","research_question_ref":"rq.example","context_package_ref":"context.example","candidate_workflow_set_ref":"candidate-set.example","score_matrix_ref":"score.example","selected_workflow_ref":"workflow.example","selected_workflow_type":"vasp_adsorption","method_decision_ref":"method.example","modeling_decision_ref":"modeling.example","parameter_decision_set_refs":["params.example"],"decision_approved_for_taskgraph":true,"execution_approved":false,"final_input_compilation_approved":false}' `
  --task-graph-id task-graph.review.example `
  --campaign-id campaign.review.example
```

Expected evidence:

- JSON schema `chem_compute.cli.decision_review.v1`
- `review_status=taskgraph_preview_ready` or `review_status=blocked`
- task-graph preview only when the decision package is approved for planning
- `execution_approved=false`
- `final_input_compilation_approved=false`

Stop conditions:

- decision package is not approved for task-graph preview
- missing method, modeling, parameter, source, or approval refs
- output includes run handles, remote submit receipts, final domain inputs, accepted claims, scientific conclusions, capability promotion, or final success

Rollback:

- keep the decision package in review
- fix the missing refs or approvals before any execution planning

## Authorization

For real validation, use the existing authorization pattern from `SYS-P019`:

- VASP: `auth.sys-t0078-vasp-validation-20260712.yaml`
- Gaussian: `auth.sys-t0078-gaussian-validation-20260712.yaml`
- MD: `auth.sys-t0078-md-validation-20260712.yaml`
- ML: `auth.sys-t0078-ml-validation-20260712.yaml`

Before side effects:

```powershell
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py examples\compute_authorizations\<authorization-file>.yaml
```

Expected evidence:

- authorization ID and operator
- target runner profile
- allowed actions, roots, command templates, resources, walltime, and artifacts
- stop condition
- audit destination

Stop conditions:

- no authorization record
- command outside the authorization scope
- target, account, resource, path, action, or walltime mismatch
- missing stop condition or audit destination
- secret or credential exposure

Rollback:

- do not run side effects
- update the authorization record or split a new gated task

## Submit

Current public CLI submit is limited to `local.fake` evidence:

```powershell
chem-compute run submit `
  --task-id task.local.fake.example `
  --workdir B:\Chem_Compute\work\local_fake\example `
  --authorization-id auth.local.fake.example
```

Expected evidence:

- JSON schema `chem_compute.cli.run_submit.v1`
- `status=submitted` only for `local.fake`
- run handle with `runner_profile_id=local.fake`
- `runner_submit_performed=true`
- no SSH, SLURM, local subprocess, production store write, artifact promotion, or scientific success

For real remote VASP, Gaussian, or MD validation, use current-source authorized run paths and record the actual tool calls, commands, job IDs, artifacts, resource usage, and outcome in the authorization execution JSONL and `COMPUTE_RUN_REGISTRY.md`.

Stop conditions:

- missing or invalid authorization
- non-local CLI runner profile is requested
- unscoped remote path or command
- scheduler metadata disagrees with the authorization
- final input, POTCAR, artifact promotion, or claim release is implied without its own gate

Rollback:

- for `local.fake`, cancel the fake run handle
- for real remote runs, stop only within the authorization scope; cancellation or cleanup needs its own authorized action when it mutates remote state

## Monitor

For local fake runs:

```powershell
chem-compute run observe `
  --run-id <run_id> `
  --task-id <task_id> `
  --authorization-id <authorization_id>
```

Expected evidence:

- JSON schema `chem_compute.cli.run_observe.v1`
- queue state
- `scientific_success_claimed=false`

For real remote runs, monitor both scheduler state and engine progress files. Record job ID, node, partition, elapsed time, exit code, and progress evidence.

Stop conditions:

- scheduler and engine progress disagree
- walltime or budget is exceeded
- job enters failed, cancelled, timeout, or unknown state
- parser success is being treated as scientific acceptance

Rollback:

- record the failure class
- do not resubmit until recovery policy and authorization allow it

## Logs

For local fake runs:

```powershell
chem-compute run logs `
  --run-id <run_id> `
  --task-id <task_id> `
  --authorization-id <authorization_id>
```

Expected evidence:

- JSON schema `chem_compute.cli.run_logs.v1`
- bounded log chunks
- no remote read unless separately authorized

Stop conditions:

- logs include credentials or secrets
- logs are being used as final scientific evidence without parser and qualification gates

Rollback:

- redact leaked secrets from future records
- rotate credentials outside this runbook if exposure occurs

## Collect

For local fake runs:

```powershell
chem-compute run collect `
  --run-id <run_id> `
  --task-id <task_id> `
  --authorization-id <authorization_id>
```

Expected evidence:

- JSON schema `chem_compute.cli.run_collect.v1`
- artifact refs and roles
- `artifact_store_write_performed=false`

For real remote runs, collection must record:

- source and local destination roots
- file list
- hashes or manifest ID
- scheduler and engine logs
- parser and qualification receipts when available

Stop conditions:

- missing manifest or checksum
- path escapes the authorized roots
- artifact promotion or production store write is requested without a separate gate

Rollback:

- preserve collected raw artifacts
- do not delete remote files unless cancellation or cleanup is explicitly authorized

## Evidence Inspection

Inspect a caller-supplied evidence package:

```powershell
chem-compute artifact inspect --assembly '<evidence-package-json>'
chem-compute provenance trace --assembly '<evidence-package-json>'
chem-compute claim review --binding '<claim-binding-json>'
```

Expected evidence:

- artifact refs, evidence refs, gate refs, and provenance lineage
- claim eligibility ceiling
- `claim_release_performed=false`
- `scientific_success_claimed=false`

Stop conditions:

- evidence package lacks authorization, gate, artifact, or provenance refs
- claim eligibility exceeds evidence class
- negative or rejected-source evidence is ignored

Rollback:

- return the claim to draft or internal review
- require stronger evidence before release

## Report Projection

Preview a report projection from an existing dry-run or bounded run receipt:

```powershell
chem-compute ops projection --receipt '<receipt-json>'
```

Expected evidence:

- report projection with wording ceiling
- allowed and forbidden sections
- source citations when present
- no report publication
- no accepted or externally released scientific conclusion

Stop conditions:

- projection text claims accepted science from dry-run, fixture, or smoke evidence
- report publication or claim release is requested

Rollback:

- discard the projection
- rerun claim review with the correct evidence ceiling

## Recovery And Reentry

Use recovery commands only for review and reentry metadata:

```powershell
chem-compute ops repair-admit --request '<repair-admission-json>'
chem-compute ops repair-verify --request '<repair-attempt-json>'
chem-compute ops repair-reenter --request '<reentry-decision-json>'
```

Expected evidence:

- repair admission, attempt, validation evidence ref, and reentry decision
- `side_effects_performed=false`
- `mainline_reentry_performed=false`

Stop conditions:

- requested repair runs commands, mutates files, restarts jobs, or changes mainline state without a separate authorized task
- recovery plan exceeds the evidence or authorization ceiling

Rollback:

- keep the failed attempt recorded
- open a separate gated task for retry, remote cleanup, checkpoint mutation, or production state change

## Cancel And Shutdown

For local fake runs:

```powershell
chem-compute run cancel `
  --run-id <run_id> `
  --task-id <task_id> `
  --authorization-id <authorization_id> `
  --reason "operator shutdown"
```

Expected evidence:

- JSON schema `chem_compute.cli.run_cancel.v1`
- `cancellation_accepted=true`
- queue state `cancelled`
- `remote_mutation_performed=false`

For real remote runs, cancellation is a side effect. It must have explicit authorization covering the job ID, target, command, and stop condition before the cancel command runs.

Stop conditions:

- cancellation would affect another user's job
- cancellation target is not the authorized run ID or job ID
- cleanup would delete artifacts needed for evidence

Rollback:

- record the cancellation command, scheduler response, and remaining artifacts
- preserve logs and manifests
- do not remove scratch or shared files unless separately authorized

## Closeout

A runbook-supported task can close only when all applicable records exist:

- queue task claim and completion fields
- authorization record before side effects
- execution JSONL or compute-run registry row after side effects
- artifact manifest and hashes when artifacts are collected
- parser and qualification receipts when parsing or gates run
- evidence level and claim eligibility ceiling
- stop condition result
- rollback or recovery note
- validation command result

Before commit:

```powershell
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_text_files.py docs\execution\PRODUCTION_RUNBOOK.md
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py
git diff --check
```

Do not close `SYS-P020` until `SYS-T0086` verifies the final system-completion plan and queue state.
