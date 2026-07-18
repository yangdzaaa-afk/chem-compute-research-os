# Task Readiness Report

task_id: PROM-T0029
task_title: Authorize and materialize final VASP inputs
requested_change: Replace the VASP preview-only materialization boundary with an explicit-decision, ticket-gated local materialization path for POSCAR, INCAR, KPOINTS, and POTCAR.manifest.json.
task_type: L2_capability_slice with a scientific-default and filesystem-authorization hard boundary
batch_mode: single task; batching stops at the scientific-default and authorization boundaries
batch_goal: Consume caller-provided research, structure, method, parameter, POTCAR, final-input-approval, reference-state, and compute-authorization evidence without selecting scientific values or dispatching a runner.
internal_checkpoints:
  - Add a RED contract for missing or mismatched decisions, structure evidence, POTCAR policy, final-input approval, and authorization.
  - Implement deterministic byte rendering and atomic materialization inside the declared workdir only after every gate passes.
  - Add regression coverage for refusal, path escape, direct runner bypass, and successful bounded local materialization with explicit inputs.
  - Run the queue-required VASP plus core focused selectors and repository contract checks.
affected_packages: chem_compute_vasp, chem_compute_core
candidate_capabilities: capability.vasp.final_input_materialization
required_upstream_capabilities:
  - capability.campaign.research_decision_task_graph: internal compiler/admission contract from PROM-T0016; usable only for explicit decision refs.
  - capability.structure.scientific_validation_gates: candidate structure/method/reference gates from PROM-T0018 and PROM-T0019.
  - capability.core.final_input_approval: candidate contract from PROM-T0020; it remains side-effect-free and must be revalidated by the VASP consumer.
  - capability.runner.ssh_slurm_transport: bounded internal transport from PROM-T0024; this task must not call it or bypass it.
  - capability.storage.adapters_internal: bounded exact-profile adapters from PROM-T0028; persistence is deferred to PROM-T0030 and later evidence work.
downstream_consumers: PROM-T0030 and later VASP qualification tasks may consume only the materialization receipt and exact file hashes under their own gates.
dependency_gate: pass for explicit decision/structure/final-approval contracts and the shared runner boundary; fail for scientific authority, shared durable storage, real VASP qualification, and production promotion.
closure_gate: before=fixture_validated_only preview/dry_run; after=authorized local filesystem materialization with deterministic file hashes and no runner dispatch; scientific qualification and durable evidence remain closed.
mock_dry_run_debt_gate: preview fixtures remain regression support; POTCAR content is never selected or copied, shared storage is not assumed, and no dry-run result may be promoted as scientific success.
mainline_eligible: yes; replaces a preview-only edge with a real, observable, fail-closed materialization edge while preserving explicit scientific decision ownership.
allowed_action_mode: implementation_allowed for local code/tests; integration_allowed only for an explicitly authorized local materialization fixture; no remote or scheduler action.
closure_level_before: L2 contract_validated / fixture_validated_only
closure_level_after_expected: L3 authorized_local_materialization_validated / candidate
closed_loop_distance_effect: removes the preview-to-final-input gap for bounded local bytes; does not close runner qualification, result evidence, persistence, science, claims, or production readiness.
required_validation: B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests packages\chem_compute_core\tests -q; touched Ruff; compile; repository contracts; structured/text checks; git diff --check.
batch_closeout_validation: queue JSON/Markdown consistency, VASP/core focused selector, touched Ruff/compile, repository contracts, and clean scoped commit.
promotion_target: candidate internal downstream use for PROM-T0030 only; no scientific or production promotion.
ledger_updates: execution queue claim/completion fields; TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, and affected interface/component entries; authorization YAML/execution JSONL and COMPUTE_RUN_REGISTRY record the bounded local write; no claim-release or scientific-production record.
checkpoint_rollback_or_split_rule: stop and split if a scientific default, public contract beyond the designed materializer, real VASP/SSH/SLURM call, shared storage write, dependency adoption, or capability promotion is required.
stop_conditions: missing or unapproved ResearchDecisionPackage/MethodDecision/ModelingDecision/ParameterDecisionSet; missing structure/reference gates; missing POTCAR policy or license evidence; expired or mismatched authorization; workdir escape; any runner/network/remote/store side effect; any attempt to infer scientific values.

completion:
  status: completed
  implementation_commit: b9dc349da953afa0bc051192eea887b027ee0e19
  closeout_record: INIT-0316 / TEST-0717
  delivered:
    - ticket-backed local authorization gate using the shared authorization validator
    - final-input approval and four structure-gate binding revalidation through the VASP consumer
    - POTCAR policy manifest shape/reference/content-boundary validation without POTCAR content access
    - fresh-namespace path checks and staging-directory atomic rename with byte/hash readback
    - VASP materialization receipt and core MaterializedInputBundle projection with runner dispatch denied
  authorized_local_run: run.prom-t0029.vasp-local-materialization-20260718-v2
  authorized_workdir: B:\Chem_Compute\work\PROM-T0029-vasp-local-materialization-20260718-v2
  preliminary_local_run: run.prom-t0029.vasp-local-materialization-20260718 (temporally invalid; preserved, not final acceptance)
  final_preflight_sha256: e6a8335fefcc3b722a8cefdf780265ab690b7b7f4c1b6125437ac981aa708b37
  final_authorization_sha256: 40400609cb3a7e65609a56fdc9e6249be169ec08ef71adfc772d331f2ca72095
  evidence_ceiling: authorized_local_materialization_only; no VASP execution, scientific qualification, claim release, or capability promotion
  remaining_blockers:
    - durable product evidence package and artifact/provenance persistence remain PROM-T0030 scope
    - authorized VASP scheduler qualification remains PROM-T0031 scope
    - VASP production-chain promotion remains PROM-T0032 scope
