# Architecture Map

## Purpose

This file is the repository navigation entry point. Use it to choose the smallest authoritative reading pack for a task. Do not use it as a full architecture description.

## Read when

- Starting any non-trivial Codex task.
- Choosing which contracts, ADRs, and registries to read.
- Checking whether a change belongs in core, an engine package, campaign, knowledge, lit, ops, or CLI.

## Do not use for

- Recording task status. Use `docs/execution/TASK_REGISTRY.md`.
- Recording execution evidence. Use `docs/execution/*_LEDGER.md`.
- Recording irreversible architecture decisions. Use `docs/adr/`.
- Describing implementation details. Use package docs, source, tests, and registries.

## Reading Flow

1. Read `AGENTS.md`.
2. Read this file.
3. Classify the work as `L0_trivial`, `L1_repair`, `L2_capability_slice`, or `L3_real_compute_or_infra` using `docs/03_CODEX_EXECUTION_PROTOCOL.md`.
4. For `L2_capability_slice` and `L3_real_compute_or_infra`, run `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py` with the task ID or capability ID when available.
5. Query the development-only design KB through `chem-design-kb` MCP or `tools/design_kb.py`; use returned pointers to select exact design-tree documents instead of loading the whole tree.
6. Find the matching task route below.
7. Read only the listed required documents, then add package-level `AGENTS.md`, relevant ADRs, and relevant registries.
8. If the task has an entry in `docs/execution/TASK_REGISTRY.md`, follow that entry's required reading pack over any generic route here.
9. If the task changes code, use `code-review-graph` for structural context and Serena for symbol-level navigation before reading broad source files.

Priority selection note: this map chooses the smallest reading pack; it does not choose the next task. Use the current priority lane and task rows in `docs/execution/TASK_REGISTRY.md` over generic routes here.

## System Map

Daily `assist`/`reproducible` MCP calls use the existing engine and runner
directly with operation-level safety checks. The research-decision path below
is opt-in `controlled` orchestration, not a prerequisite for ordinary use.

```text
User / Codex / API
  -> chem_compute_cli
      -> chem_compute_campaign
          -> ResearchDecisionPackage
          -> chem_compute_core.workflow
          -> chem_compute_core.plugin_registry
          -> chem_compute_vasp
          -> chem_compute_gaussian
          -> chem_compute_md
          -> chem_compute_ml
          -> chem_compute_knowledge
      -> chem_compute_ops

chem_compute_core
  -> PostgreSQL adapter port
  -> MinIO/S3 adapter port
  -> Qdrant adapter port
  -> NATS adapter port
  -> Redis adapter port
  -> Runner ports

Engine plugins
  -> external executables only through Runner
  -> artifacts only through ArtifactStore
  -> events only through Provenance/EventBus
```

The desktop design tree, `DOC_INDEX.yaml`, `.kb` vector index, and `chem-design-kb` MCP are development-time navigation aids only. They are required for Codex development context retrieval, but they are not product runtime dependencies and must not be imported or required by production packages. MCP tools are expanded when a capability slice needs them; MCP completeness is not a product capability promotion criterion by itself.

## Task Routes

| Task type | Required reading pack | Optional follow-up |
|---|---|---|
| Repository governance, execution process, or documentation routing | `docs/00_PROJECT_CHARTER.md`; `docs/02_ARCHITECTURE_INVARIANTS.md`; `docs/03_CODEX_EXECUTION_PROTOCOL.md`; `docs/execution/README.md`; `docs/execution/TASK_REGISTRY.md` | `docs/adr/`; `docs/templates/` |
| Core shared contracts or common infrastructure | `docs/01_TARGET_ARCHITECTURE.md`; `docs/02_ARCHITECTURE_INVARIANTS.md`; `docs/04_PACKAGE_BOUNDARIES.md`; `docs/execution/COMPONENT_REGISTRY.md`; `docs/execution/INTERFACE_REGISTRY.md` | `docs/05_DOMAIN_MODEL.md`; relevant schemas |
| Research decision, candidate route, method/modeling/parameter selection, or Mission-to-TaskGraph compilation | `docs/04_PACKAGE_BOUNDARIES.md`; `docs/07_WORKFLOW_DAG_CONTRACT.md`; `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`; `docs/12_VALIDATION_AND_GATE_CONTRACT.md`; `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\01_总系统\07_科研决策核心对象字段字典.md`; `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\10_科研调研_方案生成_方法参数决策层.md`; `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\02_控制与编排\11_候选科研路线生成_评分_选择规则.md`; `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\IMPLEMENTATION_QUEUE.yaml`; `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\08_实施规格\07_ACCEPTANCE_TEST_MATRIX.yaml` | `docs/execution/CAPABILITY_REGISTRY.md`; `docs/23_OPEN_SOURCE_REUSE_POLICY.md` |
| Engine plugin work for VASP, Gaussian, MD, or ML | `docs/02_ARCHITECTURE_INVARIANTS.md`; `docs/04_PACKAGE_BOUNDARIES.md`; `docs/06_ENGINE_PLUGIN_CONTRACT.md`; `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`; `docs/12_VALIDATION_AND_GATE_CONTRACT.md` | package `AGENTS.md`; engine ADRs |
| Campaign, workflow DAG, active learning, or cross-engine orchestration | `docs/04_PACKAGE_BOUNDARIES.md`; `docs/07_WORKFLOW_DAG_CONTRACT.md`; `docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md`; `docs/execution/COMPONENT_REGISTRY.md` | `docs/15_TEST_AND_EVIDENCE_CONTRACT.md` |
| Artifact, provenance, evidence, claim release, or self-repair governance | `docs/02_ARCHITECTURE_INVARIANTS.md`; `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`; `docs/12_VALIDATION_AND_GATE_CONTRACT.md`; `docs/15_TEST_AND_EVIDENCE_CONTRACT.md`; `docs/adr/ADR-0012-scientific-evidence-and-repair-governance.md` | governance schemas |
| Provider, secret, source, literature, or structure source integration | `docs/10_KNOWLEDGE_OS_CONTRACT.md`; `docs/17_SECURITY_AND_SECRETS.md`; `docs/19_EXTERNAL_REFERENCE_SOURCES.md`; `docs/execution/SOURCE_REGISTRY.md`; `docs/adr/ADR-0013-provider-secret-source-registry.md` | `docs/23_OPEN_SOURCE_REUSE_POLICY.md` |
| Legacy code inspection, extraction, or comparison | `docs/22_LEGACY_TOOL_REUSE_POLICY.md`; `docs/23_OPEN_SOURCE_REUSE_POLICY.md`; `docs/execution/LEGACY_REUSE_LEDGER.md`; `docs/execution/OSS_REUSE_LEDGER.md` | legacy source registry entry |
| Open-source dependency or official SDK selection | `docs/18_CODE_STYLE_AND_DEPENDENCY_POLICY.md`; `docs/23_OPEN_SOURCE_REUSE_POLICY.md`; `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`; `docs/execution/OSS_REUSE_LEDGER.md` | license/source docs |
| Real compute, runner, SSH, SLURM, queue, object-store writes, or migrations | `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `docs/16_OBSERVABILITY_AND_OPERATIONS.md`; `docs/execution/COMPUTE_RUN_REGISTRY.md`; `docs/adr/ADR-0007-real-compute-allowed-with-authorization.md` | authorization example |
| CLI behavior | `docs/04_PACKAGE_BOUNDARIES.md`; `docs/13_CLI_CONTRACT.md`; `docs/execution/INTERFACE_REGISTRY.md` | `packages/chem_compute_cli/AGENTS.md` |
| Data platform, storage, events, or projections | `docs/09_DATA_PLATFORM_CONTRACT.md`; `docs/16_OBSERVABILITY_AND_OPERATIONS.md`; `docs/02_ARCHITECTURE_INVARIANTS.md` | `docs/adr/ADR-0004-data-platform-postgres-minio-qdrant-nats-redis.md` |

## Ownership Boundaries

| Area | Owner | Must not own |
|---|---|---|
| Shared domain, workflow, artifact, provenance, policy, validation, authorization, runner ports, plugin registry | `chem_compute_core` | Engine-specific rendering/parsing |
| Public commands | `chem_compute_cli` | Scientific business logic |
| VASP, Gaussian, MD, ML engine behavior | engine packages | Cross-engine orchestration or duplicated core infrastructure |
| Campaign DAGs, hypothesis routing, active learning loops | `chem_compute_campaign` | Engine-specific command construction |
| Literature, memory, entity normalization, claims, retrieval | `chem_compute_knowledge`, `chem_compute_lit` | Raw unregistered provider usage |
| Deployment, runner profiles, health, operations | `chem_compute_ops` | Core contracts or engine logic |

## Forbidden Shortcuts

```text
engine -> database direct writes without core repository/service
engine -> another engine package
engine -> CLI business logic
engine -> scripts/tools
campaign -> raw VASP/Gaussian/MD command construction
controlled research orchestration -> executable TaskGraph or final domain input without ResearchDecisionPackage
production runtime -> desktop design tree / .kb vector index / Codex MCP registration
knowledge -> unregistered raw files
CLI -> direct scientific computation
```
