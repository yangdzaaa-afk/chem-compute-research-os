# Component Registry

| Component | Package | Owner | Responsibility | Must not own |
|---|---|---|---|---|
| Domain models | chem_compute_core | core | IDs, tasks, runs, artifacts, gates, claims | engine-specific defaults |
| Plugin registry | chem_compute_core | core | discover and register engine plugins | engine execution logic |
| Artifact store port | chem_compute_core | core | content-addressed artifact contract | VASP/Gaussian parsing |
| Provenance model | chem_compute_core | core | event and lineage model | literature extraction specifics |
| CLI | chem_compute_cli | cli | public `chem-compute` commands | scientific business logic |
| VASP plugin | chem_compute_vasp | vasp | VASP rendering/parsing/recovery | common runtime systems |
| Gaussian plugin | chem_compute_gaussian | gaussian | Gaussian rendering/parsing/recovery | common runtime systems |
| MD plugins | chem_compute_md | md | MD system/trajectory/analysis | common runtime systems |
| ML workflows | chem_compute_ml | ml | training/inference/uncertainty | independent artifact store |
| Campaign planner | chem_compute_campaign | campaign | cross-engine DAG and active learning | engine parser/renderers |
| Knowledge OS | chem_compute_knowledge | knowledge | claims, hypotheses, memory, retrieval | compute runner |
| Literature ingestion | chem_compute_lit | literature | source adapters and document quality | claim release without gates |
| Ops | chem_compute_ops | ops | health, deployment, runner profiles | scientific defaults |

| Legacy tool reuse governance | docs/execution + docs/22 | architecture | classification and ledger for extracting useful old tools without old architecture | production code or old imports |

| OSS reuse governance | docs / execution | Search-first external implementation review, license checks, dependency/adaptation decisions, reuse ledger | `docs/23_OPEN_SOURCE_REUSE_POLICY.md`, `docs/execution/OSS_REUSE_LEDGER.md` | active |
