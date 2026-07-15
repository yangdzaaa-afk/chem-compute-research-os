# Task Log

## PROM-T0006 persisted provenance graph and lineage round trip

- Status: completed as a standalone public-contract capability slice with authorized local persistent-write validation; maturity is `L5 local_real_execution_validated` / `candidate`, with no production capability promotion.
- Operator: codex; authorization record: `auth.prom-t0006-local-provenance-store-20260715`.
- Readiness: dependency use of `PROM-T0005`'s v1 local `ArtifactStore`, current authorization receipt refs, and existing `DomainRef`/evidence/reference-graph contracts passed for candidate integration only. Shared S3/MinIO, durable evidence packages, claim release, and production promotion were not authorized.
- Implementation: added the greenfield `chem_compute_core.provenance_store.v1` contract, canonical schema/serialization/hash/object-key helpers, typed graph/read/write/storage/result-lineage DTOs, and the authoritative `ResultPackage`. `chem_compute_ops.ArtifactBackedProvenanceStore` performs no direct file I/O and delegates all persistence to `ArtifactStore`.
- Integrity behavior: required lineage includes input, output, log, validation, authorization receipt, producing node, and evidence refs. Duplicate nodes/edges, orphaned endpoints, cycles, ambiguous edges, wrong ref roles, malformed receipt refs, noncanonical bytes, tampered objects/manifests, wrong media/role/graph identity, and profile/namespace/object-key/hash/size receipt misbinding are rejected before result-package reconstruction.
- Real local evidence: current-source run `run.prom-t0006.local-provenance-store-20260715-v1` persisted a 2596-byte canonical graph under the authorized B-drive root, securely retried it with the prior manifest hash, read it, and reconstructed `result.prom-t0006.local.001`. Graph SHA-256 is `9268cce535d08e19e37f254b192b5534cb6eaa90d314e0f9f1495ea6ede81bb9`; manifest/retry SHA-256 is `20b20e2045316694c004f12373ae566b69c7d3979e4947a626315e929cc71d8c`; all round-trip/integrity flags are true and shared infrastructure was not touched.
- Reuse decision: reused current Chem Compute contracts and Python/Pydantic serialization/hash primitives. W3C PROV, AiiDA, NetworkX, and rustworkx were compared as semantics/runtime candidates; no dependency was adopted because the bounded v1 lineage contract does not need another graph engine. Legacy provenance/CAS infrastructure remains rejected duplicate core infrastructure and no legacy source or installed Chem Compute MCP copy was used.
- Validation: `TEST-0694` records the review RED `6 failed, 3 passed`, security/schema GREEN `9 passed`, final related `62 passed`, required core+ops `537 passed, 1 warning in 885.96s`, touched Ruff/py_compile/mypy, schema/YAML/ledger/repository checks, and the authorized current-source local graph write/secure-retry/read/reconstruct evidence. The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no installed Chem Compute MCP, network, SSH/SLURM, shared database/vector/object store, S3/MinIO, queue, overwrite/delete, evidence-package persistence, claim creation/release, scientific conclusion, or capability promotion occurred.
- Queue outcome: `PROM-T0006` completed in `INIT-0293`; `PROM-T0007` is released under its own public-contract hard gate. `GAP-003` remains open for durable evidence packages, prior-smoke backfill, and shared production adapters.
- Process delta: slow point: persistence composition required rechecking identity at both provenance and artifact-store receipt boundaries; repeated work: profile/namespace/key/hash binding also appeared in `PROM-T0005`; reusable automation: focused misbinding tests now preserve this shared adapter pattern; proposed rule/script change: no new framework, keep checks in contract tests; apply now: yes, added receipt-identity validation before closeout.

## PROM-T0005 durable local artifact-store adapter

- Status: completed as a standalone database/object-store-write `L3_real_compute_or_infra` task; maturity is `L5 local_real_execution_validated` / `candidate`, with no production capability promotion.
- Operator: codex; authorization record: `auth.prom-t0005-local-artifact-store-20260713`.
- Readiness: dependency use of the current ticket and content-addressed receipt boundary remains candidate-only after `PROM-T0004`; the task was allowed to perform bounded local writes under `B:\Chem_Compute\work\PROM-T0005\artifact-store`. Shared S3/MinIO, databases, remote mutation, deletion, and production promotion were not authorized.
- Implementation: replaced the old write-only `register_file` protocol with the greenfield `chem_compute_core.artifact_store.v1` write/read port and no compatibility layer. Core owns typed profiles, namespace policy, write admission, requests/receipts, canonical persisted metadata, contract version, and missing/integrity errors. Ops owns `LocalArtifactStoreAdapter`, which installs content-addressed object and manifest files atomically, never overwrites, verifies both hashes on read, and requires the prior manifest hash for an existing-pair retry.
- Security and integrity repairs: RED proved that same-ID profile spoofing could bypass configured adapter settings, unknown manifest fields were ignored, a tampered manifest could be accepted on retry, and runtime type introspection of the old cross-module protocol raised `NameError`. The final contract binds the exact profile object, forbids extra persisted fields, validates authorization receipt refs, anchors retries to the prior manifest hash, and defines the protocol beside its DTOs while retaining the single `chem_compute_core.ArtifactStore` public export.
- Real local evidence: final current-source run `run.prom-t0005.local-artifact-store-20260713-v3` wrote 69 bytes, securely retried, and read them under the authorized B-drive root. Content SHA-256 is `ca61315a0ba41208524042411ac01b6b0f7a0cb2dc3a9ac7dedbe019f37dc71d`; manifest/retry SHA-256 is `725a34192fa23226aa40cb566d6716ea636e5efc91e8ba863c66824576970b8f`; `round_trip_equal=true`, `secure_retry_equal=true`, `integrity_verified=true`, and `shared_infrastructure_touched=false`.
- Reuse decision: reused current Chem Compute contracts and Python standard-library file/hash primitives. boto3, MinIO, s3fs, and fsspec were compared but not adopted because shared S3/MinIO is a later authorization/dependency gate. Legacy artifact/CAS infrastructure remains rejected duplicate core infrastructure; no legacy source file or installed Chem Compute MCP copy was used.
- Validation: `TEST-0693` records the initial RED, final focused `16 passed`, required final core+ops `511 passed, 1 warning in 1015.41s`, touched Ruff/py_compile and repository closeout checks, plus the authorized final source-backed smoke. The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no S3/MinIO, shared database/vector store, network, SSH/SLURM, remote mutation, overwrite/delete, persistent provenance/evidence package, signed authorization authority, artifact promotion, claim release, scientific conclusion, or capability promotion occurred.
- Queue outcome: `PROM-T0005` completed in `INIT-0292`; `PROM-T0006` is released under its separate public-contract hard gate. `GAP-003` remains open for durable provenance, evidence, backfill, and shared production adapters.
- Process delta: slow point: late review found that blind idempotent retry lacked a trusted manifest anchor and required a final full rerun; repeated work: persistent adapters need exact configured-profile binding and prior-receipt integrity anchors; reusable automation: contract-introspection, spoofed-profile, strict-manifest, blind-retry, tamper, and round-trip tests now enforce this pattern; proposed rule/script change: keep these checks in the shared port tests rather than add a new framework; apply now: yes, implemented in the v1 contract and tests.

## PROM-T0004 authorization dependable-upstream review

- Status: completed as a standalone `capability_promotion` review; dependable-upstream promotion was not granted.
- Operator: codex.
- Readiness: dependency gate passed on `PROM-T0001` side-effect inventory, `PROM-T0002` ticket enforcement, and `PROM-T0003` stable decision receipts. Allowed mode was `promotion_allowed` for evidence review only; batching stopped because the next task, `PROM-T0005`, crosses the separate database/object-store write hard gate.
- Review result: `capability.production.authorization_ticket_enforcement` and `capability.production.authorization_decision_receipts` remain `integration_validated` / `candidate`. Evidence refs are `PROM-T0001` through `PROM-T0004`, `TEST-0689` through `TEST-0692`, and `INIT-0288` through `INIT-0291`.
- Approved downstream scope: later local runner, durable evidence-package, and negative-admission work may cite the ticket enforcement and receipt refs as candidate evidence only. They are not production authorization authority, real-run approval, manual-takeover approval, scientific evidence, claim-release evidence, or proof that every CLI/API/MCP entrypoint has converged.
- Remaining blockers: process-local receipt lookup is not durable or tamper-verifiable; content-addressed receipt IDs are not signatures, trusted timestamps, or an authorization authority; real runner transport is not promoted; CLI pre-runner refusals and developer MCP file-ticket paths still do not emit the shared receipt contract; manual-takeover execution and rollback/recovery integration remain missing.
- Rollback plan: remove the `PROM-T0004` review records and revert queue/task/ledger updates in `INIT-0291`; if the underlying ticket enforcement or receipt contract must roll back, use the scoped rollback policies recorded for `PROM-T0002` and `PROM-T0003`.
- Validation: `TEST-0692` records the required registry text check and repository contract check.
- Queue outcome: `PROM-T0004` completed in `INIT-0291` as `not_promoted`; `PROM-P001` is completed as an enforcement/receipt package, `GAP-002` remains open, and `PROM-T0005` is released as the next available task under its database/object-store write hard gate.
- Process delta: slow point: promotion reviews require several registries to say the same boundary consistently; repeated work: every promotion/non-promotion needs evidence refs, downstream scope, rollback plan, and blockers; reusable automation: a future promotion-record linter could check those fields, but this is not yet repeated enough in the `PROM-T####` queue to justify new tooling; apply now: no.

## PROM-T0003 authorization decision receipts

- Status: completed as a standalone public-contract `L2_capability_slice`; `PROM-T0004` is released under its separate capability-promotion hard gate.
- Operator: codex.
- Readiness: the dependency gate passed on `PROM-T0002` ticket enforcement, the existing core ticket validator, and the shared runner contracts. The closure gate required deterministic citeable receipts for approval, ordinary refusal, expiration, wrong scope, over-budget, and manual-takeover decisions, plus no-op/local-fake/SSH-Slurm result linkage. Allowed mode was `implementation_allowed`; no real side effect or capability promotion was authorized.
- Implementation: `AuthorizationEvidenceReceiptModel` is now the versioned `chem_compute_core.authorization_receipt.v1` public contract. It records the evaluated context, receipt kind, gate result, blockers, authoritative refs, evidence refs, UTC decision time, and SHA-256 content address; `receipt_id` is derived from the full canonical payload and `.ref()` returns an `authorization_receipt` `DomainRef`. `evaluate_authorization_ticket_for_side_effect` returns the gate and aligned receipt from one evaluation, while `build_compute_authorization_evidence_receipt` records concrete runner decisions without rerunning a different validator.
- Runner linkage: issued tickets now project approval-decision ref and side-effect level into `ComputeAuthorization`. No-op admission, `LocalFakeRunner`, and `SshSlurmRunner` create approval or refusal receipts before handle creation, local mutation, or injected transport calls; submit, poll, log, collect, and cancel results carry receipt refs. A core-owned process-local journal provides defensive-copy lookup for those refs, no-op provenance/compute-run records cite the decision receipt, and campaign dry-run CLI/local evidence projections expose the full receipt and bind its ref into evidence context.
- Failure repair: RED tests proved different refusal reasons collided under the old ticket/action/status ID, runner responses had no receipt refs, resource-budget denial could still emit an approval receipt, and naive expiration timestamps raised offset-naive/offset-aware comparison errors. The implementation now hashes the full decision payload, combines no-op authorization/resource admission before classifying the receipt, and normalizes expiration comparison to UTC.
- Public contract record: `ComputeAuthorization`, runner response DTOs, core exports, `schemas/compute_authorization.schema.json`, `INTERFACE_REGISTRY`, and the side-effect audit were updated together. The audit records that CLI pre-runner refusal payloads and the developer MCP's separate file-ticket shape remain explicit `PROM-T0004` promotion blockers rather than claiming silent compatibility.
- Reuse decision: reused current Chem Compute Pydantic DTOs, `GateResult`, `DomainRef`, ticket validator, `RunnerPort`, and runner adapters. Pydantic 2.13.4, OPA decision logs, CloudEvents, and OpenTelemetry log semantics were compared; no new dependency was adopted because the receipt is a Chem Compute domain-authoritative contract and Python's standard SHA-256/canonical JSON path is sufficient.
- Validation: `TEST-0691` records all RED/GREEN selectors, the required complete core+ops run (`499 passed, 1 warning in 2364.63s`), and the downstream campaign/run-CLI regression repair (`10 failed, 17 passed` -> `1 failed, 26 passed` -> `27 passed`). The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no persistent or signed authorization service, durable receipt store, real transport qualification, remote compute, queue consumption, shared database/object-store/vector-store write, manual-takeover execution path, claim release, scientific success, or capability promotion occurred.
- Queue outcome: `PROM-T0003` completed in `INIT-0290`; `PROM-T0004` is the only available task and must decide promotion from evidence plus the recorded CLI/MCP and persistence blockers.
- Process delta: slow point: the required selector spends most of its time in source-MCP subprocess integration tests; repeated work: each runner previously converted authorization failures independently without a shared receipt identity; reusable automation: the core receipt builder and process-local journal now centralize hashing, refs, and lookup; proposed rule/script change: keep the shared contract and avoid a new test-runner framework until another batch proves the subprocess cost is fixable without weakening coverage; apply now: yes for shared receipt reuse, no for new tooling.

## PROM-T0002 authorization ticket enforcement

- Status: completed as a standalone authorization/security `L2_capability_slice`; `PROM-T0003` is released under its separate public-contract hard gate.
- Operator: codex.
- Readiness: the dependency gate passed on the existing authorization-ticket validator and `PROM-T0001` side-effect inventory. The closure gate required denial before any runner handle, local lifecycle mutation, or injected SSH/Slurm transport call. Allowed mode was `implementation_allowed`; no real side effect was authorized for this task and capability promotion remained blocked.
- Implementation: `ComputeAuthorization` now carries the issued ticket ref, allowed actions, and target environment projected by the core ticket bridge. The run CLI rejects id-only authorization, validates an `AuthorizationTicketModel` file against action, local target, runner profile, command, and zero-resource fake-runner scope, and only then builds the runner authorization. Campaign CLI dry-run now creates its default local no-op authorization through the same issued-ticket bridge. `NoOpRunner`, `LocalFakeRunner`, and `SshSlurmRunner` reject missing ticket projections, wrong actions, wrong targets, expired tickets, wrong profiles, and disallowed commands before handle creation or transport calls. Canonical Gaussian remote submit now returns a local authorization blocker before remote preflight, queue inspection, node selection, or module probing, while local read-only fixture preflight remains available. Local and remote command allowlists match complete command templates rather than unordered tokens.
- Contract record: the machine-readable `ComputeAuthorization` JSON Schema and interface registry now record the three ticket-projection fields and the v1 runner/CLI enforcement behavior. No compatibility bridge to legacy VASP/Gaussian/MD tools was added.
- Negative boundaries: id-only CLI authorization and caller-built non-ticketed runner DTOs are denied; `RecordingRemoteExecutor` receives no call on denial; canonical Gaussian remote submit reports `remote_mutation_performed=false` without starting remote preflight when authorization is absent; queue replay remains P0 with `side_effects_replayed=false` and `queue_publish` forbidden; S3/Qdrant shared writes remain denied without a ticket and report no shared infrastructure touched; unapproved `manual_takeover` is rejected by the ticket validator. No real compute, remote mutation, queue consumer, database/object-store/vector-store write, manual takeover, authorization receipt contract, claim release, or capability promotion occurred.
- Reuse decision: reused the existing Chem Compute ticket model, validator, bridge, runner port, fake runner, and SSH/Slurm adapter. OPA, Casbin, Oso, and Cedar were considered but not adopted because this task needed enforcement of an existing narrow contract rather than a new policy engine; no dependency or external code was added.
- Validation repair: the required cross-package run exposed source-MCP regressions instead of accepting them as historical debt. Packmol now resolves the package-owned native binary and reads its input through a file handle; canonical Structure fixtures request source snapshots explicitly; VASP preflight/acceptance fixtures carry complete evidence-chain summaries; the preflight MCP schema shares the canonical-submit evidence fields under `vasp-preflight-evidence-chain.v1`; empty `CONTCAR` falls back to `POSCAR` while parent/interface relax remains non-blocking `REVIEW`.
- Validation: RED/GREEN evidence and final closeout commands are recorded in `TEST-0690`. The required cross-package selector finished `516 passed, 1 warning`; the warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Queue outcome: `PROM-T0002` completed in `INIT-0289`; `PROM-T0003` is the only available task.
- Process delta: slow point: the required broad selector exposed stale source-MCP schemas and fixtures only after a long run; repeated work: authorization fields and VASP submit evidence fields had parallel model/schema/test definitions; reusable automation: the foundation contract test locks ticket projections to the checked-in schema, while shared `vasp_submit_chain_schema_properties()` and `vasp_submit_preflight_refs()` remove the repeated VASP definitions; proposed rule/script change: keep these shared helpers rather than add a new framework; apply now: yes.

## PROM-T0001 production side-effect entrypoint inventory

- Status: completed after refreshing the structured production side-effect entrypoint audit and releasing `PROM-T0002` as the next gated task.
- Operator: codex.
- Readiness note: this task is audit-only with hard gate `none`; it is allowed to update inventory code, tests, queue state, and ledgers. The next task, `PROM-T0002`, changes authorization/security behavior and is split as a separate hard-gated task.
- Summary: `_side_effect_entrypoint_audit.py` now carries production-promotion fields for every known CLI, runner, queue, storage, compute, remote, authorization, developer-tooling, and MCP side-effect family. Each record includes source refs, side-effect level, current gate status, current gate strength, missing production blocker, next `PROM-T####` boundary, and exact next code/test files. The audit also adds the `chem-compute run submit/observe/logs/collect/cancel` local fake-runner lifecycle path that was absent from the old `SYS-T0009` inventory.
- Source anchors: `docs/execution/PRODUCTION_GAP_LEDGER.md:GAP-002`; `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `docs/03_CODEX_EXECUTION_PROTOCOL.md`; `03_执行与数据/03_审批_门禁_权限_人工接管.md`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md`; `07_附录/08_授权与副作用票据模板.md`.
- Scope boundary: no real compute, remote mutation, queue consumer, database/object-store/vector-store write, model download/training, authorization behavior change, public receipt contract change, claim release, final success, or capability promotion.
- Validation: `TEST-0689` records the focused audit selector, Ruff, py_compile, structured queue check, text checks, repository contracts, and diff check.
- Process delta: slow point: old `SYS-T####` audit metadata remained useful but stale for the new `PROM-T####` queue; repeated work: side-effect tasks need the same source/gate/blocker/files/tests matrix; reusable automation: future queue generation could seed audit follow-up task refs from `AGENT_PRODUCTION_PROMOTION_QUEUE.json`; proposed rule/script change: defer until after `PROM-T0002`, because enforcement may reshape the matrix; apply now: no.

## TASK-0113 MCP side-effect authorization hardening batch

- Status: completed after focused VASP/Gaussian MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: after VASP and Gaussian submit/readiness gates were tightened, a remaining direct risk was that helper tools could still write local files, execute remote file utilities, generate remote POTCARs, or plan scheduler rehome operations without a consistent authorization blocker.
- Summary: VASP restart preparation now blocks local and remote `write=true` calls without authorization before applying POSCAR/INCAR edits or remote restart scripts. VASP POTCAR generation now blocks local and remote `write=true` without authorization and no longer reads POTCAR content before the authorization gate. Gaussian checkpoint utilities now block remote write-producing calls such as `formchk` before remote execution when no authorization is supplied. Gaussian pending-job rehome now blocks non-dry-run rehome plans without authorization.
- Selected reuse path: reused existing MCP authorization helpers, VASP submit authorization shape, Gaussian remote authorization ticket validation, and current MCP router/install workflow. No new dependency, persistent authorization store, legacy import, final input approval, or scheduler implementation was added.
- Scope boundary: no real SSH/SLURM, no VASP or Gaussian execution, no remote mutation, no persistent artifact store, no final input approval, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed VASP restart/POTCAR helpers returned `applied`/`written` and Gaussian remote file/rehome helpers returned `completed`/`planned` without authorization. GREEN focused tests passed for VASP local/remote restart write blockers, VASP local/remote POTCAR write blockers, Gaussian remote file write blocker, Gaussian authorized file-write fixture, Gaussian rehome blocker, and adjacent submit/smoke authorization regressions. Ruff, MCP compileall, repository contracts, diff check, MCP installer sync, and installed-router VASP/Gaussian side-effect blocker smoke passed.
- Process delta: slow point: installed router smoke still needs a temporary Python import script for direct `chem_compute_call_tool` calls; repeated work: MCP batches repeatedly verify installed source sync plus route-level target tool calls; reusable automation: a small checked-in router smoke helper would reduce quoting and return-layer mistakes; proposed rule/script change: defer until after the next MCP runtime batch so the helper covers more than VASP/Gaussian blockers; apply now: no.

## PROCESS-20260707-TEXT-HYGIENE-GATE text hygiene gate hardening

- Status: completed as process-only workflow hardening after final closeout validation recorded in `TEST-0496`
- Operator: assistant
- Readiness note: startup context at HEAD `f85c8bb` showed no current task row, healthy design index, code graph content checked with no indexed-file changes while metadata lagged HEAD, and fresh Serena state. Current dirty state was limited to execution tooling, so this round selected workflow hardening rather than a new VASP mainline capability slice.
- Summary: Tightened text hygiene and closeout checks so changed non-Windows text files with CRLF line endings, documentation files containing accidental literal newline escape text, and `git diff --check` line-ending normalization warnings now fail the local gate instead of being summarized as pass-with-warning.
- Selected reuse path: reused existing `tools\check_text_files.py`, `tools\closeout_check.py`, the focused pytest runner, repository contracts, code-review-graph change analysis, Serena project context, and official Git `diff --check` documentation; no new dependency, product runtime import, external code copy, remote command, or design document was added.
- Scope boundary: process-only developer tooling; no product behavior, scientific default, public runtime contract, compute authorization, VASP final-input approval, filesystem materialization, run-directory creation, POTCAR rendering, runner dispatch, artifact/provenance/evidence store write, claim release, capability promotion, file deletion, or cleanup mutation.
- Validation: focused execution-tooling tests passed with 7 tests, including a RED/GREEN repair for Markdown inline code spans that start with `n`; touched-file Ruff passed; changed-file and full-repository text hygiene passed after normalizing the remaining historical CRLF working-tree files to the repository LF policy; read-only closeout passed repository contracts and `git diff --check`; targeted `pre-commit --files` passed after Ruff formatting.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; local `work\.uv-cache`, `work\tmp`, and `work\pytest-target` were reused/created as local validation support and no cleanup was required.
- Process delta: slow point: line-ending warnings were repeatedly recorded as non-blocking during closeout; repeated work: accidental CRLF had to be re-explained in multiple validation records; reusable automation: stricter text and closeout checks now block new occurrences while preserving valid Markdown inline code; proposed rule/script change: no further rule change after full-repository text hygiene passed under the existing `.gitattributes` LF policy; apply now: no.

## TASK-0094 VASP final input materialization preflight campaign observability

- Status: completed after final closeout validation recorded in `TEST-0492`
- Operator: assistant
- Readiness note: startup context at HEAD `ac75565` showed a clean repo, current task/capability registries, healthy design index, code graph content check with metadata lag but no indexed-file changes, and fresh Serena state; the mainline gap was that the VASP final-input/materialization preflight package from `TASK-0093` was not yet visible in campaign dry-run receipts, evidence metadata, local evidence context, or CLI payloads.
- Summary: Bound `build_vasp_final_input_materialization_preflight` into campaign dry-run derivation when `vasp_materialization_authorization` and a resolved VASP preview are supplied. Campaign now carries the resulting `vasp_final_input_materialization_preflight` through the receipt, evidence metadata, local evidence package context, and CLI JSON while continuing to expose the nested `vasp_materialization_authorization_preview` path.
- Selected reuse path: reused current Chem Compute `build_vasp_final_input_materialization_preflight`, VASP preview/bundle/readiness/authorization-preview contracts, `ComputeAuthorization`, existing campaign dry-run evidence/local-evidence/CLI serializers, focused pytest runner, and previous official VASP/pymatgen/ASE/custodian reference checks; rejected new dependencies, final VASP input rendering, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED failed as expected because `CampaignDryRunReceipt` and CLI payloads did not expose `vasp_final_input_materialization_preflight`. GREEN focused preflight derivation tests passed, affected campaign dry-run/CLI tests passed with 20 tests, campaign package passed with 63 tests, VASP input-preview tests passed with 16 tests, touched-file Ruff passed, repository contracts verified, `git diff --check` passed with known line-ending warnings only, and TASK-0094 fast-start closeout reported OSS gate pass with no closeout blocker.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: final-input-adjacent slices still require several synchronized registry updates; repeated work: preview -> bundle -> readiness -> authorization -> preflight setup now appears in VASP and campaign tests; reusable automation: the closeout ledger generator helps only with small fragments and still cannot update capability/component/interface/risk rows; proposed rule/script change: consider extending closeout tooling after one more repeated VASP observability slice; apply now: no.
## TASK-0093 VASP final input materialization preflight package

- Status: completed after final closeout validation recorded in `TEST-0490`
- Operator: assistant
- Readiness note: startup context at HEAD `c315e32` showed a clean repo, current task/capability registries, healthy design index, code graph content check with metadata lag but no indexed-file changes, and fresh Serena state; the mainline gap was that the VASP preview bundle, materialization readiness, and materialization authorization preview still had to be inspected as separate objects before a future final-input compiler boundary.
- Summary: Added `VaspFinalInputMaterializationPreflight` and `build_vasp_final_input_materialization_preflight` to `chem_compute_vasp`. The builder composes an existing `VaspInputPreviewReceipt`, target preview workdir, and materialization `ComputeAuthorization` through existing no-write preview-bundle, readiness, and authorization-preview helpers, then packages consistent refs, gate results, manifest, blockers, and next actions for the future final-input/materialization handoff.
- Selected reuse path: reused current Chem Compute `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `VaspInputMaterializationReadiness`, `VaspInputMaterializationAuthorizationPreview`, `ComputeAuthorization`, `GateResult`, package export patterns, adsorption fixture, and the focused pytest runner; treated official VASP input docs plus pymatgen/ASE/custodian VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed as expected because `VaspFinalInputMaterializationPreflight` and `build_vasp_final_input_materialization_preflight` did not exist. GREEN focused preflight test passed with 1 test, VASP input-preview file passed with 16 tests, VASP package passed with 25 tests, affected campaign dry-run/CLI tests passed with 18 tests, and touched-file Ruff passed.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: final-input-adjacent VASP slices still require manual ledger updates and repeated no-write boundary assertions; repeated work: preview -> bundle -> readiness -> authorization -> preflight setup now appears in VASP tests; reusable automation: a shared VASP preflight fixture helper may become worthwhile if the next final-input compiler slice repeats the same chain; proposed rule/script change: defer until that next slice; apply now: no.

## TASK-0092 VASP materialization authorization derivation in campaign dry-run

- Status: completed after final closeout validation recorded in `TEST-0492`
- Operator: assistant
- Readiness note: startup context at HEAD `f8db431` showed a clean repo, current design index, usable code graph with metadata lag but no indexed-file changes, fresh Serena cache, and `capability.campaign.dry_run_orchestration` one edge behind because callers still had to manually stitch VASP preview -> bundle -> readiness -> materialization authorization preview outside campaign dry-run.
- Summary: Added optional `vasp_materialization_authorization` input to campaign dry-run and CLI helper. When a VASP preview or readiness-gated preview is present, campaign now reuses the existing VASP no-write preview-bundle, materialization-readiness, and materialization-authorization helpers to derive the bounded authorization preview and expose it through receipt, evidence metadata, local evidence context, and CLI JSON.
- Selected reuse path: reused current Chem Compute `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `ComputeAuthorization`, campaign dry-run evidence/local-evidence serializers, and focused pytest runner; treated official VASP input docs plus pymatgen/ASE/custodian as references/future dependency candidates; rejected new dependencies because this slice only composes existing no-write DTOs and does not generate, approve, or materialize final VASP inputs.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED failed as expected because `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload` did not accept `vasp_materialization_authorization`; the ambiguity and missing-preview RED tests also failed at the same missing production API. GREEN focused derivation tests passed with 2 tests, boundary tests passed with 2 tests, affected dry-run/CLI files passed with 18 tests, campaign package passed with 61 tests, VASP input-preview tests passed with 15 tests, and touched-file Ruff passed after import-order repair.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: VASP materialization-adjacent slices still repeat fixture helper setup and manual ledger synchronization; repeated work: preview -> bundle -> readiness -> authorization now appears in VASP and campaign tests; reusable automation: a shared test helper may become worthwhile when the next final-input gate repeats it; proposed rule/script change: defer until the pattern repeats again outside this small slice; apply now: no.

## TASK-0091 VASP materialization authorization preview dry-run observability

- Status: completed after final closeout validation recorded in `TEST-0485`
- Operator: assistant
- Readiness note: startup context at HEAD `77aae00` showed the latest VASP materialization authorization preview existed in `chem_compute_vasp`, while `TASK_REGISTRY.md` and `CAPABILITY_REGISTRY.md` still left campaign dry-run/CLI observability one edge behind the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview path.
- Summary: Added optional `vasp_materialization_authorization_preview` binding to campaign dry-run spec/receipt, evidence metadata, local evidence context refs/metadata, and CLI payloads. The binding carries an externally supplied VASP authorization preview into the observable dry-run path while keeping final-input and POTCAR gates blocked and preserving no-write/no-run-directory/no-dispatch boundaries.
- Selected reuse path: reused current Chem Compute `VaspInputMaterializationAuthorizationPreview`, `VaspInputMaterializationReadiness`, `MaterializedInputBundle`, `GateResult`, `EvidenceRecord.metadata`, `DryRunEvidencePacket.context_metadata`, campaign VASP preview/bundle serializer patterns, and the focused pytest runner; treated official VASP input docs plus pymatgen/ASE/custodian VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: startup context first failed under default `uv run` cache/temp routing with a Windows PE resource access-denied error while installing `coverage`, then passed after setting `UV_CACHE_DIR` and `TMP/TEMP` to the Codex work directory; RED first failed as expected because `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload` did not accept `vasp_materialization_authorization_preview`; GREEN focused tests passed with 2 tests; affected dry-run/CLI tests passed with 14 tests; campaign package passed with 57 tests; VASP input-preview tests passed with 15 tests; Ruff initially reported `B009` on a fallback gate serializer and passed after a small style repair; final closeout is recorded in `TEST-0485`, and startup environment recovery is recorded in `TEST-0486`.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: final-input-adjacent observability slices repeat the same VASP preview -> bundle -> readiness -> authorization fixture setup in tests; repeated work: this pattern now appears in both VASP package and campaign observability tests; reusable automation: a shared fixture helper may be useful if the next slice repeats it again; proposed rule/script change: defer until another final-input gate repeats the pattern to avoid adding test abstraction too early; apply now: no.

## PROCESS-20260707-CLOSEOUT-TOOLS execution tooling hardening

- Status: completed as process-only workflow hardening
- Operator: assistant
- Readiness note: user requested four workflow optimizations after the focused pytest runner landed: ledger fragment generator, closeout aggregation, code graph metadata-lag noise reduction, and CRLF/LF warning noise reduction. This is process/tooling work only; it does not open a product capability task, change capability maturity, or alter scientific behavior.
- Summary: Replaced the placeholder ledger helper with a review-only fragment generator for `TASK_LOG`, `PR_LEDGER`, and `TEST_EVIDENCE`; added a read-only closeout aggregation command that runs git status, diff whitespace checks, repository contracts, and startup context; classified CRLF/LF line-ending warnings separately from real whitespace failures; and summarized the common code-graph metadata-lag case as non-blocking when incremental graph content checks found no indexed-file changes.
- Selected reuse path: extended existing `tools\update_execution_ledger.py`, reused `tools\start_task_context.py`, `tools\verify_repo_contracts.py`, the focused pytest runner, Python `argparse`/`subprocess` official behavior, and Git `diff --check` semantics; no new dependency, product runtime import, MCP wrapper change, remote command, or design document was added.
- Scope boundary: no product behavior, scientific default, public runtime contract, compute authorization, VASP final-input approval, filesystem materialization, run-directory creation, POTCAR rendering, runner dispatch, remote command, scheduler action, artifact/provenance/evidence store write, claim release, capability promotion, file deletion, or cleanup mutation.
- Validation: RED first failed because `build_ledger_fragments` and `tools\closeout_check.py` did not exist; focused execution-tooling tests then passed with 4 tests; affected core tooling tests passed with 28 tests through `tools\run_focused_tests.py`; the ledger generator smoke emitted draft snippets without editing files; closeout JSON smoke passed and produced a non-blocking code-graph metadata-lag summary; Ruff, repository contracts, and `git diff --check` passed. Details are recorded in `TEST-0481` through `TEST-0483`.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for pytest only and no cleanup was required.
- Process delta: slow point: closeout still required manually stitching git status, diff warnings, repository contracts, startup context, code graph interpretation, and ledger rows; repeated work: ledger rows, code graph metadata lag, and CRLF/LF warnings were repeatedly re-explained by hand; reusable automation: `tools\update_execution_ledger.py` now emits reviewable fragments and `tools\closeout_check.py` summarizes closeout state; proposed rule/script change: use these tools for process closeout before manual ledger edits, while keeping human review responsible for claims; apply now: yes.

## PROCESS-20260707 focused pytest runner hardening

- Status: completed as process-only workflow hardening
- Operator: assistant
- Readiness note: startup context at HEAD `af1d5d2` showed a clean workspace, no active task row, current design/code indexes usable, and repeated validation history pointed to process hardening rather than a new product capability slice. This process-only change does not consume a new VASP capability task ID and does not change capability maturity.
- Summary: Added a repository-local focused pytest runner that defaults to the managed B-drive Python, reuses `work\pytest-target` as the local pytest fallback, prepends every package `src` directory to `PYTHONPATH`, prints the exact test plan before execution, supports dry-run inspection, and can install missing pytest into the fallback target when explicitly needed.
- Selected reuse path: reused current repository tooling layout, the managed B-drive Python convention, existing `work\pytest-target` fallback practice, existing package `src` layout, and official pytest/pip documentation for pytest invocation and `pip install --target`; no new dependency, workflow framework, product runtime import, or design document was added.
- Scope boundary: no product behavior, scientific default, public runtime contract, compute authorization, VASP final-input approval, filesystem materialization, run-directory creation, POTCAR rendering, runner dispatch, remote command, scheduler action, artifact/provenance/evidence store write, claim release, capability promotion, file deletion, or cleanup mutation.
- Validation: direct B-drive pytest reproduced `No module named pytest`; fallback RED failed as expected because `tools\run_focused_tests.py` did not exist; focused runner tests then passed with 4 tests; the new runner dry-run printed Python, fallback dependency target, selectors, command, and package source paths; the runner executed its own test file successfully; affected core tooling tests passed with 24 tests; Ruff import/style repair was applied and final Ruff plus repository contracts passed. Details are recorded in `TEST-0478` and `TEST-0479`.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused and no cleanup was required.
- Process delta: slow point: repeated validation was spending time on manual B-drive Python, local pytest target, and package `PYTHONPATH` construction; repeated work: this fallback appeared across multiple VASP/campaign/core closeouts; reusable automation: `tools\run_focused_tests.py` now makes that path a one-command, auditable flow; proposed rule/script change: use the focused runner for narrow local pytest validation before falling back to ad hoc PowerShell path construction; apply now: yes.

## TASK-0090 VASP input materialization authorization preview

- Status: completed after final closeout validation recorded in `TEST-0477`
- Operator: assistant
- Readiness note: startup context at HEAD `7d757b0` selected a mainline VASP capability slice because TASK-0089 exposed materialization blockers, but the next authorization boundary was not yet represented as a VASP-owned machine-readable preview.
- Summary: Added `VaspInputMaterializationAuthorizationPreview` and `preview_vasp_input_materialization_authorization`, exported them from `chem_compute_vasp`, and covered them with RED/GREEN tests proving existing readiness plus core `ComputeAuthorization` produces final-input, POTCAR-policy, and filesystem-authorization gates while keeping `materialization_permitted=false`.
- Selected reuse path: reused current Chem Compute `VaspInputMaterializationReadiness`, `MaterializedInputFile`, `ComputeAuthorization`, `GateResult`, `GateStatus`, `Severity`, no-op runner command-authorization semantics, package export patterns, and adsorption fixture; treated official VASP input/POTCAR docs plus pymatgen/ASE VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `VaspInputMaterializationAuthorizationPreview`; focused input-preview tests passed with 15 tests, VASP package tests passed with 24 tests, affected campaign dry-run/CLI tests passed with 12 tests, touched-file Ruff passed via `uvx --from ruff`, and final closeout commands are recorded in `TEST-0477`.
- Process delta: slow point: VASP final-input-adjacent slices repeatedly need the same no-write/no-POTCAR/no-dispatch assertions; repeated work: constructing fixture preview bundle -> readiness chain in tests; reusable automation: a small test helper could reduce duplication if one more final-input gate repeats the pattern; proposed rule/script change: defer until the repetition crosses another task; apply now: no.

## TASK-0089 VASP input materialization readiness gate

- Status: completed after final closeout validation recorded in `TEST-0475`
- Operator: assistant
- Readiness note: startup context at HEAD `47e0ac7` selected a mainline VASP capability slice because preview bundles were inspectable, but the next final-input materialization blockers were not yet available as a VASP-owned machine-readable gate.
- Summary: Added `VaspInputMaterializationReadiness` and `evaluate_vasp_input_materialization_readiness`, exported them from `chem_compute_vasp`, and covered them with RED/GREEN tests proving an existing no-write `MaterializedInputBundle` preview reports `materialization_permitted=false`, preserves an uncreated workdir, lists final-approval/POTCAR/filesystem-authorization blockers, and rejects write-capable manifests.
- Selected reuse path: reused current Chem Compute `VaspInputPreviewReceipt`, `MaterializedInputFile`, `MaterializedInputBundle`, preview-bundle helper, package export patterns, and adsorption fixture; treated official VASP POTCAR/input-file docs plus pymatgen/ASE VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, and POTCAR rendering for this no-write readiness slice.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `VaspInputMaterializationReadiness`; focused input-preview tests passed with 12 tests, VASP package tests passed with 21 tests, affected campaign dry-run/CLI tests passed with 12 tests, touched-file Ruff passed via `uvx --from ruff`, and final closeout commands are recorded in `TEST-0475`.
- Process delta: slow point: final-input-adjacent work requires very explicit "not materialized" assertions; repeated work: VASP preview slices now repeatedly assert no POTCAR content and no writes; reusable automation: existing fixture tests and fast-start OSS gate are still sufficient; proposed rule/script change: defer until another final-input gate repeats this pattern; apply now: no.

## TASK-0088 Campaign dry-run VASP preview bundle observability

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context at HEAD `6fca130` selected a mainline capability slice because `TASK-0087` supplied a VASP-owned no-write `MaterializedInputBundle` preview helper but campaign dry-run receipts/evidence/CLI payloads still exposed only the upstream `vasp_input_preview` receipt.
- Summary: Added optional `CampaignDryRunReceipt.vasp_input_bundle_preview`, derived it from an existing or readiness-gated `VaspInputPreviewReceipt` through `build_vasp_preview_materialized_input_bundle`, and surfaced a bounded summary in evidence metadata, local evidence package context metadata, and CLI payloads while preserving the runner-owned `input_bundle`.
- Selected reuse path: reused existing campaign dry-run receipt/evidence/local-evidence/CLI serializers, core `MaterializedInputBundle`, VASP preview helper, no-op runner authorization path, and adsorption fixture; treated official VASP input-file docs plus pymatgen/ASE VASP I/O as references/future dependency candidates; rejected new dependencies, final input rendering, POTCAR rendering/selection, filesystem materialization, and runner authorization changes.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, runner authorization widening, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `CampaignDryRunReceipt.vasp_input_bundle_preview` and missing CLI `vasp_input_bundle_preview`; focused tests then passed, affected dry-run/CLI files passed with 12 tests after narrowing local evidence `context_metadata` exposure, campaign package tests passed with 55 tests, VASP package tests passed with 19 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: adding one observability field still touches multiple payload registries because preview/final-input ambiguity is high risk; repeated work: VASP preview slices need explicit assertions that runner input authority is unchanged; reusable automation: existing fast-start OSS gate and narrow pytest selectors were sufficient; proposed rule/script change: defer until another campaign/VASP preview bridge repeats this exact ledger burden; apply now: no.

## TASK-0087 VASP preview receipt to no-write materialized input bundle preview

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context at HEAD `0721a24` selected a mainline VASP capability slice because `capability.vasp.input_preview_compile` had no-write receipt/text previews but no pure bridge back to the core `MaterializedInputBundle` preview contract.
- Summary: Added `build_vasp_preview_materialized_input_bundle`, exported it from `chem_compute_vasp`, and covered it with a RED/GREEN test proving an existing `VaspInputPreviewReceipt` can produce a no-write `MaterializedInputBundle` preview with mirrored INCAR/KPOINTS/POSCAR/POTCAR role manifest, receipt/ResearchDecisionPackage/TaskGraph/authorization command-preview refs, empty artifact refs, and no created preview workdir.
- Selected reuse path: reused current Chem Compute `MaterializedInputBundle`, `MaterializedInputFile`, VASP preview receipt DTOs, package export patterns, and adsorption fixture; treated official VASP input-file docs plus pymatgen/ASE as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, and POTCAR rendering for this fixture-local slice.
- Scope boundary: no real compute, remote command, network call, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `build_vasp_preview_materialized_input_bundle`; focused helper test passed, VASP input-preview tests passed with 10 tests, VASP package tests passed with 19 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: every VASP preview boundary extension still needs careful wording to avoid final-input ambiguity; repeated work: helper slices need the same no-write/no-POTCAR/no-runner assertions; reusable automation: current fast-start OSS gate, focused tests, and repo verifier were sufficient; proposed rule/script change: defer until a second preview-bundle bridge repeats this exact pattern; apply now: no.

## TASK-0086 VASP input text compile preview

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context at HEAD `6a649b3` selected a mainline VASP capability slice because `capability.vasp.input_preview_compile` still exposed only file-role metadata, leaving the current ResearchDecisionPackage -> TaskGraph -> VASP preview path without inspectable input text.
- Summary: Added `VaspInputTextPreview`, exported it from `chem_compute_vasp`, and extended `compile_vasp_input_preview` so receipts include deterministic no-write INCAR/KPOINTS/POSCAR text previews plus a POTCAR `selection_required` blocker with no rendered POTCAR content.
- Selected reuse path: reused current Chem Compute Pydantic DTO, `MaterializedInputFile`, task-family decision, and adsorption fixture patterns; treated official VASP input-file docs plus pymatgen/ASE as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, and POTCAR rendering for this fixture-local slice.
- Scope boundary: no real compute, remote command, network call, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `compiled_input_previews`; focused input-preview tests passed with 9 tests, VASP package tests passed with 18 tests, affected campaign dry-run/CLI/bridge tests passed with 23 tests, campaign package tests passed with 55 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: a narrow VASP DTO field still requires several ledgers to prevent preview/final-input ambiguity; repeated work: VASP preview slices need explicit POTCAR non-rendering assertions; reusable automation: existing repo verifier and fast-start OSS gate are sufficient for now; proposed rule/script change: defer until another VASP preview text/rendering slice repeats this pattern; apply now: no.

## TASK-0079 VASP input preview compile receipt

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context selected a mainline VASP capability slice because `TASK-0078` supplied the missing fixture-level task-family intake decision and the next shortest ResearchDecisionPackage -> TaskGraph -> VASP path gap was a package-owned input preview receipt.
- Summary: Added `chem_compute_vasp.input_compile` with `VaspInputPreviewRequest`, `VaspInputPreviewReceipt`, and `compile_vasp_input_preview`, exported the new API from `chem_compute_vasp`, and added an adsorption fixture plus RED/GREEN tests for planned INCAR/KPOINTS/POSCAR/POTCAR role previews, required ResearchDecisionPackage/TaskGraph/method/modeling/parameter/authorization refs, rejected remote execution, and forbidden-output boundaries.
- Selected reuse path: reused current Chem Compute Pydantic/package-export patterns, `MaterializedInputFile`, and `VaspTaskFamilyDecision`; treated official VASP input-file docs plus pymatgen/ASE/custodian as references/future dependency candidates; used the legacy pymatgen input-set bridge only as behavior-boundary reference; rejected new dependencies, legacy bridge imports, final VASP input rendering, and filesystem writes for this preview-only slice.
- Scope boundary: no real compute, remote command, network call, filesystem input write, run-directory creation, INCAR/KPOINTS/POSCAR/POTCAR text rendering, POTCAR selection, TaskGraph creation, runner dispatch, remote submit receipt, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: focused input-preview tests passed with 8 tests, VASP package tests passed with 17 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: preview-only VASP work needs duplicated boundary wording across DTO validators, tests, OSS/legacy ledgers, capability/component/interface/risk rows, and the design implementation queue; repeated work: the fast-start OSS gate catches missing ledger rows only after a task ID is visible; reusable automation: current fast-start and repo-contract checks were sufficient; proposed rule/script change: no new script until another VASP preview/rendering slice repeats the same multi-ledger synchronization burden; apply now: no.

## TASK-0078 VASP task family intake decision slice

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context initially pointed toward `capability.vasp.input_preview_compile`, but the VASP-002 slice and prompt required the missing upstream `capability.vasp.task_family_intake`; this task implemented that upstream decision slice first.
- Summary: Added `chem_compute_vasp.task_families` with `VaspTaskFamilyIntakeRequest`, `VaspTaskFamilyDecision`, `VaspTaskFamily`, `classify_vasp_task_family`, and boundary exceptions, plus a minimal adsorption fixture and RED/GREEN tests for supported, ambiguous, invalid enum, and empty-goal paths.
- Selected reuse path: reused current Chem Compute Pydantic/DTO/package-export patterns and existing VASP dry-run package boundaries; treated official VASP input-file pages and `pymatgen`/ASE/custodian/atomate2 as references/future candidates; rejected new dependencies and legacy template/runtime coupling for this pure intake classifier.
- Scope boundary: no VASP input compile, no POSCAR/INCAR/KPOINTS/POTCAR rendering, no POTCAR selection, no filesystem input write, no TaskGraph creation, no runner dispatch, no remote submit, no persistent store write, no claim release, no scientific conclusion, and no capability promotion.
- Validation: focused task-family tests passed with 4 tests, VASP package tests passed with 9 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, and `git diff --check` exited zero with CRLF/LF normalization warnings only; final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: VASP slice IDs in the queue can point downstream while their prompts reveal upstream gates; repeated work: VASP task selection must read both slice card and prompt before coding; reusable automation: existing fast-start OSS gate caught the missing ledger entry; proposed rule/script change: no new script until another slice-prompt dependency mismatch repeats; apply now: no.

## TASK-0051 VASP dry-run input renderer file manifest fixture

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed for a no-real-compute renderer slice because `TASK-0076` supplied a fixture-local ResearchDecisionPackage-gated readiness path and the work reused existing `MaterializedInputBundle`/`VaspEngine.render_inputs`; closure remains dry-run/fixture only with no final input approval or promotion.
- Summary: Added a core `MaterializedInputFile` contract and populated VASP dry-run bundles with a no-write manifest for `POSCAR`, `INCAR`, `KPOINTS`, and `POTCAR`; campaign CLI dry-run payloads now serialize the manifest for inspection.
- Selected reuse path: reused current Chem Compute core bundle and VASP renderer skeleton; treated official VASP input-file pages and `pymatgen`/ASE/atomate2/custodian/jobflow as references/future candidates; rejected legacy manifest/state-store architecture and new dependencies for this fixture-only manifest.
- Scope boundary: no real compute, no filesystem input writes, no POTCAR selection, no runner dispatch, no artifact/provenance store write, no evidence-ledger write, no final input approval, no claim release, and no capability promotion.
- Validation recorded so far: RED/GREEN VASP renderer test, RED/GREEN CLI payload test, VASP package tests, campaign orchestration test, and core contract/no-op runner tests passed; final closeout commands are recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: legacy manifest discovery can wander into old generated folders; repeated work: legacy comparisons need bounded path lists; reusable automation: a legacy search helper that excludes caches/out/node_modules would help; proposed rule/script change: defer until this repeats in another legacy-inspection task; apply now: no.

## TASK-0070 MLIP MCP runtime wrapper and public-weight routing

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing project MCP dispatcher/router, SSH profile, and explicit compute authorization for writes only under `/home/gengzi/yzw/mlip_runtime`; closure gate is developer-tool integration with authorized CPU smoke only; mock/dry-run debt remains because MLIP prescreen predictions are not product runner/artifact/evidence promotion and cannot replace ResearchDecisionPackage, DFT, or scientific acceptance; allowed action mode was integration_allowed for MCP plus authorized runtime script repair.
- Summary: Added `chem-mlip` MCP with CHGNet/SevenNet/MatterSim model-weight registry, explicit and automatic selection, remote score/short-relax, batch manifest/run/status/collect, and agreement comparison tools. Installed all 9 SevenNet public registry checkpoints under the yzw MLIP runtime, and updated runtime scripts so CHGNet `0.2.0`/`0.3.0`/`r2scan`, SevenNet public refs, and MatterSim `1M`/`5M` route to the correct CPU environments/checkpoints.
- Scope boundary: MCP tools execute bounded CPU MLIP prescreen work only; they do not submit Slurm jobs, train models, write outside `/home/gengzi/yzw/mlip_runtime`, create final engine inputs, promote artifacts, certify scientific success, or release claims.
- Validation: focused MLIP/router MCP tests passed; Ruff passed for touched MCP files; compileall passed for `tools/mcp`; repo contracts passed; authorized remote CHGNet r2scan and SevenNet `7net-0` H2 single-point smokes returned `yzw_mlip_score.v2`.
- Process delta: slow point: remote script overwrite verification was easy to miss when stdout showed a valid old schema; repeated work: every runtime script upload needs a post-copy grep/hash plus one behavior smoke; reusable automation: consider a small runtime sync verifier if MLIP remote scripts change again; proposed rule/script change: defer until a second runtime upload task repeats this; apply now: no.

## TASK-0000 Initialize Codex workspace skeleton

- Status: completed
- Operator: assistant
- Summary: Created greenfield monorepo architecture, Codex rules, ADRs, execution ledgers, schemas, minimal contracts, and validation tooling.
- Real compute: no
- Validation: `python tools/verify_repo_contracts.py`; `python -m compileall packages tools conftest.py`; `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q`
- Follow-up: Codex may begin implementation by reading `prompts/CODEX_START_HERE.md`.

## TASK-0002 Add search-first open-source reuse governance

- Status: completed
- Operator: assistant
- Summary: Added mandatory open-source reuse policy, OSS reuse ledger, reuse record template, ADR-0010, and Codex prompt. Updated AGENTS.md and execution protocol so Codex must search existing OSS implementations and check licenses before implementing non-trivial features.
- Real compute: no
- Validation: `python tools/verify_repo_contracts.py`; `python -m compileall packages tools conftest.py`; `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q`
- Follow-up: Future implementation tasks must update `docs/execution/OSS_REUSE_LEDGER.md` and dependency registry when applicable.

## TASK-0003 Bootstrap GitHub repository and development tooling

- Status: completed
- Operator: assistant
- Summary: Initialized Git, created the private GitHub remote, committed the initial skeleton as `INIT-0000`, generated `uv.lock`, synced the workspace, added local quality gates, security/contribution docs, GitHub dependency/security workflows, Serena project memories, code-review-graph indexing, and development bootstrap documentation.
- Real compute: no
- Validation: `uv lock --check`; `uv run pre-commit run --all-files`; `uv run python tools/verify_repo_contracts.py`; `uv run python -m compileall packages tools conftest.py`; `uv run pytest`; `uv run ruff check .`; `uv run mypy`; `docker compose config --quiet`
- Follow-up: Keep `uv.lock` current for dependency changes and use `uv run pre-commit run --all-files` before substantial PRs.

## TASK-0004 Register local legacy tool reference source

- Status: completed
- Operator: assistant
- Summary: Added the user-owned local legacy source `D:\SYSTEM\Desktop\codex-main\chemistry_programs` to the existing legacy reuse policy and ledger as a read-only reference source for future inventory and behavior extraction.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Future tasks that inspect this source must classify inspected assets and update `LEGACY_REUSE_LEDGER.md`.

## TASK-0005 Add architecture foundation contracts and guardrails

- Status: completed
- Operator: assistant
- Summary: Added minimal core foundation contracts for method profiles, scientific systems, quantities, workflow graphs, provenance events, artifact roles, and run statuses. Strengthened repository verification so production imports, package dependencies, legacy/non-production imports, and public CLI scripts must follow the target architecture.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_foundation_models.py -q`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy`; `uv lock --check`; `uv run pre-commit run --all-files`; `uv run python -m compileall packages tools conftest.py`
- Follow-up: The first production vertical slice should use these contracts directly instead of adding engine-local task, method, workflow, artifact, or provenance models.

## TASK-0006 Add scientific evidence and repair governance contracts

- Status: completed
- Operator: assistant
- Summary: Added first-class core contracts, schemas, ADR, registries, and verifier checks for evidence levels, evidence ledgers, claim eligibility, claim release policy/decisions, scientific rule kernels, reference states, repair attempts, rollback plans, validation levels, and capability promotion.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_scientific_governance_models.py -q`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy`; `uv lock --check`; `uv run python -m compileall packages tools conftest.py`; `uv run pre-commit run --all-files`
- Follow-up: Future engine/literature/model implementations must classify evidence level and claim eligibility before any claim release or capability promotion.

## TASK-0007 Clarify best-option reuse policy for legacy and external sources

- Status: completed
- Operator: assistant
- Summary: Updated legacy reuse, open-source reuse, Codex execution, AGENTS, prompts, and legacy reuse templates so old project tools/configurations are compared as candidate sources rather than automatically preferred. Future tasks must choose the best production implementation path among current Chem Compute abstractions, official APIs/SDKs, maintained open-source projects, legacy code, and narrow new implementation.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Future legacy inventory should record alternatives compared, selected option, and rejected alternatives before migration.

## TASK-0008 Add provider, secret, and source registry foundation

- Status: completed
- Operator: assistant
- Summary: Added core `SecretRef`, `ProviderCapability`, `SourceProvider`, and `SourceRegistry` contracts, schemas, source registry, provider env-var placeholders, ADR-0013, security/knowledge/source documentation, external dependency candidates, and verifier checks for provider registry registration.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_provider_registry_models.py -q`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py::test_provider_contract_registration_is_verified -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy`; `uv lock --check`; `uv run python -m compileall packages tools conftest.py`; `uv run pre-commit run --all-files`
- Follow-up: Inventory old project literature/structure/API provider configurations into `SOURCE_REGISTRY.md` as redacted candidates, then compare each against official APIs/SDKs and maintained OSS before adapter implementation.

## TASK-0009 Add execution routing and implementation task registry model

- Status: completed
- Operator: assistant
- Summary: Reworked documentation governance into a route-based execution system. `ARCHITECTURE_MAP.md` now acts as the navigation entry point, `TASK_REGISTRY.md` now owns phases, task status, required reading packs, acceptance criteria, verification, and risk gates, and the execution protocol, prompts, templates, README, ADR, decision log, risk register, and verifier enforce the model.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`
- Follow-up: Start TASK-0010 to inventory legacy provider/source configuration as redacted candidates before implementing provider adapters.

## TASK-0010 Inventory old project provider/source configuration as redacted candidates

- Status: completed
- Operator: assistant
- Summary: Inspected tracked legacy provider/source code and docs from `D:\SYSTEM\Desktop\codex-main\chemistry_programs` without copying secret values. Registered redacted candidates for literature metadata, OA metadata, structure databases, molecule databases, and identifier resolvers; rejected legacy workflow/infrastructure, browser/fulltext, runner, and LLM provider patterns for production reuse.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0011 by implementing one dry-run source provider adapter against current Chem Compute source/secret contracts, with a per-provider API/terms check before any live network path.

## TASK-0011 Implement first source provider dry-run adapter

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_lit.CrossrefDryRunAdapter`, a dry-run-only Crossref works request preview that emits `SourceProvider` metadata, redacted request params, and `EvidenceRecord` dry-run evidence capped at engineering validation. No network calls or secret values are used.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_lit -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0012 to connect dry-run artifacts, receipts, provenance events, and evidence records end to end.

## TASK-0012 Add artifact and provenance dry-run vertical slice

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.artifact_provenance.DryRunEvidencePacket` and `build_dry_run_evidence_packet`, a pure dry-run composition API that links existing `ArtifactReceipt`, `ArtifactBundle`, `ProvenanceEvent`, and `EvidenceRecord` contracts. The builder enforces provenance links for every receipt and emits dry-run evidence capped at engineering validation.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_dry_run.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0013 to add the first parser fixture replay contract, keeping fixture evidence below accepted scientific claim eligibility.

## TASK-0013 Add first parser fixture replay contract

- Status: completed
- Operator: assistant
- Summary: Added a fixture-only VASP OSZICAR replay parser in `chem_compute_vasp` that emits parsed result, parser-quality gate, provenance event, and parser-replay evidence from a small synthetic fixture. Reused core artifact, parsed result, gate, provenance, and evidence contracts; no real compute or parser infrastructure was added.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q`; `uv run pytest packages/chem_compute_vasp -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0014 to turn the VASP stub into the first engine plugin skeleton without real compute.

## TASK-0014 Add first engine plugin skeleton without real compute

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_vasp.VaspEngine`, `create_vasp_engine`, and `VASP_DRY_RUN_METHOD_PROFILE` as the first no-real-compute engine plugin skeleton. The plugin registers through core `PluginRegistry`, advertises dry-run capabilities, validates VASP method profile compatibility through `GateResult`, renders a no-write `MaterializedInputBundle`, and delegates submission only through the core `Runner` port.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_vasp/tests/test_plugin_skeleton.py -q`; `uv run pytest packages/chem_compute_vasp -q`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0015 to add an authorized no-op runner and compute ledger flow without external infrastructure.

## TASK-0015 Add authorized no-op runner and compute ledger flow

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.noop_runner.NoOpRunner`, `execute_authorized_no_op_run`, `NoOpRunReceipt`, and `ComputeRunRegistryEntry`. The flow validates `ComputeAuthorization`, plugin ID, runner profile, command preview, and resource budget through `GateResult`, emits a no-op run handle, observations, log artifact receipt metadata, provenance events, and a compute-run registry row without external execution.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_core/tests/test_noop_runner.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run mypy`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Start the next P7 candidate by choosing a narrow real provider, engine, or campaign expansion task and adding its required reading pack before implementation.

## TASK-0016 Add campaign dry-run orchestration and draft claim evidence binding

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_campaign.CampaignDryRunSpec`, `CampaignDryRunReceipt`, and `orchestrate_campaign_dry_run`. The API builds an inspectable `WorkflowGraph`, resolves the engine through `PluginRegistry`, validates and renders through the engine contract, submits only through the core local no-op runner flow, and binds the resulting dry-run evidence to a draft `Claim`.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_campaign/tests/test_dry_run_orchestration.py -q`; `uv run pytest packages/chem_compute_campaign -q`; `uv run mypy`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Continue P7 with the next narrow provider, engine, or campaign expansion task; production campaign persistence, active learning, or real compute must be registered separately with reuse review and risk gates.

## TASK-0017 Add knowledge dry-run claim evidence projection

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_knowledge.KnowledgeProjectionNode`, `KnowledgeProjectionEdge`, `DryRunClaimEvidenceProjection`, and `build_dry_run_claim_evidence_projection`. The API projects a hypothesis, dry-run evidence record, draft claim, claim release policy, and claim-support gate into an inspectable in-memory graph without persistent knowledge storage or claim promotion.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_knowledge/tests/test_claim_evidence_projection.py -q`; `uv run pytest packages/chem_compute_knowledge -q`; `uv run mypy`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Continue P7 with a narrow runnable vertical slice such as CLI orchestration or a second provider/engine expansion; persistent knowledge stores, retrieval, graph DB adapters, and accepted claim release remain separate gated tasks.

## TASK-0018 Add CLI campaign dry-run vertical slice

- Status: completed
- Operator: assistant
- Summary: Added a user-runnable `chem-compute campaign dry-run` command and a campaign-owned payload builder. The slice composes the Crossref dry-run request preview, VASP dry-run plugin registration, core local no-op runner, campaign workflow/evidence/draft claim receipt, and knowledge in-memory claim projection into machine-readable JSON without CLI-owned scientific logic.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run python tools\verify_repo_contracts.py`; `uv run mypy`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Add the next P7 runnable slice by extending `chem-compute campaign plan` toward configurable specs or by adding a second provider/engine dry-run path, keeping live provider calls and real compute separately authorized.

## TASK-0019 Add CLI campaign plan JSON-spec dry-run

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_campaign.build_campaign_plan_cli_payload` and `chem-compute campaign plan --spec`, a plan-only JSON-spec surface that validates campaign ID, hypothesis, literature query metadata, engine ID/family/method profile, and task ID in the campaign package, then emits an inspectable core `WorkflowGraph` summary with explicit dry-run evidence and safety ceilings.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run mypy`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files` failed then fixed by Ruff hooks; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_campaign\tests\test_cli_campaign_plan.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Add a separate registered task before accepting file-based campaign specs, live provider planning, plugin capability probing, runner submission, persistent campaign state, or claim-review workflows.

## TASK-0020 Add CLI campaign plan spec-file dry-run

- Status: completed
- Operator: assistant
- Summary: Added `chem-compute campaign plan --spec-file` as a file-backed variant of the campaign plan dry-run command and added `examples/campaign_specs/dry_run_plan_alpha.json` as a repeatable, checked-in example spec. The CLI reads a local JSON object, delegates to `chem_compute_campaign.build_campaign_plan_cli_payload`, and emits the same machine-readable plan schema as `--spec`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run mypy`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Add a separate registered task before adding JSON schema files, YAML support, persistent campaign state, plugin capability probing, live provider planning, runner submission, or real compute.

## TASK-0021 Add CLI campaign dry-run spec-file receipt

- Status: completed
- Operator: assistant
- Summary: Added a campaign-owned `build_campaign_dry_run_cli_payload_from_spec` helper and `chem-compute campaign dry-run --spec-file` path so the checked-in campaign spec can produce the existing end-to-end dry-run receipt. The CLI reads a local JSON object and delegates receipt construction to campaign; the receipt remains dry-run engineering evidence with local no-op runner output, draft claim, and in-memory knowledge projection only.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED for missing `build_campaign_dry_run_cli_payload_from_spec`, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run mypy`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files` failed once due to Ruff format, then passed after formatting.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, live provider planning, plugin capability probing, persistent campaign state, durable workflow orchestration, runner submission, real compute, or claim-review workflows.

## TASK-0022 Add CLI campaign spec validation dry-run

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_campaign.build_campaign_spec_validation_cli_payload` and `chem-compute validate campaign-spec --spec-file`, a validation-only JSON surface for local campaign specs. The CLI reads a JSON object file and delegates to campaign-owned spec parsing; the payload reports validation status, campaign/hypothesis/provider/engine/task identifiers, dry-run evidence ceiling, and safety flags without provider calls, plugin renderers, runners, stores, or claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q` failed during RED for missing `build_campaign_spec_validation_cli_payload`, then passed after implementation; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before introducing JSON Schema files, YAML support, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, or claim-review workflows.

## TASK-0023 Add CLI campaign spec inline validation dry-run

- Status: completed
- Operator: assistant
- Summary: Added `--spec <json>` support to `chem-compute validate campaign-spec`, matching the existing inline/file spec pattern used by campaign planning. The CLI accepts exactly one of `--spec` or `--spec-file`, parses inline JSON objects as CLI parameter input, and delegates validation to `chem_compute_campaign.build_campaign_spec_validation_cli_payload`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q` failed during RED because `--spec` was not recognized, then passed after implementation; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0024 Add CLI campaign dry-run inline spec receipt

- Status: completed
- Operator: assistant
- Summary: Added `--spec <json>` support to `chem-compute campaign dry-run`, matching the existing file-backed dry-run receipt path. The CLI accepts exactly one of `--spec` or `--spec-file` when a spec source is supplied, parses inline JSON objects with the shared helper, and delegates receipt construction to `chem_compute_campaign.build_campaign_dry_run_cli_payload_from_spec` while preserving the existing argument-mode command path.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `--spec` was not recognized, then passed after implementation; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0025 Align campaign spec engine ID with VASP plugin registration

- Status: completed
- Operator: assistant
- Summary: Aligned campaign plan and validation specs with the registered VASP dry-run plugin ID `vasp.default`. Campaign-owned spec parsing now rejects non-canonical VASP engine IDs, and campaign/CLI tests use the same engine ID accepted by dry-run receipt construction.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `chem_compute_vasp.dry_run` was still accepted, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, engine alias migration bridges, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0026 Align campaign spec method profile with VASP dry-run profile

- Status: completed
- Operator: assistant
- Summary: Aligned campaign plan and validation specs with the canonical VASP dry-run method profile ID `vasp.dry_run.skeleton.v1`. Campaign-owned spec parsing now rejects unsupported VASP method profile IDs, keeping plan, validation, and dry-run receipt paths on the same method-profile contract.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `vasp.relax.legacy.v1` was still accepted, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before generalized plugin/method-profile discovery validation, JSON Schema/YAML support, migration aliases, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0027 Align campaign spec literature provider with Crossref dry-run provider

- Status: completed
- Operator: assistant
- Summary: Aligned campaign plan and validation specs with the current Crossref dry-run provider ID `provider.crossref`. Campaign-owned spec parsing now rejects unsupported literature provider IDs, keeping plan, validation, and dry-run receipt paths on the same provider contract.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `provider.openalex` was still accepted, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before generalized provider discovery validation, JSON Schema/YAML support, provider aliases, richer source quality gates, persistent campaign state, live provider calls, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0028 Propagate campaign spec literature rows into dry-run receipt

- Status: completed
- Operator: assistant
- Summary: Dry-run receipt construction from campaign specs now forwards the validated `literature_query.rows` value into the Crossref request preview, while argument-mode `campaign dry-run` keeps the existing default row count of `5`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt preview still emitted `rows=5`, then passed after implementation; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before generalized schema validation, provider discovery, live provider calls, richer source quality gates, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0029 Require positive literature rows in campaign specs

- Status: completed
- Operator: assistant
- Summary: Tightened campaign-owned spec validation so `literature_query.rows` must be a positive integer before campaign plan, validation, or dry-run receipt construction. Valid positive rows still flow through the existing plan/validation/receipt paths, and argument-mode `campaign dry-run` keeps the existing default row count of `5`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `rows=0` did not raise `ValueError`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, provider discovery, live provider calls, pagination/cursor semantics, richer source quality gates, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0030 Propagate campaign spec requested properties into dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Spec-derived campaign dry-run receipts now build the underlying `CalculationTask` with the validated `task.requested_properties` list and expose that same list in the receipt `task` payload. Argument-mode `campaign dry-run` keeps the explicit default requested property of `dry_run_input_wiring`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because an explicit empty requested-property list was replaced by the argument-mode default, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, richer requested-property semantics, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0031 Expose engine metadata in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include an `engine` payload with the registered VASP dry-run engine ID, engine family, and method profile ID used to construct the dry-run `CalculationTask`. This keeps plan, validation, and receipt payloads aligned on inspectable engine metadata.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt lacked an `engine` payload, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, plugin discovery validation, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0032 Expose method profile in campaign dry-run task payloads

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `task.method_profile_id` from the underlying dry-run `CalculationTask`. Argument-mode, inline-spec, and spec-file receipts expose the canonical VASP dry-run method profile in the task payload without adding schema engines, method-profile aliases, live provider calls, runner submission, persistent state, or claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt task payload lacked `method_profile_id`, then passed after implementation; CLI dry-run tests passed with public-command assertions; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, plugin/method-profile discovery validation, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0033 Expose workflow node details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `workflow.nodes` entries with each node ID, core task reference ID/type, and dependency list from the existing `WorkflowGraph`. Argument-mode, inline-spec, and spec-file receipts preserve existing `workflow.node_ids` and `workflow.edges`, and the CLI remains a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt workflow payload lacked `nodes`, then passed after implementation; CLI dry-run tests passed with public-command assertions; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized workflow/schema serialization, plugin discovery validation, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0034 Expose evidence traceability refs in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include evidence traceability fields from the existing `EvidenceRecord`: artifact refs, artifact roles, gate refs, gate statuses, and provenance event refs. Argument-mode, inline-spec, and spec-file receipts preserve the existing evidence ID, level, claim eligibility, and limitations.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt evidence payload lacked `artifact_refs`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized evidence packet schemas, RO-Crate/PROV export, artifact/provenance stores, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0035 Expose input bundle preview in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include an `input_bundle` payload from the existing `MaterializedInputBundle`: task ID, workdir string, command preview list, and artifact ref count. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, and evidence payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `input_bundle`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized input-bundle schemas, artifact manifest export, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0036 Expose validation gate details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a `validation_gate` payload from the existing `GateResult`: gate ID, status, severity, message, evidence refs, blockers, and recommendations. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, evidence, and input bundle payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `validation_gate`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized validation-gate schemas, validator registries, richer gate metrics serialization, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0037 Expose runner gate details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a `runner_gates` payload from the existing no-op runner receipt: authorization gate and resource-budget gate details with gate ID, status, severity, message, evidence refs, blockers, and recommendations. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, evidence, input bundle, and validation gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `runner_gates`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized runner-gate schemas, authorization registries, runner profile administration, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0038 Expose run observation details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `run.observations.submitted` and `run.observations.completed` payloads from the existing no-op runner `RunObservation` values: run ID, status, observed-at timestamp, and message. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `run.observations`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized run-observation schemas, observability backends, runner profile administration, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0039 Expose run artifact receipt details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `run.artifact_receipts` payloads from existing no-op runner `ArtifactReceipt` values: artifact ID, URI, SHA-256, byte size, media type, role, and producing run ID. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, run observations, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `run.artifact_receipts`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized artifact receipt schemas, artifact/provenance stores, runner profile administration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0040 Expose run provenance event details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `run.provenance_events` payloads from existing no-op runner `ProvenanceEvent` values: event ID, kind, occurred-at timestamp, task ref, run ref, authorization ref, artifact refs, gate refs, parent event refs, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, run observations, run artifact receipts, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `run.provenance_events`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized provenance event schemas, PROV/RO-Crate exporters, provenance stores, event buses, artifact stores, runner profile administration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0041 Expose compute run registry entry details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a structured `run.registry_entry` payload from the existing no-op runner `ComputeRunRegistryEntry`: run ID, authorization ID, task ID, operator, runner profile, command job, started/finished timestamps, status, artifact IDs, notes, and the preserved markdown row. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, run observations, run artifact receipts, run provenance events, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `run.registry_entry` was still a string, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized compute-run registry schemas, persistent compute-run registry stores, durable receipt exporters, runner profile administration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0042 Expose claim release policy details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a structured `claim.release_policy` payload from the existing core `ClaimReleasePolicy`: policy ID, version, minimum eligibility by claim state, background-only evidence levels, and engineering-only evidence levels. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, evidence, input bundle, validation gate, runner gate, and draft claim payloads while keeping `safety.claim_release` at `draft_only`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the claim payload still exposed only `release_policy_id`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized policy schemas, policy engines, claim-review workflows, durable evidence packets, accepted/external claim release, knowledge-store integration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0043 Expose draft claim evidence binding details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include existing `draft_claim` binding details in the `claim` payload: claim version, evidence refs, release policy ref, and limitations, while preserving claim ID, state, text, and the structured release policy details. Argument-mode, inline-spec, and spec-file receipts keep `safety.claim_release` at `draft_only` and keep evidence capped at engineering validation.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the claim payload lacked `version`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized claim schemas, claim stores, claim-review workflows, policy engines, durable evidence packets, accepted/external claim release, knowledge-store integration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0044 Expose knowledge projection graph details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include existing in-memory knowledge projection graph details under `knowledge_projection`: nodes with node ID, type, ref, and metadata, plus edges with source node ID, target node ID, type, optional evidence ref, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve projection counts, claim-support gate details, limitations, draft-only claim release, and engineering-validation evidence ceilings.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the knowledge projection payload lacked `nodes`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized knowledge graph schemas, graph databases, vector stores, knowledge stores, claim stores, claim-review workflows, durable evidence packets, accepted/external claim release, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0045 Expose evidence descriptive metadata in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include existing `EvidenceRecord` descriptive fields in the `evidence` payload: summary, extraction method, confidence, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve evidence refs, limitations, dry-run evidence ceilings, draft-only claim release, and the existing campaign-owned receipt construction boundary.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the evidence payload lacked `summary`, then passed after implementation; final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized evidence schemas, PROV/RO-Crate export, evidence ledger stores, provenance stores, durable evidence packets, accepted/external claim release, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0046 Expose gate metric details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include explicit `metrics` maps on the top-level `validation_gate` and each `runner_gates` payload, serializing existing core `Quantity` fields as kind, value, unit, and uncertainty. Current VASP/no-op dry-run gates emit empty maps, and the serializer preserves non-empty metric quantities without changing gate status, evidence ceilings, runner behavior, or claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because gate payloads lacked `metrics`, then passed after implementation; final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized gate metric schemas, validator registries, validation engines, evidence ledger stores, provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or accepted/external claim release.

## TASK-0047 Expose knowledge claim-support gate details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now expose `knowledge_projection.claim_support_gate` through the shared `GateResult` serializer: gate ID, status, severity, message, evidence refs, blockers, recommendations, and metrics. Argument-mode, inline-spec, and spec-file receipts preserve projection IDs, counts, nodes, edges, limitations, dry-run evidence ceilings, and draft-only claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `claim_support_gate` exposed only gate ID, status, and blockers, then passed after implementation; final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized gate schemas, validator registries, validation engines, knowledge stores, graph databases, vector stores, claim stores, claim-review workflows, accepted/external claim release, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0048 Expose literature provider metadata in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now expose the existing Crossref dry-run `SourceProvider` under `literature.provider`: provider ID, name, kind, base URL, capabilities, auth scheme, redacted secret refs, license/rate notes, terms/docs URLs, selected option, selection reason, legacy/OSS refs, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve `literature.provider_id`, request preview, evidence ID, record count, safety flags, dry-run evidence ceilings, and draft-only claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `literature.provider` was missing, then passed after implementation; the Crossref adapter test also passed. Final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before live provider calls, source registry implementation, source stores, generalized provider JSON schemas, secret-manager adapters, knowledge-store ingestion, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, accepted/external claim release, or claim-review workflows.

## TASK-0049 Shift task selection to capability-slice workflow

- Status: completed
- Operator: assistant
- Summary: Existing execution instructions now prioritize real capability slices over standalone receipt-field, metadata-only, ledger-only, rename-only, or process-doc tasks. The active queue now seeds parser, renderer, provider-normalization, and campaign-evidence capability candidates.
- Real compute: no external compute
- Validation: repository verifier and pre-commit are recorded in TEST_EVIDENCE.
- Follow-up: Next implementation round should choose `TASK-0050` or another capability candidate, not a standalone receipt-field task.

## TASK-0050 Extend VASP OSZICAR fixture replay with convergence summary

- Status: completed
- Operator: assistant
- Summary: The existing VASP fixture replay parser now captures completed ionic-step SCF iteration counts, latest solver metadata, and a fixture-only convergence summary under `parsed_result.data["convergence_summary"]`. The parser-quality gate now reports convergence-summary metrics, and parser-replay evidence metadata preserves the summary while keeping engineering-validation-only ceilings and explicitly non-converged ionic status for fixture replay.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q` failed during RED because the replay payload lacked SCF iteration history and convergence summary fields, then passed after implementation. `uv run pytest packages/chem_compute_vasp -q` and `uv run python tools/verify_repo_contracts.py` passed; final full pytest and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Next dependent slice should either bind parser replay evidence into campaign dry-run receipts (`TASK-0053`) or extend VASP dry-run rendering fixtures (`TASK-0051`) before attempting broader production-grade VASP parsing.

## TASK-0057 Adopt production-first execution defaults

- Status: completed
- Operator: assistant
- Summary: `AGENTS.md` now makes production libraries, official tools, current Chem Compute abstractions, official/OSS/primary-source research, and authorized real validation the default path instead of hand-written substitutes. The rule explicitly prevents dependency size, install work, API churn, or cluster validation needs from being used as excuses to stay on narrow fixtures when real behavior is needed; those concerns must be handled with version registration and contract tests.
- Real compute: no compute run in this process-only task; future isolated validation on authorized idle resources is allowed by default when commands, job IDs, artifacts, and outcomes are logged.
- Validation: repository contract verification and pre-commit are recorded in TEST_EVIDENCE.
- Research basis: VASP Wiki OSZICAR/output pages, pymatgen VASP I/O documentation, and ASE VASP calculator documentation confirm that scientific/program semantics should be grounded in official or maintained sources rather than guessed parser behavior.
- Follow-up: Apply this rule on the next real capability task by choosing a production library or official tool path first, then wrapping it in a package-owned Chem Compute adapter with contract tests and evidence logging.
- Process delta: slow point: conservative fixture-first reasoning delayed real capability work; repeated work: re-arguing dependency/cluster/API concerns instead of registering and testing them; reusable automation: future helper could check stale `in_progress` rows after completed PR ledgers; proposed rule/script change: production-first AGENTS rule added; apply now: yes.

## TASK-0052 Add fixture-backed Crossref record normalization summary

- Status: completed
- Operator: assistant
- Summary: The existing `chem_compute_lit.CrossrefDryRunAdapter` now emits fixture-backed normalized Crossref record summaries, record-count metadata, and quality notes while preserving the same request preview, provider metadata, `EvidenceLevel.DRY_RUN`, and `ClaimEligibility.ENGINEERING_VALIDATION`. Campaign dry-run payloads and the public CLI now expose these normalized records under `literature.records` plus `record_summary` and `quality_notes`, without adding live network calls, source-store writes, or claim-release changes.
- Real compute: no external compute
- Validation: `uv run pytest packages\\chem_compute_lit\\tests\\test_crossref_dry_run_adapter.py -q`, `uv run pytest packages\\chem_compute_campaign\\tests\\test_cli_dry_run_vertical_slice.py -q`, and `uv run pytest packages\\chem_compute_cli\\tests\\test_campaign_dry_run_cli.py -q` failed during RED because the dry-run adapter returned empty records and receipt payloads lacked normalized literature fields, then passed after implementation. Final verifier, full pytest, and pre-commit results are recorded in TEST_EVIDENCE.
- Follow-up: The next adjacent literature slice can either replace the built-in fixture with checked-in fixture files or add source-quality-gate previews for the normalized records, but live retrieval and persistence should stay separate.

## TASK-0053 Bind VASP parser replay evidence into campaign dry-run

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run orchestration now consumes the existing VASP OSZICAR fixture replay path for the VASP dry-run skeleton and binds parser replay metadata, parser-quality gate refs/statuses, and parser provenance refs into the main dry-run evidence payload. The public campaign/CLI receipts expose this under `evidence.metadata.parser_replay` while preserving `EvidenceLevel.DRY_RUN`, `ClaimEligibility.ENGINEERING_VALIDATION`, draft-only claim release, and no-real-compute/no-network safety semantics.
- Real compute: no external compute
- Validation: `uv run pytest packages\\chem_compute_campaign\\tests\\test_dry_run_orchestration.py -q`, `uv run pytest packages\\chem_compute_campaign\\tests\\test_cli_dry_run_vertical_slice.py -q`, and `uv run pytest packages\\chem_compute_cli\\tests\\test_campaign_dry_run_cli.py -q` failed during RED because campaign dry-run receipts lacked parser replay metadata, parser-quality gate refs, and parser provenance refs; `uv run pytest packages\\chem_compute_vasp\\tests\\test_fixture_replay.py -q` stayed green. Final verifier, full pytest, and pre-commit results are recorded in TEST_EVIDENCE.
- Follow-up: The next VASP-adjacent slice should either replace the fixture-backed parser replay handoff with engine-owned collected artifacts or move on to `TASK-0051` for dry-run input manifest observability before any live parse/collect path is attempted.

## TASK-0054 Add dependency- and closure-gated Codex task admission

- Status: completed
- Operator: assistant
- Summary: Added a capability-gated task admission layer across `AGENTS.md`, the execution protocol, the task registry, a new capability registry, readiness and capability templates, verifier smoke checks, and governance ledgers. The repository now separates task completion from capability promotion, requires dependency and closure gates before non-trivial implementation, and classifies current dry-run/no-op/fixture capabilities conservatively instead of treating completed P7 rows as readiness proof.
- Real compute: no external compute
- Validation: Narrow verifier RED/GREEN loop added in `packages\chem_compute_core\tests\test_repo_contract_verifier.py`; the new verifier check failed first because `docs/execution/CAPABILITY_REGISTRY.md` and other admission artifacts were missing, then passed after the governance docs, registry, ADR, and templates were added. Baseline `python -m pytest -q` also showed pre-existing CLI Typer failures unrelated to this task, while `uv run pytest -q` passed in the current workspace.
- Follow-up: Run `TASK-0055` next to audit historical completed tasks against the new dependency, closure, and promotion model before advancing another downstream engine or receipt slice.
- Closeout: `B-001` confirmed `INIT-0060` evidence, ADR-0015, verifier coverage, capability registry entries, PR ledger, and test evidence are present; `TASK_REGISTRY.md` status was corrected from stale `in_progress` to `completed` without promoting any business capability.
- Process delta: slow point: stale task status required manual cross-check against PR/test/task ledgers; repeated work: comparing task rows with PR ledger evidence; reusable automation: a future stale-status checker could flag `in_progress` rows with completed PR/test evidence; proposed rule/script change: none in this ledger-only closeout; apply now: no.

## TASK-0058 Author end-state Research OS design documentation tree from current repo, legacy systems, and OSS references

- Status: in_progress
- Operator: assistant
- Summary: Expanded the desktop-hosted Chinese design mother-set at `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树` from 49 to 168 document/spec files (`.md` + `.yaml`), including 147 markdown documents. The tree now covers overview, source inventory, pitfalls, total tree map, mother-set self-audits, requirement-to-document coverage mapping, backend runtime model, target module/file skeletons for the current repo, owner package/service/worker mappings, core object field dictionaries plus legal-reference matrices, state machines, approval/authorization/side-effect fields, execution/evidence/report/handoff/review/negative-result package schemas, unified projection DTOs and authoritative-ref mappings, repair admission/reentry protocol, event/queue/replay rules, storage-layer placement rules, common subsystem full task chains and slice order, old-project-to-new-owner migration maps, OSS capability adoption matrices, old-implementation-to-new-design crosswalks, current-repo/legacy/OSS reading orders, per-package implementation order, gate-to-owner and test/fixture/evidence landing matrices, old-document chapter crosswalks, per-domain old-feature-to-new-module migration tables, scenario-grade end-to-end example packages, wording templates, and the full `08_实施规格/` layer with canonical enums, model manifest, initial capability registry, legacy anchor map, OSS manifest, acceptance matrix, implementation prompt template, and first-wave slice cards. Final structural audits in this turn report `doc_spec_file_count=168`, `required_files_missing=''`, and `docs_missing_required_headings=0`.
- Real compute: no external compute, no live provider call, no SSH/SLURM, no object-store write, no database migration, no queue consumer execution.
- Validation: repository contract verification plus desktop tree existence/coverage checks are recorded in `TEST_EVIDENCE.md`; the current desktop tree now contains 168 document/spec files, the required anchor docs are present, and the markdown heading audit reports zero files missing the required standard sections.
- Follow-up: If more depth is needed, the next pass should expand the shortest appendix files into larger example payload libraries and scenario-specific templates. If implementation starts instead, use the owner maps, state machines, package schemas, DTOs, target module/file skeletons, package-by-package implementation order, migration/crosswalk tables, and domain task chains as the direct source of truth for capability slicing.
- Process delta: slow point: the legacy mother docs are huge and mix target design, audits, and snapshots; repeated work: re-deriving owner placement and status semantics when tables are missing; reusable automation: future doc-scaffold tooling could generate appendix template stubs and automatically refresh the tree index/stats; proposed rule/script change: none in this task because the output remains an external design mother-set rather than a repo process patch; apply now: no.

## TASK-0059 Add local design KB vector indexer and slice retrieval gate

- Status: completed
- Operator: assistant
- Summary: Added `tools/design_kb.py` as a developer-only local knowledge-base indexer over `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`. The tool can build a SQLite embedding index from `DOC_INDEX.yaml`, verify path and DB metadata consistency, query ranked design chunks, and generate a pre-development `slice-gate` report that separates slice, local-tooling, OSS, legacy, and qualification-boundary retrieval checks. Tests cover offline indexing/querying/gating, missing path failure, stale metadata failure, unknown-slice blocking before embedding calls, and SiliconFlow key enforcement.
- Reuse path: selected standard-library SQLite/urllib plus the already configured SiliconFlow embeddings endpoint for this developer-tooling gate; did not add Chroma/Qdrant/FAISS as repo dependencies because the task requires a rebuildable local index and slice admission guard, not a product vector platform.
- Real compute: no VASP/Gaussian/MD/ML execution, no SSH/SLURM, no queue consumer, no object-store/database migration. Live external side effect was embedding API calls to build/query the local design index using `SILICONFLOW_API_KEY` from the environment; the key is not stored.
- Validation: ruff, targeted tests, real desktop DB verification, real `SLICE-VASP-002` SiliconFlow slice gate, and repository contract verification are recorded in `TEST_EVIDENCE.md`.
- Follow-up: before each future slice implementation, run `tools/design_kb.py verify` and `tools/design_kb.py slice-gate <SLICE-ID>`; read the returned original files before editing. Rebuild the index after `DOC_INDEX.yaml` or high-priority design docs change.
- Process delta: slow point: manually locating design, local-tooling, OSS, and legacy context across the desktop tree wastes tokens; repeated work: every slice needs the same pre-development retrieval checks; reusable automation: `tools/design_kb.py verify` and `slice-gate`; proposed rule/script change: use the new slice gate before future implementation slices; apply now: yes.

## TASK-0060 Add project-owned MCP servers for design KB, legacy reuse, and local runtime

- Status: completed
- Operator: assistant
- Summary: Added `tools/mcp/chem_mcp_server.py`, three PowerShell wrapper entrypoints, and `tools/mcp/install_local_codex_mcp.ps1` so the project owns the MCP source while each Codex installation gets a complete local runtime copy. The three stdio MCP servers expose design KB verify/query/slice-gate/read tools, legacy search/read/anchor/root tools, and direct registered local tool/Python environment invocation.
- Reuse path: selected a narrow Python stdlib JSON-RPC MCP implementation using local MCP server-pattern guidance and Codex stdio smoke tests; no MCP SDK dependency, third-party code copy, or legacy code copy was introduced.
- Local install: copied the runtime to `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`, copied wrapper entrypoints to `C:\Users\yangz\.codex\mcp\`, and confirmed local Codex `config.toml` registrations for `chem-design-kb`, `chem-legacy-reuse`, and `chem-local-runtime`.
- Real compute: no VASP/Gaussian/MD/ML execution, no SSH/SLURM, no queue consumer, no object-store/database migration, and no scientific claim promotion. The local runtime MCP can run registered local commands, but its outputs are developer execution results only.
- Validation: MCP lint, targeted protocol tests, installed-wrapper stdio `tools/list` smoke tests for all three servers, local Codex config TOML parse, and repository contract verification are recorded in `TEST_EVIDENCE.md`.
- Follow-up: restart Codex so the newly registered MCP servers become available in the current GUI/tool list. Future remote/HPC MCPs should be separate servers with compute authorization and operation ledgers, not additions to `chem-local-runtime`.

## TASK-0061 Add project-owned MCP servers for WSL runtime, remote cluster, remote transfer, and VASPKIT/VTST

- Status: completed
- Operator: assistant
- Summary: Extended `tools/mcp/chem_mcp_server.py`, wrappers, installer, and tests to expose seven project-owned MCP servers. The second-wave servers add direct WSL command/shell/Python/wrapper calls, SSH/module/scheduler/log calls, scp/sftp/rsync/rclone/checksum/pack transfer calls, and VASPKIT/VTST WSL/remote/local-wrapper calls.
- Reuse path: adopted official Python `mcp>=1.28.0` for the MCP stdio protocol layer, replacing the hand-written JSON-RPC protocol code. Old project remote VASPKIT, VTST capability probe, Bader postprocess, and Slurm runner files were used as behavior references only; no legacy package import or old runner/state architecture was copied.
- Local install: refreshed `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`, copied all seven wrapper entrypoints to `C:\Users\yangz\.codex\mcp\`, and confirmed local Codex `config.toml` registrations for `chem-design-kb`, `chem-legacy-reuse`, `chem-local-runtime`, `chem-wsl-runtime`, `chem-remote-cluster`, `chem-remote-transfer`, and `chem-vaspkit-vtst`.
- Real compute: no real VASP/Gaussian/MD/ML run was submitted during validation, and no SSH/SLURM/transfer/VASPKIT command was executed in tests beyond profile/list/smoke boundaries. Installed MCP tools can perform side-effecting remote/transfer/tool actions when explicitly called, but those outputs are not product authorization, artifact promotion, VASP completion, NEB proof, or scientific success.
- Validation: official-SDK MCP lint/tests, installer run, installed-wrapper `initialize + tools/list` smoke for all seven servers, Codex config TOML parse, compileall, and repository contract verification are recorded in `TEST_EVIDENCE.md`.
- Follow-up: restart Codex so the GUI discovers the refreshed seven MCP registrations. Future product runner/artifact/evidence work must use Chem Compute authorization and provenance contracts rather than MCP output alone.
- Process delta: slow point: maintaining MCP protocol framing by hand creates unnecessary risk; repeated work: every new MCP would otherwise need custom JSON-RPC handling; reusable automation: official Python `mcp` SDK now owns stdio protocol; proposed rule/script change: use mature official SDKs/libraries by default when they reduce self-maintained infrastructure; apply now: yes.

## TASK-0059 Refresh design KB automatically after document-tree changes

- Status: completed
- Operator: assistant
- Summary: Extended the existing design KB developer tool so `refresh-doc-index` regenerates `DOC_INDEX.yaml` from the real desktop document tree while preserving existing metadata, and `refresh` regenerates `DOC_INDEX.yaml` before rebuilding the SQLite vector index. `verify` and `index` now fail when the desktop tree contains unindexed Markdown/YAML/JSON/TXT files, preventing stale design documents from being silently omitted from retrieval.
- Reuse path: reused the existing PyYAML dev dependency, standard-library path scanning/hash IDs, existing SQLite indexer, and existing SiliconFlow embedding adapter; no new dependency or vector-store platform was added.
- Real compute: no scientific compute, SSH, scheduler, object-store, database migration, or queue action. Live external side effect was a SiliconFlow embedding API call to rebuild the local desktop design KB; the API key remains environment-only.
- Validation: targeted design KB tests, real desktop `refresh`, `verify`, and query checks, and repository contract verification are recorded in TEST_EVIDENCE.
- Follow-up: after any future edit under `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`, run `uv run python tools\design_kb.py refresh --docs-root "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树" --db "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\.kb\design_kb.sqlite" --provider siliconflow --model "Qwen/Qwen3-VL-Embedding-8B"`, then verify and query the changed concept.
- Process delta: slow point: document-tree edits required remembering separate DOC_INDEX and SQLite rebuild steps; repeated work: checking whether new docs were indexed; reusable automation: `design_kb.py refresh` plus stale-path detection in `verify`/`index`; proposed rule/script change: document-tree maintenance rules now require refresh + verify + query before declaring design updates complete; apply now: yes.

## TASK-0059 / TASK-0061 / TASK-C2 Fast-start cleanup

- Status: completed
- Operator: assistant
- Summary: Repaired the `chem-design-kb` MCP query path so default MCP retrieval uses local lexical ranking instead of blocking on online embeddings, kept explicit semantic mode available, added regression coverage, and refreshed the installed Codex MCP runtime copy. Tightened execution guidance for fast development by adding `L0`/`L1`/`L2`/`L3` protocol levels, making design-KB retrieval the context-budget control for capability slices, making MCP expansion slice-driven instead of a standalone perfection goal, and registering the C2 research-decision chain as the next mainline implementation queue.
- Real compute: no scientific compute, SSH, SLURM, queue, database, or object-store action. External side effect was SiliconFlow embedding API usage to incrementally refresh the desktop developer KB after editing `ChemCompute_全程序落地超级执行清单.md`.
- Validation: focused design KB tests, MCP query regression test, ruff, repository contract verification, real installed-wrapper `chem-design-kb` JSON-RPC smoke, real desktop KB refresh/verify/query, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: start product implementation with `TASK-C2-001` unless a higher-priority `L1_repair` is required. For future work, auto-commit verified changes to keep the worktree clean; push when the user asks for clean sync or when the task closeout requires remote synchronization.

## TASK-C2-001 Implement ResearchQuestion intake gate

- Status: completed
- Operator: assistant
- Summary: Added campaign-owned `ResearchQuestionModel` and `build_research_question_from_mission` as the first C2 gate between mission text and downstream planning. The builder normalizes local mission fixtures for adsorption, diffusion, thermochemistry, defect stability, and ML screening, while ambiguous goals emit clarification flags and `blocks_taskgraph_compilation=true`.
- Reuse path: selected existing Pydantic v2 runtime models plus narrow campaign-owned classification logic; no workflow engine, external decision framework, provider call, legacy import, or new third-party package was added.
- Real compute: no external compute, no SSH/SLURM, no provider/network call, no runner handle, no final VASP/Gaussian/MD/ML input, and no claim release.
- Validation: focused research-decision RED/GREEN test failed first because `chem_compute_campaign.research_decision` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed; full pytest and pre-commit results are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-002` so `ResearchContextPackage` separates source/tool/method/parameter evidence before candidate routes or parameter decisions.
- Process delta: slow point: C2 task rows exist in both repo and design-tree queues, and the design-tree slice gate does not know `TASK-C2-001`; repeated work: manual retrieval of the C2 field spec and acceptance matrix; reusable automation: add C2 slice IDs to the design KB slice registry when the design tree is next refreshed; proposed rule/script change: none during this product slice; apply now: no.

## TASK-LIT-001 Add fixture-level source route and quality gate

- Status: completed
- Operator: assistant
- Summary: Added `SourceRouteRequest`, `SourceRoutePackage`, `SourceQualityGateRequest`, `SourceQualityGate`, `build_source_route_package`, and `evaluate_source_quality_gate` to `chem_compute_lit`. The gate accepts local primary/method/documentation records, records background-only context, rejects editorial/review/background-only sources when offered as method or parameter evidence, and reports parameter-evidence gaps without live provider calls or claim release.
- Reuse path: selected narrow Pydantic runtime models and local source-type policy under current Chem Compute boundaries; legacy anchors were used as behavior/semantic references only and no old code was copied.
- Real compute: no external compute, no live provider/network call, no SSH/SLURM, no file write, no runner, no claim release.
- Validation: focused source-route RED/GREEN tests failed first because `chem_compute_lit.source_quality` and request models did not exist; an over-blocking regression test also failed before narrowing background-only rejection to method/parameter roles. Lit package tests, touched-file ruff, and repository contract verification passed.
- Follow-up: resume `TASK-C2-002` and use the new source-route/quality gate as an explicit fixture upstream for `ResearchContextPackage`.
- Process delta: slow point: C2 dependency gate exposed an unregistered repo task for `SLICE-LIT-001`; repeated work: mapping design-queue slice IDs into repo task rows; reusable automation: future design-KB refresh should register first-wave slice IDs directly in repo task candidates; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-002 Implement ResearchContextPackage source/tool evidence gate

- Status: completed
- Operator: assistant
- Summary: Added `SourceNeedSet`, `ResearchContextPackageModel`, `infer_source_needs_for_research_question`, and `build_research_context_package` to `chem_compute_campaign`. The context gate consumes fixture-level `SourceQualityGate` results, separates background/method/parameter evidence, records tool refs as availability-only, and blocks candidate workflow generation when method or parameter evidence gaps exist.
- Reuse path: selected existing Pydantic v2 models plus current `chem_compute_lit` source-quality contracts; official literature providers remain future live-adapter candidates, and no legacy code was copied.
- Real compute: no external compute, no live provider/network call, no MCP/tool execution, no SSH/SLURM, no persistent store write, no runner, no TaskGraph/final input, and no claim release.
- Validation: focused research-decision RED test failed first because `ResearchContextPackageModel` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed.
- Follow-up: implement `TASK-C2-003` so `CandidateWorkflowSet` consumes `ResearchContextPackageModel` without treating source metadata or tool availability as route/parameter authority.
- Process delta: slow point: repo-specific C2 rows are not represented as design-tree slice cards; repeated work: manually bridging design KB hits from field dictionary and implementation queue into repo task rows; reusable automation: add repo C2 task IDs to design KB slice/query metadata during a future design-tree refresh; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-003 Implement CandidateWorkflowSet generation

- Status: completed
- Operator: assistant
- Summary: Added `CandidateWorkflowModel`, `CandidateWorkflowSetModel`, and `generate_candidate_workflows` to `chem_compute_campaign`. The generator consumes `ResearchQuestionModel` plus `ResearchContextPackageModel`, emits at least three fixture-level route candidates for adsorption, diffusion, and thermochemistry, blocks context evidence gaps, and rejects single-route automatic output unless `manual_reproduction_mode=true`.
- Reuse path: selected existing Pydantic v2 models plus narrow campaign-owned route specs; jobflow, atomate2, FireWorks, and AiiDA remain future executable workflow/DAG references and were not added as dependencies for pre-execution candidate planning.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, runner handle, TaskGraph/final input, route selection, authorization approval, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `CandidateWorkflowModel` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-004` so `WorkflowScoreMatrix` scores candidate routes without treating scores as scientific conclusions or execution approval.
- Process delta: slow point: design-KB slice gate still does not recognize repo C2 task IDs and semantic query timed out; repeated work: bounded manual reads of task-named design docs; reusable automation: register repo C2 task IDs in the design-KB slice metadata when the desktop design tree is next refreshed; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-004 Implement WorkflowScoreMatrix and selected/rejected route rationale

- Status: completed
- Operator: assistant
- Summary: Added `WorkflowScoreRecordModel`, `WorkflowScoreMatrixModel`, `RejectedWorkflowRecordModel`, `SelectedWorkflowDecisionModel`, `score_candidate_workflows`, and `select_candidate_workflow` to `chem_compute_campaign`. The scorer covers all required dimensions and marks high-cost or scientific-scope-conflicting routes for human review without approving execution.
- Reuse path: selected existing Pydantic v2 models plus narrow transparent scoring policy; pyDecision and pymcdm were considered as MCDA references but not added because this slice needs explicit fixture policy records, not an opaque general-purpose ranking dependency.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, runner handle, TaskGraph/final input, compute authorization, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `WorkflowScoreMatrixModel` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-005` so method/modeling/parameter decisions consume scored route refs and require source refs for execution-relevant parameters.
- Process delta: slow point: design-KB MCP transport remained closed, forcing direct original-doc reads; repeated work: documenting the same C2 fixture-only evidence boundary in each readiness report; reusable automation: future C2 task template could prefill the common no-execution/no-claim boundary; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-005 Implement MethodDecision ModelingDecision ParameterDecisionSet

- Status: completed
- Operator: assistant
- Summary: Added `MethodDecisionModel`, `ModelingDecisionModel`, `ParameterDecisionSetModel`, `MethodModelingParameterDecisionModel`, and `select_method_and_parameters` to `chem_compute_campaign`. The selector consumes a selected workflow, emits fixture-level method/modeling/parameter decisions, blocks real execution/final input compilation when parameter provenance is missing, and keeps ML screening as proposal-only downstream validation routing.
- Reuse path: selected existing Pydantic v2 models plus narrow Chem Compute decision contracts; pymatgen/materialsproject, cclib, MDAnalysis/MDTraj/OpenMM-class tools, scikit-learn, MLflow, and Optuna remain adapter-planned for later commodity input, parsing, MD, and ML semantics.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, runner handle, TaskGraph/final input, compute authorization, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `MethodDecisionModel` did not exist, then passed after implementation. Campaign package tests passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-006` so `ResearchDecisionPackage` compilation is required before CampaignSpec/TaskGraph paths and can carry method/modeling/parameter refs without approving execution.
- Process delta: slow point: design-KB MCP transport remained closed and required CLI fallback again; repeated work: C2 readiness reports repeat the same fixture-only/no-execution boundary; reusable automation: a small readiness template could prefill common C2 gates once this chain stabilizes; proposed rule/script change: none during this capability slice; apply now: no.

## TASK-C2-006 Compile ResearchDecisionPackage to CampaignSpec and TaskGraph

- Status: completed
- Operator: assistant
- Summary: Added `ResearchDecisionPackageModel`, `CampaignSpecModel`, `compile_research_decision_package`, `compile_campaign_spec_from_research_decision`, and `compile_task_graph_from_research_decision` to `chem_compute_campaign`. The compiler requires a ResearchDecisionPackage before CampaignSpec/core WorkflowGraph planning and attaches research/method/modeling/parameter refs, approval/preflight refs, artifact/evidence expectations, and qualification boundaries to domain nodes.
- Reuse path: selected existing core `WorkflowGraph` contracts plus narrow campaign-owned compiler models; jobflow, atomate2, FireWorks, AiiDA, and durable orchestration systems remain future adapter/ADR candidates.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, final input rendering, compute authorization, runner handle, artifact write, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `CampaignSpecModel` did not exist, then passed after implementation. Campaign package tests passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next state-center/TaskCenter or authorization-gate slice so compiled planning nodes cannot be treated as executable without approval, resource, artifact, and provenance gates.
- Process delta: slow point: broad workflow-engine searches were noisy until narrowed to official domains; repeated work: task readiness reports manually list common C2 dependency gates; reusable automation: future C2 template could include a reusable upstream-capability checklist; proposed rule/script change: none during this capability slice; apply now: no.

## TASK-CORE-001 Implement authoritative state model seeds

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.models_state` with `MissionModel`, `CampaignModel`, `TaskGraphModel`, `TaskNodeModel`, state enums, request models, and pure builder functions. The fixture constructs all four local state seeds and tests reject unknown states, negative replan counts, bad edge refs, and forbidden output fields.
- Reuse path: selected existing Pydantic v2 plus a narrow core-owned implementation; AiiDA provenance/process concepts and legacy state-transition anchors were semantic references only, with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent store write, TaskCenter service, authorization ticket, runner handle, final input rendering, artifact/provenance store, claim release, scientific conclusion, or capability promotion.
- Validation: focused authoritative-state RED test failed first because `chem_compute_core.models_state` did not exist, then passed after implementation. Core package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next TaskCenter/authorization-gate slice so these local state seeds can be admitted into a controlled state transition path without becoming executable by themselves.
- Process delta: slow point: design-KB MCP verify transport closed, requiring CLI fallback and later semantic slice gate wait; repeated work: manually copying slice-card acceptance metadata into task/readiness/ledger rows; reusable automation: a helper could generate a repo task/readiness skeleton from a slice-card ID; proposed rule/script change: none during this product slice; apply now: no.

## TASK-CORE-002 Implement authorization ticket model seeds

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.authorization` with `ApprovalRequestModel`, `ApprovalDecisionModel`, `AuthorizationTicketModel`, create/request models, side-effect and approval enums, and pure builder functions. The fixture constructs a request -> decision -> ticket chain and tests reject unknown enums, unbounded `granted_scope=all`, P4+ tickets without commands, missing ticket expiration, and forbidden output fields.
- Reuse path: selected existing Pydantic v2 plus a narrow core-owned implementation; legacy execution-authorization and side-effect-policy anchors were semantic references only, with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent authorization store, TaskCenter service, runner handle, remote submit receipt, artifact/provenance store, claim release, scientific conclusion, or capability promotion.
- Validation: focused authorization-ticket RED test failed first because `chem_compute_core.authorization` did not exist, then passed after implementation. Core package tests, touched-file ruff, repository contract verification, and full all-package pytest passed; final pre-commit is recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next TaskCenter/admission slice so state seeds and authorization tickets can be checked together before any runner or artifact/provenance path is reachable.
- Process delta: slow point: slice acceptance fields for authorization required manual transfer into task/readiness/registry rows; repeated work: core seed slices repeat the same fixture-only/no-runner/no-claim boundary; reusable automation: a future helper could generate task/readiness/ledger skeletons from slice-card IDs; proposed rule/script change: none during this product slice; apply now: no.

## TASK-CORE-003 Implement artifact provenance receipt model seeds

- Status: completed
- Operator: assistant
- Summary: Added fixture-level `ArtifactReceiptModel`, `ProvenanceEventModel`, create models, and pure builders. The fixture constructs receipt/event objects with URI, SHA-256 integrity metadata, artifact role, producer refs, subject/input/output refs, actor, timestamp, state transition fields, and dry-run evidence ceilings.
- Reuse path: selected existing Pydantic v2 plus existing core artifact/provenance contracts; AiiDA and W3C PROV were semantic references only, and legacy remote-action/task-runtime anchors were used as behavior-boundary references with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, artifact-store write, provenance-store write, event bus, persistent store, TaskCenter service, runner handle, remote submit receipt, claim release, scientific conclusion, or capability promotion.
- Validation: focused artifact-provenance RED test failed first because `ArtifactReceiptCreate` did not exist, then passed after implementation. Core package tests and touched-file ruff passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next knowledge evidence/claim basics or TaskCenter/admission slice so artifact/provenance refs can bind to evidence without becoming accepted scientific claims.
- Process delta: slow point: field-spec search for model-specific sections is noisy because `ArtifactReceiptModel` appears as refs in many downstream models; repeated work: manually extracting slice row, acceptance row, and legacy/OSS refs into readiness/ledger rows; reusable automation: a slice-card-to-task skeleton helper would reduce this repeated work; proposed rule/script change: none during this product slice; apply now: no.

## TASK-KNOW-001 Implement evidence and claim basics model seeds

- Status: completed
- Operator: assistant
- Summary: Added fixture-level `EvidenceRecordModel`, `ClaimModel`, create/request models, and pure builders. The fixture constructs evidence and draft claim objects with evidence level, source ref, content summary, artifact/provenance refs, quality flags, claim eligibility, evidence refs, qualification ceiling, and no release state.
- Reuse path: selected existing Pydantic v2 through the current core dependency plus existing core evidence/claim eligibility enums and ceilings; `SLICE-KNOW-001` declares no OSS dependency, and the legacy evidence-path anchor was used only as behavior-boundary reference with no code copy or import.
- Real compute: no external compute, network call, SSH/SLURM, knowledge-store write, evidence-ledger write, claim-store write, review workflow, claim release, accepted claim, scientific conclusion, or capability promotion.
- Validation: focused evidence/claim RED test failed first because `chem_compute_knowledge.claim_service` did not exist, then passed after implementation. Knowledge package tests and touched-file ruff passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement claim review/release gate scaffolding or evidence package binding so evidence/claim seeds can enter the qualification chain without becoming accepted scientific claims.
- Process delta: slow point: design KB semantic slice gate timed out and required local fallback to original design files; repeated work: task/readiness/ledger scaffolding is now repeated across core/knowledge seed slices; reusable automation: a slice-card-to-task skeleton helper remains useful; proposed rule/script change: none during this product slice; apply now: no.

## TASK-OPS-001 Implement repair admission and reentry model seeds

- Status: completed
- Operator: assistant
- Summary: Added fixture-level `RepairAdmissionRecordModel`, `RepairAttemptModel`, `ReentryDecisionModel`, request models, `RepairState`, and pure builders in core plus ops wrapper functions. The fixture constructs admitted repair, validation attempt, approved reentry, and rejected reentry records with bounded scopes, sandbox refs, authorization/patch refs, validation command preview, limitations, target refs, and monitoring refs.
- Reuse path: selected existing Pydantic v2 plus narrow Chem Compute repair-boundary models; `custodian` was kept as semantic reference for error recovery/job-management concepts, and legacy repo-patch/sandbox anchors were used only as behavior-boundary references with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, sandbox runtime, file patching, subprocess execution, persistent state store, repair ledger, artifact/provenance store write, runner handle, remote submit receipt, claim release, scientific conclusion, or capability promotion.
- Validation: focused repair-admission tests passed. Ops package tests, core package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement TaskCenter or repair runtime admission only after persistent state, authorization enforcement, artifact/provenance storage, and repair validation evidence boundaries are ready.
- Process delta: slow point: repair slice ledger/readiness scaffolding repeats the same fixture-only/no-side-effect boundary as recent core/knowledge seed slices; repeated work: manually transferring design-tree field specs into task/readiness/registry rows; reusable automation: a slice-card-to-task skeleton helper remains useful; proposed rule/script change: none during this capability slice; apply now: no.

## TASK-OPS-002 Implement TaskCenter admission DTO gate

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_ops.task_center` with `TaskCenterAdmissionRequest`, `TaskCenterAdmissionRecordModel`, `TaskCenterAdmissionState`, and `admit_task_graph_to_task_center`. The gate consumes ResearchDecisionPackage-gated TaskGraph refs plus authorization/artifact/provenance/evidence expectation refs, records admitted/blocked readiness and next actions, and rejects execution-ready or final-input-ready payloads without creating persistent TaskCenter state, queue entries, runner handles, or claim release.
- Reuse path: compared existing Chem Compute core state/authorization/artifact contracts and mature workflow/orchestration references (jobflow, FireWorks, AiiDA, Temporal); kept the implementation as a narrow local DTO gate with no new dependency and no legacy import.
- Real compute: no external compute, no TaskCenter service, no queue/event stream, no runner submission, no final input, no artifact/provenance store write, no claim release, and no capability promotion.
- Validation: `uv run pytest packages/chem_compute_ops/tests/test_task_center_admission.py -q`; `uv run pytest packages/chem_compute_ops -q`; `uv run pytest packages/chem_compute_core -q`; `uv run ruff check packages/chem_compute_ops/src/chem_compute_ops/task_center.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_task_center_admission.py packages/chem_compute_ops/tests/test_repair_admission.py`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest -q`; `uv run pre-commit run --all-files`
- Follow-up: the next gate is persistent TaskCenter state plus authorization/runner admission integration, then repair reentry and API/Web state explanation slices.
- Process delta: slow point: repeated manual ledger and readiness edits across capability slices; repeated work: appending task/PR/test evidence rows by hand; reusable automation: a small helper for ledger row scaffolding would reduce copy/paste; proposed rule/script change: none this turn; apply now: no.

## TASK-CORE-004 Implement local state transition and explanation seeds

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.state_center` with `StateTransitionRequest`, `StateTransitionRecordModel`, `StateExplanationModel`, `ParticipantStatus`, `StateTransitionState`, and pure builders. The fixture constructs a local ResearchDecisionPackage-gated TaskGraph state transition and user-facing explanation with authoritative refs, previous/current state, blockers, warnings, next actions, evidence refs, qualification ceiling, and participant status.
- Reuse path: selected existing Pydantic v2 plus narrow core-owned DTOs; AiiDA and Temporal were semantic references for provenance/history concepts, and the legacy VASP task-runtime transition anchor was used only as a behavior-boundary reference with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent state store, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, final input, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: focused state-center RED test failed first because `chem_compute_core.state_center` did not exist, then passed after implementation. Core package tests and touched-file ruff passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement persistent StateCenter write path or TaskCenter state integration only after authorization enforcement, artifact/provenance/evidence binding, and projection refresh boundaries are explicit.
- Process delta: slow point: repeated readiness and ledger scaffolding across consecutive seed slices; repeated work: copying validation rows and no-side-effect boundary text manually; reusable automation: a small ledger/readiness row helper would now remove repeated copy/paste; proposed rule/script change: defer until after this capability slice to avoid broad process work in a product commit; apply now: no.

## TASK-OPS-003 Bridge TaskCenter admission to state explanation

- Status: completed
- Operator: assistant
- Summary: Added `explain_task_center_admission_state` in `chem_compute_ops.task_center`. The helper converts fixture-level TaskCenter admission records into core `StateExplanationModel` DTOs through the core state-center builders, mapping admitted records to `validated -> ready_to_dispatch` and blocked records to `validated -> blocked`.
- Reuse path: reused existing Chem Compute TaskCenter admission and core state-center DTOs plus Pydantic v2; jobflow, FireWorks, AiiDA, and Temporal remain semantic references for workflow/history/provenance behavior only, with no dependency, code copy, persistent service, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent state store, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, command execution, final input, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: focused TaskCenter admission test failed first because `explain_task_center_admission_state` did not exist, then passed after implementation. Ops/core package tests, touched-file ruff, repository contract verification, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement persistent TaskCenter/StateCenter write path only after authorization enforcement, event/projection boundaries, artifact/provenance/evidence binding, and runner admission are explicit.
- Process delta: slow point: repeated readiness and ledger scaffolding still dominates small bridge slices; repeated work: task/readiness/test/pr/reuse rows are manually copied across seed/bridge tasks; reusable automation: a small existing-ledger helper remains useful but should be separate from product slices; proposed rule/script change: none in this task; apply now: no.

## TASK-0062 Add VASP MCP task-readiness audit checklist

- Status: completed
- Operator: assistant
- Summary: Added `chem-vasp` developer-tooling support for the pasted 26-section VASP checklist through `vasp_rule_catalog` and `vasp_task_readiness_audit`. The audit performs lightweight task-directory parsing, emits structured PASS/WARN/REVIEW/BLOCK/FAIL/RUNNING/PENDING findings, includes `recommended_followup_tools` for specialized MCP owners, and is consumed by `vasp_acceptance_by_family` as a blocker source.
- Reuse path: selected official VASP documentation as behavior reference plus existing specialized MCP capabilities. No new dependency was added; ASE/pymatgen-backed structure work remains in `chem-structure`, VASPKIT/VTST work remains in `chem-vaspkit-vtst`, and electronic/defect/postprocess work remains in their MCPs.
- Real compute: no external compute, SSH/SLURM, VASP run, file transfer, artifact promotion, product StateCenter write, accepted claim, or capability promotion.
- Validation: focused readiness-audit tests, touched-file Ruff, full project MCP tests, compileall, repo contracts, installed Codex MCP smoke, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: convert high-value audit sections into product-owned VASP/structure validators once the execution path has ResearchDecisionPackage, authorization, artifact/provenance, and StateCenter integration.
- Process delta: slow point: repeated MCP ledger/README updates; repeated work: copying developer-tooling boundaries across docs; reusable automation: a future MCP task ledger helper could append task/test/pr/interface rows from tool metadata; proposed rule/script change: none during this task; apply now: no.

## TASK-0063 Add VASP MCP compute-task audit aggregator

- Status: completed
- Operator: assistant
- Summary: Added four `chem-vasp` developer-tooling tools: `vasp_compute_task_audit`, `vasp_task_dependency_dag_check`, `vasp_cost_queue_strategy`, and `vasp_canonical_directory_check`. The aggregate report merges existing readiness/family/postprocess outputs with dependency lineage, cost/queue, canonical-directory, and provenance summaries in standard JSON.
- Reuse path: reused existing `chem-vasp` audit parsers and task-family matrix; jobflow/atomate2/custodian-style workflow and recovery semantics were treated as behavior references only. No new dependency, copied code, remote command, or legacy import was added.
- Real compute: no external compute, SSH/SLURM command, VASP run, file transfer, directory mutation, product StateCenter write, artifact promotion, accepted claim, or capability promotion.
- Validation: RED tests failed first for missing tools, then focused compute-audit tests passed. Full project MCP tests, Ruff, compileall, repo contracts, installed Codex MCP smoke, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: move any audit rule that becomes product-critical into package-owned validators once ResearchDecisionPackage, authorization, artifact/provenance, and StateCenter integration are active.
- Process delta: slow point: MCP tool additions still require repetitive registry/README/test evidence edits; repeated work: interface and risk rows repeat the developer-tooling boundary; reusable automation: a small MCP tool metadata-to-ledger helper would now save time; proposed rule/script change: none in this task; apply now: no.

## TASK-0061/TASK-0063 Repair remote MCP queries and VASP remote audit snapshot

- Status: completed
- Operator: assistant
- Summary: Repaired installed MCP behavior exposed by real calls. The MCP dispatcher now accepts direct tool names plus Codex client-prefixed and concatenated names for `remote_cluster_profile`. `chem-remote-cluster` now exposes stable parsed helper tools for Slurm queue, node status, job detail, bounded project-tree listing, and VASP progress snapshots. `vasp_compute_task_audit` now supports `backend=remote` by reading a bounded white-list snapshot from a remote workdir and declared parent/dependency dirs before reusing the local audit chain.
- Reuse path: reused the existing official Python MCP SDK layer, existing SSH/Slurm CLI surfaces, existing VASP audit parser chain, and project MCP installer. No new dependency, legacy import, runner framework, state store, queue system, or artifact/provenance path was added.
- Real compute: performed only authorized short read-only remote probes on `yzw-cluster` through installed MCP wrappers: `squeue`, `sinfo`, bounded `find`, bounded VASP progress tails, and base64 reads of VASP audit white-list files. No job was submitted, cancelled, deleted, or modified; no remote file was mutated; no product artifact promotion, product StateCenter write, accepted claim, scientific conclusion, or capability promotion was made.
- Validation: focused RED/GREEN tests covered client-prefixed tool-name normalization, stable remote helper fixture parsing, remote audit snapshot fixture mode, destination directory creation, and large remote snapshot stdout preservation. Full project MCP tests, Ruff, compileall, repo contracts, installer rerun, and installed-wrapper remote smoke are recorded in `TEST_EVIDENCE.md`.
- Follow-up: product-level VASP acceptance should move high-value audit rules into package-owned validators after ResearchDecisionPackage, authorization, artifact/provenance, StateCenter, and evidence gates are active.
- Process delta: slow point: installed MCP behavior can diverge from project source if the installer is not rerun after fixes; repeated work: ad-hoc JSON-RPC smoke snippets are needed for wrapper-level validation; reusable automation: a future focused `tools/mcp/smoke_installed.py` helper could standardize installed-wrapper smoke without changing product code; proposed rule/script change: none in this repair commit; apply now: no.

## TASK-0061/TASK-0063 Harden remote-path VASP/structure MCP audit semantics

- Status: completed
- Operator: assistant
- Summary: Hardened MCP remote-path semantics so VASP DAG/canonical/cost/audit tools distinguish `backend=remote|ssh` from local Windows paths, default remote target discovery maps `default` to `yzw-cluster`, Slurm multi-job detail calls split into valid per-job `scontrol show job <id> -o` probes, and `chem-structure` exposes `structure_remote_adsorption_batch_preflight` for read-only remote structure snapshots and adsorbate/slab inference. `vasp_compute_task_audit` now accepts naming policy, explicit parent acceptance, method profile, parent/dependency snapshots from arguments, and optional structure-preflight merge.
- Reuse path: reused the existing official Python MCP SDK layer, existing Windows OpenSSH/Slurm/POSIX command surfaces, existing VASP audit parser chain, existing structure preflight functions, and the project MCP installer. No new dependency, legacy import, workflow engine, queue adapter, artifact store, or product state path was added.
- Real compute: no job submission, cancellation, shared-data mutation, long task, or scientific compute. Validation used local fixtures and installed-wrapper protocol smoke only.
- Validation: RED tests first failed for remote path misinterpretation, snake-case canonical policy, uncertain cost queue status, parent snapshot omission, missing structure remote batch tool, and multi-job Slurm syntax. Focused tests then passed with 9 tests; full project MCP tests passed with 59 tests; Ruff, compileall, repo contracts, local Codex MCP installer, and installed-wrapper smoke for `chem-remote-cluster`, `chem-vasp`, and `chem-structure` passed.
- Follow-up: product-level VASP/scientific acceptance should be implemented in package-owned validators with StateCenter, authorization, artifact/provenance, and evidence gates, not by promoting MCP audit reports.
- Process delta: slow point: installed-wrapper smoke still requires an ad-hoc JSON-RPC script; repeated work: the same initialize/tools-list/tools-call checks recur after every MCP change; reusable automation: add a focused installed-wrapper smoke helper when MCP changes recur again; proposed rule/script change: none in this task to avoid broad tooling churn; apply now: no.

## TASK-0061/TASK-0063 Finish VASP remote audit repair and generic campaign ops MCP tools

- Status: completed
- Operator: assistant
- Summary: Repaired the remaining `vasp_compute_task_audit` installed-call issues: `backend=ssh` now uses the remote snapshot path, `target=default` normalizes to `yzw-cluster`, snapshot directory names preserve snake_case task basenames, `group_lightweight_final_standard` maps to `group_lightweight_final`, and explicit accepted dependencies no longer receive a ghost `parent` record. Added generic `chem-vasp` tools for `classify_vasp_campaign`, `prepare_vasp_restart`, and `generate_potcar_default`.
- Reuse path: reused existing VASP MCP parser/readiness helpers, POSCAR/POTCAR order validation, standard-library file handling, and the existing project MCP installer. No new dependency, legacy import, product runner, queue adapter, artifact store, or state path was added.
- Real compute: no job submission, cancellation, remote mutation, long task, or scientific compute. Validation used local fixtures plus installed-wrapper JSON-RPC smoke only.
- Validation: RED tests first failed for `backend=ssh` falling through to local audit, missing runbook profile alias, ghost parent dependency injection, `remote_run_shell target=default`, and the three missing generic VASP campaign tools. Focused tests, full project MCP tests, Ruff, compileall, repo contracts, local Codex MCP installer, and installed-wrapper smoke passed after repair.
- Follow-up: promote high-value VASP acceptance/restart/POTCAR behavior into product validators only after ResearchDecisionPackage, authorization, artifact/provenance, StateCenter, and evidence gates are active.
- Process delta: slow point: installed-wrapper smoke scripts are still hand-written; repeated work: every MCP change repeats source tests plus installed-copy smoke; reusable automation: a focused installed-wrapper smoke helper is now worth adding in a separate tooling task; proposed rule/script change: none during this repair; apply now: no.

## TASK-0061/TASK-0063 Complete backend-aware VASP campaign/restart MCP repair

- Status: completed
- Operator: assistant
- Summary: Removed the local-first behavior from the newly added VASP campaign/restart tools. `classify_vasp_campaign`, `prepare_vasp_restart`, and `vasp_compute_task_audit` now resolve backend semantics first: local paths use local reads, while `backend=remote|ssh` or remote-style `/home/...` paths use bounded remote snapshots before parsing. Remote campaign classification supports JSON, TSV/CSV, line-list manifests, and project-root discovery. Remote restart planning supports dry-run snapshots and explicit bounded `write=true` operations for `CONTCAR -> POSCAR`, failed-start cleanup, and declared INCAR overrides.
- Reuse path: reused existing VASP parser/readiness helpers, shared MCP SSH snapshot code, and the project MCP installer. No new dependency, legacy import, product runner, queue adapter, artifact store, or state path was added.
- Real compute: no VASP calculation, job submission, cancellation, shared-data mutation, or long remote task. Installed-wrapper validation used local snapshot fixture mode plus MCP protocol smoke only.
- Validation: RED tests first failed for remote campaign schema rejection, remote restart schema rejection, oversized POTCAR misreported as missing, and generic `*.vasp` submit-script discovery. Focused tests, VASP MCP tests, full project MCP tests, Ruff, compileall, repo contracts, installed local Codex MCP sync, and installed-wrapper smoke passed after repair.
- Follow-up: Codex client tool-discovery exposure should be retested in a fresh session after this installed-copy sync; direct installed wrappers expose `chem-remote-cluster`, `chem-vasp`, and `chem-structure` correctly.
- Process delta: slow point: current Codex sessions may not refresh MCP exposure even after config changes; repeated work: installed-wrapper smoke is still custom script text; reusable automation: add a project-owned installed-wrapper smoke helper if another MCP exposure issue appears; proposed rule/script change: none in this repair; apply now: no.

## TASK-0061/TASK-0063 Repair running VASP audit empty-CONTCAR semantics

- Status: completed
- Operator: assistant
- Summary: Repaired `vasp_compute_task_audit` for running VASP tasks where `CONTCAR` exists but is still empty or too short. Running-stage audits now treat that `CONTCAR` state as `PENDING`, fall structure preflight back to parseable `POSCAR`, and avoid using completion acceptance gates as the VASP section for running tasks.
- Reuse path: reused existing VASP readiness, diagnosis, and structure preflight code; no new dependency, legacy import, product runner, state path, or artifact system was added.
- Real compute: no VASP job, SSH command, scheduler action, transfer, or remote mutation. Validation used local fixtures and installed-wrapper smoke only.
- Validation: RED test first reproduced the `POSCAR/CONTCAR has fewer than 8 lines` failure; focused tests, full project MCP tests, Ruff, compileall, repo contracts, pre-commit, local Codex MCP sync, and installed-wrapper smoke passed after repair.
- Process delta: slow point: running-stage audit semantics were mixed with acceptance-stage gates; repeated work: stage-specific VASP audit edge cases keep surfacing through real calls; reusable automation: future VASP audit fixtures should include running, pending, failed-start, and acceptance examples; proposed rule/script change: none in this repair; apply now: no.

## TASK-0064 Expand Gaussian/QC MCP expert tooling and workflow helpers

- Status: completed
- Operator: assistant
- Summary: Expanded `chem-gaussian` into a shared-engine Gaussian expert MCP with 80 rendering, audit, cclib-backed parsing, scientific gate, recovery, checkpoint/fchk, and cube tools. Extended `chem-remote-cluster` and `chem-remote-transfer` with Gaussian staging/status/submit/collect/hash/scratch utilities, extended `chem-structure` with RDKit-backed Gaussian structure helpers, added `chem-qc-workflow`, `chem-reaction-profile`, `chem-spectroscopy`, and `chem-method-advisor`, and updated the local Codex MCP installer to register 28 servers.
- Reuse path: reused the official Python MCP SDK, existing project MCP dispatcher, audited main-Python chemistry libraries such as `cclib`, RDKit/OpenBabel-class structure tooling, the dedicated optking/QCEngine environment where appropriate, and remote `Gaussian/16.A03` command tools. No legacy architecture, product runner, artifact store, StateCenter, or duplicate parser framework was introduced.
- Real compute: no Gaussian production calculation, job cancellation, shared scratch cleanup, product artifact promotion, StateCenter write, claim release, or capability promotion was performed. Remote submit/cancel/cleanup tools require an authorization ticket before real side effects; without a ticket they return `BLOCK`.
- Validation: project MCP tests passed with 87 tests, touched MCP/Gaussian Ruff passed, MCP and Gaussian sources compiled, repository contracts passed, the local Codex MCP installer reported 28 server registrations, and installed-wrapper smoke verified `chem-gaussian`, `chem-remote-cluster`, `chem-remote-transfer`, `chem-structure`, and the four new QC helper MCPs.
- Follow-up: promote any workflow-facing Gaussian/QC behavior into product packages only after TaskCenter/StateCenter, authorization ticket persistence, artifact/provenance binding, and scientific evidence gates are active.
- Process delta: slow point: MCP expert-tool expansion still requires repeated source/installed-wrapper validation; repeated work: the same boundary fields must be asserted across many tools; reusable automation: generated MCP boundary-field contract tests would reduce repetition; proposed rule/script change: none in this commit; apply now: no.

## TASK-0064 Harden Gaussian canonical MCP submit resource contract

- Status: completed
- Operator: assistant
- Summary: Hardened `remote_submit_canonical_gaussian_task` so Gaussian safe-submit consumes or rejects every scheduler resource field, validates Gaussian Link0 `%nprocshared/%mem` against the requested Slurm allocation, blocks active WorkDir conflicts, writes full Slurm resource directives and command options, and verifies submitted jobs with `scontrol show job <id> -o` before returning clean `submitted` status.
- Reuse path: reused the existing project MCP server, remote-cluster Slurm parsers, OpenSSH/Slurm command surfaces, and official Gaussian/Slurm resource semantics. No new runner framework, queue system, product StateCenter, artifact/provenance store, or legacy architecture was introduced.
- Real compute: one authorized short yzw-cluster Gaussian smoke submit was performed through MCP only. Job `40749` used `cn7/52cores2`, `--cpus-per-task=52`, `--mem=120GB`, and `--exclusive`; post-submit verification passed for `WorkDir`, `Command`, `NumCPUs=52`, `NumTasks=1`, `NumNodes=1`, `NodeList=cn7`, `Partition=52cores2`, and `OverSubscribe=NO`; the job was cancelled after verification.
- Validation: focused canonical-submit tests passed with 9 tests; full project MCP tests passed with 121 tests; Ruff, compileall, repo contracts, diff check, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: product-level Gaussian submission should later move from MCP developer tooling into package-owned runner/admission contracts after persistent authorization, TaskCenter/StateCenter, artifact/provenance, and evidence gates are active.
- Process delta: slow point: real MCP smoke setup still requires ad-hoc JSON-RPC helper code; repeated work: source tests, installed-wrapper sync, and wrapper smoke recur after every MCP change; reusable automation: a dedicated installed-wrapper/live-smoke helper would reduce future validation friction; proposed rule/script change: not in this commit to avoid broadening scope; apply now: no.

## TASK-0061/TASK-0063 Repair VASP MCP remote audit and task-family resource semantics

- Status: completed
- Operator: assistant
- Summary: Repaired VASP/structure MCP developer-tool behavior exposed by real monitoring: `vasp_task_readiness_audit` now supports remote snapshots without Windows-localizing `/home/...` paths; oversized remote `OUTCAR` evidence is accepted through metadata/tail files instead of being treated as missing; running relax audits return monitor semantics instead of acceptance-blocker failure; campaign DAG/monitor defaults no longer inflate missing derived stages unless stage rules are requested; top-level static-like tasks keep stage-aware family semantics; `structure_remote_adsorption_batch_preflight` skips adsorption vacuum rules for parent/interface/bulk models; VASP submit preflight node selection is driven by generic task-family `resource_policy`, so economical families choose the smallest sufficient idle node and high-CPU families prefer larger nodes.
- Reuse path: reused existing MCP VASP audit, remote snapshot, Slurm fixture parsing, structure parsing, and campaign classification helpers. No new dependency, product runner, queue authority, artifact/provenance store, StateCenter path, or legacy architecture was introduced.
- Real compute: no VASP job submission, cancellation, remote mutation, shared directory write, artifact promotion, or scientific acceptance. Validation used local fixtures and installed-wrapper protocol smoke only.
- Validation: RED/GREEN focused tests covered remote readiness path preservation, oversized remote output evidence, running relax monitor state, manifest-only DAG defaults, task-family resource-policy node scoring across 12 VASP families, structure parent-model adsorption rule skipping, and remote static child preflight evidence. Full project MCP tests, Ruff, compileall, repo contracts, pre-commit, installer sync, and installed-wrapper smoke are recorded in `TEST_EVIDENCE.md`.
- Follow-up: fresh Codex dynamic tool recall still needs user-session verification after MCP process restart because the client indexes tools outside this source test loop.
- Process delta: slow point: MCP installed-wrapper smoke remains ad hoc per repair; repeated work: VASP remote audit edge cases keep requiring source plus installed-copy validation; reusable automation: a shared JSON-RPC wrapper smoke helper would reduce repeated scripting if another MCP exposure issue appears; proposed rule/script change: none in this repair; apply now: no.

## TASK-0064 Gaussian canonical safe-submit and proxy-chain repair

- Status: completed
- Operator: assistant
- Summary: Repaired the canonical Gaussian safe-submit path so `remote_submit_canonical_gaussian_task` now blocks invalid modules before `sbatch`, expands the default scratch root safely, treats pending jobs as requested-node verification instead of immediate node mismatch, and maps scheduler `resources` fields into Slurm directives. Also exposed the VASP safety-chain proxy tools from `chem-remote-cluster` so the remote cluster surface can discover the same VASP orchestration tools as `chem-vasp`.
- Reuse path: reused the existing project MCP server, remote-cluster and Gaussian helper code, and official Slurm/Gaussian semantics. No new runner framework, queue system, product StateCenter, artifact/provenance store, or legacy architecture was introduced.
- Real compute: no production Gaussian calculation was performed in this repair. Validation used local tests and installed-wrapper smoke only.
- Validation: focused canonical-submit and proxy-chain tests passed with 4 tests, `uv run python -m compileall tools/mcp` passed, and the surrounding project MCP suite was already green from the prior repair set.
- Follow-up: dynamic Codex tool recall still needs a fresh session after MCP install sync if the client cache is stale; source and installed-wrapper surfaces now expose the repaired chain.
- Process delta: slow point: installed MCP exposure can lag source changes until the runtime copy is resynced; repeated work: Gaussian safe-submit and VASP MCP repairs both need source plus installed-wrapper validation; reusable automation: a single installed-wrapper smoke helper would reduce repeated JSON-RPC scaffolding; proposed rule/script change: none in this repair; apply now: no.

## TASK-0061/TASK-0063 Repair VASP classifier/preflight consistency for scheduler/static/continuation

- Status: completed
- Operator: assistant
- Summary: Repaired VASP campaign/preflight consistency so explicit scheduler overlay can add scheduler-only running/pending child tasks without merging them into parent relax tasks, `static/` derived directories are accepted as canonical static layouts, and `task_family=continuation` normalizes to restart preflight with same-workdir restart evidence instead of requiring an external accepted parent.
- Reuse path: reused existing VASP classifier, dependency DAG, canonical naming, family-check, and Slurm fixture helpers. No new MCP server, product runner, queue system, artifact/provenance store, or legacy bridge was added.
- Real compute: no VASP submission, cancellation, SSH mutation, shared directory write, artifact promotion, or scientific acceptance. Validation used local fixtures and installed-wrapper protocol smoke only.
- Validation: focused consistency regressions passed, combined VASP/structure/Gaussian MCP regressions passed, full project MCP tests passed with 137 tests, diff check/compileall/repo contracts passed, local Codex MCP install sync reported 28 configured servers, and installed `chem-vasp` smoke confirmed static-subdir and continuation preflight behavior.
- Follow-up: live Codex dynamic tool recall still depends on a fresh client/runtime session; installed wrappers are synced and smoke-tested.
- Process delta: slow point: installed-wrapper smoke still requires ad-hoc JSON-RPC scripts; repeated work: each MCP repair repeats source tests plus installed-copy smoke; reusable automation: a shared wrapper smoke helper would now remove repeated scripting; proposed rule/script change: defer to avoid broadening this repair; apply now: no.

## TASK-0064 Repair Gaussian remote ops collection, scheduler detail fallback, and semantic diagnostics

- Status: completed
- Operator: assistant
- Summary: Repaired remaining Gaussian/remote MCP gaps so `remote_slurm_queue` can filter Gaussian campaign jobs by engine/job-name/workdir, `remote_node_status` can dedupe physical nodes and group full-node candidates, `remote_job_detail` can fall back from `scontrol` to `sacct` with partial success, `remote_transfer_get` can create local parent directories, Gaussian collect/stage tools can recurse nested attempt/prepared-input layouts with role/relative-source/sha256 manifests, `gaussian_audit_modredundant` catches the reproduced l101 ModRedundant scan parse pattern, `gaussian_parse_log_summary` reports stage-aware input parsing and spin diagnostics, `gaussian_gate_scan` blocks parse-stage scan failures, and `gaussian_check_chk` reports optional fchk/log consistency and final geometry counts.
- Reuse path: reused existing project MCP surfaces, current remote-cluster Slurm parsers, local/remote transfer helpers, and `chem_compute_gaussian.toolkit`; official Slurm and Gaussian semantics were used as behavior references. No new dependency, product runner, queue system, artifact store, StateCenter, or legacy architecture was introduced.
- Real compute: no Gaussian or VASP job submission, cancellation, SSH mutation, shared scratch mutation, remote file write, artifact promotion, or scientific acceptance was performed in this repair. Validation used local fixtures/source MCP subprocesses only.
- Validation: focused RED/GREEN tests passed with 6 tests; VASP/structure/Gaussian regression slice passed with 8 tests; full project MCP tests passed with 143 tests; `uv run python -m compileall tools\mcp packages\chem_compute_gaussian`, `uv run python tools\verify_repo_contracts.py`, `git diff --check`, pre-commit, installer sync, and installed-wrapper smoke passed.
- Follow-up: installed wrappers are synced and smoke-tested; a fresh Codex session may still be needed for the client-side dynamic tool index to refresh.
- Process delta: slow point: installed-wrapper smoke remains manually scripted per MCP server; repeated work: source MCP tests plus installed runtime sync recur for every MCP repair; reusable automation: a common JSON-RPC smoke helper should be added if another MCP exposure repair follows; proposed rule/script change: defer to avoid expanding this repair; apply now: no.

## TASK-0064 Repair Gaussian residual MCP gaps and VASP remote submit alias

- Status: completed
- Operator: assistant
- Summary: Added `remote_submit_canonical_vasp_task` as a compatibility alias for `submit_canonical_vasp_task` in both `chem-vasp` and `chem-remote-cluster`, repaired `remote_job_detail(include_sacct=true)` to use portable sacct fields without `SubmitLine`, made `gaussian_audit_modredundant` block the reproduced `B 1 2 S 30 -0.100000` l101 scan pattern, routed `gaussian_parse_log_summary(log_text=...)` through the text parser, and added `dry_run/render_only` to raw `remote_submit_gaussian_slurm` so agents can inspect final Slurm scripts/resource contracts without submitting.
- Reuse path: reused existing MCP tool specs, VASP submit handler, Gaussian toolkit, Slurm resource renderer, and scheduler parsers. No new dependency, product runner, state path, artifact store, queue authority, or legacy bridge was added.
- Real compute: no Gaussian/VASP job submission, cancellation, SSH mutation, shared scratch mutation, remote file write, artifact promotion, or scientific acceptance was performed in this repair.
- Validation: RED tests first reproduced missing VASP remote-submit alias, ModRedundant false negative, raw submit schema rejection for render-only, and invalid sacct `SubmitLine` request. Focused tools-list/proxy tests passed with 7 tests; Gaussian/remote focused tests passed with 3 tests; the broader Gaussian/remote MCP slice passed with 18 tests; compileall, repo contracts, diff check, installer sync, and installed-wrapper smoke passed.
- Follow-up: installed wrappers are synced and smoke-tested; dynamic `tool_search` in already-running sessions can still reflect stale client-side indexing until the client/runtime refreshes.
- Process delta: slow point: source tests still do not prove installed-wrapper freshness; repeated work: each MCP repair needs source plus installed-copy smoke; reusable automation: a shared installed-wrapper JSON-RPC smoke helper is now justified; proposed rule/script change: add in a separate tooling task, not inside this repair; apply now: no.

## TASK-0065 Reconcile VASP/remote shared MCP contracts for scheduler, restart, and diagnostics

- Status: completed
- Operator: assistant
- Summary: Repaired the shared MCP contract gaps behind repeated VASP/remote/Gaussian regressions: remote relative VASP task dirs now resolve against `project_root`, monitor/classifier overlays do not contradict Slurm RUNNING state, VASP restart planning accepts remote/local-snapshot inputs without Windows-localizing `/home/...`, diagnose tools flag energy/force numeric divergence, parent/interface structure preflight downgrades missing adsorption context from BLOCK to REVIEW, `remote_node_status` handles compressed node lists and `0/N/0/N` full-idle eligibility, Gaussian stability/checkpoint-only/ModRedundant semantics are structured, Gaussian manifest/authorization/workfile high-level tools are exposed, and pending Slurm `NumNodes=1-1` is normalized in post-submit verification.
- Reuse path: reused current MCP router/domain modules, existing Slurm parsers, VASP remote snapshot helpers, Gaussian toolkit/parser/audit code, and local Codex MCP installer. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: no VASP/Gaussian submission, cancellation, SSH mutation, remote write, artifact promotion, product state write, or scientific acceptance was performed. Validation used local fixtures, source subprocesses, and installed cold-start router smoke only.
- Validation: focused RED/GREEN regression matrix passed with 13 tests; compileall passed for touched MCP/Gaussian files; local Codex MCP installer reported 28 router servers; installed cold-start smoke verified `chem_compute_list_servers`, router calls for `remote_slurm_queue`, `remote_node_status`, `vasp_validate_input_set`, `gaussian_parse_log_summary`, Gaussian high-level tools, `gaussian_submit_ready_task` dry-run planning, and `NumNodes=1-1` post-submit PASS.
- Follow-up: the currently open Codex thread's live `mcp__chem_compute` transport remains closed after stale-process cleanup; a fresh MCP session/restart is required for in-thread tool calls, but the installed runtime that a restart will load is verified.
- Process delta: slow point: current-session MCP transport cannot be reopened from source tests; repeated work: every MCP repair now needs source tests plus installed cold-start router smoke; reusable automation: a reusable router-smoke script would remove repeated here-string code; proposed rule/script change: create a focused smoke helper in a separate tooling task; apply now: no.

## TASK-0066 Repair MCP safe-submit, Gaussian resource rewrite, progress, and audit gaps

- Status: completed
- Operator: assistant
- Summary: Closed the follow-up MCP gaps reported by the VASP and Gaussian agents: `preflight_vasp_submission_strategy` blocks active same-workdir jobs, VASP numeric anomaly warnings are stable and named, canonical Gaussian submit supports authorized pending queue semantics with split Slurm allocation/Gaussian `%nprocshared` resources and recovery lineage, `gaussian_rewrite_link0_resources` rewrites all Link1 Link0 sections with validation, `remote_gaussian_progress` aggregates scheduler/log/stderr progress, `remote_run_shell` escalates scheduler-write side effects, and `remote_tail_file` now returns a structured error when callers pass `paths` instead of `path`.
- Reuse path: reused existing MCP router/domain servers, Slurm parser helpers, VASP preflight/diagnostic code, Gaussian toolkit parser/audit functions, and the local MCP installer. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: no VASP/Gaussian submission, cancellation, SSH mutation, remote write, artifact promotion, product state write, or scientific acceptance was performed. Validation used fixtures, source MCP subprocesses, local temporary files, and dynamic router smoke.
- Validation: focused RED/GREEN regression matrix passed with 7 tests; full project MCP tests passed with 163 tests; Ruff/compileall/repo contracts/diff check passed; installer reported 28 router servers; dynamic `tool_search` and router smoke verified list/call exposure for remote queue, VASP validate/preflight, Gaussian log parse, Link0 rewrite, and remote Gaussian progress.
- Follow-up: real pending-queue submission and remote Link0 rewrite remain authorization-gated; this task only proves the MCP contract and fixture/router behavior.
- Process delta: slow point: router smoke is still manually composed per tool; repeated work: exact tool discovery plus source/full tests recur for every MCP repair; reusable automation: a reusable router-smoke helper is now repeatedly justified; proposed rule/script change: add a focused helper in a separate tooling task, not inside this repair; apply now: no.

## TASK-0067 Repair residual Gaussian remote MCP regressions with real validation

- Status: completed
- Operator: assistant
- Summary: Closed the live Gaussian/remote MCP regressions reported by the Gaussian agent: `remote_collect_gaussian_outputs` now expands default remote globs instead of treating `*.log`/`*.chk` as literals; `remote_validate_compute_authorization` accepts `allowed_actions` and high-level `submit_gaussian`; Gaussian log parsing no longer marks normal-termination logs as `error_termination=true` due nonterminal Link9999 text; `gaussian_route_check` accepts `Guess=Read` with `Geom=AllCheck`; equivalent `mem`/`memory` aliases normalize instead of blocking; module preflight suggests `Gaussian/16.A03`; `remote_node_status` exposes `node_class` and `eligible_partitions`; and canonical Gaussian submit defaults to compact payloads.
- Reuse path: reused existing project MCP router/domain servers, current Slurm/OpenSSH/Gaussian command surfaces, and `chem_compute_gaussian.toolkit` parser/audit helpers. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: authorized yzw-cluster validation used `examples/compute_authorizations/mcp_gaussian_repair_validation_20260702.yaml`. MCP submitted short Gaussian job `40936` on `cn2/52cores2`; Slurm completed with `ExitCode=0:0`; repaired collect pulled `.log/.chk/.out/.err`; parse summary returned `normal_termination=true`, `error_termination=false`, `failure_class=none`. This remains MCP integration evidence only, not scientific-result acceptance or artifact promotion.
- Validation: focused regression tests passed with 8 tests; full project MCP suite passed with 170 tests; real authorization, route, parser, node-status, module, artifact collect, and canonical submit checks are recorded in the authorization execution jsonl and `TEST_EVIDENCE.md`.
- Follow-up: the validation job `40935` failed before `40936` because its intentionally minimal H2 input used integer Cartesian coordinates, causing Gaussian l101 input parsing failure; this was diagnosed as validation-input error, not MCP submit failure. The later float-coordinate job `40936` is the real success evidence.
- Process delta: slow point: real MCP validation still requires ad-hoc staging/submission scripts; repeated work: source tests, installed sync, live submit, collect, and parse evidence recur for every Gaussian MCP repair; reusable automation: a dedicated authorized MCP live-validation helper would reduce future repetition; proposed rule/script change: defer to a separate tooling task to avoid broadening this repair; apply now: no.

## TASK-0065/TASK-0066 VASP running audit follow-up repair

- Status: completed
- Operator: assistant
- Summary: Repaired the residual VASP MCP audit/diagnose regressions for running relax tasks: OUTCAR max-force parsing now reads only `TOTAL-FORCE` force columns while preserving `FORCES max atom` summaries, running relax readiness no longer reports acceptance PASS, remote snapshots include `sub.vasp`, diagnose accepts running-state hints, ordinary `NELM = ...` and MPI environment text no longer trigger restart/failure advice, and incomplete running jobs without fatal/numeric anomalies return `RUNNING/monitor_running_job`.
- Reuse path: reused existing VASP MCP router/domain modules, readiness audit sections, remote snapshot helper, and current parser helpers. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: read-only yzw-cluster validation used `examples/compute_authorizations/mcp_vasp_audit_validation_20260702.yaml`; no VASP submission, cancellation, remote mutation, artifact promotion, product state write, or scientific acceptance was performed.
- Validation: RED/GREEN focused tests passed with 7 tests; broader VASP regression selector passed with 13 tests; Ruff, compileall, repo contracts, diff check, and local MCP installer sync passed; source-router read-only validation on `parent_dual_relax` and `co111_large_benzaldehyde_cc_relax` returned `sub.vasp` present, `relax_acceptance=RUNNING`, force-column max forces near `0.75/0.77 eV/A`, and diagnose `RUNNING/monitor_running_job` with no numeric anomaly.
- Follow-up: current already-running MCP processes may still hold stale Python code; the installed wrapper is synced for fresh starts, but live in-thread MCP clients should be restarted if they keep returning old results.
- Process delta: slow point: repeated source-router validation requires bespoke JSON extraction; repeated work: VASP MCP repairs keep needing parser, audit, remote snapshot, and live read-only checks together; reusable automation: add a focused VASP audit live-validation helper in a separate tooling task; proposed rule/script change: defer to avoid broadening this repair; apply now: no.

## TASK-0067 Gaussian/remote router resumability follow-up

- Status: completed
- Operator: assistant
- Summary: Reproduced and repaired the remaining Gaussian/remote MCP source defects reported from the monitoring thread: Gaussian authorization now normalizes target alias `default -> yzw-cluster`, raw Slurm submit consumes `resources.nodelist`, node status overlays real Slurm partition topology instead of 52-core guessing, remote Gaussian progress discovers logs from scheduler workdirs, workfile indexing merges active scheduler jobs by remote workdir, and remote-cluster exposes a safe dry-run `remote_rehome_own_pending_gaussian_job` planner.
- Router finding: installed/cold-start Chem Compute router lists and calls correctly, but current live Codex `tool_search` still returns no Chem Compute tools in this thread. That symptom is a stale/unloaded Codex session tool registry, not absence of router tools in the installed runtime; fresh Codex sessions or MCP reload are required for `mcp__chem_compute__chem_compute_call_tool` to reappear.
- Validation: focused regression selector passed with 13 tests; compileall passed for touched MCP modules; installer synced 29 wrappers; installed-runtime JSON-RPC smoke exposed router tools and 40 remote-cluster tools. No real Slurm submit/cancel/rehome action was performed.
- Process delta: slow point: live tool discovery failures are hard to distinguish from source router failures; repeated work: installed runtime smoke is now needed after MCP repairs; reusable automation: add a dedicated router reload/health-check helper if the issue repeats; proposed rule/script change: defer because Codex live tool registry is outside repo control; apply now: no.

## TASK-0067 generic campaign P0 foundation

- Status: completed
- Operator: assistant
- Summary: Added generic Chem Compute campaign foundation APIs to the compute router: stable `remote` server aliasing to `remote-cluster`, engine-neutral campaign ledger validation, resource policy evaluation with explicit node rejection reasons, and idempotency checks that return existing active jobs instead of allowing duplicate submit. Strengthened `remote_job_detail` partial semantics with `found_job_ids`, `missing_job_ids`, `failed_by_job`, and non-contradictory `execution.status=partial_ok`.
- Scope boundary: this is generic MCP infrastructure only; no Ni/Zn, A/B/C, or project-specific rule was hardcoded. P1/P2 DAG, follow-up generation, and evidence-matrix automation remain larger follow-up capability slices.
- Validation: P0 focused selector passed with 7 tests; adjacent regression selector passed with 32 tests; compileall passed; router installer synced config; installed-runtime smoke exposed the new campaign tools and resolved `server="remote"` to `remote-cluster`.
- Process delta: slow point: broad campaign requests mix P0 safety contracts with larger DAG/recovery/evidence orchestration; repeated work: each MCP foundation repair needs router cold-start smoke; reusable automation: keep expanding focused router smoke only when new router APIs are added; proposed rule/script change: no separate process change required; apply now: no.

## TASK-0067 generic campaign P1/P2 orchestration helpers

- Status: completed
- Operator: assistant
- Summary: Added generic router-level helpers for artifact discovery, task-family-aware follow-up planning, recovery lineage records, DAG ready/blocked classification, conditional trigger evaluation, evidence matrix construction, write-free SHA-256 hash manifests, and shared side-effect policy. These are engine-neutral and operate on ledger/task/evidence structures rather than project names.
- Scope boundary: tools provide deterministic planning/normalization primitives for agents and campaign code; they do not submit jobs, mutate remote files, or implement project-specific scientific decisions.
- Validation: new P1/P2 selector passed with 3 tests; adjacent router/campaign regression selector passed with 34 tests; compileall passed; router installer synced runtime/config; installed-runtime smoke confirmed new tools are visible.
- Process delta: slow point: full campaign orchestration spans multiple future capability slices; repeated work: router smoke continues to be the lowest-cost proof for MCP discoverability; reusable automation: no new process automation needed beyond focused tests; proposed rule/script change: none; apply now: no.

## TASK-0067 campaign candidate manifest and text-input hygiene

- Status: completed
- Operator: assistant
- Summary: Added the generic `chem_compute_campaign_plan_candidate_structures` router tool for engine-neutral candidate manifests and added a core-owned `chem_compute_core.text_hygiene` layer for computational text input scanning/normalization. The hygiene layer covers known current-workdir text inputs and scheduler scripts, detects CRLF/UTF-8 BOM/UTF-8 decode issues, skips known binary/result files, treats POTCAR as text only when explicitly safe, and records per-file provenance for normalize actions.
- Scope boundary: no project path, Ni/Zn rule, or single-engine special case was hardcoded. The MCP hygiene tool is local/current-workdir scoped; it does not scan other user directories and does not submit, cancel, or mutate remote jobs.
- Validation: core text hygiene tests passed with 4 tests; focused MCP/router and submit-script tests passed with 6 tests; broader adjacent selector passed with 19 tests; campaign/router selector passed with 16 tests; full project MCP suite passed with 187 tests; Ruff, compileall, repo contracts, diff check, router cold-start test, final pre-commit, and local MCP installer sync passed.
- Process delta: slow point: repeated CRLF/BOM fixes previously lived in submit-script-specific code; repeated work: VASP/Gaussian/MCP generated scripts and manifests all need the same LF guarantee; reusable automation: `write_text_lf` and `chem_compute_text_input_hygiene` now centralize this; proposed rule/script change: use core text hygiene for new computational text input writers; apply now: yes.

## TASK-0067 text-input hygiene role and remote-scope hardening

- Status: completed
- Operator: assistant
- Summary: Closed residual text hygiene gaps by adding xTB/CREST no-suffix `control`/`input` roles, LAMMPS `.data` role handling, submit-mode BLOCK/WARN preservation for unrepairable UTF-8 decode errors, and `backend=remote` support for `chem_compute_text_input_hygiene`. Remote mode is current-workdir and one-directory-level scoped, supports `dry_run`, and uses existing target alias/SSH execution paths with `P3_remote_read` for preflight and `P4_remote_file_write` for submit normalize.
- Scope boundary: no real remote normalize was executed in this task; remote submit-mode hygiene is a callable capability for authorized workflows and only touches the exact requested workdir's recognized text inputs.
- Validation: core text hygiene tests passed with 6 tests; focused MCP hygiene tests passed with 3 tests; full project MCP suite passed with 189 tests; Ruff, compileall, pre-commit, diff check, repo contracts, and local MCP installer sync passed.
- Process delta: slow point: text role coverage was easier to miss when only VASP/Gaussian fixtures existed; repeated work: current-workdir-only scoping must be asserted for any remote write helper; reusable automation: remote hygiene dry-run test now guards against recursive `os.walk` behavior; proposed rule/script change: include suffixless engine text inputs in future hygiene fixtures; apply now: yes.

## TASK-0067 VASP smoke residual MCP exposure and remote acceptance repair

- Status: completed
- Operator: assistant
- Summary: Exposed `remote_collect_vasp_artifacts` through the `remote-cluster` router compatibility surface, added remote snapshot support to `vasp_acceptance_check`, and normalized `adsorption_relax`/adsorbate relax aliases to the adsorption family instead of throwing unsupported-family errors.
- Scope boundary: no real remote artifact collection, SSH mutation, Slurm submit/cancel, or artifact promotion was performed. Validation used local fixtures and router visibility checks only.
- Validation: focused three-test RED/GREEN matrix passed; adjacent MCP selector passed with 12 tests; Ruff and compileall passed.
- Process delta: slow point: smoke-only tool discovery found router exposure gaps that unit lists did not previously assert; repeated work: VASP remote compatibility entries should be tested in both domain and remote-cluster surfaces; reusable automation: second-wave expected tool test now includes the VASP collector under remote-cluster; proposed rule/script change: add compatibility aliases to router visibility tests whenever a tool is intended for agent safety-chain use; apply now: yes.

## TASK-0067 VASP remote acceptance auto-detect and artifact cleanup hardening

- Status: completed
- Operator: assistant
- Summary: Hardened the residual VASP remote path and artifact collection gaps by making `vasp_acceptance_check` reuse shared backend resolution, so POSIX `/home/...` workdirs auto-enter the remote snapshot path even when `backend` is omitted, and by changing `remote_collect_vasp_artifacts` to create a remote `mktemp` archive outside the calculation workdir and clean it after transfer.
- Scope boundary: no real remote artifact collection, SSH mutation, scheduler submit/cancel, artifact promotion, StateCenter write, or scientific acceptance was performed. Validation used local MCP fixtures, dry-run command construction, and router process tests.
- Validation: focused auto-remote acceptance and VASP collect dry-run tests passed with 2 tests; adjacent VASP/router selector passed with 13 tests; Ruff, compileall, and diff whitespace check passed.
- Process delta: slow point: prior smoke tested explicit `backend=remote` but not POSIX-path inference; repeated work: remote artifact helpers need dry-run assertions for where temporary files are written; reusable automation: VASP collector dry-run now asserts no fixed `chem_compute_artifacts.tgz` path under workdir; proposed rule/script change: every remote collector that archives files should expose a dry-run archive-location contract; apply now: yes.

## TASK-0068 research-backed VASP settings recommendation MCP

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using existing VASP MCP POSCAR parser, task-family matrix, backend resolver, and router loader; closure gate is developer-tool recommendation only; mock/dry-run debt is explicit because local fixture tests validate schema and deterministic recommendation behavior but do not promote scientific defaults or final input generation; allowed action mode was implementation_allowed for a read-only MCP capability.
- Summary: Added `vasp_recommend_task_settings`, a read-only VASP MCP tool that combines structure parsing, task family, system type, method-profile defaults, and official-documentation evidence refs into review-required Selective Dynamics, INCAR, and KPOINTS recommendations. The first slice covers slab/adsorbate relax recommendations and preserves remote-read support through the existing snapshot path.
- Scope boundary: the tool performs no file writes, POSCAR rewriting, input bundle materialization, job submission, remote mutation, product StateCenter write, C2 MethodDecision bypass, final-input approval, scientific acceptance, or claim release. All automatic structure-derived settings return `requires_user_review=true` and `can_apply_automatically=false`.
- Validation: focused RED/GREEN MCP tests passed with 2 tests; adjacent VASP/router selector passed with 9 tests; Ruff and compileall passed.
- Process delta: slow point: setting recommendation touches method semantics, so evidence/source boundaries must be explicit even for MCP tooling; repeated work: Selective Dynamics generation must distinguish recommendation from application; reusable automation: router and direct-server tests now assert the tool is discoverable and returns evidence refs/review boundaries; proposed rule/script change: future recommendation tools must include `evidence_refs`, `application_plan`, and `can_apply_automatically=false` until an apply tool has separate approval/provenance tests; apply now: yes.

## TASK-0069 unified research-backed engine recommendation router

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing compute MCP router, VASP recommendation tool, ARS source-access policy, and `chem_compute_lit` source route/quality gate; closure gate remains developer-tool recommendation only; mock/dry-run debt is explicit because tests validate local MCP contracts and caller-supplied evidence gating, not live literature retrieval, final MethodDecision, or input generation; allowed action mode was implementation_allowed for a read-only MCP router capability.
- Summary: Added `chem_compute_recommend_engine_settings`, a unified read-only router tool that emits provider-specific search plans for Codex web search, Firecrawl extraction, Crossref, OpenAlex, Semantic Scholar, official documentation, and OA routing; accepts `external_evidence_results`; gates those sources through existing literature source-quality logic; delegates VASP recommendations to `vasp_recommend_task_settings`; and blocks unsupported engines with a clear blocker instead of fabricating settings.
- Scope boundary: the tool does not invoke host web search from the MCP process, fetch live literature, write input files, submit jobs, mutate remote resources, create ResearchDecisionPackage/MethodDecision/ParameterDecisionSet, compile final engine inputs, promote artifacts, certify scientific acceptance, or release claims. Non-VASP engines currently receive search plans and evidence gates only until their owner tools implement recommendations.
- Validation: focused RED/GREEN router tests passed with 3 tests; adjacent router/VASP selector passed with 3 tests; Ruff and compileall passed.
- Process delta: slow point: MCP cannot directly call Codex-host search/tools, so the right contract must model search as an external evidence loop; repeated work: recommendation tools need source-quality gates and forbidden-output boundaries; reusable automation: router tests now assert search-plan providers, external evidence rejection, VASP delegation, and unsupported-engine blocking; proposed rule/script change: future engine recommenders should plug into the router by owning engine-specific delegate tools while preserving `external_evidence_results` and `can_apply_automatically=false`; apply now: yes.

## TASK-0071 Chem Compute MCP B-drive protocol Python wrapper hygiene

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing project MCP installer and Codex config surface; closure gate is local developer-tooling hygiene only; mock/dry-run debt is not capability promotion because validation covers local installer output and installed router cold-start, not scientific handler behavior.
- Summary: Updated the local Chem Compute MCP installer so generated `chem-*.ps1` wrappers prefer `CHEM_COMPUTE_PROTOCOL_PYTHON`, then the installed `-ProtocolPython` value, then the project `.venv` fallback. Reinstalled the local Codex router with `B:\Chem_Compute\.venv-main\Scripts\python.exe`, added a pre-commit uv wrapper that routes local hooks to the managed B-drive environment, and moved the stale project `.venv` out to `D:\SYSTEM\Desktop\tmp\chem_compute_workspace_cleanup_20260705\.venv_stale_pycharmpython_20260705`.
- Scope boundary: no `.codex\mcp` relocation, project MCP source relocation, real compute, SSH, Slurm, remote mutation, scientific handler change, product state write, artifact promotion, or scientific acceptance was performed.
- Validation: focused installer wrapper test passed with 1 test; installer selector passed with 4 tests; PowerShell parser/wrapper smoke passed; local installer sync reported 29 domain servers and 30 wrappers; installed router cold-start smoke listed 29 domain servers including `mlip`; wrapper-backed pre-commit passed.
- Process delta: slow point: direct wrappers, uv project environment discovery, and pre-commit hooks can drift independently when language environments move; repeated work: installer tests had hard-coded server counts after MLIP was added; reusable automation: wrapper tests now assert embedded protocol Python and environment override behavior, and local hooks use `tools/precommit_uv.ps1` to avoid stale project `.venv` discovery; proposed rule/script change: future MCP server additions should update installer count assertions or replace them with manifest-derived expectations; apply now: yes.

## TASK-0072 fast-start context and B-drive runtime routing

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed as developer-tooling/process work using the existing design KB, code-review-graph database, Serena workflow, and MCP installer; closure gate is faster task startup and environment routing only, with no product capability promotion.
- Summary: Added `tools/start_task_context.py`, updated execution docs to use design-tree vector retrieval plus code-review-graph and Serena before broad reading, moved active MCP/tooling Python defaults to `B:\Chem_Compute`, and changed design-tree maintenance guidance to tiered synchronization so ordinary slices do not refresh broad docs and indexes.
- Scope boundary: no product runtime dependency on the design tree or code graph, no scientific default change, no real compute, no remote mutation, no artifact promotion, and no claim eligibility change.
- Validation: B-drive fast-start script returned design index, queue, code graph, targets, and focused tests; design KB refresh/verify/query passed; installer selector passed with 4 tests; touched-file Ruff, compileall, diff check, and repository contract verification passed.
- Process delta: slow point: task startup previously mixed design lookup, project source discovery, and environment checks by hand; repeated work: D-drive Python defaults and broad design-tree refresh rules caused avoidable startup and maintenance overhead; reusable automation: `tools/start_task_context.py` gives one compact start gate; proposed rule/script change: use B-drive language environments and tiered design-tree synchronization by default; apply now: yes.

## TASK-0073 fast-start code navigation index auto-refresh

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed as developer-tooling work using existing `code-review-graph`, Serena CLI/cache, and the fast-start script; closure gate improves task startup freshness only and does not change product capability maturity.
- Summary: Updated `tools/start_task_context.py` so task startup runs code-review-graph incremental update by default, treats zero-indexed-file updates as a non-full-rebuild path, exposes optional watcher startup, and refreshes Serena target-file indexes for the current design task while keeping full Serena project indexing explicit.
- Scope boundary: no product runtime dependency, no scientific default change, no real compute, no remote mutation, no artifact promotion, and no pre-commit full-index hook was added.
- Validation: focused fast-start tests passed with 7 tests; Ruff passed for the touched script/test; compileall passed; real fast-start smoke returned `code_graph_update=updated_no_indexed_changes` and `serena=fresh`.

## TASK-0074 OSS reuse gate hardening

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing open-source reuse policy, PR template, OSS reuse ledger, fast-start script, and repository contract verifier; closure gate is process hardening only and does not change product capability maturity.
- Summary: Added an `oss_reuse_gate` to `tools/start_task_context.py` so non-trivial implementation context reports required official/OSS/current-library research scope, ledger path, existing task ledger status, and closeout blockers. Extended `tools/verify_repo_contracts.py` so policy, PR template, OSS ledger shape, fast-start gate markers, and Chinese-first user-facing reporting rules are enforced.
- Scope boundary: no product runtime dependency, no new external dependency, no web client inside product code, no scientific default change, no real compute, and no artifact promotion.
- Validation: focused fast-start tests passed with 11 tests; Ruff passed for touched script/verifier/test; compileall passed; repository contracts verified; diff check passed with line-ending normalization warnings only.

## TASK-0075 fast-start freshness and audit-task routing hardening

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed as developer-tooling/process work using the existing fast-start script, code-review-graph CLI, Serena cache checks, task registry, and OSS reuse gate; closure gate improves task startup interpretation and audit sequencing only.
- Summary: Updated `tools/start_task_context.py` so code graph metadata head matching is reported separately from graph-content freshness, zero-change incremental checks no longer imply a default full rebuild, and no-product-code audit tasks such as TASK-0055 are treated as process-only by the OSS reuse gate. Clarified TASK-0055 before TASK-0056 sequencing in `TASK_REGISTRY.md`.
- Scope boundary: no product runtime dependency, no scientific default change, no real compute, no remote mutation, no artifact promotion, no new external dependency, and no capability promotion.
- Validation: focused fast-start tests passed with 12 tests; real TASK-0055 fast-start smoke showed `content=checked_no_indexed_file_changes`, `full_rebuild_required=False`, and `closeout_blocker=False`; Ruff, compileall, repository contracts, and diff check passed.

## TASK-0055 dependency, closure, and promotion readiness audit

- Status: completed
- Operator: assistant
- Readiness note: process-only audit selected because `TASK_REGISTRY.md` made it the only ready blocker before `TASK-0056` queue resequencing and before downstream VASP preview work. Dependency gate passed for governance resequencing only; it does not make unit, fixture, dry-run, MCP, or developer-tool capabilities usable as promoted product dependencies.
- Summary: Marked `TASK-0055` completed, made `TASK-0056` ready, added a concise capability audit snapshot, and updated the task-admission dependency/closure gate records from `draft` to `experimental` / `candidate` planning upstreams. The audit preserves evidence ceilings: C2/core/knowledge/ops seeds remain unit/fixture-level candidates, older dry-run integrations cannot bypass the ResearchDecisionPackage gate, and MCP/recommendation/remote tools are developer-tool evidence only.
- Scope boundary: no product code, no new documentation file, no new dependency, no scientific default change, no real compute, no remote mutation, no artifact/provenance promotion, no StateCenter/TaskCenter persistence, no accepted claim, and no capability promotion.
- Validation: design-KB query returned relevant implementation-queue and closed-loop-distance guidance; real `TASK-0055` and `TASK-0056` fast-start smokes passed with `oss_reuse_gate.required=false`, `closeout_blocker=false`, code-graph content freshness checked, and Serena fresh; repository contracts passed; `git diff --check` passed with CRLF normalization warnings only for touched ledger files.
- Process delta: slow point: process-only task rows can lose OSS-gate routing if completion notes omit explicit `process-only` / no-product-code wording; repeated work: fast-start smokes are the quickest guard for task-row semantics after registry edits; reusable automation: existing fast-start gate already catches the drift; proposed rule/script change: keep process-only wording in completed audit/resequencing rows; apply now: yes.

## TASK-0056 closed-loop-distance queue resequencing

- Status: completed
- Operator: assistant
- Readiness note: process-only resequencing selected because current `TASK_REGISTRY.md` made `TASK-0056` the ready blocker before `TASK-0051`, and the `TASK-0055` capability snapshot shows C2/core/ops/knowledge/lit capabilities are still candidate fixture/unit upstreams.
- Summary: Marked `TASK-0056` completed, made `TASK-0076` the next ready mainline slice, and kept `TASK-0051` candidate behind the immediate ResearchDecisionPackage-gated TaskGraph to TaskCenter/StateCenter readiness gap. `TASK-0076` now states closure before/after, dominant risk, observable fixture acceptance path, and narrow validation commands.
- Scope boundary: no product code, no new documentation file, no dependency change, no scientific default change, no real compute, no remote command, no artifact/provenance promotion, no persistent StateCenter/TaskCenter service, no final input rendering, no claim release, and no capability promotion.
- Validation: `TEST-0446` records the initial `uv run` startup failure caused by a locked B-drive `rpds` binary, the `uv run --no-sync` / B-drive Python fallback, design-KB lexical query, final `TASK-0056` fast-start smoke, repository contract verification, and `git diff --check` with CRLF normalization warnings only.
- Process delta: slow point: queue resequencing still requires manually threading closure-level language through the task row, capability snapshot, and risk row; repeated work: every process-only queue update needs the same fast-start and repo-contract closeout; reusable automation: existing fast-start already verifies process-only OSS gate routing and current row visibility; proposed rule/script change: no new script until this repeats beyond the current audit/resequence pair; apply now: no.

## TASK-0076 ResearchDecisionPackage-gated local execution readiness package

- Status: completed
- Operator: assistant
- Readiness note: startup context selected the mainline capability slice because `TASK-0076` was the ready row and the closure gap was ResearchDecisionPackage/TaskGraph to TaskCenter/StateExplanation readiness, not audit, resequencing, or process hardening.
- Summary: Added `LocalExecutionReadinessPackageModel` and `build_local_execution_readiness_package` in `chem_compute_ops.task_center`, exported them from `chem_compute_ops`, and added RED/GREEN tests for admitted and blocked fixture paths plus forbidden-output absence. The builder aggregates ResearchDecisionPackage, CampaignSpec, WorkflowGraph, TaskCenter admission, StateExplanation, authorization, artifact/provenance expectation, evidence expectation, blocker, next-action, node-readiness, and qualification-ceiling refs into one inspectable L3 fixture-local readiness object.
- Scope boundary: no real compute, network provider call, SSH/SLURM mutation, persistent TaskCenter/StateCenter service, queue consumer, runner handle, remote submit receipt, final domain input, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `build_local_execution_readiness_package`; focused ops GREEN passed with 8 tests. Required ops/campaign slice, repository contracts, and diff check are recorded in `TEST_EVIDENCE`.
- Process delta: slow point: the B-drive Python environment lacked `pytest`, so validation used `uv run --no-sync --with pytest` to avoid project sync and the prior locked `rpds` cleanup path; repeated work: readiness boundaries must be asserted in both DTO forbidden fields and registry text; reusable automation: existing fast-start OSS gate caught the missing `TASK-0076` OSS ledger row; proposed rule/script change: no new script unless pytest availability in the managed B-drive runtime repeatedly blocks task validation; apply now: no.

## TASK-0077 TaskCenter readiness dry-run binding

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context selected a mainline campaign/ops slice because `TASK-0076` produced the fixture-local readiness package and `TASK-0051` made the dry-run receipt path visible, leaving the readiness package outside campaign evidence/CLI observability.
- Summary: Added optional `task_center_readiness` carrying to `CampaignDryRunSpec` and `CampaignDryRunReceipt`, mirrored a whitelisted readiness metadata subset into `EvidenceRecord.metadata["task_center_readiness"]`, and serialized the supplied readiness object in `build_campaign_dry_run_cli_payload`. Campaign consumes externally supplied readiness objects only; it does not duplicate TaskCenter admission logic or add an ops runtime dependency to production code.
- Scope boundary: no real compute, remote command, persistent TaskCenter/StateCenter service, queue consumer, runner dispatch, final input rendering, filesystem input write, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED/GREEN orchestration and CLI payload tests were recorded; affected campaign tests passed with 10 tests and touched-file Ruff passed before final closeout. Final campaign package, ops TaskCenter admission, repository contracts, diff check, and fast-start closeout are recorded in `TEST_EVIDENCE`.
- Process delta: slow point: bridging ops readiness into campaign without creating a package dependency required an external-object/whitelist contract; repeated work: readiness evidence boundaries must be synchronized across capability, component, interface, risk, OSS, and legacy ledgers; reusable automation: fast-start OSS reuse gate caught the missing `TASK-0077` ledger row; proposed rule/script change: no new script until another readiness-to-receipt bridge repeats this pattern; apply now: no.

## TASK-0080 VASP input preview dry-run observability binding

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer ready row after `TASK-0079`; the highest-value mainline slice was to connect the existing `VaspInputPreviewReceipt` to campaign dry-run observability without starting final input rendering, POTCAR selection, runner dispatch, or real compute.
- Summary: Added optional `vasp_input_preview` carrying to `CampaignDryRunSpec` and `CampaignDryRunReceipt`, mirrored a whitelisted preview metadata subset into `EvidenceRecord.metadata["vasp_input_preview"]`, and serialized the supplied preview receipt in `build_campaign_dry_run_cli_payload`. Campaign consumes externally supplied preview receipts only; it does not compile VASP inputs or import VASP rendering logic into orchestration.
- Scope boundary: no real compute, remote command, campaign-side VASP input compilation, filesystem input write, run-directory creation, POTCAR selection, runner dispatch, final input approval, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED/GREEN orchestration and CLI payload tests were recorded; affected campaign dry-run tests passed with 12 tests, campaign package tests passed with 44 tests, VASP input-preview tests passed with 8 tests, and touched-file Ruff passed before ledger closeout.
- Process delta: slow point: receipt observability bridges must keep two payload shapes synchronized, top-level full receipt serialization and evidence metadata whitelist; repeated work: every new externally supplied receipt needs registry/risk wording to prevent capability promotion by implication; reusable automation: existing fast-start closeout should catch missing OSS ledger entries for new task IDs; proposed rule/script change: no new script until a third receipt-to-campaign bridge repeats this pattern; apply now: no.

## TASK-0081 ResearchDecisionPackage VASP preview bridge

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer task row after `TASK-0080`; the highest-value mainline slice was to reduce the manual/string-ref gap between the C2 ResearchDecisionPackage/TaskGraph object chain and the existing VASP input-preview compiler, without advancing final rendering or runner dispatch.
- Summary: Added `chem_compute_campaign.vasp_preview_bridge` with `VaspPreviewBridgeRequest` and `compile_vasp_preview_from_research_decision`, exported the API from `chem_compute_campaign`, and added RED/GREEN tests for successful object-bound VASP preview compilation plus task-graph, approval, and method-ref mismatch blockers.
- Scope boundary: no real compute, remote command, final INCAR/KPOINTS/POSCAR/POTCAR rendering, filesystem input write, run-directory creation, POTCAR selection, persistent StateCenter/TaskCenter truth, dispatch approval, runner submission, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `chem_compute_campaign.vasp_preview_bridge`; focused bridge tests passed with 4 tests, campaign package tests passed with 48 tests, VASP preview/task-family tests passed with 12 tests, touched-file Ruff passed, repository contracts verified, diff check passed with a line-ending warning only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: `uv run --with pytest` hung during Windows trampoline execution after dependency resolution, so validation fell back to `work/pytest-target` plus `PYTHONPATH`; repeated work: this is the second VASP preview bridge task needing the same no-promotion registry/risk wording; reusable automation: a repo-local narrow test runner wrapper could standardize the B-drive Python + target pytest fallback if this repeats again; proposed rule/script change: no new script yet because the fallback is recorded and the prior successful `uvx` lint path still works; apply now: no.

## TASK-0082 TaskCenter-readiness-gated VASP preview bridge

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer task row after `TASK-0081`; the highest-value mainline slice was to connect the object-bound VASP preview bridge to the existing local TaskCenter readiness package, without starting persistent state, dispatch, final input rendering, POTCAR selection, or real compute.
- Summary: Added `VaspPreviewReadinessGateRequest` and `compile_vasp_preview_from_task_center_readiness`, exported the API from `chem_compute_campaign`, and added RED/GREEN tests for admitted readiness-gated preview compilation plus blocked-readiness and authorization-ref mismatch rejection.
- Scope boundary: no real compute, remote command, ops production import, duplicated TaskCenter admission logic, final INCAR/KPOINTS/POSCAR/POTCAR rendering, filesystem input write, run-directory creation, POTCAR selection, persistent StateCenter/TaskCenter truth, dispatch approval, runner submission, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `VaspPreviewReadinessGateRequest`; focused bridge tests passed with 7 tests, campaign package tests passed with 51 tests, ops/VASP related tests passed with 20 tests, touched-file Ruff passed after a small style/import repair, repository contracts verified, diff check passed with line-ending warnings only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: readiness-gating bridge tasks now repeat the same B-drive Python plus local `work/pytest-target` `PYTHONPATH` validation setup; repeated work: VASP preview tasks repeatedly need no-dispatch/no-final-input/no-promotion ledger wording; reusable automation: a tiny existing-script extension could print the tested `PYTHONPATH` for selected packages if this repeats again; proposed rule/script change: defer until one more package-slice needs the same fallback command construction; apply now: no.

## TASK-0083 readiness-gated VASP preview dry-run binding

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer row after `TASK-0082`; the selected mainline slice was to remove the manual precompile step between the readiness-gated VASP preview bridge and campaign dry-run evidence/CLI observability, without creating TaskCenter admissions or advancing final input rendering.
- Summary: Added optional `vasp_preview_readiness_gate` support to `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload`. Campaign now resolves an externally supplied `VaspPreviewReadinessGateRequest` through the existing bridge, carries the matching readiness object, exposes the compiled VASP preview receipt in evidence metadata and CLI payloads, and rejects campaign mismatch or ambiguous precompiled preview inputs.
- Scope boundary: no real compute, remote command, ops production import, duplicated TaskCenter admission logic, TaskCenter admission creation, final INCAR/KPOINTS/POSCAR/POTCAR rendering, filesystem input write, run-directory creation, POTCAR selection, persistent StateCenter/TaskCenter truth, dispatch approval, runner submission, artifact/provenance store write, evidence-ledger write from production code, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `vasp_preview_readiness_gate` support, second RED failed on missing mismatch/ambiguity rejection, focused bridge/dry-run tests passed with 11 tests, affected dry-run/CLI tests passed with 12 tests, campaign package tests passed with 55 tests, ops/VASP related tests passed with 20 tests, touched-file Ruff passed after import sorting, repository contracts verified, diff check passed with a line-ending warning only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: adding a combined bridge-to-receipt path required synchronizing capability, component, interface, risk, OSS, task, PR, and test ledgers; repeated work: this is the third VASP preview observability slice needing the same no-final-input/no-dispatch/no-promotion wording; reusable automation: a future small ledger-update checklist could be useful if another preview-to-campaign bridge repeats this pattern; proposed rule/script change: no script now because the current registry updates were still task-specific; apply now: no.

## TASK-0084 no-op runner admission preview receipt

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context after `TASK-0083` found no newer ready mainline row; design KB and capability registry pointed to runner admission, authorization enforcement, and artifact/evidence persistence as the next closure gaps. The selected slice was a local no-submit runner admission preview because it reuses existing no-op gates and creates an explicit boundary before any real dispatch work.
- Summary: Added `NoOpRunnerAdmissionPreview` and `preview_no_op_runner_admission` to core, included the preview on `NoOpRunReceipt`, made `execute_authorized_no_op_run` stop before handle creation when admission blockers exist, and exposed the preview as `runner_admission` in campaign/CLI dry-run payloads while keeping existing `runner_gates`.
- Scope boundary: no real compute, remote command, SSH/SLURM, real runner adapter, dispatch approval, persistent authorization/TaskCenter/StateCenter write, artifact/provenance store write, evidence-ledger write from production code, final input rendering, filesystem input write, run-directory creation, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `preview_no_op_runner_admission`; focused RED/GREEN tests passed with 5 tests, affected core/campaign/CLI tests passed with 16 tests, campaign package tests passed with 55 tests, focused core contract/no-op tests passed with 6 tests, non-MCP core tests passed with 75 tests, touched-file Ruff passed after import sorting, repository contracts verified, diff check passed with line-ending warnings only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`. Full core tests were attempted and failed because direct B-drive Python could not import the MCP SDK (`ModuleNotFoundError: No module named 'mcp'`) for `test_project_mcp_servers.py`; this was recorded as an extended environment failure, not a runner-flow failure. Code graph explicit changed-file analysis marked the runner flow high impact and identified `execute_authorized_no_op_run` as affected.
- Process delta: slow point: code graph auto-diff still misses changed files because graph metadata lags HEAD, so explicit `changed_files` was required; repeated work: B-drive Python plus local `work/pytest-target` `PYTHONPATH` remains the reliable pytest route; reusable automation: a helper that emits the standard PYTHONPATH for touched packages would reduce command noise; proposed rule/script change: defer until another cross-package test run repeats this pattern; apply now: no.

## TASK-0085 local execution evidence package preview

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context after `TASK-0084` found no newer ready row and reported the OSS reuse gate as required until `OSS_REUSE_LEDGER.md` was updated. The selected mainline slice was a no-write local evidence package preview because it shortens the ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> runner admission -> evidence package observable chain without starting artifact/provenance/evidence persistence.
- Summary: Extended `DryRunEvidencePacket` and `build_dry_run_evidence_packet` with local context refs/metadata, exported the builder from core, built `CampaignDryRunReceipt.local_evidence_package` from existing no-op run artifact/provenance refs plus runner admission/parser replay/readiness/VASP preview context, and serialized `local_evidence_package` in the campaign CLI payload with packet/evidence/artifact/provenance/context refs, boundary flags, and limitations.
- Scope boundary: no real compute, remote command, SSH/SLURM, real runner adapter, persistent TaskCenter/StateCenter truth, artifact/provenance store write, evidence-ledger write from production code, final input rendering, filesystem input write, run-directory creation, dispatch approval, claim release, scientific conclusion, final success, or capability promotion.
- Validation: direct B-drive pytest initially failed because `B:\Chem_Compute\.venv-main\Scripts\python.exe` lacked pytest; validation used local `work\pytest-target` with package `src` paths on `PYTHONPATH`. RED first failed on missing `context_refs` support and missing `local_evidence_package` payload. Fresh focused tests passed with 4 tests, affected core/campaign tests passed with 16 tests, campaign package tests passed with 55 tests, touched-file Ruff passed after sorting core `__all__`, repository contracts verified, diff check exited 0 with line-ending warnings only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: the same B-drive Python plus local `work\pytest-target` setup is now repeated across cross-package slices; repeated work: evidence-package observability needs synchronized task/capability/component/interface/risk/OSS/test/PR wording to prevent accidental promotion; reusable automation: a small existing-script helper that prints the package `PYTHONPATH` for a task would reduce command noise; proposed rule/script change: defer until one more cross-package validation slice repeats this exact fallback; apply now: no.

## TASK-0095 VASP preflight runner-admission consistency gate

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context reported a clean HEAD, healthy design index, code graph content checked with metadata lag, and Serena fresh. The selected mainline slice was to connect the already visible VASP final-input/materialization preflight and local no-op runner admission paths with an evidence-visible consistency gate, rather than starting real execution, broad audit, or queue resequencing.
- Summary: Campaign dry-run now builds a `GateResult`-shaped preflight-to-runner admission gate whenever a VASP final-input/materialization preflight is present, records it in evidence metadata and local evidence context, and serializes it in the CLI payload. Mismatched preflight and runner-admission task refs are explicitly blocked with no-dispatch and no-materialization flags.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, POTCAR selection/content rendering, final input approval, runner dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance store write, evidence-ledger write from production code, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing evidence metadata for the gate and on missing CLI top-level gate payload. The focused campaign mismatch test, focused CLI payload test, and affected campaign dry-run/CLI test files passed with 21 tests. Additional closeout checks are recorded in `TEST_EVIDENCE`.
- Process delta: slow point: synchronizing capability/component/interface/risk/OSS/task/test ledgers remains more time-consuming than the code change; repeated work: VASP preview-to-campaign slices repeatedly need the same no-final-input/no-dispatch/no-promotion language; reusable automation: existing ledger/closeout helpers help, but the content remains task-specific; proposed rule/script change: no new script this round; apply now: no.

## TASK-0096 readiness-gated VASP preview task-ref alignment

- Status: completed after focused validation
- Operator: assistant
- Readiness note: fast-start context reported a clean HEAD, healthy design index, and no active half-finished work. The selected mainline slice was to align readiness-gated VASP preview task refs with the validated domain TaskGraph node before the downstream VASP preflight/runner-admission consistency gate.
- Summary: `compile_vasp_preview_from_task_center_readiness` now copies the existing bridge request with `request_id` set to the validated domain TaskGraph node ID before delegating to the existing VASP preview compiler. Campaign dry-run coverage proves the resulting VASP preflight and local runner admission can pass the consistency gate when the campaign task uses that domain node ID.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, POTCAR selection/content rendering, final input approval, runner dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance store write, evidence-ledger write from production code, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed because readiness-gated preview receipts kept `vasp-input-preview.adsorption.bridge` instead of `domain_task_plan` as `request_id`. The focused bridge test then passed, the campaign dry-run aligned preflight/runner gate test passed, the affected campaign bridge/dry-run files passed with 22 tests, and touched-file Ruff passed.
- Process delta: slow point: the focused bridge test selector had long startup/flush latency on this Windows run; repeated work: VASP mainline slices repeatedly synchronize TaskGraph/readiness/preflight/runner boundary language; reusable automation: current focused test wrapper is sufficient; proposed rule/script change: no; apply now: no.

## TASK-0097 authorization ticket to ComputeAuthorization bridge

- Status: completed after focused validation
- Operator: assistant
- Readiness note: fast-start context reported a clean HEAD and no active half-finished work. The selected mainline slice was to close the local DTO gap between issued authorization tickets and the `ComputeAuthorization` object consumed by no-op runner and VASP materialization preflight paths.
- Summary: Core authorization now exposes `build_compute_authorization_from_ticket`, a pure helper that maps an issued authorization ticket into `ComputeAuthorization` while preserving ticket ID, command scope, runner profiles, bounded resource limits, expiry, and stop conditions.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, runner handle, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `build_compute_authorization_from_ticket` import. The focused bridge test passed, affected core authorization/no-op runner tests passed with 10 tests, and touched-file Ruff passed.
- Process delta: slow point: focused core test selectors had long startup/flush latency; repeated work: authorization boundary wording repeats across runner/preflight slices; reusable automation: current focused test wrapper is sufficient; proposed rule/script change: no; apply now: no.

## TASK-0099 authorization ticket backed no-op runner admission

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context reported a dirty tree from a parallel MCP structure task; those files were left unowned. The selected mainline slice was to remove the remaining caller-side conversion step between issued authorization tickets and local no-op runner admission.
- Summary: Core no-op runner now exposes ticket-backed admission preview and no-op execution helpers. They reuse `build_compute_authorization_from_ticket` and then delegate to the existing no-op runner admission and execution gates, with package-level exports added for the helper surface.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing ticket-backed no-op runner helper imports; RED export test then failed on missing package-level exports. The focused ticket-backed runner test passed, the package export test passed, affected core authorization/no-op runner tests passed with 12 tests, and touched-file Ruff passed.
- Process delta: slow point: focused test wrapper startup/flush latency remained high on Windows; repeated work: parallel task ledger edits require careful selective staging; reusable automation: current focused test wrapper is sufficient, but patch-staging discipline matters when shared ledgers are dirty; proposed rule/script change: no; apply now: no.

## TASK-0100 campaign dry-run authorization ticket admission

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context found an unrelated completed-but-uncommitted MCP structure provider slice in the worktree; those files were left unowned. The selected mainline slice was to remove the remaining caller-side `ComputeAuthorization` construction step from campaign dry-run admission.
- Summary: `CampaignDryRunSpec` now accepts a runner authorization ticket plus explicit operator and purpose. `orchestrate_campaign_dry_run` accepts either the existing `ComputeAuthorization` argument or the spec ticket, rejects both/neither, and delegates ticket-backed admission to the core no-op runner helper.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed because `CampaignDryRunSpec` did not accept `runner_authorization_ticket`. The focused ticket-backed campaign dry-run test passed, the affected campaign dry-run test file passed with 11 tests, and touched-file Ruff passed.
- Process delta: slow point: focused test wrapper startup/flush latency remained high on Windows; repeated work: shared ledgers still require selective staging around the parallel MCP slice; reusable automation: no new automation this round; proposed rule/script change: no; apply now: no.

## TASK-0098 structure source provider catalog MCP dry-run

- Status: completed after local MCP and fixture validation
- Operator: assistant
- Readiness note: startup context found unrelated authorization/no-op runner edits by other agents, so this slice avoided those files and scoped edits to `chem-structure` MCP, MCP tests, README, and execution ledgers. The selected L2 slice was the structure source front door because it reduces the path where source-free structures could be treated as engine-ready.
- Summary: `chem-structure` now exposes a governed provider catalog and source-record dry-run/fixture replay for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. The tools return source metadata, license/auth notes, secret environment-variable names/existence only, missing-required-secret blockers, fixture `sha256:` hashes, source-quality ceilings, and conversion-readiness blockers.
- Selected reuse path: official provider/API documentation and existing `SOURCE_REGISTRY.md` rows supply provider identity; legacy OPTIMADE-first fetchers were inspected as behavior reference only; no legacy imports, live provider calls, or new dependencies were added.
- Scope boundary: no live provider retrieval, no source artifact persistence, no canonical structure creation, no conversion receipt persistence, no lineage gate, no engine preflight pass, no final input approval, no real compute, no remote mutation, no secret value exposure, no claim release, and no capability promotion.
- Validation: RED first failed because `structure_provider_catalog` and `structure_resolve_source_record` did not exist. Direct behavior smoke passed for catalog coverage, missing Materials Project API-key blocking, COD fixture replay hash, and optional JARVIS contact-email redaction. A lightweight `chem-structure` MCP `tools/list` smoke found both new tools. Ruff, `compileall tools\mcp`, and repo contracts passed after implementation.
- Process delta: slow point: the large MCP pytest file and fourth-wave selector can hang when multiple MCP/pytest subprocesses run concurrently on Windows; repeated work: source/front-door slices need the same source-ceiling and secret-redaction language; reusable automation: a small structure-only MCP smoke helper would avoid broad fourth-wave startup during focused MCP work; proposed rule/script change: defer until this repeats in another MCP slice; apply now: no.

## TASK-0102 CLI campaign dry-run authorization ticket admission

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context found unrelated MCP/live-provider and split-test work in the worktree, including `TASK-0101`; those files and ledger rows were left unowned. The selected mainline slice was to remove the remaining caller-side `ComputeAuthorization` construction step from CLI dry-run payload construction.
- Summary: `build_campaign_dry_run_cli_payload` now accepts a runner authorization ticket plus explicit operator and purpose, passes those values into `CampaignDryRunSpec`, and omits the default local `ComputeAuthorization` when a ticket is supplied so the existing campaign/core ticket-backed no-op path is used.
- Selected reuse path: reused the existing campaign dry-run ticket path and core ticket-backed no-op runner helper. Mature authorization policy frameworks were checked but not adopted because this slice only wires an already-issued internal ticket into existing local dry-run gates.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed because `build_campaign_dry_run_cli_payload` did not accept `runner_authorization_ticket`; a second focused run exposed that the run authorization already lives under `run.registry_entry.authorization_id`. The focused ticket-backed CLI dry-run test passed, the affected CLI dry-run vertical slice test file passed with 12 tests, and touched-file Ruff passed.
- Process delta: slow point: shared ledgers now had a parallel `TASK-0101`, so task-number and selective-staging checks took extra time; repeated work: ticket-backed admission slices need the same no-store/no-dispatch/no-promotion boundary language; reusable automation: no new automation this round; proposed rule/script change: no; apply now: no.

## TASK-0101 structure source provider live metadata adapters

- Status: completed after live provider and MCP validation
- Operator: assistant
- Readiness note: the user clarified that final success requires live providers, not COD-only or dry-run success. The split MCP tests were already landed, so this slice promoted the `chem-structure` source-record path from fixture/dry-run metadata to bounded live provider metadata while keeping source artifact, canonicalization, conversion receipt, engine handoff, and claim boundaries blocked.
- Summary: `structure_resolve_source_record` now supports `mode=live` for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. Live adapters use the managed Materials Project `mp-api` client when available, standard-library HTTPS with `certifi` fallback for public endpoints, optional NOMAD bearer authorization from environment variables, bounded response hashing, and a redacted `live_request` block.
- Selected reuse path: official provider APIs/protocols were selected over legacy fetcher architecture. The old OPTIMADE-first fetchers remain behavior-boundary references only; no legacy import or copied implementation was added. No new dependency was added because `mp-api` and `certifi` are already available in the managed runtime and public providers can be reached with the standard library.
- Scope boundary: live provider metadata and bounded hashes only; no raw provider payload preview, no source artifact persistence, no canonical structure creation, no conversion receipt persistence, no lineage gate, no engine preflight pass, no final input approval, no remote mutation, no real compute, no secret value exposure, no claim release, and no capability promotion.
- Validation: focused split structure provider tests passed with 5 tests. A direct live-provider script loaded only presence-checked Materials Project and NOMAD secrets from environment variables, called all ten providers, and all returned `live_retrieved` with response status 200, raw hashes present, and no serialized secret leakage. Structure-only MCP JSON-RPC smoke initialized `--server structure`, listed 32 tools, called `structure_provider_catalog`, and called COD live source resolution through `tools/call` with `live_retrieved`. Ruff on `tools\mcp\servers\structure.py` and `compileall tools\mcp` passed. A broader MP live MCP smoke timed out at the stdio driver layer, but the direct live function call already validated MP via `materials_project_mp_api`.
- Process delta: slow point: ad hoc live-provider smoke scripts are verbose and easy to repeat; repeated work: MCP source-provider slices now need the same secret-redaction and source-ceiling assertions; reusable automation: a small checked-in MCP/live-provider smoke helper would reduce future manual scripting; proposed rule/script change: defer until another live-provider slice repeats this; apply now: no.

## TASK-0103 MCP structure package handoff gate for VASP safe-submit

- Status: completed after focused MCP validation and installed-wrapper smoke
- Operator: assistant
- Readiness note: the user objective required moving MCP toward a real structure-to-submit closure rather than dry-run-only tooling. The selected slice closed one bypass path: source/provider metadata can now be packaged into bounded structure handoff refs, slab generation fails closed instead of writing a fake slab, and VASP safe-submit blocks structure-sensitive submissions without those refs.
- Summary: `chem-structure` now exposes `structure_prepare_canonical_package`, producing source artifact, canonical object, conversion receipt, lineage, and task-family structure gate refs from a POSCAR plus source record. `structure_build_slab` no longer writes fallback slab candidates after ASE failure. `submit_canonical_vasp_task` now accepts structure handoff refs and blocks adsorption/slab/surface/interface/defect/NEB/AIMD submissions when refs or a passing structure gate are missing.
- Selected reuse path: reused the existing MCP framework, current POSCAR parser, source-record outputs, task-family preflight dispatcher, and VASP submit preflight. Official pymatgen/ASE slab/canonicalization references remain the preferred future production path; no dependency or legacy import was added in this bounded MCP gate slice.
- Scope boundary: no product source artifact store, authoritative canonical structure persistence, conversion receipt persistence, final VASP input approval, POTCAR content handling, SSH/SLURM or real compute, remote mutation, accepted claim, scientific conclusion, or capability promotion.
- Validation: RED first failed because `structure_prepare_canonical_package` did not exist, slab failure returned `planned`, and VASP submit lacked an explicit structure package blocker. GREEN focused tests passed for structure package output, fail-closed slab behavior, missing structure package blocking, fixture submit with refs, and MCP catalog listing. Ruff, `compileall tools\mcp`, repo contracts, local MCP installer sync, and installed `chem-structure-mcp` cold-start `tools/list` plus target tool call passed.
- Process delta: slow point: Windows MCP subprocess tests take several minutes and wrapper smoke scripting is still manual; repeated work: MCP source/runtime slices need installed-wrapper smoke after `tools/mcp` edits; reusable automation: a checked-in installed-wrapper smoke helper for one server/tool would reduce manual scripting; proposed rule/script change: defer until another MCP runtime slice repeats this exact smoke pattern; apply now: no.

## TASK-0104 VASP safe-submit C2/manual decision-source gate

- Status: completed after focused submit validation and installed-wrapper smoke
- Operator: assistant
- Readiness note: the objective calls out that MCP safe-submit must not bypass the research decision chain. The selected slice closed the next direct bypass after structure package gating: final-ish VASP submission now requires complete C2 decision refs or an explicit manual reproduction contract before scheduler submission can proceed.
- Summary: `submit_canonical_vasp_task` and its remote alias now accept ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet refs plus manual reproduction contract fields. Submit preflight emits a `decision_source` gate, blocks missing/invalid decision sources with `decision_source_missing`, allows complete C2 refs, allows explicit manual reproduction only with user/source parameter refs, qualification ceiling, and forbidden auto-upgrade, and writes the selected decision source into submit provenance.
- Selected reuse path: reused existing MCP schema/preflight/authorization/provenance patterns and current C2 ref names; no new dependency, framework, or legacy import was added.
- Scope boundary: no C2 object construction, persistent ref resolution, final VASP input approval, POTCAR content handling, SSH/SLURM or real compute, remote mutation, accepted claim, scientific conclusion, or capability promotion.
- Validation: RED first showed missing decision-source submissions still reached fixture submission. GREEN submit focused tests passed for missing decision-source blocking, complete C2 refs, manual reproduction contract, authorization blocking, structure package blocking, provenance writing, failed input preflight, family preflight failure, and resource policy. Ruff, `compileall tools\mcp`, repo contracts, local MCP installer sync, and installed `chem-vasp-mcp` cold-start schema/tool call smoke passed.
- Process delta: slow point: ad hoc MCP wrapper smoke scripts are verbose and easy to get wrong on Windows JSON-RPC; repeated work: multiple MCP slices now need the same installed-wrapper smoke shape; reusable automation: a checked-in generic MCP JSON-RPC smoke helper would remove repeated quoting and response-ID handling; proposed rule/script change: add only after one more MCP runtime slice repeats this need; apply now: no.

## TASK-0105 VASP safe-submit input-bundle/materialization-preflight gate

- Status: completed after focused submit validation
- Operator: assistant
- Readiness note: the objective requires the MCP submit path to move closer to the real structure/input/authorization chain. The selected slice closed the next direct bypass after structure and C2/manual gates: a submit request can no longer proceed with only directory files plus earlier refs when it lacks bounded input bundle/materialization preflight refs.
- Summary: `submit_canonical_vasp_task` and its remote alias now accept input bundle, manifest, input-bundle gate, final-input materialization preflight, and materialization authorization preview refs. Submit preflight emits an `input_bundle` gate, blocks missing/non-passing input bundle handoffs with `input_bundle_gate_missing`, and records the gate in submit provenance.
- Selected reuse path: reused existing MCP schema/preflight/provenance patterns and current no-write VASP input-bundle/materialization-preflight contract names. Official VASP, pymatgen, ASE, custodian, and AiiDA-style workflow/provenance references remain behavior context only; no new dependency, final input compiler, workflow engine, or legacy import was added.
- Scope boundary: no persistent ref resolution, final VASP input approval, POTCAR selection/content rendering, filesystem materialization, SSH/SLURM or real compute, remote mutation, accepted claim, scientific conclusion, or capability promotion.
- Validation: RED first showed a complete fixture submit with C2 refs and structure refs still returned `submitted` when input bundle/materialization preflight refs were absent. GREEN focused tests passed for missing input-bundle blocking, complete C2 refs, manual reproduction contract, authorization blocking, structure package blocking, decision-source blocking, provenance writing, failed input preflight, family preflight failure, and resource policy. Ruff, `compileall tools\mcp`, repo contracts, local MCP installer sync, task-context closeout, and installed `chem-vasp-mcp` cold-start schema/tool call smoke passed.
- Process delta: slow point: MCP submit regression selectors are slow because each case starts JSON-RPC subprocesses; repeated work: installed-wrapper smoke still requires manual JSON-RPC scripting; reusable automation: the generic MCP wrapper smoke helper is now clearly repeated across structure/VASP slices; proposed rule/script change: add a small helper in a future process slice after this capability commit; apply now: no.

## TASK-0106 MCP forced-closure checkpoint batch for VASP/Gaussian/MD/structure boundaries

- Status: completed after focused MCP boundary validation
- Operator: assistant
- Readiness note: the user explicitly asked to stop field-level small slices and move MCP toward a real-compute-ready forced closure. Startup context ran the incremental code-review-graph update; it reported `updated_no_indexed_changes` with metadata still behind HEAD but no indexed-file changes requiring a full rebuild. The selected batch closed four direct bypass classes without adding dependencies or real compute.
- Summary: VASP family acceptance now blocks parser/postprocess success unless result-qualification refs bind the output to structure package, input bundle, method profile, reference state, convergence gate, and evidence packet refs with a passing convergence gate. Gaussian submit-ready paths now require canonical molecule and charge/spin readiness refs. MD analysis tools now require topology, force-field, method-profile, and sampling refs, while MD engine/probe payloads expose non-promotable evidence ceilings. Structure adsorption/interface/defect builders now emit builder receipts, lineage, fingerprints, selection policies, and no-promotion boundaries for generated candidates.
- Selected reuse path: reused existing MCP server patterns, VASP/Gaussian/MD boundary helpers, POSCAR fixture parsing, and current structure handoff contracts. ASE/pymatgen/MDAnalysis/MDTraj/cclib remain preferred production adapter candidates where deeper semantics are needed, but this batch only adds forced gates and receipts around existing behavior. `D:\SYSTEM\Desktop\VASPilot-main` was treated as user-authorized behavior reference only; no legacy code or legacy imports were copied.
- Scope boundary: no VASP/Gaussian/MD real run, SSH, SLURM, remote mutation, final input approval, POTCAR content handling, persistent source/canonical/ref/evidence stores, reference-state computation, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Validation: RED first failed because structure builders lacked `selection_policy` and candidate receipt/lineage fields. The structure RED/GREEN test passed with 1 test, structure boundary tests passed with 2 tests, VASP acceptance focused tests passed with 2 tests, Gaussian submit-ready focused test passed with 1 test, and MD focused tests passed with 3 tests. A broad combined focused selector was stopped after excessive runtime and is not used as pass/fail evidence.
- Process delta: slow point: Windows MCP/pytest subprocess startup can take five minutes per domain and broad mixed selectors can stall without early output; repeated work: MCP server edits repeatedly need installed-wrapper smoke and boundary-ledger wording; reusable automation: a small checked-in MCP smoke helper and domain-split focused-test recipe would speed future batches; proposed rule/script change: defer until closeout after installer smoke; apply now: no.

## TASK-0107 MCP source-artifact and submit-gate verification checkpoint

- Status: completed after focused structure/VASP MCP validation
- Operator: assistant
- Readiness note: the previous MCP forced-closure batch closed several boundary bypasses but did not make the MCP terminal objective complete. This batch targets the next source-to-submit gap: source records can now produce a bounded local source artifact snapshot for handoff, and VASP submit no longer trusts bare structure-package ref strings.
- Summary: `chem-structure` can explicitly write a local source artifact snapshot from fixture/live source content and return snapshot path/hash/ref metadata. `structure_prepare_canonical_package` can consume that source artifact snapshot without a separate loose `structure_path`, and the package now includes a compact handoff manifest. `submit_canonical_vasp_task` verifies supplied structure refs against a structure package summary and blocks unverified refs before scheduler submission.
- Selected reuse path: reused existing MCP source-record, POSCAR parsing, structure package, and VASP submit preflight helpers. Official pymatgen/ASE APIs remain future production adapter candidates for richer CIF/POSCAR canonicalization; no dependency or legacy import was added.
- Scope boundary: no product artifact store, persistent canonical structure store, persistent ref resolver, final input approval, POTCAR content handling, SSH/SLURM or real compute, remote mutation, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Validation: RED first showed source records lacked `source_artifact` snapshot output and bare structure refs still reached VASP fixture submission. GREEN focused selector passed 7 tests covering source snapshot -> canonical package, existing structure package output, bare-ref blocking, decision-source blocking, C2/manual fixture submit paths, and provenance writing. Ruff, `compileall tools\mcp`, repo contracts, diff check, local MCP installer sync, installed runtime marker check, and task-context closeout passed. Router JSON-RPC smoke was attempted but failed at wrapper stdout JSON parsing, so it is not counted as pass evidence.
- Process delta: slow point: VASP MCP subprocess tests still take 1-8 minutes for small selectors; repeated work: installed wrapper smoke remains fragile with ad hoc stdio drivers; reusable automation: the repeated wrapper-smoke pain now justifies a checked-in JSON-RPC smoke helper; proposed rule/script change: add a small helper in the next process-enabler slice before more MCP runtime batches; apply now: no.

## TASK-0108 MCP VASP input-bundle/POTCAR submit-handoff checkpoint

- Status: completed after focused VASP MCP validation
- Operator: assistant
- Readiness note: TASK-0107 closed the structure-package bare-ref bypass, but the submit path still trusted input-bundle/materialization refs without checking the actual input file summary or POTCAR safety boundary. This batch replaces that weak edge with a local machine-checkable handoff while explicitly avoiding final input approval or real compute.
- Summary: `vasp_input_bundle_compile` now emits a `submit_handoff` with input-bundle refs, file hashes/sizes, materialization preflight refs, and a redacted POTCAR order/hash/size summary. `submit_canonical_vasp_task` verifies that summary against the current local workdir and blocks bare input-bundle refs, file hash/size mismatches, POTCAR order mismatches, POTCAR content previews, non-redacted POTCAR summaries, and false final-input/materialization permission claims.
- Selected reuse path: reused existing VASP MCP input validation, POSCAR/POTCAR order parser, submit preflight, and provenance patterns. Official VASP Wiki input/POTCAR behavior and pymatgen VASP I/O remain production adapter references; no dependency, external code, or legacy import was added.
- Scope boundary: no final VASP input approval, no POTCAR content output, no licensed potential copying beyond existing local fixture files, no persistent input bundle/ref store, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed `vasp_input_bundle_compile` lacked `submit_handoff`, submit accepted bare input-bundle refs, and submit did not block a POTCAR content preview in the summary. GREEN selectors passed the compile handoff test, compile handoff -> submit test, missing-summary blocker, POTCAR-content blocker, complete C2 submit, manual reproduction submit, and provenance-writing submit paths. Closeout Ruff/compileall/repo-contracts/installer evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: MCP submit tests still spend most time in subprocess startup and multi-tool call JSON-RPC; repeated work: every VASP MCP batch now needs source marker checks after install; reusable automation: a checked-in installed-wrapper JSON-RPC smoke helper remains the highest leverage follow-up; proposed rule/script change: add that helper before another MCP runtime-heavy batch; apply now: no.

## TASK-0109 MCP CIF source artifact to canonical/domain-readiness checkpoint

- Status: completed after focused structure MCP validation
- Operator: assistant
- Readiness note: TASK-0107 could move POSCAR snapshots into a bounded structure package, but COD-style CIF source snapshots still failed by being parsed as POSCAR. This checkpoint replaces that broken edge with real CIF-to-POSCAR canonicalization through the managed scientific Python runtime while keeping the result a local MCP handoff only.
- Summary: `structure_prepare_canonical_package` now detects source snapshot format, converts CIF source artifacts into canonical POSCAR handoffs with `pymatgen`, records the conversion backend/rule/hash, and emits a domain-readiness aggregate that binds source snapshot quality, canonicalization, conversion receipt, lineage, and task-family structure gate status. Missing source snapshot paths now block the package even when a loose structure path is supplied.
- Selected reuse path: selected maintained `pymatgen` CIF/VASP I/O from the existing managed runtime for real structure conversion. Reused existing MCP source-record snapshots, POSCAR parser, task-family preflight, and handoff package contracts. No external code was copied, no new dependency was added, and `D:\SYSTEM\Desktop\VASPilot-main` was not inspected for this checkpoint.
- Scope boundary: no product source artifact store, no long-term official file registry, no authoritative canonical structure persistence, no conversion receipt persistence, no final VASP input approval, no POTCAR content handling, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed a CIF source artifact was parsed as POSCAR and failed before canonical packaging. GREEN checks passed the new CIF canonicalization/domain-readiness test, the adjacent POSCAR snapshot canonicalization test, direct CIF and POSCAR function-level smokes, the missing-source-snapshot blocker smoke, Ruff on touched files, `py_compile` for the structure MCP server, `compileall tools\mcp\servers`, and repository contracts. Installer and installed-runtime checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: structure pytest with `pymatgen` imports took 3-4 minutes for two small tests; repeated work: MCP runtime batches still need installed-copy marker checks and boundary wording; reusable automation: a generic installed MCP smoke helper remains the repeated bottleneck; proposed rule/script change: add helper in a dedicated process-enabler task before another MCP runtime-heavy batch; apply now: no.

## TASK-0110 MCP multi-engine submit/readiness bypass hardening batch

- Status: completed after focused MD/Gaussian MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: the user asked to stop one-format-at-a-time progress and close direct compute-entry bypasses in batches. This batch targets one risk class across two engines: MD execution-style use without a defined system, and Gaussian submit readiness without a molecule source.
- Summary: `md_system_preflight` now blocks MD execution-style use unless system asset, topology, coordinates, force-field, simulation box, and backend-profile refs are present; even after those refs pass, trajectory readiness remains blocked until a trajectory ref exists. Gaussian submit readiness now accepts either a canonical molecule ref or a complete manual molecule source contract, always requires charge/spin readiness, propagates missing molecule-source blockers to submit-ready output, and keeps manual-source evidence non-promotable.
- Selected reuse path: reused existing MCP server/tool patterns, boundary payloads, Gaussian authorization and submit-ready helpers, MD boundary payload helpers, and existing charge/spin readiness concepts. OpenMM, GROMACS, MDAnalysis, MDTraj, and cclib remain production adapter/parser/analysis candidates, but this batch did not add dependencies because it only hardens pre-submit ref gates and no scientific engine behavior was implemented.
- Scope boundary: no long-term product artifact store, no authoritative MD system store, no canonical molecule store, no final input approval, no SSH/SLURM or real compute, no remote mutation, no trajectory generation, no force-field science validation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed `md_system_preflight` was missing and Gaussian missing-source readiness returned only the older generic blocker. GREEN focused tests passed for MD missing/full-ref system readiness, MD existing boundary regressions, Gaussian missing manual source blocking, complete manual molecule source contract, canonical molecule precedence over invalid manual contract, and the existing missing canonical/charge-spin blocker. Ruff, `py_compile`, `compileall tools\mcp\servers`, repository contracts, diff check, local MCP installer sync, and installed router calls for MD and Gaussian passed. The installed Gaussian router smoke used `dry_run=true`; it planned no scheduler submission and preserved `can_promote_to_claim_evidence=false`.
- Process delta: slow point: MD/Gaussian MCP subprocess tests still take minutes even for small selectors; repeated work: installed router smoke now succeeds reliably through the `chem_compute_call_tool` MCP router and should replace ad hoc JSON-RPC scripts where possible; reusable automation: a checked-in smoke helper can still reduce fixture setup, but the router already removed the worst wrapper parsing failure; proposed rule/script change: defer until another MCP runtime batch repeats the same temporary fixture setup; apply now: no.

## TASK-0111 MCP VASP audit forced structure-preflight batch

- Status: completed after focused VASP MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: the user rejected one-format-at-a-time progress and asked to close real submit bypasses faster. This batch targets a direct VASP bypass: structure-sensitive tasks could avoid the deeper structure screen by omitting the audit flag, and submit preflight did not consume that task-family structure screen as a hard blocker.
- Summary: `vasp_compute_task_audit` now automatically runs structure preflight for structure-sensitive families. `submit_canonical_vasp_task` now runs the same task-family structure preflight before scheduler submission and blocks if it fails. Adsorption fixtures missing adsorbate indices now block at both audit and submit entry points; non-adsorption structure-sensitive tasks route through the task-family structure screen without being incorrectly forced to provide adsorption indices.
- Selected reuse path: reused the existing VASP MCP audit/submit preflight patterns and the existing structure task-family preflight helper. No new dependency, legacy import, persistent store, final input approval, or scheduler behavior was added.
- Scope boundary: no persistent ref resolution, no long-term product artifact store, no final VASP input approval, no POTCAR content handling, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused tests passed for forced audit preflight, function-level submit preflight, MCP submit preflight, parent/interface non-adsorption review behavior, missing structure package blocking, and manual reproduction regression coverage. `py_compile`, repository contracts, diff check, local MCP installer sync, and installed router calls for VASP audit and submit passed. Installed audit and submit both blocked an adsorption fixture missing adsorbate indices before any scheduler job ID was produced.
- Process delta: slow point: VASP MCP subprocess tests still take minutes even for a small gate change; repeated work: every MCP server edit now needs installed router discovery plus target tool calls; reusable automation: a tiny checked-in helper around `chem_compute_call_tool` could reduce fixture setup and repeated PowerShell quoting; proposed rule/script change: defer because this batch is already ready to close and the router path is usable; apply now: no.

## TASK-0112 MCP VASP result/provenance chain consistency gate

- Status: completed after focused VASP MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: after the VASP submit path gained structure/input/decision gates, a remaining direct risk was that result qualification or submit provenance could still combine mismatched structure, input, and method refs. This batch closes that mismatch path without adding stores or final input approval.
- Summary: VASP result qualification now checks that result refs match the supplied structure package and input bundle summaries. VASP safe-submit now blocks mismatched structure/input/decision chains before scheduler fixture submission. Submit provenance now records structure preflight, structure package, input bundle, decision source, and the chain-consistency gate so a submitted fixture has a machine-readable chain boundary.
- Selected reuse path: reused existing VASP MCP structure package, input bundle, decision-source, result-qualification, and provenance helpers. AiiDA/custodian/jobflow-style provenance concepts remain future references for persistent object resolution, but no dependency, legacy import, persistent store, final input approval, or scheduler behavior was added.
- Scope boundary: no persistent ref resolution, no long-term product artifact store, no final VASP input approval, no POTCAR content handling, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed mismatched submit refs still returned `submitted`. GREEN focused tests passed for mismatched result-chain rejection, mismatched submit-chain blocking, positive submit provenance chain recording, complete result acceptance, missing result refs, and manual reproduction regression. Ruff, `py_compile`, local MCP installer sync, and installed router chain-mismatch smoke passed; final repo contract and diff checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed router smoke still needs temporary Python scripts for complex fixtures; repeated work: VASP MCP batches repeatedly build fixture directories and call `chem_compute_call_tool`; reusable automation: a small checked-in helper could reduce future smoke scripts; proposed rule/script change: defer until one more runtime-heavy MCP batch so the helper shape is stable; apply now: no.

## TASK-0114 MCP real-run planning and parameter-reason gates

- Status: completed after focused MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: the user supplied `ChemCompute_MCP_Optimization_Analysis.md` and asked for faster real-compute-facing MCP progress without persistent artifact stores or final input approval. This batch takes the highest-value no-write slice from that analysis: an operator-facing real-run sequence plus parameter-reason and NEB endpoint gates before submit-style use.
- Summary: the router now returns an ordered VASP/Gaussian real-run checklist that links decision/source/input/parameter/authorization/submit/status/collect/parse/qualification/record steps while explicitly saying it executes no side effects and does not certify science. VASP now checks that critical INCAR and NEB-related parameters have decision-backed or manual-reproduction reasons. Gaussian now checks method, basis, task type, charge, multiplicity, and resource reasons. VASP NEB now blocks inconsistent endpoints before submit-style use.
- Selected reuse path: reused the existing MCP router, VASP/Gaussian MCP tool patterns, local POSCAR parsing, decision-source/manual-reproduction contracts, and installed-router smoke path. `dft-autopilot-mcp` was used as a behavior reference for lifecycle and parameter-reason checks; `HPC-Skills` and `AtomisticSkill` were kept as runbook/multi-environment references. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, source/canonical/ref resolver, final input approval, POTCAR content handling, SSH/SLURM submit, VASP/Gaussian execution, remote mutation, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Validation: focused router/VASP/Gaussian/NEB tests passed, touched-file Ruff passed, `compileall tools\mcp` passed, repository contracts passed, `git diff --check` exited zero with only line-ending warnings, local MCP installer sync passed, and installed-router calls proved the new real-run plan and parameter-reason blockers are available in the installed runtime.
- Process delta: slow point: installed-router validation still requires temporary direct-import smoke scripts and repeated PowerShell quoting; repeated work: this pattern has now repeated across many MCP batches; reusable automation: a checked-in router smoke helper remains the right next process improvement; proposed rule/script change: add the helper in a dedicated process-enabler task because this registered task's file scope is limited to MCP tools/tests/ledgers; apply now: no.

## TASK-0115 MCP real-run lifecycle facade batch

- Status: completed after focused router validation, installer sync, installed direct-call smoke, and installed MCP protocol smoke
- Operator: assistant
- Readiness note: the user supplied `ChemCompute_MCP_Optimization_Analysis.md`, asked to speed up MCP progress toward real compute use, and explicitly excluded persistent artifact stores and final input approval. This batch takes the next high-value no-real-run slice: one operator-facing lifecycle facade for status, preview, collect, parse, and qualify routing.
- Summary: the `chem-compute` router now has unified VASP/Gaussian lifecycle entrypoints for checking status, previewing remote log/output content in a bounded way, collecting artifacts where a registered collector exists, parsing outputs, and routing final result qualification. These entrypoints delegate to existing domain MCP tools instead of creating a second runner, preserve each target tool's authorization behavior, and return clear blockers for unsupported paths such as Gaussian collect when no collector is registered.
- Selected reuse path: reused the existing Chem Compute MCP router, remote-cluster, remote-transfer, VASP, and Gaussian tool contracts. `dft-autopilot-mcp` lifecycle sequencing, `HPC-Skills` runbook style, and `AtomisticSkill` multi-runtime separation were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian real execution, no remote mutation in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused lifecycle facade tests passed 2 tests in 108.33s; repository contracts were verified; local MCP installer sync passed; installed direct-call smoke showed Gaussian status/preview return planned routes, VASP collect dry-run returns ok, and Gaussian collect blocks with no registered collector; installed MCP protocol smoke listed the new lifecycle tools and called Gaussian status with `execute=false`, returning `planned`, `side_effects_executed=false`, `can_promote_to_success=false`, and no mutating side effects. Final Ruff, compileall, repo-contract, diff, and task-context closeout evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: even two router-focused tests can spend over a minute in MCP imports, and ad hoc installed smoke scripts still require PowerShell quoting; repeated work: every MCP batch now needs installer sync plus installed tool discovery and target calls; reusable automation: a checked-in installed MCP smoke helper is now clearly justified; proposed rule/script change: add that helper in a separate process-enabler task because this task's file scope is limited to router/test/ledger files; apply now: no.

## TASK-0116 MCP real-run record/cancel facade batch

- Status: completed after focused router validation, installer sync, and installed MCP protocol smoke
- Operator: assistant
- Readiness note: `ChemCompute_MCP_Optimization_Analysis.md` identifies record and cancel as the remaining unified lifecycle steps after status, preview, collect, parse, and qualify. This batch adds those two operator-facing entrypoints without creating a new runner or executing real remote cancellation in tests.
- Summary: the `chem-compute` router now exposes execution-record and cancel facades. The record facade plans by default and writes an execution record only with `execute=true`. The cancel facade plans by default, routes Gaussian cancellation to the existing authorization-gated remote cancel tool only with `execute=true`, and blocks VASP cancellation because no registered VASP cancel helper exists in the current routed surface.
- Selected reuse path: reused existing Chem Compute authorization execution-record helper and Gaussian remote cancel helper. `dft-autopilot-mcp` lifecycle/cancel shape and `HPC-Skills` runbook stop/recovery flow were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized SSH/SLURM cancellation, no real remote cancellation in tests, no engine run, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused record/cancel test passed; adjacent lifecycle router tests passed 3 tests in 81.44s; Ruff and MCP compileall passed; installed router smoke listed the new record/cancel tools and proved both default to planned mode with `side_effects_executed=false`. Final repo-contract, diff, task-context, and installed closeout evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: router tests still pay a high import cost; repeated work: installed MCP smoke is now required for each MCP source edit; reusable automation: a checked-in smoke helper remains useful but outside this task's allowed file scope; proposed rule/script change: keep as follow-up process-enabler; apply now: no.

## TASK-0117 MCP real-run preflight/submit facade batch

- Status: completed after focused router validation, installer sync, and installed MCP protocol smoke
- Operator: assistant
- Readiness note: the updated goal names `chem_compute_real_run_preflight` and `chem_compute_real_run_submit` as priority lifecycle entries and requires the real-compute runbook skills to block gaps rather than bypass MCP. This batch closes the submit-facing router gap while preserving authorization and no-promotion boundaries.
- Summary: the `chem-compute` router now exposes preflight and submit facades for VASP and Gaussian. Both tools plan by default. With `execute=true`, preflight delegates VASP to the existing read-only submit preflight and Gaussian to the existing submit-ready dry-run path; submit delegates to the existing VASP safe-submit or Gaussian canonical remote submit tools. Missing authorization remains a hard blocker. Unsupported lifecycle paths now return standard MCP acceptance gaps for Gaussian collect and VASP cancel.
- Selected reuse path: reused existing Chem Compute VASP safe-submit/preflight, Gaussian submit-ready/canonical submit, authorization, and router contracts. `ChemCompute_MCP_Optimization_Analysis.md`, `dft-autopilot-mcp` lifecycle behavior, and the three real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized SSH/SLURM submit, no real engine run in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused preflight/submit test passed; adjacent lifecycle/gap/record-cancel selector passed 3 tests in 93.66s; Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed MCP protocol smoke passed. Installed smoke listed the new preflight/submit tools, returned planned preflight/submit with `side_effects_executed=false`, and returned a standard `mcp_acceptance_gap` for Gaussian collect.
- Process delta: slow point: router-focused tests still spend most time in MCP imports; repeated work: installed MCP protocol smoke is now required on every router change; reusable automation: a checked-in installed smoke helper would remove repeated inline JSON-RPC scripts; proposed rule/script change: add helper in a later process-enabler task once this lifecycle batch closes; apply now: no.

## TASK-0118 MCP real-run Gaussian collect and transfer authorization hardening

- Status: completed after focused router validation, closeout checks, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after the real-run router exposed the collect lifecycle step, the router still treated Gaussian collect as missing even though the remote-transfer collector existed. This batch connects that existing collector and blocks explicit remote artifact transfer without authorization.
- Summary: the `chem-compute` router now routes Gaussian collect to the existing Gaussian output collector. Local Gaussian collection can copy bounded output fixtures and write a manifest with hashes. VASP and Gaussian remote artifact transfer through the real-run collect facade now returns `BLOCK` before transfer when `execute=true` is requested without an authorization ticket.
- Selected reuse path: reused existing Chem Compute router, remote-transfer VASP collector, remote-transfer Gaussian collector, and authorization ticket helpers. `ChemCompute_MCP_Optimization_Analysis.md`, `dft-autopilot-mcp` lifecycle behavior, and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized remote transfer, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused lifecycle router test passed after adding Gaussian local collect and VASP/Gaussian remote no-authorization blockers. Final Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed router smoke are recorded in TEST_EVIDENCE.
- Process delta: slow point: router validation still pays MCP import cost and installed smoke requires a small script; repeated work: the same installed-router collect smoke pattern is now repeated across lifecycle batches; reusable automation: the checked-in installed MCP smoke helper is still the right future process task; proposed rule/script change: defer until after this capability batch is committed; apply now: no.

## TASK-0119 MCP real-run parser backend receipt hardening

- Status: completed after focused router validation, closeout checks, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect routing was repaired, the next real-run gap was parse traceability. The unified parse facade could call parsers, but it did not say which parsing backend was used and Gaussian parsing was fixed to the text summary path.
- Summary: the `chem-compute` router now returns a parser-backend receipt for real-run parse calls. Gaussian parse can explicitly use the existing text-summary parser or the existing cclib-backed fchk parser path. Unknown Gaussian parser requests now return `BLOCK` with a standard MCP acceptance gap instead of silently defaulting to a parser.
- Selected reuse path: reused existing Chem Compute router and existing Gaussian domain parser tools, including `gaussian_parse_log_summary` and `gaussian_parse_fchk_with_cclib`. cclib remains an existing optional parser path behind the Gaussian MCP tool; no new dependency was added, no external code was copied, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused parser/lifecycle router test passed after a RED failure confirmed the missing parser receipt. Final Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed router smoke are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed router smoke still needs inline Python for multi-call checks; repeated work: parser/collect lifecycle batches now repeat the same installed-runtime validation shape; reusable automation: a small checked-in installed MCP smoke helper would reduce quoting and repeated scripts; proposed rule/script change: keep as the next process-enabler rather than expanding this parser batch; apply now: no.

## TASK-0120 MCP real-run status evidence completeness hardening

- Status: completed after focused router validation, closeout checks, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: the real-compute runbooks require status checks to pair scheduler state with engine progress or bounded log/file evidence. The router could previously return outer `ok` even when progress evidence was skipped.
- Summary: the `chem-compute` router now reports whether status evidence is complete. VASP/Gaussian status remains `ok` only when scheduler evidence and engine progress evidence are both observed. Scheduler-only status returns `REVIEW` with a clear missing-progress blocker, and no-evidence status returns `BLOCK`.
- Selected reuse path: reused existing router delegation and existing scheduler/progress MCP tools. No external scheduler framework, runner, parser, dependency, or legacy code was added.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused status test passed after a RED failure confirmed missing completeness fields and a second failure exposed Gaussian progress routing based on stale outer job IDs. Final Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed router smoke are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed router smoke still uses inline Python for multi-call validation; repeated work: the same installed-runtime smoke shape has repeated across lifecycle batches; reusable automation: a checked-in installed MCP smoke helper is now clearly useful; proposed rule/script change: do it as a separate process-enabler after the current real-run status batch; apply now: no.

## TASK-0121 MCP real-run qualification blocker propagation

- Status: completed after RED/fix validation, focused lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after status and parse hardening, the remaining real-run lifecycle risk was qualification wrapping: the router could return outer `ok` when the delegated VASP qualification tool returned `rejected`.
- Summary: the `chem-compute` router now treats rejected, blocked, failed, or unknown qualification results as non-passing at the outer lifecycle entrypoint. A successful tool call can no longer hide a failed result gate. The response keeps the target call status, target result status, qualification status, blockers, and non-promotion flags visible.
- Selected reuse path: reused the existing Chem Compute router and VASP result qualification tool. No new dependency, external code copy, legacy import, runner, artifact store, or approval system was added.
- Scope boundary: no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved the router returned outer `ok` for a rejected VASP qualification result; the repaired direct smoke and installed-runtime smoke returned `BLOCK` with propagated qualification blockers. Ruff, MCP compileall, installer sync, repository contracts, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: the full lifecycle pytest selector intermittently hung after the focused RED run, requiring targeted process cleanup; repeated work: installed-router smoke still uses inline Python; reusable automation: add a checked-in installed MCP smoke helper for real-run lifecycle calls; proposed rule/script change: keep as the next separate process-enabler so this repair stays limited; apply now: no.

## TASK-0122 MCP real-run parse input and exception blockers

- Status: completed after RED/fix validation, focused lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after qualification propagation, the next lifecycle risk was parse robustness: missing parser inputs could raise handler exceptions, and target parser exceptions were not converted into structured lifecycle blockers.
- Summary: the `chem-compute` router now blocks Gaussian parse requests that lack both a path and inline log text, blocks VASP parse requests that lack a path, and converts delegated parser exceptions into structured `BLOCK` responses with non-promotion fields intact.
- Selected reuse path: reused the existing Chem Compute router and parser tools. No new parser dependency, external code copy, legacy import, runner, artifact store, or approval system was added.
- Scope boundary: no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved Gaussian parse without input raised `KeyError`; after implementation, focused lifecycle pytest passed and direct/installed smokes returned `BLOCK` for Gaussian missing input, VASP missing input, and VASP missing-file parser exception. Ruff, MCP compileall, installer sync, repository contracts, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: direct installed-runtime smokes still require inline Python; repeated work: real-run lifecycle batches repeatedly need the same direct-import smoke harness; reusable automation: create a small installed-MCP smoke helper after the current repair series; proposed rule/script change: defer to a dedicated process-enabler so this patch remains lifecycle-focused; apply now: no.

## TASK-0123 MCP real-run collect missing-output blockers

- Status: completed after RED/fix validation, focused remote/router validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after parse blockers were hardened, the next collect-stage risk was local Gaussian collection returning success even when the source directory did not exist and no outputs were collected. This batch repairs that false-success path without adding stores or approval systems.
- Summary: Gaussian local output collection now blocks missing source directories and zero-collected-output cases. The real-run collect facade propagates that collect blocker as an outer `BLOCK`, while successful local fixture collection still writes a manifest and remains non-promotable.
- Selected reuse path: reused the existing Chem Compute Gaussian collector, router lifecycle response propagation, and no-promotion boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no unauthorized remote transfer, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused tests proved both the direct collector and router facade returned `ok` for a missing local source; after implementation they returned `BLOCK` with missing-source/missing-output blockers. Ruff, MCP compileall, repository contracts, installer sync, installed runtime smoke, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed smoke still needs inline Python and PowerShell quoting can fail on older cmdlet parameter support; repeated work: each MCP repair repeats direct installed-runtime success/blocker probes; reusable automation: a checked-in installed MCP smoke helper remains the right process task; proposed rule/script change: defer helper creation so this repair stays focused; apply now: no.

## TASK-0124 MCP real-run record authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect blockers were hardened, the next record-stage risk was an explicit execution record write relying on a missing authorization ticket path and surfacing only a generic target-tool exception. This batch adds a clear pre-write blocker.
- Summary: the real-run record facade now checks the authorization ticket path before writing an execution record. Missing ticket paths return `BLOCK` with a clear blocker, no record side effect, no remote/scheduler side effect, and no promotion or claim evidence.
- Selected reuse path: reused the existing Chem Compute authorization record tool and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing ticket paths were not exposed as a clear record blocker; after implementation the record/cancel focused test and adjacent lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router tests still spend most time importing MCP surfaces; repeated work: installed runtime smoke continues to require inline scripts; reusable automation: a checked-in installed MCP smoke helper would remove repeated quoting overhead; proposed rule/script change: defer helper creation until the current lifecycle hardening streak pauses; apply now: no.

## TASK-0125 MCP real-run cancel authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after record blockers were hardened, the next scheduler-side-effect risk was Gaussian cancellation with an explicit but missing authorization ticket path. This batch blocks that request before the remote cancel tool can be reached.
- Summary: the real-run cancel facade now checks an explicit authorization ticket path before delegating Gaussian cancellation. Missing paths return `BLOCK`, report the missing ticket path blocker, and keep remote scheduler mutation false. VASP cancellation remains a standard missing-MCP-tool gap.
- Selected reuse path: reused the existing Chem Compute Gaussian cancel tool and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler cancellation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing cancel ticket paths were not exposed as a clear outer blocker; after implementation the record/cancel focused test and adjacent lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router tests still pay high MCP import cost; repeated work: installed runtime smoke uses similar inline scripts for each lifecycle blocker; reusable automation: a small checked-in lifecycle smoke helper is now strongly justified; proposed rule/script change: defer until the current repair series pauses; apply now: no.

## TASK-0126 MCP real-run submit authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after cancel blockers were hardened, the next scheduler-side-effect risk was VASP/Gaussian submission with an explicit but missing authorization ticket path. This batch blocks that request before the submit tools can reach scheduler submission paths.
- Summary: the real-run submit facade now checks explicit authorization ticket paths before delegating VASP or Gaussian submission. Missing paths return `BLOCK`, report the missing ticket path blocker, and keep scheduler submit and mutation flags false.
- Selected reuse path: reused the existing Chem Compute VASP/Gaussian submit tools and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing submit ticket paths were not exposed as a clear outer blocker; after implementation the preflight/submit focused test and adjacent lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router tests still pay high MCP import cost; repeated work: installed runtime smoke uses similar inline scripts for each lifecycle blocker; reusable automation: a small checked-in lifecycle smoke helper is now strongly justified; proposed rule/script change: defer until the current repair streak pauses; apply now: no.

## TASK-0127 MCP real-run collect authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after submit blockers were hardened, the next remote-transfer risk was VASP/Gaussian collection with an explicit but missing authorization ticket path. This batch blocks that request before remote artifact transfer tools can run.
- Summary: the real-run collect facade now checks explicit authorization ticket paths before delegating remote VASP or Gaussian collection. Missing paths return `BLOCK`, report the missing ticket path blocker, and keep remote artifact transfer plus artifact promotion false.
- Selected reuse path: reused the existing Chem Compute VASP/Gaussian remote collection tools and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote transfer, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing collect ticket paths were collapsed into a generic authorization blocker; after implementation the lifecycle collect focused test and adjacent lifecycle/collect selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router lifecycle tests still pay high MCP import cost; repeated work: installed runtime smoke uses similar direct-import scripts for each lifecycle blocker; reusable automation: a checked-in lifecycle smoke helper is now justified after submit and collect blocker repairs; proposed rule/script change: defer until the current repair streak pauses; apply now: no.

## TASK-0128 MCP real-run status target-tool exception blocker

- Status: completed after RED/fix validation, adjacent status/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect blockers were hardened, the next monitoring risk was scheduler/progress target-tool failure being downgraded to ordinary missing evidence. This batch blocks that case so a failed progress probe cannot be hidden behind partial scheduler evidence.
- Summary: the real-run status facade now treats delegated scheduler or engine-progress tool errors as outer `BLOCK` monitoring evidence. A VASP progress-probe exception now returns clear target-tool failure blockers and keeps scientific-success/promotion flags false.
- Selected reuse path: reused the existing Chem Compute router, scheduler/progress tool delegation, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote monitoring, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a progress-probe exception returned `REVIEW`; after implementation the focused exception test and adjacent real-run status/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still use repeated inline Python harnesses; repeated work: submit, collect, and status blocker repairs now share the same direct-import smoke pattern; reusable automation: a checked-in lifecycle smoke helper is now clearly warranted; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0129 MCP real-run preflight and submit failed-result blockers

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after status target-tool exceptions were hardened, the next submit-path risk was a delegated preflight or submit tool returning a failed target result while the outer tool call itself returned normally. This batch blocks those failed target results before they can look like usable preflight or submit evidence.
- Summary: the real-run preflight and submit facades now treat delegated `ERROR`, `FAILED`, or `REJECTED` target statuses as outer `BLOCK` results. Submit side-effect flags stay false unless the delegated submit result is actually submitted.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian preflight/submit tools, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a delegated preflight `ERROR` returned outer `ok`; after implementation the focused failed-result test and adjacent preflight/submit/status/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still repeat inline import and monkeypatch setup; repeated work: failed target-result probes now mirror the prior status exception smoke; reusable automation: a checked-in lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0130 MCP real-run collect failed-result side-effect boundary

- Status: completed after RED/fix validation, adjacent collect/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after preflight/submit failed-result blockers were hardened, the next collect-stage risk was a delegated remote collect failure still being reported with remote-transfer side-effect flags set from the request shape. This batch makes the side-effect flags depend on the target collect result.
- Summary: the real-run collect facade now reports failed delegated collect results as `BLOCK` while keeping remote artifact transfer, generic side effects, and artifact promotion false. The shared lifecycle response also consistently exposes `side_effects_executed=false` unless a caller explicitly overrides it.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian collect tools, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote transfer, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a failed delegated VASP collect result still returned `remote_artifact_transfer_executed=true`; after implementation the focused failed-collect test and adjacent collect/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still repeat inline import and monkeypatch setup; repeated work: lifecycle result flag assertions recur across submit, status, and collect blockers; reusable automation: a checked-in lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0131 MCP real-run preview failed-result boundary

- Status: completed after RED/fix validation, adjacent preview/collect/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect side-effect flags were hardened, the next preview-stage risk was a delegated remote log preview failure still being reported as a completed read-only preview. This batch makes the preview-completed flag depend on the delegated preview result.
- Summary: the real-run preview facade now reports failed delegated preview results as `BLOCK` while keeping read-only preview execution false. Parser, qualification, claim evidence, and publication readiness remain separate and non-promoted.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian tail-log preview tools, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a failed delegated Gaussian preview result still returned `read_only_preview_executed=true`; after implementation the focused failed-preview test and adjacent preview/collect/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still repeat inline import and monkeypatch setup; repeated work: failed target-result boundary tests now recur across submit, collect, and preview; reusable automation: a checked-in lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0132 MCP real-run cancel no-ticket pre-delegation blocker

- Status: completed after RED/fix validation, adjacent record/cancel validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after preview failed-result boundaries were hardened, the next cancel-stage risk was a Gaussian cancel request without any authorization ticket still reaching the remote cancel helper and relying on the delegated tool to block it. This batch moves the no-ticket blocker to the outer lifecycle facade.
- Summary: the real-run cancel facade now blocks `execute=true` Gaussian cancel requests with no inline ticket and no ticket path before delegating to the remote scheduler cancel tool. Side-effect and scheduler-mutation flags stay false.
- Selected reuse path: reused the existing Chem Compute router, Gaussian remote cancel helper contract, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler cancellation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a no-ticket Gaussian cancel request still delegated to the target cancel tool and lacked an outer blocker; after implementation the focused no-delegation test and adjacent record/cancel selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: repeated installed runtime smokes still use inline Python snippets; repeated work: authorization pre-delegation checks recur across submit, collect, record, and cancel; reusable automation: a small lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0133 MCP real-run preview remote-read authorization blocker

- Status: completed after RED/fix validation, adjacent preview/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after cancel no-ticket pre-delegation was hardened, the next remote-read risk was `execute=true` preview calling remote log/file tail tools without an authorization ticket. This batch moves the authorization blocker into the preview facade before remote read delegation.
- Summary: the real-run preview facade now blocks non-local preview execution without an inline ticket or existing ticket path, and blocks missing ticket paths before remote read tools are called. Successful target-tool calls still remain preview evidence only, not scientific success.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian remote preview tools, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a no-ticket Gaussian preview request lacked an outer authorization blocker; after implementation the focused no-delegation test and adjacent preview/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: remote-read and mutation authorization checks are still implemented per facade; repeated work: preview, collect, submit, and cancel now share a similar pre-delegation authorization pattern; reusable automation: a small lifecycle authorization helper is warranted after the current hardening streak; proposed rule/script change: defer helper creation until status remote-read authorization is handled; apply now: no.

## TASK-0134 MCP real-run status remote-read authorization blocker

- Status: completed after RED/fix validation, adjacent status/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after preview remote-read authorization was hardened, the remaining monitoring risk was `execute=true` status checks calling remote scheduler/progress tools without an authorization ticket. This batch moves that blocker into the status facade before remote status delegation.
- Summary: the real-run status facade now blocks non-fixture remote VASP/Gaussian scheduler/progress reads without an inline ticket or existing ticket path, and blocks missing ticket paths before remote status tools are called. Fixture-backed status tests still exercise parsing without touching a cluster.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian scheduler/progress tools, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a no-ticket VASP status request returned `ok` and could delegate to remote status tools; after implementation the focused no-delegation test and adjacent status/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: repeated lifecycle authorization repairs still duplicate small blocker response shapes; repeated work: preview and status now share remote-read pre-delegation authorization logic; reusable automation: a shared lifecycle authorization helper is justified when the current repair streak pauses; proposed rule/script change: defer a broader helper refactor to avoid mixing behavior changes into this boundary fix; apply now: no.

## TASK-0135 MCP real-run submit no-ticket pre-delegation blocker

- Status: completed after RED/fix validation, adjacent preflight/submit/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after status remote-read authorization was hardened, the next submit-stage risk was `execute=true` VASP/Gaussian submit calls reaching target submit tools without an authorization ticket and relying on those tools to block. This batch moves the no-ticket blocker into the submit facade before submit delegation.
- Summary: the real-run submit facade now blocks VASP/Gaussian submit execution without an inline ticket or existing ticket path, and still blocks missing ticket paths before submit tools are called. Tests that intentionally exercise target submit failures now supply a test authorization ticket.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian submit tools, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved no-ticket submit lacked an outer authorization blocker and could delegate; after implementation the focused no-delegation test and adjacent preflight/submit/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: lifecycle authorization blocker responses are now repeated across submit, status, preview, cancel, and collect; repeated work: no-ticket pre-delegation tests share the same monkeypatch pattern; reusable automation: a shared helper/test harness is justified but should be separated from this behavior fix; proposed rule/script change: defer helper refactor to a later low-risk cleanup; apply now: no.

## TASK-0136 MCP real-run VASP preflight remote-read authorization blocker

- Status: completed after RED/fix validation, adjacent preflight/submit/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after submit no-ticket delegation was hardened, the remaining pre-submit risk was `execute=true` VASP preflight without fixture evidence returning usable preflight status before an authorization ticket was present. This batch moves the remote-read blocker into the preflight facade before VASP preflight delegation.
- Summary: the real-run VASP preflight facade now blocks non-fixture remote preflight reads without an inline ticket or existing ticket path, and still allows fixture-backed local validation. Preflight remains only an engineering readiness check, not submit authorization, final input approval, or scientific success.
- Selected reuse path: reused the existing Chem Compute router, VASP preflight tool, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved no-ticket non-fixture VASP preflight returned `ok` and could delegate; after implementation the focused no-delegation test and adjacent preflight/submit/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: lifecycle authorization blockers are still repeated across preflight, submit, status, preview, cancel, and collect; repeated work: each facade now has a similar no-ticket no-delegation test; reusable automation: a shared pre-delegation authorization helper/test harness is justified after this streak; proposed rule/script change: defer helper refactor to a separate cleanup so behavior fixes stay isolated; apply now: no.

## TASK-0137 MCP real-run Gaussian preflight remote-environment gate

- Status: completed after RED/fix validation, adjacent preflight/submit/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after VASP preflight remote-read authorization was hardened, the remaining Gaussian preflight gap was that real-run preflight stopped at submit-readiness and did not require remote module/scratch environment checks from the Gaussian runbook. This batch connects those existing remote checks through the preflight facade and keeps them authorization-gated.
- Summary: the real-run Gaussian preflight facade now blocks remote environment checks without an authorization ticket, and authorized remote preflight combines submit-readiness, module probe, and scratch check results before returning preflight `ok`. Preflight remains only an engineering readiness check, not submit authorization, final input approval, or scientific success.
- Selected reuse path: reused the existing Chem Compute router, Gaussian submit-readiness tool, remote Gaussian module/scratch probes, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved no-ticket remote Gaussian preflight returned `ok` after only submit-readiness delegation; after implementation the focused remote-environment test and adjacent preflight/submit/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: Gaussian real-run preflight now performs multiple delegated checks, but lifecycle tests still use per-test monkeypatch setup; repeated work: preflight remote-read blockers now exist for both VASP and Gaussian; reusable automation: a small lifecycle delegation test helper remains justified after this hardening streak; proposed rule/script change: defer helper extraction to avoid mixing refactor with behavior changes; apply now: no.

## TASK-0138 MCP real-run qualification input-evidence gate

- Status: completed after RED/fix validation, adjacent qualification/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after Gaussian preflight environment checks were connected, the next lifecycle gap was that result qualification could be requested without any collected output evidence, parsed result reference, bounded log/path input, or explicit gate input. This batch blocks that empty qualification request before engine gate delegation.
- Summary: the real-run qualification facade now requires result evidence before execute-mode VASP/Gaussian qualification. Empty Gaussian qualification returns a structured `BLOCK` and does not call downstream gates; existing VASP workdir-based qualification still works.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian qualification gates, parse/collect boundary payloads, and lifecycle no-promotion fields. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved empty Gaussian qualification reached the downstream gate path instead of returning a missing-evidence blocker; after implementation the focused no-delegation test and adjacent qualification/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: result lifecycle guards are now repeated across parse, qualify, collect, status, preview, submit, and cancel; repeated work: no-delegation tests still duplicate monkeypatch setup; reusable automation: a shared lifecycle no-delegation helper is justified, but not worth mixing into this behavior change; proposed rule/script change: defer helper extraction to a separate cleanup; apply now: no.

## TASK-0139 MCP real-run execution-record evidence gate

- Status: completed after RED/fix validation, adjacent record/cancel validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after result qualification was guarded against empty evidence, the remaining record-stage gap was that execution recording could write a record with only ticket, run id, command, and status, without scheduler job id, artifact ids, or outcome/return-code evidence. This batch blocks that empty record before writing.
- Summary: the real-run record facade now requires scheduler job id, artifact ids, and outcome/return-code evidence before execute-mode recording. The authorization record tool now preserves job id, job ids, outcome summary, resource usage summary, and qualification status in the written execution record.
- Selected reuse path: reused the existing Chem Compute router, authorization execution-record tool, and lifecycle no-promotion fields. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved an incomplete execution record was written as `ok`; after implementation the focused no-write test and adjacent record/cancel selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: lifecycle record, qualify, and side-effect blockers still duplicate small evidence-check helpers; repeated work: missing-evidence tests now exist for qualification and record; reusable automation: a small shared lifecycle evidence helper is justified, but not mixed into this behavior fix; proposed rule/script change: defer helper extraction to a separate cleanup; apply now: no.

## TASK-0140 MCP real-run Gaussian plan qualification step

- Status: completed after RED/fix validation and adjacent real-run plan validation
- Operator: assistant
- Readiness note: after execution-record evidence was hardened, the remaining plan-stage gap was that the Gaussian real-run operator plan went from parsing directly to execution recording. That could make Gaussian normal termination or parser success look like the lifecycle endpoint unless the plan explicitly listed result qualification.
- Summary: the Gaussian real-run plan now includes a result-qualification step after parsing and before execution recording. The step points to the existing Gaussian gate surface and states that normal termination/parser success are separate from scientific gate status.
- Selected reuse path: reused the existing Chem Compute router plan, Gaussian gate surface, and lifecycle no-promotion boundary fields. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no remote read, no scheduler submission, no artifact transfer, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved the Gaussian plan lacked `result_qualification`; after implementation the focused Gaussian plan test and adjacent real-run plan selector passed. Closeout checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: plan tests still start MCP subprocesses and take tens of seconds; repeated work: plan assertions for VASP and Gaussian now share lifecycle-order checks; reusable automation: not enough duplication to justify a helper now; proposed rule/script change: none; apply now: no.

## TASK-0141 MCP Gaussian real remote smoke closure batch

- Status: completed after authorized MCP Gaussian smoke, retry repair, collect/parse/qualify/record evidence, focused validation, installer sync, installed runtime smoke, and closeout checks.
- Operator: assistant.
- Readiness note: this was an `L3_real_compute_or_infra` milestone batch. The dependency gate passed for using existing MCP router/domain tools, authorization tickets, Gaussian renderer/parser/gate, and remote transfer/cluster surfaces. The task remained manual reproduction/operator smoke only and did not depend on product artifact stores, final input approval, claim release, or capability promotion.
- Summary: the batch closed a minimal Gaussian MCP real remote lifecycle. The first authorized job `41241` failed with Gaussian `End of file in ZSymb`, exposing that rendered Gaussian inputs ended with only one newline after the geometry section. The renderer now terminates inputs with a blank line, and retry job `41242` reached scheduler completion, bounded log preview, artifact collection, text-summary parsing, single-point qualification, authorization execution recording, and compute-run registry recording through MCP tools.
- Real compute evidence: authorization ticket `examples/compute_authorizations/auth.mcp-gaussian-h2-sp-20260709.yaml`; failed job `41241` collected under `runs/TASK-0141/mcp_gaussian_h2_sp_20260709/collected_41241`; retry job `41242` `sacct` reported `COMPLETED ExitCode=0:0 Elapsed=00:00:06 NodeList=cn2`; collected manifest `runs/TASK-0141/mcp_gaussian_h2_sp_20260709/collected_41242/gaussian_collect_manifest.json`; parser returned `normal_termination=true` and `last_scf_energy_hartree=-1.11675930751`; qualification returned `PASS` with `publication_ready=false` and `can_promote_to_success=false`; execution record was written to `examples/compute_authorizations/auth.mcp-gaussian-h2-sp-20260709.execution.jsonl` and `docs/execution/COMPUTE_RUN_REGISTRY.md`.
- MCP acceptance gaps:
  - `{"engine":"gaussian","stage":"preflight","missing_tool_or_gate":"gaussian_submit_ready_task/chem_compute_real_run_preflight work_root readiness","required_behavior":"Support MCP-generated staged Gaussian bundle readiness from work_root or staged bundle manifest instead of requiring only the legacy manifest path flow.","candidate_test":"test_gaussian_real_run_preflight_accepts_staged_bundle_work_root","blocked_reason":"Current run used direct gate chain and recorded the gap rather than changing preflight semantics mid-smoke."}`
  - `{"engine":"gaussian","stage":"preview","missing_tool_or_gate":"chem_compute_real_run_preview execute schema authorization_ticket_path","required_behavior":"Expose authorization_ticket_path/authorization_ticket in the live tool schema and propagate it to bounded remote log preview.","candidate_test":"test_gaussian_real_run_preview_execute_accepts_authorization_ticket_path","blocked_reason":"Current thread schema rejected authorization_ticket_path even though source supports it; domain MCP tail tool was used for MCP-only evidence."}`
  - `{"engine":"gaussian","stage":"qualify","missing_tool_or_gate":"chem_compute_real_run_qualify evidence-ref schema","required_behavior":"Expose collected_manifest_ref and parsed_result_ref as accepted execute-mode qualification evidence fields in the live tool schema.","candidate_test":"test_gaussian_real_run_qualify_accepts_collected_and_parsed_refs","blocked_reason":"Current thread schema rejected top-level evidence refs; gate_arguments.path was used against the collected log."}`
- Selected reuse path: reused existing Chem Compute MCP router/domain tools, Gaussian renderer/parser/gates, authorization tickets, remote-cluster/remote-transfer tools, and authorization execution-record writer. HPC-Skills, AtomisticSkill, and dft-autopilot-mcp were treated as behavior/workflow references only; no external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no VASP closure, no persistent artifact store, no final input approval, no product evidence packet, no StateCenter/TaskCenter write, no cleanup/delete/cancel, no claim release, no scientific acceptance, no publication readiness, and no capability promotion.
- Validation: focused stage authorization and renderer tests, adjacent remote stage/collect tests, real MCP Gaussian job/status/tail/collect/parse/qualify/record evidence, Ruff, compileall, installer sync, installed runtime smoke, repo contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: live thread schemas can lag source/installed runtime, which forced domain-tool fallback for preview and schema-narrow qualification; repeated work: installed runtime smoke is valuable but should stay batched at closeout; reusable automation: a small schema-drift smoke that compares installed source schemas against currently exposed tool schemas would catch this faster; proposed rule/script change: keep the user's rule to batch installer sync and add schema-drift smoke in a future MCP tooling task; apply now: no.

## TASK-0142 MCP VASP real remote smoke closure batch

- Status: completed after authorized MCP VASP smoke, stage/submit/status/collect/parse/basic-qualification/record evidence, focused gate validation, installer sync, and installed runtime preflight smoke.
- Operator: assistant.
- Readiness note: this was an `L3_real_compute_or_infra` milestone batch. The dependency gate passed for existing MCP structure/VASP input gates, WSL registered `vaspkit` for POTCAR generation, authorization tickets, remote-transfer/remote-cluster tools, and VASP parser/acceptance checks. The run remained manual reproduction/operator smoke only and did not depend on product artifact stores, final input approval, claim release, or capability promotion.
- Summary: the batch closed a minimal VASP MCP real remote lifecycle using a two-atom Si `relax` smoke instead of a standalone `static` to avoid fabricating a static parent. Source-generated `POSCAR` and WSL `vaspkit`-generated `POTCAR` were reused; MCP rebuilt the relax input bundle, checked parameter reasons, staged the bundle, submitted job `41249`, monitored scheduler and VASP progress, collected outputs to B-drive work storage, parsed outputs, ran basic VASP acceptance, and wrote an authorization execution record plus compute-run registry row.
- Real compute evidence: authorization ticket `examples/compute_authorizations/auth.mcp-vasp-si-relax-smoke-20260709.yaml`; job `41249` `sacct` reported `COMPLETED ExitCode=0:0 NodeList=cn5`; remote progress saw `OUTCAR`, `OSZICAR`, `CONTCAR`, and `vasprun.xml`; collected artifacts are under `B:\Chem_Compute\work\TASK-0142\mcp_vasp_si_relax_20260709\collected_41249`; `OSZICAR` parsed one ionic step with final free energy `6.1646055`; `OUTCAR` parsed as completed with required accuracy reached; `vasp_acceptance_check` returned `accepted` and `converged`; execution record was written to `examples/compute_authorizations/auth.mcp-vasp-si-relax-smoke-20260709.execution.jsonl` and `docs/execution/COMPUTE_RUN_REGISTRY.md`.
- MCP acceptance gaps:
  - `{"engine":"vasp","stage":"authorization","missing_tool_or_gate":"validate_remote_authorization/validate_vasp_submit_authorization semantic ticket scope","required_behavior":"Check target, allowed command templates, path scope, resource budget, walltime, and artifact scope instead of only ticket presence/expiry before remote writes and scheduler submission.","candidate_test":"test_vasp_remote_side_effect_authorization_checks_ticket_scope","blocked_reason":"Current smoke stayed within the written ticket but the validator still needs semantic hardening."}`
  - `{"engine":"vasp","stage":"qualify","missing_tool_or_gate":"operator-smoke result qualification refs bridge","required_behavior":"Turn parser/basic acceptance evidence into explicit non-promotable convergence/result refs for manual reproduction smoke, or expose a documented operator-smoke family qualification path without requiring product evidence-packet refs.","candidate_test":"test_vasp_acceptance_by_family_accepts_operator_smoke_refs_without_promotion","blocked_reason":"Current `vasp_acceptance_by_family` correctly rejected missing product-level refs; `vasp_acceptance_check` provided operator smoke qualification evidence only."}`
  - `{"engine":"vasp","stage":"runtime","missing_tool_or_gate":"live Codex MCP schema freshness check","required_behavior":"Detect when the live thread schema is stale relative to installed runtime before any remote side effect and force installed wrapper authority.","candidate_test":"test_installed_runtime_schema_newer_than_live_thread_blocks_live_side_effects","blocked_reason":"A stale live MCP process earlier wrote a no-ticket probe path; installed cold-start wrapper was used for all subsequent remote side effects."}`
- Selected reuse path: reused existing Chem Compute MCP router/domain tools, structure package handoffs, VASP input-bundle/parameter-reason/safe-submit gates, WSL registered `vaspkit`, authorization tickets, remote-cluster/remote-transfer tools, and authorization execution-record writer. HPC-Skills, AtomisticSkill, and dft-autopilot-mcp were treated as behavior/workflow references only; no external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no product evidence packet, no StateCenter/TaskCenter write, no cleanup/delete/cancel, no claim release, no scientific acceptance, no publication readiness, and no capability promotion.
- Validation: focused remote stage/collect authorization and VASP input/submit gate tests, installed runtime no-ticket preflight smoke, real MCP VASP job/status/collect/parse/basic-qualification/record evidence, installer sync, and closeout checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: ad hoc JSON-RPC wrapper scripts are verbose and easy to make field-extraction mistakes; repeated work: installed cold-start wrapper calls are now the reliable path for real remote side effects when live schemas may lag; reusable automation: a small checked-in MCP stdio helper could reduce quoting and monitoring mistakes; proposed rule/script change: defer helper creation to a future MCP tooling task to avoid adding framework scope during real-smoke closeout; apply now: no.

## TASK-0143 MCP remote authorization semantic ticket scope hardening

- Status: completed after RED/GREEN semantic authorization tests, adjacent remote/VASP focused validation, Ruff, and MCP compileall.
- Operator: assistant.
- Readiness note: this was a local fixture/MCP hardening slice, not a real-compute batch. The dependency gate passed for existing Chem Compute MCP router/domain tools, file-backed authorization ticket YAML, existing PyYAML parsing, and current VASP remote stage/collect/submit authorization hooks. The task did not depend on product authorization stores, OPA/Casbin/Cedar, artifact stores, real SSH/SLURM, final input approval, claim release, or capability promotion.
- Summary: the slice replaced file-presence-only ticket acceptance in selected remote/VASP paths with shared semantic file-ticket validation. File-backed tickets are now checked for expiry, target match, command/action match, requested path scope, resource and walltime limits, expected artifact scope, and stop condition before VASP remote stage, VASP artifact collect, or VASP submit paths proceed. Inline authorization token compatibility remains unchanged and is not treated as product authorization proof.
- Implementation detail: `validate_authorization_ticket_scope` now lives in `tools/mcp/servers/authorization.py`; `chem_mcp_server.validate_remote_authorization` calls it for remote stage/collect file tickets; `tools/mcp/servers/vasp.py::validate_vasp_submit_authorization` calls it for submit file tickets and passes requested resources and expected core VASP artifacts.
- Scope boundary: no real compute, no SSH/SCP/SBATCH, no remote mutation in tests, no scheduler job, no cleanup/delete/cancel, no final input approval, no artifact promotion, no evidence packet construction, no scientific acceptance, no publication readiness, and no capability promotion.
- Selected reuse path: reused existing Chem Compute MCP authorization/ticket contracts and existing PyYAML dependency; OPA, Casbin, and Cedar were reviewed as mature policy engines but not adopted because this slice needed narrow local ticket-scope matching rather than a new policy runtime.
- Validation: RED/GREEN tests covered target mismatch, command mismatch, resource/walltime excess, and a positive Windows path-with-spaces ticket scope. Adjacent remote stage/collect and VASP submit selectors passed, and Ruff plus `compileall tools\mcp` passed. Installed runtime was intentionally not resynced after the final path-scope repair per operator preference; future installed-runtime proof should be batched at closeout or before real side effects.
- Process delta: slow point: repeated installed-runtime sync during an active source-edit loop added noise without changing the current running Codex session; repeated work: authorization hardening can consume the mainline if not explicitly bounded; reusable automation: none applied in this slice; proposed rule/script change: batch installed-runtime sync/smoke only at task closeout or before real side effects unless the operator asks for immediate installed proof; apply now: no.

## TASK-0144 MCP Slurm sbatch workdir wrapper repair

- Status: completed after RED/GREEN wrapper tests, focused static checks, and authorized real yzw-cluster wrapper smoke for Gaussian and MD/GROMACS probe scripts.
- Operator: assistant.
- Readiness note: this was an `L1_repair` for a concrete MCP scheduler wrapper bug, not a scientific input change. The dependency gate passed for reusing the existing Chem Compute MCP remote scheduler, remote shell, authorization tickets, and Slurm job-detail parsing. The task did not add a scheduler framework, alter VASP/Gaussian/MD scientific defaults, write product artifacts, release claims, or promote capability maturity.
- Summary: generic `remote_scheduler` now forces `sbatch` to run with a target workdir by preserving existing `--chdir`/`-D` or injecting `--chdir=<workdir>` inferred from `workdir` or the absolute submit script path. It records `job_id`, `workdir`, the submission wrapper strategy, and post-submit `scontrol show job -o` verification for `WorkDir`, `Command`, `StdOut`, and `StdErr`. Generic `remote_run_shell` now blocks bare `sbatch /path/to/submit.sh` and unsafe `cd workdir; sbatch`; only explicit `--chdir`/`-D` or `cd workdir && sbatch` is accepted.
- Failure classification: `remote_job_detail` now marks Slurm jobs whose `Command` points to a submit script under a task directory while `WorkDir` or stdio point elsewhere as `submission_wrapper_failure`. Historical A4 C-Br coarse NEB jobs `41243`, `41244`, and `41245` therefore belong to the submission-wrapper failure category, not VASP/science failure.
- Real node evidence: authorization ticket `examples/compute_authorizations/auth.mcp-scheduler-workdir-wrapper-smoke-20260709.yaml`; Gaussian wrapper probe job `41255` and MD/GROMACS wrapper probe job `41256` were submitted through MCP `remote_scheduler`, and both returned post-submit `scontrol` verification `PASS` with `WorkDir`, `Command`, `StdOut`, and `StdErr` under the intended workdir. Cancellation ticket `examples/compute_authorizations/auth.mcp-scheduler-workdir-wrapper-smoke-cancel-20260709.yaml` then cancelled both probe jobs through MCP `remote_scheduler scancel`; `sacct` reported `CANCELLED by 1000`.
- Scope boundary: the real smoke submitted tiny wrapper/module-probe jobs only. It does not claim Gaussian or MD scientific lifecycle closure, parser success, qualification success, publication readiness, artifact promotion, product evidence packet construction, or scientific acceptance.
- Selected reuse path: reused current Chem Compute MCP authorization, remote scheduler, remote shell, and Slurm parser abstractions. VASP dedicated canonical submit behavior already used `--chdir`; the fix targets the generic scheduler/shell path that other agents used. No external code was copied and no dependency was added.
- Validation: focused wrapper tests covered bare sbatch blocking, unsafe semicolon `cd` blocking, workdir inference and `--chdir` injection, relative submit script verification, and `remote_job_detail` mismatch classification. The dedicated VASP `--chdir` submit-script regression, Ruff, py_compile, real Gaussian/MD wrapper smoke, authorized cancellation, and diff check are recorded in TEST_EVIDENCE. A slower Gaussian adjacent selector was stopped and is not used as evidence because this repair did not change the dedicated Gaussian submit wrapper.
- Process delta: slow point: generic scheduler helpers were easy to use as a low-level escape hatch around engine-specific submit wrappers; repeated work: real-run tasks repeatedly need to prove Slurm `WorkDir` after submission; reusable automation: the post-submit `scontrol` verification is now built into `remote_scheduler` instead of being a manual follow-up; proposed rule/script change: keep future real submit tools on `remote_scheduler` or engine-specific wrappers that expose `workdir`; apply now: yes.

## PLAN-B001 Core state models and authorization foundation

- Status: completed after RED/GREEN missing-slice tests, batch validation, touched Ruff, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for existing core authoritative state and authorization models, existing lit/ops/knowledge/VASP local slices, and fixture-only downstream preview boundaries. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, claim release, or capability promotion.
- Summary: the batch filled the planned local-only gaps for campaign mission seeding, ML dataset snapshot freezing, Gaussian route preview, and MD backend preview. Campaign reuses core authoritative state models through thin package-owned exports rather than duplicating a state center. ML/Gaussian/MD emit P0 fixture-local metadata objects with explicit no-remote/no-claim/no-final-success boundaries.
- Selected reuse path: reused existing Chem Compute Pydantic/DTO patterns, core state builders, package export conventions, and VASP preview boundary patterns. jobflow, MLflow, DVC, ASE, cclib, atomate2, custodian, MDAnalysis, and OpenMM were considered as OSS references or future adapter candidates only; no external code was copied and no dependency was added.
- Scope boundary: no RunHandle, remote submit receipt, filesystem materialization, network call, scheduler action, durable artifact/evidence store write from production code, Research OS capability promotion, accepted claim, scientific conclusion, publication readiness, or final success was added.
- Validation: RED batch baseline failed on missing `test_mission_service.py`; RED new-slice selector failed on missing package exports for campaign, ML, Gaussian, and MD. GREEN validation passed 12 new-slice tests and then the full PLAN-B001 focused selector passed 62 tests. Touched-file Ruff and repository contracts passed; code-review-graph reported low impact radius. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B001 grouped several missing local-only slices, so initial validation stopped at the first missing file; repeated work: future generated plans may need a preflight missing-file matrix before the first pytest run; reusable automation: `agent_task_queue.py claim` already exposes target/test paths and can be extended later to emit a missing-file checklist; proposed rule/script change: defer queue-check enhancement until repeated in another batch; apply now: no.

## PLAN-B002 Artifact provenance, mission service, source quality, and repair admission

- Status: completed after batch validation, touched Ruff, repository contract verification, queue completion, and final diff check.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B001 state/authorization DTOs and the already implemented local campaign, artifact/provenance, lit source-route, and repair-admission model surfaces. `start_task_context.py` does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, durable store writes, claim release, or capability promotion.
- Summary: the batch closed the first cross-package local evidence path after the state/authorization foundation. Artifact receipts and provenance events enforce local evidence ceilings; campaign mission seed receipts keep P0 local seed boundaries; source route and quality gate packages reject background-only sources for method/parameter evidence while preserving no-claim boundaries; repair admission, attempt, and reentry records stay fixture-local and reject final or accepted qualification states.
- Selected reuse path: reused existing Chem Compute Pydantic DTO/builders, package exports, source-route quality rules, repair contract boundaries, and core artifact/evidence contract references. jobflow, W3C PROV, DataCite, Crossref/OpenAlex, Open Policy Agent, Casbin, Cedar, custodian, and FireWorks were considered as behavior references or future adapter candidates only; no external code was copied and no dependency was added.
- Scope boundary: no RunHandle, remote submit receipt, network call, scheduler action, object-store/database write, durable artifact store, accepted claim, scientific conclusion, final success, publication readiness, repair mainline merge, or capability promotion was added.
- Validation: the full PLAN-B002 focused selector passed 28 tests. Touched-file Ruff and repository contracts passed. code-review-graph impact radius reported medium risk with 7 local model/service files affecting 4 additional files, mainly core exports/contracts. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: batch IDs are not accepted by `start_task_context.py`, so closeout context has to be interpreted from `AGENT_EXECUTION_PLAN` instead of the task-row gate output; repeated work: future batched execution will keep hitting this mismatch; reusable automation: extend `start_task_context.py` later to accept `PLAN-B###` and summarize claimed batch gates; proposed rule/script change: defer until the mismatch repeats in another batch to avoid expanding this closeout; apply now: no.

## PLAN-B003 Knowledge evidence and claim basics

- Status: completed after batch validation, source-anchor checks, touched Ruff, repository contract verification, queue completion, and final diff check.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B002 artifact/provenance receipt evidence and the existing knowledge evidence/claim DTO surface. `start_task_context.py` again does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, network calls, dependency adoption, scientific-default changes, durable store writes, external release, claim release, or capability promotion.
- Summary: the batch verified the first knowledge-layer local evidence and draft-claim path. `EvidenceRecordModel` binds fixture/local evidence to artifact and provenance refs with claim eligibility ceilings; `ClaimModel` stays in draft state with a qualification ceiling no higher than internal review support. Forbidden output fields and forbidden imports were checked absent from the target implementation.
- Selected reuse path: reused existing Chem Compute core evidence-level and claim-eligibility enums, Pydantic DTO builders, package exports, and the PLAN-B002 artifact/provenance boundary. The legacy anchor `legacy.ml.knowledge.evidence_paths` was checked as a behavior-reference mapping only; no legacy code was read or copied. No OSS dependency was required or added.
- Scope boundary: no RunHandle, remote submit receipt, accepted claim, scientific conclusion, external release, network call, scheduler action, durable evidence store, source-provider query, final success, publication readiness, or capability promotion was added.
- Validation: the full PLAN-B003 focused selector passed 10 tests. Touched-file Ruff and repository contracts passed. code-review-graph impact radius reported low risk with 2 local knowledge files affecting only the package export file. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: batch closeout repeatedly needs to restate that validated pre-existing code still counts only after queue completion and ledger evidence; repeated work: PLAN-B002 and PLAN-B003 both needed the same batch-ID limitation note for `start_task_context.py`; reusable automation: now the mismatch has repeated, the next process slice can extend `start_task_context.py` to accept `PLAN-B###` after a non-doc capability boundary is closed; proposed rule/script change: defer until the next batch because changing task tooling mid-closeout would touch shared process code; apply now: no.

## PLAN-B004 Research decision chain and taskgraph gate

- Status: completed after batch validation, source-anchor checks, generated queue rebuild, touched Ruff, repository contract verification, queue completion, and final diff check.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B002 local evidence path and PLAN-B003 knowledge draft-claim path. The batch validates an already implemented research-decision chain; `start_task_context.py` still does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, final input compilation approval, task execution approval, claim release, or capability promotion.
- Summary: the batch verified the required path from mission-derived `ResearchQuestion` through source needs, context package, candidate workflow generation, scoring, selected workflow, method/modeling/parameter decisions, `ResearchDecisionPackage`, campaign spec, and decision-bound workflow graph. The package can approve compilation into a decision-bound graph, but it keeps `execution_approved` and `final_input_compilation_approved` false and forbids direct final domain input or scientific conclusion outputs.
- Selected reuse path: reused existing Chem Compute campaign DTO/builders, lit source-quality gates, core workflow graph contracts, and local Pydantic patterns. Crossref/OpenAlex, pymatgen, ASE, atomate2/jobflow, custodian, OpenMM/GROMACS/LAMMPS, DVC, and MLflow remain behavior or future-adapter references only; no external code was copied and no dependency was added.
- Scope boundary: no final domain input, RunHandle, remote submit receipt, scheduler action, object-store/database write, real compute authorization, accepted claim, scientific conclusion, external release, publication readiness, or capability promotion was added.
- Validation: the full PLAN-B004 focused selector passed 24 tests. `agent_task_queue.py build --write`, touched-file Ruff, repository contracts, and code-review-graph impact radius all passed; code-review-graph reported low risk with campaign exports and VASP preview bridge as affected files. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: validated pre-existing batch code still requires manual source-anchor and ledger closeout work; repeated work: batch-ID context limitation has now appeared in three consecutive batch closeouts; reusable automation: extending `start_task_context.py` for `PLAN-B###` is justified, but PLAN-B005 already targets execution contracts and shared process surfaces; proposed rule/script change: fold batch-aware context support into the next suitable process/tooling boundary instead of this B004 commit; apply now: no.

## PLAN-B005 Execution, gates, state machine, and package contracts

- Status: completed after adding missing core package contracts, focused B005 validation, queue rebuild, touched Ruff, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B001 state/authorization DTOs, PLAN-B002 local artifact/provenance evidence, PLAN-B003 knowledge evidence ceilings, PLAN-B004 research-decision-to-TaskGraph path, existing StateCenter/TaskCenter/no-op runner gates, and existing CLI dry-run receipts. `start_task_context.py` still does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, durable store writes, claim release, or capability promotion.
- Summary: the batch filled the missing core execution data package contract surface. `chem_compute_core.contracts` now exposes `ExecutionPackage`, `CollectionPackage`, `EvidencePackage`, `ReportPackage`, `HandoffPackage`, `ReviewPackage`, and `NegativeResultPackage` plus their bounded enum families. The models preserve the design minimum fields for authorization ticket refs, materialized inputs, collection plans, evidence levels, claim ceilings, report qualification, handoff/review decisions, and explicit negative-result claim prohibitions.
- Selected reuse path: reused existing Chem Compute Pydantic DTO patterns, `DomainRef`, artifact roles, evidence levels, claim eligibility ceilings, package export conventions, StateCenter/TaskCenter forbidden-output boundaries, and no-op runner admission tests. Pydantic and JSON Schema concepts were treated as existing dependency/standard schema references only; no external code was copied, no dependency was added, no network provider was called, and no legacy package was imported.
- Scope boundary: no persistent StateCenter/TaskCenter service, queue consumer, runner dispatch, remote submit receipt, run handle issuance, artifact/provenance store write, evidence-ledger write, database/object-store write, final input approval, accepted claim, scientific conclusion, final success, publication readiness, or capability promotion was added.
- Validation: the package-contract focused test passed 6 tests. The full B005 focused selector passed 40 tests. Touched-file Ruff passed. `python tools/agent_task_queue.py build --write` completed, repository contracts verified, `start_task_context.py --task-id PLAN-B005` reported the known batch-ID limitation while confirming design index/code graph/Serena availability, and code-review-graph reported a medium impact radius across core exports/contracts and nearby artifact/model helpers. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: generated batches can point to design fields that exist only in plan anchors, so fixed-text absence scans remain important before closing a batch as "already implemented"; repeated work: batch-ID context limitation has appeared across B002-B005; reusable automation: `start_task_context.py` should accept `PLAN-B###` and summarize claimed batch gates; proposed rule/script change: defer to a dedicated process/tooling batch or an explicit queue item because B005 target files do not include `tools/` and changing shared startup tooling here would mix implementation risks; apply now: no.

## PLAN-B006 Common literature, structure, conversion, and reference-state capabilities

- Status: completed after RED/GREEN common-contract tests, adjacent governance/knowledge regression tests, touched Ruff, queue rebuild, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision packages, PLAN-B005 execution data package contracts, existing lit source-route/source-quality rules, existing knowledge evidence ceilings, and existing core `DomainRef`/evidence/claim-boundary models. The batch source design files are represented by generated plan anchors rather than materialized design-doc files in this working tree. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, durable store writes, claim release, or capability promotion.
- Summary: the batch filled the common cross-engine contract layer needed before domain preview work. `chem_compute_core.contracts` now exposes `KnowledgeBindingPackage`, `CanonicalStructure`, `CanonicalMolecule`, `ConversionReceipt`, `TopologyReviewPacket`, and `ConsistencyCheck`; `ReferenceState` now carries optional source object, reference value, unit system, condition, and consistency-policy refs. `chem_compute_lit.SourceRoutePackage` keeps its existing fields while also exposing the design fields for route package ID, query context, selected provider, entitlement requirement, quality policy, and output kind.
- Selected reuse path: reused existing Chem Compute Pydantic DTO patterns, `DomainRef`, `GateStatus`, `EvidenceLevel`, `ClaimEligibility`, package export conventions, lit source-route builders, and knowledge evidence ceiling rules. Pydantic remains the existing schema dependency. No external code was copied, no dependency was added, no network provider was called, and no legacy package was imported.
- Scope boundary: no source-provider query, document download, knowledge-index writeback, structure-provider call, coordinate conversion engine, topology inference engine, unit conversion runtime, persistent reference-state store, artifact/evidence store write, final domain input approval, accepted claim, scientific conclusion, final success, publication readiness, or capability promotion was added.
- Validation: the initial RED selector failed during collection on missing `CanonicalMolecule`. The GREEN core/lit focused selector passed 15 tests. Adjacent scientific-governance and knowledge evidence tests passed 10 tests. Touched-file Ruff passed. `python tools/agent_task_queue.py build --write` completed, repository contracts verified, and code-review-graph reported high impact for shared core contract files. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B006 source design bodies were not materialized as files in the repository, so implementation had to rely on generated plan anchors plus already gathered field summaries; repeated work: batch-ID context limitations and generated-anchor-only docs now affect multiple batches; reusable automation: a future queue/context tool should surface design section excerpts or report absent source files before editing; proposed rule/script change: defer to a process/tooling batch because this code batch targets shared contracts, not task tooling; apply now: no.

## PLAN-B007 Domain preview intake for VASP, Gaussian, MD, and ML

- Status: completed after validating the planned local preview/intake selectors, queue rebuild, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision packages, PLAN-B005 execution contracts, and PLAN-B006 common source/structure/consistency contracts. The batch validated existing domain-local preview surfaces rather than adding new code. It did not perform real compute, remote mutation, dependency adoption, scientific-default changes, final input approval, durable store writes, claim release, or capability promotion.
- Summary: the batch verified fixture-local domain preview/intake behavior across ML dataset freeze, VASP task-family intake, VASP input preview/materialization readiness, Gaussian route preview, and MD backend preview. These surfaces preserve P0/dry-run boundaries, avoid run handles or remote submit receipts, reject ambiguous or incomplete requests, and keep VASP final input materialization blocked pending explicit approval and authorization.
- Selected reuse path: reused existing Chem Compute package-owned preview DTOs/builders, core authorization and materialized-input contracts, and fixture-based tests. No OSS dependency was adopted, no external provider/runtime was invoked, and no legacy package was imported.
- Scope boundary: no final VASP/Gaussian/MD/ML execution path, no filesystem input materialization, no run directory creation, no scheduler submission, no trajectory/result artifact creation, no source-provider call, no production dataset registry write, no artifact/evidence store write, no accepted claim, no scientific conclusion, no final success, publication readiness, or capability promotion was added.
- Validation: the full PLAN-B007 focused selector passed 43 tests. `python tools/agent_task_queue.py build --write` completed and repository contracts verified. `start_task_context.py --task-id PLAN-B007` reported the known batch-ID limitation while confirming design index and graph availability. code-review-graph reported high impact for the domain preview target files, matching the shared downstream surface. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: several planned local preview slices were already implemented by earlier batches, so B007 closeout was mainly evidence consolidation and queue completion; repeated work: generated execution batches can require closing already-green code surfaces; reusable automation: a queue closeout helper could detect all-green validation and draft a concise evidence checklist; proposed rule/script change: defer to a tooling/process batch to avoid mixing it with domain preview closeout; apply now: no.

## PLAN-B014 Legacy and OSS decision map before deep domain extraction

- Status: completed after locking cross-domain source, OSS, and legacy reuse decisions, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was a governance `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B002 local evidence/source-quality foundations and existing source/OSS/legacy registries. No new legacy source files were inspected, no external provider was called, no dependency was adopted, and no production code was changed.
- Summary: the batch added a Source Registry gate for domain extraction, an OSS decision-map row, and a legacy reuse decision-map row. The decision locks future VASP/Gaussian/MD/ML work to current Chem Compute contracts and registered provider IDs by default, while treating mature OSS packages and user-owned legacy tools as future adapter/behavior-reference candidates that still require package-specific gates before adoption.
- Selected reuse path: reuse current Chem Compute core/package contracts, registered provider metadata, and existing legacy inventory decisions. Future domain tasks may adopt mature scientific libraries only through owner-package adapters after license, maintenance, dependency, test, and boundary checks. Legacy tools may contribute parser/input/recovery/fixture behavior only after classification; old architectures remain rejected.
- Scope boundary: no code implementation, no live provider query, no source download, no dependency installation, no legacy code copy/import, no runner/scheduler/store adoption, no scientific default change, no claim release, no final success, and no capability promotion occurred.
- Validation: `python tools/agent_task_queue.py build --write` completed, repository contracts verified, `git diff --check` passed with line-ending warnings only, and `start_task_context.py --task-id PLAN-B014` reported the known batch-ID limitation while confirming design index and graph availability. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: governance batches rely on generated design anchors whose source bodies are not materialized in this repo; repeated work: the same provider/OSS/legacy boundary language is now repeated across closeouts; reusable automation: a future ledger helper could generate a domain-decision map from SOURCE_REGISTRY and existing reuse ledgers; proposed rule/script change: defer to a tooling/process batch because this closeout intentionally changes only governance registries; apply now: no.

## PLAN-B008 VASP full domain implementation sequence

- Status: completed after adding a fixture-local VASP domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B005 execution/materialized-input contracts, PLAN-B006 common structure contracts, PLAN-B007 VASP task-family/input-preview/parser surfaces, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for local no-write VASP package APIs only. No final input, real compute, remote mutation, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_vasp` now exposes a local domain-chain preview across `structure_ops`, `preflight`, `execution_preview`, `parse`, `analyze`, and `recovery`. The chain carries a canonical periodic structure through structure-role preview, blocked local preflight, blocked execution descriptor preview, OSZICAR parser-replay packaging, engineering-only analysis gating, and recovery-review proposals while keeping all side effects disabled.
- Selected reuse path: reused current Chem Compute VASP task-family/input-preview/materialization preflight/parser replay contracts and core `GateResult`, `ParsedResult`, `AnalysisResult`, `RecoveryPlan`, `CanonicalStructure`, and authorization/materialized-input DTOs. `pymatgen`, `ASE`, and `custodian` remain future adapter/dependency candidates for real structure transforms, VASP I/O, and recovery handlers; no dependency was adopted. Existing legacy VASP rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no POSCAR/INCAR/KPOINTS/POTCAR final rendering, no POTCAR selection/content rendering, no filesystem materialization, no run directory creation, no scheduler submission, no runner dispatch, no remote read/write, no artifact/evidence store write, no accepted claim, no scientific conclusion, no final success, publication readiness, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 4 tests. The full VASP package selector passed 29 tests. Touched Ruff passed. `python tools/agent_task_queue.py build --write` completed, repository contracts verified, and code-review-graph reported low impact limited to VASP package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B008 is broad enough to tempt final-input or real-compute shortcuts, so the safe implementation window had to be explicitly narrowed to local no-write APIs; repeated work: VASP boundary strings are repeated across modules; reusable automation: a future VASP boundary constants helper could consolidate forbidden outputs and side effects after adjacent domain batches settle; proposed rule/script change: defer because extracting shared constants now would touch existing stable modules unnecessarily; apply now: no.

## PLAN-B009 Gaussian full domain implementation sequence

- Status: completed after adding a fixture-local Gaussian domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B006 canonical molecule/common contracts, PLAN-B007 Gaussian route-preview surface, existing Gaussian toolkit parser/recovery behavior, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for local no-write Gaussian package APIs only. No final input materialization, real compute, remote mutation, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_gaussian` now exposes a local domain-chain preview across `molecule_ops`, `input_preview`, `preflight`, `execution_preview`, `parse`, `thermochemistry`, and `recovery`. The chain carries a canonical molecule through charge/spin preview, no-write GJF/input preview, blocked local preflight, blocked execution descriptor preview, Gaussian log parser-replay packaging, engineering-only thermochemistry gating, TS/IRC route keyword preview, and recovery-review proposals while keeping all side effects disabled.
- Selected reuse path: reused current Chem Compute Gaussian route-preview contracts, core `CanonicalMolecule`, `GateResult`, `ParsedResult`, `AnalysisResult`, `RecoveryPlan`, `ArtifactReceipt`, `EvidenceRecord`, and existing Gaussian toolkit parser/recovery behavior. `cclib`, RDKit, and ASE remain future adapter/dependency candidates for real parsing, molecule handling, and input tooling; no dependency was adopted. Existing legacy Gaussian rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no final GJF/com materialization, no geometry write, no filesystem materialization, no run directory creation, no scheduler submission, no runner dispatch, no remote read/write, no artifact/evidence store write, no accepted claim, no thermochemistry or reaction-profile conclusion, no final success, publication readiness, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 3 tests. The route-preview selector first failed on missing `irc` support, then passed 5 tests after adding TS/IRC route keywords. The full Gaussian package selector passed 10 tests. Touched Ruff passed. Queue build completed, repository contracts verified, and code-review-graph reported low impact limited to Gaussian package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B009 had to preserve useful existing `toolkit.py` behavior without making that large dictionary API the new primary product surface; repeated work: VASP and Gaussian local-domain chains share similar boundary enforcement language; reusable automation: after MD/ML domain batches settle, a shared internal test helper for no-write/no-submit/no-claim assertions could reduce repeated test code; proposed rule/script change: defer until at least one more domain batch proves the pattern; apply now: no.

## PLAN-B010 MD full domain implementation sequence

- Status: completed after adding a fixture-local MD domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B006 scientific-system/topology/evidence/common contracts, PLAN-B007 MD backend preview surface, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for local no-write MD package APIs only. No final protocol approval, real compute, remote mutation, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_md` now exposes a local domain-chain preview across `system_prepare`, `protocol_compile`, `preflight`, `execution_preview`, `trajectory_index`, `analyze`, and `recovery`. The chain carries a `ScientificSystem`, topology review, backend preview, and protocol parameters through system preparation preview, blocked materialization/execution preflight, blocked execution descriptor preview, trajectory metrics parser-replay packaging, engineering-only diffusion analysis gating, and recovery-review proposals while keeping all side effects disabled.
- Selected reuse path: reused current Chem Compute MD backend preview contracts, core `ScientificSystem`, `TopologyReviewPacket`, `GateResult`, `ParsedResult`, `AnalysisResult`, `RecoveryPlan`, `ArtifactReceipt`, `EvidenceRecord`, and package-owned Pydantic DTO patterns. OpenMM, MDAnalysis, MDTraj, GROMACS, and LAMMPS remain future adapter/dependency candidates for real protocol materialization, execution, and trajectory analysis; no dependency was adopted. Existing legacy MD rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no final MD protocol approval, no topology or trajectory materialization, no filesystem write, no run directory creation, no scheduler submission, no runner dispatch, no remote read/write, no artifact/evidence store write, no accepted diffusion or transport-property claim, no scientific conclusion, no final success, publication readiness, dependency adoption, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 3 tests. The full MD package selector passed 7 tests. Touched Ruff passed. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact limited to MD package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: MD result language can easily overstate short trajectory fixture metrics as diffusion evidence, so tests and DTOs had to keep parser replay separate from statistical readiness; repeated work: VASP, Gaussian, and MD local-domain chains now share no-write/no-submit/no-claim boundary patterns; reusable automation: a small shared assertion helper could reduce repeated forbidden-output checks after the remaining domain batches settle; proposed rule/script change: defer until the next domain batch confirms the common pattern without forcing cross-package refactors; apply now: no.

## PLAN-B011 ML full domain implementation sequence

- Status: completed after adding a fixture-local ML domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B007 dataset freeze surface, PLAN-B014 reuse governance, and existing Chem Compute core evidence/gate contracts. The allowed action mode was `implementation_allowed` for local no-run ML package APIs only. No training, benchmark execution, external evaluation request, model registry write, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_ml` now exposes a local domain-chain preview across `input_objects`, `training_preview`, `active_learning`, `analyze`, and `recovery`. The chain carries a frozen dataset snapshot, research question, target/feature/split specs, training profile, benchmark fixture, and candidate pool through input-object preview, feature/training/evaluation preview, active-learning ranking bridge, model-prediction evidence record, proposal-only analysis gate, and recovery-review proposals while keeping all training, registry, and external-evaluation side effects disabled.
- Selected reuse path: reused current Chem Compute dataset freeze behavior, core `GateResult`, `EvidenceRecord`, `AnalysisResult`, `RecoveryPlan`, and package-owned Pydantic DTO patterns. scikit-learn, Optuna, Chemprop, DeepChem, MLflow, and DVC remain future adapter/dependency candidates for real training, tuning, registry, and data-versioning tasks; no dependency was adopted. Existing legacy ML rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no real training, benchmark execution, external evaluation request or collection, model registry write, production model registration, network call, scheduler submission, runner dispatch, artifact/evidence store write, accepted model or scientific claim, final success, publication readiness, dependency adoption, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 3 tests. The full ML package selector passed 7 tests. Touched Ruff passed. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact limited to ML package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: ML fixture rankings are easy to overstate as benchmark success or model readiness, so the implementation had to distinguish input/training previews, model-prediction evidence, and accepted claims; repeated work: VASP, Gaussian, MD, and ML domain chains now share no-side-effect boundary patterns; reusable automation: shared test helpers for forbidden outputs and qualification ceilings would reduce repeated test setup after the remaining batches settle; proposed rule/script change: defer to avoid cross-package refactors inside the ML batch; apply now: no.

## PLAN-B012 interfaces, projection, and report wording surface

- Status: completed after adding a local read-only projection/report surface, validating CLI and ops packages, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B005 execution/report/negative-result contracts, PLAN-B007 domain-preview evidence, PLAN-B014 reuse governance, existing campaign dry-run receipt payloads, and current CLI/ops package boundaries. The allowed action mode was `implementation_allowed` for local read-only projection/report JSON only. No Web/API server runtime, authoritative state write, event queue, runner dispatch, scheduler submission, durable store write, dependency adoption, scientific-default change, claim release, external report publication, or capability promotion was allowed.
- Summary: `chem_compute_ops` now builds an ops-owned projection surface from an existing campaign dry-run receipt, and `chem-compute ops projection` prints that surface as JSON. The payload contains MissionProjection, NodeProjection, ReportProjection, API endpoint-shape, result-wording guardrails, negative-result wording template, authoritative refs, optional module statuses, and qualification ceilings.
- Selected reuse path: reused current Chem Compute dry-run receipt payloads, knowledge projection refs, Typer CLI style, and local dict/Pydantic DTO serialization conventions. Typer, Pydantic, and FastAPI/OpenAPI were checked as OSS/reference options; no new dependency, API server, or third-party runtime object was adopted. Existing legacy dashboard/report rows and design anchors were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no persistent projection service, no Web/API endpoint implementation, no UI state machine, no authoritative state mutation, no runner or scheduler side effect, no artifact/evidence persistence, no accepted claim, no external release packet, no scientific conclusion, no dependency adoption, and no capability promotion was added.
- Validation: the new CLI projection test first failed on missing `ops` command, then passed. The full CLI package selector passed 13 tests, the full ops package selector passed 14 tests, and touched Ruff passed. Queue build completed, repository contracts verified before and after queue completion, and diff check completed with only known line-ending warnings in execution ledgers. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: this slice needed several ledger updates because projection/report output changes user-facing contract language; repeated work: dry-run receipt surfaces repeatedly need forbidden-wording and no-side-effect assertions; reusable automation: a shared projection/wording assertion helper could reduce future Web/API tests once PLAN-B015 fixture packs exist; proposed rule/script change: defer until the fixture-example batch proves the helper shape; apply now: no.

## PLAN-B013 storage, event replay, lifecycle, and long-running operations

- Status: completed after adding local lifecycle event and replay planning contracts, validating the affected package surfaces, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B005 execution package contracts, PLAN-B012 projection/report boundaries, existing core authorization side-effect levels, current Chem Compute Pydantic/export patterns, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for P0 local contract builders only. No metadata database, object store, vector index, event bus, queue consumer, runner dispatch, remote mutation, dependency adoption, scientific-default change, claim release, final success, or capability promotion was allowed.
- Summary: `chem_compute_core` now exposes lifecycle event and storage placement builders that preserve authoritative refs, artifact receipt refs, idempotency keys, future storage planes, and no-write boundaries. `chem_compute_ops` now exposes a projection-rebuild-only event replay planner that deduplicates events by idempotency key, blocks unrequested topics, carries authoritative/artifact refs, and emits only a future projection-consumer action without replaying side effects.
- Selected reuse path: reused current Chem Compute core/ops DTO patterns, side-effect levels, and projection boundaries. Temporal, AiiDA, NATS JetStream, PostgreSQL, MinIO/S3, and Qdrant were checked as official/OSS behavior references and future adapter candidates; no dependency or infrastructure service was adopted. Existing legacy state/replay/storage/dashboard rows and design anchors were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no persistent StateCenter/TaskCenter service, no PostgreSQL/object-store/vector-store/cache/UI write, no event-bus publish, no queue consumer, no projection truth update, no runner or scheduler side effect, no remote read/write, no artifact/evidence persistence, no accepted claim, no scientific conclusion, no final success, dependency adoption, or capability promotion was added.
- Validation: the new lifecycle and replay tests first failed because the lifecycle event module was missing, then passed with 3 core tests and 2 ops tests. The full ops package selector passed 16 tests, and touched Ruff passed after mechanical import/`__all__` sorting. An optional full core package selector was stopped after slow progress and is not counted as pass evidence. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported high impact because package exports changed. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: broad core package tests are still too slow for this batch style and can outlive useful feedback, while targeted selectors and repository contracts gave the needed evidence; repeated work: lifecycle/replay/storage boundary language now appears across ledgers and tests; reusable automation: a future focused selector manifest for each `PLAN-B###` batch could avoid accidentally starting oversized package tests; proposed rule/script change: defer to a queue/tooling batch so this capability slice stays limited to lifecycle/replay contracts; apply now: no.

## PLAN-B015 fixtures, examples, payload libraries, and acceptance packs

- Status: completed after adding a cross-package fixture payload index, validating payload coverage and owner contract selectors, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B008 through PLAN-B012 owner contracts, existing root fixtures, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for fixture/index metadata and tests only. No production code change, provider call, external dataset download, durable store write, dependency adoption, scientific-default change, claim release, final success, or capability promotion was allowed.
- Summary: `fixtures/payload_library_index.json` now indexes every root fixture payload with owner package, payload kind, contract refs, validation command, authoritative refs, side-effect level, and qualification ceiling. `packages/chem_compute_core/tests/test_payload_library_index.py` verifies the index covers all root fixtures, parses JSON/CSV payloads, keeps P0/no-success/no-claim boundaries, and ties indexed entries to the acceptance-pack validation commands.
- Selected reuse path: reused existing repo fixtures and owner contract tests. No external fixture framework, schema registry, DVC/data-versioning dependency, provider client, or legacy manifest architecture was adopted. Existing legacy/example decisions were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no production model ownership, no schema registry, no fixture generation engine, no provider download, no artifact/evidence store write, no event bus, no runner dispatch, no final input approval, no accepted claim, no scientific conclusion, no final success, dependency adoption, or capability promotion was added.
- Validation: the payload-library index test passed 3 tests. The combined owner contract selector passed 78 tests. Touched Ruff passed after a mechanical import ordering fix. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact with no production nodes affected. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: B015's source design files are generated/indexed but not physically present in this checkout, so fixture scope had to be inferred from execution-plan anchors and existing owner tests; repeated work: owner validation command lists are duplicated between the plan and the fixture index; reusable automation: future queue tooling could emit a machine-readable validation-command pack for each batch; proposed rule/script change: defer to a queue/tooling batch, because adding generator logic during a fixture metadata slice would broaden scope; apply now: no.

## PLAN-B016 audit reconciliation and maintenance

- Status: completed after adding a tested audit reconciliation record, validating coverage against `AGENT_EXECUTION_PLAN.json`, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` maintenance batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B001 state/authorization seeds, PLAN-B014 reuse governance, completed PLAN-B008 through PLAN-B015 owner evidence, and generated PLAN-B016 raw-audit source anchors. The allowed action mode was `maintenance_reconciliation_allowed` for documentation/test metadata only. No production code change, live environment refresh, provider call, dependency adoption, legacy source inspection, real compute, public contract change, scientific-default change, claim release, final success, or capability promotion was allowed.
- Summary: `docs/execution/AUDIT_RECONCILIATION.md` now records every PLAN-B016 raw audit source anchor, including all `indexed_missing` JSON/TXT inventory entries, as historical audit input and implementation-context evidence rather than current runtime truth. `packages/chem_compute_core/tests/test_audit_reconciliation.py` mechanically checks that all missing-index anchors from the execution plan are covered and that no-refresh/no-run/no-promotion boundaries remain explicit.
- Selected reuse path: reused generated execution-plan anchors, completed batch evidence, and current Chem Compute owner contract tests. No external audit framework, dependency scanner, provider client, live inventory runner, or legacy inventory architecture was adopted. Existing legacy/reuse rows were used as behavior/reference and rejection evidence only; no legacy source file was inspected or copied.
- Scope boundary: no production code change, no dependency installation, no provider call, no live source download, no current environment proof, no SSH/SLURM, no remote mutation, no database/object-store write, no public contract change, no scientific default change, no accepted claim, no final success, and no capability promotion was added.
- Validation: the new audit reconciliation selector passed 2 tests. The combined PLAN-B016 owner contract selector passed 66 tests. Touched Ruff passed after a mechanical import ordering fix. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact with no production nodes affected. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: B016 had many raw audit anchors where generated plan coverage is available but most JSON/TXT source bodies are intentionally stale snapshots; repeated work: maintenance batches repeatedly need wording that separates historical audit input from runtime proof; reusable automation: future queue tooling could emit an indexed-missing reconciliation table from the execution plan; proposed rule/script change: defer because this batch is the final planned maintenance closeout and generator work would be broader than the reconciliation objective; apply now: no.

## SYS-P001 reality audit and production gap ledger

- Status: completed after classifying every completed `PLAN-B001` through `PLAN-B016` ledger row by evidence maturity, creating the production gap ledger, adding a false-completion guard, validating repository contracts, and releasing the first production implementation windows.
- Operator: codex.
- Readiness note: this was a system-completion governance package from `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md/json`. The package had no hard gate, performed no real compute, changed no scientific defaults, adopted no dependency, and promoted no capability. It intentionally treats `AGENT_EXECUTION_PLAN` as a design coverage index, not as production completion evidence.
- Summary: the audit shows that historical `PLAN-B###` work provides local contracts, previews, fixture evidence, and selected no-side-effect local implementations. None of those rows proves production runner execution, durable stores, real queue/remote operation, claim release, or capability promotion. The resulting gap ledger maps those missing production behaviors to the next `SYS-P###` / `SYS-T####` work.
- Source anchors: `01_总系统/01_总系统主骨架.md:15`; `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`; `07_附录/18_典型端到端场景详链.md:5`.

### PLAN-B evidence maturity inventory

| PLAN batch | Maturity classification | Evidence link | Classification basis | Production completion boundary |
|---|---|---|---|---|
| PLAN-B001 | local implementation | `TEST-0589`; `INIT-0189` | Local core/campaign/ML/Gaussian/MD model and preview slices passed focused tests. | No durable store, real compute, claim release, final success, or capability promotion. |
| PLAN-B002 | local implementation | `TEST-0590`; `INIT-0190` | Local artifact/provenance, source-quality, mission seed, and repair admission path passed focused tests. | No durable artifact store, object/database write, repair mainline merge, final success, or promotion. |
| PLAN-B003 | local implementation | `TEST-0591`; `INIT-0191` | Knowledge evidence and draft-claim DTO path passed local evidence tests. | Draft-only claims; no durable evidence store, source-provider query, accepted claim, release, or promotion. |
| PLAN-B004 | local implementation | `TEST-0592`; `INIT-0192` | Research decision package and decision-bound graph path passed campaign tests. | Execution approval and final input approval remain false; no real execution, claim release, or promotion. |
| PLAN-B005 | contract | `TEST-0593`; `INIT-0193` | Core execution, collection, evidence, report, handoff, review, and negative-result DTO contracts passed contract tests. | No persistent state service, runner dispatch, store write, final input approval, accepted claim, or promotion. |
| PLAN-B006 | contract | `TEST-0594`; `INIT-0194` | Common knowledge binding, canonical object, conversion, topology, consistency, and source-route contracts passed focused tests. | No real provider query, conversion engine, persistent reference-state store, final domain input approval, or promotion. |
| PLAN-B007 | preview | `TEST-0597`; `INIT-0195` | Existing VASP/Gaussian/MD/ML local preview and intake surfaces passed planned selectors. | No final input materialization, run directory, scheduler submission, artifact store write, final success, or promotion. |
| PLAN-B008 | preview | `TEST-0599`; `INIT-0197` | VASP fixture-local domain-chain preview passed package tests. | No final VASP input, POTCAR selection/content, filesystem materialization, scheduler submit, claim release, or promotion. |
| PLAN-B009 | preview | `TEST-0600`; `INIT-0198` | Gaussian fixture-local domain-chain preview passed package and route tests. | No final Gaussian input materialization, scheduler submit, thermochemistry claim release, final success, or promotion. |
| PLAN-B010 | preview | `TEST-0601`; `INIT-0199` | MD fixture-local domain-chain preview passed package tests. | No final MD protocol approval, topology or trajectory materialization, runner dispatch, accepted diffusion claim, or promotion. |
| PLAN-B011 | preview | `TEST-0602`; `INIT-0200` | ML fixture-local domain-chain preview passed package tests. | No training run, benchmark execution, external evaluation, model registry write, accepted claim, or promotion. |
| PLAN-B012 | preview | `TEST-0603`; `INIT-0201` | Read-only ops projection and CLI report wording surface passed CLI/ops tests. | No Web/API runtime, authoritative state mutation, durable store write, external release, final success, or promotion. |
| PLAN-B013 | contract | `TEST-0604`; `INIT-0202` | Local lifecycle event, storage placement, and replay planning contracts passed focused tests. | No database/object/vector/message-bus write, queue publish, runner dispatch, durable store write, or promotion. |
| PLAN-B014 | contract | `TEST-0598`; `INIT-0196` | Source, OSS, and legacy reuse governance decisions passed repository contract checks. | No provider call, dependency adoption, legacy import/copy, runner/store adoption, real compute, or promotion. |
| PLAN-B015 | fixture | `TEST-0605`; `INIT-0203` | Fixture payload library index and owner contract selectors passed. | Fixture metadata only; no production code, provider call, durable store write, final success, or promotion. |
| PLAN-B016 | fixture | `TEST-0606`; `INIT-0204` | Historical audit reconciliation record and owner contract selector passed. | Maintenance-only reconciliation; no current environment proof, public contract change, final success, or promotion. |

## SYS-T0005 current model coverage audit

- Status: completed after adding a private, non-exported core model coverage audit and a focused contract test that fixes the current implemented, partial, and missing model-field inventory.
- Operator: codex.
- Readiness note: this is the first `SYS-P002` system-completion task from `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md/json`. The task has no hard gate and is limited to auditing current model coverage. It intentionally does not implement `SYS-T0006` schema version registry work because that next task crosses a public-contract hard gate.
- Summary: `chem_compute_core._model_coverage_audit` maps Mission, Campaign, TaskGraph, TaskNode, ExecutionAttempt, Artifact, EvidencePackage, and ResultPackage against the field dictionary, legal reference matrix, and minimum template anchors. Mission, Campaign, TaskGraph, and EvidencePackage are recorded as implemented; TaskNode, ExecutionAttempt, and Artifact are partial; ResultPackage remains missing as an authoritative model. The audit is not exported from `chem_compute_core.__all__`.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Scope boundary: no existing DTO fields changed, no package public export changed, no schema version registry, no reference validator, no serialization contract, no real compute, no remote mutation, no dependency adoption, no scientific-default change, no durable store write, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0608` records the RED missing-audit-module failure, the GREEN 11-test core contract selector, touched Ruff, private module py_compile, structured queue checks, text checks, repository contracts, and diff check.

## SYS-T0006 shared DTO schema version registry

- Status: completed after adding a public core contract registry for shared DTO schema versions and focused tests for current-version acceptance plus unknown-schema/version rejection.
- Operator: codex.
- Readiness note: this was split from `SYS-T0005` because it crosses the `public_contract_change` hard gate. The task changes `chem_compute_core.contracts` only, uses existing Pydantic contract patterns, adopts no dependency, and performs no real side effects.
- Summary: `contracts.py` now exposes `SchemaCompatibility`, `SchemaVersionRegistration`, `registered_schema_versions`, and `validate_registered_schema_version`. Execution, collection, evidence, report, handoff, review, and negative-result package schemas are registered at current version `v1`; `v0` migration placeholders are recorded as non-executing metadata; unknown schema IDs and unsupported versions raise `ValueError`.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Reuse decision: reused current Chem Compute/Pydantic DTO patterns. JSON Schema remains a future export/reference candidate, but this task adds no schema engine, no dependency, and no generated schema files.
- Scope boundary: no package root export change, no automatic migration execution, no projection-safe serialization contract, no reference graph validator, no real compute, no remote mutation, no durable registry/store write, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0609` records the RED missing-registry failure, the GREEN 12-test core contract selector, touched Ruff, contracts py_compile, structured queue checks, text checks, repository contracts, and diff check.

## SYS-T0007 authoritative reference graph validator

- Status: completed after adding an in-memory core contract validator for legal authoritative references, declared object refs, orphan refs, and directed cycles.
- Operator: codex.
- Readiness note: this is the third `SYS-P002` task and has no hard gate. It depends only on `SYS-T0006`, keeps the implementation inside `chem_compute_core.contracts`, and adds no dependency or persistent state behavior.
- Summary: `contracts.py` now exposes `AuthoritativeReference` and `AuthoritativeReferenceGraph`. The graph validator enforces the core object legal-reference matrix for Mission, Campaign, TaskGraph, Node/TaskNode, ExecutionAttempt, Artifact, EvidenceRecord/EvidencePackage, Claim, and RepairAttempt families; invalid object type pairs, orphan sources/targets, duplicate object refs, and directed cycles fail with actionable messages. Valid graphs round-trip through Pydantic validation.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Reuse decision: reused existing `DomainRef` and Pydantic model validators. NetworkX or graph databases remain future candidates for graph analytics or persistence, but are not adopted for this deterministic contract check.
- Scope boundary: no persistent graph store, no authoritative state write, no automatic ref inference, no projection-safe serialization contract, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0610` records the RED missing-reference-graph failure, the GREEN 13-test core contract selector, touched Ruff, contracts py_compile, structured queue checks, text checks, repository contracts, and diff check.

## SYS-T0008 projection-safe serialization and SYS-P002 closeout

- Status: completed after adding projection-safe serialization for registered shared DTOs and closing the `SYS-P002` authoritative model/schema package.
- Operator: codex.
- Readiness note: this task crossed the `public_contract_change` hard gate and was handled as its own scoped commit. It depends only on `SYS-T0007`, keeps the implementation in `chem_compute_core.contracts`, and adopts no serializer dependency.
- Summary: `contracts.py` now exposes `PROJECTION_SAFE_PAYLOAD_SCHEMA_VERSION` and `projection_safe_dump`. The helper validates schema ID/version through the core schema registry, emits a stable JSON-safe envelope, defaults to contract schema version `v1`, and lets callers explicitly hide fields not meant for CLI/API/report projection. Completing this task closes `SYS-T0005` through `SYS-T0008`; `GAP-001` is closed by `INIT-0209`.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Reuse decision: reused existing Pydantic `model_dump(mode="json")` behavior and the new core schema registry. No marshmallow/dataclasses-json/JSON Schema engine or projection store was adopted.
- Scope boundary: no package root export change, no schema migration execution, no persistent projection store, no report semantics approval, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0611` records the RED missing-projection API failure, the GREEN 14-test core contract selector, touched Ruff, contracts py_compile, structured queue/plan checks, text checks, repository contracts, and diff check.
- Process delta: slow point: repeated manual queue/ledger edits remain the main risk; repeated work: each `SYS-P002` task required similar status, evidence, interface, component, and OSS rows; reusable automation: a future queue-completion helper could update task/package status and scaffold evidence rows together; proposed rule/script change: defer because the next package has a different authorization-side-effect risk profile and a generic writer would need careful schema checks; apply now: no.

## SYS-T0009 side-effect entrypoint audit

- Status: completed after adding a private side-effect entrypoint audit for current `packages/` and `tools/` paths.
- Operator: codex.
- Readiness note: this task has no hard gate and is audit-only. It intentionally does not implement `SYS-T0010` authorization ticket behavior because that next task crosses the `authorization_behavior` hard gate.
- Summary: `_side_effect_entrypoint_audit.py` records the current CLI, runner, queue, storage, compute, remote, authorization, and developer-tooling entrypoint families. Each record includes source refs, side-effect level, mutation/resource flags, whether authorization is required, current gate status, and the follow-up task responsible for enforcement.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Scope boundary: no authorization behavior change, no remote command execution, no real compute, no storage/queue implementation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0612` records the RED missing-audit-module failure, GREEN focused audit tests, touched Ruff, audit module py_compile, structured queue/plan checks, text checks, repository contracts, and diff check.
- Process delta: slow point: broad fixed-text searches across MCP tools are noisy; repeated work: side-effect audits need the same categories and gate vocabulary; reusable automation: a future static scanner could prefill candidate `subprocess`, `write_text`, scheduler, and remote command hits for human classification; proposed rule/script change: defer until after `SYS-T0010`/`SYS-T0011` define the enforcement vocabulary; apply now: no.

## SYS-T0010 authorization ticket validator

- Status: completed after adding a pure authorization-ticket side-effect validation gate.
- Operator: codex.
- Readiness note: this task crosses the `authorization_behavior` hard gate and is handled as its own scoped change. It depends only on `SYS-T0009`, keeps enforcement inside `chem_compute_core.authorization`, and intentionally does not wire runner or storage ports because that is `SYS-T0011`.
- Summary: `authorization.py` now exposes `validate_authorization_ticket_for_side_effect`, returning a shared `GateResult` for a ticket plus the requested side-effect context. It blocks missing tickets, expired tickets, action/target environment/runner profile/command mismatches, requested resources above ticket limits, missing resource limits, and missing operator, purpose, action, target environment, command, or stop conditions where applicable.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Reuse decision: reused current Chem Compute `AuthorizationTicketModel` and `GateResult` contracts. OPA, Cedar, Casbin, and Oso were checked as broader authorization/policy alternatives and were not adopted because this slice needs deterministic ticket-field comparison, not a new policy engine, authorization service, or dependency.
- Scope boundary: no runner/storage port wiring, no persistent authorization store, no approval workflow service, no remote command execution, no real compute, no database/object-store/vector-store write, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0613` records the clean RED missing-validator failure, the GREEN 12-test authorization selector, touched Ruff, authorization/test py_compile, structured queue/plan checks, text checks, repository contracts, and diff check.
- Process delta: slow point: queue status and claim fields can drift during manual handoff; repeated work: `SYS-T0008` through `SYS-T0010` all required similar queue, evidence, interface, component, and OSS edits; reusable automation: a future system-queue completion helper should atomically set task status, claim completion, available/blocked lists, and scaffold ledger rows; proposed rule/script change: defer because this commit must stay scoped to the authorization-behavior hard gate and `SYS-T0011` will further define gate wiring semantics; apply now: no.

## SYS-T0011 runner and storage gate wiring

- Status: completed after wiring the core authorization ticket validator into ticket-backed no-op runner admission and execution helpers.
- Operator: codex.
- Readiness note: this task crosses the `authorization_behavior` hard gate and is handled as its own scoped change. It depends only on `SYS-T0010`; the implemented slice keeps behavior inside `chem_compute_core.noop_runner` and verifies existing `chem_compute_ops` P0-only queue/storage gates without adding new durable stores or remote runners.
- Summary: `preview_no_op_runner_admission_from_ticket` and `execute_authorized_no_op_run_from_ticket` now validate the issued ticket against the requested no-op runner context before converting to `ComputeAuthorization` or creating a run handle. Missing tickets, wrong target environment, wrong runner profile, command mismatch, expired tickets, missing stop conditions, or over-budget resource requests block with the shared authorization-ticket blockers. Ops event replay and TaskCenter admission continue to reject non-P0 side-effect replay/admission or missing authorization refs.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Reuse decision: reused the current Chem Compute `validate_authorization_ticket_for_side_effect`, ticket-backed no-op runner helpers, and existing ops P0 gates. OPA, Cedar, Casbin, and Oso remain broader policy-engine options and were not adopted because this task needs deterministic wiring of the internal ticket validator into existing ports, not a new policy service or dependency.
- Scope boundary: no real runner implementation, no remote command execution, no queue consumer, no database/object-store/vector-store write, no persistent authorization store, no approval workflow service, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0614` records the RED missing/wrong-target ticket failures, GREEN no-op runner selector, related 30-test core/ops gate selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check. The required broad core+ops selector was run and recorded 413 passed / 12 failed from unrelated existing MCP fixture/environment failures plus the temporary claimed-queue contract state before release.
- Process delta: slow point: the queue-required broad core+ops selector includes long-running MCP fixture tests outside the task surface; repeated work: authorization hard-gate slices need both narrow behavior selectors and a broad selector attempt; reusable automation: a future closeout helper could run queue-required commands after temporarily simulating post-completion availability to avoid the claimed-state verifier failure; proposed rule/script change: defer until `SYS-T0012` closes the package and evidence semantics are settled; apply now: no.

## SYS-T0012 authorization evidence receipts / SYS-P003 closeout

- Status: completed after adding pure approval/refusal authorization evidence receipts and closing the authorization side-effect gate package.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0011`. It stays inside `chem_compute_core.authorization`, records citeable authorization evidence as an in-memory DTO, and does not write `COMPUTE_RUN_REGISTRY.md` because no real compute, remote command, or resource-consuming run occurred.
- Summary: `AuthorizationEvidenceReceiptModel` and `build_authorization_evidence_receipt` now wrap the shared ticket side-effect validator so approved tickets emit ticket id, approval decision ref, authorization status, gate id/status, authoritative refs, and evidence refs, while refused tickets emit the same citeable context plus denied reason and blockers. The receipt explicitly does not include a `remote_submit_receipt`.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Reuse decision: reused the current Chem Compute `AuthorizationTicketModel`, `GateResult`, and `validate_authorization_ticket_for_side_effect` contracts. OPA, Cedar, Casbin, and Oso remain broader policy-engine options and were not adopted because this task needs citeable local evidence receipts, not a new policy service, authorization store, or dependency.
- Scope boundary: no real compute, no SSH/SLURM execution, no remote mutation, no queue consumer, no database/object-store/vector-store write, no persistent authorization store, no durable evidence store, no compute-run registry write, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0012` is completed, `SYS-P003` is completed, and the next available tasks are `SYS-T0013` and `SYS-T0017` in parallel packages `SYS-P004` and `SYS-P005`.
- Validation: `TEST-0615` records the RED missing-receipt API failure, GREEN 14-test authorization selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: manual queue/list/status synchronization still risks JSON/Markdown drift; repeated work: `SYS-T0010` through `SYS-T0012` all required nearly identical queue, evidence, interface, component, and OSS rows; reusable automation: a focused system-completion closeout helper should atomically complete one task, release newly unblocked tasks/packages, and scaffold ledger rows from current validation evidence; proposed rule/script change: defer because the next step is choosing between two newly available packages and this commit must remain scoped to `SYS-P003` closeout; apply now: no.

## SYS-T0013 artifact/provenance contract audit

- Status: completed after adding a pure artifact/provenance/evidence contract coverage audit.
- Operator: codex.
- Readiness note: this task has no hard gate and depends on `SYS-T0008` plus `SYS-T0012`. It audits current contracts only; `SYS-T0014` owns the public-contract change for content-addressed artifact references and must remain separately gated.
- Summary: `audit_artifact_provenance_contracts` now reports implemented artifact identity, SHA-256 content hash, lineage-link, and evidence-level coverage, plus current missing refs for producing-node lineage and EvidencePackage parsed result, analysis result, reference state, and source quality fields. The audit is static metadata and does not mutate stores or create artifact references.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute `ArtifactReceipt`, `ProvenanceEvent`, `EvidenceRecord`, and dry-run packet contracts. W3C PROV, BagIt, RO-Crate, and AiiDA remain broader provenance/package references and were not adopted because this task only needs an internal coverage audit.
- Scope boundary: no content-addressed artifact reference implementation, no artifact store, no provenance store, no evidence store, no event bus, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0013` is completed, `SYS-T0014` is released as a public-contract hard-gate task, and parallel `SYS-T0017` remains available.
- Validation: `TEST-0616` records the RED missing-audit API failure, GREEN 6-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: each audit task currently repeats a hand-written dataclass/status pattern; repeated work: `SYS-T0005`, `SYS-T0009`, and `SYS-T0013` all added static coverage/audit records; reusable automation: a future tiny helper could standardize audit finding serialization if another two audit tasks repeat this shape; proposed rule/script change: defer because `SYS-T0014` changes public contracts and should not inherit an audit abstraction decision; apply now: no.

## SYS-T0014 content-addressed artifact references

- Status: completed after adding a public content-addressed artifact reference DTO and pure builder.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and is handled as its own scoped change. It depends only on `SYS-T0013`; it does not implement the evidence package assembler because that is `SYS-T0015`.
- Summary: `ContentAddressedArtifactReferenceCreate`, `ContentAddressedArtifactReferenceModel`, and `build_content_addressed_artifact_reference` now compute stable SHA-256 artifact refs from bytes, record byte size, media type, logical role, storage location, producing node ref, optional producing run ref, and local qualification ceiling, and reject expected-hash mismatches or missing producer links. The artifact/provenance contract audit now marks the producing-node lineage link implemented while EvidencePackage parsed/analysis/reference/source refs remain `SYS-T0015` scope.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute DTO patterns plus Python standard-library `hashlib.sha256`. IPFS CID, SWHID, OCI digest libraries, BagIt, CAS stores, and object-store dependencies were not adopted because this task only needs a local reference contract.
- Scope boundary: no artifact store, no provenance store, no evidence store, no filesystem/object-store write, no evidence package assembler, no event bus, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0014` is completed, `SYS-T0015` is released, and parallel `SYS-T0017` remains available.
- Validation: `TEST-0617` records the RED missing-artifact-reference API failure, GREEN 8-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: public-contract hard-gate tasks need root export, interface/component registry, OSS row, and queue release edits together; repeated work: this repeats the same closeout shape as `SYS-T0010` and `SYS-T0014`; reusable automation: a closeout checklist generator could reduce omission risk; proposed rule/script change: defer until after `SYS-T0015` because evidence package assembly may change the same registry row; apply now: no.

## SYS-T0015 evidence package assembler

- Status: completed after adding a pure EvidencePackage assembler over existing core DTOs.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0014`. It reuses the existing `EvidencePackage` DTO and does not add stores, event buses, query APIs, or claim release behavior.
- Summary: `EvidencePackageAssemblyRequest`, `EvidencePackageAssemblyModel`, and `assemble_evidence_package` now assemble result artifact refs, parsed result refs, analysis result refs, input refs, gate refs, gate statuses, authorization receipt refs, optional source-quality/reference-state refs, evidence level, claim eligibility ceiling, and limitations into a traceable evidence package. The assembler rejects missing input refs and mismatched gate-status coverage.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute `EvidencePackage`, `DomainRef`, `GateStatus`, artifact/provenance DTOs, and Pydantic validation. W3C PROV, RO-Crate, BagIt, AiiDA, graph stores, event buses, and evidence-ledger dependencies were not adopted because this task only assembles local DTOs.
- Scope boundary: no artifact store, no provenance store, no evidence store, no event bus, no query API, no persistent write, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0015` is completed, `SYS-T0016` is released, and parallel `SYS-T0017` remains available.
- Validation: `TEST-0618` records the RED missing-assembler API failure, an audit-sync RED for stale partial coverage, GREEN 10-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: package-field audit and implementation can drift when closed in adjacent tasks; repeated work: `SYS-T0013` through `SYS-T0015` required updating the same audit/interface/component rows; reusable automation: a small helper could compare audit missing refs against implemented assembler request fields; proposed rule/script change: defer until `SYS-T0016` query helpers show whether the audit data needs machine-readable querying; apply now: no.

## SYS-T0016 provenance query helpers / SYS-P004 closeout

- Status: completed after adding a pure read-only lineage query helper and closing the artifact/provenance/evidence spine package.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0015`. It stays inside `chem_compute_core.artifact_provenance`, reuses the assembled evidence package DTO, and intentionally does not add provenance stores, evidence stores, event buses, CLI commands, API services, or report-release behavior.
- Summary: `EvidenceLineageQueryResult` and `query_evidence_lineage` now let downstream CLI/API/report layers inspect an assembled evidence package as local nodes, lineage edges, validation-status edges, missing-evidence warnings, and explicit read-only/no-side-effect metadata. The helper preserves the input model and flags missing authorization receipt refs, reference-state refs, source-quality refs, and non-pass validation statuses.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute `EvidencePackageAssemblyModel`, `EvidencePackage`, `DomainRef`, and `GateStatus` contracts. W3C PROV, NetworkX, AiiDA, graph databases, event buses, and stores were not adopted because this slice needs deterministic local read-only lineage inspection only.
- Scope boundary: no artifact store, no provenance store, no evidence store, no durable lineage graph, no event bus, no CLI/API/report surface, no persistent write, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0016` is completed, `SYS-P004` is completed, parallel `SYS-T0017` remains available, and `SYS-T0025` plus `SYS-T0029` are released because their only package dependency was `SYS-P004`.
- Validation: `TEST-0619` records the RED missing-query-helper API failure, GREEN 11-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check. The queue-required broad core+ops selector was also run and ended at 422 passed / 11 failed from existing MCP Gaussian/Structure/VASP fixture, tool, and preflight expectation failures outside this helper surface.
- Process delta: slow point: manual queue release now has to reason over package-level and task-level dependencies at the same time; repeated work: `SYS-T0013` through `SYS-T0016` all edited the same queue, evidence, interface, component, and OSS rows; reusable automation: a small closeout helper could compute newly available tasks from completed dependencies and update Markdown/JSON consistently; proposed rule/script change: defer because introducing or changing tooling would exceed this pure helper closeout and the next available work spans multiple packages; apply now: no.

## SYS-T0017 lifecycle state/event audit

- Status: completed after adding a pure lifecycle state/event contract audit.
- Operator: codex.
- Readiness note: this task has no hard gate and depends on `SYS-T0008` plus `SYS-T0012`. It stays inside `chem_compute_core.lifecycle_events`, records design-vs-current gaps only, and leaves the public event envelope/topic policy implementation to `SYS-T0018`, which is a separate public-contract hard gate.
- Summary: `LifecycleStateEventAuditFinding`, `LifecycleStateEventAuditStatus`, and `audit_lifecycle_state_event_contracts` now report current lifecycle topic metadata, missing official topic/consumer registries, replay-authority boundaries, and forbidden state jumps including `node_execution:submitted->completed`, `task_graph:validated->closed`, and claim/repair/capability promotion skips.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute lifecycle event, state transition, and event replay DTO patterns. Temporal, NATS JetStream, and AiiDA remain behavior references and were not adopted because this slice is a static audit, not an event bus, workflow engine, or state store.
- Scope boundary: no event envelope implementation, no topic registry implementation, no event bus, no queue publish, no queue consumer, no state authority service, no persistent store write, no runner dispatch, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0017` is completed, `SYS-T0018` is released as a public-contract hard-gate task, and parallel `SYS-T0025` plus `SYS-T0029` remain available.
- Validation: `TEST-0620` records the RED missing-audit API failure, GREEN 4-test lifecycle selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: static audit tasks repeat the same enum/dataclass/ledger pattern across capability clusters; repeated work: `SYS-T0013` and `SYS-T0017` both added pure coverage audits; reusable automation: defer a generic audit helper until another audit repeats exactly this shape because current areas still need package-specific fields; proposed rule/script change: none now; apply now: no.

## SYS-T0018 lifecycle event envelopes and topic policy

- Status: completed after adding the public lifecycle event envelope and topic policy contract.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and is handled as its own scoped commit. It depends only on `SYS-T0017`, stays inside `chem_compute_core.lifecycle_events`, and intentionally does not implement the replay reducer owned by `SYS-T0019`.
- Summary: `LifecycleEventEnvelopeCreate`, `LifecycleEventEnvelopeModel`, `LifecycleEventStream`, `LifecycleEventTopic`, and `build_lifecycle_event_envelope` now expose P0-only typed event envelopes with topic-to-stream policy, ordering keys, idempotency keys, authoritative refs, artifact receipt refs, payload summaries, and projection-rebuild-only replay metadata. The builder rejects non-P0 side effects, wrong topic/stream pairings, duplicate idempotency keys, and non-increasing sequence numbers for the same ordering key.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute lifecycle event and replay DTO patterns. Temporal, NATS JetStream, and AiiDA remain behavior references and were not adopted because this slice needs local public DTOs and validation policy, not a workflow engine, message bus, state store, or dependency.
- Scope boundary: no event bus, no queue publish, no queue consumer, no consumer mapping registry, no state authority service, no replay reducer, no durable store write, no runner dispatch, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0018` is completed, `SYS-P005` remains claimed for its unfinished tasks, and `SYS-T0019` is released as the next same-package task. Parallel `SYS-T0025` and `SYS-T0029` remain available.
- Validation: `TEST-0621` records the RED missing-envelope API failure, GREEN 5-test lifecycle selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: public-contract hard-gate slices require queue, interface, component, OSS, PR, test, and task-log edits even when code is narrow; repeated work: `SYS-T0014` and `SYS-T0018` both followed the same public-contract closeout pattern; reusable automation: the future closeout helper proposed after `SYS-T0016` should scaffold the common ledger rows and dependency release update; proposed rule/script change: defer because adding closeout automation would exceed this public-contract slice and `SYS-T0019` needs code attention next; apply now: no.

## SYS-T0019 lifecycle replay reducer

- Status: completed after adding a pure lifecycle replay reducer over typed event envelopes.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0018`. It stays inside `chem_compute_ops.event_replay`, reuses the new core envelope contracts, and does not implement recovery admission events owned by `SYS-T0020`.
- Summary: `LifecycleReplayReductionRequest`, `LifecycleReplayReductionModel`, and `reduce_lifecycle_event_stream` now rebuild mission/task/attempt state projections from typed envelopes. The reducer orders events by ordering key and sequence, deduplicates by idempotency key, records event timelines, marks successful, failed, retried, cancelled, and reentered lifecycles, and reports expected-state divergence warnings without mutating authoritative state.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute lifecycle envelope and replay DTO patterns. Temporal, NATS JetStream, AiiDA, and generic state-machine libraries remain behavior references and were not adopted because this slice needs deterministic local projection rebuilding, not a workflow engine, message bus, graph store, or state authority.
- Scope boundary: no authoritative state replay, no event bus, no queue publish, no queue consumer, no recovery admission wiring, no durable store write, no runner dispatch, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0019` is completed, `SYS-P005` remains claimed for `SYS-T0020`, and `SYS-T0020` is released as the next same-package task. Parallel `SYS-T0025` and `SYS-T0029` remain available.
- Validation: `TEST-0622` records the RED missing-reducer API failure, GREEN 3-test event replay selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: reducer tests need enough synthetic event history to cover multiple lifecycle classes without becoming fixture-heavy; repeated work: `SYS-T0018` and `SYS-T0019` both convert design topic/state rules into small pure DTO helpers; reusable automation: a future event-history fixture builder could reduce boilerplate if `SYS-T0020` repeats the same envelope construction; proposed rule/script change: defer until recovery admission tests show the repeated shape; apply now: no.

## SYS-T0020 recovery admission events / SYS-P005 closeout

- Status: completed after adding a pure recovery admission event plan and closing the lifecycle event bus, replay, and recovery state-machine package.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0019`. It stays inside `chem_compute_core.repair_contracts` and the existing `chem_compute_ops.repair_ops` facade, reuses the repair admission/reentry DTOs, and does not add sandbox execution, event-bus publishing, validation command execution, state authority, durable repair ledgers, or runner dispatch.
- Summary: `RecoveryAdmissionEventRequest`, `RecoveryAdmissionEventPlan`, `build_recovery_admission_event_plan`, and `plan_recovery_admission_events` now connect failure classification to repair admission, repair-attempt validation evidence, and reentry decision records. Failed validation produces `REJECTED`, clears requested reentry targets, and sets `mainline_reentry_allowed=false`; passed validation is required before approved reentry targets can be emitted.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute repair admission, repair-attempt, reentry, and lifecycle boundary DTO patterns. Temporal, NATS JetStream, AiiDA, generic workflow engines, state stores, message buses, and state-machine libraries remain behavior references and were not adopted because this slice needs deterministic local validation-gated reentry planning only.
- Scope boundary: no sandbox runtime, no direct file patching, no validation subprocess execution, no event-bus publish, no queue consumer, no persistent state center, no repair ledger write, no runner handle, no remote submit receipt, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0020` is completed, `SYS-P005` is completed, `SYS-T0021` is released by `SYS-P005`, and cross-package dependents `SYS-T0033` plus `SYS-T0062` are released. Parallel `SYS-T0025` and `SYS-T0029` remain available.
- Validation: `TEST-0623` records the RED missing recovery-admission API failure, GREEN 6-test repair admission selector, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check. The queue-required broad core+ops selector was also run and ended at 425 passed / 12 failed from existing MCP Gaussian/Structure/VASP fixture and environment expectation failures outside this repair-admission surface.
- Process delta: slow point: closing a package requires queue dependency release updates across package rows and task rows; repeated work: `SYS-T0018` through `SYS-T0020` repeatedly touched the same queue, test evidence, PR, OSS, interface, and component ledgers; reusable automation: a closeout helper that computes newly available tasks from completed dependencies would reduce drift; proposed rule/script change: defer until the next package closeout repeats this exact shape because current hand updates passed structured checks; apply now: no.

## SYS-T0021 research decision object audit

- Status: completed after adding a pure read-only audit over current research decision objects.
- Operator: codex.
- Readiness note: this task has no hard gate and depends on completed `SYS-T0016` plus `SYS-T0020`. It stays inside `chem_compute_campaign.research_decision`, reuses current campaign DTOs and Pydantic model metadata, and does not change candidate scoring, route selection, ResearchDecisionPackage compilation, TaskGraph compiler behavior, final input approval, execution approval, or scientific defaults.
- Summary: `ResearchDecisionContractAuditFinding`, `ResearchDecisionContractAuditStatus`, and `audit_research_decision_contracts` now report implemented design fields, semantic field bridges, missing decision fields by object, provenance link gaps, downstream TaskGraph input gaps, source anchors, `audit_only` qualification, and forbidden outputs. The audit explicitly lists gaps such as ParameterDecisionSet `domain/confidence/requires_preflight/requires_approval/forbidden_auto_upgrade`, missing selected-route rationale refs, missing evidence package refs, and downstream TaskGraph method/modeling/parameter input gaps.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute research decision DTOs and existing Pydantic field metadata. Generic schema-diff/audit libraries, workflow engines, scoring libraries, provider integrations, and dependency adoption were not used because this slice only reports local design-vs-implementation coverage.
- Scope boundary: no candidate generation behavior change, no workflow scoring behavior change, no route selection, no ResearchDecisionPackage mutation, no TaskGraph behavior change, no final input approval, no execution approval, no provider call, no persistent write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0021` is completed, `SYS-P006` remains claimed for downstream same-package work, and `SYS-T0022` is released. Parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0624` records the RED missing audit API failure, GREEN audit selector, required research-decision selector with 25 passed, Ruff fix then pass, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: audit tasks need design-field mapping plus registry rows even when they do not change behavior; repeated work: this follows the same audit closeout pattern as `SYS-T0013` and `SYS-T0017`; reusable automation: a small helper could generate audit field coverage from design tables, but current field names require manual semantic bridge judgment; proposed rule/script change: defer until another research-decision audit repeats this mapping; apply now: no.

## SYS-T0022 candidate workflow scoring

- Status: completed after adding deterministic ranking and evidence refs to candidate workflow scoring.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0021`. It stays inside `chem_compute_campaign.research_decision`, reuses the existing candidate workflow and score DTOs, and does not change candidate generation, method/modeling/parameter decision emission, ResearchDecisionPackage compilation, TaskGraph compilation, final input approval, execution approval, or scientific defaults.
- Summary: `WorkflowScoreRecordModel` now requires `evidence_refs`; `WorkflowScoreMatrixModel` now requires deterministic `ranking`; `SelectedWorkflowDecisionModel` and `RejectedWorkflowRecordModel` now carry evidence refs into selected and rejected route rationale. Ranking is sorted by total score descending, human-review burden, and workflow ref, and evidence refs are derived from the candidate method profile, parameter decision, capability, and tool refs.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute C2 scoring DTOs and Python deterministic sorting. Generic ranking/scoring libraries were not adopted because this slice only orders fixture-local candidates and carries existing refs.
- Scope boundary: no candidate generation behavior change, no MethodDecision/ModelingDecision/ParameterDecisionSet emission, no ResearchDecisionPackage mutation, no TaskGraph compilation, no final input approval, no execution approval, no compute authorization, no provider call, no persistent write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0022` is completed, `SYS-P006` remains claimed for downstream same-package work, and `SYS-T0023` is released as a `public_contract_change` hard-gate task. Parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0625` records the RED missing ranking/evidence-ref fields, GREEN scoring/selection selector, required research-decision selector with 25 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: every C2 model-field slice needs tests, interface/component registry, and queue release edits; repeated work: `SYS-T0021` and `SYS-T0022` both updated the same research decision tests and ledgers; reusable automation: no new helper yet because `SYS-T0023` is a public-contract hard boundary and may change the compiler shape; proposed rule/script change: defer; apply now: no.

## SYS-T0023 ResearchDecisionPackage typed TaskGraph compiler

- Status: completed after adding the public typed TaskGraph compiler contract.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and was handled as a standalone scoped commit instead of batching into `SYS-T0024`. It depends only on `SYS-T0022`, stays inside `chem_compute_campaign.task_graph` plus the existing `research_decision` wrapper, and preserves the old core `WorkflowGraph` return path for downstream callers.
- Summary: `ResearchDecisionTaskGraphModel`, `ResearchDecisionTaskNodeModel`, and `compile_research_decision_task_graph` now validate a `ResearchDecisionPackageModel` before graph planning, reject missing method/modeling/parameter decision refs, emit a typed engine/domain task-plan node with workflow-derived engine family and owner package, and convert back to the existing core `WorkflowGraph` for compatibility.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute core `WorkflowGraph` contracts and campaign decision DTOs. jobflow and NetworkX official docs were checked as workflow/DAG references and were not adopted because this slice needs a Chem Compute-specific decision-bound compiler, not a runtime workflow engine or general graph algorithm dependency.
- Scope boundary: no final domain input generation, no final input approval, no execution approval, no compute authorization, no TaskCenter mutation, no runner submission, no persistent store write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no final success, no claim release, and no capability promotion.
- Queue outcome: `SYS-T0023` is completed, `SYS-P006` remains claimed for `SYS-T0024`, and `SYS-T0024` is released as the next same-package task. Parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0626` records the RED missing typed compiler API, GREEN typed compiler selector, required research-decision selector with 28 passed, VASP preview bridge compatibility selector with 12 passed, package selector attempt ending at 72 passed / 2 unrelated ticket-backed no-op runner failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: public compiler slices still require synchronized queue, interface, component, OSS, PR, test, and task-log rows; repeated work: `SYS-T0021` through `SYS-T0023` repeatedly edit the same research-decision tests and closeout ledgers; reusable automation: a future closeout helper could scaffold common ledger rows and queue release updates, but adding tooling now would exceed this public-contract slice; proposed rule/script change: defer; apply now: no.

## SYS-T0024 ResearchDecisionPackage evidence binding

- Status: completed after adding source/evidence/claim binding for research decisions and closing `SYS-P006`.
- Operator: codex.
- Readiness note: this task has no hard gate and safely followed `SYS-T0023` in the same package. It stays inside pure campaign/knowledge DTO validation, uses existing `SourceRoutePackage`, evidence/claim ceiling contracts, and `ResearchDecisionPackageModel`, and does not adopt a new provenance or research-object dependency.
- Summary: `ResearchDecisionEvidenceBindingCreate`, `ResearchDecisionEvidenceBindingModel`, and `build_research_decision_evidence_binding` validate source route refs, captured source refs, decision source refs, evidence package refs, evidence record refs, draft claim qualification refs, and no-claim-release boundaries. `bind_research_decision_evidence` writes those refs back to `ResearchDecisionPackageModel` and rejects uncaptured decision source refs before TaskGraph/evidence handoff.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute `SourceRoutePackage`, evidence/claim DTOs, and research-decision DTOs. W3C PROV official docs were checked as provenance semantics reference; no PROV/RDF, RO-Crate, graph, or packaging dependency was adopted.
- Scope boundary: no provider call, no knowledge-store write, no evidence-ledger persistence, no final input approval, no execution approval, no compute authorization, no TaskCenter mutation, no runner submission, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0024` is completed and `SYS-P006` is completed. `SYS-T0053` and `SYS-T0058` remain blocked because they still depend on other packages/tasks beyond `SYS-P006`; parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0627` records RED missing evidence-binding module/API, GREEN knowledge/campaign binding selectors, affected research-decision selector with 30 passed, affected knowledge evidence/claim selector with 7 passed, required campaign+knowledge selector ending at 84 passed / 2 unrelated ticket-backed no-op runner failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: queue closeout requires repeated synchronized edits across package/task queue, interface/component/OSS/PR/test/task ledgers; repeated work: `SYS-T0021` through `SYS-T0024` all used the same C2 closeout shape; reusable automation: a closeout row scaffold would now save repeated manual edits, but adding it during a product slice would broaden this commit; proposed rule/script change: defer to a process-only follow-up; apply now: no.

## SYS-T0025 literature provider and source policy audit

- Status: completed after recording the current literature/source policy split in `SOURCE_REGISTRY`.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0016`. It is an audit/register slice inside `chem_compute_lit` and `chem_compute_knowledge` boundaries; it does not change provider behavior, source-quality logic, claim binding, authorization, or public package exports.
- Summary: `SOURCE_REGISTRY` now maps the current Crossref dry-run adapter, source route package, source quality gate, source class rejection policy, provider/auth gaps, and downstream claim-binding gaps. The audit explicitly separates live provider adoption, registry-backed provider validation, entitlement/access checks, response artifacts, and provider smoke coverage from `KnowledgeBindingPackage`, durable evidence binding, claim-release, and negative-evidence work.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: reused current Chem Compute `CrossrefDryRunAdapter`, `SourceRoutePackage`, and `SourceQualityGate` behavior plus registered official provider metadata. No live provider call, new dependency, external code copy, or legacy import was used.
- Scope boundary: no provider call, no protected fulltext access, no secret value exposure, no live ingestion, no source artifact persistence, no knowledge-store write, no evidence-ledger persistence, no accepted claim, no claim release, no real compute, no remote mutation, no dependency adoption, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0025` is completed and `SYS-T0026` is released as the next same-package task. `SYS-P007` remains available for continuation, while `SYS-T0027` remains blocked by the `dependency_or_provider_adoption` hard gate behind `SYS-T0026`.
- Validation: `TEST-0628` records the required `chem_compute_lit` source-route selector with 5 passed, structured queue/plan checks, text checks for touched ledgers/registry, repository contracts, and diff check.
- Process delta: slow point: source-audit slices require manual mapping between design source classes, registry rows, and current DTO behavior; repeated work: this follows prior audit closeout patterns but is the first SYS-P007 source-policy audit; reusable automation: no safe helper yet because `SYS-T0026` may change source-route fields directly; proposed rule/script change: defer; apply now: no.

## SYS-T0026 source route package policy fields

- Status: completed after adding source policy metadata to source route packages.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0025`. It stays inside `chem_compute_lit` source-route and source-quality behavior, preserves no-live-provider/no-claim boundaries, and does not adopt a provider dependency.
- Summary: `build_source_route_package` now annotates each source candidate with `source_class`, `access_limit`, `evidence_level`, and `rejection_reason`. Background-only source classes such as `editorial`, `comment`, `news`, `news-item`, `news & views`, `review`, and `magazine` produce `background_only` evidence and a rejection reason when offered as claim/method/parameter evidence. Source-route and source-quality code share the same source-type constants so route metadata and gate behavior stay aligned.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: reused current Chem Compute source-route DTOs and source-quality gate logic. No live provider client, citation-processing dependency, source registry implementation, or legacy source workflow was adopted.
- Scope boundary: no provider call, no protected fulltext access, no secret value exposure, no live ingestion, no persistent source store, no knowledge-store write, no evidence-ledger persistence, no accepted claim, no claim release, no real compute, no remote mutation, no dependency adoption, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0026` is completed and `SYS-T0027` is released as the next same-package task with its `dependency_or_provider_adoption` hard gate preserved.
- Validation: `TEST-0629` records the RED missing source policy fields, GREEN focused selector, required source-route selector with 6 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: source route and source quality were carrying duplicate source-type policy sets; repeated work: this is the first time `SYS-P007` had to keep route metadata and gate behavior aligned; reusable automation: none needed now because a shared constant set solved the immediate drift; proposed rule/script change: no; apply now: no.

## SYS-T0027 Crossref recorded-fixture replay adapter

- Status: completed after adding a provider-backed recorded-fixture replay path for Crossref metadata.
- Operator: codex.
- Readiness note: this task crosses the `dependency_or_provider_adoption` hard gate and was handled as a standalone scoped task. The selected path is recorded-fixture replay against the already registered official Crossref REST API provider, not live network ingestion or a new dependency.
- Summary: `CrossrefRecordedFixtureAdapter` replays `fixtures/lit/crossref_works_recorded.json`, validates the provider ID, computes a SHA-256 fixture hash, returns redacted Crossref request metadata, normalized source records, record summaries, quality notes, no-network/no-secret flags, and `EvidenceLevel.FIXTURE` engineering-validation evidence. The public package export now includes `CrossrefRecordedFixtureAdapter` and `CrossrefRecordedFixtureReplayResult`.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: official Crossref REST API documentation and tips were checked as the provider reference. The task reuses current Chem Compute Crossref provider metadata and normalization code, adds a narrow recorded fixture adapter, and does not adopt a live client, HTTP dependency, citation parser, source store, or legacy provider workflow.
- Scope boundary: no live provider call, no protected fulltext access, no secret value read or emitted, no new dependency, no persistent source store, no knowledge-store write, no evidence-ledger persistence, no accepted claim, no claim release, no real compute, no remote mutation, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0027` is completed and `SYS-T0028` is released as the next same-package task.
- Validation: `TEST-0630` records the RED missing recorded fixture adapter import, GREEN focused selector, required lit package selector with 10 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: provider-adoption gates need short official-source checks even when choosing recorded fixture replay; repeated work: Crossref provider metadata and no-secret boundaries have now appeared in `SYS-T0025` through `SYS-T0027`; reusable automation: a provider replay template could help future providers, but adding a template now would broaden this provider-specific slice; proposed rule/script change: defer; apply now: no.

## SYS-T0028 claim evidence binding package

- Status: completed after adding fixture-level claim/evidence binding and closing `SYS-P007`.
- Operator: codex.
- Readiness note: this task has no hard gate and safely followed `SYS-T0027` in the same package. It stays inside `chem_compute_knowledge`, reuses existing draft-claim, evidence, eligibility-rank, and release-state contracts, and does not adopt a claim store, review workflow, graph/provenance package, or legacy manifest workflow.
- Summary: `ClaimEvidenceBindingCreate`, `ClaimEvidenceBindingModel`, and `build_claim_evidence_binding` bind draft claims to positive evidence refs, negative evidence refs, rejected source refs, knowledge-binding package refs, requested release state, maximum claim eligibility, and release blockers. Background-only metadata and rejected/negative sources remain persisted as local evidence context but cannot make an accepted or externally released claim eligible.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: reused current Chem Compute `EvidenceRecordModel`, `ClaimModel`, `ClaimEligibility`, and `ClaimReleaseState` behavior. No external dependency, PROV/RDF model, RO-Crate package, graph store, claim store, review workflow, or legacy provider/manifest workflow was adopted.
- Scope boundary: no provider call, no protected fulltext access, no secret value exposure, no live ingestion, no persistent source store, no knowledge-store write, no evidence-ledger persistence, no claim-store write, no accepted claim, no claim release, no real compute, no remote mutation, no dependency adoption, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0028` is completed and `SYS-P007` is completed. `SYS-T0053` remains blocked because it still depends on `SYS-T0037` and `SYS-P009`; available tasks are `SYS-T0029`, `SYS-T0033`, and `SYS-T0062`.
- Validation: `TEST-0631` records RED missing claim-binding module/API, GREEN focused binding selector, required evidence/claim selector with 9 passed, package selector with 12 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: SYS-P007 closeout required synchronized queue, gap ledger, interface, component, OSS, PR, test, and task-log rows; repeated work: `SYS-T0025` through `SYS-T0028` all used the same narrow source/claim closeout shape; reusable automation: a closeout-row scaffold would now save manual edits across ledgers, but adding it here would broaden a product slice; proposed rule/script change: defer to a process-only task; apply now: no.

## SYS-T0029 structure data-flow audit

- Status: completed after adding a private read-only structure data-flow audit.
- Operator: codex.
- Readiness note: this task has no hard gate and starts `SYS-P008`. It is an audit-only slice; `SYS-T0030` is the next same-package task but crosses a `public_contract_change` hard gate, so implementation stops before that boundary.
- Summary: `audit_structure_data_flow` now lists owner package, current models, implemented fields, missing fields, source anchors, and next SYS task for structure source resolution, canonical structure, conversion receipt, topology review, reference state, unit/condition consistency, and VASP structure preview. The helper is private and is not exported from `chem_compute_core.__all__`.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused current Chem Compute core contracts and VASP structure preview. pymatgen, ASE, and RDKit were checked as mature official OSS candidates for future structure/model implementation, but no dependency or third-party object was adopted because this task only records current owner/gap mapping.
- Scope boundary: no public structure contract change, no source resolver, no format conversion behavior, no topology repair, no reference-state consistency decision, no engine input materialization, no provider call, no persistent write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0029` is completed and `SYS-T0030` is released as the next same-package task with its `public_contract_change` hard gate preserved. Parallel `SYS-T0033` and `SYS-T0062` remain available.
- Validation: `TEST-0632` records RED missing structure-flow audit module, GREEN focused audit selector, affected core contracts selector with 15 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: audit-only slices still need synchronized queue/interface/component/OSS/PR/test/task ledger rows; repeated work: this matches prior audit closeout patterns but is the first P008 structure audit; reusable automation: no new helper now because `SYS-T0030` is a public-contract boundary and should not inherit generated ledger assumptions; proposed rule/script change: defer; apply now: no.

## SYS-T0030 shared structure model contracts

- Status: completed after adding the public shared structure model surface for `SYS-P008`.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and was handled as a standalone scoped task. It depends on the completed structure data-flow audit in `SYS-T0029`, stays inside `chem_compute_core`, and does not continue into `SYS-T0031` conversion receipts in the same commit.
- Summary: `CoordinateSet`, `AtomIdentityMap`, `StructureUnitConversion`, `StructureConditionSet`, and `TopologyDescriptor` now cover coordinate arrays, atom identity mapping refs, scale/offset unit conversion records, condition metadata, topology descriptors, and Pydantic serialization. `CanonicalStructure` now carries optional links for coordinate units, atom maps, topology, condition sets, periodic boundary flags, and source metadata while preserving existing required fields and backward compatibility.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused current Chem Compute `DomainRef`, `Quantity`, `QuantityKind`, `CanonicalStructure`, and Pydantic DTO patterns. pymatgen, ASE, and RDKit official docs were checked as mature structure/molecule references, but no dependency or third-party runtime object was adopted because this task defines shared contracts only.
- Scope boundary: no format conversion execution, no atom identity inference, no topology repair, no reference-state consistency decision, no engine input materialization, no persistent structure store, no provider call, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0030` is completed and `SYS-T0031` is released as the next same-package task. Parallel `SYS-T0033` and `SYS-T0062` remain available. `SYS-T0032` remains blocked behind `SYS-T0031` and preserves its scientific-default hard gate.
- Validation: `TEST-0633` records RED missing shared structure model imports, GREEN focused structure selector, core contracts selector with 18 passed, payload index selector with 3 passed, required core package selector ending at 412 passed / 11 unrelated existing MCP failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: public shared-contract slices still require synchronized queue, interface, component, OSS, PR, test, and task-log rows; repeated work: `SYS-T0029` and `SYS-T0030` both needed manual P008 closeout rows; reusable automation: a closeout-row scaffold remains useful but should be process-only, not mixed into a public-contract commit; proposed rule/script change: defer; apply now: no.

## SYS-T0031 conversion receipt contract fields

- Status: completed after extending the shared conversion receipt DTO.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0030`. It stays inside `chem_compute_core` public contracts and does not implement converter adapters, topology repair, reference-state checks, persistence, or engine materialization.
- Summary: `ConversionReceipt` now records `input_format`, `output_format`, `conversion_tool_ref`, `conversion_profile_ref`, `atom_identity_map_ref`, `topology_changed`, and `topology_changes`. A topology-changing conversion must now carry warnings, so topology changes cannot be silently represented as ordinary conversions.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused current Chem Compute `ConversionReceipt`, `DomainRef`, and `StructureUnitConversion` patterns. Open Babel, pymatgen, and ASE official docs were checked as mature conversion/I-O references, but no dependency, converter execution, or third-party object was adopted.
- Scope boundary: no format conversion execution, no atom mapping inference, no topology repair, no reference-state consistency decision, no persistent conversion receipt store, no engine input materialization, no provider call, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0031` is completed and `SYS-T0032` is released as the next same-package task with its `scientific_default_or_method_profile` hard gate preserved. Parallel `SYS-T0033` and `SYS-T0062` remain available.
- Validation: `TEST-0634` records RED missing conversion receipt fields and silent topology-change guard, GREEN focused receipt selector, core contracts selector with 20 passed, required core package selector ending at 414 passed / 11 unrelated existing MCP failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: P008 contract slices still require manual queue/interface/component/OSS/PR/test/task ledger synchronization; repeated work: `SYS-T0030` and `SYS-T0031` shared almost identical closeout shape; reusable automation: closeout-row scaffolding would help but must not be introduced inside this product-contract commit; proposed rule/script change: defer; apply now: no.

## SYS-T0032 reference-state consistency checks

- Status: completed as a standalone `scientific_default_or_method_profile` hard-gate task.
- Operator: codex.
- Readiness: `L2_capability_slice`; upstream `SYS-T0031` is completed. This task stays in `chem_compute_core`, consumes existing `ReferenceState`, `StructureUnitConversion`, `StructureConditionSet`, and `DomainRef` contracts, adds a local evidence-presence gate, and is implementation-allowed because it closes the registered comparison-consistency gap. It neither changes capability maturity nor treats fixture/contract evidence as scientific-result evidence.
- Summary: `ConsistencyCheck` now records compared and reference units plus condition signatures, rejects a missing or wrongly typed reference state, rejects missing or wrongly typed unit-transformation records, and requires a blocked/fail status with blockers when condition signatures differ. The structure-flow audit now records this local consistency gate as implemented.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused existing Chem Compute Pydantic contracts and Pydantic validators. Official Pydantic validator documentation was reachable; installed Pydantic 2.13.4 is MIT. No new dependency, legacy code, or external conversion/scientific library was adopted.
- Scope boundary: no unit conversion execution, condition normalization, reference-state persistence, cross-engine scientific-comparability approval, method-profile change, engine input materialization, provider call, real compute, remote mutation, claim release, final success, or capability promotion.
- Queue outcome: `SYS-T0032` and `SYS-P008` are completed. `SYS-T0033` and `SYS-T0062` remain available; `SYS-T0033` is the next queue item and opens a separate runner/remote-port package.
- Validation: `TEST-0635` records RED wrong-kind reference/conversion refs accepted, GREEN focused selector passed 1 test, core contracts selector passed 21 tests, and touched Ruff/py_compile passed. The required core package selector collected 426 tests but was stopped during an unrelated local MCP catalog/runtime wait and produced no terminal pytest result.
- Process delta: slow point: the core package selector can block indefinitely in local MCP runtime tests unrelated to core DTO slices; repeated work: SYS-P008 closeouts require synchronized queue/interface/component/OSS/PR/test/task rows; reusable automation: no safe task-local change identified; proposed rule/script change: defer; apply now: no.

## SYS-T0033 runner-gap audit

- Status: completed as a standalone audit before the public runner-port contract gate.
- Operator: codex.
- Readiness: `L2_capability_slice`; dependencies `SYS-T0012`, `SYS-T0016`, and `SYS-T0020` are complete. The audit is implementation-allowed because it identifies a missing upstream production-execution capability without pretending that developer MCP tools or local no-op receipts close that gap. It changes no capability maturity and has no TaskGraph, final-input, remote, or write behavior.
- Summary: a private core audit now separates partial core runner ports, the authorization-gated in-memory `NoOpRunner`, partial ExecutionAttempt/lifecycle DTO coverage, missing ops-owned SSH/SLURM adapters, and partial cancellation/recovery planning. It records that MCP remote helpers remain developer tooling rather than product runner authority.
- Source anchors: `03_执行与数据/01_执行层.md:14`; `01_总系统/02_长期运行后台系统总流程.md:21`; `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`.
- Reuse decision: reviewed Temporal, AiiDA, and NATS JetStream documentation and existing Chem Compute runner/audit patterns. Reused only current internal contracts/audit style; no dependency, legacy runner, queue runtime, scheduler adapter, or external code was adopted.
- Scope boundary: no Runner public-contract change, queue operation, SSH/SLURM probe, remote submission/cancellation/collection, authorization ticket use, local persistent write, real compute, claim release, final success, or capability promotion.
- Queue outcome: `SYS-T0033` is completed. `SYS-T0034` remains blocked and is a standalone `public_contract_change` task; `SYS-T0035` through `SYS-T0037` remain blocked behind it and their respective remote-execution gates. Parallel `SYS-T0062` remains available.
- Validation: `TEST-0636` records RED missing private audit module, GREEN focused audit selector passed 1 test, touched Ruff/py_compile passed, and repository contracts verified.
- Process delta: slow point: runner gap facts are split across core protocols, no-op fixtures, ops replay, and developer MCP audits; repeated work: the structure and runner audit tasks share a private static-audit pattern; reusable automation: defer because a generic audit framework would not reduce the next public-contract implementation complexity; apply now: no.

## SYS-T0062 storage-boundary audit

- Status: completed as a standalone audit before the database-or-storage-write gate.
- Operator: codex.
- Readiness: `L2_capability_slice`; dependencies `SYS-T0016` and `SYS-T0020` are complete. This task is implementation-allowed only as a P0 static audit: it reduces ambiguity on the storage closure path while preserving the need for a separately authorized local profile, object-store adapter, and vector-index boundary. It changes no capability maturity and performs no connection, write, or migration.
- Summary: a private core audit now separates local metadata/developer files, no-write placement planning, missing PostgreSQL profile and migration/rollback implementation, partial artifact-store contracts without S3/MinIO persistence, missing Qdrant persistence, and the implemented rule that event replay cannot be storage authority. `SOURCE_REGISTRY` now records that source metadata documentation is not a storage profile or secret store.
- Source anchors: `03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5`; `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`.
- Reuse decision: reviewed PostgreSQL, MinIO, and Qdrant official documentation plus current Chem Compute contracts. Reused only existing storage-placement/audit patterns; no storage client, migration tool, object-store SDK, vector client, dependency, or legacy infrastructure was adopted.
- Scope boundary: no database profile, migration, rollback, PostgreSQL/MinIO/Qdrant connection, object/vector write, queue operation, network call, secret read, real compute, remote mutation, claim release, final success, or capability promotion.
- Queue outcome: `SYS-T0062` is completed and no `SYS-T####` task remains available. `SYS-T0063` through `SYS-T0065` remain blocked by `database_or_storage_write`; all later packages remain blocked by their declared dependencies and hard gates.
- Validation: `TEST-0637` records RED missing private audit module, GREEN focused audit selector passed 1 test, touched Ruff/py_compile passed, and repository contracts verified.
- Process delta: slow point: the prior repository verifier rejected the legitimate all-completed-or-blocked terminal queue state; repeated work: SYS-T0032, SYS-T0033, and SYS-T0062 exhausted their available tasks while preserving downstream hard gates; reusable automation: add a terminal queue consistency rule that requires every task to be completed or blocked and matches `available_task_ids` to task status; proposed rule/script change: update `tools/verify_repo_contracts.py` with `system_completion_queue_progress_error`; apply now: yes.

## SYS-T0034 runner port contracts

- Status: completed as a standalone `public_contract_change` task after explicit approval of the greenfield v1 shared execution contract.
- Readiness: `L2_capability_slice`; `SYS-T0033` is completed and authorization, artifact/provenance, and lifecycle inputs are already present. The task is implementation-allowed because it closes the registered missing shared-port contract without creating a TaskGraph node, selecting scientific methods, executing a subprocess, writing persistent state, calling SSH/SLURM, or performing remote mutation.
- Summary: `RunnerPort` is now the only formal execution protocol. Its typed request/result contracts cover submit, poll, log streaming, artifact collection, cancellation, queue states, timeout classification, and operational failure classification; every external-facing request carries `ComputeAuthorization`. `CalculationEngine` plus VASP, Gaussian, MD, and ML plugin lifecycle methods delegate through this port, while `NoOpRunner` no longer claims to implement the production contract.
- Source anchors: `03_执行与数据/01_执行层.md:14`; `01_总系统/02_长期运行后台系统总流程.md:21`; `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`.
- Reuse decision: reviewed AiiDA scheduler documentation and MIT license evidence, Temporal Python SDK MIT license evidence, and existing Chem Compute `ExecutionPackage`, `CollectionPackage`, `ComputeAuthorization`, `NoOpRunner`, and Pydantic DTO patterns. Reused only current core contracts and Pydantic; no workflow engine, scheduler adapter, external dependency, legacy runner, or external code was adopted.
- Dependency and closure gates: the existing no-op runner remains explicit local/dry-run debt and the SSH/SLURM adapter remains missing behind `SYS-T0036`. This task creates no adapter and does not promote runner capability or make real execution admissible.
- Queue outcome: `SYS-T0034` is completed; `SYS-T0035` is available as the next same-package local fake-runner task. `SYS-T0036` remains a separate remote-mutation hard gate.
- Validation: RED failed on missing runner-port imports and then on missing observation authorization. GREEN task-relevant selector passed 41 tests across runner-port, runner-gap, no-op runner, core contracts, and foundation models; four-engine import/VASP delegation selector passed 8 tests; touched Ruff and py_compile passed. The required full core selector was stopped after repeated MCP-runtime waits without a terminal result and is not recorded as pass.
- Process delta: slow point: the full core selector can leave non-interruptible nested pytest processes when MCP catalog tests wait; repeated work: this is the second observed core-package selector stall after `SYS-T0032`; reusable automation: add a bounded focused-test timeout/cleanup path only as a process-only change; apply now: no.

## SYS-T0035 local fake runner

- Status: completed as the single safe follow-up after `SYS-T0034` in `INIT-0237`; `SYS-T0036` remains a separate `real_compute_or_remote_mutation` hard gate.
- Readiness: `L2_capability_slice`; it consumes the completed core `RunnerPort` contract and is implementation-allowed as a deterministic in-memory adapter for contract tests. It has no TaskGraph, scientific-default, persistence, subprocess, SSH/SLURM, remote, or capability-promotion behavior.
- Dependency and closure gates: local fake-runner state/log/artifact receipts improve contract replay only. The missing remote adapter and authorized execution path remain explicit dry-run debt and cannot be treated as production runner evidence.
- Reuse decision: reviewed AiiDA transport and Temporal Python documentation plus the current Chem Compute `RunnerPort`, `ComputeAuthorization`, and no-op runner patterns. Reused only the typed core boundary and standard-library in-memory state; no scheduler/workflow dependency, legacy runner, external code, subprocess, or remote operation was adopted.
- Validation: direct focused fallback passed 5 local fake-runner tests and the required ops package selector passed 23 tests after `tools/run_focused_tests.py` printed its plan but no pytest terminal summary. Touched Ruff, py_compile, queue structured check, text checks, repository contracts, and diff check passed at closeout.
- Queue outcome: `SYS-T0035` is completed. `SYS-T0036` and `SYS-T0037` remain blocked at the separate remote-mutation/real-compute gate; no SSH/SLURM skeleton or remote-smoke artifact was created.
- Process delta: slow point: the focused test wrapper can return without emitting its expected pytest terminal summary; repeated work: this is the third observed non-terminal wrapper result across core/ops selectors; reusable automation: add a bounded wrapper result/cleanup path only as a process-only change; apply now: no.

## SYS-T0036 SSH/SLURM adapter skeleton

- Status: claimed after the operator authorized use of available idle cluster resources through the existing MCP configuration. The task remains `L3_real_compute_or_infra`; a new task-specific authorization record is still required before any remote probe, file write, scheduler submission, collection, or cancellation.
- Readiness: the completed `SYS-T0034` shared `RunnerPort`, `SYS-T0035` local contract replay, current `yzw-cluster` MCP profile, and recorded prior smoke behavior provide the upstream contract and behavior reference. The new adapter must remain owned by `chem_compute_ops`, must not import the user-level MCP project or legacy packages, and must not bypass the shared runner port from any engine package.
- Closure and mock-debt gates: this task may add an authorization-enforcing adapter skeleton and dry-run tests. It cannot treat dry-run tests as remote validation or capability promotion; `SYS-T0037` owns the separately recorded authorized smoke path and real execution evidence.
- Verification plan: add tests proving absent/expired/wrong-profile authorization blocks before the injected remote transport sees a command; test submit, poll, logs, collection, cancellation, timeout, and failure classification through the existing `RunnerPort` contracts; then run focused ops tests, static checks, and repository contracts.
- Summary: `SshSlurmRunner` now implements the shared runner port through an injected remote-command transport. It requires an unexpired, profile/plugin/command/resource/stop-condition-scoped `ComputeAuthorization` before delegation; it covers Slurm submit, queue polling with accounting fallback, log reads, checksum receipt collection, cancellation, timeout, and failure classification without importing the user-level MCP implementation or opening a remote connection.
- Reuse decision: reviewed Python `subprocess` documentation, Paramiko documentation availability, current core runner contracts, and the configured Chem Compute MCP as a behavior reference. Selected a narrow injected transport port with no added dependency or legacy/user-level MCP import; the later deployment bridge owns actual MCP/SSH configuration.
- Validation: dedicated adapter selector passed 6 tests; required ops package selector passed 29 tests. Touched Ruff and py_compile passed. No remote command, SSH connection, scheduler operation, remote read/write, real compute, or capability promotion occurred.
- Queue outcome: `SYS-T0036` is completed in `INIT-0238`; `SYS-T0037` is released as the separately authorized current remote-smoke task.
- Process delta: slow point: non-interactive pytest output remains unreliable in this desktop shell; repeated work: terminal-mode pytest consistently returns a reliable summary; reusable automation: use terminal-mode focused pytest for affected package selectors until the wrapper is repaired; apply now: yes for this task's closeout commands.

## SYS-T0037 authorized remote smoke path

- Status: claimed after the operator authorized use of idle `yzw-cluster` resources. The smoke must use the existing Chem Compute MCP router and a newly created current ticket; expired historical tickets are not reusable authorization.
- Readiness: `L3_real_compute_or_infra`; `SYS-T0036` is completed. The real validation is limited to a single minimal scheduler lifecycle smoke, first checking node availability, then using one small owned job to prove submission, status, log read, artifact receipt, and cancellation boundary without running a scientific engine calculation.
- Current authorization scope: operator approval permits resource selection from idle nodes as needed. The task-specific ticket records the resources actually requested for this smoke, exact MCP actions, working-directory boundary, expected artifacts, and stop/rollback conditions so the run is observable and cancellable.
- Completion: current workspace source launched an independent Chem Compute MCP process, not the already-loaded installed MCP process. The first ticket was rejected by the current wildcard rule before any mutation; replacement ticket `auth.sys-t0037-slurm-runner-smoke-20260711-r2` was created from current source and passed the command, target, path, resource, artifact, and stop-condition gates.
- Real evidence: `cn7` was idle with all 52 CPUs free. Job `41293` used `compute`, 1 node, 1 task, 1 CPU, and `00:03:00` requested walltime. The scheduler verified workdir, command, stdout, and stderr paths under `/home/gengzi/yzw/chem_compute_system_smoke/20260711/SYS-T0037`; runtime observation returned `RUNNING` and the expected stdout marker. Owned-job cancellation then succeeded and `sacct` reported `CANCELLED by 1000`, elapsed `00:01:50`, node `cn7`, and 1 allocated CPU.
- Artifact and boundary record: SHA-256 receipts cover the remote submit script, stdout, and stderr. The stderr contains only the requested cancellation message. This was a non-science runner lifecycle smoke: no VASP, Gaussian, MD, or ML calculation, artifact promotion, scientific result, claim release, capability promotion, or remote cleanup/delete occurred.
- Queue outcome: `SYS-T0037` is completed in `INIT-0239`; `SYS-P009` is complete, and the next four independent package-entry audits are released. The remote runner capability remains open because the new `SshSlurmRunner` adapter is not yet bound to this real MCP/SSH transport.
- Process delta: slow point: the legacy `system_completion_plan.py` static bootstrap silently overwrote current claim state when invoked for help; repeated-risk source: a generator treated as a status command; reusable safeguard: default invocation now only displays help, and destructive bootstrap replacement requires `--write-static-bootstrap --force`; apply now: yes.
- Validation: current-source MCP protocol self-check exposed the required router tools; the real lifecycle recorded `cn7` idle state, submit receipt, scheduler workdir receipt, running status, stdout tail, cancellation, `sacct` terminal state, remote SHA-256 receipts, and authorization execution JSONL. Final local checks passed: `check_text_files.py docs/execution/COMPUTE_RUN_REGISTRY.md`, `check_structured_files.py docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json`, `verify_repo_contracts.py`, safe queue-script help guard, and `git diff --check`.

## SYS-T0038 VASP preview-to-production audit

- Status: completed as an `L2_capability_slice` audit. Design requires VASP-owned structure/input, authorized execution preparation, output parsing/gates, and recovery; the audit exposes the current maturity without changing a method profile, default parameter, remote state, artifact store, or claim state.
- Dependency and closure gates: `SYS-T0032` shared reference-state checks and `SYS-T0037` authorized runner evidence are complete. Existing VASP capabilities remain fixture-only, preview-only, or contract-only, so no capability promotion or downstream scientific acceptance is allowed.
- Implementation: `audit_vasp_production_readiness` returns six testable entries: task-family/structure preview and input preview map to `SYS-T0039`; execution preview and runner-port delegation map to `SYS-T0040`; parser/analysis maps to `SYS-T0041`; recovery maps to `SYS-T0042`. Every entry and audit-level flag explicitly denies production readiness, scientific-result capability, and promotion.
- Reuse decision: the audit uses installed Pydantic plus current VASP modules. `pymatgen`, ASE, custodian, external workflow libraries, and legacy code were rejected because this task neither renders/parses VASP files nor adds scheduler/recovery behavior.
- Validation: RED import test failed because the audit API was absent; GREEN audit selector passed; direct VASP package suite passed 31 tests; touched Ruff and py_compile passed. No subprocess, filesystem materialization, remote operation, real compute, scientific default, dependency addition, artifact promotion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0038` is completed in `INIT-0240`; `SYS-T0039` is released but must remain a separate scientific-default/method-profile gate.

## SYS-T0043 Gaussian preview-to-production audit

- Status: completed as part of the `L2_capability_slice` production-readiness audit batch. The audit maps route/input, preflight/execution, parser/thermochemistry, and recovery to `SYS-T0044` through `SYS-T0047` and explicitly denies production readiness, scientific-result capability, and promotion.
- Boundary: no Gaussian method profile, route default, charge/spin policy, resource setting, input file, subprocess, remote action, artifact promotion, or capability promotion was added. `SYS-T0044` remains a separate scientific-default/method-profile gate.
- Reuse and validation: reused existing Gaussian module evidence and installed Pydantic; no external dependency or legacy code was adopted. RED imports were absent; GREEN audit selector and the direct Gaussian package suite passed, together with touched Ruff and py_compile checks.

## SYS-T0048 MD preview-to-production audit

- Status: completed as part of the `L2_capability_slice` production-readiness audit batch. The audit maps system preparation, backend/protocol execution, trajectory/analysis, and recovery to `SYS-T0049` through `SYS-T0052` and explicitly denies production readiness, scientific-result capability, and promotion.
- Boundary: no MD force field, solvent/box, constraint, backend, protocol default, trajectory generation, remote action, artifact promotion, or capability promotion was added. `SYS-T0049` remains a separate scientific-default/method-profile gate.
- Reuse and validation: reused existing MD module evidence and installed Pydantic; no external dependency or legacy code was adopted. RED imports were absent; GREEN audit selector and the direct MD package suite passed, together with touched Ruff and py_compile checks.

## SYS-T0053 ML preview-to-production audit

- Status: completed as part of the `L2_capability_slice` production-readiness audit batch. The audit maps dataset/input, training/evaluation, registry/active-learning, and external evaluation/recovery to `SYS-T0054` through `SYS-T0057` and explicitly denies production readiness, scientific-result capability, and promotion.
- Boundary: no dataset split, feature recipe, leakage threshold, model/training default, external evaluation, remote action, artifact promotion, or capability promotion was added. `SYS-T0054` remains a separate scientific-default/method-profile gate.
- Reuse and validation: reused existing ML module evidence and installed Pydantic; no external dependency or legacy code was adopted. RED imports were absent; GREEN audit selector and the direct ML package suite passed, together with touched Ruff and py_compile checks.

## SYS-T0039 deterministic VASP input renderer

- Status: completed as a separately gated `L2_capability_slice`. The renderer consumes explicit shared structure/coordinate objects, decision references, a versioned VASP method profile, caller-supplied INCAR/KPOINTS values, and a pseudopotential policy manifest; it supplies no scientific default.
- Implementation: `render_vasp_input_bundle` produces deterministic in-memory POSCAR, INCAR, KPOINTS, and `POTCAR.manifest.json` records with content hashes. It rejects missing policy, mismatched coordinates, non-periodic structures, invalid cells, ungrouped element order, unsupported method profiles, and unsafe INCAR values. The manifest retains only policy, potential references, and SHA-256 references, never POTCAR content.
- Reuse decision: existing Chem Compute contracts and preview boundaries were reused. Current-source MCP input behavior was treated as a behavior reference only. `pymatgen` is MIT and available in the managed runtime, but was not adopted because package dependency adoption is a separate gate; no legacy code was used.
- Validation: RED failed because the renderer API was absent. GREEN focused VASP selector passed 18 tests; touched Ruff, structured queue validation, repository contracts, and diff check passed. No network, subprocess, filesystem materialization, remote operation, real compute, scientific default, dependency addition, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0039` is completed in `INIT-0242`; `SYS-T0040` is released and remains limited to preflight/submit packaging.
- Process delta: slow point: unscoped state replacement can alter a package rather than its intended task; reusable improvement: queue updates now need task/package identifiers in every patch hunk; apply now: yes.

## SYS-T0040 VASP preflight and runner submit package

- Status: completed as a no-side-effect `L2_capability_slice`. The preflight consumes the completed renderer's receipt plus caller-supplied approval, authorization, resource, and output expectations, then builds existing shared runner DTOs only when every gate passes.
- Implementation: `build_vasp_runner_submit_package` checks safe rendered input roles, materialized input roles, final-input approval, POTCAR policy, authorization expiry/plugin/profile/command scope, node/CPU/walltime budgets, and stop conditions. A blocked package contains no `RunnerSubmitRequest`; a passing one still explicitly denies runner dispatch and remote mutation.
- Reuse decision: reused current Chem Compute core runner contracts and VASP preview/preflight boundaries. Current-source MCP behavior was inspected only to prevent duplicate runner logic. No external or legacy dependency was adopted.
- Validation: RED import coverage preceded implementation. GREEN focused VASP selector passed 10 tests, including missing files, authorization command scope, resource budget, and stop-condition blockers; touched Ruff, queue structure, repository contracts, and diff check passed. No file materialization, local process, SSH/SLURM, remote action, real compute, scientific conclusion, or capability promotion occurred.
- Queue outcome: `SYS-T0040` is completed in `INIT-0243`; `SYS-T0041` is released for parser and post-processing work.
- Process delta: slow point: several VASP preflight boundaries independently require the same core request identities; repeated work: only this package currently constructs the no-dispatch handoff; reusable automation: none justified yet; proposed rule/script change: no; apply now: no.

## SYS-T0041 VASP parser and post-processing

- Status: completed as a fixture-bounded `L2_capability_slice`. The parser consumes only caller-supplied in-memory output text and existing artifact receipts, never a production workdir or remote path.
- Implementation: `parse_vasp_output_fixture_bundle` reads OUTCAR completion/energy/force markers, vasprun.xml terminal energy/forces, and CONTCAR structure summaries; it creates shared parsed-result, provenance, and evidence records. Malformed XML returns an explicit failed gate. `build_vasp_adsorption_energy_fixture_analysis` accepts explicit reference and method refs, performs arithmetic for engineering inspection, and keeps the result blocked from scientific use.
- Reuse decision: reused core result/evidence/provenance contracts, the existing OSZICAR replay boundary, and current-source MCP behavior as a reference only. The narrow standard-library parser was selected instead of a new dependency or complete VASP I/O replacement; no legacy code was used.
- Validation: RED import collection failed before the parser API existed. GREEN output selector passed 4 tests, including malformed XML and zero e_0 energy; full VASP package selector passed 43; touched Ruff, queue structure, repository contracts, and diff check passed. No collection, filesystem parsing of production workdirs, SSH/SLURM, remote action, real compute, claim release, scientific conclusion, or capability promotion occurred.
- Queue outcome: `SYS-T0041` is completed in `INIT-0244`; `SYS-T0042` is released for recovery policy work.
- Process delta: slow point: parser semantics have several independently testable format markers; repeated work: this is the first VASP output parser slice; reusable automation: none justified yet; proposed rule/script change: no; apply now: no.

## SYS-T0042 VASP recovery policy

- Status: completed as a local, review-only `L2_capability_slice`. Recovery plans classify a failure but have no authority to retry, restart, recollect, or mutate any system state.
- Implementation: `classify_vasp_failure` now distinguishes SCF/ionic nonconvergence, stale static-from-relax, missing artifact, queue/scheduler failure, parser ambiguity, reference-state absence, and unclassified terminal failure. Each recoverable branch supplies the required evidence and authorization blockers before its proposed next action; reference-state absence remains non-recoverable and science-blocked.
- Reuse decision: reused core `FailureRecord`/`RecoveryPlan`, existing VASP recovery policy, and current-source MCP behavior references. No third-party dependency or legacy code was adopted, and no engine-local runner, queue, artifact store, or authorization system was introduced.
- Validation: RED recovery coverage failed three missing classifications. GREEN recovery selector passed 5 tests; full VASP package selector passed 48; touched Ruff, queue structure, repository contracts, and diff check passed. No restart, artifact recollection, scheduler/SSH action, remote mutation, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0042` and `SYS-P010` are completed in `INIT-0245`. The remaining VASP production gap is explicit authorized final-input, runner/collection, and real-validation evidence after cross-engine acceptance prerequisites.
- Process delta: slow point: recovery records need distinct failure semantics before they can safely share an operator workflow; repeated work: this is the first domain recovery completion slice; reusable automation: none justified yet; proposed rule/script change: no; apply now: no.

## SYS-T0044 Gaussian explicit GJF renderer

- Status: completed under the confirmed no-default policy. It renders caller-supplied method, basis, route, solvent, resources, charge/spin, and geometry as in-memory GJF text only.
- Validation: RED import then GREEN focused selector passed 7 with Ruff, queue structure, and repository contracts. No dependency, file write, runner, remote action, compute, claim release, or promotion occurred.

## SYS-T0045 Gaussian preflight and runner submit package

- Status: completed as a no-side-effect `L2_capability_slice`. The preflight consumes the completed Gaussian input preview plus caller-supplied final-input approval, materialized input manifest, authorization, resource envelope, expected artifacts, and submit command, then builds existing shared runner DTOs only when every gate passes.
- Implementation: `build_gaussian_runner_submit_package` checks input preview readiness, materialized `.gjf` presence, final approval, expected log/checkpoint/stdout/stderr roles, authorization expiry/plugin/profile/command scope, node/CPU/walltime budgets, and stop conditions. A blocked package contains no `RunnerSubmitRequest`; a passing one still explicitly denies runner dispatch and remote mutation.
- Reuse decision: reused current Chem Compute core runner contracts and Gaussian preview/preflight boundaries. Current-source MCP Gaussian runbook behavior was used only as a gate reference. No external dependency or legacy code was adopted.
- Validation: focused Gaussian domain-chain selector passed 10 tests, including missing final approval, missing `.gjf`, incomplete artifact expectations, authorization command scope, CPU budget, and stop-condition blockers; touched Ruff, queue structure, repository contracts, and diff check passed. No file materialization, local process, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0045` is completed in `INIT-0247`; `SYS-T0046` is released for Gaussian parser and thermochemistry work.
- Process delta: slow point: Gaussian submit gates repeat the same core request identity checks already needed by VASP; repeated work: second domain runner-submit preflight now shares the pattern; reusable automation: not yet, because parser and recovery tasks have different risk shapes; proposed rule/script change: no; apply now: no.

## SYS-T0046 Gaussian parser and thermochemistry

- Status: completed as a fixture-bounded `L2_capability_slice`. The parser consumes caller-supplied in-memory Gaussian log text and an existing artifact receipt, never a production workdir, remote path, or collected artifact store.
- Implementation: `parse_gaussian_log_fixture` now records route metadata, normal/error/incomplete termination status, SCF energy, full frequency list, imaginary-mode count, Gaussian thermochemistry corrections and sums, failure class, parser blockers, and evidence metadata. `analyze_gaussian_thermochemistry` exposes those parsed fields while keeping thermochemistry claims blocked behind authorized real-compute, reference-state, citation, and release gates.
- Reuse decision: reused the existing Gaussian toolkit parser as a base plus core parsed-result/evidence/provenance contracts. `cclib` remains an existing optional parser bridge and future deeper parser candidate, but no new dependency was adopted for this fixture-bound slice.
- Validation: RED parser selector failed on missing `route_metadata` and `termination_status`; GREEN parser selector passed 2 tests, domain-chain selector passed 10, and full Gaussian package selector passed 22. Touched Ruff, queue structure, repository contracts, and diff check passed. No artifact collection, production workdir parsing, SSH/SLURM, remote action, real compute, scientific claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0046` is completed in `INIT-0248`; `SYS-T0047` is released for Gaussian recovery policy work.
- Process delta: slow point: parser fixtures need compact but realistic thermochemistry markers; repeated work: VASP and Gaussian parsers now both use fixture-bound evidence packages; reusable automation: none justified until MD parser shape is known; proposed rule/script change: no; apply now: no.

## SYS-T0047 Gaussian recovery policy

- Status: completed as a local, review-only `L2_capability_slice`. Recovery plans classify failures and proposed next actions, but they do not authorize retry, restart, artifact transfer, queue actions, or remote mutation.
- Implementation: `classify_gaussian_failure` now maps SCF, optimization, frequency rerun, memory, walltime, malformed-output/parser, frequency-validation, evidence-gap, and unknown failures into explicit strategies: retry preparation requiring review and compute authorization, artifact recollection without rerun authority, science-blocked or negative-result handling, and manual triage.
- Reuse decision: reused existing core `FailureRecord`/`RecoveryPlan`/`GateResult` contracts and existing Gaussian toolkit recovery options where applicable. Custodian-style recovery remains a behavior reference only; no third-party dependency or legacy code was adopted.
- Validation: RED recovery selector failed 5 tests for missing policy distinctions. GREEN recovery selector passed 5 tests; full Gaussian package selector passed 27 after updating the older domain-chain strategy assertion. Touched Ruff, queue structure, repository contracts, and diff check passed. No checkpoint mutation, retry execution, artifact collection, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0047` and `SYS-P011` are completed in `INIT-0249`. Gaussian still needs real artifact collection/qualification, runner transport evidence, and authorized real-compute validation under `SYS-T0080` before production scientific readiness.
- Process delta: slow point: recovery-policy tasks repeat similar review-only blocker structures across engines; repeated work: VASP and Gaussian recovery classifiers now share the same local-policy shape; reusable automation: a small helper could eventually standardize recovery gate construction, but MD/ML recovery semantics are still pending; proposed rule/script change: no; apply now: no.

## SYS-T0049 MD system preparation

- Status: completed as a no-write, explicit-input `L2_capability_slice`. The system-preparation preview now requires caller-supplied method profile, topology asset, coordinate asset, solvent model, box spec, constraint profile, validation receipt, and compatible force-field refs before it can mark assets ready.
- Implementation: `MdSystemPreparationRequest` rejects force-field mismatches against topology-review metadata, rejects unsafe `auto/default` scientific refs, requires topology and coordinate asset refs to be listed in the system assets, and carries the explicit refs into `MdSystemPreparationPreview`. Missing topology evidence remains blocked and cannot be marked asset-ready.
- Reuse decision: reused existing core `ScientificSystem` and `TopologyReviewPacket` contracts plus the current MD preview boundary. OpenMM, GROMACS, LAMMPS, ParmEd, MDAnalysis, and MDTraj remain future adapter candidates; no dependency was adopted and no MD engine/tool was invoked.
- Validation: RED domain-chain selector failed 3 tests for missing explicit fields and missing force-field/default rejection. GREEN domain-chain selector passed 6 tests; full MD package selector passed 11; touched Ruff passed. No topology materialization, coordinate writing, backend execution, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0049` is completed in `INIT-0250`; `SYS-T0050` is released for the next MD protocol/backend package slice. ML `SYS-T0054` remains available in the queue but was not claimed.
- Process delta: slow point: scientific-default gates need explicit refs in tests before implementation; repeated work: VASP, Gaussian, and MD now all enforce caller-supplied scientific inputs at their first domain-preparation boundary; reusable automation: none yet, because MD protocol/backend still needs its own shape; proposed rule/script change: no; apply now: no.

## SYS-T0050 MD protocol and backend package

- Status: completed as a no-write, no-dispatch `L2_capability_slice`. The backend preview now exposes deterministic backend capability metadata, and protocol preview now emits a blocked runner-package preview only for compatible backend/resource/trajectory combinations.
- Implementation: added backend profiles for OpenMM, GROMACS, and LAMMPS as internal capability metadata; rejected candidate sets that cannot satisfy required features; added `MdResourceEnvelope`, `MdTrajectoryExpectation`, and `MdBackendRunnerPackage` DTOs; and blocked unsupported backend/feature, runner-profile, ensemble, and trajectory-format combinations before runner package emission.
- Reuse decision: reused existing MD preview boundaries and P0 side-effect rules. OpenMM, GROMACS, and LAMMPS remain behavior references/future adapters only; no dependency was added, no engine binary was called, and no installed MCP runtime was used for debugging.
- Validation: RED target selector failed 5 tests for missing backend capability fields, lammps feature rejection, and missing resource/trajectory runner-package DTOs. GREEN target selector passed 12 tests; full MD package selector passed 14; touched Ruff passed. No topology/protocol materialization, runner dispatch, SSH/SLURM, remote action, real compute, artifact-store write, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0050` is completed in `INIT-0251`; `SYS-T0051` is released for trajectory ingest and analysis. ML `SYS-T0054` remains available but was not claimed.
- Process delta: slow point: protocol package tests need repeated no-dispatch boundary assertions; repeated work: VASP, Gaussian, and MD now all separate runner-package data from real runner submission; reusable automation: a later helper could standardize runner-package preview boundary checks after MD trajectory/recovery is complete; proposed rule/script change: no; apply now: no.

## SYS-T0051 MD trajectory ingest and analysis

- Status: completed as a parser-replay `L2_capability_slice`. Trajectory metrics fixtures now carry metric units, source-artifact evidence refs, provenance metric keys, and analysis summary unit/evidence metadata.
- Implementation: added MD fixture unit bindings for frame, time, sampling interval, MSD slope, candidate diffusion coefficient, replicate count, and energy drift; bound each metric to the source artifact id; recorded unit/evidence metadata in `EvidenceRecord` and `ProvenanceEvent`; and blocked unsupported unit systems in the trajectory quality gate and analysis gate.
- Reuse decision: reused existing core `ParsedResult`, `GateResult`, `EvidenceRecord`, and `ProvenanceEvent` contracts. MDAnalysis and MDTraj remain future production parser/analysis candidates; no dependency was added and no real trajectory file was read.
- Validation: RED MD package selector failed 2 tests for missing `unit_bindings` and unknown-unit blocking. GREEN MD package selector passed 15 tests; touched Ruff passed. No production-workdir read, MD engine invocation, artifact collection, SSH/SLURM, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0051` is completed in `INIT-0252`; `SYS-T0052` is released for MD recovery policy. ML `SYS-T0054` remains available but was not claimed.
- Process delta: slow point: fixture metric tests need explicit unit/evidence assertions to avoid false science readiness; repeated work: VASP, Gaussian, and MD parser surfaces now bind parsed values to evidence metadata while preserving non-promotion; reusable automation: a small parser-evidence assertion helper could help later acceptance packs, but not yet enough repetition in MD; proposed rule/script change: no; apply now: no.

## SYS-T0052 MD recovery policy

- Status: completed as a review-only `L2_capability_slice`. MD recovery now separates stability retry preparation, missing trajectory artifact recollection, backend retry preparation, analysis rework or negative-result handling, system-preparation blockers, and operator triage.
- Implementation: added focused recovery tests and extended `classify_md_failure` with distinct strategies for unstable energy/stability failures, missing trajectory artifacts, backend/runner launch failures, analysis/parser/unit failures, topology/parameter failures, and unknown failures. All branches remain blocked by review and authorization gates before any side effect.
- Reuse decision: reused existing core `FailureRecord`, `RecoveryPlan`, and `GateResult` contracts. No recovery framework, scheduler helper, MD runtime, or dependency was added.
- Validation: RED MD package selector failed 6 recovery tests for generic strategy names and missing backend/analysis branches. GREEN MD package selector passed 21 tests; touched Ruff passed. No restart, retry, artifact recollection, queue action, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0052` is completed in `INIT-0253`; `SYS-P012` local MD production-chain slice is complete. Only ML `SYS-T0054` remains available, and it was not claimed because model setup is intentionally deferred.
- Process delta: slow point: recovery tasks repeat branch-specific test patterns across engines; repeated work: VASP, Gaussian, and MD now all have review-only recovery classifiers; reusable automation: not yet, because each engine's recovery semantics differ materially; proposed rule/script change: no; apply now: no.

## SYS-T0054 ML dataset and feature freeze

- Status: completed as a local `L2_capability_slice` under the scientific-default/method-profile gate. Dataset freeze now requires explicit split strategy and feature recipe refs before snapshot creation.
- Implementation: `DatasetSnapshot` now carries source SHA-256 records, split strategy, split refs with row counts, feature recipe, leakage check records, and reproducibility hashes for schema and row order. The freeze path rejects target-column leakage, split-column leakage, cross-split row-identity leakage, mutable tuple-field inputs, missing source evidence, missing columns, and unsupported split strategies. ML input preview now blocks target/feature/split specs that do not match the frozen snapshot.
- Reuse decision: reused the current Chem Compute ML preview surface and Pydantic models; inspected user-owned legacy dataset/split/DVC/MLflow provider paths as behavior references only; considered scikit-learn, DVC, MLflow, and DeepChem-style dataset/split concepts as future adapters. No legacy code, third-party code, or new dependency was adopted.
- Validation: RED dataset-freeze selector failed on missing `FeatureRecipeSpec`; GREEN dataset selector passed 6 tests and full ML package selector passed 11. Touched Ruff passed. No model download, training, benchmark execution, registry write, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0054` is completed in `INIT-0254`; `SYS-T0055` is released for training/evaluation package work.
- Process delta: slow point: ML slices need repeated explicit method/profile refs in fixtures to avoid hidden defaults; repeated work: VASP, Gaussian, MD, and ML now all gate first production-chain objects with explicit refs; reusable automation: none yet, because training/evaluation will determine the reusable ML fixture builder shape; proposed rule/script change: no; apply now: no.

## SYS-T0055 ML training and evaluation package

- Status: completed as a local `L2_capability_slice`. The ML package now compiles a deterministic small-run training/evaluation package from the frozen input preview, explicit resource profile, stop conditions, model output contract, metric values, metric directions, and benchmark targets.
- Implementation: added ML-owned resource profile, stop-condition, model-output-contract, and metric-evidence DTOs; `compile_ml_training_evaluation_preview` now emits deterministic metric evidence, a stable determinism key, expected artifact roles, and a model-prediction `EvidenceRecord`. `analyze_ml_training_evaluation_package` reports metric evidence and keeps model registry review, external evaluation, and accepted-claim release blocked.
- Reuse decision: reused current Chem Compute ML/Pydantic and core evidence/gate contracts; inspected prior ML dataset/split/DVC/MLflow rows and legacy benchmark/provider behavior as references only; checked scikit-learn metrics, MLflow registry/dataset tracking, and DVC data/model versioning as future adapter candidates. No model was downloaded, no training framework or registry dependency was added, and no legacy code was copied.
- Validation: RED domain-chain selector failed 4 tests for missing `MlTrainingResourceProfile`, stop-condition, model-output-contract, metric-evidence, and analysis APIs. GREEN domain-chain selector passed 5 tests; full ML package selector passed 13; touched Ruff, queue structure, repository contracts, and diff check passed. No training execution, benchmark execution, model registry write, model download, remote action, real compute, artifact-store write, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0055` is completed in `INIT-0255`; `SYS-T0056` is released for model registry and active-learning bridge work.
- Process delta: slow point: ML package fixtures repeat resource/stop/metric boundary construction; repeated work: VASP, Gaussian, MD, and ML runner-adjacent packages now all separate typed execution packages from real dispatch; reusable automation: not yet, because `SYS-T0056` will decide whether metric/model-card fixture helpers should be shared; proposed rule/script change: no; apply now: no.

## SYS-T0056 ML model registry and active learning bridge

- Status: completed as a local `L2_capability_slice`. The active-learning bridge now packages a registry-review-only model card candidate plus evidence-bound campaign task proposals for ranked candidates.
- Implementation: added ML-owned selection criteria, model registry candidate, and campaign task proposal DTOs. `build_ml_active_learning_bridge` now requires explicit selection criteria, checks candidate uncertainty, binds training metric evidence to model-card and campaign-task proposals, emits side-effect-free campaign task candidates, and blocks proposal emission when uncertainty evidence is missing.
- Reuse decision: reused current Chem Compute ML training/evidence contracts and core evidence/gate models; checked MLflow model registry/model packaging docs and modAL/scikit-learn active-learning/calibration references as future adapter candidates. No MLflow, modAL, scikit-learn, BoTorch, registry dependency, training runtime, or legacy provider code was adopted.
- Validation: RED ML package selector failed 2 tests for missing `MlActiveLearningSelectionCriterion` and campaign-task/model-card outputs. GREEN ML package selector passed 14 tests; touched Ruff, queue structure, repository contracts, and diff check passed. No model registry write, model promotion, campaign task creation, external evaluation request, training execution, remote action, real compute, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0056` is completed in `INIT-0256`; `SYS-T0057` is released for ML recovery policy work.
- Process delta: slow point: active-learning tests repeatedly construct the full dataset -> training -> bridge fixture chain; repeated work: ML downstream slices now need the same bounded fixture setup; reusable automation: a small ML fixture builder may be justified after `SYS-T0057` if recovery needs the same chain; proposed rule/script change: no; apply now: no.

## SYS-T0057 ML recovery policy

- Status: completed as a local `L2_capability_slice`. The ML recovery classifier now distinguishes retry-preparation from rejection for training, metric, external-evaluation, dataset-drift/leakage, registry, benchmark/feature, and unknown failures.
- Implementation: `classify_ml_failure` now maps training runtime/resource failures to authorization-gated retry preparation; external evaluation failures to traceable artifact recollection; bad metric/target failures to non-retryable benchmark review and negative/inconclusive result handling; and dataset drift/leakage to non-retryable holdout/leakage review. All branches still return `RecoveryPlan`/`GateResult` and perform no side effects.
- Reuse decision: reused current Chem Compute core recovery contracts and adjacent VASP/Gaussian/MD recovery patterns; inspected user-owned legacy ML benchmark/holdout/leakage and MLflow-provider behavior as behavior references only; checked MLflow, Ray Train, scikit-learn, DVC, and Evidently documentation as future adapter/behavior references. No dependency, vendor code, legacy code, model download, or training runtime was adopted.
- Validation: RED recovery selector failed 4 tests because training timeout, external-evaluation artifact failure, bad metrics, and dataset drift were not classified into the required retry/rejection branches. GREEN recovery selector passed 5 tests and full ML package selector passed 19 tests; touched Ruff and queue structure checks passed before ledger closeout. No training execution, benchmark execution, external evaluation request, registry write, remote action, real compute, artifact-store write, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0057` is completed in `INIT-0257`; `SYS-P013` is complete and `SYS-T0058` is released for campaign orchestration gap audit.
- Process delta: slow point: recovery-policy tasks repeat branch-specific blocker/action assertions across engines; repeated work: VASP, Gaussian, MD, and ML now all use shared `RecoveryPlan` classifiers while keeping execution/retry authorization separate; reusable automation: not yet, because each engine still has materially different recovery semantics; proposed rule/script change: no; apply now: no.

## SYS-T0058 campaign orchestration gap audit

- Status: completed as a read-only `L2_capability_slice`. The campaign package now exposes a tested audit that maps hypothesis routing, multi-engine DAG scheduling, active-learning campaign admission, repair branch orchestration, and cross-engine dry-run evidence gaps to `SYS-T0059`, `SYS-T0060`, and `SYS-T0061`.
- Implementation: added `CampaignOrchestrationGap`, `CampaignOrchestrationGapAudit`, and `audit_campaign_orchestration_gaps`; exported the audit API; and kept each gap open with explicit non-goals so the audit cannot be mistaken for an implemented scheduler, repair loop, active-learning admission path, or dry-run e2e proof. During required validation, campaign no-op runner authorizations were aligned with the current VASP `RunnerPort` command preview and core `noop_runner_admission` ticket action.
- Reuse decision: reused existing campaign research-decision/task-graph/dry-run assets, ML active-learning proposals, and core repair contracts; inspected user-owned legacy mission loop/executor and ML orchestration provider behavior as references only; considered NetworkX, Dask, Prefect, and jobflow as workflow behavior references without adopting a dependency.
- Validation: RED audit selector first failed because the audit API was absent. GREEN audit selector passed 2 tests. The required campaign package selector initially failed 16 existing dry-run authorization tests, then passed 78 tests after the local no-op authorization alignment; touched Ruff, queue structure, repository contracts, and diff check passed. No scheduler implementation, proposal admission mutation, queue consumer, repair sandbox, remote action, real compute, artifact-store write, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0058` is completed in `INIT-0258`; `SYS-T0059` is released for multi-engine DAG scheduler work while `SYS-P014` remains open.
- Process delta: slow point: broad package validation can expose stale local authorization fixtures unrelated to the new audit surface; repeated work: no-op runner and campaign dry-run must keep command previews and ticket actions identical across core, VASP, CLI, and tests; reusable automation: a later helper could derive runner-admission authorizations from the actual `MaterializedInputBundle`; proposed rule/script change: no; apply now: no.

## SYS-T0059 multi-engine DAG scheduler

- Status: completed as a local `L2_capability_slice`. The campaign package now has a pure scheduler surface for VASP/Gaussian/MD/ML DAG nodes that determines deterministic execution order, runnable nodes, pending dependencies, failure-blocked nodes, resource hints, and evidence refs.
- Implementation: added `CampaignDagNodeSpec`, node result/state/schedule DTOs, and `schedule_multi_engine_campaign_dag`; exported the scheduler API; retained the existing single-engine ResearchDecision task-graph compiler unchanged; and provided `to_workflow_graph()` projection back into core `WorkflowGraph`.
- Reuse decision: reused current core `WorkflowNode`/`WorkflowEdge`/`WorkflowGraph` contracts and campaign task-graph boundaries; inspected legacy mission loop/executor and ML orchestration provider status/step behavior as references only; checked NetworkX, Prefect, jobflow, and FireWorks official workflow/DAG semantics as references. No workflow runtime dependency, store, worker, queue, or legacy framework was adopted.
- Validation: RED scheduler selector failed because the scheduler API was absent. GREEN scheduler selector passed 3 tests; research-decision compatibility selector passed 30 tests; full campaign selector passed 81 tests; touched Ruff passed. No runner dispatch, queue consumer, remote action, real compute, durable store write, claim release, repair reentry, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0059` is completed in `INIT-0259`; `SYS-T0060` is released for repair branch orchestration while `SYS-P014` remains open.
- Process delta: slow point: DAG state tests need explicit no-dispatch/no-promotion assertions even when they only manipulate local DTOs; repeated work: campaign and runner-adjacent slices repeatedly need actual-state enums separate from execution authority; reusable automation: not yet, because `SYS-T0060` repair branch semantics may need a different state helper; proposed rule/script change: no; apply now: no.

## SYS-T0060 repair branch orchestration

- Status: completed as a local, no-dispatch `L2_capability_slice`. The campaign package now exposes a repair-branch orchestration surface that turns repair validation evidence into explicit sandbox/verification states and mainline reentry permissions.
- Implementation: added `CampaignRepairBranchRequest`, `CampaignRepairBranchOrchestration`, and `orchestrate_campaign_repair_branch`; reused the existing core recovery-admission event plan; exported the campaign API; and added model validation that rejects manual attempts to let unverified branch results replace mainline state.
- Reuse decision: reused current Chem Compute `chem_compute_core.repair_contracts` instead of adding a new repair runtime or depending on `chem_compute_ops`; inspected legacy mission-loop/executor and ML orchestration-provider behavior as references only; checked custodian official recovery/validator workflow semantics as a behavior reference. No dependency, legacy code, sandbox runtime, patch runner, queue worker, or workflow engine was adopted.
- Validation: RED repair selector failed because the campaign repair orchestration API was absent. GREEN repair selector passed 3 tests after tightening the validation error to the high-risk mainline-state replacement field. Required campaign+ops selector passed 113 tests; touched Ruff, py_compile, queue structure, repository contracts, and diff check passed. No sandbox command execution, patch application, runner dispatch, queue consumer, remote action, real compute, durable write, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0060` is completed in `INIT-0260`; `SYS-T0061` is released for campaign dry-run e2e while `SYS-P014` remains open.
- Process delta: slow point: repair orchestration tests need both result flags and model-tamper checks to avoid false mainline readiness; repeated work: campaign orchestration slices repeatedly separate local DTO state from execution authority; reusable automation: not yet, because `SYS-T0061` dry-run evidence may define a broader helper shape; proposed rule/script change: no; apply now: no.

## SYS-T0061 campaign dry-run e2e

- Status: completed as a local `L2_capability_slice` matching the task's explicit dry-run acceptance. The campaign package can now take research decision refs, a selected workflow ref, and at least two engine-family DAG nodes, run the local scheduler, and emit reportable evidence refs for a multi-engine campaign dry-run.
- Implementation: added `CampaignMultiEngineDryRunRequest`, `CampaignMultiEngineNodeEvidence`, `CampaignMultiEngineDryRunReceipt`, and `orchestrate_multi_engine_campaign_dry_run`; reused `schedule_multi_engine_campaign_dag` and core `WorkflowGraph` projection; exported the new API; and added validation that blocks single-engine dry-runs, nodes without expected evidence refs, dispatch approval, real-compute approval, persistent-write approval, and claim release.
- Reuse decision: reused existing Chem Compute campaign scheduler and core workflow contracts. Existing NetworkX, Prefect, jobflow, FireWorks, and legacy mission-loop/orchestration references remained behavior references only; no dependency, legacy code, workflow runtime, runner, queue worker, or store was adopted.
- Validation: RED dry-run e2e selector failed because the multi-engine dry-run API was absent. GREEN dry-run e2e selector passed 3 tests. Required campaign selector passed 87 tests; touched Ruff, py_compile, queue structure, repository contracts, and diff check passed. No runner dispatch, queue consumer, remote action, real compute, persistent write, claim release, dependency adoption, accepted scientific result, or capability promotion occurred because this queue item's acceptance is explicitly dry-run evidence.
- Queue outcome: `SYS-T0061` is completed in `INIT-0261`; `SYS-P014` is complete. The next queue package has no `available` task yet because `SYS-T0063` to `SYS-T0065` remain under the `database_or_storage_write` hard gate and should be handled as a separately authorized storage slice.
- Process delta: slow point: repeated local-only campaign slices can look like avoidance of real validation; repeated work: ledgers must distinguish acceptance-required dry-run from later authorized real execution; reusable automation: no new script yet; proposed rule/script change: none in this scoped commit, but the next storage/real-compute task should use an authorization record and real isolated resources by default; apply now: no.

## SYS-T0063 local metadata store profile

- Status: completed as an authorized local-storage `L2_capability_slice`. The system now has a core metadata-store profile contract and an ops-owned local SQLite adapter that can run migrations, write metadata records, roll back schema, and prove transaction failure leaves no partial records.
- Implementation: added core `MetadataStoreProfile`, `MetadataStoreMigration`, `MetadataStoreMigrationPlan`, `MetadataStoreRecord`, transaction and receipt DTOs, plus `build_local_metadata_store_profile`; added ops `apply_local_metadata_migrations`, `rollback_local_metadata_migrations`, `write_local_metadata_records`, and `read_local_metadata_record`; updated storage-boundary audit status from missing to partial for local metadata profile and local migration/rollback execution.
- Authorization: created `auth.sys-t0063-local-metadata-store-20260712` and execution JSONL. The allowed side effect is pytest temp local SQLite writes only. Shared PostgreSQL, MinIO/S3, Qdrant, NATS, Redis, SSH/SLURM, production data writes, destructive deletion, artifact promotion, claim release, and scientific-result acceptance remain blocked.
- Reuse decision: used Python standard-library `sqlite3` for the local isolated profile after checking official SQLite/Python transaction behavior and keeping production PostgreSQL as the ADR-defined target. No dependency, legacy code, object-store client, vector-store client, queue worker, or production database adapter was adopted.
- Validation: RED failed on missing metadata-store imports. GREEN local selectors passed 5 tests. Closeout selector passed 6 tests after correcting queue status; Ruff, py_compile, queue structure, and repository contracts passed. The broad requested core+ops selector ran once and produced 455 passed / 12 failed; the task-caused queue consistency failure was fixed, while remaining failures were existing Gaussian/structure/VASP MCP fixture failures outside the metadata-store implementation.
- Queue outcome: `SYS-T0063` is completed in `INIT-0262`; `SYS-T0064` and `SYS-T0065` remain blocked by storage-write gates for object-store and vector-index persistence.
- Process delta: slow point: broad core+ops validation includes unrelated MCP integration fixtures and took 34 minutes before surfacing unrelated failures; repeated work: storage tasks need a local authorized side-effect record before code; reusable automation: a future focused validation alias for storage slices would reduce noise; proposed rule/script change: no in this commit; apply now: no.

## SYS-T0064 local object store abstraction

- Status: completed as an authorized local-storage `L2_capability_slice`. The system now has a core object-store profile contract that can write bytes to content-addressed local `file://` paths only after authorization, namespace, and storage-budget checks pass.
- Implementation: added core `ObjectStoreProfile`, `ObjectStoreNamespacePolicy`, `ObjectStoreWriteRequest`, `ObjectStoreWriteReceipt`, `build_local_object_store_profile`, and `write_local_object_store_bytes`; the writer emits SHA-256 `ArtifactReceipt` metadata and denied receipts for unsafe namespace prefixes, missing tickets, or S3/shared profiles. Updated storage-boundary audit status details from protocol-only to local object-write partial coverage.
- Authorization: created `auth.sys-t0064-local-object-store-20260712` and execution JSONL. The allowed side effect is pytest temp local file writes only. MinIO/S3, shared object storage, PostgreSQL, Qdrant, NATS, Redis, SSH/SLURM, production data writes, destructive deletion, artifact promotion, claim release, and scientific-result acceptance remain blocked.
- Reuse decision: used Python standard-library `hashlib`/`pathlib` and existing Chem Compute `ArtifactReceipt` contracts; considered boto3, MinIO Python SDK, and fsspec as later adapter options but did not adopt a dependency because this task only implements the local contract and denied-write gate.
- Validation: RED failed on missing object-store imports. GREEN object-store selector passed 3 tests; storage-boundary selector passed 4 tests. Required core selector ran once and produced 427 passed / 12 failed; failures were existing Gaussian workfile indexing/remote timeout, Structure Packmol/canonical package, and VASP MCP preflight/acceptance fixture failures outside the object-store implementation. Ruff, py_compile, queue structure, and repository contracts passed.
- Queue outcome: `SYS-T0064` is completed in `INIT-0263`; `SYS-T0065` remains blocked by the storage-write gate for vector-index persistence.
- Process delta: slow point: broad core validation again spent about 24 minutes on unrelated MCP fixture failures; repeated work: storage slices repeatedly need the same authorization/test/evidence boilerplate; reusable automation: a focused storage-slice validation alias would reduce repeated command assembly; proposed rule/script change: no in this commit because adding another tool would broaden the scoped storage contract change; apply now: no.

## SYS-T0065 local vector index boundary

- Status: completed as an authorized local-storage `L2_capability_slice`. The system now has a knowledge-owned vector-index profile contract that can write/read fixture embeddings to local JSONL only after authorization, vector-count, storage-byte, and dimension checks pass.
- Implementation: added `VectorIndexProfile`, `VectorIndexRecord`, `VectorIndexWriteRequest`, `VectorIndexWriteReceipt`, `build_local_vector_index_profile`, `write_local_vector_index_records`, and `read_local_vector_index_records`; the writer emits denied receipts for missing tickets, dimension mismatch, or Qdrant/shared profiles. Updated `SOURCE_REGISTRY.md` and core storage-boundary audit from missing to partial for local vector-index coverage.
- Authorization: created `auth.sys-t0065-local-vector-index-20260712` and execution JSONL. The allowed side effect is pytest temp local JSONL writes only. Qdrant, shared vector storage, MinIO/S3, PostgreSQL, NATS, Redis, SSH/SLURM, production data writes, destructive deletion, artifact promotion, claim release, and scientific-result acceptance remain blocked.
- Reuse decision: considered Qdrant, FAISS, hnswlib, and ChromaDB. Selected a narrow local JSONL fixture index plus existing Chem Compute gates because this task only needs persistence-boundary proof and denial behavior; no dependency, model download, production vector client, or semantic ranking path was adopted.
- Validation: RED failed on missing vector-index imports. GREEN vector selector passed 4 tests; full knowledge selector passed 16 tests; storage-boundary selector passed 5 tests. Ruff, py_compile, queue structure, text checks, repository contracts, and diff check passed.
- Queue outcome: `SYS-T0065` and `SYS-P015` are completed in `INIT-0264`; `SYS-T0066` is now available.
- Process delta: slow point: none beyond normal ledger updates after the focused local tests; repeated work: storage authorization records now repeated across metadata/object/vector slices; reusable automation: a future storage-slice helper could generate authorization skeletons; proposed rule/script change: no because the storage package is now closed and the next package changes risk class; apply now: no.

## SYS-T0066 CLI/API workflow gap audit

- Status: completed as a read-only `L2_capability_slice`. The CLI package now has a structured audit surface that maps current `chem-compute` commands to required Mission creation, decision review, TaskGraph compile, submit, monitor/status, log inspect, artifact collect, cancel, evidence inspect, report preview, and repair reentry workflows.
- Implementation: added `chem_compute_cli.workflow_audit.audit_cli_workflow_gaps` with machine-readable current-command coverage, missing-command gaps, forbidden shortcut findings, and output-contract gaps. The audit explicitly keeps `SYS-T0067` public command implementation outside this task.
- Boundary: no public CLI command was registered, no Web/API server surface was added, no runner/SSH/SLURM/local subprocess path was introduced, no authorization behavior was loosened, no real compute ran, no persistent store was written, no scientific success or capability promotion was claimed.
- Reuse decision: reused the existing Typer-based CLI package and current Chem Compute command surfaces; no new CLI framework, dependency, third-party audit library, or legacy code was adopted.
- Validation: RED failed on missing `chem_compute_cli.workflow_audit`; GREEN audit selector passed 4 tests. Required CLI selector passed 17 tests after aligning stale dry-run expectations with the current formal `RunnerPort` wording.
- Queue outcome: `SYS-T0066` is completed in `INIT-0265`; `SYS-T0067` is released as available but remains gated by `public_contract_change`.
- Process delta: slow point: the CLI package test revealed stale `Runner` wording after the execution contract became `RunnerPort`; repeated work: future public-command tasks need the same workflow-gap map; reusable automation: the new audit function is the reusable map; proposed rule/script change: no separate tool is needed; apply now: no.

## SYS-T0067 mission and decision CLI commands

- Status: completed as a public-contract `L2_capability_slice`. The public `chem-compute` command family now includes `mission create` and `decision review` JSON commands.
- Implementation: added mission and decision Typer groups in `chem_compute_cli.main`. `mission create` delegates to campaign-owned `build_mission_seed`; `decision review` validates caller-supplied `ResearchDecisionPackageModel` JSON and delegates TaskGraph preview to `compile_research_decision_task_graph` only when the package is approved for TaskGraph planning. Updated the workflow audit so those surfaces are no longer reported missing.
- Boundary: this is a public CLI contract change, but it remains P0/local. The commands do not write authoritative state, compile final domain inputs, dispatch runners, call SSH/SLURM, submit jobs, mutate remote state, release claims, certify science, or promote capability.
- Reuse decision: reused existing Typer CLI wiring and existing campaign Mission/ResearchDecisionPackage/TaskGraph services. No new dependency, CLI framework, workflow runtime, schema engine, or legacy code was adopted.
- Validation: RED failed on missing `mission` and `decision` command groups. GREEN mission/decision selector passed 3 tests, workflow-audit selector passed 4 tests, and required CLI selector passed 20 tests.
- Queue outcome: `SYS-T0067` is completed in `INIT-0266`; `SYS-T0068` is released as available with `authorization_behavior` gate.
- Process delta: slow point: none after the workflow audit existed; repeated work: public CLI commands need standard JSON boundaries and no-side-effect fields; reusable automation: the command payload patterns can be reused by submit/monitor/cancel but authorization gates must be added there; proposed rule/script change: no; apply now: no.

## SYS-T0068 run CLI execution commands

- Status: completed as an authorization-gated `L2_capability_slice`. The public `chem-compute` command family now includes `run submit`, `run observe`, `run logs`, `run collect`, and `run cancel` JSON commands.
- Implementation: added the `run` Typer group in `chem_compute_cli.main`. The commands build shared core runner requests and delegate only to the existing ops `LocalFakeRunner`, with JSON receipts for missing authorization, non-local runner-profile blocking, submit, queue observation, log read, memory artifact collection, and cancellation. Updated the CLI workflow audit and CLI contract doc so submit, monitor/status, log inspect, artifact collect, and cancel are no longer reported as missing.
- Boundary: this changes authorization behavior for the CLI surface but remains local and non-production. No SSH/SLURM adapter was called, no local subprocess was started, no remote job was submitted or cancelled, no persistent state or object store was written, no real compute ran, no artifact was promoted, no scientific success was claimed, and no capability was promoted.
- Reuse decision: reused existing Typer CLI wiring, existing core `RunnerPort` request/result contracts, and existing `LocalFakeRunner`. No new dependency, scheduler client, SSH library, subprocess runner, remote adapter, or legacy code was adopted.
- Validation: RED failed on missing `run` command group and authorization behavior. GREEN run CLI selector passed 3 tests, workflow-audit selector passed 4 tests, and required CLI selector passed 23 tests.
- Queue outcome: `SYS-T0068` is completed in `INIT-0267`; `SYS-T0069` is released as available with no hard gate.
- Process delta: slow point: ledger updates remain heavier than the code slice; repeated work: public CLI slices need the same no-side-effect fields and audit updates; reusable automation: a small CLI command/audit consistency checker could reduce manual review after `SYS-P016`; proposed rule/script change: defer until the package closes; apply now: no.

## SYS-T0069 evidence and repair CLI commands

- Status: completed as a read-only `L2_capability_slice`, closing `SYS-P016`. The public `chem-compute` command family now includes evidence inspection, provenance trace, claim review, report projection coverage, and repair admission/verification/reentry receipt commands.
- Implementation: added `artifact inspect`, `provenance trace`, `claim review`, `ops repair-admit`, `ops repair-verify`, and `ops repair-reenter` in `chem_compute_cli.main`. The commands parse caller-supplied JSON into existing core evidence package, campaign-routed claim review, and ops repair contracts. Updated the workflow audit so evidence inspect, report preview, and repair reentry are no longer reported missing, and updated the CLI contract doc.
- Boundary: no evidence ledger, provenance store, claim store, report store, or authoritative state was written. No report was published, no claim was released, no patch was applied, no validation subprocess ran, no mainline state was replaced, no remote mutation occurred, no real compute ran, no accepted science was claimed, and no capability was promoted.
- Reuse decision: reused existing Typer CLI wiring, core evidence package/lineage helpers, campaign as the CLI-allowed service layer for knowledge claim-evidence binding, ops projection surface, and ops repair helpers. No new dependency, reporting framework, provenance database, workflow runtime, repair executor, validation runner, or legacy code was adopted.
- Validation: RED failed on missing `artifact`, `claim`, and repair command surfaces. GREEN evidence/repair CLI selector passed 3 tests, workflow-audit selector passed 4 tests, and required CLI selector passed 26 tests.
- Queue outcome: `SYS-T0069` and `SYS-P016` are completed in `INIT-0268`; `SYS-T0070` and `SYS-P017` are released as available.
- Process delta: slow point: repeated queue/ledger updates across adjacent CLI slices; repeated work: CLI command coverage and workflow-audit mapping must stay in sync; reusable automation: a focused CLI command/audit consistency checker is now useful after closing `SYS-P016`; proposed rule/script change: add later only if the next package repeats the same drift; apply now: no.

## SYS-T0070 projection and report gap audit

- Status: completed as a read-only `L2_capability_slice`. The ops projection surface now emits a machine-readable `projection_gap_audit` that maps current dry-run report output to result state, evidence level, claim ceiling, claim state, knowledge claim-support gate status, release-decision gaps, overclaim risks, and negative-result package field gaps.
- Implementation: added `build_projection_gap_audit` to `chem_compute_ops.projection_surface`, included its output in `build_projection_surface_from_dry_run_payload`, exported it from `chem_compute_ops`, and added the required ops package selector `packages/chem_compute_ops/tests/test_ops_projection_cli.py`.
- Boundary: no release decision gate was implemented, no negative-result package was created, no internal/external report was generated, no authoritative state or report store was written, no claim was released, no real compute ran, no remote action occurred, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the existing ops projection surface, core evidence/claim eligibility vocabulary already present in receipt payloads, and knowledge projection gate payloads already produced by the campaign dry-run path. No OSS package, report framework, policy engine, or legacy code was adopted.
- Validation: RED failed on missing `projection_gap_audit`. GREEN ops projection selector passed 1 test; existing CLI projection selector passed 1 test; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0070` is completed in `INIT-0269`; `SYS-T0071` is released as available.
- Process delta: slow point: design source anchors for appendix docs 39 and 41 were indexed but had no chunk bodies in the local design KB; repeated work: report tasks need the same result/evidence/release/negative-result boundary map; reusable automation: the new audit payload is the reusable map for `SYS-T0071` to `SYS-T0073`; proposed rule/script change: no separate script yet; apply now: no.

## SYS-T0071 release decision gate

- Status: completed as a local `L2_capability_slice`. The knowledge layer now has a release decision gate that classifies requested outputs as `draft`, `internal`, `publishable`, `rejected`, or `negative` from evidence level and claim eligibility, while keeping claim release as a separate non-performed action.
- Implementation: added `chem_compute_knowledge.release_decision` with `ReleaseDecisionRequest`, `ReleaseDecisionModel`, `ReleaseDecisionKind`, and `decide_release_decision`; exported the interface; and updated ops projection gap audit so a supplied release decision is consumed instead of reported missing.
- Boundary: no accepted claim object was created, no claim release was performed, no report was published, no negative-result package was created, no store was written, no real compute or remote action ran, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused existing core evidence levels, claim eligibility ranks, and knowledge evidence record models. No external policy engine, rules framework, reporting framework, or legacy code was adopted.
- Validation: RED failed on missing release decision exports. GREEN knowledge+ops selector passed 53 tests; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0071` is completed in `INIT-0270`; `SYS-T0072` is released as available.
- Process delta: slow point: none in implementation; repeated work: release/negative/report tasks continue to need explicit no-claim-release fields; reusable automation: the release decision model becomes the reusable gate input for negative-result and final-report tasks; proposed rule/script change: no; apply now: no.

## SYS-T0072 negative result surface

- Status: completed as a read-only `L2_capability_slice`. The ops projection surface now emits a first-class `negative_result_surface` with package ID, trigger ref, negative result kind/class, reason, evidence refs, artifact refs, failure refs, recovery proposal refs, usable-output notes, forbidden claims, and next actions.
- Implementation: added `build_negative_result_surface_from_dry_run_payload`, included `negative_result_surface` in projection output, updated projection gap audit to audit the complete surface, and expanded ops projection tests for non-promotable, failed, rejected, and inconclusive outputs.
- Boundary: no report was published, no negative-result package was persisted, no recovery action was executed, no claim was released, no accepted science was claimed, no real compute or remote action ran, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the existing ops projection payload, release decision payload, evidence refs, gate/run status, and design NegativeResultPackage field shape. No external report/incident framework, rules engine, or legacy code was adopted.
- Validation: RED failed on missing `negative_result_surface` and incomplete negative-result fields. GREEN ops projection selector passed 3 tests; adjacent CLI projection selector passed 1 test; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0072` is completed in `INIT-0271`; `SYS-T0073` is released as available.
- Process delta: slow point: none; repeated work: report qualification fields now need one final wording guard rather than more gap scaffolding; reusable automation: the negative-result surface can feed final report projection; proposed rule/script change: no; apply now: no.

## SYS-T0073 final report projection

- Status: completed as a read-only `L2_capability_slice`. The ops projection surface now emits a `final_report_projection` object that binds authoritative refs, source citations, result wording level, claim eligibility ceiling, allowed/forbidden report sections, a negative-result ref, and a prohibited-phrase guard.
- Implementation: added an internal final-report projection builder to `chem_compute_ops.projection_surface`, included the object in dry-run projection output, and added an ops projection test proving overclaim wording is blocked when dry-run evidence tries to use accepted, scientific-conclusion, or external-release language.
- Boundary: no report was published, no report store was written, no claim release occurred, no negative-result package was persisted, no real compute or remote action ran, no dependency was adopted, no accepted science was claimed, and no capability was promoted.
- Reuse decision: reused existing ops projection payloads, result wording guard terms, evidence/gate/artifact/provenance refs, and the `SYS-T0072` negative-result surface. No external report framework, citation manager, policy engine, or legacy code was adopted.
- Validation: RED failed with `KeyError: 'final_report_projection'`. GREEN ops projection selector passed 4 tests; adjacent CLI projection selector passed 1 test; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0073` and `SYS-P017` are completed in `INIT-0272`; `SYS-T0074` and `SYS-P018` are released as available.
- Process delta: slow point: none; repeated work: report projection tasks now have enough tested fields for acceptance-matrix audit; reusable automation: no new script needed before `SYS-T0074`; proposed rule/script change: no; apply now: no.

## SYS-T0074 acceptance matrix gap audit

- Status: completed as an audit-only `L2_capability_slice`. `TEST_EVIDENCE.md` now lists every acceptance-matrix capability row, its current fixture/local selector, fixture-index status, and the missing production selector gap.
- Implementation: parsed the external design matrix `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`, compared its 18 rows with existing test files, `fixtures/payload_library_index.json`, and current test evidence, then recorded the audit table under `SYS-T0074 acceptance matrix gap audit`.
- Boundary: no production selector was created, no fixture payload was added, no real compute or remote action ran, no persistent store was written, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the external design matrix, current fixture index, existing package tests, and existing `TEST_EVIDENCE` records. No external audit framework, data catalog dependency, or legacy code was adopted.
- Validation: initial repository-contract check failed while `SYS-T0074` was claimed and no task was available; after closeout queue update, repository contracts passed. Text, structured queue, and diff checks passed.
- Queue outcome: `SYS-T0074` is completed in `INIT-0273`; `SYS-T0075` is released as available.
- Process delta: slow point: acceptance-matrix audit required ad hoc parsing of the external design YAML and fixture index; repeated work: `SYS-T0075` will need the same matrix-to-selector map; reusable automation: build the selector tool in `SYS-T0075` rather than adding a temporary script here; proposed rule/script change: no separate change before the registered selector task; apply now: no.

## SYS-T0075 acceptance selector tool

- Status: completed as a local `L2_capability_slice`. The repository now has a focused acceptance selector command that lists or runs area-specific checks for core, runner, VASP, Gaussian, MD, ML, campaign, CLI, and report paths without defaulting to the full test suite.
- Implementation: added `tools/acceptance_selectors.py` with a selector registry, JSON/text listing, focused-runner command composition, and dry-run mode; added selector tests; and registered the tool in the repository contract artifact list.
- Boundary: no selector was promoted to production evidence, no fixture payload was added, no real compute or remote action ran, no persistent store was written, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused `SYS-T0074` acceptance-matrix audit results and the existing `tools/run_focused_tests.py` entry point. No external test-management framework, fixture framework, scheduler, or legacy code was adopted.
- Validation: RED failed while the selector tool did not exist. GREEN selector tests plus the repository routing-contract selector passed 5 tests. Selector JSON listing and dry-run command output worked for the `report` area. Ruff, py_compile, structured queue check, text checks, repository contracts, and diff check passed.
- Queue outcome: `SYS-T0075` is completed in `INIT-0274`; `SYS-T0076` is released as available.
- Process delta: slow point: manual matrix-to-selector mapping has now been encoded once; repeated work: future acceptance rows can be added to the selector registry instead of re-parsing the audit by hand; reusable automation: the selector tool is the reusable automation; proposed rule/script change: no additional process change; apply now: no.

## SYS-T0076 fixture payload library completion

- Status: completed as a fixture-library `L2_capability_slice`. The root payload library now includes the 12 research-decision fixture files identified by `SYS-T0074`, and every payload index entry has explicit owner, expected behavior, validation command, authoritative refs, side-effect level, and qualification ceiling.
- Implementation: added research-question, research-context, candidate-workflow, workflow-score, method/modeling/parameter-decision, decision-package, and missing-ResearchDecisionPackage denial payloads under `fixtures/campaign/`; updated `fixtures/payload_library_index.json`; and strengthened the payload-index test to require those fixtures and verify their no-real-compute boundaries.
- Boundary: no fixture was promoted to production evidence, no real compute or remote action ran, no persistent store was written, no TaskGraph was compiled as success evidence, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: generated static fixture payloads from current `chem_compute_campaign` and `chem_compute_lit` model builders, then stored the generated JSON as repository fixtures. No external fixture framework, data catalog, workflow engine, or legacy code was adopted.
- Validation: RED failed on missing `expected_behavior` and missing research-decision fixture paths. GREEN payload index selector passed 4 tests; campaign research-decision selector passed 30 tests. Structured queue, text checks, Ruff, py_compile, repository contracts, and diff check passed.
- Queue outcome: `SYS-T0076` is completed in `INIT-0275`; `SYS-T0077` is released as available.
- Process delta: slow point: creating static fixture payloads from live model builders is repeatable but still manual; repeated work: future fixture packs need the same index-entry metadata; reusable automation: no new generator is kept because this was a one-time payload-library completion; proposed rule/script change: no; apply now: no.

## SYS-T0077 acceptance evidence policy

- Status: completed as a policy/ledger `L2_capability_slice`, closing `SYS-P018`. `TEST_EVIDENCE.md` now classifies acceptance evidence into `fixture_local`, `local_contract`, `local_smoke`, `authorized_remote_smoke`, and `production_promotion_evidence`.
- Implementation: added the evidence-policy table to `TEST_EVIDENCE.md`, added a matching capability snapshot, updated queue state, and closed `GAP-017` while leaving real-compute validation in `GAP-018`.
- Boundary: no selector was executed as new scientific evidence, no fixture/local evidence was promoted, no real compute or remote action ran, no persistent store was written, no report was published, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the acceptance matrix, fixture index, selector tool, and completed fixture library as policy inputs. No external test-management, evidence-management, policy engine, or legacy code was adopted.
- Validation: text checks for `TEST_EVIDENCE.md` and `CAPABILITY_REGISTRY.md` passed, and closeout checks passed for queue structure, repository contracts, and diff check.
- Queue outcome: `SYS-T0077` and `SYS-P018` are completed in `INIT-0276`; `SYS-T0078` and `SYS-P019` are released as available with `real_compute_or_remote_mutation` gate.
- Process delta: slow point: evidence terminology was scattered across task rows and ledgers; repeated work: real-compute tasks must state evidence class before claiming readiness; reusable automation: no script change needed because the policy table is compact and durable; proposed rule/script change: no; apply now: no.

## SYS-T0078 real-compute authorization packets

- Status: completed as a real-compute authorization `L3_real_compute_or_infra` planning slice. Four authorization packets now cover the upcoming VASP, Gaussian, MD, and ML validation tasks in `SYS-P019`.
- Implementation: added separate authorization YAML records with purpose, operator, baseline code version, runner profile, allowed task families, allowed roots, idle-resource policy, storage limits, allowed commands, expected artifacts, stop conditions, expiration, and audit destinations; added planned authorization-only rows to `COMPUTE_RUN_REGISTRY.md`.
- Boundary: this task prepared authorization only. No SSH command, SLURM command, model download, training command, engine run, remote mutation, artifact transfer, parser/qualification run, claim release, accepted scientific result, or capability promotion occurred.
- Reuse decision: reused the existing Chem Compute authorization record shape, compute-run registry, prior real-smoke authorization examples, and the design end-to-end sample anchors. No external dependency, policy engine, workflow engine, scheduler framework, or legacy code was adopted.
- Validation: structured checks passed for the queue JSON and four YAML authorization files; text checks passed for compute-run registry, queue Markdown, and closeout ledgers; repository contracts and diff check passed.
- Queue outcome: `SYS-T0078` is completed in `INIT-0277`; `SYS-T0079` is released as available for authorized VASP validation while later Gaussian, MD, ML, and promotion tasks remain blocked by their dependencies.
- Process delta: slow point: cross-engine authorization rows are verbose but necessary before real side effects; repeated work: the same planned-row pattern will be used by `SYS-T0079` to `SYS-T0082` before execution records are appended; reusable automation: no new script yet because one batch of four packets is still manageable; proposed rule/script change: no; apply now: no.

## SYS-T0079 authorized VASP validation

- Status: completed as an authorized real-compute `L3_real_compute_or_infra` smoke. Current-source Chem Compute MCP code staged a minimal Si VASP relax bundle, submitted Slurm job `41299`, monitored scheduler plus VASP output progress, collected artifacts, parsed outputs, and recorded execution evidence.
- Implementation: updated the VASP authorization packet with current code/version and machine-checkable monitor/artifact scopes; used the scoped roots `/home/gengzi/yzw/vasp/projects/chem_compute_sys_p019/vasp/sys_t0079_si_relax_smoke` and `B:\Chem_Compute\work\SYS-P019\vasp\sys_t0079_si_relax_smoke`; recorded two execution JSONL rows, including the first no-job submit failure caused by stale partition `52cores` and the successful retry on `cn7/52cores2`.
- Outcome: job `41299` completed with `ExitCode=0:0`, `RunTime=00:00:09`, 1 node, 52 tasks, and 52 CPUs. OUTCAR, OSZICAR, CONTCAR, vasprun.xml, Slurm output, submit script, provenance, and stage manifest were collected with hashes. `vasp_acceptance_check` returned `accepted`; `vasp_acceptance_by_family` stayed `rejected` because product-level convergence/reference/evidence refs are intentionally absent.
- Boundary: this is operator smoke evidence only. It does not expose POTCAR content, approve final scientific inputs, compute adsorption/reference-state evidence, promote artifacts, release claims, publish a result, or promote capability maturity.
- Reuse decision: reused existing Chem Compute MCP staging, safe-submit, remote cluster, collection, parser, acceptance, authorization, and registry code plus the prior Si relax smoke shape as an internal behavior reference. No installed MCP runtime, external dependency, new scheduler framework, or legacy package was used.
- Validation: real remote lifecycle evidence is recorded in `examples/compute_authorizations/auth.sys-t0078-vasp-validation-20260712.execution.jsonl` and `COMPUTE_RUN_REGISTRY.md`; closeout checks are recorded in `TEST-0681`.
- Queue outcome: `SYS-T0079` is completed in `INIT-0278`; `SYS-T0080` is released as available for authorized Gaussian validation.
- Process delta: slow point: cluster partition metadata drift caused a first no-job submit failure; repeated work: real validation tasks need current partition topology before rendering submit scripts; reusable automation: prefer deriving partition from `remote_node_status.eligible_partitions` rather than CPU-count naming; proposed rule/script change: update submit helper in a later code task to prefer scheduler-reported partitions; apply now: no, because this task is a scoped VASP validation closeout and the metadata correction is recorded.

## SYS-T0080 authorized Gaussian validation

- Status: completed as an authorized real-compute `L3_real_compute_or_infra` smoke. Current-source Chem Compute MCP code staged a minimal H2 Gaussian single-point bundle, submitted Slurm job `41300`, monitored scheduler plus Gaussian log progress, collected artifacts, parsed the log, ran the single-point gate and checkpoint check, and recorded execution evidence.
- Implementation: updated the Gaussian authorization packet with current target/resource/command metadata required by the semantic authorization checks; used the scoped roots `/home/gengzi/yzw/gaussian/projects/SYS-P019/gaussian/sys_t0080_h2_sp_smoke/h2_sp` and `B:\Chem_Compute\work\SYS-P019\gaussian\sys_t0080_h2_sp_smoke`; recorded the first pre-submit naming-contract block and the successful retry with logical task `h2_sp`.
- Outcome: job `41300` completed with `ExitCode=0:0`, `RunTime=00:00:06`, 1 node, 1 task, and 52 CPUs on `cn7/52cores2`. The full collection manifest contains `h2_sp.gjf`, `h2_sp.log`, `h2_sp.chk`, stdout/stderr, submit script, and provenance hashes. `gaussian_parse_log_summary` returned `normal_termination=true`, `failure_class=none`, and `last_scf_energy_hartree=-1.11675930751`; `gaussian_gate_single_point` returned `PASS`; `gaussian_check_chk` returned `ok`.
- Boundary: this is operator smoke evidence only. It does not approve final scientific inputs, promote artifacts, release claims, publish a result, or promote capability maturity. The code graph was fully rebuilt for metadata freshness, but its `git_head_sha` field still lagged HEAD due tool metadata behavior; graph content was refreshed and did not block execution.
- Reuse decision: reused existing Chem Compute MCP staging, canonical Gaussian submit, remote cluster, collection, parser, gate, checkpoint, authorization, and registry code plus the prior H2 smoke shape as an internal behavior reference. No installed MCP runtime, external dependency, new scheduler framework, or legacy package was used.
- Validation: real remote lifecycle evidence is recorded in `examples/compute_authorizations/auth.sys-t0078-gaussian-validation-20260712.execution.jsonl`, `B:\Chem_Compute\work\SYS-P019\gaussian\sys_t0080_h2_sp_smoke\sys_t0080_artifact_manifest.json`, and `COMPUTE_RUN_REGISTRY.md`; closeout checks are recorded in `TEST-0682`.
- Queue outcome: `SYS-T0080` is completed in `INIT-0279`; `SYS-T0081` is released as available for authorized MD validation.
- Process delta: slow point: authorization metadata had to be corrected to satisfy both old Gaussian readiness actions and newer semantic scope checks; repeated work: real validation tasks need machine-readable resource and low-level action aliases in authorization packets; reusable automation: add a later authorization-packet linter that checks `validate_authorization_ticket_scope` against planned resources before execution; proposed rule/script change: no immediate script change in this scoped real-compute closeout; apply now: no.

## SYS-T0081 authorized MD validation

- Status: completed as an authorized real-compute `L3_real_compute_or_infra` smoke. Current-source Chem Compute MCP code materialized a toy GROMACS input bundle, submitted owned Slurm jobs under the MD authorization packet, monitored scheduler/log evidence, collected artifacts, generated a manifest, and recorded execution evidence.
- Implementation: updated the MD authorization packet with current code version, top-level target, machine-checkable resource/path/action metadata, and bounded retry allowance for metadata corrections. Used scoped roots `/home/gengzi/yzw/md/projects/SYS-P019/md/sys_t0081_gromacs_smoke` and `B:\Chem_Compute\work\SYS-P019\md\sys_t0081_gromacs_smoke_job_41305`.
- Outcome: jobs `41301` through `41304` exposed real metadata/script drift before successful closeout: Slurm spool cwd, `SLURM_SUBMIT_DIR` mismatch, missing module-provided `libfftw3f.so.3`, and a post-run artifact-name mismatch. Job `41305` completed on `cn7/52cores2` with `ExitCode=0:0`, `RunTime=00:00:06`, 1 node, 1 task, and 52 CPUs. GROMACS `2022.2` ran a 10-step toy Argon trajectory and collected `ar2.tpr`, `ar2.trr`, `ar2.edr`, `ar2.log`, `ar2out.gro`, version output, scheduler files, and manifest hashes.
- Boundary: this is operator MD backend scheduler smoke evidence only. It does not prove diffusion coefficient quality, sampling adequacy, production MD readiness, artifact promotion, claim release, publication readiness, or capability promotion.
- Reuse decision: reused existing Chem Compute current-source MCP authorization, remote shell, scheduler, transfer, and execution-record functions plus GROMACS installed on `yzw-cluster`. No installed MCP runtime copy, external dependency adoption, new scheduler framework, legacy package, or fake simulator was used.
- Validation: real remote lifecycle evidence is recorded in `examples/compute_authorizations/auth.sys-t0078-md-validation-20260712.execution.jsonl`, `B:\Chem_Compute\work\SYS-P019\md\sys_t0081_gromacs_smoke_job_41305\sys_t0081_artifact_manifest.json`, and `COMPUTE_RUN_REGISTRY.md`; closeout checks are recorded in `TEST-0683`.
- Queue outcome: `SYS-T0081` is completed in `INIT-0280`; `SYS-T0082` is released as available for authorized ML validation.
- Process delta: slow point: GROMACS cluster metadata needed several real scheduler attempts to converge; repeated work: real engine validation needs preflight that checks batch cwd, module initialization, dynamic libraries, and expected artifact names before consuming a full queue attempt; reusable automation: add a later MD backend preflight/linter around module initialization and artifact expectations; proposed rule/script change: no immediate script change in this scoped real-compute closeout; apply now: no.

## SYS-T0082 authorized ML validation

- Status: completed as an authorized local real-training `L3_real_compute_or_infra` smoke, closing `SYS-P019`. A current-source `chem_compute_ml` dataset snapshot/input/training-evidence chain was used with installed scikit-learn `LinearRegression` to train and evaluate a deterministic 12-row CPU smoke under the ML authorization packet.
- Implementation: wrote the run under `B:\Chem_Compute\work\SYS-P019\ml\sys_t0082_sklearn_smoke_20260712` and the model artifact under `B:\Chem_Compute\models\SYS-P019\sys_t0082_sklearn_smoke_20260712`; recorded execution JSONL in `examples/compute_authorizations/auth.sys-t0078-ml-validation-20260712.execution.jsonl`; synchronized stale package metadata so `SYS-P019` is completed and `SYS-P020`/`SYS-T0083` are available.
- Outcome: the run produced a dataset snapshot, input preview, training metric evidence object, analysis gate, model-card candidate, predictions, runtime environment file, trained `joblib` model, and artifact manifest. Validation MAE and test MAE were `2.22e-16`, test R2 was `1.0`, and resource usage was local CPU with 8 visible CPUs, 8 train rows, 2 validation rows, 2 test rows, and about 0.13s wall time.
- Boundary: this is operator local training smoke and model-prediction evidence only. It does not download public weights, write a model registry, request external evaluation, promote artifacts, release claims, prove scientific usefulness, publish a result, or promote capability maturity.
- Reuse decision: reused current Chem Compute ML contracts and the existing B-drive environment's scikit-learn `1.9.0` runtime as an execution dependency only; package metadata records `License-Expression=BSD-3-Clause`. No third-party code was copied, no production dependency was added, no legacy code was imported, and no installed Chem Compute MCP runtime was used.
- Validation: real local training evidence is recorded in the execution JSONL, `B:\Chem_Compute\work\SYS-P019\ml\sys_t0082_sklearn_smoke_20260712\sys_t0082_artifact_manifest.json`, `COMPUTE_RUN_REGISTRY.md`, and `TEST-0684`; required closeout checks passed.
- Queue outcome: `SYS-T0082` and `SYS-P019` are completed in `INIT-0281`; `SYS-T0083` and `SYS-P020` are released as available for promotion-readiness audit.
- Process delta: slow point: the ML smoke script had to correct package license metadata after first reading only the legacy `License` field; repeated work: real validation tasks need execution-environment license/version capture; reusable automation: later add a tiny environment-metadata helper that reads `License-Expression` before `License`; proposed rule/script change: no immediate repo script change in this scoped closeout; apply now: no.

## SYS-T0083 promotion readiness audit

- Status: completed as an audit-only `L2_capability_slice`. The audit compares the accepted selector policy, real-compute authorization records, VASP/Gaussian/MD/ML smoke evidence, capability registry snapshots, and open production gaps before any capability promotion is attempted.
- Implementation: added the `SYS-T0083 promotion readiness audit` table to `TEST_EVIDENCE.md`, added a matching capability-registry snapshot, updated `GAP-019`, synchronized the system-completion queue, and refreshed the plan's next-task metadata.
- Outcome: the audit identifies narrow candidates for the next hard gate: authorization/recording workflow evidence, evidence-ceiling governance, and authorized smoke evidence classifications. It also keeps VASP, Gaussian, MD, ML, storage, queue/replay, CLI/API, report, claim release, and runbook surfaces blocked until their missing production evidence and promotion records exist.
- Boundary: this task does not promote capability maturity, treat smoke runs as scientific success, release claims, publish reports, write production stores, run new compute, mutate remote infrastructure, adopt dependencies, or use the installed Chem Compute MCP runtime.
- Reuse decision: reused current `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `PRODUCTION_GAP_LEDGER.md`, and `SYS-P019` real-validation records. No external evidence-management tool, promotion framework, legacy package, or installed runtime copy was used.
- Validation: closeout checks are recorded in `TEST-0685`.
- Queue outcome: `SYS-T0083` is completed in `INIT-0282`; `SYS-T0084` is released as available and remains a separate `capability_promotion` hard gate.
- Process delta: slow point: stale next-task metadata appeared in both the queue and plan after the prior real-compute closeout; repeated work: each queue task closeout must update machine-readable and human-readable next-task metadata together; reusable automation: existing structured and text checks catch syntax but not stale wording; proposed rule/script change: no immediate script change because this was a small metadata sync; apply now: no.

## SYS-T0084 eligible capability promotion

- Status: completed as a bounded `capability_promotion` hard-gate task. Three narrow internal capabilities are promoted: evidence-ceiling governance, real-compute authorization/execution-record workflow, and authorized smoke evidence classifications.
- Implementation: added `PROM-SYS-T0084-001` through `PROM-SYS-T0084-003` to `CAPABILITY_REGISTRY.md`; added `IF-0140` to `INTERFACE_REGISTRY.md`; added the `Capability promotion evidence gate` component row; updated `TEST_EVIDENCE.md`, `GAP-019`, queue metadata, and plan next-task metadata.
- Outcome: future tasks may cite the promoted capabilities only as internal governance and operator-lifecycle evidence. They may not use them as production scientific validation, artifact promotion, final-input approval, report publication, or claim release evidence.
- Boundary: VASP, Gaussian, MD, ML production chains, production stores, queue/replay, CLI/API workflow, reporting, claim release, and production runbook surfaces remain not promoted. No new real compute, remote mutation, production-store write, dependency adoption, installed MCP runtime use, report publication, claim release, or scientific result upgrade occurred.
- Reuse decision: reused the `SYS-T0083` audit, `SYS-P019` real validation evidence, existing registries, and current evidence-policy records. No external promotion framework, legacy package, runtime dependency, or installed MCP copy was used.
- Validation: closeout checks are recorded in `TEST-0686`.
- Queue outcome: `SYS-T0084` is completed in `INIT-0283`; `SYS-T0085` is released as available for production runbook work.
- Process delta: slow point: promotion records are verbose but needed to keep downstream use narrow; repeated work: future promotions need the same evidence/ref/rollback/downstream-use fields; reusable automation: no script change yet because this is the first promotion-record batch; proposed rule/script change: consider a later promotion-record linter only if another promotion batch repeats the same manual checks; apply now: no.

## SYS-T0085 production runbook

- Status: completed as a runbook/documentation `L2_capability_slice`. `docs/execution/PRODUCTION_RUNBOOK.md` now describes the current operator workflow after the bounded internal promotion gate.
- Implementation: created a runbook covering mission creation, decision review, authorization, submit, monitor, logs, collect, evidence inspection, report projection, recovery and reentry, cancel/shutdown, and closeout.
- Outcome: the runbook gives command shapes, expected evidence, stop conditions, and rollback notes while preserving that real remote execution remains authorization-gated and that scientific production chains remain unpromoted.
- Boundary: no code behavior changed, no real compute ran, no remote infrastructure was touched, no production store was written, no artifact was promoted, no report was published, no claim was released, no dependency was adopted, and no installed MCP runtime copy was used.
- Reuse decision: reused existing CLI command tests and the `SYS-T0084` promotion records to keep commands and evidence ceilings aligned with current implementation. No external runbook framework or legacy workflow package was adopted.
- Validation: closeout checks are recorded in `TEST-0687`.
- Queue outcome: `SYS-T0085` is completed in `INIT-0284`; `SYS-T0086` is released as available for final system-completion plan closeout.
- Process delta: slow point: existing CLI commands are usable but still need explicit boundary language around real remote execution; repeated work: future runbooks should cite command tests before listing CLI syntax; reusable automation: no immediate script change because text and contract checks cover the new runbook; proposed rule/script change: no; apply now: no.

## SYS-T0086 final system-completion closeout

- Status: completed as the final system-completion queue closeout. The detailed queue now has `20/20` packages completed, `86/86` tasks completed, no available tasks, and no blocked tasks.
- Implementation: synchronized `AGENT_SYSTEM_COMPLETION_PLAN.json/.md` from the detailed queue evidence, marked the plan `completed`, set all `SYS-P###` rows to completed with their package-level commit refs, completed `SYS-T0086`, closed `SYS-P020`, closed `GAP-019`, and updated the repository contract verifier so an all-completed system queue is a valid terminal state.
- Outcome: `AGENT_SYSTEM_COMPLETION_QUEUE` is no longer open. The final plan cites `INIT-0205` through `INIT-0285` package evidence and preserves explicit boundaries for non-promoted scientific-production and release surfaces.
- Boundary: this closes the human-curated system-completion queue only. It does not upgrade VASP/Gaussian/MD/ML scientific production chains, production stores, queue/replay, report publication, claim release, or any result beyond the evidence recorded in the registries. No new real compute, remote mutation, production-store write, artifact promotion, report publication, claim release, dependency adoption, or installed MCP runtime use occurred.
- Reuse decision: used the detailed `SYS-T####` queue as the source of truth and synchronized stale plan metadata from already recorded task evidence. No design rediscovery, external tool, legacy package, or installed runtime copy was used.
- Validation: focused repository-verifier tests and closeout checks are recorded in `TEST-0688`.
- Queue outcome: `SYS-T0086`, `SYS-P020`, and the full `AGENT_SYSTEM_COMPLETION_QUEUE` are completed in `INIT-0285`; no next available queue task remains.
- Process delta: slow point: package-level plan metadata lagged behind the detailed queue; repeated work: package closeout should be generated from the detailed queue before final closeout; reusable automation: a future metadata-sync check could compare plan batch status against queue package status; proposed rule/script change: no immediate script change because the queue is closed; apply now: no.
