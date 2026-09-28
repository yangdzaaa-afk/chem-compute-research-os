# ADR-0018-developer-direct-validation-and-proportionate-governance

## Status

Accepted

## Decision

Separate developer validation from product execution governance.

The project developer agent has standing authorization from the project owner
to directly inspect, invoke, and run bounded real validations against user-owned
local and remote infrastructure. This includes installed scientific software,
MCP servers, remote runners, schedulers, and minimal end-to-end scientific
workflows. A product authorization ticket, `ResearchDecisionPackage`,
`TaskGraph`, or claim-release gate is not a prerequisite for developer
diagnosis or integration validation unless that product mechanism is itself the
subject under test.

Product execution remains governed: a computation launched as a Chem Compute
product run, a persistent shared-infrastructure mutation, and a scientific
claim still use the product authorization, evidence, qualification, and release
contracts appropriate to that action.

## Consequences

- Remote-capable implementation work must include the smallest credible live
  validation when user-owned idle resources and a bounded target are available.
  Source-backed tests, parser replay, and dry-run remain valuable but cannot
  substitute for that validation when the defect can only occur remotely.
- A developer validation receipt records target, command, code/version,
  material input summary, observed output, resource scope, and conclusion. It
  is deliberately lighter than a product execution record and is not a
  scientific claim or capability promotion by itself.
- A blocked product dependency limits product promotion and release; it does
  not prohibit implementation, repair, or bounded developer validation of the
  affected component.
- Use a content hash only at a meaningful identity or integrity boundary:
  final input materialization, remote transfer, cache/resume lookup, artifact
  archival, or a versioned persisted decision. Do not recompute or require the
  same hash at intermediate layers without a distinct boundary or a diagnosed
  integrity risk.
- Byte-identical repeated preflight is a targeted determinism diagnostic, not
  a default prerequisite for every developer validation.
- Scheduler completion, process exit status, parser success, and hash equality
  are execution evidence only. Scientific success requires task-family-specific
  convergence and sanity checks; claim release remains a separate decision.

## Context

The former process treated product controls as developer permissions. This
prevented the developer agent from proving that source changes work with actual
remote installations and scientific executables. It also overused repeated
hashes as control flow, adding failure modes without improving the scientific
answer.

## References

- NASEM, Reproducibility and Replicability in Science, 2019:
  https://www.nationalacademies.org/read/25303/chapter/7
- Nextflow cache and resume documentation:
  https://www.nextflow.io/docs/latest/cache-and-resume.html
- Snakemake rules and checksum documentation:
  https://snakemake.readthedocs.io/en/stable/snakefiles/rules.html
- VASP Wiki, ENCUT convergence:
  https://vasp.at/wiki/ENCUT
