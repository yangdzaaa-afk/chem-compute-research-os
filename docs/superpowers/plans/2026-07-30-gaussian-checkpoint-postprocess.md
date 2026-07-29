# Gaussian Checkpoint Postprocess Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn `formchk`, `chkchk`, `newzmat`, and `cubegen` into one formal, decision-bound Gaussian checkpoint-postprocess capability with four TaskNode types and shared RunnerPort execution handoff.

**Architecture:** `chem_compute_gaussian.postprocess` owns immutable operation, artifact-binding, node, command-manifest, execution-package, runner-request, and candidate-result contracts. It consumes existing Core authorization/runner/state contracts and never imports Ops or opens a process. `tools/mcp/servers/gaussian.py` exposes a thin package-building projection; existing direct utility wrappers remain explicitly developer-only and are not the formal product node path.

**Tech Stack:** Python 3.12, Pydantic v2, `chem_compute_core` contracts, pytest, current MCP dispatcher.

---

### Task 1: Freeze four-node contracts with RED tests

**Files:**
- Create: `packages/chem_compute_gaussian/tests/test_postprocess.py`
- Create: `fixtures/gaussian/postprocess/authorized_four_node_requests.json`

- [x] Add tests that build `checkpoint_validate`, `formatted_checkpoint`, `geometry_extract`, and `cube_generate` nodes and assert fixed capability ID, node type, source artifact digest, expected output role, bounded command manifest, and engineering-only ceiling.
- [x] Add negative tests for missing final-input decision refs, route mismatch, checkpoint/resource ref mismatch, unsafe relative paths, wrong input artifact role, cube options on non-cube nodes, authorization/profile/resource mismatch, missing remote execution binding, and staged command mismatch.
- [x] Run `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_gaussian\tests\test_postprocess.py -q`; expect collection/import failure before implementation.

### Task 2: Implement the product capability and runner handoff

**Files:**
- Create: `packages/chem_compute_gaussian/src/chem_compute_gaussian/postprocess.py`
- Modify: `packages/chem_compute_gaussian/src/chem_compute_gaussian/__init__.py`
- Modify: `packages/chem_compute_gaussian/src/chem_compute_gaussian/plugin.py`

- [x] Define frozen Pydantic models and enums for operation, cube property, exact artifact binding, postprocess request/package/result, and deterministic command manifest.
- [x] Build `TaskNodeCreateRequest`, `ExecutionPackage`, and `RunnerSubmitRequest` only after all decision, route, checkpoint/resource, artifact, authorization, profile, namespace, and staged-command gates pass.
- [x] Render fixed scripts that explicitly load `Gaussian/16.A03`, use safe relative filenames only, capture `chkchk` and `newzmat` stdout as artifacts, and declare `formchk`/`cubegen` outputs.
- [x] Add one `dispatch_gaussian_postprocess_node` function that revalidates the package, checks runner profile identity, and delegates only to `RunnerPort.submit`.
- [x] Export the capability from the package and expose engine delegation without importing Ops.
- [x] Run the focused postprocess selector; expect all contract and fake-runner tests to pass.

### Task 3: Add the non-authoritative MCP projection and bypass audit

**Files:**
- Modify: `tools/mcp/servers/gaussian.py`
- Create: `packages/chem_compute_core/tests/test_project_mcp_gaussian_postprocess.py`
- Create: `packages/chem_compute_core/tests/test_gaussian_postprocess_entrypoint_audit.py`

- [x] Register `gaussian_build_postprocess_node` with one strict nested-request schema and a handler that invokes only the product package builder.
- [x] Mark the four existing direct wrappers as developer utility paths in their result boundary; do not route the formal node through `run_process` or `run_remote_process`.
- [x] Add current-source MCP tests for positive projection and fail-closed route/artifact/authorization mismatch.
- [x] Add an AST audit requiring the only product-package `RunnerSubmitRequest` and `.submit` ownership to remain in `postprocess.py`, with the MCP handler containing neither process nor SSH calls.
- [x] Run both focused Core selectors and touched Ruff/compile checks.

### Task 4: Close records and validate the batch

**Files:**
- Modify: `docs/execution/CAPABILITY_REGISTRY.md`
- Modify: `docs/execution/COMPONENT_REGISTRY.md`
- Modify: `docs/execution/INTERFACE_REGISTRY.md`
- Modify: `docs/execution/OSS_REUSE_LEDGER.md`
- Modify: `docs/execution/TASK_LOG.md`
- Modify: `docs/execution/PR_LEDGER.md`
- Modify: `docs/execution/TEST_EVIDENCE.md`
- Modify: `docs/execution/TASK_REGISTRY.md`
- Modify: `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.md`
- Modify: `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.json`
- Modify: `docs/execution/readiness/PROM-T0033.md`

- [x] Record the internal-reuse decision: official Gaussian utilities remain licensed remote executables; no dependency or local installation is added; shared Core runner/submission contracts are reused with one additive engine-neutral staging ref type.
- [x] Record actual tests only, retain L4 candidate ceiling, release `PROM-T0034`, and keep real execution/promotion blocked.
- [x] Run queue-required Gaussian and Core tests, touched Ruff/format/compile, structured/text checks, `tools/verify_repo_contracts.py`, and `git diff --check`.
- [x] Inspect final `git status --short` and scoped diff, stage only PROM-T0033 files, and commit once with exact validation evidence.
