# Chem MCP Closed-Loop Remediation Implementation Plan

> Scope note: this file is the historical `TASK-0156` remote-safety and separately authorized smoke plan. The complete 37-item closure design is `docs/superpowers/specs/2026-07-20-chem-mcp-full-closure-design.md`; new implementation slices must follow that design rather than treating this checklist as the whole objective.

## Design

The plan keeps remote file access and submit admission fail-closed through existing MCP helpers and file-ticket validation. It does not introduce a second runner, artifact store, authorization model, or legacy compatibility path.

## Execution Checklist

- [x] TASK-0156: verify remote-root/sensitive-read, inline-ticket, ticket-scope, and exact-idle regressions against current source.
- [x] TASK-0157: review snapshot transport and decode behavior for sensitive VASP files.
- [x] TASK-0158: review POTCAR metadata-only summary handling.
- [x] TASK-0159: review rejection of inline authorization across mutating domains.
- [x] TASK-0160: review file-ticket scope forwarding at Gaussian, VASP, and generic remote submit callers.
- [x] TASK-0161: review exact A/I/O/T full-idle classification.
- [ ] TASK-0162: separately authorize and run a remote-read smoke.
- [ ] TASK-0163: separately authorize and run a scheduler-write smoke.
- [ ] TASK-0164: separately authorize VASP collection validation.
- [ ] TASK-0165: separately authorize Gaussian submit validation.
- [ ] TASK-0166: audit retained execution evidence and rollback boundary.
- [ ] TASK-0167: independently decide whether any capability can be promoted.

## Acceptance Record

The implementation is complete only when the focused local regressions and required static checks are recorded. TASK-0156 never treats fixture checks as evidence for remote transport, computation, scientific success, claims, or promotion.
