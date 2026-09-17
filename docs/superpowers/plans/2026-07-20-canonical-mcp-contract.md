# Canonical MCP Discovery and Invocation Contract Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make current-source MCP tool discovery and invocation expose one canonical schema and sanitized error contract across direct SDK calls and the compute router.

**Architecture:** `chem_mcp_shared.ToolSpec` becomes the only tool specification model. A pure invocation helper resolves aliases, validates arguments, executes the handler, and distinguishes invocation failure from a handler's domain-level blocked result. Direct SDK calls project the outcome to MCP `structuredContent`/`isError`; the compute router projects the same outcome to a versioned invocation envelope.

**Tech Stack:** Python 3.12, official Python MCP SDK, AnyIO, pytest, Ruff.

---

### Task 1: Freeze canonical discovery with RED tests

**Files:**
- Modify: `packages/chem_compute_core/tests/test_project_mcp_catalog.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_router.py`

- [x] **Step 1: Add a direct `tools/list` assertion for the real schema**

Add a regression that selects `remote_run_command` and asserts:

```python
schema = tools["remote_run_command"]["inputSchema"]
assert schema["type"] == "object"
assert schema["additionalProperties"] is False
assert "workdir" in schema["required"]
assert "x-chem-compute-inputSchema" not in schema
```

- [x] **Step 2: Add router discovery assertions**

Call `chem_compute_list_tools` without an opt-in flag and assert every row contains canonical `inputSchema`, optional `outputSchema`, `annotations`, and `examples`; reject the old `input_schema` field.

- [x] **Step 3: Run the RED selectors**

Run:

```powershell
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_core\tests\test_project_mcp_catalog.py::test_remote_generic_execution_tool_specs_expose_file_ticket_scope packages\chem_compute_core\tests\test_project_mcp_router.py::test_compute_router_mcp_lists_and_calls_all_domain_servers -q
```

Expected: failure because direct discovery still publishes the permissive wrapper and router discovery omits schemas by default.

### Task 2: Establish the single tool specification model

**Files:**
- Modify: `tools/mcp/chem_mcp_shared.py`
- Modify: `tools/mcp/chem_mcp_server.py`

- [x] **Step 1: Extend the shared immutable model**

Use this field order so all existing four-positional-argument constructors remain valid:

```python
@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: JsonDict
    handler: ToolHandler
    output_schema: JsonDict | None = None
    annotations: JsonDict | None = None
    examples: tuple[JsonDict, ...] = ()
```

- [x] **Step 2: Delete the duplicate central `ToolSpec`**

Import `JsonDict`, `ToolHandler`, and `ToolSpec` from `chem_mcp_shared`; remove the duplicate aliases/dataclass only where the shared definitions replace them.

- [x] **Step 3: Publish canonical SDK tool metadata**

Make `mcp_dispatch_schema` return the real strict schema. Build `mcp_types.Tool` with `inputSchema`, optional `outputSchema`, and SDK-compatible annotations. Do not retain the permissive wrapper or a parallel `input_schema` discovery contract.

- [x] **Step 4: Run the discovery selectors**

Expected: the Task 1 selectors pass while existing domain `ToolSpec(...)` constructors remain unchanged.

### Task 3: Add one invocation outcome and sanitized error contract

**Files:**
- Modify: `tools/mcp/chem_mcp_server.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_catalog.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_mlip.py`

- [x] **Step 1: Add direct/router RED cases**

Cover missing required fields, extra fields, invalid enums, unknown tools, and a handler that raises `ValueError`. Assert the handler spy remains at zero for schema failures and that exceptions expose only `exception_type`, never traceback or raw secret-bearing text.

- [x] **Step 2: Implement a pure invocation helper**

The helper returns one internal outcome with:

```python
{
    "requested_tool": requested_tool,
    "canonical_tool": canonical_tool,
    "compatibility_alias_used": requested_tool != canonical_tool,
    "handler_executed": handler_executed,
    "call_status": "ok" | "error",
    "result_status": "ok" | "blocked" | "failed" | "unknown",
    "payload": payload_or_none,
    "error": error_or_none,
}
```

The canonical error object is:

```python
{
    "contract_version": "chem.mcp.error.v1",
    "code": stable_code,
    "message": safe_message,
    "retryable": False,
    "details": safe_details,
    "expected_fields": expected_fields,
}
```

Invocation errors are limited to unknown tool, schema validation, and sanitized handler exception. A handler-returned scientific or policy `BLOCK` is a successfully executed call with `result_status="blocked"`, not an MCP protocol failure.

- [x] **Step 3: Project the outcome through the official SDK**

Direct `tools/call` returns `mcp_types.CallToolResult` with both JSON text content and `structuredContent`. Set `isError=True` only for invocation errors. Malformed JSON-RPC remains a protocol error.

- [x] **Step 4: Project the outcome through the compute router**

Return `contract_version="chem.mcp.invocation.v1"`, canonical server/tool metadata, `call_status`, `result_status`, `result`, and `error`. The router's top-level `status` must be `error`, `blocked`, `failed`, or `ok` consistently with the outcome; it must not wrap an inner failure as `status="ok"`.

- [x] **Step 5: Run the invocation selectors**

Expected: direct and router calls produce byte-equivalent error objects for the same validation failure, handler spies prove fail-before-execute behavior, and successful business payloads retain their fields under router `result`.

### Task 4: Hard-migrate current-source callers and alias metadata

**Files:**
- Modify: `tools/mcp/chem_mcp_server.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_router.py`
- Modify: `packages/chem_compute_core/tests/test_project_mcp_remote.py`

- [x] **Step 1: Migrate the two internal router consumers**

Update `lifecycle_delegate_tool` and `chem_compute_recommend_engine_settings` to read `call_status`, `result_status`, canonical names, `result`, and `error`. Remove their independent exception/error envelope construction.

- [x] **Step 2: Make aliases explicit without duplicate discovery rows**

Canonical, prefixed, and concatenated calls must resolve to the same `canonical_tool`; only non-canonical calls set `compatibility_alias_used=True`. Discovery lists canonical tools once and includes declared alias metadata rather than publishing duplicate tools.

- [x] **Step 3: Search and migrate all current-source callers**

Run:

```powershell
$terms = @('chem_compute_call_tool', 'chem_compute_list_tools', 'input_schema')
foreach ($term in $terms) { rg -n -F -e $term tools packages }
```

Inspect every hit and update callers/tests that consume the superseded router fields. Do not add a long-lived dual envelope.

- [x] **Step 4: Run affected caller tests**

Run the focused lifecycle, recommendation, remote-alias, catalog, MLIP, and router selectors. Expected: all migrated callers pass and no current-source test reads the removed discovery/error fields.

### Task 5: Close the public contract slice

**Files:**
- Modify: `tools/mcp/README.md`
- Modify: `docs/execution/TASK_REGISTRY.md`
- Modify: `docs/execution/TASK_LOG.md`
- Modify: `docs/execution/PR_LEDGER.md`
- Modify: `docs/execution/TEST_EVIDENCE.md`
- Modify: `docs/execution/INTERFACE_REGISTRY.md`
- Modify: `docs/execution/OSS_REUSE_LEDGER.md`
- Modify: `docs/execution/RISK_REGISTER.md`

- [x] **Step 1: Document the canonical contracts and boundaries**

Record official MCP SDK reuse, contract versions, alias behavior, and the fact that developer MCP results are not product receipts, scientific qualification, claim release, or promotion authority.

- [x] **Step 2: Run narrow closeout validation**

Run the affected focused suites through `tools/run_focused_tests.py`, then touched Ruff, format check, `py_compile`, `tools/verify_repo_contracts.py`, and `git diff --check`.

- [x] **Step 3: Review the frozen matrix**

One read-only specification reviewer checks contract coverage; one read-only code-quality reviewer checks caller migration and accidental compatibility layers. The implementation owner alone applies fixes.

- [x] **Step 4: Commit the slice**

Stage only `TASK-0168` files and commit one scoped public-contract change. Do not sync/install MCP runtimes or perform remote validation in this task.

## Acceptance Record

- Status: completed for current repository source in `INIT-0320` with validation recorded as `TEST-0722`.
- Contract result: direct SDK discovery publishes strict schemas and official SDK result semantics; the compute router publishes versioned discovery/invocation/error envelopes; every accepted compatibility alias is declared as deprecated metadata; current-source callers consume the canonical result fields.
- Boundary: no installed MCP synchronization, Codex restart, SSH/Slurm action, durable state, scientific qualification, claim release, or capability promotion is claimed. Installed/live parity remains WP-11.
