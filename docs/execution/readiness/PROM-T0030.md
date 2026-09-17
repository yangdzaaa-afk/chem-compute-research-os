# Task Readiness Report

task_id: PROM-T0030
task_title: Build VASP product-level evidence package
requested_change: Add one versioned VASP-owned result-evidence contract that binds approved materialized inputs, shared-runner lifecycle evidence, durable artifact readback, parser output, reference state, method profile, convergence, analysis gates, authorization receipts, provenance, and the shared evidence store without creating engine-local storage or execution paths.
task_type: L2_capability_slice with a public-contract hard boundary
batch_mode: single task; PROM-T0031 is split because it performs authorized real compute and remote mutation
batch_goal: Make VASP result qualification fail closed when parser, reference-state, convergence, artifact, authorization, or chain-consistency evidence is missing or weaker than the requested qualification.
internal_checkpoints:
  - Add RED tests for missing parser evidence, missing reference state, failed convergence, missing durable artifacts, and cross-run or cross-task ref mismatch.
  - Add a versioned VASP product-evidence request/result contract that derives, rather than accepts, the qualification ceiling.
  - Build the existing core EvidencePackage assembly and provenance graph without importing ops or implementing another store.
  - Prove the generated graph and document round-trip through the existing ops ArtifactBackedProvenanceStore and ArtifactBackedEvidenceStore in an isolated temporary namespace.
  - Run the queue-required VASP plus ops focused selector and public-contract closeout checks.
affected_packages: chem_compute_vasp; existing chem_compute_core and chem_compute_ops contracts are consumed unchanged
candidate_capabilities: capability.vasp.product_evidence_package
required_upstream_capabilities:
  - capability.vasp.final_input_materialization: candidate exact-file/hash receipt from PROM-T0029, approved only as bounded input evidence.
  - capability.runner.ssh_slurm_transport: PROM-T0024 bounded internal submit/poll/log/collect lifecycle contract; no runner call occurs in this task.
  - capability.production.artifact_store, capability.production.provenance_store, capability.production.evidence_store: existing versioned core ports and ops adapters from PROM-T0005 to PROM-T0007.
  - capability.structure.scientific_validation_gates and core ReferenceState/MethodProfileRef contracts: candidate scientific bindings only; no new method value or default is selected here.
dependency_gate: pass for contract composition and isolated fixture persistence using current Chem Compute ports; fail for treating any fixture, parser replay, prior smoke, local temporary store, or unexecuted request as real VASP qualification or production readiness.
closure_gate: before=materialized inputs and generic durable stores exist but no VASP product evidence ceiling joins them; after=versioned VASP evidence assembly rejects incomplete or inconsistent parser/reference/convergence/artifact chains and can be persisted through shared stores; real qualification remains closed.
mock_dry_run_debt_gate: unit and temporary-store evidence validates contract behavior only. Internal scientific-review eligibility requires authorized-real-compute evidence plus every required PASS gate; PROM-T0031 must provide the real run and readback evidence.
mainline_eligible: yes; it closes the product-evidence contract edge required before the first authorized VASP qualification and prevents generic evidence persistence from being mistaken for scientific qualification.
allowed_action_mode: implementation_allowed and fixture integration_allowed only; no VASP executable, RunnerPort call, SSH, Slurm, remote mutation, shared store, claim release, or capability promotion.
closure_level_before: L3 authorized_local_materialization_validated plus generic L5 store adapters, not joined for VASP result qualification
closure_level_after_expected: L4 contract/integration_validated product-evidence candidate
closed_loop_distance_effect: provides the exact package consumed by PROM-T0031 and reviewed by PROM-T0032; does not itself create real VASP evidence or a promotion decision.
required_reading: docs/ARCHITECTURE_MAP.md; docs/execution/PRODUCTION_GAP_LEDGER.md GAP-009; design-tree VASP postprocessing/qualification document; docs/08_ARTIFACT_PROVENANCE_CONTRACT.md; docs/14_REAL_COMPUTE_AUTHORIZATION.md; docs/15_TEST_AND_EVIDENCE_CONTRACT.md; docs/22_LEGACY_TOOL_REUSE_POLICY.md; docs/23_OPEN_SOURCE_REUSE_POLICY.md; ADR-0007; ADR-0012; core/ops/VASP package AGENTS.md files.
required_validation: B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_vasp\tests packages\chem_compute_ops\tests -q; touched Ruff and compile; repository contracts; structured/text checks; git diff --check.
batch_closeout_validation: queue JSON/Markdown consistency, required VASP/ops selector, touched Ruff/compile, repository contracts, and one scoped commit.
promotion_target: candidate internal use by PROM-T0031 only; no scientific, claim-release, dependable-upstream, or production promotion.
ledger_updates: TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, COMPONENT_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, and AGENT_PRODUCTION_PROMOTION_QUEUE.
checkpoint_rollback_or_split_rule: stop and split on any new scientific default, runner or remote action, shared persistent write, dependency adoption, accepted/external claim behavior, or capability promotion.
stop_conditions: evidence ceiling supplied by caller; missing evidence silently ignored; cross-run/task refs accepted; engine-local store or runner introduced; installed Chem MCP used as implementation evidence; fixture evidence labeled as real qualification.

completion:
  status: completed
  change_id: INIT-0317
  evidence_id: TEST-0719
  delivered:
    - versioned VASP product-evidence request/package and public exports
    - exact ten-artifact shared-store write/readback bindings
    - derived parser/reference/convergence/artifact/analysis qualification ceiling
    - shared ResultPackage, ProvenanceGraph, and EvidencePackageDocument composition
    - fail-closed fixture matrix and canonical ops-store round trip
  validation: required VASP plus ops selector passed 272 with three existing no-profile infrastructure skips; touched Ruff, new-source Mypy, compile, and closeout checks passed
  evidence_ceiling: contract/integration candidate only; PASS is internal-review eligibility, not real VASP science
  remaining_blockers:
    - PROM-T0031 must run a fresh authorized VASP qualification and persist actual scheduler/parser/artifact/reference/evidence records
    - PROM-T0032 must separately promote or block the VASP production chain
