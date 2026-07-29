# Task Readiness Report

task_id: PROM-T0033
task_title: Qualify Gaussian input, checkpoint, and recovery package
requested_change: Productionize `formchk`, `chkchk`, `newzmat`, and `cubegen` as one decision-bound Gaussian checkpoint-postprocess capability with four formal node types, exact artifact/resource/authorization bindings, shared RunnerPort handoff, and a thin MCP projection.
task_type: L2_capability_slice under the existing Gaussian scientific-default gate; no real compute or infrastructure action is admitted.
batch_mode: single task; `PROM-T0034` public evidence contract, `PROM-T0035` real compute, and `PROM-T0036` promotion are independent hard boundaries and are excluded.
affected_packages: `chem_compute_gaussian`, `chem_compute_core` for the additive engine-neutral `immutable_execution_staging` ref type while retaining `immutable_vasp_staging`, and `tools/mcp` as a non-authoritative projection.
candidate_capability: `capability.gaussian.checkpoint_postprocess`
required_upstream_capabilities:
- `PROM-T0020` final-input approval: candidate decision/structure/method bindings only.
- `PROM-T0024` shared SSH/Slurm runner transport: bounded internal use; no runner call occurs in acceptance except through a fake `RunnerPort`.
- `PROM-T0028` storage adapters: reference boundary only; no store write occurs in this task.
dependency_gate: PASS for source contract composition using `DomainRef`, `TaskNodeCreateRequest`, `ExecutionPackage`, `RunnerSubmitRequest`, `RemoteExecutionBindingV1`, Core submission manifests/readbacks, `ComputeAuthorization`, and the existing Gaussian final-input/resource contracts. The only shared-contract change is the additive engine-neutral immutable staging ref type with preserved VASP compatibility. FAIL for local Gaussian installation, direct SSH/subprocess execution, installed MCP mutation, real scheduler use, durable production evidence, or capability promotion.
closure_gate: Before this task, the four Gaussian utilities exist only as developer MCP wrappers and no formal capability/node contract binds decisions, artifact digests, resources, authorization, runner profile, remote namespace, command manifest, expected outputs, or qualification ceiling. Expected after, each utility produces one immutable, validated task node and shared-runner request; any missing or mismatched binding fails before `RunnerPort.submit`.
mock_dry_run_debt_gate: PASS with declared debt. Source fixtures and a fake runner may prove contract integrity and no-bypass behavior only. Utility binaries, SSH/Slurm, collected bytes, parser/scientific evidence, and repeated real execution remain unvalidated until `PROM-T0035`.
mainline_eligible: yes; it replaces direct developer-tool-only postprocessing with the first product-level checkpoint/recovery node contract required by `GAP-010` and `PROM-T0033`.
allowed_action_mode: implementation_allowed for source, tests, fixtures, current-source MCP projection, and required registries/ledgers only.
closure_level_before: MCP developer wrappers plus prior authorized Gaussian smoke/checkpoint existence evidence; no product node capability.
closure_level_after_expected: L4 dry-run integration validated / candidate for exact-bound Gaussian postprocess planning and fake-runner handoff only.
closed_loop_distance_effect: makes checkpoint validation, formatted-checkpoint generation, geometry extraction, and cube generation schedulable product nodes while retaining authorization, artifact, parser, science, claim, and promotion separation.
required_validation:
- Focused RED/GREEN Gaussian postprocess contract and fake-runner tests.
- Current-source MCP projection and direct-runner-bypass audit tests.
- Queue-required Gaussian plus core selector, touched Ruff/format/compile checks, structured/text checks, repository contracts, and `git diff --check`.
promotion_target: none; `PROM-T0036` remains the only promotion decision.
rollback_plan: remove the candidate capability/module/MCP projection and restore `PROM-T0033` to available while preserving tests and failure evidence; do not restore a product path that directly calls SSH or local Gaussian binaries.
remaining_risks: no local Gaussian binaries are installed; remote utilities are known only from the existing `yzw-cluster` audit; no real command, generated artifact, durable evidence package, scientific qualification, or dependable-upstream use is proven here.

## Execution Checklist

| Action | Completion standard | Verification method | Status |
|---|---|---|---|
| Claim `PROM-T0033` and preserve hard gates | Queue JSON/Markdown and registry identify one active claim and exclude `PROM-T0034/35/36` | structured/text checks | completed |
| Add formal postprocess capability and four node types | all nodes bind decisions, route, checkpoint/resource refs, artifact digest, outputs, authorization, and runner profile | focused model tests | completed |
| Add shared-runner-only dispatch | one audited production function owns `RunnerPort.submit`; no subprocess/SSH calls in product package or formal MCP handler | fake-runner and AST audit tests | completed |
| Add thin MCP projection | MCP builds/returns the product package and cannot execute a formal node directly | current-source MCP tests | completed |
| Close task records | capability/interface/component/reuse/evidence records match actual validation and retain candidate ceiling | structured/text/repository checks | completed |

## Acceptance Record

Status: completed in `INIT-0357` / `TEST-0760` at `L4 dry_run_integration_validated` / `candidate`. Four exact-bound node types, content-addressed command/checkpoint/resource/attempt contracts, explicit finite output-storage budgets, trusted staging readback binding, non-caller-controlled dispatch-time authorization revalidation, shared-runner handoff, strict MCP projection, and direct-utility separation passed current-source tests. The required Gaussian package passed `70`; the focused postprocess/Core/MCP/audit set passed `62`. The combined Gaussian+Core probe produced `1046 passed, 2 skipped, 19 failed`; two task-local failures were closed by fixture indexing and queue closeout, while 17 untouched workstation/history/optional-dependency/VASP/structure baselines remain outside this task. No Gaussian utility, local process, installed MCP, SSH/Slurm, remote write, durable store, scientific result, claim, or promotion evidence was produced. `PROM-T0034` is released only for evidence-package implementation; `PROM-T0035/36` remain separately gated.
