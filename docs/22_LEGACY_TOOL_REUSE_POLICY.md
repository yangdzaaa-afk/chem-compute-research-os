# 22 Legacy Tool Reuse Policy

## Purpose

The legacy repositories contain many useful tools, parsers, fixtures, scientific heuristics, recovery rules, validators, input builders, CLI behaviors, and deployment lessons. The new Research OS must reuse those assets when they are valuable.

Reuse does not mean preserving the legacy architecture. The legacy repositories are a tool mine and evidence source, not the authority for the new system design.

## Core rule

Reusable legacy tools may be migrated into the new architecture only after they are classified, compared against better current options, assigned to the correct package, decoupled from legacy paths, tested, and recorded in the legacy reuse ledger.

Legacy workflow frameworks, duplicated infrastructure, package names, import paths, and CLIs must not be carried forward.

Legacy existence is not a preference signal. A tool, configuration, endpoint list, API adapter, parser, fixture, or workflow from the old repository is a candidate implementation source. It must compete against mature open-source packages, official APIs/SDKs, standards, and a small new implementation under the current architecture. Choose the best option for correctness, maintainability, license/security posture, scientific traceability, and production fit.

## Definitions

- **Legacy repository**: any prior VASP, Gaussian, MD, ML, CAS, campaign, scripts, validation, or research automation repository used as source material.
- **Legacy tool**: a concrete reusable implementation such as a parser, input builder, validator rule, fixture, recovery rule, data normalizer, scientific heuristic, remote command fragment, report renderer, or test oracle.
- **Legacy workflow architecture**: old orchestration layout, old package graph, old service layering, old CLI framework, old duplicated CAS/artifact/provenance/runner/validator systems, and old accidental import paths.
- **Extraction**: moving useful logic into the correct new package while removing legacy coupling.
- **Adaptation**: rewriting the implementation to conform to new interfaces while preserving validated behavior.
- **Adoption**: direct reuse with minimal changes. Adoption is allowed only for isolated, well-tested, non-architectural utilities.
- **Reimplementation**: using the old tool as behavioral specification but writing new code against the new contracts.

## Known local legacy sources

The following user-owned local repository is an approved read-only reference source for legacy tool inventory and behavior extraction:

| Source ID | Local path | Scope | Allowed use | Not allowed |
|---|---|---|---|---|
| LEGACY-SRC-0001 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Prior chemistry automation programs and implemented tools | Inspect, inventory, classify, extract behavior, migrate fixtures/test oracles, and adapt user-owned tool logic under the new package boundaries | Production dependency, legacy import path, legacy CLI preservation, wholesale workflow architecture copy |

Before inspecting this source for an implementation task, record the inspected paths and candidate classification in `docs/execution/LEGACY_REUSE_LEDGER.md`.

When this source contains configured literature sources, structure providers, API clients, credentials, endpoints, or reusable local tools, Codex may inventory and compare them. Codex must not copy secrets, hard-code old endpoints as authority, or assume the old configured source is the best integration path.

## Best-option selection rule

For every non-trivial capability where legacy code is relevant, Codex must compare at least these options before implementation:

1. existing new-repository core/package abstractions;
2. mature maintained open-source libraries or official SDKs/APIs;
3. user-owned legacy implementation or configuration;
4. a small new implementation that follows current Chem Compute contracts.

Selection criteria:

- scientific correctness and explicit method/evidence traceability;
- compatibility with package boundaries and core contracts;
- license and redistribution safety;
- maintenance activity and documentation quality;
- security posture, including secret handling and network behavior;
- testability with dry-run, fixture, parser replay, or mocked provider responses;
- dependency and deployment impact;
- ability to preserve provenance, artifact receipts, gates, and claim eligibility.

If a mature open-source or official provider path is better than the legacy implementation, prefer it. If the legacy implementation contains project-specific scientific behavior that public packages do not capture, extract that behavior under the new contracts. If neither is suitable, implement narrowly and record the rejection reasons.

## Reuse classification

Each candidate from legacy code must be assigned one of these classes before implementation.

| Class | Meaning | Allowed? | Typical target |
|---|---|---:|---|
| A | Adopt almost directly: pure utility, no old imports, no hidden side effects | Yes | `chem_compute_core` or engine package |
| B | Extract and adapt: valuable logic with old coupling that must be removed | Yes | engine package or `chem_compute_core` |
| C | Reimplement from behavior: old code is too coupled but behavior is valuable | Yes | new package under new contract |
| D | Use as test oracle or fixture only | Yes | tests, examples, datasets |
| E | Reject: old workflow/infrastructure duplicates new core | No production reuse | record in duplication ledger |

## What should be reused

Prefer reusing or adapting:

- robust VASP INCAR/KPOINTS/POSCAR/POTCAR builders when they are scientifically valid
- VASP OUTCAR/vasprun/log parsers and convergence/error detectors
- Gaussian input route builders, log parsers, frequency/TS/IRC checks, and recovery heuristics
- MD topology/trajectory preparation utilities, trajectory analysis rules, smoke-test fixtures, and sanity checks
- ML data featurization, dataset cleaning, uncertainty scoring, active-learning selection logic, and evaluation code
- CAS/artifact metadata lessons, but not duplicated CAS implementations
- remote execution command hardening lessons, but not duplicated runner frameworks
- validator rules and thresholds after conversion to method profiles and gate contracts
- test fixtures, golden outputs, fake logs, smoke calculation inputs, and known failure cases
- report content logic after separating rendering from scientific decision-making

## What must not be reused as-is

Do not reuse as production architecture:

- legacy package names such as `vasp_calculDFT`, `gaussian_automation`, `cas_md_automation`, or old `machine_learning` layout
- legacy import paths
- legacy CLI commands
- old `scripts` as production dependencies
- duplicated CAS/artifact stores
- duplicated provenance systems
- duplicated approval or authorization systems
- duplicated SSH/SLURM/remote runner frameworks
- duplicated schema registries or validator runtimes
- duplicated knowledge stores or memory systems
- giant service files that mix orchestration, I/O, science, reporting, and recovery

## Required extraction process

For every non-trivial legacy tool reuse, Codex must:

1. Identify the legacy path and summarize the useful behavior.
2. Identify OSS/official/current-repo alternatives and compare them using the best-option selection rule.
3. Classify the candidate as A, B, C, D, or E.
4. Select the new target package and component owner.
5. Check existing new-core abstractions before adding anything.
6. Remove legacy imports, package names, CLI assumptions, absolute paths, environment assumptions, secrets, and hidden global state.
7. Convert behavior to the correct new interface.
8. Add or migrate tests, including at least one golden fixture or behavioral assertion when possible.
9. Update `docs/execution/LEGACY_REUSE_LEDGER.md`.
10. Update `docs/execution/OSS_REUSE_LEDGER.md` when a third-party or official alternative was compared.
11. Update `docs/execution/COMPONENT_REGISTRY.md` or `INTERFACE_REGISTRY.md` if a new public component or interface appears.
12. Update `docs/execution/DUPLICATION_LEDGER.md` if a rejected duplicate was found.

## Production import rule

Production code must not import from a legacy repository, staging folder, old `scripts`, notebooks, tests, examples, or migration scratch space.

Temporary analysis or extraction material may live outside production packages. If a task needs a local staging area, use one of:

```text
scratch/legacy_analysis/
scratch/legacy_extracts/
```

These folders are not production packages and must not be imported by `packages/*`.

## Ownership mapping

| Legacy asset type | New owner |
|---|---|
| Cross-engine artifact addressing, receipts, provenance, gates | `chem_compute_core` |
| Shared remote command semantics, SSH/SLURM/local runner ports | `chem_compute_core` |
| VASP input/render/parser/recovery/science checks | `chem_compute_vasp` |
| Gaussian input/render/parser/recovery/science checks | `chem_compute_gaussian` |
| MD setup, engine adapters, trajectory analysis | `chem_compute_md` |
| ML dataset, training, registry, uncertainty, active learning | `chem_compute_ml` |
| Cross-engine route planning and active-learning campaigns | `chem_compute_campaign` |
| Literature, claims, hypotheses, memory, retrieval | `chem_compute_knowledge` / `chem_compute_lit` |
| Deployments, health checks, runner profiles, operational playbooks | `chem_compute_ops` |
| User-facing command surface | `chem_compute_cli` |

## Copying user-owned legacy code

If the legacy code is user-owned project code, Codex may copy and adapt implementation logic into the new repository when the task authorizes legacy reuse. Even then, the copied code must be transformed to the new architecture, tested, and recorded.

If the origin of any code is uncertain or comes from third-party projects, Codex must check license compatibility and record the source in `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md` before copying.

## Required PR report fields

Every PR that uses legacy material must include:

```text
Legacy paths inspected:
Legacy tools reused:
Alternatives compared:
Selected option and reason:
Reuse classification:
New target package:
Old coupling removed:
Tests or fixtures migrated:
Rejected duplicate infrastructure:
Ledger updates:
```

## Anti-patterns

Reject these patterns immediately:

- importing a legacy package to save time
- copying a legacy tool or configured provider because it already exists without comparing better current options
- recreating a legacy package tree under `packages/`
- preserving old CLI names because tests are easier that way
- building an engine-local artifact store because old code had one
- building an engine-local runner because old code had one
- keeping a 5,000+ line service file because it already worked
- copying validator scripts one-by-one instead of converting them to the gate registry
- copying old workflow state machines into engine packages instead of using campaign/core workflow contracts

## Final authority

When old code and new architecture disagree, the new architecture wins. When old code and a better maintained official/open-source/current implementation disagree, choose the better implementation path and record why. When old code contains validated scientific behavior that is still superior or uniquely project-specific, migrate that behavior into the new architecture and record the migration.
