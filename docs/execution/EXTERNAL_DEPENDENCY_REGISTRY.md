# External Dependency Registry

| Package/System | Type | Owning package | Purpose | Runtime/optional | License note | Source | Status |
|---|---|---|---|---|---|---|---|
| uv | tool | repo | workspace package/environment manager | dev/runtime tool | check before release | Astral official docs | accepted |
| Pydantic | Python package | core / campaign | boundary validation models, including C2 research-decision intake models | runtime | check before release | official docs and locked package metadata | accepted |
| ASE 3.29.x | Python package | chem_compute_core | general atomistic `Atoms` and structure I/O interoperability behind the lazy `structure` extra | optional runtime / adapter | LGPL-2.1-or-later; no vendoring | ASE official repository, documentation, PyPI metadata, and installed metadata | accepted; locked at 3.29.0 in PROM-T0017; not a canonical topology or scientific-decision authority |
| Pint 0.25.x | Python package | chem_compute_core | explicit unit parsing and conversion behind the lazy `structure` extra | optional runtime / adapter | BSD; no vendoring | Pint official repository, documentation, PyPI metadata, and installed metadata | accepted; locked at 0.25.3 in PROM-T0017; unit policy and required units remain Chem Compute gates |
| pymatgen 2026.5.x | Python package | chem_compute_core | periodic materials, CIF/POSCAR conversion, cells, periodic boundaries, and VASP I/O behind the lazy `structure` extra | optional runtime / adapter | MIT; no vendoring | Materials Project pymatgen repository, documentation, PyPI metadata, and installed metadata | accepted; locked at 2026.5.4 in PROM-T0017; third-party structures stay inside adapters |
| RDKit 2026.3.x | Python package | chem_compute_core | molecular formats, chemical graph, bond topology, standardization, and conformer interoperability behind the lazy `structure` extra | optional runtime / adapter | BSD-3-Clause; no vendoring | RDKit official repository, documentation, PyPI metadata, and installed metadata | accepted; locked at 2026.3.4 in PROM-T0017; cannot silently choose charge, spin, protonation, conformation, or scientific status |
| Typer | Python package | cli | public CLI | runtime | check before release | official docs | accepted |
| PostgreSQL 18.x | service | chem_compute_ops / ops/data | authoritative metadata/provenance adapter target | runtime | PostgreSQL License | official PostgreSQL docs and official Docker image metadata | accepted; isolated loopback PostgreSQL 18.4 migration/write/read/rollback validated in PROM-T0025, shared TLS/HA/backups/restore/monitoring remain gated |
| psycopg 3.3.x | Python package | chem_compute_ops | official synchronous PostgreSQL client behind the metadata-store adapter | runtime / adapter | LGPL-3.0-only; no vendoring | psycopg official docs, PyPI and installed metadata | accepted; `psycopg[binary]>=3.3.4,<4`, locked and B-drive installed at 3.3.4 in PROM-T0025; third-party connection/SQL objects stay inside ops |
| boto3 / botocore 1.43.x | Python package | chem_compute_ops | official AWS S3-compatible client behind the retained artifact-store adapter | runtime / adapter | Apache-2.0; no vendoring | AWS boto3/botocore official docs, PyPI, lock, and installed metadata | accepted; `boto3>=1.43.51,<2`, locked and B-drive installed at 1.43.51 in PROM-T0026; third-party clients/responses stay inside ops |
| MinIO/AIStor or S3-compatible store | service | ops/data | authoritative artifact lake target | runtime | MinIO community server AGPL-3.0; deployment terms must be reviewed before release | MinIO official docs and pinned image metadata | accepted; isolated loopback MinIO `RELEASE.2025-09-07T16-13-09Z` digest `sha256:a1a8bd4ac40ad7881a245bab97323e18f971e4d4cba2c2007ec1bedd21cbaba2` validated versioning, object lock, retention, refusal, rollback, and cleanup in PROM-T0026; shared TLS/HA/replication/backup/operations remain gated |
| Qdrant | service | ops/data | vector retrieval | runtime | check before release | official docs | accepted |
| NATS JetStream 2.14.3 | service | ops/data | durable event stream | runtime | Apache-2.0; official release archive verified against published SHA256SUMS | NATS official docs and `nats-io/nats-server` releases | accepted; local loopback v9 registration/ACL/publish/restart/retention tested in PROM-T0009, shared deployment still gated |
| nats-py 2.15.x | Python package | chem_compute_ops | official async NATS JetStream client behind the core event-bus port | runtime | Apache-2.0 | `nats-io/nats.py`, official API docs, and PyPI metadata | accepted; locked at 2.15.0 in PROM-T0009 |
| Redis | service | ops/data | cache/leases/rate limit | runtime | check before release | official docs | accepted |
| pre-commit | Python package/tool | repo | local commit-time quality gates | dev | MIT license, check before release | official docs | accepted |
| mcp | Python package | tools/mcp | official MCP stdio protocol/server SDK for project-owned Codex MCP servers | dev / developer-tool runtime | Apache-2.0 metadata to verify before release | Model Context Protocol official docs and PyPI package metadata | accepted |
| cclib in main Python | Python package | gaussian / tools/mcp | Gaussian and QC log/fchk parsing through MCP toolkit adapters | developer-tool runtime | check before release | audited local main-Python environment and project tool audit | accepted |
| RDKit/OpenBabel-class structure tooling in main Python | Python packages/tools | structure / gaussian / tools/mcp | SMILES, conformers, connectivity, atom-order, and structure conversion helpers for Gaussian workflows | developer-tool runtime | package-specific license check required before production adoption | audited local main-Python environment and project tool audit | accepted only as historical developer-tool availability; PROM-T0017 separately accepts RDKit and rejects GPL Open Babel as a core production dependency |
| basis-set-exchange | Python package | gaussian / method-advisor / tools/mcp | basis set and ECP lookup/audit support for Gaussian input generation and method advice | developer-tool runtime | check before release | audited local main-Python and optking environments | accepted |
| QCEngine/geomeTRIC/optking/xTB/morfeus environment | D: conda environment | gaussian / structure / method-advisor / tools/mcp | lightweight local QC optimization, descriptors, and method-helper support without putting heavy solver stacks into the project venv | developer-tool runtime | check before release | `D:\ProgramData\chem-tools\conda-envs\optking` audit | accepted |
| Gaussian/16.A03 remote module | remote system/toolchain | gaussian / remote-ops / tools/mcp | remote `g16`, `formchk`, `cubegen`, `chkchk`, and `newzmat` utility execution through SSH/module wrappers | remote developer-tool runtime | licensed cluster software; use only where authorized | `yzw-cluster` module/tool audit | accepted |


## Candidate dependencies to evaluate before implementing related functionality

These are not automatically accepted dependencies. They are preferred candidates that Codex must evaluate during the open-source reuse check. Acceptance requires license evidence, fit analysis, and package-boundary review.

| Candidate | Domain | Likely owner package | Potential use | Default mode | Status |
|---|---|---|---|---|---|
| ASE | atomistic structures/calculators | core / engine adapters | Atoms model bridge, calculators, input/output helpers | optional dependency / adapter | accepted in PROM-T0017; see accepted registry above |
| pymatgen | materials/VASP | vasp / core structures | VASP I/O, structures, transformations | dependency or optional dependency | accepted in PROM-T0017; see accepted registry above |
| cclib | quantum chemistry parsing | gaussian | Gaussian and other QC log parsing | dependency / adapter | candidate |
| MDAnalysis | trajectory analysis | md | topology and trajectory analysis | optional dependency | candidate |
| MDTraj | trajectory analysis | md | trajectory analysis and features | optional dependency | candidate |
| RDKit | cheminformatics | core / engine adapters | molecules, chemical graph, topology, standardization, conformers | optional dependency / adapter | accepted in PROM-T0017; see accepted registry above |
| OpenMM | MD engine | md | MD execution and simulation setup | optional dependency / adapter | candidate |
| custodian | recovery | vasp / gaussian / core patterns | error handling and recovery behavior | behavior reference or dependency | candidate |
| jobflow | workflow | campaign | job/flow inspiration or optional integration | behavior reference unless ADR-approved | candidate |
| AiiDA | provenance/workflow | core / ops concepts | provenance and workflow concepts | behavior reference unless ADR-approved | candidate |
| Optuna | optimization | ml / campaign | hyperparameter and campaign optimization | optional dependency | candidate |
| BoTorch | Bayesian optimization | ml / campaign | acquisition and Bayesian active learning | optional dependency | candidate |
| Crossref/OpenAlex/Semantic Scholar clients | literature | lit / knowledge | metadata and literature retrieval | adapter | candidate |
| Materials Project API client | structure/materials | lit / knowledge / campaign | structure and materials metadata retrieval | adapter | candidate |
| PubChem / NCBI clients | molecule/literature | lit / knowledge | molecule and metadata retrieval | adapter | candidate |
| RCSB PDB APIs | structure/biomolecular | lit / knowledge | biomolecular structure retrieval | adapter | candidate |
| OpenAPI-generated clients | provider adapters | package-specific | typed provider clients when official specs are available | optional generated adapter | candidate |
| Vault / cloud secret managers | secrets | ops / core refs | production secret resolution behind `SecretRef` | future adapter | candidate |
