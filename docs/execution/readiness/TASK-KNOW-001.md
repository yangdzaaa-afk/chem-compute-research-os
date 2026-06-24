# Task Readiness Report

task_id: TASK-KNOW-001
task_title: Implement evidence and claim basics model seeds
requested_change: Add fixture-level knowledge evidence and draft-claim model seeds plus pure builders for SLICE-KNOW-001.
task_type: L2_capability_slice
affected_packages:
- chem_compute_knowledge
candidate_capabilities:
- capability.knowledge.evidence_and_claim_basics
required_upstream_capabilities:
- capability.core.artifact_provenance_receipt: current status experimental/candidate/unit; usable only as fixture-level upstream for local artifact and provenance refs.
downstream_consumers:
- future claim review/release chain
- future evidence package and report qualification boundary
- future repair admission/reentry and engine parser evidence binding
dependency_gate: Pass for implementation_allowed because TASK-CORE-003 added fixture-level ArtifactReceiptModel/ProvenanceEventModel seeds; no promoted or persistent upstream is assumed.
closure_gate: Before L0 schema missing for SLICE-KNOW-001; after expected L1 unit-test validated fixture-local evidence and draft claim objects only.
mock_dry_run_debt_gate: Fixture-only local model construction remains; no durable knowledge store, claim review workflow, release policy closure, evidence ledger, or accepted/external claim support.
mainline_eligible: Yes, this adds a missing upstream capability on the main evidence/claim boundary after artifact/provenance receipt seeds.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only / missing slice-specific knowledge models
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: Reduces distance from Artifact -> ProvenanceEvent -> EvidenceRecord -> ClaimCandidate by adding local EvidenceRecordModel and ClaimModel seeds.
required_validation:
- uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q
- uv run pytest packages/chem_compute_knowledge -q
- uv run ruff check packages/chem_compute_knowledge/src/chem_compute_knowledge/evidence_service.py packages/chem_compute_knowledge/src/chem_compute_knowledge/claim_service.py packages/chem_compute_knowledge/src/chem_compute_knowledge/__init__.py packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py
- uv run python tools/verify_repo_contracts.py
- uv run --all-packages pytest -q
- uv run pre-commit run --all-files
promotion_target: Task completion only; no capability promotion beyond experimental/candidate/unit registry entry.
ledger_updates:
- docs/execution/TASK_REGISTRY.md
- docs/execution/TASK_LOG.md
- docs/execution/PR_LEDGER.md
- docs/execution/TEST_EVIDENCE.md
- docs/execution/CAPABILITY_REGISTRY.md
- docs/execution/COMPONENT_REGISTRY.md
- docs/execution/INTERFACE_REGISTRY.md
- docs/execution/OSS_REUSE_LEDGER.md
- docs/execution/LEGACY_REUSE_LEDGER.md
stop_conditions:
- acceptance matrix entry missing
- slice function signature missing
- legacy anchor unresolved
- new dependency required without official version/license verification
- implementation attempts network, remote execution, claim release, capability promotion, or final success
