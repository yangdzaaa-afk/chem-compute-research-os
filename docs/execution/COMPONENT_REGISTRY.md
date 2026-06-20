# Component Registry

| Component | Package | Owner | Responsibility | Must not own |
|---|---|---|---|---|
| Domain models | chem_compute_core | core | IDs, tasks, runs, artifacts, gates, claims | engine-specific defaults |
| Method profile contracts | chem_compute_core | core | explicit versioned scientific defaults, validator gate references, citations, limitations | engine-local hidden defaults |
| Scientific system references | chem_compute_core | core | stable references for molecules, structures, trajectories, datasets | engine-specific structure manipulation |
| Workflow graph contracts | chem_compute_core | core | portable DAG nodes and edges for planning boundaries | workflow engine execution runtime |
| Source provider registry | chem_compute_core + docs/execution | core | source/provider identity, capabilities, auth scheme, license/rate notes, selected option rationale, and secret references | provider-specific API client implementation |
| Secret references | chem_compute_core | core | environment variable and future secret-manager references without storing secret values | secret values, credential rotation, or provider-specific auth flows |
| Evidence ledger | chem_compute_core | core | evidence records, evidence levels, claim eligibility ceilings, source artifact and gate references | claim release policy or storage implementation |
| Claim release policy | chem_compute_core | core | state eligibility rules for draft, internal review, accepted, and external release claims | human review workflow UI |
| Scientific rule kernel | chem_compute_core | core | versioned references to scientific rules, gates, method profiles, and claim release policy | engine-specific scientific defaults |
| Reference state | chem_compute_core | core | immutable reference snapshot binding rule kernel, evidence ledger, release policy, and method profiles | mutable runtime cache |
| Self-repair governance | chem_compute_core | core | repair attempts, diff records, rollback plans, validation levels, and capability promotion contracts | automatic code mutation or production deployment |
| Plugin registry | chem_compute_core | core | discover and register engine plugins | engine execution logic |
| Artifact store port | chem_compute_core | core | content-addressed artifact contract | VASP/Gaussian parsing |
| Provenance model | chem_compute_core | core | event and lineage model | literature extraction specifics |
| Dry-run evidence packet builder | chem_compute_core | core | assemble existing artifact receipts, provenance events, and dry-run evidence records for contract validation | artifact storage, CAS, event bus, runner, or scientific claim release |
| No-op runner flow | chem_compute_core | core | local no-external-compute runner contract, authorization gate, resource budget gate, no-op run receipt, log artifact receipt metadata, provenance events, and compute-run registry entry formatting | SSH, SLURM, real executables, object-store writes, database writes, queue consumers, artifact storage, or engine-specific execution logic |
| Campaign dry-run orchestration | chem_compute_campaign | campaign | build an inspectable dry-run workflow graph, resolve an engine through core plugin registration, validate/render through the engine contract, submit through the core no-op runner flow, and bind run evidence to a draft claim | workflow engine runtime, queue, knowledge store, direct engine command construction, real compute, artifact storage, database/object-store writes, or accepted/external claim release |
| Knowledge dry-run claim projection | chem_compute_knowledge | knowledge | project a hypothesis, evidence record, draft claim, claim release policy, and claim-support gate into an inspectable in-memory graph using core contracts | persistent knowledge store, graph database, vector store, artifact store, provenance system, claim release promotion, real compute, or engine/campaign execution |
| CLI campaign dry-run vertical slice | chem_compute_cli + chem_compute_campaign | cli / campaign | expose `chem-compute campaign dry-run` as machine-readable JSON while delegating literature preview, plugin registration, no-op run receipt, evidence, draft claim, and knowledge projection composition to a campaign-owned helper | CLI-owned scientific logic, legacy CLIs, duplicated workflow engines, live provider calls, real compute, persistent stores, queues, or accepted/external claim release |
| CLI campaign plan JSON-spec dry-run | chem_compute_cli + chem_compute_campaign | cli / campaign | expose `chem-compute campaign plan --spec` as machine-readable JSON while delegating JSON-spec validation and inspectable workflow planning to a campaign-owned helper using core `WorkflowGraph` and `CalculationTask` contracts | CLI-owned scientific logic, provider calls, plugin renderer calls, runner submission, legacy CLIs, duplicated workflow/spec engines, persistent stores, queues, or claim release |
| VASP OSZICAR fixture replay parser | chem_compute_vasp | vasp | fixture-only replay parser for synthetic OSZICAR energy rows, parsed result extraction, parser-quality gating, and parser-replay evidence generation | real compute, engine-wide parser infrastructure, or claim-release promotion |
| CLI | chem_compute_cli | cli | public `chem-compute` commands | scientific business logic |
| VASP plugin | chem_compute_vasp | vasp | no-real-compute `VaspEngine` skeleton, explicit dry-run method profile, VASP task/profile validation, dry-run input bundle rendering, parser fixture replay entrypoint, and future VASP rendering/parsing/recovery | common runtime systems, real compute authorization, runner implementations, artifact store, provenance store, CLI, or campaign planning |
| Gaussian plugin | chem_compute_gaussian | gaussian | Gaussian rendering/parsing/recovery | common runtime systems |
| MD plugins | chem_compute_md | md | MD system/trajectory/analysis | common runtime systems |
| ML workflows | chem_compute_ml | ml | training/inference/uncertainty | independent artifact store |
| Campaign planner | chem_compute_campaign | campaign | cross-engine DAG and active learning | engine parser/renderers |
| Knowledge OS | chem_compute_knowledge | knowledge | claims, hypotheses, memory, retrieval | compute runner |
| Literature ingestion | chem_compute_lit | literature | source adapters and document quality | claim release without gates |
| Ops | chem_compute_ops | ops | health, deployment, runner profiles | scientific defaults |
| Legacy tool reuse governance | docs/execution + docs/22 | architecture | classification and ledger for extracting useful old tools without old architecture | production code or old imports |
| OSS reuse governance | docs/execution + docs/23 | architecture | search-first external implementation review, license checks, dependency/adaptation decisions, reuse ledger | unrecorded runtime dependency decisions |
| Repository contract verifier | tools | architecture | required-file checks, schema metadata checks, package import/dependency boundaries, single public CLI surface | scientific implementation or runtime execution |
