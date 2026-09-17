# Codex Task Template

Task ID:
Title:
Operator:
Status:
Phase:
Architecture area:

## Goal

## Scope

## Capability Milestone Batch

- Batch mode: yes/no
- Batch goal:
- Internal checkpoints:
- Unified observable acceptance path:
- Checkpoint rollback or split rule:
- Ledger policy: batch closeout only unless a checkpoint is independently committed, changes capability maturity, changes public contracts, triggers real compute, or crosses authorization/security/remote-mutation boundaries.

## Required Reading Pack

- `AGENTS.md`
- `docs/ARCHITECTURE_MAP.md`
- `docs/execution/TASK_REGISTRY.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- relevant package `AGENTS.md`
- relevant ADRs
- relevant registries

## Allowed Files/Directories

## Forbidden Files/Directories

## Real Compute Authorization

- Required: yes/no
- Authorization ID/file:
- Allowed commands:
- Stop condition:

## Expected Changes

## Task Readiness Report

- batch_mode:
- batch_goal:
- internal_checkpoints:
- dependency_gate:
- closure_gate:
- mock_dry_run_debt_gate:
- mainline_eligibility:
- Allowed action mode:
- batch_closeout_validation:
- capability_promotion_target:

## Architecture Invariants To Check

## Reuse Checks

- Open-source/official API check required: yes/no
- Legacy comparison required: yes/no
- Ledger targets:

## Completion Standard

## Verification Commands

## Risk Gate

## Required Ledger Updates

## Done When
