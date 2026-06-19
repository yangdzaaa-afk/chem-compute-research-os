# 20 Codex Subagent Operating Model

## Purpose

The codebase is expected to be too large for one context window. Subagents help parallelize exploration while the main Codex agent preserves architectural consistency.

## Approved subagent roles

```text
architecture-reviewer
core-contract-reviewer
vasp-reviewer
gaussian-reviewer
md-reviewer
ml-reviewer
knowledge-reviewer
data-platform-reviewer
ops-security-reviewer
test-ci-reviewer
```

## Subagent rules

- Subagents inspect, summarize, and propose.
- The main agent owns final edits.
- Any architecture-impacting finding must be summarized in `docs/execution/SUBAGENT_REPORTS/`.
- Subagent output cannot override ADRs or root AGENTS.md.
- Conflicts must become entries in `docs/execution/OPEN_QUESTIONS.md` or a new ADR.

## Standard subagent report

```text
Report ID:
Role:
Task ID:
Files inspected:
Findings:
Architecture conflicts:
Recommended changes:
Risks:
Evidence:
```
