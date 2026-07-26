# PROM-T0032 Task Readiness Report

task_id: PROM-T0032
task_title: Promote or block VASP production chain
requested_change: Independently review the preserved PROM-T0029 materialization and PROM-T0031 final v7 real-VASP evidence, grant only evidence-supported internal downstream use, and retain explicit blockers for every unsupported scientific or production claim.
task_type: L2_capability_slice under an independent capability-promotion hard gate
batch_mode: false; capability promotion cannot be batched with the later NEB contract, production isolation, real compute, or claim-release boundaries.
batch_goal: not applicable
internal_checkpoints: verify the final v7 audit and manifest directly; decide exact capability/interface scope; record bounded promotion and blocked decisions; close the bounded GAP-009 package without erasing broader blockers; validate queue and registry consistency.
affected_packages: no production package source changes; registry decisions concern `chem_compute_vasp` contracts consumed through existing Core and Ops ports.
candidate_capabilities: `capability.vasp.final_input_materialization`; `capability.vasp.product_evidence_package`.
required_upstream_capabilities: promoted-internal `capability.runner.ssh_slurm_transport`; promoted-internal bounded authorization/evidence classification and storage adapter prerequisites; PROM-T0029 exact local materialization; PROM-T0031 exact Si-relax v7 job `41546`, durable readbacks, product package, manifest and audit.
downstream_consumers: later internal qualification implementations and campaign integration may use the exact interfaces only under fresh task-specific tickets and their own system, method, science, persistence, recovery, and release gates.
dependency_gate: PASS for a registry-only bounded internal decision. PROM-T0031 directly proves one two-atom Si `relax` run using `vasp.si.relax.required-accuracy-qualification@2`, VASP 6.2.1, `yzw-cluster.slurm`, exact hashes, ten durable local readbacks, and blocker-free `PASS_internal_review_candidate`. The gate fails for general systems, other task families, NEB, shared production, scientific truth, claims, or external release.
closure_gate: before, both VASP contracts are candidate-only and PROM-T0031 may feed only this review. Expected after, the exact ticket/hash/profile-bound materialization and product-evidence mechanics become dependable internal upstreams; all general scientific and production interpretations remain blocked.
mock_dry_run_debt_gate: PASS only because the decision cites the fresh scheduler-backed v7 chain rather than fixture or dry-run evidence. Remaining debt includes calibration breadth, multiple systems and task families, NEB barrier qualification, shared persistent authorization/state/artifact authority, restart/recovery, sustained monitoring, scientific claim policy, and production operations.
mainline_eligible: yes; this is the required independent promotion decision after the real qualification and unblocks later work without overstating its scope.
allowed_action_mode: promotion_allowed; registry and ledger edits only.
closure_level_before: final-input materialization is `L3 authorized_local_materialization_validated` / `candidate`; product evidence is `L6 authorized_external_or_hpc_validated` / `candidate`.
closure_level_after_expected: both become `promoted_internal` / `internal` only for bounded ticket-, hash-, profile-, method-, and evidence-bound internal qualification mechanics. `promoted_production` remains denied.
closed_loop_distance_effect: turns the exact exercised VASP chain into a usable internal upstream for separately gated implementation and qualification, while leaving NEB and production operation as visible next hard gates.
required_validation: direct SHA-256 and structured inspection of final v7 `audit.json` and `manifest.json`; text checks for changed ledgers; queue JSON/Markdown consistency; repository contracts; `git diff --check`.
batch_closeout_validation: one consolidated registry/ledger pass with no product test suite because no executable behavior changes.
promotion_target: `PROM-T0032-001` for `capability.vasp.final_input_materialization` / `IF-0157`; `PROM-T0032-002` for `capability.vasp.product_evidence_package` / `IF-0158`; both target `promoted_internal` / `internal`, never production or scientific authority.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, INTERFACE_REGISTRY, PRODUCTION_GAP_LEDGER, and AGENT_PRODUCTION_PROMOTION_QUEUE.
checkpoint_rollback_or_split_rule: remove only the new promotion records and restore candidate/interface status if cited evidence, hashes, or scope bindings fail; preserve all PROM-T0029/PROM-T0031 authorizations, jobs, artifacts, failures, manifest, and audit.
stop_conditions: any source/audit/hash mismatch; any attempt to infer general VASP calibration, NEB barrier validity, shared production availability, scientific success, publication readiness, claim release, or production promotion; any VASP, SSH, SLURM, remote, database, object-store, or queue side effect.

## Design

- Action: review the exact final real-run evidence and define the narrowest dependable internal VASP upstream scope.
- Completion standard: two explicit bounded promotion records and explicit blocked decisions cover every unsupported broader scope.
- Verification method: direct evidence hash/field audit plus registry, queue, text, contract, and diff checks.
- Status: active.

## Execution Checklist

- [x] Verify queue availability, dependencies, source HEAD, and clean worktree.
- [x] Inspect final v7 audit and manifest directly rather than relying only on ledger prose.
- [x] Record bounded capability and interface promotions.
- [x] Record blocked general VASP, NEB, persistent-production, science, claim, and release decisions.
- [x] Close queue/package and bounded GAP-009 state consistently.
- [x] Run required validation; commit, push, and clean-worktree confirmation follow this record update.

## Acceptance Record

- Status: accepted for `PROM-T0032-001/002` bounded `promoted_internal` / `internal` use only.
- Evidence: final v7 `audit.json` and `manifest.json` SHA-256 values match their retained sidecars and the execution ledgers; job `41546` is `COMPLETED` / `0:0`; all ten durable object files exist and match their recorded content hashes and byte sizes; qualification is exactly `PASS_internal_review_candidate` with no blockers.
- Validation: changed-ledger text checks, structured queue parsing and status consistency, repository contracts, and `git diff --check` passed.
- Approved scope: fresh-ticket, exact decision/profile/hash/namespace-bound two-atom Si `relax` final-input materialization and product-evidence composition through `IF-0157` and `IF-0158`.
- Denied scope: all other systems/task families, NEB, shared persistent production authority/stores, restart/recovery, sustained monitoring, scientific success, claims, external release, and `promoted_production`.
