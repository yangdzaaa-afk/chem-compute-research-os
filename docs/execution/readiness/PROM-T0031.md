# Task Readiness Report

task_id: PROM-T0031
task_title: Run authorized VASP qualification on idle resources
requested_change: Execute one fresh, bounded Si VASP reproduction through the current-source shared SSH/Slurm runner, reconcile checksum receipts with authorized byte transfer, parse the actual outputs, and persist the resulting artifact, provenance, and evidence package under one task-specific authorization.
task_type: L3_real_compute_or_infra under the real-compute and remote-mutation hard gate
batch_mode: single task; PROM-T0032 is split because capability promotion is an independent hard gate
batch_goal: Replace the synthetic VASP product-evidence edge with one fresh scheduler-backed result whose input, runner, parser, reference-state, convergence, artifact, provenance, and evidence records are all inspectable without implying claim release or production readiness.
internal_checkpoints:
  - Bind one explicit SYS-T0079 Si reproduction method and POTCAR hash/size source without reading POTCAR content into logs or stores.
  - Run two byte-identical no-side-effect preflights over the exact source commit, tickets, profile, namespaces, commands, budgets, and planned payloads.
  - Materialize the four safe VASP input files locally and stage the actual licensed POTCAR only through the authorized source-backed transfer operation.
  - Submit, poll, read logs, checksum declared artifacts, and retain owned-job cancellation through SshSlurmRunner.
  - Transfer the exact checksum-bound result bytes through the current repository source tool, parse them, and build the PROM-T0030 VASP product evidence contract.
  - Persist and immediately read back ten artifacts plus provenance and evidence documents through existing ops stores, then perform an independent structured audit.
affected_packages: existing chem_compute_vasp, chem_compute_core, and chem_compute_ops contracts are consumed; no new engine runner, transfer layer, or store is introduced
candidate_capabilities: capability.vasp.product_evidence_package with authorized-real-compute evidence; no capability promotion in this task
required_upstream_capabilities:
  - capability.vasp.final_input_materialization: candidate local four-file materialization contract; this run creates a fresh Si receipt and stages POTCAR separately under the real-compute ticket.
  - capability.vasp.product_evidence_package: PROM-T0030 candidate v1 qualification contract.
  - capability.runner.ssh_slurm_transport: PROM-T0024 promoted-internal submit, poll, logs, checksum collection, and owned cancellation only.
  - capability.production.artifact_store, capability.production.provenance_store, capability.production.evidence_store: existing task-scoped local durable adapters; no shared-production authority is inferred.
dependency_gate: pass for a bounded authorized qualification using the exact current-source contracts and yzw-cluster.slurm profile; byte staging and transfer remain explicitly authorized operator/developer-tool operations rather than RunnerPort capabilities.
closure_gate: before=only a synthetic VASP product-evidence package and historical smoke exist; after=one fresh real scheduler run either provides a complete internal-review candidate package or preserves an explicit evidence-backed blocker. Production promotion remains closed until PROM-T0032.
mock_dry_run_debt_gate: deterministic preflight is admission evidence only. Acceptance requires a fresh job ID, scheduler accounting, actual output bytes, parser outcome, qualification outcome, and durable readbacks. Historical SYS-T0079 evidence cannot be relabeled as the new run.
mainline_eligible: yes; this is the shortest remaining real edge between the completed VASP input/evidence contracts and the separate promotion review.
allowed_action_mode: integration_allowed under the checked-in authorization only; local B-drive writes, source-backed stage/collect, one SSH/Slurm VASP job, owned-job cancellation on failure, and exact temporary archive cleanup are allowed within the declared namespaces.
closure_level_before: L4 contract/integration_validated product-evidence candidate
closure_level_after_expected: L6 authorized_external_or_hpc qualification evidence candidate, or an explicit preserved blocker
closed_loop_distance_effect: replaces synthetic scheduler/parser/artifact inputs with one fresh real execution and durable package; does not release claims or promote a capability.
required_reading: docs/execution/PRODUCTION_GAP_LEDGER.md GAP-009; docs/14_REAL_COMPUTE_AUTHORIZATION.md; docs/execution/CAPABILITY_REGISTRY.md runner and VASP entries; PROM-T0023 runner evidence; PROM-T0029 materialization evidence; PROM-T0030 product-evidence contract; core/ops/VASP package AGENTS.md files.
required_validation: two byte-identical no-side-effect preflights; one authorized current-source orchestrator; one structured post-run audit; B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py; structured/text checks; git diff --check.
batch_closeout_validation: authorization/execution record integrity, local manifest and store readback audit, queue JSON/Markdown consistency, repository contracts, and one scoped commit.
promotion_target: none in PROM-T0031; evidence may support PROM-T0032, which must independently promote or block the VASP production chain.
ledger_updates: COMPUTE_RUN_REGISTRY, TEST_EVIDENCE, TASK_LOG, PR_LEDGER, TASK_REGISTRY, CAPABILITY_REGISTRY evidence snapshot, PRODUCTION_GAP_LEDGER, and AGENT_PRODUCTION_PROMOTION_QUEUE.
checkpoint_rollback_or_split_rule: preserve all evidence and use a fresh authorization/version/namespace after any final namespace creation, SSH connection, scheduler call, or store write; do not repair a consumed run in place.
stop_conditions: ticket, clock, hash, profile, target, namespace, command, resource, or input mismatch; no idle allowed node; scheduler/account pressure; host-key or credential failure; POTCAR content exposure; missing or changed artifact; timeout; parser or convergence block; store readback mismatch; secret output; unowned cancellation or deletion; claim release or capability promotion request.

completion:
  status: completed
  final_authorization_id: auth.prom-t0031-vasp-qualification-20260719-v7
  source_commit: 5b92c689a158303d813addafd20b7ed3a232d5c5
  installed_chem_mcp_allowed: false
  final_job_id: '41546'
  final_node: cn5
  final_partition: 64cores
  final_allocated_cpus: 48
  final_elapsed: 00:00:08
  final_preflight_sha256: db4af5b474c128a2542fd265e4e1f42299d38f5554df9edb977e43dd2869ec4d
  final_manifest_sha256: 60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd
  final_audit_sha256: 77131e8dab61cabc3a6ecd7b4e91f33ba2a8cb5af4a669c269c11573908850c7
  final_qualification_result: PASS_internal_review_candidate
  final_qualification_blockers: []
  publication_ready: false
  scientific_success: false
  claim_release_performed: false
  capability_promotion_performed: false
  attempts:
    - authorization_id: auth.prom-t0031-vasp-qualification-20260718-v1
      status: stopped_before_remote_mutation_or_submit
      evidence: immutable execution JSONL plus preserved local materialization and failure roots
      finding: every cluster node was allocated; no scheduler job ID or remote run namespace was created
      reusable: false
    - authorization_id: auth.prom-t0031-vasp-qualification-20260718-v2
      status: stopped_before_scheduler_submit
      evidence: immutable execution JSONL plus preserved local and remote staging namespaces
      finding: POSCAR remote hash readback exposed newline-normalized materialization bytes
      reusable: false
    - authorization_id: auth.prom-t0031-vasp-qualification-20260718-v3
      status: pending_job_cancelled_before_allocation
      evidence: exact input readback, job 41529 submit/poll timeline, dedicated pending-state cancellation ticket, and preserved namespaces
      finding: single-partition 52cores2 queue remained blocked while all nodes were allocated
      reusable: false
    - authorization_id: auth.prom-t0031-vasp-qualification-20260718-v4
      status: scheduler_completed_qualification_blocked
      evidence: job 41530 on cn4, ten durable artifacts, manifest 79b6a38a1dea25525c9fdaf159221a1b7446986c574a114dddf910d62ed14a40, audit 327c35f4a69581cf7d24a61698c72b2f468cb9a610c617d504c13d423b02fa6a
      finding: real OUTCAR force rows contain six numeric columns, but the parser required seven; NSW=1 also could not prove the required-accuracy marker
      reusable: false
    - authorization_id: auth.prom-t0031-vasp-qualification-20260719-v5
      status: scheduler_completed_qualification_blocked
      evidence: job 41542 on cn1, repaired six-column parser, exact task-scoped NSW=2 INCAR hash 8174f9fba7e80c809e120baca75f305480585d27bf9c76748bcf776d5ef9cdc9, manifest cac77fd00fccd945fabb63068a50f55097b47a8ee5c019954e1861d2dd0362e7
      finding: parser and required-accuracy checks passed, but the runbook placed a full versioned ref in the family-only method_profile field; a read-only current-source probe proved method_profile=relax would pass all acceptance checks
      reusable: false
    - authorization_id: auth.prom-t0031-vasp-qualification-20260719-v6
      status: qualification_pass_audit_harness_blocked
      evidence: job 41543 on cn1, blocker-free PASS_internal_review_candidate product manifest 475b9bb23593fd13f806212034b5b4ff8abe516b6317d06268babf7d3c355053
      finding: the pass-only audit path compared serialized GateStatus value pass against uppercase PASS and stopped before writing an audit report
      reusable: false
    - authorization_id: auth.prom-t0031-vasp-qualification-20260719-v7
      status: completed_and_audited
      evidence: job 41546 on cn5; exact source/materialized/remote hashes; parser, convergence, analysis, and product qualification gates pass; ten durable artifacts plus provenance/evidence readbacks; manifest and audit hashes listed above
      finding: authorized real VASP qualification is complete at internal-review-candidate evidence level
      reusable: true only as PROM-T0032 promotion-review evidence; never as scientific success, claim release, publication readiness, or automatic production promotion
