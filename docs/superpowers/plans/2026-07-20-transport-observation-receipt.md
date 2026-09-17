# Canonical Transport Observation Receipt Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add one versioned receipt that makes local, remote, snapshot, tail, progress, and parser-input location/path/missing semantics explicit without changing authorization or scientific gates.

**Architecture:** `chem_compute_core.transport_observation` owns immutable Pydantic enums and receipt models. `chem_mcp_shared` owns only current-source MCP builders and transport projections. Remote POSIX paths are validated as strings and resolved only on the remote host; local snapshot paths remain separate materializations. Existing tool payloads keep their domain fields while adding `transport_receipt`.

**Tech Stack:** Python 3.12, Pydantic v2, standard-library `pathlib`/`datetime`/`hashlib`, existing OpenSSH subprocess and snapshot protocol, pytest, Ruff, Mypy.

---

## Design

- Contract version: `chem_compute_core.transport_observation.v1`.
- Missing policy: `required`, `report`, or `not_applicable`.
- Path outcome: `observed`, `missing`, `failed`, or `not_applicable`; failure is never rewritten as missing.
- Remote paths use `remote_posix` and must remain absolute forward-slash paths. `local_materialization_path` is never a replacement for `requested_path` or `resolved_path`.
- Receipt status and parser/scheduler/scientific status remain independent; `can_promote_to_success` is permanently false.
- Selected reuse: existing Pydantic and OpenSSH/snapshot code plus Python standard-library path semantics. OpenTelemetry semantic conventions and fsspec `exists/info` behavior are references only; no dependency is added.

## Execution Checklist

### Task 1: Freeze the core contract

**Files:**
- Create: `packages/chem_compute_core/src/chem_compute_core/transport_observation.py`
- Modify: `packages/chem_compute_core/src/chem_compute_core/__init__.py`
- Create: `packages/chem_compute_core/tests/test_transport_observation.py`

- [x] **Step 1: Add RED tests for valid location/transport combinations and invalid path states**

Assert local, remote, fixture, and snapshot receipts serialize every field. Assert remote paths containing backslashes, naive timestamps, `observed` with `exists=false`, `missing` with `exists=true`, `failed` without an error, and `not_applicable` with a real path are rejected.

- [x] **Step 2: Run the exact core RED selector**

```powershell
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_transport_observation.py -q
```

Expected: import failure because the v1 contract does not exist.

- [x] **Step 3: Implement the immutable models and exports**

Create `TransportOperation`, `TransportExecutionLocation`, `TransportKind`, `TransportPathDomain`, `TransportMissingPolicy`, `TransportPathStatus`, `TransportReceiptStatus`, `TransportObservationError`, `TransportPathObservation`, and `TransportObservationReceipt`. Use `ConfigDict(frozen=True)` and model validators for the state/path invariants above.

- [x] **Step 4: Run the core selector GREEN**

Expected: all core contract tests pass without filesystem or network access.

### Task 2: Project local and SSH subprocess execution through the receipt

**Files:**
- Modify: `tools/mcp/chem_mcp_shared.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_remote_mutation_security.py`

- [x] **Step 1: Add RED assertions to `run_process`, `run_remote_process`, and `run_remote_snapshot_process` fixtures**

Local results must expose `execution_location=local_process`, `transport=local_subprocess`, `client_workdir`, and a serialized receipt. SSH results must expose `execution_location=remote_target`, `transport=ssh_command`, normalized `target`, a separate `client_workdir`, and no ambiguous top-level client-local `workdir`.

- [x] **Step 2: Add one MCP receipt builder and attach it on every success/failure branch**

Use the core models and return `model_dump(mode="json")`. Preserve existing stdout/stderr/status/timeout/limit behavior. `run_remote_process` replaces the local-process projection produced internally by `run_process`; it does not add a second receipt.

- [x] **Step 3: Run focused transport selectors GREEN**

Expected: process-group reaping and authorization tests remain unchanged while canonical location fields pass.

### Task 3: Add safe remote path probing and non-failing optional tail reads

**Files:**
- Modify: `tools/mcp/chem_mcp_shared.py`
- Modify: `tools/mcp/chem_mcp_server.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_remote.py`

- [x] **Step 1: Add RED cases for resolved path, required missing, report missing, root escape, and transport failure**

`remote_tail_file` defaults to `missing_policy=required`. `missing_policy=report` returns `exists=false`, empty stdout, and a completed observation rather than whole-call failure. Root escape remains blocked before content is read. SSH failure remains `failed`, never `missing`.

- [x] **Step 2: Add `missing_policy` to the published schema**

Use enum `required|report|not_applicable` with default `required`. `not_applicable` returns a receipt without invoking SSH.

- [x] **Step 3: Implement a guarded remote probe protocol**

Resolve with remote `readlink -f`, check the configured root, emit a machine marker separate from user tail stdout, parse it into `TransportPathObservation`, and strip the marker from diagnostic output. Never run local `Path.resolve()` on the remote string.

- [x] **Step 4: Run the exact tail selectors GREEN**

Expected: existing sensitive/root guards and raw tail content remain unchanged; new receipt/missing assertions pass.

### Task 4: Add receipts to VASP progress and snapshot materialization

**Files:**
- Modify: `tools/mcp/servers/remote_cluster.py`
- Modify: `tools/mcp/servers/vasp_remote_audit.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_remote.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_vasp_campaign.py`

- [x] **Step 1: Add RED local/remote/fixture progress assertions**

Every task and file probe must record path domain, requested/resolved path, existence, `missing_policy=report`, and transport. Remote fixture paths must remain `/...`, never `D:\...`.

- [x] **Step 2: Extend the remote progress frame with resolved workdir metadata**

Keep tail bodies opaque. Root-check each workdir on the remote host, emit requested/resolved/missing task metadata outside tail frames, and preserve old parsed file/tail fields for current callers.

- [x] **Step 3: Bind remote source and local snapshot materialization**

`snapshot_remote_vasp_workdir` adds one receipt whose remote observation uses `source_workdir` and whose `local_materialization_path` is the snapshot directory. Do not overwrite `source_workdir`, `local_workdir`, or `local_campaign_root`.

- [x] **Step 4: Run progress/snapshot selectors GREEN**

Expected: opaque-tail, bounded snapshot, sensitive-file, and campaign classification regressions stay green.

### Task 5: Bind local parser inputs without localizing remote POSIX paths

**Files:**
- Modify: `tools/mcp/servers/vasp.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_vasp_family.py`

- [x] **Step 1: Add RED parser-input receipt and remote-path refusal cases**

Local OUTCAR/vasprun paths receive `operation=parser_input` and `transport=local_filesystem`. On Windows, an absolute `/home/...` input returns a structured `remote_path_requires_snapshot` block before `Path.resolve()` or file access.

- [x] **Step 2: Implement one local parser-path helper**

Resolve only confirmed local paths, create the path observation, and reuse it in both parser adapters. Do not implement remote VASP parsing here; WP-05 consumes snapshot receipts for that path.

- [x] **Step 3: Run parser selectors GREEN**

Expected: parser fields remain unchanged apart from the added receipt; remote POSIX input no longer becomes `D:\home\...`.

### Task 6: Close the current-source contract slice

**Files:**
- Modify: `tools/mcp/README.md`
- Modify: `docs/superpowers/specs/2026-07-20-chem-mcp-full-closure-design.md`
- Modify: `docs/execution/TASK_REGISTRY.md`
- Modify: `docs/execution/TASK_LOG.md`
- Modify: `docs/execution/PR_LEDGER.md`
- Modify: `docs/execution/TEST_EVIDENCE.md`
- Modify: `docs/execution/OSS_REUSE_LEDGER.md`
- Modify: `docs/execution/COMPONENT_REGISTRY.md`
- Modify: `docs/execution/INTERFACE_REGISTRY.md`
- Modify: `docs/execution/RISK_REGISTER.md`

- [x] **Step 1: Run the frozen focused matrix and static checks**

Run the exact core, process, tail, progress, snapshot, and parser selectors once after implementation, then touched Ruff/format, targeted Mypy, compile, repository contracts, and diff check.

- [x] **Step 2: Run specification then code-quality review**

Reviewers remain read-only. The implementation owner applies any fixes and reruns only affected selectors.

- [x] **Step 3: Commit one scoped public-contract slice**

Do not sync installed MCP copies, restart Codex, connect SSH, mutate remote state, or begin WP-04 in this commit.

## Acceptance Record

- Status: completed for current repository source as `TASK-0169`; installed/live parity remains WP-11.
- Completion standard: all targeted current-source adapters emit the v1 receipt; remote POSIX paths are never localized; report-only missing files do not fail the whole observation; failures remain distinct from missing; local snapshot paths never replace remote source paths.
- Verification: final focused matrix `60 passed`; touched Ruff, focused Mypy, compile, repository/diff checks, and two-stage read-only review passed. No live infrastructure evidence is claimed.
