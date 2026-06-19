# ADR-0009-legacy-tool-reuse-without-legacy-architecture

## Status

Accepted

## Title

Reuse Legacy Tools Without Reusing Legacy Architecture

## Decision

The new repository may reuse valuable tools from legacy repositories through controlled extraction, adaptation, adoption, or behavioral reimplementation.

The new repository must not preserve legacy workflow architecture, package trees, import paths, CLI names, duplicated infrastructure, or accidental service boundaries.

## Context

The legacy repositories contain a large amount of useful work: parsers, validators, scientific heuristics, input builders, recovery rules, fixtures, remote execution hardening, and operational lessons. Treating the old repositories as reference-only would waste that work. Importing or copying them wholesale would recreate the same architectural problems that the new Research OS is meant to solve.

## Consequences

- Codex may inspect and mine legacy code for reusable tools.
- Codex must classify every non-trivial reuse candidate.
- Production code must not import from legacy repositories.
- Reused behavior must be moved into the correct new package and interface.
- Every meaningful reuse must be recorded in `docs/execution/LEGACY_REUSE_LEDGER.md`.
- Rejected duplicated infrastructure must be recorded in `docs/execution/DUPLICATION_LEDGER.md`.

## Codex instruction

When a task mentions old code, legacy repo, prior implementation, existing tools, migration, reuse, extraction, or porting, read `docs/22_LEGACY_TOOL_REUSE_POLICY.md` before editing code.
