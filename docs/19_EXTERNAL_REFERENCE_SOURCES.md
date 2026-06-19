# 19 External Reference Sources

This document lists external sources used to justify architecture choices. Prefer official documentation and primary project docs.

## Codex

- OpenAI Codex AGENTS.md guide: repository-level instructions and directory-level guidance.
- OpenAI Codex best practices: validation, agent workflow, and repo guidance.
- OpenAI Codex subagents: parallel exploration and specialized subagents.

## Python tooling

- Astral uv workspace documentation: multi-package monorepo with one lockfile and isolated package dependencies.
- Typer documentation: type-hint-based CLI.
- Pydantic documentation: runtime validation and serialized data contracts.

## Data platform

- PostgreSQL current documentation: authoritative relational source of truth and full text capabilities.
- MinIO AIStor documentation: S3-compatible object store deployment profile.
- Qdrant documentation: vector search and hybrid retrieval.
- NATS JetStream documentation: durable message persistence and replay.
- Redis documentation: cache, locks, rate limits, and short-lived coordination.

## Scientific workflow inspiration

- jobflow documentation: Python Job/Flow workflow composition.
- custodian documentation: error handlers and recovery model, especially VASP.
- AiiDA documentation: provenance graph, workflow engine, reproducibility.
- ASE calculator documentation: Atoms plus Calculator abstraction.


## Open-source reuse and license compliance

- Open Source Initiative license list and Open Source Definition: license status and rights baseline.
- GitHub Choose a License guidance: practical license comparison and obligations.
- SPDX license identifiers and license text references when recording dependencies.

## Additional scientific packages to check before implementation

- pymatgen: materials data structures, transformations, VASP input/output.
- cclib: quantum chemistry log parsing.
- MDAnalysis and MDTraj: trajectory handling and analysis.
- RDKit: cheminformatics, molecular fingerprints, conformer generation.
- OpenMM, GROMACS, and LAMMPS Python tooling: MD execution and analysis integration.
- scikit-learn, PyTorch, Optuna, BoTorch, MLflow concepts: ML and active-learning workflows.
- Crossref, OpenAlex, Semantic Scholar, and CSL tooling: literature metadata, citation, and knowledge ingestion.

## Provider and secret registry references

- The Twelve-Factor App config principle: environment-specific configuration belongs outside code and should be supplied through the environment.
- OpenAPI security scheme concepts: provider authentication schemes should be explicit, such as API key, bearer token, OAuth2, basic auth, SSH key, or none.
- Backstage software catalog concepts: source/provider registries should describe ownership, capabilities, lifecycle, and integration boundaries.
- HashiCorp Vault concepts: future secret-manager adapters should reference secrets without exposing values and should support rotation.

## License rule

These sources may inspire architecture. Do not copy code without recording the source, checking license compatibility, and documenting the copied portion.
