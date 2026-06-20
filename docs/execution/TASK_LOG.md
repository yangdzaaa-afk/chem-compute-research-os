# Task Log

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
