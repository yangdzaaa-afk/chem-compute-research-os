# 23 Open Source Reuse Policy

## Purpose

This repository must minimize reinvention. When Codex implements a capability that is not a deliberate differentiator of Chem Compute Research OS, it must first look for mature open-source implementations, official libraries, reference parsers, workflow engines, adapters, schemas, and test fixtures.

The goal is to reuse proven work while preserving this repository's architecture boundaries, provenance rules, license compliance, and scientific traceability.

## Core rule

Before implementing any non-trivial feature, Codex must perform an open-source reuse check.

A non-trivial feature includes, but is not limited to:

- file parsers
- input writers
- workflow/DAG primitives
- scheduler adapters
- retry and recovery frameworks
- object-store clients
- provenance/event models
- molecular structure manipulation
- trajectory analysis
- quantum chemistry output parsing
- VASP input/output handling
- Gaussian input/output handling
- ML feature generation
- active-learning acquisition logic
- literature retrieval or citation processing
- schema validation
- CLI helpers
- visualization or report generation
- security, secret scanning, and audit helpers

If Codex decides to implement such a feature from scratch, it must record why reuse was rejected.

## Search-first requirement

For every non-trivial implementation task, Codex must search for existing implementations before coding.

The search must cover at least:

1. official documentation or official repositories;
2. established scientific Python packages;
3. maintained open-source projects in the same domain;
4. existing internal legacy tools, if relevant;
5. package metadata, release status, and license evidence.

Search terms must be recorded in `docs/execution/OSS_REUSE_LEDGER.md`.

When a user-owned legacy implementation exists, it is evaluated as one candidate, not as the default winner. If the official SDK/API or a mature open-source package is safer, better maintained, scientifically clearer, or easier to integrate under Chem Compute contracts, prefer that option and record why the legacy path was not selected.

## Allowed reuse modes

Codex may use open-source work in one of these modes:

| Mode | Meaning | Example |
|---|---|---|
| dependency | add the package as a dependency and call its public API | use `pymatgen` for VASP I/O |
| optional dependency | integrate behind an adapter and fail gracefully if unavailable | use `MDAnalysis` for trajectory analysis |
| adapter | wrap an external API behind a Chem Compute port | wrap `ASE` calculators |
| behavior reference | study behavior and reimplement using new architecture | recovery state machine inspired by custodian |
| test fixture/oracle | use documented examples or public sample outputs to validate behavior | parser golden-output tests |
| vendor-copy | copy code into this repository | only with explicit approval, compatible license, attribution, and NOTICE update |

Prefer dependency, optional dependency, adapter, or behavior reference. Avoid vendor-copy unless there is a clear reason and the license obligations are satisfied.

## License compliance rules

Codex must not copy or vendor code unless the license is known, compatible, and recorded.

Required checks:

- identify the upstream project URL;
- identify the license from the repository license file or official package metadata;
- classify the license as permissive, weak copyleft, strong copyleft, proprietary, unknown, or no-license;
- preserve attribution and notices when required;
- update `NOTICE` or `THIRD_PARTY_NOTICES.md` if code is copied or substantial implementation detail is derived;
- avoid GPL/AGPL/copyleft contamination unless an explicit ADR approves it;
- treat public repositories with no license as not reusable for code copying;
- record transitive dependency concerns when adding dependencies.

Open-source means the license grants rights to use, modify, and redistribute. A public repository without a license is not automatically reusable.

## Architecture boundary rules

Open-source reuse must not bypass Chem Compute boundaries.

External packages must be integrated through the correct owner package:

| Capability | Owning package |
|---|---|
| shared domain model, provenance, artifact, gates | `chem_compute_core` |
| public CLI | `chem_compute_cli` |
| VASP domain logic | `chem_compute_vasp` |
| Gaussian domain logic | `chem_compute_gaussian` |
| MD domain logic | `chem_compute_md` |
| ML/active learning | `chem_compute_ml` |
| cross-engine campaigns | `chem_compute_campaign` |
| literature and knowledge graph | `chem_compute_lit` / `chem_compute_knowledge` |
| deployment and operations | `chem_compute_ops` |

Do not let an external library define the whole application architecture unless an ADR explicitly approves that decision.

## Preferred scientific open-source references

Codex should consider these projects before writing equivalent functionality:

| Domain | Preferred references |
|---|---|
| atomistic structures and calculators | ASE |
| materials structures, VASP I/O, transformations | pymatgen |
| workflow composition | jobflow, atomate2, FireWorks, AiiDA concepts |
| error handling and recovery | custodian |
| quantum chemistry parsing | cclib |
| trajectory analysis | MDAnalysis, MDTraj |
| MD engines and APIs | OpenMM, GROMACS tools, LAMMPS Python interfaces |
| cheminformatics | RDKit |
| ML pipelines | scikit-learn, PyTorch, PyTorch Lightning concepts, MLflow concepts |
| hyperparameter and active learning tooling | Optuna, modAL concepts, BoTorch concepts |
| schema and validation | Pydantic, JSON Schema |
| workflow orchestration services | Temporal concepts, Prefect/Dagster concepts only if ADR-approved |
| data/versioning | DVC concepts, LakeFS concepts, content-addressed storage patterns |
| knowledge/literature | Crossref, OpenAlex, Semantic Scholar APIs, CSL tooling |

This list is not exhaustive. Codex must still search current sources before implementation.

## Dependency acceptance criteria

A new dependency may be accepted only when:

- it has a clear license;
- it is actively maintained or stable enough for scientific use;
- it solves a real need better than an internal implementation;
- it can be isolated behind a Chem Compute interface;
- it does not force legacy architecture or incompatible global state;
- it does not require secrets at import time;
- it can be tested in dry-run mode;
- optional heavy dependencies are declared as extras and lazily imported;
- deployment impact is documented.

## Rejection criteria

Reject reuse when:

- license is unknown, absent, proprietary, incompatible, or unreviewed;
- the project is abandoned and security-sensitive;
- it requires changing Chem Compute package boundaries;
- it couples engine logic to CLI, database, scheduler, or artifact store;
- it requires real compute during import or basic tests;
- it makes outputs scientifically opaque;
- it prevents provenance capture;
- it duplicates a core capability that already exists in `chem_compute_core`.

## Required ledger update

Every open-source reuse check must update `docs/execution/OSS_REUSE_LEDGER.md` with:

- task ID;
- feature being implemented;
- search date;
- search terms;
- projects considered;
- selected option;
- rejected options and reasons;
- license evidence;
- integration mode;
- owner package;
- dependency or vendoring impact;
- tests added;
- remaining risk.

If a new dependency is accepted, also update `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`.

If a project-level architecture decision is affected, add or update an ADR.

## PR requirements

Every PR that adds a non-trivial implementation must include:

```text
Open-source reuse check performed: yes/no
Search terms:
Projects considered:
Selected reuse mode:
License checked:
Dependency registry updated: yes/no/not applicable
OSS reuse ledger updated: yes/no
Reason for from-scratch implementation, if any:
```

## Relationship to legacy reuse

Legacy-code reuse and open-source reuse are separate but complementary.

- Use `docs/22_LEGACY_TOOL_REUSE_POLICY.md` for user-owned old repository assets.
- Use this document for third-party open-source assets.
- If both sources are relevant, compare them and record both in the corresponding ledgers.

The preferred outcome is usually:

1. use a maintained open-source library for commodity or standard functionality;
2. port user-owned legacy domain logic only where it encodes project-specific scientific decisions;
3. implement new code only for Chem Compute-specific orchestration, provenance, policy, or Research OS behavior.

For any capability found in both legacy code and external projects, the PR must state the selected option and the rejected alternatives. The decision should optimize for the best production implementation, not for minimizing migration effort.
