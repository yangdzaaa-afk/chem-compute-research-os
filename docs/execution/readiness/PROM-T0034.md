# Task Readiness Report

task_id: PROM-T0034
task_title: Build Gaussian thermochemistry evidence package
requested_change: Add one versioned Gaussian-owned thermochemistry-evidence contract that binds approved checkpoint processing, frequency analysis, thermochemistry data, reference state, method profile, parser output, authorization receipts, provenance, and the shared evidence store without creating engine-local storage or execution paths.
task_type: L2_capability_slice with a public-contract hard boundary
batch_mode: single task; PROM-T0035 is split because it performs authorized real compute and remote mutation
batch_goal: Make Gaussian thermochemistry and recovery claims fail closed when parser, checkpoint, frequency, reference-state, artifact, authorization, or chain-consistency evidence is missing or weaker than the requested qualification.
internal_checkpoints:
  - Add RED tests for missing parser evidence, missing checkpoint data, missing frequency data, failed thermochemistry, and cross-run or cross-task ref mismatch.
  - Add a versioned Gaussian product-evidence request/result contract that derives, rather than accepts, the qualification ceiling from available evidence.
  - Build the existing core EvidencePackage assembly and provenance graph without importing ops or implementing another store.
  - Prove the generated graph and document round-trip through the existing ops ArtifactBackedProvenanceStore and ArtifactBackedEvidenceStore in an isolated temporary namespace.
  - Run the queue-required Gaussian plus ops focused selector and public-contract closeout checks.
affected_packages: chem_compute_gaussian; existing chem_compute_core and chem_compute_ops contracts are consumed unchanged
candidate_capabilities: capability.gaussian.product_evidence_package
required_upstream_capabilities:
  - capability.gaussian.checkpoint_recovery_nodes: candidate decision-bound checkpoint/recovery node contracts from PROM-T0033, approved only as bounded processing evidence.
  - capability.runner.ssh_slurm_transport: PROM-T0024 bounded internal submit/poll/log/collect lifecycle contract; no runner call occurs in this task.
  - capability.production.artifact_store, capability.production.provenance_store, capability.production.evidence_store: existing versioned core ports and ops adapters from PROM-T0005 to PROM-T0007.
  - capability.structure.scientific_validation_gates and core ReferenceState/MethodProfileRef contracts: candidate scientific bindings only; no new method value or default is selected here.
dependency_gate: pass for contract composition and isolated fixture persistence using current Chem Compute ports; fail for treating any fixture, parser replay, prior smoke, local temporary store, or unexecuted request as real Gaussian qualification or production readiness.
closure_gate: before=checkpoint nodes and generic durable stores exist but no Gaussian thermochemistry product evidence ceiling joins them; after=versioned Gaussian evidence assembly rejects incomplete or inconsistent parser/checkpoint/frequency/thermochemistry/artifact chains and can be persisted through shared stores; real qualification remains closed.
mock_dry_run_debt_gate: unit and temporary-store evidence validates contract behavior only. Internal scientific-review eligibility requires authorized-real-compute evidence plus every required PASS gate; PROM-T0035 must provide the real run and readback evidence.
mainline_eligible: yes; it closes the product-evidence contract edge required before the first authorized Gaussian qualification and prevents generic evidence persistence from being mistaken for thermochemistry or recovery scientific claims.
allowed_action_mode: implementation_allowed and fixture integration_allowed only; no Gaussian executable, RunnerPort call, SSH, Slurm, remote mutation, shared store, claim release, or capability promotion.
closure_level_before: L4 dry_run_integration_validated checkpoint/recovery nodes plus generic L5 store adapters, not joined for Gaussian thermochemistry qualification
closure_level_after_expected: L4 contract/integration_validated product-evidence candidate
closed_loop_distance_effect: provides the exact package consumed by PROM-T0035 and reviewed by PROM-T0036; does not itself create real Gaussian evidence or a promotion decision.
required_reading: docs/ARCHITECTURE_MAP.md; docs/execution/PRODUCTION_GAP_LEDGER.md GAP-010; design-tree Gaussian postprocessing/qualification document; docs/08_ARTIFACT_PROVENANCE_CONTRACT.md; docs/14_REAL_COMPUTE_AUTHORIZATION.md; docs/15_TEST_AND_EVIDENCE_CONTRACT.md; docs/22_LEGACY_TOOL_REUSE_POLICY.md; docs/23_OPEN_SOURCE_REUSE_POLICY.md; ADR-0007; ADR-0012; core/ops/gaussian package AGENTS.md files.
required_validation: B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_gaussian\tests packages\chem_compute_ops\tests -q; touched Ruff and compile; repository contracts; structured/text checks; git diff --check.
batch_closeout_validation: queue JSON/Markdown consistency, required gaussian/ops selector, touched Ruff/compile, repository contracts, and one scoped commit.
promotion_target: candidate internal use by PROM-T0035 only; no scientific, claim-release, dependable-upstream, or production promotion.
ledger_updates: TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, COMPONENT_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER, PRODUCTION_GAP_LEDGER, and AGENT_PRODUCTION_PROMOTION_QUEUE.
checkpoint_rollback_or_split_rule: stop and split on any new scientific default, runner or remote action, shared persistent write, dependency adoption, accepted/external claim behavior, or capability promotion.
stop_conditions: evidence ceiling supplied by caller; missing evidence silently ignored; cross-run/task refs accepted; engine-local store or runner introduced; installed Chem MCP used as implementation evidence; fixture evidence labeled as real qualification; thermochemistry or recovery claims exceed parser/checkpoint/frequency evidence.

completion:
  status: pending
  change_id: 
  evidence_id: 
  delivered:
  validation: 
  evidence_ceiling: 
  remaining_blockers:
