# Legacy Reuse Ledger

TASK-0255--0258 (2026-10-21): compared user-owned direct-SSH project `zzh-recovery-20261020/gate_library.py` read-only against current Chem Compute daily operations, official Slurm and ASE. Retained project requirements as acceptance cases (final electronic/ionic force, fixed parent, H ownership, local frequency); selected generalized ASE geometry/thermochemistry and current shared executor/authorization instead of copying the project-specific 157-atom indexing, hosts, MPI ranks, retries, runner or workflow architecture. No legacy package import, compatibility CLI or code copy.

This ledger records every meaningful reuse, adaptation, rejection, or behavioral migration from legacy repositories.

| ID | Date | Legacy path | Candidate summary | Class | New target | Action | Tests/fixtures | Coupling removed | Status | PR/task |
|---|---|---|---|---|---|---|---|---|---|---|
| LR-0059 | 2026-07-18 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\tests\fixtures\execution_handoff_evidence_package\vasp_adsorption_scan.evidence_package.json`; related legacy evidence-package path inventory was searched read-only | The old VASP handoff fixture records metadata refs and explicit execution/science prohibitions, but has no durable artifact readback, shared provenance/evidence-store binding, parser/reference/convergence qualification, or product result ceiling | D/E | `packages/chem_compute_vasp/src/chem_compute_vasp/product_evidence.py`; existing core ArtifactStore/ProvenanceStore/EvidenceStore ports | retain the old fixture only as boundary evidence that metadata handoff is insufficient; reject its schema/workflow as production architecture and implement the designed VASP domain composition over current shared contracts. No legacy code, fixture, import, CLI, path convention, store, runner, or compatibility layer is copied. | `TEST-0719`; exact refusal matrix and shared-store canonical round trip in the required VASP+ops selector | legacy engine-local handoff schema, path refs, workflow/service authority, metadata-only success, duplicate evidence/provenance/store logic, direct execution controls, old imports/CLI, and compatibility behavior remain excluded | accepted | PROM-T0030 / INIT-0317 |
| LR-0058 | 2026-07-18 | Prior VASP input-set bridge and legacy VASP workflow references already recorded in `LR-0031` and the design-tree crosswalk; no legacy source package was reopened for PROM-T0029 | Legacy input-set writers, engine-local POTCAR handling, implicit method defaults, mutable run directories, and direct scheduler paths would bypass the current shared approval, authorization, and RunnerPort boundaries | C/E | `packages/chem_compute_vasp/src/chem_compute_vasp/materialization.py`; `IF-0157`; `capability.vasp.final_input_materialization` | used legacy behavior only as rejection/boundary context; selected the current explicit renderer/approval/authorization contracts and a narrow atomic writer. No legacy code, import path, CLI, POTCAR content, compatibility layer, or workflow architecture was copied. | `TEST-0717`; VASP materialization refusal/success tests, authorized local hash readback, package/core selectors, Ruff, compile, repository and diff checks | legacy engine-local input stores, implicit scientific defaults, direct POTCAR access, mutable path/runner coupling, old imports/CLI, direct SSH/Slurm/subprocess calls, claim release, and unsupported production promotion remain excluded | accepted | PROM-T0029 / INIT-0316 |
| LR-0057 | 2026-07-18 | Prior inspected legacy VASP/Gaussian/MD/ML knowledge, embedding, artifact, and storage records plus `LR-0002`, `LR-0031`, `LR-0032`, `LR-0033`, `LR-0055`, and `LR-0056`; no legacy source package was reopened because no suitable production Qdrant adapter was registered there | Legacy engine-local vector stores, embedding registries, direct remote clients, mutable collection names, hidden credentials, and copied retrieval frameworks would duplicate the current core-owned vector, authorization, evidence-source, artifact, and rollback boundaries | E | `chem_compute_core.vector_index.v1`; `chem_compute_ops.QdrantVectorIndexAdapter` | rejected legacy vector/index framework, credentials, import path, CLI, direct engine client, mutable alias, compatibility, and embedding-default reuse; selected official Qdrant/qdrant-client/zstandard behavior behind current Chem Compute contracts. No old code, fixture, path convention, secret, collection profile, or package was copied. | `TEST-0715`; explicit distance/profile tests, authorization-before-secret/client refusal, isolated Qdrant rebuild/idempotency/snapshot/exact rollback, preserved v1/v2 failures, v3 source/artifact traceability and cleanup | engine-owned indexes, hidden hosts/credentials, direct network calls, duplicate authorization/storage systems, implicit scientific or embedding defaults, old import/CLI compatibility, shared-production claims, semantic-quality claims, claim release, and unsupported promotion remain excluded | accepted | PROM-T0027 / INIT-0314 |
| LR-0056 | 2026-07-18 | Prior inspected legacy VASP/Gaussian/MD/ML artifact and storage records plus `LR-0002`, `LR-0031`, `LR-0032`, `LR-0033`, and `LR-0055`; no legacy source package was reopened because no production S3/MinIO adapter was registered there | Legacy engine-local upload/download helpers, credentials, direct S3 calls, mutable paths, overwrite/delete behavior, and copied storage frameworks would duplicate the current core-owned artifact, authorization, manifest, receipt, and rollback boundaries | E | `chem_compute_core.artifact_store.v1`; `chem_compute_ops.S3ArtifactStoreAdapter` | rejected legacy framework, credential, import path, CLI, direct S3, overwrite/delete, compatibility, and engine-owned storage reuse; selected official S3/boto3 and pinned MinIO behavior behind current Chem Compute contracts. No old code, fixture, path convention, secret, bucket profile, or package was copied. | `TEST-0714`; credential-free profile, authorization-before-secret/client, isolated MinIO version/checksum/retention/refusal/exact rollback, preserved v1 failure, and v2 cleanup evidence | engine-owned object stores, hidden credentials/hosts/buckets, direct network calls, duplicate content-addressing/authorization systems, old import/CLI compatibility, mutable overwrite/delete assumptions, shared-production claims, scientific state, claim release, and unsupported promotion remain excluded | accepted | PROM-T0026 / INIT-0313 |
| LR-0055 | 2026-07-17 | Prior inspected legacy VASP/Gaussian/MD/ML and orchestration/storage records; no legacy source package was reopened because no PostgreSQL metadata adapter was registered there | Legacy engine-local persistence, migration helpers, credentials, mutable state, direct database calls, or copied workflow storage would duplicate the current core-owned metadata, authorization, receipt, replay, and storage boundaries | E | `chem_compute_core.metadata_store_profile.v1`; `chem_compute_ops.PostgresqlMetadataStoreAdapter` | rejected legacy framework, schema, credentials, import path, CLI, direct database call, and compatibility reuse; selected official PostgreSQL/psycopg behavior behind current Chem Compute contracts. No old code, fixture, path convention, secret, migration, or package was copied. | `TEST-0713`; credential-free profile, authorization-before-connect, isolated PostgreSQL 18 migration/idempotency/drift/write/read/rollback, and cleanup evidence | engine-owned state stores, hidden credentials/hosts, direct database calls, duplicate migration/authorization systems, old import/CLI compatibility, shared-data assumptions, scientific state, claim release, and unsupported promotion remain excluded | accepted | PROM-T0025 / INIT-0312 |
| LR-0054 | 2026-07-17 | Prior inspected-path records `LR-0002`, `LR-0031`, `LR-0032`, and `LR-0033`; no legacy source package was reopened for PROM-T0017 | Legacy pymatgen input-set bridges, structure/molecule provider registries, fetch/cache/global-state behavior, canonicalization, and engine-coupled conversion paths are relevant only as boundary and failure-mode references | C/E | future lazy `chem_compute_core` periodic/molecular/atomistic/unit adapters over existing canonical contracts | used prior behavior evidence only; no code, fixture, import path, CLI, cache, provider framework, state, conversion framework, or compatibility layer copied. Selected maintained pymatgen/RDKit/ASE/Pint public APIs behind Chem Compute contracts and rejected legacy or engine-owned canonical authority. | `TEST-0705`; dependency lazy-load and real-library behavior tests `5 passed`; full core `513 passed, 1 warning` | legacy package imports, direct engine/runtime coupling, provider/cache/global state, filesystem materialization, implicit atom/topology/scientific decisions, old CLI/path conventions, direct runner behavior, and compatibility surfaces remain excluded | accepted | PROM-T0017 / INIT-0304 |
| LR-0053 | 2026-07-16 | Existing queue/state/recovery rejection evidence in `LR-0039`, `LR-0045`, `LR-0050`, `LR-0051`, and `LR-0052`; no legacy source package was reopened | Legacy engine-local workers, mutable queue state, direct runner dispatch, and local retry loops would duplicate the current lifecycle bus, authorization, receipt, recovery, and campaign ownership | E | `chem_compute_ops.NatsLifecycleEventConsumer`; current core lifecycle and authorization contracts | rejected legacy queue/worker/state/runner framework, import, CLI, compatibility, and hidden-side-effect reuse; selected official NATS durable pull semantics plus a narrow ops adapter and injected external effect receipts. Prior task-specific legacy reviews were sufficient, so no old source path, code, fixture, broker profile, or consumer behavior was copied. | `TEST-0700`; authorization, config-drift, ACK-after-receipt, replay-dedup, NAK, shutdown, rollback, required ops `188 passed`, and final real loopback acceptance | engine-owned queues, direct SSH/SLURM/subprocess and recovery dispatch, hidden credentials/hosts, mutable global state, transport-as-authority, old import/CLI compatibility, claim release, and unsupported promotion remain excluded | accepted | PROM-T0012 / INIT-0299 |
| LR-0052 | 2026-07-16 | Existing behavior-reference records `LR-0044`, `LR-0045`, `LR-0050`, `LR-0051`, and `SYS-T0060`; no legacy source package was reopened | Legacy mission/recovery loops, mutable state replacement, engine-local retry executors, and direct runner/queue actions would duplicate the current lifecycle, repair, authorization, and campaign contracts | E | `chem_compute_core.durable_recovery_reconstruction.v1`; `chem_compute_ops.reconstruct_durable_recovery_state`; `chem_compute_campaign.orchestrate_campaign_repair_branch` | rejected legacy framework, import, compatibility, mutable-state, and execution reuse; selected current Chem Compute replay/repair contracts and a pure hash-bound reconstructor. Prior legacy reviews were sufficient and no old source/code/fixture/path convention was copied. | `TEST-0699`; recovery reconstruction, retry-limit, repair-evidence, copied-model, fake-JetStream, and campaign resume-only tests | legacy control loops, engine-owned queues/retries, direct SSH/SLURM/subprocess calls, hidden state replacement, old CLI/import compatibility, claim release, and capability promotion remain excluded | accepted | PROM-T0011 / INIT-0298 |
| LR-0051 | 2026-07-16 | Prior queue/state/replay rejection evidence in `LR-0039`, `LR-0045`, `LR-0050`, and `docs/execution/DUPLICATION_LEDGER.md`; no legacy source package was reopened | Legacy workflow replay loops, mutable state stores, engine-local queues, and recovery executors would duplicate the existing projection reducer/event-bus boundary and could replay side effects or make transport authoritative | E | `chem_compute_ops.DurableLifecycleReplayReader`; existing `reduce_lifecycle_event_stream` | rejected legacy replay/state/queue framework and compatibility reuse; selected current lifecycle contracts plus official NATS direct reads, trusted authorization-receipt resolution, and the existing pure reducer; no legacy code, import, CLI, path convention, consumer behavior, recovery authority, or state store was copied | `TEST-0698`; v1-v5 failure/supersession preservation and authorized v6 receipt-restore/dedicated-reader/ACL/projection audit | mutable global state, event loops, engine-owned queues, direct SSH/SLURM/subprocess calls, hidden credentials/hosts, transport-as-authority, replayed side effects, old import/CLI compatibility, claim release, and promotion remain excluded | accepted | PROM-T0010 / INIT-0297 |
| LR-0050 | 2026-07-16 | Prior queue/runner/state rejection evidence in `LR-0004`, `LR-0045`, and `docs/execution/DUPLICATION_LEDGER.md`; no legacy source package was reopened | Legacy engine-local queues, runner loops, mutable global state, and direct SSH/SLURM/subprocess paths would duplicate the greenfield event-bus port and make transport state authoritative | E | `chem_compute_core.lifecycle_event_bus.v1`; `chem_compute_ops.NatsJetStreamEventBus` | rejected legacy queue/state/runner framework and compatibility reuse; selected the current typed lifecycle envelope, authorization receipt, `SecretRef`, and authoritative-state anchor contracts plus official NATS JetStream/`nats-py`; no legacy code, import, CLI, path convention, broker profile, or workflow authority was copied | `TEST-0697`; authorized v1-v8 superseded/failed evidence and exact-profile v9 ACL/duplicate/concurrency/ACK-loss/restart/retention-anchor/audit | engine-owned queues, direct remote/subprocess calls, hidden credentials/hosts, mutable global state, transport-as-authority, old import/CLI compatibility, replayed side effects, claim release, and promotion remain excluded | accepted | PROM-T0009 / INIT-0296 |
| LR-0049 | 2026-07-15 | Prior rejection evidence in `LR-0004`, `LR-0046`, `LR-0047`, `LR-0048`, and `docs/execution/DUPLICATION_LEDGER.md`; existing SYS-T0079 to SYS-T0082 manifests, authorization files, and execution JSONL were inspected as evidence only; no legacy source package was reopened | Legacy migration/CAS, runner, state, and engine-specific evidence frameworks would duplicate the greenfield storage ports and weaken the shared evidence ceilings | E | `chem_compute_ops.recorded_smoke_backfill.RecordedSmokeBackfillService`; existing `ArtifactStore`, `ProvenanceStore`, and `EvidenceStore` | rejected legacy framework or compatibility reuse; selected a hash-pinned four-run source registry plus narrow ops-owned ingestion over current stores; old manifests remain immutable evidence and no old package import, code, CLI, path convention, or workflow authority was copied | `TEST-0696`, trusted source-binding, engine-failure, bounded-read, and invalid-budget RED/GREEN tests, run `run.prom-t0008.recorded-smoke-backfill-20260715-v5`, and independent 68-pair object audit | general legacy archive import, legacy CAS/state/workflow authority, engine-local stores, direct SSH/SLURM/subprocess access, hidden credentials, silent PASS synthesis, claim release, and production promotion remain excluded | accepted | PROM-T0008 / INIT-0295 |
| LR-0048 | 2026-07-15 | Prior rejection evidence in `LR-0004`, `LR-0046`, `LR-0047`, and `docs/execution/DUPLICATION_LEDGER.md` for legacy artifact, evidence, provenance, and CAS stores; no legacy source file reopened in this task | Legacy evidence/CAS infrastructure duplicates core-owned evidence, artifact, and provenance ports and would restore old workflow, runner, state, import, and claim coupling | E | `chem_compute_core.EvidenceStore`; `chem_compute_core.EvidencePackageDocument`; `chem_compute_ops.ArtifactBackedEvidenceStore` | rejected legacy infrastructure reuse; selected current Chem Compute evidence/ceiling, ArtifactStore, ProvenanceStore, authorization receipt, and read-only projection contracts plus a narrow greenfield v1 adapter; no code, fixture, path convention, or compatibility layer copied | `TEST-0695` evidence contract, schema, ceiling, projection, tamper, storage-identity, provenance-linkage, and authorized real local round-trip evidence | legacy imports, workflow/CAS authority, engine-specific stores, old CLI/runtime/state assumptions, direct SSH/SLURM or subprocess access, hidden paths/secrets, claim-release shortcuts, and duplicate artifact/provenance/evidence infrastructure remain excluded | accepted | PROM-T0007 / INIT-0294 |
| LR-0047 | 2026-07-15 | Prior rejection evidence in `LR-0004`, `LR-0046`, and `docs/execution/DUPLICATION_LEDGER.md` for legacy artifact, provenance, and CAS stores; no legacy source file reopened in this task | Legacy provenance/CAS infrastructure duplicates core-owned graph and persistence ports and would restore old workflow, runner, state, import, and compatibility coupling | E | `chem_compute_core.ProvenanceStore`; `chem_compute_core.ProvenanceGraph`; `chem_compute_ops.ArtifactBackedProvenanceStore` | rejected legacy infrastructure reuse; selected current Chem Compute `ArtifactStore`, `DomainRef`, authorization receipt, evidence DTO, and reference-graph patterns plus a narrow greenfield v1 contract; no code, fixture, path convention, or compatibility layer copied | `TEST-0694` graph contract, reconstruction, tamper, storage-identity, and authorized real local round-trip evidence | legacy imports, workflow/CAS authority, engine-specific stores, old CLI/runtime/state assumptions, direct SSH/SLURM or subprocess access, hidden paths/secrets, and duplicate artifact/provenance infrastructure remain excluded | accepted | PROM-T0006 / INIT-0293 |
| LR-0046 | 2026-07-13 | Prior rejection evidence in `LR-0004` and `docs/execution/DUPLICATION_LEDGER.md` for legacy artifact/CAS stores; no legacy source file reopened in this task | Legacy artifact-store and CAS infrastructure duplicates the core-owned persistence port and would reintroduce old workflow, import, CLI, runner, and state coupling | E | `chem_compute_core.ArtifactStore`; `chem_compute_ops.LocalArtifactStoreAdapter` | rejected legacy infrastructure reuse; selected the existing Chem Compute v1 port, current authorization contracts, and a narrow standard-library adapter; no code, fixture, path convention, or compatibility layer copied | `TEST-0693` core/ops contract, authorization, round-trip, tamper, schema, and real local smoke evidence | legacy package imports, workflow/CAS authority, engine-specific stores, old CLI/runtime assumptions, direct SSH/SLURM or subprocess access, hidden paths/secrets, and duplicate artifact/provenance infrastructure remain excluded | accepted | PROM-T0005 / INIT-0292 |
| LR-0045 | 2026-07-12 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_control_loop_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_executor_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\agent\orchestration_provider\provider.py` | Legacy mission loop step/status handling, executor dry-run/no-execute defaults, and ML orchestration step/status behavior relevant to scheduler state boundaries and failure blocking | C/E | `packages/chem_compute_campaign/src/chem_compute_campaign/task_graph.py` | used as behavior reference only; no code copied or imported; selected Chem Compute-owned scheduler DTOs over old mission loop, executor service, provider framework, snapshot/checkpoint writes, and old runtime execution assumptions | multi-engine DAG scheduler RED/GREEN tests and full campaign selector in `TEST-0662` | old control loop, CAS dispatcher coupling, provider persistence, direct runtime execution, old task step registry, hidden side effects, snapshot/checkpoint writes, and duplicated workflow authority excluded | accepted | SYS-T0059 |
| LR-0044 | 2026-07-12 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_control_loop_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_executor_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\agent\orchestration_provider\provider.py` | Legacy mission loop transcript/executor behavior and ML multi-step orchestration provider behavior relevant to campaign orchestration gap mapping, dependency planning, proposal boundaries, and recovery/reentry separation | C/E | `packages/chem_compute_campaign/src/chem_compute_campaign/orchestration_audit.py` | used as behavior reference only; no code copied or imported; selected a Chem Compute-owned read-only audit over old mission control loop, tool executor, provider framework, and old orchestration state | campaign orchestration audit RED/GREEN test and full campaign package selector in `TEST-0661` | old control plane, legacy import paths, tool-executor authority, provider persistence, direct runtime execution, old task plan architecture, claim promotion, and duplicated scheduler/state infrastructure excluded | accepted | SYS-T0058 |
| LR-0043 | 2026-07-12 | prior rows `LR-0040` to `LR-0042`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\artifacts\validation\ml_benchmark_provider_latest_evidence\ml_benchmark_provider_latest_evidence.latest.json`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\artifacts\validation\ml_external_holdout_leakage_review\ml_external_holdout_leakage_review.latest.json`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\modeling\mlflow_provider\provider.py` | Legacy benchmark/holdout/leakage blockers and MLflow-provider lineage behavior relevant to ML recovery classification, metric rejection, external-holdout review, artifact refs, and registry promotion boundaries | C/E | `packages/chem_compute_ml/src/chem_compute_ml/recovery.py` | used as behavior reference only; no code copied or imported; selected Chem Compute-owned `RecoveryPlan` branches over old benchmark provider, MLflow tracking/registry writes, release gates, and provider framework | ML recovery RED/GREEN tests; full ML package tests in `TEST-0660` | old provider imports, MLflow tracking and registry writes, artifact materialization, release/promotion state, remote training assumptions, workflow orchestration state, compatibility paths, claim promotion, and duplicated artifact/tracking infrastructure excluded | accepted | SYS-T0057 |
| LR-0042 | 2026-07-12 | prior row `LR-0037`; `D:\Program Files\Yangclaw\workspace\agents\yang_su\susu_project\machine_learning\providers\modeling\mlflow_provider\provider.py`; legacy orchestration/benchmark provider behavior | Legacy registry/provider and active-learning orchestration behavior relevant to model-card metadata, metric lineage, selection rationale, and task proposal boundaries | C/E | `packages/chem_compute_ml/src/chem_compute_ml/active_learning.py` | used as behavior reference only; no code copied or imported; selected Chem Compute-owned DTOs and evidence-bound proposals over old registry writes, provider framework, remote training/runtime orchestration, and campaign side effects | ML package RED/GREEN tests; touched Ruff in `TEST-0659` | old provider imports, MLflow/model-registry writes, campaign/task side effects, remote training providers, orchestration state, compatibility paths, production model semantics, claim promotion, and duplicated artifact/tracking infrastructure excluded | accepted | SYS-T0056 |
| LR-0041 | 2026-07-12 | `D:\Program Files\Yangclaw\workspace\agents\yang_su\susu_project\machine_learning\providers\modeling\mlflow_provider\provider.py`; prior rows `LR-0037` and `LR-0040` for legacy benchmark/provider and dataset behavior | Legacy benchmark/provider and MLflow-style tracking behavior relevant to resource/profile metadata, metric packaging, model artifact refs, and registry boundaries | C/E | `packages/chem_compute_ml/src/chem_compute_ml/training_preview.py`; `packages/chem_compute_ml/src/chem_compute_ml/analyze.py` | used as behavior reference only; no code copied or imported; selected Chem Compute-owned DTOs and core evidence records over old benchmark providers, MLflow registry writes, remote training providers, orchestration state, and output materializers | domain-chain RED/GREEN tests; full ML package tests; touched Ruff in `TEST-0658` | old provider imports, model registry writes, MLflow tracking writes, remote training runtime, old orchestration/state, compatibility paths, execution side effects, production model semantics, claim promotion, and duplicated artifact/tracking infrastructure excluded | accepted | SYS-T0055 |
| LR-0040 | 2026-07-12 | `D:\Program Files\Yangclaw\workspace\agents\yang_su\susu_project\machine_learning\packages\core_models\chemresearch_core_models\dataset.py`; `...\split.py`; `...\providers\data\dataset_discovery_provider\provider.py`; `...\providers\data\dvc_provider\provider.py`; `...\providers\modeling\mlflow_provider\provider.py`; `...\tests\integration\test_dataset_snapshot_pipeline.py` | Legacy dataset snapshot id/fingerprint, source lineage, row count, split spec seed/method, DVC-style artifact collection, MLflow environment/artifact hashing, and snapshot pipeline behavior relevant to ML dataset freeze | C/E | `packages/chem_compute_ml/src/chem_compute_ml/dataset_ops.py`; `packages/chem_compute_ml/src/chem_compute_ml/input_objects.py` | used as behavior reference only; no code copied or imported; selected current Chem Compute Pydantic frozen models and pure CSV snapshot checks over legacy dataclasses, provider framework, DVC/MLflow materialization, and output-writing steps | dataset-freeze RED/GREEN tests; full ML package tests; touched Ruff in `TEST-0657` | old provider imports, output directories, MLflow/DVC writes, subprocess environment capture, old registry/tracking assumptions, workflow state, remote training, compatibility imports, scientific success semantics, claim promotion, and duplicated artifact/tracking infrastructure excluded | accepted | SYS-T0054 |
| LR-0000 | 2026-06-20 | legacy repository inventory | Ledger created to govern reusable tool extraction from legacy code while rejecting legacy workflow architecture | policy | docs | created policy and ledger | repository contract verification | n/a | accepted | bootstrap |
| LR-0001 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Registered user-owned local legacy tool reference source for future inventory, behavior extraction, fixture migration, and reuse classification | source registration | docs / future package owners | documented source only; no code inspected or reused in this entry | none | no production dependency, imports, CLI, or architecture reused | accepted | TASK-0004 |
| LR-0002 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs` tracked files: `vasp_calculDFT/automation/literature/scholarly_query.py`; `vasp_calculDFT/automation/knowledge/materials_registry.py`; `cas_md_automation/src/cas_md_automation/builders/fetchers/provider_index.py`; `cas_md_automation/src/cas_md_automation/builders/fetchers/providers.py`; `gaussian_automation/src/gaussian_automation/modeling/providers/*`; `gaussian_automation/src/gaussian_automation/shared/literature_sources.py`; `gaussian_automation/src/gaussian_automation/shared/molecule_sources.py`; `machine_learning/providers/literature/*`; `machine_learning/providers/data/no_account_external_source_provider/provider.py` | Redacted provider/source candidate inventory for literature metadata, OA route metadata, structure databases, molecule databases, and identifier resolvers | C/D/E | `docs/execution/SOURCE_REGISTRY.md`; future `chem_compute_lit` / `chem_compute_knowledge` adapters | inventoried metadata only; no code copied; official APIs/SDKs preferred for future adapters; legacy workflow and infrastructure rejected | repository contract verification; pre-commit | old import paths, old CLIs, CAS/data-platform workflow, browser/fulltext route templates, remote runners, LLM providers, and secret-bearing infrastructure excluded | accepted | TASK-0010 |
| LR-0003 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\parsers\oszicar_parser.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\parsers\outcar_parser.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\specialized_parser_fixture_contract_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\docs\cas_parser_fixture_policy.md` | VASP parser replay behavior for OSZICAR/OUTCAR energy rows and fixture contract policy | C/D/E | `packages/chem_compute_vasp`; `docs/execution/OSS_REUSE_LEDGER.md` | inspected parser behavior and fixture policy only; no code copied; old parser architecture rejected | parser replay tests + repo verifier + pre-commit | legacy parser architecture mixes parser helpers, analysis, fixture policy, and old service layout; production reuse limited to behavior reference and fixture cues | accepted | TASK-0013 |
| LR-0004 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\base.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\ase_bridge.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\atomate2_bridge.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\calc_type_compiler.py`; legacy scan also surfaced old `automation/engine/artifact_store.py`, scheduler, remote runtime, workflow, and state-machine modules | VASP automation bridge and calculation-plan behavior relevant to a plugin skeleton, plus duplicate old runtime infrastructure | C/E | `packages/chem_compute_vasp`; `docs/execution/DUPLICATION_LEDGER.md` | used as behavior/reference and rejection evidence only; no code copied; selected narrow Chem Compute skeleton over legacy workflow architecture | plugin skeleton tests + VASP package tests + verifier + full pytest + mypy | old imports, old workflow/state-machine/service layout, artifact store, scheduler, remote runtime, CLI, and infrastructure coupling excluded | accepted | TASK-0014 |
| LR-0005 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\infrastructure\remote_command_runtime.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\scheduler_adapter.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\workflow\execution_authorization.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\remote\slurm.py` | Legacy authorization, SSH, SLURM, scheduler, and remote command readiness behavior relevant to runner governance | C/E | `packages/chem_compute_core`; `docs/execution/DUPLICATION_LEDGER.md` | used as behavior/reference and rejection evidence only; no code copied; selected narrow local no-op runner over legacy remote runtime architecture | no-op runner tests + core tests + mypy | old package imports, script dependencies, SSH subprocess execution, SLURM submission/cancel logic, remote profile secrets/hosts, legacy schemas, old CLI/service layout, and duplicated runner framework excluded | accepted | TASK-0015 |
| LR-0006 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\prescreen_campaign_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\workflow_registry.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\agent_workflow_transitions.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\hypothesis_graph_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\scientific_claim_service.py`; legacy file-name scan also surfaced Gaussian, MD, and ML orchestrator/claim candidates | Legacy campaign planning, workflow stage registry, agent workflow transitions, hypothesis graph, and scientific claim registry behavior relevant to campaign/evidence binding | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected narrow Chem Compute dry-run orchestration receipt over old workflow/state-store architecture | campaign dry-run tests + mypy | old package imports, YAML/template workflow registry, VASP-specific stages, atomic state-store writes, old mission schemas, scheduler/runtime coupling, old claim levels, and duplicate knowledge/workflow stores excluded | accepted | TASK-0016 |
| LR-0007 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\hypothesis_graph_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\scientific_claim_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\claim_report_gate_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\services\md_evidence_claim_service.py` | Legacy hypothesis graph, scientific claim registry, report gate, and MD evidence/claim service behavior relevant to dry-run knowledge projection | C/E | `packages/chem_compute_knowledge`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected narrow Chem Compute in-memory projection over old schema/state-store graph services | knowledge projection tests + mypy | old package imports, atomic state writers, mission schemas, old evidence vocabularies, report/cockpit DTOs, filesystem saves, and duplicate knowledge/evidence/claim stores excluded | accepted | TASK-0017 |
| LR-0008 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\*`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\cli.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\cli.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py`; shallow scan for `typer`, `argparse`, `click`, `campaign`, and `dry_run` | Legacy argparse CLI and workflow/dry-run entrypoint candidates relevant to exposing a public Chem Compute dry-run command | C/E | `packages/chem_compute_cli`; `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md` | used as behavior/reference and rejection evidence only; no code copied; selected existing Typer `chem-compute` surface plus narrow campaign helper over legacy CLI/workflow architecture | CLI/campaign dry-run tests + verifier + mypy + full pytest | old CLI names, old import paths, command-side scientific logic, dry-run manifest architecture, filesystem state stores, remote/runtime coupling, and duplicated workflow infrastructure excluded | accepted | TASK-0018 |
| LR-0009 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\contracts.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\orchestrator.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\domain\prescreen_campaign_schema.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy campaign plan/spec, orchestration-plan, prescreen-plan, and dry-run manifest behavior relevant to JSON-spec campaign planning | C/E | `packages/chem_compute_campaign`; `packages/chem_compute_cli`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected narrow Chem Compute JSON-spec planner over old plan/workflow/manifest/state architecture | campaign plan tests + CLI plan tests + package tests + verifier + mypy + full pytest | old package imports, argparse entrypoints, filesystem manifest writes, YAML/schema loaders, queues, Gaussian/VASP-specific execution planning, state stores, and duplicated workflow infrastructure excluded | accepted | TASK-0019 |
| LR-0010 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\task_graph.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\cli.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy file-backed campaign JSON/YAML loaders, task graph builders, argparse commands, and dry-run manifest writers relevant to spec-file campaign planning | C/E | `packages/chem_compute_cli`; `packages/chem_compute_campaign`; `examples/campaign_specs`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected a narrow `--spec-file` reader that delegates to the existing campaign planner over legacy schema/manifest/state architecture | CLI spec-file tests + CLI package tests + mypy + JSON parse check | old package imports, JSON/YAML schema registry, jsonschema runtime, task graph materialization, filesystem manifest writes, remote/runtime coupling, and duplicated workflow/state infrastructure excluded | accepted | TASK-0020 |
| LR-0011 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\orchestrator.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\task_graph.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\cli.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy file-backed dry-run campaign commands, schema loaders, orchestration summaries, task graph builders, and manifest writers relevant to spec-file dry-run receipts | C/E | `packages/chem_compute_cli`; `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected a narrow `--spec-file` dry-run receipt helper that reuses current Chem Compute dry-run contracts over old manifest/state/workflow architecture | campaign helper RED/GREEN tests + CLI spec-file tests + mypy + affected plan/dry-run tests | old package imports, argparse command surfaces, YAML/schema registries, jsonschema runtime, filesystem manifest writes, status stores, task graph materialization, remote/runtime coupling, and duplicated workflow/state infrastructure excluded | accepted | TASK-0021 |
| LR-0012 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\contracts.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\task_graph.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy campaign schema registry, JSON/YAML loaders, task graph materializers, and dry-run manifest validation behavior relevant to campaign spec validation | C/E | `packages/chem_compute_cli`; `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected a narrow `chem-compute validate campaign-spec --spec-file` command that delegates to the existing campaign spec parser over legacy schema/manifest/state architecture | campaign helper RED/GREEN tests + CLI validation tests + package tests | old package imports, jsonschema schema registry, YAML support, filesystem manifest writes, task graph materialization, status stores, remote/runtime coupling, and duplicated workflow/state infrastructure excluded | accepted | TASK-0022 |
| LR-0013 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy inline/file JSON/YAML loaders, jsonschema validation, and manifest builders relevant to inline campaign spec validation | C/E | `packages/chem_compute_cli`; `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected narrow `chem-compute validate campaign-spec --spec` parity over legacy schema/manifest/state architecture | CLI inline validation RED/GREEN tests + CLI/campaign package tests | old package imports, jsonschema schema registry, YAML support, filesystem manifest writes, task graph materialization, status stores, remote/runtime coupling, and duplicated workflow/state infrastructure excluded | accepted | TASK-0023 |

| LR-0014 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy campaign schema/manifest/profile identifiers relevant to VASP dry-run method profile alignment | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected canonical VASP dry-run method profile validation over legacy profile IDs, schema registries, and compatibility aliases | campaign method-profile RED/GREEN tests + CLI plan/dry-run tests | old package imports, legacy method-profile identifiers, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, remote/runtime coupling, and compatibility alias bridges excluded | accepted | TASK-0026 |
| LR-0015 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py`; prior provider inventory under `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Legacy campaign schema/manifest/provider identifiers relevant to Crossref dry-run provider alignment | C/E | `packages/chem_compute_campaign`; `docs/execution/SOURCE_REGISTRY.md`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected canonical Source Registry provider ID `provider.crossref` over legacy provider IDs, schema registries, live provider routing, and compatibility aliases | campaign provider RED/GREEN tests + CLI plan/dry-run tests | old package imports, legacy provider identifiers, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, live provider routing, remote/runtime coupling, and compatibility alias bridges excluded | accepted | TASK-0027 |
| LR-0016 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py`; prior provider inventory under `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Legacy campaign schema/manifest row-count and provider request-shape behavior relevant to Crossref dry-run receipt previews | C/E | `packages/chem_compute_campaign`; `packages/chem_compute_cli`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing campaign spec parser plus Crossref dry-run adapter parameter propagation over legacy schema registries, manifests, live provider routing, and compatibility layers | campaign row-propagation RED/GREEN tests + CLI dry-run tests | old package imports, legacy provider route layers, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, live provider routing, remote/runtime coupling, and compatibility alias bridges excluded | accepted | TASK-0028 |
| LR-0017 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py`; prior provider inventory under `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Legacy campaign schema/manifest row-count validation behavior relevant to avoiding zero-row Crossref dry-run previews | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing campaign spec parser positive-integer validation over legacy schema registries, manifests, live provider routing, and compatibility layers | campaign row-bound RED/GREEN tests | old package imports, legacy provider route layers, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, live provider routing, remote/runtime coupling, and compatibility alias bridges excluded | accepted | TASK-0029 |
| LR-0018 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy campaign schema/manifest requested-property behavior relevant to dry-run receipt task payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing campaign spec parser and core `CalculationTask` requested-property propagation over legacy schema registries, manifests, task graph materializers, and compatibility layers | campaign requested-properties RED/GREEN tests | old package imports, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, remote/runtime coupling, and compatibility alias bridges excluded | accepted | TASK-0030 |
| LR-0019 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy campaign schema/manifest engine metadata behavior relevant to dry-run receipt payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing plugin and method-profile metadata over legacy schema registries, manifests, task graph materializers, and compatibility aliases | campaign engine-metadata RED/GREEN tests | old package imports, legacy engine IDs, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, remote/runtime coupling, and compatibility alias bridges excluded | accepted | TASK-0031 |
| LR-0020 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy runner/manifest observation reporting behavior relevant to dry-run receipt run observation payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing core `RunObservation` serialization over legacy manifest writers, status stores, and runner frameworks | campaign/CLI run-observation RED/GREEN tests | old package imports, jsonschema/YAML schema registries, filesystem manifests, task graph materialization, status stores, remote/runtime coupling, runner frameworks, and compatibility alias bridges excluded | accepted | TASK-0038 |
| LR-0021 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy runner/manifest artifact receipt reporting behavior relevant to dry-run receipt run artifact payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing core `ArtifactReceipt` serialization over legacy manifest writers, artifact stores, provenance stores, and runner frameworks | campaign/CLI run-artifact-receipt RED/GREEN tests | old package imports, jsonschema/YAML schema registries, filesystem manifests, artifact/provenance stores, task graph materialization, status stores, remote/runtime coupling, runner frameworks, and compatibility alias bridges excluded | accepted | TASK-0039 |
| LR-0022 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy runner/manifest provenance event reporting behavior relevant to dry-run receipt run provenance event payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing core `ProvenanceEvent` serialization over legacy manifest writers, provenance stores, event buses, artifact stores, and runner frameworks | campaign/CLI run-provenance-event RED/GREEN tests | old package imports, jsonschema/YAML schema registries, filesystem manifests, provenance/event stores, artifact stores, task graph materialization, status stores, remote/runtime coupling, runner frameworks, and compatibility alias bridges excluded | accepted | TASK-0040 |
| LR-0023 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy runner/manifest compute-run registry row reporting behavior relevant to dry-run receipt registry-entry payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing core `ComputeRunRegistryEntry` serialization over legacy manifest writers, status stores, compute-run registries, and runner frameworks | campaign/CLI run-registry-entry RED/GREEN tests | old package imports, jsonschema/YAML schema registries, filesystem manifests, compute-run/status stores, task graph materialization, remote/runtime coupling, runner frameworks, and compatibility alias bridges excluded | accepted | TASK-0041 |
| LR-0024 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy claim/manifest policy materialization behavior relevant to dry-run receipt claim release policy payloads | C/E | `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing core `ClaimReleasePolicy` serialization over legacy manifest writers, schema registries, claim stores, policy workflows, and runner frameworks | campaign/CLI claim-release-policy RED/GREEN tests | old package imports, jsonschema/YAML schema registries, filesystem manifests, claim/policy stores, task graph materialization, status stores, remote/runtime coupling, runner frameworks, and compatibility alias bridges excluded | accepted | TASK-0042 |
| LR-0025 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation/literature/scholarly_query.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation/src/gaussian_automation/shared/literature_sources.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; prior provider inventory under `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Legacy provider-query and manifest-materialization behavior relevant to exposing normalized Crossref dry-run record summaries | C/E | `packages/chem_compute_lit`; `packages/chem_compute_campaign`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as prior behavior/reference and rejection evidence only; no code copied; selected existing Crossref dry-run contracts plus narrow fixture normalization over legacy provider-routing, manifest, source-store, and workflow-state architecture | Crossref adapter RED/GREEN tests; campaign dry-run tests; CLI dry-run tests | old package imports, legacy provider routing, live browser/fulltext flows, schema/manifest registries, filesystem writes, source stores, task graph materialization, status stores, and compatibility alias bridges excluded | accepted | TASK-0052 |
| LR-0026 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\parsers\oszicar_parser.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\specialized_parser_fixture_contract_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py`; legacy workflow/manifest paths under `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Legacy parser-replay and campaign-manifest behavior relevant to binding VASP parser evidence into dry-run orchestration receipts | C/E | `packages/chem_compute_campaign`; `packages/chem_compute_vasp`; `docs/execution/DUPLICATION_LEDGER.md`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected current VASP fixture replay plus narrow campaign evidence binding over legacy parser services, workflow manifests, and state stores | campaign orchestration RED/GREEN tests; campaign/CLI dry-run tests; VASP fixture replay test | old package imports, parser service layers, manifest registries, filesystem state, status stores, live execution coupling, and duplicate workflow/evidence infrastructure excluded | accepted | TASK-0053 |
| LR-0027 | 2026-06-22 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\bader_charge_postprocess_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\remote\slurm.py` | Legacy remote VASPKIT smoke, VTST/remote capability probe, Bader/VTST postprocess probing, and Slurm SSH runner behavior relevant to direct developer MCP wrapping | C/E | `tools/mcp`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no legacy code copied; selected official Python `mcp` SDK plus direct WSL/SSH/transfer/VASPKIT/VTST tool handlers over old runner/state/store architecture | official-SDK MCP tests; installed-wrapper smoke; repo verifier | old package imports, old SSH runner framework, remote status persistence, manifest/state writes, scheduler runner architecture, workflow state coupling, and scientific promotion semantics excluded | accepted | TASK-0061 |
| LR-0028 | 2026-07-06 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\knowledge\manifest_store.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\modeling\modeling_kpoints_manifest.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\modeling\modeling_realization_manifest.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\execution_evidence_manifest_recording_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py` | Legacy manifest stores/builders and dry-run manifest writer behavior relevant to a VASP dry-run input file manifest | C/E | `packages/chem_compute_core`; `packages/chem_compute_vasp`; `packages/chem_compute_campaign`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected current `MaterializedInputBundle` plus VASP-owned no-write file manifest over old manifest stores, evidence recording services, or workflow/state architecture | VASP manifest RED/GREEN tests; campaign CLI payload RED/GREEN test; VASP/campaign/core focused tests | old package imports, manifest stores, filesystem state, output directories, evidence recording services, final-input implications, runner/workflow coupling, and duplicate artifact/provenance infrastructure excluded | accepted | TASK-0051 |
| LR-0029 | 2026-07-06 | legacy `artifacts/validation` and readiness/manifest paths surfaced by restricted `*.py`, `*.md`, `*.yaml`, `*.yml`, and `*.json` searches under `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Legacy readiness/artifact-validation reporting behavior relevant to carrying TaskCenter readiness into campaign dry-run evidence metadata | C/E | `packages/chem_compute_campaign`; `packages/chem_compute_ops`; `docs/execution/RISK_REGISTER.md` | used as behavior/reference and rejection evidence only; no code copied; selected the existing ops `LocalExecutionReadinessPackageModel` plus campaign whitelist metadata bridge over old validation stores, manifest writers, state feeds, or workflow architecture | TaskCenter readiness orchestration RED/GREEN test; CLI payload RED/GREEN test; campaign affected tests | old package imports, artifact validation stores, manifest/state writers, queue/runtime coupling, runner submission, final-input implications, projection-as-truth behavior, claim/promotion semantics, and compatibility layers excluded | accepted | TASK-0077 |
| LR-0030 | 2026-07-06 | design anchor `legacy.vasp.task_family_intake.templates`; local `D:\SYSTEM\Desktop\vasp_calculDFT` path unavailable during this round | Legacy VASP task-family template/intake behavior relevant to routing mission text before VASP input preview compile | C/E | `packages/chem_compute_vasp`; `docs/execution/RISK_REGISTER.md` | used as design-anchor/reference and rejection evidence only; no code copied; selected a narrow package-owned pure classifier over legacy templates, workflow state, filesystem manifests, or runner coupling | task-family intake RED/GREEN tests; VASP package tests; Ruff; repo contracts | old template imports, direct MissionService assumptions, file writes, INCAR/KPOINTS/POSCAR/POTCAR compilation, POTCAR selection, runner submission, remote mutation, final-input readiness, claim/promotion semantics, and compatibility layers excluded | accepted | TASK-0078 |
| LR-0031 | 2026-07-09 | Existing legacy inventory rows for `D:\SYSTEM\Desktop\codex-main\chemistry_programs`; no new legacy source files inspected in this batch | PLAN-B014 cross-domain decision map for VASP, Gaussian, MD, ML, common sources, fixtures, and remote lessons before deep domain extraction | C/D/E | `packages/chem_compute_vasp`; `packages/chem_compute_gaussian`; `packages/chem_compute_md`; `packages/chem_compute_ml`; `chem_compute_core`; `chem_compute_campaign`; `chem_compute_lit`; `chem_compute_knowledge` | lock existing legacy decisions: use old parser/input/recovery/fixture behavior only as behavior reference or test oracle; reject old package layout, CLIs, workflow/state stores, CAS/artifact/provenance systems, runners, provider clients, and compatibility bridges | PLAN-B001 through PLAN-B007 focused selectors; repo contracts; queue build; SOURCE_REGISTRY PLAN-B014 gate | old imports, old package names, old CLIs, hidden filesystem state, direct SSH/SLURM runners, provider secrets/endpoints, duplicated core stores, and final-success/claim promotion semantics excluded before domain extraction | accepted | PLAN-B014 |
| LR-0032 | 2026-07-09 | Existing legacy rows LR-0003, LR-0004, LR-0028, LR-0030, and LR-0031 plus PLAN-B008 VASP design anchors; no new legacy source files inspected in this batch | VASP local domain-chain behavior for structure preview, preflight boundaries, execution descriptor blocking, parser replay packaging, engineering analysis, and recovery-review proposals | C/D/E | `packages/chem_compute_vasp`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions and design anchors as behavior/reference and rejection evidence only; no code copied; selected narrow VASP-owned DTOs and wrappers over old structure builders, input compilers, manifest stores, remote runtimes, workflow state, or recovery services | domain-chain RED/GREEN tests; full VASP package tests; touched Ruff; repo contracts | old package imports, old workflow/state stores, filesystem manifests, remote runners, direct SSH/SLURM, final input approval, scientific success semantics, claim promotion, and compatibility bridges excluded | accepted | PLAN-B008 |
| LR-0035 | 2026-07-09 | Existing legacy rows LR-0002, LR-0008 through LR-0025, LR-0028, LR-0031, and Gaussian design anchors; no new legacy source files inspected in this batch | Gaussian local domain-chain behavior for molecule/charge-spin preview, route/GJF preview boundaries, execution descriptor blocking, log parser replay packaging, thermochemistry readiness gating, and recovery-review proposals | C/D/E | `packages/chem_compute_gaussian`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions and design anchors as behavior/reference and rejection evidence only; no code copied; selected narrow Gaussian-owned DTOs and wrappers over old manifest writers, parser services, remote action services, workflow state, CLI surfaces, or recovery services | domain-chain RED/GREEN tests; route-preview TS/IRC regression; full Gaussian package tests; touched Ruff; repo contracts | old package imports, old workflow/state stores, filesystem manifests, remote runners, direct SSH/SLURM, final GJF/com approval, thermochemistry/scientific success semantics, claim promotion, and compatibility bridges excluded | accepted | PLAN-B009 |
| LR-0036 | 2026-07-09 | Existing legacy rows LR-0002, LR-0007, LR-0008 through LR-0025, LR-0028, LR-0034, PLAN-B014 reuse map, and MD design anchors; no new legacy source files inspected in this batch | MD local domain-chain behavior for system/topology preparation, backend/protocol preview boundaries, execution descriptor blocking, trajectory metrics indexing, diffusion-readiness gating, and recovery-review proposals | C/D/E | `packages/chem_compute_md`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions and design anchors as behavior/reference and rejection evidence only; no code copied; selected narrow MD-owned DTOs and wrappers over old run services, trajectory index/report bundles, workflow state, remote runtimes, CLI surfaces, or recovery services | domain-chain RED/GREEN tests; full MD package tests; touched Ruff; repo contracts | old package imports, old workflow/state stores, filesystem manifests, remote runners, direct SSH/SLURM, final protocol approval, diffusion/scientific success semantics, claim promotion, and compatibility bridges excluded | accepted | PLAN-B010 |
| LR-0037 | 2026-07-09 | Existing legacy rows LR-0002, LR-0007 through LR-0028, LR-0034, PLAN-B014 reuse map, and ML design anchors; no new legacy source files inspected in this batch | ML local domain-chain behavior for input object preparation, dataset/feature/split/training preview boundaries, benchmark and active-learning ranking previews, external-evaluation bridge proposals, and recovery-review proposals | C/D/E | `packages/chem_compute_ml`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions and design anchors as behavior/reference and rejection evidence only; no code copied; selected narrow ML-owned DTOs and wrappers over old benchmark providers, model registries, orchestration providers, remote training runtimes, workflow state, CLI surfaces, or repair loops | domain-chain RED/GREEN tests; full ML package tests; touched Ruff; repo contracts | old package imports, old workflow/state stores, model registries, training providers, remote runners, external evaluator side effects, scientific success semantics, claim promotion, and compatibility bridges excluded | accepted | PLAN-B011 |
| LR-0038 | 2026-07-09 | Existing legacy rows LR-0002, LR-0007 through LR-0028, LR-0034, PLAN-B014 reuse map, and interface/report/projection design anchors; no new legacy source files inspected in this batch | legacy dashboard/report/cockpit projection behavior relevant to displaying status, optional module participation, report limitations, and result wording without treating UI output as truth | C/D/E | `packages/chem_compute_ops`; `packages/chem_compute_cli`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions and design anchors as behavior/reference and rejection evidence only; no code copied; selected narrow ops-owned read-only projection JSON and CLI entry over old dashboard feeds, report bundles, UI stores, chat/CLI wording, or workflow status architectures | CLI projection RED/GREEN test; full CLI package tests; full ops package tests; touched Ruff; repo contracts | old package imports, old dashboard state stores, projection-as-truth behavior, direct UI/API writes, report publication flow, accepted/scientific success wording, claim promotion, and compatibility bridges excluded | accepted | PLAN-B012 |
| LR-0039 | 2026-07-09 | Existing legacy rows LR-0005, LR-0006, LR-0007, LR-0018 through LR-0020, LR-0028, LR-0034, PLAN-B014 reuse map, and lifecycle/event/storage design anchors; no new legacy source files inspected in this batch | legacy workflow state, event/replay, manifest, dashboard status, and storage-placement behavior relevant to lifecycle events and replay planning without treating old state feeds or stores as authority | C/D/E | `packages/chem_compute_core`; `packages/chem_compute_ops`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions and design anchors as behavior/reference and rejection evidence only; no code copied; selected narrow core-owned lifecycle/storage DTOs plus ops-owned no-side-effect replay plans over old workflow state stores, manifest writers, queues, dashboards, or remote runtimes | lifecycle RED/GREEN tests; replay RED/GREEN tests; full ops package tests; touched Ruff; repo contracts | old package imports, old workflow/state stores, event loops, manifest stores, dashboard projection truth, queue consumers, remote runners, direct SSH/SLURM, durable store writes, scientific success semantics, claim promotion, and compatibility bridges excluded | accepted | PLAN-B013 |
| LR-0040 | 2026-07-09 | Existing root fixtures and legacy reuse rows LR-0002 through LR-0039; no new legacy source files inspected in this batch | legacy example payload, manifest, and acceptance-pack behavior relevant to indexing current fixtures without adopting old manifest/state architecture | C/D/E | `fixtures/payload_library_index.json`; `packages/chem_compute_core/tests/test_payload_library_index.py`; `docs/execution/RISK_REGISTER.md` | used existing fixtures and legacy decisions as behavior/reference and rejection evidence only; no code copied; selected a narrow JSON fixture index and parseability test over old manifests, workflow examples, state stores, or compatibility payload libraries | payload index tests; combined owner contract selector; touched Ruff; repo contracts | old package imports, old manifest schemas, workflow state stores, dashboard payloads, remote runners, provider data downloads, accepted/scientific success wording, claim promotion, and compatibility bridges excluded | accepted | PLAN-B015 |
| LR-0041 | 2026-07-09 | Existing legacy reuse rows LR-0002 through LR-0040 and historical tool audit source anchors in PLAN-B016; no new legacy source files inspected in this batch | legacy/environment audit inventory behavior relevant to preserving raw audit anchors without adopting old inventory or workflow architecture | C/D/E | `docs/execution/AUDIT_RECONCILIATION.md`; `packages/chem_compute_core/tests/test_audit_reconciliation.py`; `docs/execution/RISK_REGISTER.md` | used existing legacy decisions, historical audit anchors, and completed batch evidence as behavior/reference and rejection evidence only; no code copied; selected a narrow reconciliation record and coverage test over old inventory tools, wrapper discovery flows, environment scanners, state stores, or compatibility bridges | audit reconciliation tests; combined owner contract selector; touched Ruff; repo contracts | old package imports, old inventory schemas, wrapper discovery tools, workflow state stores, dashboard payloads, remote runners, provider calls, environment refreshes, accepted/scientific success wording, claim promotion, and compatibility bridges excluded | accepted | PLAN-B016 |

## Class legend

- A: direct adoption of isolated utility
- B: extract and adapt
- C: reimplement from behavior
- D: test oracle or fixture only
- E: reject as legacy architecture or duplicated infrastructure

## Required note format

```text
Legacy path:
Behavior reused:
Why it is valuable:
Alternatives compared:
Selected option and reason:
Rejected alternatives:
Why old architecture was not reused:
New package/component:
Validation evidence:
Remaining risk:
```

## TASK-0010 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs tracked files only, with focus on VASP scholarly query/materials registry, MD OPTIMADE fetchers, Gaussian molecule/literature providers, and ML literature/data provider candidates.

Behavior reused:
No production behavior or code was reused. Provider/source names, endpoint families, auth schemes, and secret-reference names were inventoried as redacted candidates.

Why it is valuable:
The legacy repository identifies useful provider families and risk boundaries across literature metadata, open-access metadata, crystal structures, molecule identifiers, and local source fixtures.

Alternatives compared:
Existing Chem Compute source registry and SecretRef contracts; official provider APIs; maintained OSS/client options such as OPTIMADE Python tools; user-owned legacy provider implementations; narrow future Chem Compute dry-run adapters.

Selected option and reason:
Use official APIs/SDKs or narrow Chem Compute adapters for future implementation. Treat legacy code as behavior/reference inventory only because old provider workflows mix source access, routing, browser/fulltext behavior, infrastructure, and legacy package boundaries.

Rejected alternatives:
Legacy multi-provider literature workflow, paywalled publisher/browser fulltext routes, legacy CAS/data platform ingestion, LLM providers, remote runner/profile code, and any secret-bearing configuration.

Why old architecture was not reused:
It duplicates or crosses Chem Compute ownership boundaries for source registry, data platform, runner/queue, browser automation, and claim/evidence governance.

New package/component:
No new package/component. Registry-only update in docs/execution/SOURCE_REGISTRY.md.

Validation evidence:
`uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`.

Remaining risk:
Provider terms, current API limits, and dependency choices must be rechecked per adapter task before implementation or live network use.
```

## TASK-0014 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\base.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\ase_bridge.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\atomate2_bridge.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\calc_type_compiler.py; shallow scan of old engine/runtime modules.

Behavior reused:
No production code was reused. Legacy bridge and calculation-plan files informed the rejection of old workflow/runtime coupling and confirmed that future VASP expansion should consider ASE/atomate2-style adapters only behind Chem Compute contracts.

Why it is valuable:
The inspected files show useful future capability categories such as ASE geometry bridge behavior, atomate2 export mapping, and calculation-stage required file ordering.

Alternatives compared:
Existing Chem Compute core `CalculationEngine`, `PluginRegistry`, `MethodProfile`, `GateResult`, `Runner`, and `MaterializedInputBundle`; mature OSS candidates including pymatgen, ASE, custodian, atomate2, and jobflow; user-owned legacy VASP automation; narrow new skeleton.

Selected option and reason:
Implement a narrow no-real-compute VASP skeleton using current core contracts. This best fits TASK-0014 because it proves plugin wiring, method-profile validation, dry-run rendering, and runner delegation without adding dependencies, real compute, or old architecture.

Rejected alternatives:
Legacy workflow/state-machine/runtime architecture; legacy artifact store; legacy scheduler/remote runtime; old CLI surfaces; full pymatgen/ASE/custodian/atomate2 adoption in this slice.

Why old architecture was not reused:
It crosses package boundaries and duplicates core-owned artifact, runner, workflow, and runtime responsibilities. It also carries old import paths and service layout not allowed in the greenfield Research OS.

New package/component:
`chem_compute_vasp.VaspEngine`, `chem_compute_vasp.create_vasp_engine`, and `chem_compute_vasp.VASP_DRY_RUN_METHOD_PROFILE`.

Validation evidence:
`uv run pytest packages\chem_compute_vasp\tests\test_plugin_skeleton.py -q`; `uv run pytest packages\chem_compute_vasp -q`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run mypy`.

Remaining risk:
Future real VASP rendering, parser, recovery, and workflow tasks still need per-feature OSS and legacy comparison before adding dependencies or migrating behavior.
```

## TASK-0015 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\infrastructure\remote_command_runtime.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\scheduler_adapter.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\workflow\execution_authorization.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\remote\slurm.py.

Behavior reused:
No production code was reused. Legacy files informed the need for explicit authorization, resource envelope checks, command readiness, and audit receipts, while confirming that SSH/SLURM/subprocess runtime code must not be ported into this no-op slice.

Why it is valuable:
The inspected files demonstrate real operational concerns for future runner adapters: authorization decisions, idempotency/readiness, scheduler job IDs, status/accounting, remote profile safety, and secret redaction.

Alternatives compared:
Existing Chem Compute core `Runner`, `ComputeAuthorization`, `GateResult`, artifact/provenance contracts; OSS workflow/runner systems such as Prefect, Dagster, Temporal, FireWorks, and AiiDA; user-owned legacy SSH/SLURM runners; narrow internal no-op runner.

Selected option and reason:
Implement a narrow local no-op runner flow in `chem_compute_core`. This proves authorization, budget gating, provenance, receipt, and registry wiring without introducing an orchestration service, remote execution path, or legacy runtime coupling.

Rejected alternatives:
Legacy remote command runtime, SLURM adapters, profile services, old scripts, old CLI/service architecture, Prefect/Dagster/Temporal/FireWorks/AiiDA dependencies for this slice.

Why old architecture was not reused:
It relies on old package paths, scripts, SSH subprocess calls, scheduler commands, profile configuration, and duplicated runner/runtime responsibilities now owned by `chem_compute_core` contracts and future ops adapters.

New package/component:
`chem_compute_core.noop_runner.NoOpRunner`, `execute_authorized_no_op_run`, `NoOpRunReceipt`, and `ComputeRunRegistryEntry`.

Validation evidence:
`uv run pytest packages\chem_compute_core\tests\test_noop_runner.py -q`; `uv run pytest packages\chem_compute_core -q`; `uv run mypy`.

Remaining risk:
Future real SSH, SLURM, local process, object-store, database, or queue adapters still need explicit compute authorization, per-adapter reuse review, secret handling, and real-compute ledger entries.
```

## TASK-0016 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\prescreen_campaign_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\workflow_registry.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\engine\agent_workflow_transitions.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\hypothesis_graph_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\scientific_claim_service.py.

Behavior reused:
No production code was reused. Legacy files informed the need to keep campaign DAGs inspectable, keep hypothesis/claim evidence boundaries explicit, and reject old state-store/workflow/scheduler coupling for this dry-run slice.

Why it is valuable:
The inspected files show prior project lessons around campaign batch planning, workflow stage dependency validation, hypothesis evidence links, and claim promotion gates.

Alternatives compared:
Existing Chem Compute core `WorkflowGraph`, `PluginRegistry`, `CalculationEngine`, `NoOpRunner`, `EvidenceRecord`, and `Claim`; maintained OSS workflow systems such as jobflow, atomate2, FireWorks, AiiDA, Prefect, Dagster, and Temporal; user-owned legacy campaign/workflow/claim services; narrow internal campaign dry-run API.

Selected option and reason:
Implement a narrow `chem_compute_campaign` dry-run orchestration receipt using current core contracts. This proves cross-engine campaign wiring, no-op runner authorization, evidence binding, and draft claim creation without adding a workflow engine, knowledge store, scheduler, queue, database write, object-store write, or old architecture.

Rejected alternatives:
Legacy workflow registry, agent workflow state machine, VASP-specific campaign services, hypothesis graph runtime, scientific claim registry facade, old scheduler/runtime integrations, and direct adoption of external workflow orchestrators for this deterministic dry-run slice.

Why old architecture was not reused:
It depends on old package paths, YAML/template workflow registries, atomic state-store writes, VASP-specific stage kinds, old mission schemas, old claim levels, scheduler/runtime coupling, and duplicated workflow/knowledge-store responsibilities now governed by `chem_compute_core`, `chem_compute_campaign`, and `chem_compute_knowledge` boundaries.

New package/component:
`chem_compute_campaign.CampaignDryRunSpec`, `chem_compute_campaign.CampaignDryRunReceipt`, and `chem_compute_campaign.orchestrate_campaign_dry_run`.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run mypy`.

Remaining risk:
Future production campaign scheduling, active learning, persistent knowledge updates, and claim review workflows still require separate reuse review, storage/queue authorization, and stronger evidence gates before any accepted or external scientific claim release.
```

## TASK-0017 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\hypothesis_graph_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\scientific_claim_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\claim_report_gate_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\services\md_evidence_claim_service.py.

Behavior reused:
No production code was reused. Legacy files informed the hard rules that hypothesis/claim projections must be pure, explicit about edges and blockers, and unable to promote evidence-light claims.

Why it is valuable:
The inspected files capture prior project lessons around supported-hypothesis evidence ceilings, explicit claim blockers, report release gates, and claim-level caps for non-release evidence.

Alternatives compared:
Existing Chem Compute core `DomainRef`, `EvidenceRecord`, `Claim`, `ClaimReleasePolicy`, and `GateResult`; maintained OSS graph/provenance libraries including NetworkX, RDFLib, prov, Neo4j Python driver, and graphdatascience; user-owned legacy hypothesis/claim graph services; narrow internal knowledge projection.

Selected option and reason:
Implement a narrow `chem_compute_knowledge` in-memory projection using current core contracts. This proves hypothesis/evidence/claim binding and claim-support gating without adding a graph database, RDF exporter, vector store, artifact store, old schemas, or persistent knowledge store.

Rejected alternatives:
Legacy hypothesis graph service, scientific claim registry facade, claim report gate service, MD evidence/claim service, old mission schemas, filesystem/state-store persistence, and external graph/database dependencies for this deterministic dry-run slice.

Why old architecture was not reused:
It depends on old package paths, atomic state writers, mission schema validators, filesystem saves, old evidence-level vocabularies, report/cockpit DTOs, and duplicated claim/evidence/knowledge storage responsibilities now governed by core and knowledge package boundaries.

New package/component:
`chem_compute_knowledge.KnowledgeProjectionNode`, `KnowledgeProjectionEdge`, `DryRunClaimEvidenceProjection`, and `build_dry_run_claim_evidence_projection`.

Validation evidence:
`uv run pytest packages\chem_compute_knowledge\tests\test_claim_evidence_projection.py -q`; `uv run pytest packages\chem_compute_knowledge -q`; `uv run mypy`.

Remaining risk:
Future persistent knowledge stores, graph database adapters, vector retrieval, RDF/PROV export, accepted claim review, and external release workflows require separate tasks, dependency review, storage authorization, and stronger evidence gates.
```

## TASK-0018 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\*;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\cli.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\cli.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Legacy files informed the need to keep dry-run status explicit, keep user command surfaces thin, and reject command-side workflow/runtime/state coupling.

Why it is valuable:
The inspected search results show prior lessons around argparse command breadth, dry-run manifests, campaign task graphs, and explicit dry-run boundaries that should remain visible in the new CLI output.

Alternatives compared:
Existing Chem Compute Typer `chem-compute` CLI, `chem_compute_campaign` dry-run orchestration, `chem_compute_lit.CrossrefDryRunAdapter`, `chem_compute_knowledge` dry-run projection, core no-op runner contracts, maintained workflow engines such as jobflow/Prefect/Dagster/FireWorks/AiiDA, and legacy argparse/workflow surfaces.

Selected option and reason:
Use the existing Typer CLI and add a narrow campaign-owned payload helper. This proves a runnable vertical slice while preserving the single `chem-compute` command family and current package ownership boundaries.

Rejected alternatives:
Legacy argparse CLIs, old command names, old dry-run manifest architecture, legacy campaign workflow modules, direct CLI engine wiring, and external workflow engine dependencies for this deterministic dry-run slice.

Why old architecture was not reused:
It depends on old package paths, broad command surfaces, filesystem state stores, dry-run manifest conventions, remote/runtime coupling, and workflow/knowledge/runner responsibilities now owned by `chem_compute_core`, `chem_compute_campaign`, `chem_compute_knowledge`, and `chem_compute_cli`.

New package/component:
`chem_compute_cli` command `campaign dry-run`; `chem_compute_campaign.build_campaign_dry_run_cli_payload`; `CLI campaign dry-run vertical slice`.

Validation evidence:
`uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run python tools\verify_repo_contracts.py`; `uv run mypy`; `uv run pytest`.

Remaining risk:
Future live provider calls, persistent campaign/knowledge state, configurable campaign specs, real compute submission, and accepted/external claim release require separate registered tasks, authorization, dependency review, and stronger evidence gates.
```

## TASK-0019 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\contracts.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\orchestrator.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\domain\prescreen_campaign_schema.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Legacy files informed the need for inspectable plan output, explicit dry-run boundaries, and rejection of plan-time filesystem writes, queues, remote submission, and old workflow state coupling.

Why it is valuable:
The inspected files capture prior project lessons around campaign plan JSON, orchestration step summaries, prescreen campaign plans, and dry-run manifests.

Alternatives compared:
Existing Chem Compute Typer CLI, core `WorkflowGraph`/`CalculationTask` contracts, evidence ceiling enums, official Pydantic/JSON Schema references, workflow systems such as jobflow/Prefect/Dagster, user-owned legacy campaign plan/spec code, and a narrow internal planner.

Selected option and reason:
Use the existing Typer CLI and add a narrow campaign-owned JSON-spec plan helper. This satisfies TASK-0019 by making the plan inspectable without adding a schema framework, workflow engine, provider call, plugin renderer, runner submission, persistent state, or claim release.

Rejected alternatives:
Legacy argparse campaign plan commands, legacy chemistry_campaign workflow/orchestration modules, Gaussian dry-run manifest architecture, VASP prescreen campaign schema/state flow, file-based state stores, queues, and external workflow engine dependencies for this deterministic plan-only slice.

Why old architecture was not reused:
It depends on old package paths, argparse surfaces, YAML/schema loader conventions, filesystem writes, Gaussian/VASP-specific execution planning, remote/runtime coupling, and workflow infrastructure now governed by core/campaign/CLI boundaries.

New package/component:
`chem_compute_campaign.build_campaign_plan_cli_payload`; `chem-compute campaign plan --spec`; `CLI campaign plan JSON-spec dry-run`.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run python tools\verify_repo_contracts.py`; `uv run mypy`; `uv run pytest`.

Remaining risk:
Future file-based spec schemas, plugin capability probing, live provider query planning, persistent campaign state, real compute submission, and claim-review workflows require separate registered tasks, reuse review, and risk gates.
```

## TASK-0020 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\task_graph.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\cli.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Legacy files informed the need for repeatable file-backed campaign planning while rejecting old schema registries, task graph materialization, manifest writes, and stateful workflow coupling.

Why it is valuable:
The inspected files show prior project lessons around file-backed campaign inputs, JSON validation, task graph summaries, and dry-run manifest boundaries.

Alternatives compared:
Existing Chem Compute Typer CLI, `chem_compute_campaign.build_campaign_plan_cli_payload`, Python standard-library JSON parsing, Typer Path parameter support, user-owned legacy file-backed campaign loaders, and a narrow internal CLI file option.

Selected option and reason:
Use the existing Typer CLI and Python `json` to read a local JSON object, then delegate to the existing campaign plan helper. This keeps file I/O in CLI, planning in campaign, and avoids new schema/load frameworks for a small dry-run slice.

Rejected alternatives:
Legacy campaign schema registry, old argparse campaign commands, old task graph builders, Gaussian dry-run manifest writers, YAML support, external schema/file-loader dependencies, and persistent state stores.

Why old architecture was not reused:
It depends on old package paths, jsonschema/YAML loader conventions, filesystem manifest writes, Gaussian/campaign-specific task graph materialization, and workflow/state infrastructure that would duplicate current CLI/campaign/core boundaries.

New package/component:
`chem-compute campaign plan --spec-file`; `examples/campaign_specs/dry_run_plan_alpha.json`; `CLI campaign plan spec-file dry-run`.

Validation evidence:
`uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run mypy`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`.

Remaining risk:
Future JSON Schema validation, YAML support, schema registries, persistent campaign state, live provider planning, plugin probing, and runner submission require separate registered tasks and reuse review.
```

## TASK-0021 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\orchestrator.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\task_graph.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\cli.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Legacy files informed the need for repeatable file-backed dry-run receipts while rejecting old schema registries, task graph materialization, manifest writes, status stores, and stateful workflow coupling.

Why it is valuable:
The inspected files show prior project lessons around JSON/YAML campaign inputs, dry-run mode flags, orchestration summaries, task graph summaries, and contract-only manifest boundaries.

Alternatives compared:
Existing Chem Compute Typer CLI, `chem_compute_campaign.build_campaign_dry_run_cli_payload`, existing plan-spec parser behavior, Python standard-library JSON parsing, Typer Path parameter support, workflow systems such as jobflow/Prefect/Dagster, user-owned legacy dry-run manifest loaders, and a narrow internal CLI file option.

Selected option and reason:
Use the existing Typer CLI and Python `json` to read a local JSON object, then delegate to a campaign-owned spec helper that reuses current dry-run receipt composition. This keeps file I/O in CLI, validation/receipt construction in campaign, and avoids new schema/load/workflow frameworks for a deterministic no-op slice.

Rejected alternatives:
Legacy campaign schema registry, old argparse campaign commands, old task graph builders, Gaussian dry-run manifest writers, YAML support, external schema/file-loader dependencies, durable workflow engines, status stores, and persistent state stores.

Why old architecture was not reused:
It depends on old package paths, jsonschema/YAML loader conventions, filesystem manifest writes, Gaussian/campaign-specific task graph materialization, and workflow/state infrastructure that would duplicate current CLI/campaign/core/lit/knowledge boundaries.

New package/component:
`chem-compute campaign dry-run --spec-file`; `chem_compute_campaign.build_campaign_dry_run_cli_payload_from_spec`; `CLI campaign dry-run spec-file receipt`.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run mypy`.

Remaining risk:
Future JSON Schema validation, YAML support, schema registries, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate registered tasks and reuse review.
```

## TASK-0022 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\contracts.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\task_graph.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Legacy files informed the need to keep validation command output explicit while rejecting old schema registries, task graph materialization, manifest writes, status stores, and stateful workflow coupling.

Why it is valuable:
The inspected files show prior project lessons around JSON Schema validation, schema-version registries, JSON/YAML task inputs, dry-run manifests, and CLI validation entrypoints.

Alternatives compared:
Existing Chem Compute Typer CLI, existing campaign plan spec parser, Python standard-library JSON parsing, jsonschema/check-jsonschema, Pydantic validation concepts, user-owned legacy schema/manifest validators, and a narrow internal validation payload helper.

Selected option and reason:
Use the existing Typer CLI and Python `json` file reading, then delegate to a campaign-owned validation payload helper that reuses the current campaign spec parser. This satisfies the validation-only slice without adding JSON Schema/YAML/schema-registry dependencies or duplicating workflow/spec infrastructure.

Rejected alternatives:
Legacy campaign schema registry, old argparse campaign commands, old task graph builders, Gaussian dry-run manifest validators, YAML support, external schema/file-loader dependencies, status stores, and persistent state stores.

Why old architecture was not reused:
It depends on old package paths, jsonschema/YAML loader conventions, filesystem manifest writes, Gaussian/campaign-specific task graph materialization, and workflow/state infrastructure that would duplicate current CLI/campaign/core boundaries.

New package/component:
`chem-compute validate campaign-spec --spec-file`; `chem_compute_campaign.build_campaign_spec_validation_cli_payload`; `CLI campaign spec validation dry-run`.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`.

Remaining risk:
Future JSON Schema validation, YAML support, schema registries, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0023 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Legacy files informed rejection of old JSON/YAML/schema/manifest validation infrastructure for inline campaign spec validation.

Why it is valuable:
The inspected files show prior project lessons around file/inline JSON loading, schema validation, YAML fallback, manifest generation, and command-side validation.

Alternatives compared:
Existing Chem Compute Typer CLI and campaign validation helper, Python standard-library JSON parsing, jsonschema/check-jsonschema/Pydantic validation layers, and user-owned legacy schema/manifest validators.

Selected option and reason:
Reuse the existing CLI parsing style and campaign-owned validation helper. This gives inline `--spec` parity with `campaign plan --spec` without adding a schema engine, YAML support, manifest writer, or persistent workflow state.

Rejected alternatives:
Legacy campaign schema registry, YAML loaders, Gaussian dry-run manifest validators, task graph materializers, status stores, and external schema dependencies.

Why old architecture was not reused:
It depends on old package paths, jsonschema/YAML loader conventions, filesystem manifest writes, Gaussian/campaign-specific task graph materialization, and workflow/state infrastructure that would duplicate current CLI/campaign/core boundaries.

New package/component:
`chem-compute validate campaign-spec --spec`; existing `chem_compute_campaign.build_campaign_spec_validation_cli_payload`.

Validation evidence:
`uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`.

Remaining risk:
Future JSON Schema validation, YAML support, schema registries, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0024 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy files informed rejection of old inline/file JSON/YAML loaders, manifest writers, and schema/workflow infrastructure for inline campaign dry-run receipts.

Why it is valuable:
The inspected files show prior project lessons around JSON/YAML loading, dry-run manifests, schema validation, and command-side workflow materialization.

Alternatives compared:
Existing Chem Compute Typer CLI, existing campaign dry-run spec-to-receipt helper, Python standard-library JSON parsing, jsonschema/check-jsonschema/Pydantic validation layers, and user-owned legacy manifest/schema loaders.

Selected option and reason:
Reuse the existing CLI parsing style and campaign-owned dry-run receipt helper. This gives inline `--spec` parity with `campaign dry-run --spec-file` without adding a schema engine, YAML support, manifest writer, or persistent workflow state.

Rejected alternatives:
Legacy campaign schema registry, YAML loaders, Gaussian dry-run manifest validators, task graph materializers, status stores, and external schema dependencies.

Why old architecture was not reused:
It depends on old package paths, jsonschema/YAML loader conventions, filesystem manifest writes, Gaussian/campaign-specific task graph materialization, and workflow/state infrastructure that would duplicate current CLI/campaign/core boundaries.

New package/component:
`chem-compute campaign dry-run --spec`; existing `chem_compute_campaign.build_campaign_dry_run_cli_payload_from_spec`.

Validation evidence:
`uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`.

Remaining risk:
Future JSON Schema validation, YAML support, schema registries, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0025 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema/manifest files informed rejection of old engine identifiers, alias bridges, and manifest compatibility layers.

Why it is valuable:
The inspected files show prior project lessons around schema validation, dry-run manifests, and command-side workflow materialization, but they also demonstrate old identifiers and infrastructure that should not become the new contract.

Alternatives compared:
Existing Chem Compute campaign parser, registered VASP plugin ID `vasp.default`, Pydantic/JSON Schema validation layers, and user-owned legacy manifest/schema validators.

Selected option and reason:
Use the canonical registered VASP plugin ID in campaign specs and reject non-canonical IDs in the campaign-owned parser. This keeps plan, validation, and dry-run receipt paths aligned without adding a schema engine or compatibility alias.

Rejected alternatives:
Legacy engine IDs, engine alias bridges, legacy campaign schema registries, YAML loaders, Gaussian dry-run manifest validators, task graph materializers, status stores, and external schema dependencies.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current campaign/core/VASP plugin boundaries and preserve incompatible legacy identifiers.

New package/component:
`chem_compute_campaign` campaign spec engine ID validation; canonical `vasp.default` spec contract.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized plugin discovery validation, JSON Schema/YAML support, migration aliases, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0026 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema/manifest files informed rejection of old method-profile identifiers, alias bridges, and manifest compatibility layers.

Why it is valuable:
The inspected files show prior project lessons around schema validation, dry-run manifests, and command-side workflow materialization, but they also demonstrate old identifiers and infrastructure that should not become the new method-profile contract.

Alternatives compared:
Existing Chem Compute campaign parser, canonical VASP dry-run method profile `vasp.dry_run.skeleton.v1`, JSON Schema enum validation, Pydantic validation layers, and user-owned legacy manifest/schema validators.

Selected option and reason:
Use the canonical VASP dry-run method profile ID in campaign specs and reject unsupported VASP method profile IDs in the campaign-owned parser. This keeps plan, validation, and dry-run receipt paths aligned without adding a schema engine or compatibility alias.

Rejected alternatives:
Legacy method profile IDs, method-profile alias bridges, legacy campaign schema registries, YAML loaders, Gaussian dry-run manifest validators, task graph materializers, status stores, and external schema dependencies.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current campaign/core/VASP plugin boundaries and preserve incompatible legacy identifiers.

New package/component:
`chem_compute_campaign` campaign spec method-profile validation; canonical `vasp.dry_run.skeleton.v1` spec contract.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized plugin/method-profile discovery validation, JSON Schema/YAML support, migration aliases, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0032 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema/manifest files remained rejected for this metadata-alignment task.

Why it is valuable:
The inspected files show prior project lessons around schema validation, dry-run manifests, and command-side workflow materialization, but they also depend on old package paths and infrastructure that should not become the new receipt contract.

Alternatives compared:
Existing Chem Compute `CalculationTask.method_profile_id`, canonical VASP dry-run method profile `vasp.dry_run.skeleton.v1`, JSON Schema/Pydantic validation layers, and user-owned legacy manifest/schema validators.

Selected option and reason:
Expose the method profile already present on the current dry-run `CalculationTask` in the campaign-owned receipt `task` payload. This aligns plan, validation, and receipt outputs without adding a schema engine, compatibility alias, or legacy manifest path.

Rejected alternatives:
Legacy method-profile IDs, method-profile alias bridges, legacy campaign schema registries, YAML loaders, Gaussian dry-run manifest validators, task graph materializers, status stores, and external schema dependencies.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current campaign/core/VASP plugin boundaries and preserve incompatible legacy identifiers.

New package/component:
`chem_compute_campaign` campaign dry-run receipt task payload; canonical `task.method_profile_id` receipt contract.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized plugin/method-profile discovery validation, JSON Schema/YAML support, migration aliases, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0033 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, and workflow materialization files remained rejected for this workflow node-detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, schema validation, and command-side workflow materialization, but they depend on old package paths and infrastructure that should not become the new workflow receipt contract.

Alternatives compared:
Existing Chem Compute `WorkflowGraph`, JSON-compatible receipt dictionaries, OSS workflow/schema libraries, and user-owned legacy manifest/workflow materializers.

Selected option and reason:
Expose node details already present on the current core `WorkflowGraph` in the campaign-owned receipt `workflow.nodes` payload. This preserves existing `node_ids` and `edges` while avoiding a workflow engine, schema engine, compatibility alias, or legacy manifest path.

Rejected alternatives:
Legacy task graph materializers, manifest writers, status stores, JSON/YAML schema registries, workflow engines, and persistent campaign state layers.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current core/campaign/CLI boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt workflow payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized workflow/schema serialization, JSON Schema/YAML support, migration aliases, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0034 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, and workflow materialization files remained rejected for this evidence traceability serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, and traceability, but they depend on old package paths and infrastructure that should not become the new evidence receipt contract.

Alternatives compared:
Existing Chem Compute `EvidenceRecord`, no-op runner artifact/provenance refs, OSS PROV/RO-Crate references, and user-owned legacy manifest/provenance materializers.

Selected option and reason:
Expose artifact refs, artifact roles, gate refs/statuses, and provenance event refs already present on the current `EvidenceRecord` in the campaign-owned receipt `evidence` payload. This improves traceability without adding stores, schema engines, compatibility aliases, or legacy manifest paths.

Rejected alternatives:
Legacy manifest writers, task graph materializers, status stores, JSON/YAML schema registries, artifact/provenance stores, and durable evidence packet exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current core/campaign/CLI boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt evidence payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized evidence packet schemas, RO-Crate/PROV export, JSON Schema/YAML support, artifact/provenance stores, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0035 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, and workflow materialization files remained rejected for this input bundle preview serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, and input preview reporting, but they depend on old package paths and infrastructure that should not become the new input bundle receipt contract.

Alternatives compared:
Existing Chem Compute `MaterializedInputBundle`, existing VASP dry-run renderer command preview, OSS workflow/provenance references, and user-owned legacy manifest/input-preview materializers.

Selected option and reason:
Expose the task ID, workdir, command preview, and artifact ref count already present on the current `MaterializedInputBundle` in the campaign-owned receipt `input_bundle` payload. This improves inspectability without adding stores, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy manifest writers, task graph materializers, status stores, JSON/YAML schema registries, artifact/provenance stores, external workflow engines, and durable input-bundle exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt input bundle payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized input-bundle schemas, artifact manifest export, JSON Schema/YAML support, artifact/provenance stores, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0036 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, validation, and workflow materialization files remained rejected for this validation gate detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, and validation reporting, but they depend on old package paths and infrastructure that should not become the new validation gate receipt contract.

Alternatives compared:
Existing Chem Compute `GateResult`, existing VASP dry-run validation result, OSS schema/workflow validation references, and user-owned legacy manifest/validation materializers.

Selected option and reason:
Expose gate ID, status, severity, message, evidence refs, blockers, and recommendations already present on the current `GateResult` in the campaign-owned receipt `validation_gate` payload. This improves inspectability without adding validator registries, validation engines, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy manifest writers, task graph materializers, status stores, JSON/YAML schema registries, validation engines, validator registries, artifact/provenance stores, and external workflow validation layers.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt validation gate payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized validation-gate schemas, metrics serialization, validator registries, JSON Schema/YAML support, artifact/provenance stores, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0037 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, validation, runner, and workflow materialization files remained rejected for this runner gate detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, runner validation reporting, and execution readiness, but they depend on old package paths and infrastructure that should not become the new runner gate receipt contract.

Alternatives compared:
Existing Chem Compute `NoOpRunReceipt` authorization/resource-budget gates, existing core `GateResult`, OSS workflow/runner references, and user-owned legacy runner/manifest validation materializers.

Selected option and reason:
Expose authorization and resource-budget gate ID, status, severity, message, evidence refs, blockers, and recommendations already present on the current no-op runner receipt in the campaign-owned receipt `runner_gates` payload. This improves inspectability without adding runner implementations, authorization systems, validator registries, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy runner frameworks, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, validation engines, validator registries, artifact/provenance stores, external workflow engines, and durable runner receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/runner infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt runner gate payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized runner-gate schemas, authorization registries, runner profile administration, JSON Schema/YAML support, artifact/provenance stores, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0038 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, runner, and workflow materialization files remained rejected for this run observation detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, runner status reporting, and execution traceability, but they depend on old package paths and infrastructure that should not become the new run observation receipt contract.

Alternatives compared:
Existing Chem Compute `NoOpRunReceipt` submitted/completed observations, existing core `RunObservation`, OSS workflow/runner receipt references, and user-owned legacy runner/manifest observation materializers.

Selected option and reason:
Expose run ID, status, observed-at timestamp, and message already present on the current no-op runner submitted and completed observations in the campaign-owned receipt `run.observations` payload. This improves inspectability without adding runner implementations, observability backends, event stores, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy runner frameworks, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, observability backends, event stores, artifact/provenance stores, external workflow engines, and durable runner receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/runner infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt run observation payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized run-observation schemas, observability backends, runner profile administration, JSON Schema/YAML support, artifact/provenance stores, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0039 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, runner, artifact, and workflow materialization files remained rejected for this run artifact receipt detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, artifact reporting, and execution traceability, but they depend on old package paths and infrastructure that should not become the new artifact receipt contract.

Alternatives compared:
Existing Chem Compute `NoOpRunReceipt.artifact_receipts`, existing core `ArtifactReceipt`, OSS artifact/provenance receipt references, and user-owned legacy runner/manifest artifact materializers.

Selected option and reason:
Expose artifact ID, URI, SHA-256, byte size, media type, role, and producing run ID already present on the current no-op runner artifact receipts in the campaign-owned receipt `run.artifact_receipts` payload. This improves inspectability without adding artifact stores, provenance stores, runner implementations, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy runner frameworks, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, artifact/provenance stores, external workflow engines, signed receipt libraries, and durable artifact receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/runner/artifact infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt run artifact receipt payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized artifact receipt schemas, signed receipts, artifact/provenance stores, runner profile administration, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0040 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, runner, artifact, provenance, and workflow materialization files remained rejected for this run provenance event detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, execution traceability, and provenance reporting, but they depend on old package paths and infrastructure that should not become the new provenance event receipt contract.

Alternatives compared:
Existing Chem Compute `NoOpRunReceipt.provenance_events`, existing core `ProvenanceEvent`, OSS provenance/event serialization references including W3C PROV and RO-Crate, and user-owned legacy runner/manifest provenance materializers.

Selected option and reason:
Expose event ID, kind, occurred-at timestamp, task ref, run ref, authorization ref, artifact refs, gate refs, parent event refs, and metadata already present on the current no-op runner provenance events in the campaign-owned receipt `run.provenance_events` payload. This improves inspectability without adding provenance stores, event buses, artifact stores, runner implementations, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy runner frameworks, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, provenance stores, event buses, artifact stores, external workflow engines, PROV/RO-Crate exporters, and durable provenance receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/runner/provenance infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt run provenance event payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized provenance event schemas, PROV/RO-Crate exporters, provenance stores, event buses, artifact stores, runner profile administration, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0041 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, runner, registry-row, and workflow materialization files remained rejected for this compute run registry entry detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, command-side workflow materialization, execution traceability, and run registry reporting, but they depend on old package paths and infrastructure that should not become the new registry-entry receipt contract.

Alternatives compared:
Existing Chem Compute `NoOpRunReceipt.registry_entry`, existing core `ComputeRunRegistryEntry`, OSS workflow/run-record references including MLflow run metadata and Dagster run history, and user-owned legacy runner/manifest registry materializers.

Selected option and reason:
Expose run ID, authorization ID, task ID, operator, runner profile, command job, started/finished timestamps, status, artifact IDs, notes, and markdown row already present on the current no-op runner registry entry in the campaign-owned receipt `run.registry_entry` payload. This improves inspectability without adding compute-run registry stores, runner implementations, observability backends, schema engines, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy runner frameworks, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, compute-run registry stores, observability backends, external workflow/run-tracking systems, and durable registry-entry exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/runner/registry infrastructure that would duplicate current core/campaign/CLI/VASP boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt compute run registry entry payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized registry-entry schemas, compute-run registry stores, observability backends, runner profile administration, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0042 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, claim policy, and workflow materialization files remained rejected for this claim release policy detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, claim/policy metadata, command-side workflow materialization, and execution traceability, but they depend on old package paths and infrastructure that should not become the new claim release policy receipt contract.

Alternatives compared:
Existing Chem Compute `ClaimReleasePolicy`, OSS/official policy and authorization engines including OPA, Casbin, and Cedar, and user-owned legacy claim/manifest policy materializers.

Selected option and reason:
Expose policy ID, version, minimum eligibility by claim state, background-only evidence levels, and engineering-only evidence levels already present on the current core `ClaimReleasePolicy` in the campaign-owned receipt `claim.release_policy` payload. This improves inspectability without adding a policy engine, claim-review workflow, schema engine, knowledge store, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy claim stores, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, policy engines, claim-review workflows, knowledge stores, external policy/authorization engines, and durable policy receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/claim/policy infrastructure that would duplicate current core/campaign/CLI/knowledge boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt claim release policy payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized policy schemas, policy engines, claim-review workflows, durable evidence packets, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and knowledge-store integration require separate tasks and reuse review.
```

## TASK-0043 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, claim/evidence, and workflow materialization files remained rejected for this draft claim binding detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, claim metadata, evidence traceability, and command-side workflow materialization, but they depend on old package paths and infrastructure that should not become the new draft claim receipt contract.

Alternatives compared:
Existing Chem Compute `Claim`, `DomainRef`, and `ClaimReleasePolicy` contracts, official/OSS provenance and evidence serialization references including W3C PROV and RO-Crate searches, and user-owned legacy claim/manifest materializers.

Selected option and reason:
Expose claim ID, version, state, text, evidence refs, release policy ref, limitations, and structured release policy details already present on the current dry-run `Claim` and `ClaimReleasePolicy` in the campaign-owned receipt `claim` payload. This improves inspectability without adding a claim store, claim-review workflow, policy engine, schema engine, knowledge store, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy claim stores, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, policy engines, knowledge stores, external evidence/provenance exporters, and durable claim receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/claim/evidence infrastructure that would duplicate current core/campaign/CLI/knowledge boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt draft claim binding payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized claim schemas, claim stores, claim-review workflows, policy engines, durable evidence packets, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and knowledge-store integration require separate tasks and reuse review.
```

## TASK-0044 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, claim/evidence graph, and workflow materialization files remained rejected for this knowledge projection graph detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, claim/evidence graph metadata, and command-side workflow materialization, but they depend on old package paths and infrastructure that should not become the new knowledge projection receipt contract.

Alternatives compared:
Existing Chem Compute `DryRunClaimEvidenceProjection`, `KnowledgeProjectionNode`, `KnowledgeProjectionEdge`, and `DomainRef` contracts, OSS graph serialization references including NetworkX JSON graph and RDF/JSON-LD options, and user-owned legacy claim/manifest graph materializers.

Selected option and reason:
Expose node ID, node type, ref, metadata, source node ID, target node ID, edge type, optional evidence ref, and edge metadata already present on the current in-memory knowledge projection in the campaign-owned receipt `knowledge_projection` payload. This improves inspectability without adding a knowledge store, graph database, vector store, claim store, claim-review workflow, policy engine, schema engine, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy knowledge stores, claim stores, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, graph databases, vector stores, external RDF/JSON-LD exporters, and durable knowledge projection exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/claim/evidence graph infrastructure that would duplicate current core/campaign/CLI/knowledge boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt knowledge projection graph payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized knowledge graph schemas, graph analytics, JSON-LD/RDF export, graph databases, vector stores, claim stores, claim-review workflows, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and knowledge-store integration require separate tasks and reuse review.
```

## TASK-0045 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, claim/evidence, and workflow materialization files remained rejected for this evidence descriptive metadata serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, evidence metadata, command-side workflow materialization, and execution traceability, but they depend on old package paths and infrastructure that should not become the new evidence receipt contract.

Alternatives compared:
Existing Chem Compute `EvidenceRecord`, official/OSS provenance and research-object serialization references including W3C PROV and RO-Crate, and user-owned legacy claim/manifest evidence materializers.

Selected option and reason:
Expose summary, extraction method, confidence, and metadata already present on the current dry-run `EvidenceRecord` in the campaign-owned receipt `evidence` payload. This improves inspectability without adding an evidence ledger store, provenance store, schema engine, knowledge store, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy manifest writers, task graph materializers, status stores, JSON/YAML schema registries, evidence packet exporters, provenance stores, external PROV/RO-Crate exporters, and durable evidence receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/evidence infrastructure that would duplicate current core/campaign/CLI boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run receipt evidence descriptive metadata payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized evidence schemas, PROV/RO-Crate export, evidence ledger stores, provenance stores, durable evidence packets, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0046 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, validation, and workflow materialization files remained rejected for this gate metric detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, validation metadata, command-side workflow materialization, and execution traceability, but they depend on old package paths and infrastructure that should not become the new gate metric receipt contract.

Alternatives compared:
Existing Chem Compute `GateResult.metrics` and `Quantity` contracts, official Pydantic serialization references, broad workflow metric references, and user-owned legacy validation/manifest materializers.

Selected option and reason:
Expose metrics already present on the current core `GateResult` in campaign-owned `validation_gate.metrics` and `runner_gates.*.metrics` payloads. This improves inspectability without adding a validator registry, validation engine, schema engine, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy manifest writers, task graph materializers, status stores, JSON/YAML schema registries, validator registries, validation engines, workflow metric libraries, and durable gate receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/validation infrastructure that would duplicate current core/campaign/CLI boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run gate metric payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized gate metric schemas, validator registries, validation engines, evidence ledger stores, provenance stores, durable evidence packets, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0047 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\compiler\manifest.py.

Behavior reused:
No production code was reused. Previously inspected legacy schema, manifest, claim/evidence gate, validation, and workflow materialization files remained rejected for this knowledge claim-support gate detail serialization task.

Why it is valuable:
The inspected files show prior project lessons around dry-run manifests, claim/evidence gate metadata, command-side workflow materialization, and execution traceability, but they depend on old package paths and infrastructure that should not become the new knowledge claim-support gate receipt contract.

Alternatives compared:
Existing Chem Compute `DryRunClaimEvidenceProjection.claim_support_gate`, existing core `GateResult`, the existing campaign `_gate_result_payload` serializer, official Pydantic serialization references, and user-owned legacy claim/manifest gate materializers.

Selected option and reason:
Expose the existing in-memory knowledge projection claim-support `GateResult` through the shared campaign-owned gate serializer under `knowledge_projection.claim_support_gate`. This improves inspectability without adding a knowledge store, graph database, vector store, claim store, validator registry, validation engine, schema engine, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy manifest writers, claim/evidence gate materializers, task graph materializers, status stores, JSON/YAML schema registries, validator registries, validation engines, knowledge stores, graph databases, vector stores, external validation serializers, and durable gate receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, filesystem writes, and workflow/state/claim/evidence/validation infrastructure that would duplicate current core/campaign/CLI/knowledge boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run knowledge claim-support gate payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`.

Remaining risk:
Future generalized gate schemas, validator registries, validation engines, evidence ledger stores, provenance stores, knowledge stores, graph databases, vector stores, durable evidence packets, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0048 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\literature\scholarly_query.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\shared\literature_sources.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\literature\*;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\scripts\campaign.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\chemistry_campaign\schemas.py.

Behavior reused:
No production code was reused. Previously inspected legacy literature provider configuration, campaign schema, and dry-run manifest files remained rejected for this provider metadata receipt serialization task.

Why it is valuable:
The inspected files show prior project lessons around provider inventories, literature source metadata, dry-run manifests, and command-side workflow materialization, but they depend on old package paths and infrastructure that should not become the new source/provider receipt contract.

Alternatives compared:
Existing Chem Compute `SourceProvider`, `ProviderCapability`, and `SecretRef` contracts; Crossref official REST API docs; official Pydantic serialization references; OpenAPI security scheme concepts; Backstage catalog metadata concepts; and user-owned legacy provider/manifest materializers.

Selected option and reason:
Expose the existing Crossref dry-run `SourceProvider` under `literature.provider` using an explicit campaign-owned serializer that omits `SecretRef.secret_value`. This improves inspectability without adding live provider calls, source stores, source registry implementations, schema engines, secret-manager adapters, compatibility aliases, extra renderer calls, or legacy manifest paths.

Rejected alternatives:
Legacy provider registries, manifest writers, task graph materializers, status stores, JSON/YAML schema registries, live provider routing, source stores, generic model dump coupling for secret refs, and durable provider receipt exporters.

Why old architecture was not reused:
It depends on old package paths, manifest conventions, provider-routing layers, filesystem writes, and workflow/state/source infrastructure that would duplicate current core/campaign/CLI/literature boundaries.

New package/component:
`chem_compute_campaign` campaign dry-run literature provider metadata payload; CLI preserves the public JSON output.

Validation evidence:
`uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; `uv run pytest packages\chem_compute_lit\tests\test_crossref_dry_run_adapter.py -q`.

Remaining risk:
Future live provider calls, source registry implementation, source stores, provider JSON schemas, secret-manager adapters, knowledge-store ingestion, accepted/external release, JSON Schema/YAML support, persistent campaign state, live provider planning, plugin capability probing, real compute, durable orchestration, and claim review require separate tasks and reuse review.
```

## TASK-0050 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\parsers\oszicar_parser.py.

Behavior reused:
No production code was reused. The legacy parser informed SCF iteration counting, solver tag extraction, and recent ionic-step summary shape for fixture replay convergence metadata.

Why it is valuable:
The inspected file captures prior project lessons around OSZICAR electronic-step counting, solver-family tagging, and completed-step summaries without requiring live VASP execution.

Alternatives compared:
Existing Chem Compute `ParserFixtureReplay`, `GateResult`, `EvidenceRecord`, and `Quantity` contracts; official VASP Wiki OSZICAR documentation; pymatgen `Oszicar` behavior references; user-owned legacy OSZICAR parser behavior; narrow internal fixture replay extension.

Selected option and reason:
Extend the existing Chem Compute fixture-only OSZICAR replay parser with a narrow convergence summary and gate metrics. This keeps the task within current package boundaries, preserves parser-replay evidence ceilings, and avoids importing legacy parser architecture or adding a new parser dependency for a small fixture-only slice.

Rejected alternatives:
Porting the full legacy progress parser, carrying over magnetic-moment and active-run tracking paths, adopting old parser/service architecture, adding live VASP parsing/execution, or introducing a generalized parser framework in this task.

Why old architecture was not reused:
The old parser lives inside a broader legacy parsing/reporting surface with old package paths and extra progress-analysis behavior that would expand scope beyond the fixture-only contract required here.

New package/component:
`chem_compute_vasp.fixture_replay` convergence summary fields and parser-quality gate metrics.

Validation evidence:
`uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q`; `uv run pytest packages/chem_compute_vasp -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
Future production-grade VASP parsing may still need a broader parser task to decide between pymatgen and additional legacy behavior references for non-fixture outputs.
```

## TASK-0061 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\bader_charge_postprocess_service.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\remote\slurm.py.

Behavior reused:
No production code was reused. The inspected files informed direct MCP action coverage for remote VASPKIT smoke patterns, VTST command presence checks, Bader/VTST postprocess boundaries, remote module/scheduler probes, and SSH subprocess hardening.

Why it is valuable:
The files capture old project lessons around real remote command surfaces, VASPKIT menu-driven execution, expected output inspection, command-presence probes that are not scientific proof, and Slurm command boundaries.

Alternatives compared:
Official Python `mcp` SDK, WSL/OpenSSH/Slurm/PBS/rsync/rclone/VASPKIT/VTST command-line tools, existing local/remote audit files, and old project remote wrappers.

Selected option and reason:
Use official Python `mcp` SDK for the MCP protocol layer and implement narrow project-owned tool handlers for WSL, remote cluster, remote transfer, and VASPKIT/VTST actions. This directly exposes existing capabilities to Codex while avoiding a duplicate product runner, state store, or evidence system.

Rejected alternatives:
Importing old remote runtime modules, copying old service classes, preserving old scheduler runner APIs, or hiding remote/transfer/VASPKIT actions inside the local-runtime MCP.

Why old architecture was not reused:
The old code couples SSH, state persistence, remote capability probes, manifests, status stores, and scheduler behavior to old package paths and workflow state. The new MCP layer is a developer action surface only; product runner/authorization/artifact/evidence responsibilities remain with Chem Compute contracts.

New package/component:
`tools/mcp` project MCP servers and installer.

Validation evidence:
`uv run pytest packages\chem_compute_core\tests\test_project_mcp_servers.py -q`; installed-wrapper official MCP `initialize + tools/list` smoke for all seven servers; `uv run python tools\verify_repo_contracts.py`.

Remaining risk:
Future production remote runners, compute authorization records, artifact ingestion, VASP completion qualification, NEB proof, and accepted scientific claims still require product-layer tasks and cannot be inferred from MCP tool output.
```

## TASK-LIT-001 Notes

```text
Legacy path:
D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\literature\access_route_provider\provider.py;
D:\SYSTEM\Desktop\codex-main\chemistry_programs\gaussian_automation\src\gaussian_automation\mission\tool_catalog.py.

Behavior reused:
No production code was reused. The design anchor map was used as behavior/semantic reference for route-readiness and tool/capability row boundaries only.

Why it is valuable:
The anchors capture prior lessons that source route/tool availability records are planning inputs, not claim or parameter authority.

Alternatives compared:
Existing Chem Compute `SourceProvider` and Crossref dry-run records, official provider concepts, Pydantic runtime models, legacy source-route/tool-catalog anchors, and a narrow new implementation.

Selected option and reason:
Implement narrow `chem_compute_lit` source route and quality gate models that reject background-only source types as parameter evidence. This unblocks C2 context packaging without importing old workflow architecture or adding live provider dependencies.

Rejected alternatives:
Importing legacy providers, copying legacy tool catalog rows, adding live provider calls, adding a source store, or treating tool availability as parameter authority.

Why old architecture was not reused:
The legacy paths belong to old provider/tool-catalog flows and are not compatible with the new package boundaries, evidence ceilings, or claim-release governance.

New package/component:
`chem_compute_lit.source_route` and `chem_compute_lit.source_quality`.

Validation evidence:
`uv run pytest packages/chem_compute_lit/tests/test_source_route.py -q`; `uv run pytest packages/chem_compute_lit -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
Live provider retrieval, source registry persistence, extraction, and durable source quality records remain future tasks.
```

## TASK-C2-002 Notes

```text
Legacy path:
No legacy production files were copied or imported. Design KB and legacy anchor lookup were used to check for relevant source/context/tool-audit anchors; no specific repo anchor was selected for implementation.

Behavior reused:
No legacy code was reused. The old-project concept is represented only as `old_project_refs` / `LegacyBehaviorReference`-style input metadata for future decisions.

Why it is valuable:
Legacy refs can be planning context for method or parameter investigation, but they must not become parameter authority or claim support.

Alternatives compared:
Existing `chem_compute_campaign` ResearchQuestion model, existing `chem_compute_lit.SourceQualityGate`, registered source providers, tool-audit design refs, legacy behavior refs, and a narrow new campaign-owned context model.

Selected option and reason:
Implement narrow campaign-owned `SourceNeedSet` and `ResearchContextPackageModel` builders that consume fixture source-quality results. This advances the C2 chain without importing old workflows, executing tools, or treating old templates as parameter evidence.

Rejected alternatives:
Importing legacy planners, copying old tool catalogs/templates, running MCP/tool probes as implementation evidence, adding live provider calls, or letting legacy/source/tool metadata select parameters.

Why old architecture was not reused:
Old flows mix planning, tool availability, execution assumptions, and workflow state. The new C2 gate only organizes evidence and blockers before candidate workflow generation.

New package/component:
`chem_compute_campaign.research_decision.SourceNeedSet` and `ResearchContextPackageModel`.

Validation evidence:
`uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`; `uv run pytest packages/chem_compute_campaign -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
Live provider retrieval, live tool audit refresh, evidence extraction, conflict resolution, candidate workflow generation, and downstream method/parameter decisions remain future tasks.
```

## TASK-C2-005 Notes

```text
Legacy path:
No legacy production files were copied or imported. Existing legacy/context refs such as `legacy.route.reference` are carried only as planning metadata through upstream fixtures.

Behavior reused:
No legacy code was reused. The old-project concept remains a candidate behavior/reference input and cannot become parameter authority, final input, execution approval, or claim evidence in this slice.

Why it is valuable:
Legacy workflows may later help compare method profiles, parameter defaults, failure classes, and command experience, but the new C2 chain must own the decision boundary through Chem Compute contracts.

Alternatives compared:
Existing `chem_compute_campaign` C2 models, selected workflow records, official/OSS VASP/Gaussian/MD/ML tool families, legacy behavior refs, and a narrow new campaign-owned selector.

Selected option and reason:
Implement narrow campaign-owned method/modeling/parameter decision models with explicit parameter provenance blockers. This advances the C2 chain without importing old workflow architecture or treating old templates as parameter authority.

Rejected alternatives:
Importing legacy planners, copying old engine templates, letting legacy refs choose final parameters, adding live tool execution, or emitting final engine inputs from selected workflow records.

Why old architecture was not reused:
Old flows mix workflow planning, templates, execution assumptions, and status state. TASK-C2-005 only records pre-execution decisions and blockers before ResearchDecisionPackage compilation.

New package/component:
`chem_compute_campaign.research_decision.MethodDecisionModel`, `ModelingDecisionModel`, `ParameterDecisionSetModel`, and `select_method_and_parameters`.

Validation evidence:
`uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`; `uv run pytest packages/chem_compute_campaign -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
ResearchDecisionPackage compilation, policy-backed method profiles, live source extraction, final input rendering, authorization gates, artifact/provenance binding, and real validation remain future tasks.
```

## TASK-CORE-001 Notes

```text
Legacy path:
No legacy production files were copied or imported. Design anchor lookup verified `legacy.cas_research_os.workflow.state_objects` and `legacy.vasp.task_runtime.transition` as references for state-object and transition concerns.

Behavior reused:
No legacy code was reused. The anchors were used only to preserve prohibitions against legacy architecture ownership, global mutable state, runner submission side effects, and claim/promotion semantics.

Why it is valuable:
The old projects show why state objects must not silently include runner handles, remote receipts, or claim/promotion semantics. This slice encodes that boundary in tests for forbidden fields.

Alternatives compared:
Existing Chem Compute Pydantic contracts, AiiDA semantic reference, legacy state anchors, and a narrow core-owned implementation.

Selected option and reason:
Implement a narrow core-owned state model seed module because the target is Chem Compute's single formal state object boundary, not a legacy state machine or external workflow engine.

Rejected alternatives:
Copying legacy task runtime transitions, importing old workflow state objects, adding global mutable state, adding runner submission side effects, or making fixture model creation imply claim/promotion success.

Why old architecture was not reused:
Legacy flows couple state transitions with execution/runtime behavior. TASK-CORE-001 only defines local state seed objects and pure builders.

New package/component:
`chem_compute_core.models_state`.

Validation evidence:
`uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
Persistent state store, TaskCenter service, authorization tickets, execution state transitions, artifact/provenance persistence, and event publication remain future tasks.
```

## TASK-CORE-002 Notes

```text
Legacy path:
No legacy production files were copied or imported. Design anchor lookup verified `legacy.md.execution_authorization.build_decision` and `legacy.cas_research_os.governance.side_effect_policy` as references for approval-decision and side-effect boundary concerns.

Behavior reused:
No legacy code was reused. The anchors were used only to preserve prohibitions against unbounded scope, uncontrolled side effects, runner submission side effects, remote receipts, and claim/promotion semantics.

Why it is valuable:
The old projects show why authorization records must stay separate from execution runners and success claims. This slice encodes that boundary in tests for bounded grants, side-effect levels, command-scope requirements, expiration, and forbidden fields.

Alternatives compared:
Existing Chem Compute Pydantic contracts, existing no-op compute authorization semantics, legacy authorization/side-effect anchors, and a narrow core-owned implementation.

Selected option and reason:
Implement a narrow core-owned authorization ticket seed module because the target is Chem Compute's approval request -> decision -> ticket object boundary, not a legacy approval workflow, runner, or policy engine.

Rejected alternatives:
Copying legacy authorization builders, importing old side-effect policy modules, adding an approval workflow service, adding runner command matching, emitting remote submit receipts, or making fixture ticket creation imply execution approval or claim/promotion success.

Why old architecture was not reused:
Legacy flows couple authorization, execution assumptions, command experience, and status state. TASK-CORE-002 only defines local ticket seed objects and pure builders.

New package/component:
`chem_compute_core.authorization`.

Validation evidence:
`uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
Persistent authorization store, TaskCenter admission, runner command matching, execution state transitions, artifact/provenance persistence, and event publication remain future tasks.
```

## TASK-CORE-003 Notes

```text
Legacy path:
No legacy production files were copied or imported. Design anchor lookup verified `legacy.gaussian.remote_action_service.record` and `legacy.vasp.task_runtime.transition` as references for remote-action receipt recording and execution-state transition concerns.

Behavior reused:
No legacy code was reused. The anchors were used only to preserve prohibitions against legacy architecture ownership, global mutable state, runner submission side effects, remote receipts, claim release, and promotion semantics.

Why it is valuable:
The old projects show why artifact/provenance receipts must stay separate from runners and remote submission records. This slice encodes that boundary in tests for local integrity metadata, evidence ceilings, output refs, and forbidden fields.

Alternatives compared:
Existing Chem Compute artifact/provenance contracts, AiiDA/W3C PROV semantic references, legacy remote-action/task-runtime anchors, and a narrow core-owned implementation.

Selected option and reason:
Implement narrow core-owned artifact/provenance receipt seed models because the target is Chem Compute's local receipt/event object boundary, not a legacy remote action recorder, artifact store, event bus, or workflow engine.

Rejected alternatives:
Copying legacy remote-action recorders, importing old task-runtime transitions, adding artifact/provenance persistence, adding content-addressed storage, adding event publication, or making fixture receipt creation imply accepted evidence or scientific success.

Why old architecture was not reused:
Legacy flows couple remote actions, execution state transitions, receipts, and runtime status. TASK-CORE-003 only defines local receipt/event seed objects and pure builders.

New package/component:
`chem_compute_core.artifact_provenance` and `chem_compute_core.provenance_events`.

Validation evidence:
`uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run ruff check packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py packages/chem_compute_core/src/chem_compute_core/provenance_events.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py`.

Remaining risk:
Artifact store, provenance store, content addressing, event publication, TaskCenter admission, runner collection, evidence binding, and claim review remain future tasks.
```

## TASK-KNOW-001 Notes

```text
Legacy path:
`D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\packages\core_models\chemresearch_core_models\evidence.py`

Behavior reused:
No legacy code was reused. The legacy `EvidenceRecordModel` anchor was verified present and used only as a behavior-boundary reference for evidence/source/provenance/review concerns.

Why it is valuable:
The old model shows evidence records should carry source and provenance context, but the old project layout and claim/review semantics must not become the new knowledge architecture.

Alternatives compared:
Existing Chem Compute core evidence/claim governance contracts, `SLICE-KNOW-001` no-OSS dependency decision, legacy evidence-path anchor, and a narrow knowledge-owned implementation.

Selected option and reason:
Implement narrow knowledge-owned evidence and draft-claim seed models because the target is Chem Compute's local EvidenceRecord/Claim object boundary, not a legacy evidence store, review workflow, or claim-release system.

Rejected alternatives:
Copying the legacy dataclass model, importing legacy packages, adding a knowledge graph store, adding evidence ledger persistence, adding claim review/release workflow, or making fixture evidence imply accepted claims or scientific success.

Why old architecture was not reused:
Legacy evidence models include old project-specific ownership and review/status semantics. TASK-KNOW-001 only defines local fixture-level evidence and draft-claim seed objects under the current package boundary.

New package/component:
`chem_compute_knowledge.evidence_service` and `chem_compute_knowledge.claim_service`.

Validation evidence:
`uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q`; `uv run pytest packages/chem_compute_knowledge -q`; `uv run ruff check packages/chem_compute_knowledge/src/chem_compute_knowledge/evidence_service.py packages/chem_compute_knowledge/src/chem_compute_knowledge/claim_service.py packages/chem_compute_knowledge/src/chem_compute_knowledge/__init__.py packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py`.

Remaining risk:
Durable knowledge store, evidence ledger, claim store, claim review/release workflow, evidence package binding, report qualification, and accepted/external claim validation remain future tasks.
```

## TASK-OPS-001 Notes

```text
Legacy path:
No legacy production files were copied or imported. Design anchor lookup verified `legacy.ml.repo_patch.generate_repo_patch` and `legacy.ml.sandbox_provider.sandbox_flow` as references for repair patch and sandbox-flow concerns.

Behavior reused:
No legacy code was reused. The anchors were used only to preserve prohibitions against direct file patching, uncontrolled sandbox execution, subprocess validation side effects, runner submission, claim release, and promotion semantics.

Why it is valuable:
The old project anchors show why repair admission must be explicit about admitted scope, forbidden scope, sandbox refs, validation attempt refs, and reentry decisions before a repair can be considered for mainline use.

Alternatives compared:
Existing Chem Compute core state/authorization/artifact/evidence seed contracts, custodian semantic recovery concepts, legacy repo-patch/sandbox anchors, and a narrow core/ops-owned implementation.

Selected option and reason:
Implement narrow fixture-level repair admission, attempt, and reentry seed models because the target is Chem Compute's repair-boundary object contract, not a legacy patch generator, sandbox provider, repair runtime, or workflow engine.

Rejected alternatives:
Copying legacy repo-patch or sandbox providers, importing old machine-learning packages, adding a sandbox runtime, applying patches, running validation commands, adding repair ledger persistence, or making fixture reentry decisions imply capability promotion or final success.

Why old architecture was not reused:
Legacy repair flows couple patch generation, sandbox execution, subprocess behavior, and runtime status. TASK-OPS-001 only defines local repair-boundary objects and pure builders under current core/ops package ownership.

New package/component:
`chem_compute_core.repair_contracts` and `chem_compute_ops.repair_ops`.

Validation evidence:
`uv run pytest packages/chem_compute_ops/tests/test_repair_admission.py -q`; `uv run pytest packages/chem_compute_ops -q`; `uv run pytest packages/chem_compute_core -q`; `uv run python tools/verify_repo_contracts.py`.

Remaining risk:
TaskCenter repair admission, sandbox runtime, patch application, validation command execution, repair ledger persistence, artifact/provenance/evidence binding, claim review, and capability promotion remain future tasks.
```

| LR-0018 | 2026-06-25 | design-tree state/TaskCenter references surfaced via `08_实施规格/IMPLEMENTATION_QUEUE.yaml`, `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`, `08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md`, `02_控制与编排/02_任务中枢层.md`, and `02_控制与编排/04_状态体系与状态解释体系.md` | TaskCenter admission and state-interpretation behavior relevant to ResearchDecisionPackage-gated TaskGraph readiness | C/E | `packages/chem_compute_ops`; `docs/execution/COMPONENT_REGISTRY.md`; `docs/execution/INTERFACE_REGISTRY.md` | used as design/reference and rejection evidence only; no code copied; selected a narrow local TaskCenter admission DTO gate over any legacy state/runtime/task-center architecture | TaskCenter admission RED/GREEN tests + ops/core package tests + verifier + full pytest + pre-commit | old TaskCenter/state-runtime architecture, queue/state-center coupling, runner submission, and final-input/claim-release behavior excluded | accepted | TASK-OPS-002 |
| LR-0019 | 2026-06-25 | `legacy.vasp.task_runtime.transition` via design-tree anchor map and `02_控制与编排/04_状态体系与状态解释体系.md` | state-transition/status-index behavior relevant to authoritative state explanations | C/E | `packages/chem_compute_core/src/chem_compute_core/state_center.py`; `docs/execution/COMPONENT_REGISTRY.md`; `docs/execution/INTERFACE_REGISTRY.md` | used as behavior-boundary reference only; no code copied; selected a narrow core-owned local StateTransition/StateExplanation DTO seed over legacy task runtime/status architecture | State center RED/GREEN tests + core package tests + verifier + full pytest + pre-commit | legacy global mutable runtime state, runner submission, event-loop coupling, claim/promotion semantics, and final-success wording excluded | accepted | TASK-CORE-004 |
| LR-0020 | 2026-06-25 | design-tree TaskCenter/state documents and legacy state-runtime anchors from the state-system crosswalk | TaskCenter admission state explanation behavior after ResearchDecisionPackage-gated TaskGraph readiness | C/E | `packages/chem_compute_ops/src/chem_compute_ops/task_center.py`; `docs/execution/COMPONENT_REGISTRY.md`; `docs/execution/INTERFACE_REGISTRY.md` | used as behavior-boundary reference only; no code copied; selected a narrow ops bridge into core `StateExplanationModel` over legacy status feeds, runtime loops, queue coupling, or dashboard state architecture | TaskCenter admission RED/GREEN tests + ops/core package tests + verifier + full pytest + pre-commit | legacy global mutable status feeds, runner submit coupling, projection-as-truth behavior, final-input readiness, claim/promotion semantics, and final-success wording excluded | accepted | TASK-OPS-003 |
| LR-0031 | 2026-07-07 | `legacy.vasp.input_compile.vasp_inputs` via design-tree anchor map and `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\integrations\pymatgen_input_set_bridge.py` | VASP input-set planning boundary relevant to previewing required INCAR/KPOINTS/POSCAR/POTCAR roles after task-family and ResearchDecisionPackage gates | C/E | `packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py`; `docs/execution/COMPONENT_REGISTRY.md`; `docs/execution/INTERFACE_REGISTRY.md` | used as behavior-boundary reference only; no code copied; selected a narrow pure preview receipt over legacy pymatgen bridge imports, file materialization, final rendered inputs, or runtime coupling | input-preview RED/GREEN tests + VASP package tests + verifier + fast-start closeout | legacy input-set bridge architecture, pymatgen runtime dependency, filesystem writes, run-directory creation, final INCAR/KPOINTS/POSCAR/POTCAR rendering, POTCAR selection, runner submission, artifact promotion, claim/promotion semantics, and final-success wording excluded | accepted | TASK-0079 |
| LR-0032 | 2026-07-07 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\builders\fetchers\provider_index.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\builders\fetchers\providers.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\builders\fetchers\fetcher.py` | OPTIMADE-first structure provider metadata and source-fetcher boundary behavior relevant to a governed MCP provider catalog | C/E | `tools/mcp/servers/structure.py`; `docs/execution/SOURCE_REGISTRY.md`; `docs/execution/COMPONENT_REGISTRY.md`; `docs/execution/INTERFACE_REGISTRY.md` | used as behavior-boundary reference only; no code copied or imported; selected official provider/API references plus existing source registry rows and a narrow MCP dry-run/fixture replay surface over the legacy fetcher architecture | provider RED/GREEN tests + direct provider/redaction script + structure-only MCP tools/list smoke + Ruff + compileall + verifier | legacy fetcher registry architecture, live network retrieval, cache/global state, source artifact persistence, canonicalization, conversion receipt persistence, engine handoff, claim evidence, and compatibility imports excluded | accepted | TASK-0098 |
| LR-0033 | 2026-07-08 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\builders\fetchers\provider_index.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\builders\fetchers\providers.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\cas_md_automation\src\cas_md_automation\builders\fetchers\fetcher.py` | live structure provider boundary behavior and optional-secret handling relevant to the MCP source-record live metadata path | C/E | `tools/mcp/servers/structure.py`; `docs/execution/SOURCE_REGISTRY.md`; `docs/execution/CAPABILITY_REGISTRY.md` | used as behavior-boundary reference only; no code copied or imported; selected official provider APIs/protocol endpoints plus current MCP/source-registry contracts over the legacy fetcher/cache architecture | focused split structure provider tests + direct all-provider live script + structure-only MCP catalog/COD live smoke + Ruff + compileall | legacy fetcher registry architecture, cache/global state, source artifact persistence, canonicalization, conversion receipt persistence, engine handoff, claim evidence, compatibility imports, and secret value exposure excluded | accepted | TASK-0101 |
| LR-0034 | 2026-07-08 | `D:\SYSTEM\Desktop\VASPilot-main` task-objective reference and structure/VASP closure gap list supplied by the user | VASP/structure MCP final-closure behavior reference: source-to-canonical handoff, conversion receipt, lineage, builder candidate fingerprinting, submit gate, and result-qualification boundaries | C/E | `tools/mcp/servers/structure.py`; `tools/mcp/servers/vasp.py`; `tools/mcp/servers/gaussian.py`; `tools/mcp/servers/md_analysis.py`; `tools/mcp/servers/md_engine.py` | used as user-authorized behavior-boundary reference only; no code copied or imported; selected current MCP contracts and narrow internal gates over legacy workflow architecture or compatibility imports | RED/GREEN structure builder test + focused structure/VASP/Gaussian/MD tests; final Ruff/compileall/repo contracts/installer smoke recorded in TEST_EVIDENCE | legacy workflow architecture, package/import paths, CLI compatibility, duplicated stores/runners/validators, hard-coded cluster assumptions, and final-success wording excluded | accepted | TASK-0106 |
| LR-0035 | 2026-07-12 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_control_loop_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_executor_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\agent\orchestration_provider\provider.py` | mission loop, executor, and recovery-context behavior relevant to campaign repair branch orchestration boundaries | C/E | `packages/chem_compute_campaign/src/chem_compute_campaign/repair_orchestration.py`; `packages/chem_compute_campaign/tests/test_repair_orchestration.py` | used as behavior-boundary reference only; no code copied or imported; selected current Chem Compute core repair contracts plus a narrow campaign DTO over legacy mission/executor/recovery architecture | RED/GREEN repair orchestration selector + required campaign/ops selector + Ruff + py_compile + repo contracts + diff check recorded in `TEST-0663` | legacy mission loop architecture, direct executor dispatch, patch application, sandbox runtime, queue/status coupling, old package imports, claim release, and final-success wording excluded | accepted | SYS-T0060 |
| LR-0036 | 2026-07-12 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_control_loop_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\vasp_calculDFT\automation\services\mission_executor_service.py`; `D:\SYSTEM\Desktop\codex-main\chemistry_programs\machine_learning\providers\agent\orchestration_provider\provider.py` | mission loop and orchestration-provider behavior relevant to local multi-engine campaign dry-run wiring | C/E | `packages/chem_compute_campaign/src/chem_compute_campaign/multi_engine_dry_run.py`; `packages/chem_compute_campaign/tests/test_campaign_multi_engine_dry_run.py` | used as behavior-boundary reference only; no code copied or imported; selected current Chem Compute scheduler and workflow contracts plus a narrow campaign dry-run receipt over legacy mission-loop or provider architecture | RED/GREEN multi-engine dry-run selector + required campaign selector + Ruff + py_compile + repo contracts + diff check recorded in `TEST-0664` | legacy mission loop architecture, direct executor dispatch, queue/status coupling, old package imports, workflow runtime ownership, artifact promotion, claim release, and final-success wording excluded | accepted | SYS-T0061 |
