# Development Workflow Checklist

## Purpose

This checklist ensures every implementation task follows the complete development workflow, including architecture alignment, open-source reuse, legacy comparison, design-tree consultation, and proper documentation.

## When to Use

- Before starting any `L2_capability_slice` or `L3_real_compute_or_infra` task
- When implementing any non-trivial feature (see below for definition)
- When uncertain whether a task requires full protocol

## Quick Decision Tree

```
Is this a typo, comment, or read-only investigation?
├─ YES → Use L0_trivial protocol (skip this checklist)
└─ NO ↓

Is this a focused bug fix with no contract/capability changes?
├─ YES → Use L1_repair protocol (simplified checklist below)
└─ NO ↓

Does it implement/change product capability, public interface, or add side effects?
├─ YES → Use L2_capability_slice protocol (FULL CHECKLIST REQUIRED)
└─ NO, but involves real compute/infrastructure?
    └─ YES → Use L3_real_compute_or_infra protocol (FULL CHECKLIST + AUTHORIZATION)
```

## Non-Trivial Features (Requiring Full Checklist)

According to `docs/23_OPEN_SOURCE_REUSE_POLICY.md`, these features are non-trivial:

- [ ] File parsers (VASP, Gaussian, MD, logs, etc.)
- [ ] Input writers / renderers
- [ ] Workflow/DAG primitives
- [ ] Scheduler adapters
- [ ] Retry and recovery frameworks
- [ ] Object-store clients
- [ ] Provenance/event models
- [ ] Molecular structure manipulation
- [ ] Trajectory analysis
- [ ] Quantum chemistry output parsing
- [ ] ML feature generation / active learning
- [ ] Literature retrieval or citation processing
- [ ] Schema validation frameworks
- [ ] CLI helpers
- [ ] Visualization or report generation
- [ ] Security, secret scanning, audit helpers

**If your task implements any of the above, use the FULL CHECKLIST.**

---

## FULL CHECKLIST (L2/L3 Tasks)

### Phase 0: Pre-Implementation Readiness

#### 0.1 Design Tree Consultation (NEW - Previously Missing)
- [ ] Check if design exists in `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`
- [ ] Run design KB query: 
  ```bash
  # If chem-design-kb MCP is available:
  # Use MCP to query design tree
  
  # Fallback if MCP unavailable:
  python tools/design_kb.py query "<capability/feature description>"
  ```
- [ ] If design spec found, read the authoritative design document
- [ ] Check `08_实施规格/IMPLEMENTATION_QUEUE.yaml` for task dependencies
- [ ] Verify no conflicts with C2 research-decision gates
- [ ] Record design-tree anchors in task notes

**Stop Condition**: If design tree specifies different approach or dependencies, reconcile before proceeding.

#### 0.2 Research Decision Gate Check (C2 Gate)
- [ ] Does this task affect route/method/modeling/parameter selection?
- [ ] Does it generate TaskGraph executable nodes or final domain inputs?
- [ ] Does it trigger real VASP/Gaussian/MD/ML execution?

If YES to any:
- [ ] Verify path goes through `ResearchDecisionPackage`
- [ ] If not, STOP and implement C2 capabilities first
- [ ] Or mark as `manual_reproduction_mode` with required fields

#### 0.3 OSS Reuse Check (NEW - Previously Missing Step)

**MANDATORY for ALL non-trivial features. Skipping this violates `docs/23_OPEN_SOURCE_REUSE_POLICY.md`.**

- [ ] **Search Phase** (minimum 30 minutes):
  - [ ] Search PyPI for relevant packages
  - [ ] Search GitHub for similar implementations
  - [ ] Check official documentation/SDKs
  - [ ] Review established scientific Python packages
  - [ ] Check preferred references in `23_OPEN_SOURCE_REUSE_POLICY.md` §107-125

- [ ] **Evaluation Phase** (document for each candidate):
  ```
  Project: [name]
  License: [MIT/BSD/Apache/GPL/etc.]
  Last release: [date]
  Maintenance status: [active/stable/abandoned]
  Stars/usage: [metric]
  Architecture fit: [compatible/needs adapter/incompatible]
  Reason for selection/rejection: [specific technical reason]
  ```

- [ ] **Decision Documentation**:
  - [ ] Update `docs/execution/OSS_REUSE_LEDGER.md` with:
    - Date, Task ID, Feature
    - Search terms used
    - Projects considered (3-5 minimum)
    - Selected option and integration mode
    - License evidence
    - Dependency impact
    - Risk assessment
  
- [ ] **License Compliance** (if adopting dependency):
  - [ ] Verify license is permissive or weak-copyleft
  - [ ] Check for transitive GPL/AGPL contamination
  - [ ] Update `NOTICE` if code is copied/derived
  - [ ] Update `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`

**Stop Condition**: If better OSS solution exists and was rejected without documented reason, implementation is blocked.

#### 0.4 Legacy Reuse Check

- [ ] Search user-owned legacy repositories for similar functionality
- [ ] Compare legacy implementation against OSS alternatives
- [ ] Document decision in `docs/execution/LEGACY_REUSE_LEDGER.md` if applicable
- [ ] Record anchor IDs from `08_实施规格/05_LEGACY_CODE_ANCHOR_MAP.yaml` if reusing

**Key Principle**: Legacy code is ONE candidate, not the default. Choose the best production path.

#### 0.5 Task Registration

- [ ] Create or update row in `docs/execution/TASK_REGISTRY.md`
- [ ] Assign task ID, owner, status, phase
- [ ] Identify architecture area and real-compute impact
- [ ] List required reading pack
- [ ] Define completion standard
- [ ] Specify verification commands
- [ ] Identify risk gates

#### 0.6 Context Gathering

- [ ] Read `AGENTS.md` (repository root)
- [ ] Read `docs/ARCHITECTURE_MAP.md`
- [ ] Run context helper:
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --task-id <TASK-ID>
  ```
- [ ] Review required reading pack from task registry
- [ ] Read relevant package `AGENTS.md`
- [ ] Read relevant ADRs

#### 0.7 Code Navigation (Before Broad Reading)

- [ ] Use `code-review-graph` for:
  - Architecture overview
  - Changed-file impact analysis
  - Hotspot identification
  - Review context generation

- [ ] Use Serena for:
  - Symbol overview
  - Declaration lookup
  - Reference finding
  - Precise edits

**Avoid**: Reading entire files or broad directory scans before using navigation tools.

#### 0.8 Dependency & Closure Analysis

- [ ] Create Task Readiness Report using `docs/templates/TASK_READINESS_REPORT.md`
- [ ] Check dependency gate (required upstream capabilities)
- [ ] Check closure gate (mock/dry-run debt)
- [ ] Determine mainline eligibility
- [ ] Choose allowed action mode
- [ ] Plan verification strategy
- [ ] Plan promotion path (if applicable)

**Stop Condition**: If dependency gate fails or action mode is not `implementation_allowed`, defer or re-scope.

---

### Phase 1: Implementation

#### 1.1 Architecture Compliance

- [ ] Changes stay within correct owner package boundaries
- [ ] No production imports from `tools/`, `examples/`, `docs/`, `scratch/`
- [ ] External libraries integrated through correct owner package
- [ ] No architecture-level decisions without ADR

#### 1.2 Implementation Pattern

- [ ] Prefer extending existing abstractions over new systems
- [ ] Reuse mature OSS where appropriate (per OSS ledger decision)
- [ ] Follow VASP or Core patterns for similar functionality
- [ ] Engine-specific code stays in engine packages
- [ ] Cross-engine logic in campaign package

#### 1.3 Code Quality

- [ ] Add failing test first (TDD when practical)
- [ ] Implement minimum verifiable checkpoint
- [ ] Run narrow checkpoint validation
- [ ] Keep checkpoints small and verifiable

---

### Phase 2: Verification

#### 2.1 Testing Strategy

Development validation (proportional to change):
- [ ] Affected tests pass
- [ ] New functionality has test coverage
- [ ] Run focused tests with `tools/run_focused_tests.py`

Closeout validation (only at batch/package boundary):
- [ ] Affected package test suite
- [ ] Full static checks for package
- [ ] Cross-package tests if interfaces changed
- [ ] Run `tools/verify_repo_contracts.py` if package boundaries affected

**Never during development**:
- `pre-commit run --all-files` (use `--files` for task files only)
- Full `pytest` unless task requires it
- Installed runtime sync for source-backed tests
- Design KB refresh for code-only changes
- Adjacent engine test suites

#### 2.2 Authorization (L3 Only)

- [ ] Create authorization ticket in external evidence root
- [ ] Record authorization ID, operator, purpose
- [ ] Record resource limits and rollback conditions
- [ ] Validate authorization before first side effect
- [ ] Log all real-infrastructure actions
- [ ] Preserve execution records in external evidence root

---

### Phase 3: Documentation & Closeout

#### 3.1 Ledger Updates (Proportional to Impact)

**L0_trivial**: Commit message only

**L1_repair (no side effects)**: Commit message only

**L1_repair (with side effects)**: Commit message + no ledger unless changes contracts/capability/security

**L2_capability_slice**:
- [ ] Commit message (always)
- [ ] `TASK_LOG.md` concise entry (always)
- [ ] `PR_LEDGER.md` one-row summary (if has side effects)
- [ ] `CAPABILITY_REGISTRY.md` (only if status/boundary changes)
- [ ] `TEST_EVIDENCE.md` (only for new validation facts)
- [ ] `OSS_REUSE_LEDGER.md` (if OSS reuse was evaluated) ← **CRITICAL**
- [ ] `LEGACY_REUSE_LEDGER.md` (if legacy code was compared)

**L3_real_compute**:
- [ ] All L2 ledgers
- [ ] Authorization records in external evidence root
- [ ] Execution records with artifact manifests
- [ ] Real validation evidence in `TEST_EVIDENCE.md`

#### 3.2 Final Verification Before Commit

- [ ] Run task verification commands
- [ ] Affected tests pass
- [ ] Static checks pass for changed files
- [ ] Repository contracts valid (if applicable)
- [ ] No secrets or credentials in code/config
- [ ] User-facing messages in Chinese with English terms in parentheses

#### 3.3 Commit & Report

- [ ] Git commit with complete message
- [ ] Push to feature branch (not main/master)
- [ ] Final report in Chinese:
  - What was accomplished (functionality)
  - Business impact and validation
  - Risk boundaries and what's NOT proven
  - Next recommended steps

---

## Simplified L1_repair Checklist

For focused bug fixes with no contract/capability/security changes:

- [ ] `git status --short` and read affected files
- [ ] Identify root cause
- [ ] Add failing regression test
- [ ] Fix with minimal change
- [ ] Run affected tests + directly relevant static checks
- [ ] Commit with complete message
- [ ] No ledger updates unless changes contracts/capability/security

**Escalate to L2 if**: fix touches public contracts, package boundaries, capability maturity, scientific defaults, or authorization/security behavior.

---

## Process Violation Recovery

If you realize mid-task that required steps were skipped:

1. **OSS reuse check missing**:
   - STOP implementation
   - Perform search immediately
   - Document in OSS_REUSE_LEDGER.md
   - Evaluate if better solution exists
   - Decide: continue, refactor, or restart

2. **Design tree not consulted**:
   - Query design KB now
   - Check for conflicts with implementation
   - Reconcile differences or update design

3. **Wrong task level**:
   - Re-classify immediately
   - Add missing authorization/ledgers
   - Escalate validation if needed

4. **Dependency gate violated**:
   - Mark task as blocked
   - Implement upstream first
   - Return when dependencies ready

---

## Quick Reference: When to Update Each Ledger

| Ledger | Update When |
|--------|-------------|
| `OSS_REUSE_LEDGER.md` | **Every non-trivial feature** (mandatory) |
| `LEGACY_REUSE_LEDGER.md` | When comparing/porting legacy code |
| `TASK_LOG.md` | L2+ tasks (concise entry) |
| `PR_LEDGER.md` | L2+ with side effects (one row) |
| `CAPABILITY_REGISTRY.md` | When capability status/boundary actually changes |
| `TEST_EVIDENCE.md` | When adding NEW validation facts |
| `EXTERNAL_DEPENDENCY_REGISTRY.md` | When adopting new OSS dependency |
| Commit message | **Always** (complete description) |

---

## Success Criteria

A task following this checklist will:

✅ Have consulted design tree before implementation
✅ Have documented OSS reuse evaluation
✅ Have compared legacy alternatives if applicable
✅ Follow correct architecture boundaries
✅ Use appropriate validation level
✅ Update only required ledgers (not all by default)
✅ Preserve authorization/security boundaries
✅ Report in user-friendly Chinese

## Failure Modes to Avoid

❌ Starting implementation without OSS reuse check
❌ Skipping design tree consultation
❌ Assuming legacy code is always best
❌ Reading entire codebase instead of using navigation tools
❌ Running full validation during development
❌ Updating all ledgers for every small change
❌ Reporting in internal English jargon to non-technical users

---

## Appendix: Tool Commands Reference

```bash
# Design tree query
python tools/design_kb.py query "<feature description>"

# Task context
python tools/start_task_context.py --task-id <TASK-ID>

# Focused tests
python tools/run_focused_tests.py <test-selector> -v

# Repository contracts
python tools/verify_repo_contracts.py

# PowerShell safety check
python tools/check_powershell_safety.py <script.ps1>

# Pre-commit (scoped)
pre-commit run --files <file1> <file2>
```

---

**Last Updated**: 2026-09-12
**Owner**: Development Process
**Status**: Active
