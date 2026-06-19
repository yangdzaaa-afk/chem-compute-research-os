# Test Evidence

| Evidence ID | Task ID | Command | Environment | Result | Failures | Notes |
|---|---|---|---|---|---|---|
| TEST-0000 | TASK-0000 | `python tools/verify_repo_contracts.py` | generated workspace | pass | none | Contract file presence and schema parsing. |
| TEST-0001 | TASK-0000 | `python -m compileall packages tools conftest.py` | generated workspace | pass | none | Syntax check for scaffold. |
| TEST-0002 | TASK-0000 | `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q` | generated workspace with ambient Python packages | pass | none | 12 tests passed. |
| TEST-0003 | TASK-0000 | `uv sync --all-packages --all-extras --dev` | sandbox without external network | not run to completion | DNS/network failure while uv attempted to download Python | Expected limitation of sandbox, not project validation failure. |
| TEST-0004 | TASK-0000 | `python -m ruff check .` | sandbox without ruff installed outside uv env | not run | `No module named ruff` | Expected until `uv sync` can install dev dependencies. |
| TEST-0005 | TASK-0002 | `python tools/verify_repo_contracts.py` | generated workspace v3 | pass | none | Added OSS reuse policy and ledger to required contract files. |
| TEST-0006 | TASK-0002 | `python -m compileall packages tools conftest.py` | generated workspace v3 | pass | none | Syntax check after documentation and verifier updates. |
| TEST-0007 | TASK-0002 | `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q` | generated workspace v3 | pass | none | 12 tests passed. |
| TEST-0008 | TASK-0003 | `uv lock` | local Windows workspace | pass | none | Generated `uv.lock`; dependency metadata emitted non-blocking version-specifier warnings before adding pre-commit, then resolved cleanly after update. |
| TEST-0009 | TASK-0003 | `uv sync --locked --all-packages --all-extras --dev` | local Windows workspace | pass | none | Created `.venv` and installed workspace packages plus dev tooling. uv fell back from hardlink to copy mode because cache and target are on different filesystems. |
| TEST-0010 | TASK-0003 | `code-review-graph build_or_update_graph_tool full_rebuild minimal` | local Codex MCP | pass | none | Parsed 34 files, created 135 nodes and 317 edges. |
| TEST-0011 | TASK-0003 | `uv lock --check` | local Windows workspace | pass | none | Confirmed lockfile is current. |
| TEST-0012 | TASK-0003 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Local hooks passed after replacing remote hook repos with local hooks and removing template trailing whitespace. |
| TEST-0013 | TASK-0003 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified. |
| TEST-0014 | TASK-0003 | `uv run pytest` | local Windows workspace | pass | none | 12 tests passed. |
| TEST-0015 | TASK-0003 | `uv run ruff check .` | local Windows workspace | pass | none | Ruff checks passed after adopting `StrEnum` and sorting imports. |
| TEST-0016 | TASK-0003 | `uv run mypy` | local Windows workspace | pass | none | Type checking passed after adding `py.typed` markers and using configured package checking. |
| TEST-0017 | TASK-0003 | `docker compose config --quiet` | local Windows workspace | pass | none | Compose configuration parsed successfully. |
| TEST-0018 | TASK-0003 | `uv run python -m compileall packages tools conftest.py` | local Windows workspace | pass | none | Syntax check passed after tooling script additions and Ruff formatting. |
| TEST-0019 | TASK-0003 | `uv run python tools/check_structured_files.py ...` | local Windows workspace | pass | none | GitHub workflow, Dependabot, and dependency-review YAML parsed successfully. |
| TEST-0020 | TASK-0003 | GitHub Actions `ci` on `main` | GitHub Actions | pass | none | Run `27838788635` succeeded for commit `d7bd15d`. |
| TEST-0021 | TASK-0003 | GitHub Actions `dependency-review` on Dependabot PR | GitHub Actions private repository | not run by default | Dependency review is not supported until Dependency graph / GitHub Advanced Security is enabled for this private repository. | Converted dependency-review workflow to manual `workflow_dispatch` while preserving config for future enablement. |
| TEST-0022 | TASK-0003 | GitHub Actions `codeql` on `main` | GitHub Actions private repository | not run by default | CodeQL extraction completed, but SARIF upload failed because code scanning is not enabled for this private repository. | Converted CodeQL workflow to manual `workflow_dispatch` while preserving config for future enablement. |
| TEST-0023 | TASK-0004 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after registering local legacy source. |
| TEST-0024 | TASK-0004 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Document hygiene and repository contract hooks passed after registering local legacy source. |
| TEST-0025 | TASK-0005 | `uv run pytest packages/chem_compute_core/tests/test_foundation_models.py -q` | local Windows workspace | pass | none | 6 foundation contract tests passed. |
| TEST-0026 | TASK-0005 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after adding foundation contracts. |
| TEST-0027 | TASK-0005 | `uv run pytest packages/chem_compute_core -q` | local Windows workspace | pass | none | 9 core tests passed before adding repository verifier tests. |
| TEST-0028 | TASK-0005 | `uv run ruff check .` | local Windows workspace | fail then fixed | UP037 quoted annotations and I001 import sorting | Fixed with `uv run ruff check . --fix`; no behavior change. |
| TEST-0029 | TASK-0005 | `uv run mypy` | local Windows workspace | pass | none | Type checking passed after foundation contracts. |
| TEST-0030 | TASK-0005 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q` | local Windows workspace | fail then fixed | Test loader did not set `__file__` when loading `tools/verify_repo_contracts.py` | Fixed the test loader; production verifier had already passed. |
| TEST-0031 | TASK-0005 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q` | local Windows workspace | pass | none | 4 verifier guardrail tests passed. |
| TEST-0032 | TASK-0005 | `uv run pytest packages/chem_compute_core -q` | local Windows workspace | pass | none | 13 core tests passed after verifier tests. |
| TEST-0033 | TASK-0005 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified with import/dependency/CLI guardrails enabled. |
| TEST-0034 | TASK-0005 | `uv run ruff check .` | local Windows workspace | pass | none | Lint passed after verifier and tests. |
| TEST-0035 | TASK-0005 | `uv run mypy` | local Windows workspace | pass | none | Type checking passed after verifier and tests. |
| TEST-0036 | TASK-0005 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 22 tests. |
| TEST-0037 | TASK-0005 | `uv lock --check` | local Windows workspace | pass | none | Lockfile remained current; no dependency changes. |
| TEST-0038 | TASK-0005 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0039 | TASK-0005 | `uv run python -m compileall packages tools conftest.py` | local Windows workspace | pass | none | Syntax compilation passed for packages and tooling. |
| TEST-0040 | TASK-0006 | `uv run pytest packages/chem_compute_core/tests/test_scientific_governance_models.py -q` | local Windows workspace | fail then fixed | Missing governance contract classes during RED phase | Added core evidence, claim release, rule kernel, reference state, and repair governance contracts; then 5 tests passed. |
| TEST-0041 | TASK-0006 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py::test_governance_contract_registration_is_verified -q` | local Windows workspace | fail then fixed | Verifier function missing, then registry entries missing | Added governance contract registration checks and registered required contracts. |
| TEST-0042 | TASK-0006 | `uv run pytest packages/chem_compute_core/tests/test_scientific_governance_models.py -q` | local Windows workspace | pass | none | 5 governance model tests passed. |
| TEST-0043 | TASK-0006 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q` | local Windows workspace | pass | none | 5 repository verifier tests passed. |
| TEST-0044 | TASK-0006 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified with governance registration checks. |
| TEST-0045 | TASK-0006 | `uv run mypy` | local Windows workspace | pass | none | Type checking passed for new governance models. |
| TEST-0046 | TASK-0006 | `uv run python tools/check_structured_files.py schemas/evidence_ledger.schema.json schemas/claim_release_policy.schema.json schemas/claim_release_decision.schema.json schemas/scientific_rule_kernel.schema.json schemas/reference_state.schema.json schemas/repair_attempt.schema.json` | local Windows workspace | pass | none | New governance schemas parsed successfully. |
| TEST-0047 | TASK-0006 | `uv run ruff check .` | local Windows workspace | fail then fixed | SIM102 nested if and import sorting | Fixed claim validator branch and sorted imports. |
| TEST-0048 | TASK-0006 | `uv run ruff check .` | local Windows workspace | pass | none | Lint passed after fixes. |
| TEST-0049 | TASK-0006 | `uv run pytest packages/chem_compute_core -q` | local Windows workspace | pass | none | 19 core tests passed after governance contract additions. |
| TEST-0050 | TASK-0006 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 28 tests. |
| TEST-0051 | TASK-0006 | `uv lock --check` | local Windows workspace | pass | none | Lockfile remained current; no dependency changes. |
| TEST-0052 | TASK-0006 | `uv run python -m compileall packages tools conftest.py` | local Windows workspace | pass | none | Syntax compilation passed for packages and tooling. |
| TEST-0053 | TASK-0006 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff format hook reformatted Python files | Re-ran after formatting; hooks passed. |
| TEST-0054 | TASK-0006 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0055 | TASK-0006 | `uv run pytest packages/chem_compute_core -q`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy` | local Windows workspace | pass | none | Final post-format verification passed. |
| TEST-0056 | TASK-0007 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after policy-only reuse governance update. |
| TEST-0057 | TASK-0007 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff format hook reformatted one Python test file | Re-ran after formatting; hooks passed. |
| TEST-0058 | TASK-0007 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed after formatting. |
| TEST-0059 | TASK-0008 | `uv run pytest packages/chem_compute_core/tests/test_provider_registry_models.py -q` | local Windows workspace | fail then fixed | Missing `AuthScheme` and provider registry contract classes during RED phase | Added core provider/secret/source registry contracts; then 4 tests passed. |
| TEST-0060 | TASK-0008 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py::test_provider_contract_registration_is_verified -q` | local Windows workspace | fail then fixed | Verifier function missing during RED phase | Added provider contract registration checks; then target verifier test passed. |
| TEST-0061 | TASK-0008 | `uv run pytest packages/chem_compute_core/tests/test_provider_registry_models.py -q` | local Windows workspace | pass | none | 4 provider registry model tests passed. |
| TEST-0062 | TASK-0008 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py::test_provider_contract_registration_is_verified -q` | local Windows workspace | pass | none | Provider registry registration verifier test passed. |
| TEST-0063 | TASK-0008 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified with source registry and provider contract checks. |
| TEST-0064 | TASK-0008 | `uv run pytest packages/chem_compute_core -q` | local Windows workspace | pass | none | 24 core tests passed after provider registry foundation. |
| TEST-0065 | TASK-0008 | `uv run ruff check .` | local Windows workspace | fail then fixed | Import sorting in provider registry model tests | Fixed with `uv run ruff check packages/chem_compute_core/tests/test_provider_registry_models.py --fix`. |
| TEST-0066 | TASK-0008 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 33 tests. |
| TEST-0067 | TASK-0008 | `uv run ruff check .` | local Windows workspace | pass | none | Lint passed after import sorting fix. |
| TEST-0068 | TASK-0008 | `uv run mypy` | local Windows workspace | pass | none | Type checking passed after provider registry contracts. |
| TEST-0069 | TASK-0008 | `uv lock --check` | local Windows workspace | pass | none | Lockfile remained current; no dependency changes. |
| TEST-0070 | TASK-0008 | `uv run python -m compileall packages tools conftest.py` | local Windows workspace | pass | none | Syntax compilation passed for packages and tooling. |
| TEST-0071 | TASK-0008 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0072 | TASK-0009 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified with execution routing checks. |
| TEST-0073 | TASK-0009 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q` | local Windows workspace | pass | none | 7 repository verifier tests passed, including execution routing contract verification. |
| TEST-0074 | TASK-0009 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff format hook reformatted `tools/verify_repo_contracts.py` | Re-ran after formatting; hooks passed. |
| TEST-0075 | TASK-0009 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed after formatting. |
| TEST-0076 | TASK-0010 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after redacted source/legacy/OSS registry updates and OpenAlex SecretRef rename. |
| TEST-0077 | TASK-0010 | `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q` | local Windows workspace | pass | none | 7 repository verifier tests passed after updating required OpenAlex provider env var. |
| TEST-0078 | TASK-0010 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0079 | TASK-0011 | `uv run pytest packages/chem_compute_lit -q` | local Windows workspace | fail then fixed | Missing `CrossrefDryRunAdapter` during RED phase | Added dry-run adapter and exports; package tests then passed. |
| TEST-0080 | TASK-0011 | `uv run pytest packages/chem_compute_lit -q` | local Windows workspace | pass | none | 3 chem_compute_lit tests passed after ledger updates. |
| TEST-0081 | TASK-0011 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 36 tests. |
| TEST-0082 | TASK-0011 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after interface/source registry updates. |
| TEST-0083 | TASK-0011 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0084 | TASK-0011 | `uv run mypy packages` | local Windows workspace | fail, not introduced | Duplicate bare `test_import` modules across package test directories prevented checking | Existing repo-wide invocation shape issue; configured `uv run mypy` checks package sources instead. |
| TEST-0085 | TASK-0011 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 19 source files. |
| TEST-0086 | TASK-0012 | `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_dry_run.py -q` | local Windows workspace | fail then fixed | Missing `chem_compute_core.artifact_provenance` during RED phase | Added pure dry-run artifact/provenance packet module. |
| TEST-0087 | TASK-0012 | `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_dry_run.py::test_dry_run_evidence_packet_rejects_unlinked_artifacts -q` | local Windows workspace | fail then fixed | Test intentionally failed when provenance completeness guard was temporarily absent | Reintroduced guard requiring provenance events to reference every artifact receipt. |
| TEST-0088 | TASK-0012 | `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_dry_run.py -q` | local Windows workspace | pass | none | 2 dry-run artifact/provenance packet tests passed. |
| TEST-0089 | TASK-0012 | `uv run pytest packages/chem_compute_core -q` | local Windows workspace | pass | none | 27 core tests passed. |
| TEST-0090 | TASK-0012 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after component/interface/OSS/task registry updates. |
| TEST-0091 | TASK-0012 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 38 tests. |
| TEST-0092 | TASK-0012 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 20 source files. |
| TEST-0093 | TASK-0012 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff hooks reformatted/fixed Python files, including prior Crossref files not behaviorally changed by TASK-0012 | Re-ran hooks after formatting. |
| TEST-0094 | TASK-0012 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0095 | TASK-0013 | `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q` | local Windows workspace | fail then fixed | Missing `chem_compute_vasp.fixture_replay` during RED phase | Added fixture-only VASP OSZICAR replay parser module. |
| TEST-0096 | TASK-0013 | `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q` | local Windows workspace | pass | none | 1 parser replay test passed. |
| TEST-0097 | TASK-0013 | `uv run ruff check packages/chem_compute_vasp/src/chem_compute_vasp/fixture_replay.py packages/chem_compute_vasp/tests/test_fixture_replay.py` | local Windows workspace | fail then fixed | Import sorting in new parser replay module | Fixed imports with Ruff. |
| TEST-0098 | TASK-0013 | `uv run ruff check packages/chem_compute_vasp/src/chem_compute_vasp/fixture_replay.py packages/chem_compute_vasp/tests/test_fixture_replay.py` | local Windows workspace | pass | none | Ruff passed on touched VASP files. |
| TEST-0099 | TASK-0013 | `uv run pytest packages/chem_compute_vasp -q` | local Windows workspace | pass | none | 2 VASP package tests passed. |
| TEST-0100 | TASK-0013 | `uv run python tools/verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after parser replay registry and ledger updates. |
| TEST-0101 | TASK-0013 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 39 tests. |
| TEST-0102 | TASK-0013 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 21 source files. |
| TEST-0103 | TASK-0013 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff format hook reformatted one Python file | Re-ran hooks after formatting. |
| TEST-0104 | TASK-0013 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed. |
| TEST-0105 | TASK-0014 | `uv run pytest packages\chem_compute_vasp\tests\test_plugin_skeleton.py -q` | local Windows workspace | fail then fixed | Missing `VASP_DRY_RUN_METHOD_PROFILE`, `VaspEngine`, and `create_vasp_engine` exports during RED phase | Added VASP no-real-compute plugin skeleton and package exports. |
| TEST-0106 | TASK-0014 | `uv run pytest packages\chem_compute_vasp\tests\test_plugin_skeleton.py -q` | local Windows workspace | pass | none | 3 plugin skeleton tests passed after implementation. |
| TEST-0107 | TASK-0014 | `uv run pytest packages\chem_compute_vasp -q` | local Windows workspace | pass | none | 5 VASP package tests passed, including parser replay and plugin skeleton tests. |
| TEST-0108 | TASK-0014 | `uv run python tools\verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after plugin skeleton implementation. |
| TEST-0109 | TASK-0014 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 42 tests. |
| TEST-0110 | TASK-0014 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 21 source files. |
| TEST-0111 | TASK-0014 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff format hook reformatted one Python file | Re-ran VASP package tests after formatting; final pre-commit rerun pending. |
| TEST-0112 | TASK-0014 | `uv run pytest packages\chem_compute_vasp -q` | local Windows workspace | pass | none | 5 VASP package tests passed after Ruff formatting. |
| TEST-0113 | TASK-0014 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed after formatting. |
| TEST-0114 | TASK-0015 | `uv run pytest packages\chem_compute_core\tests\test_noop_runner.py -q` | local Windows workspace | fail then fixed | Missing `chem_compute_core.noop_runner` during RED phase | Added core no-op runner flow and runtime authorization resource fields. |
| TEST-0115 | TASK-0015 | `uv run pytest packages\chem_compute_core\tests\test_noop_runner.py -q` | local Windows workspace | pass | none | 2 no-op runner tests passed after implementation. |
| TEST-0116 | TASK-0015 | `uv run pytest packages\chem_compute_core -q` | local Windows workspace | pass | none | 29 core tests passed after no-op runner implementation. |
| TEST-0117 | TASK-0015 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 22 source files. |
| TEST-0118 | TASK-0015 | `uv run python tools\verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after no-op runner, authorization example, compute registry, and ledger updates. |
| TEST-0119 | TASK-0015 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 44 tests. |
| TEST-0120 | TASK-0015 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff check hook inserted a missing import-group blank line in an existing VASP plugin skeleton test | Re-ran affected tests and pre-commit after Ruff fix. |
| TEST-0121 | TASK-0015 | `uv run pytest packages\chem_compute_core -q` | local Windows workspace | pass | none | 29 core tests passed after Ruff fix. |
| TEST-0122 | TASK-0015 | `uv run pytest packages\chem_compute_vasp\tests\test_plugin_skeleton.py -q` | local Windows workspace | pass | none | 3 VASP plugin skeleton tests passed after Ruff fix to that file. |
| TEST-0123 | TASK-0015 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed after Ruff fix. |
| TEST-0124 | TASK-0015 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed after final task completion ledger updates. |
| TEST-0125 | TASK-0016 | `uv run pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q` | local Windows workspace | fail then fixed | Missing `CampaignDryRunSpec` and `orchestrate_campaign_dry_run` exports during RED phase | Added campaign dry-run orchestration module and package exports. |
| TEST-0126 | TASK-0016 | `uv run pytest packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q` | local Windows workspace | pass | none | 1 campaign dry-run orchestration test passed after implementation. |
| TEST-0127 | TASK-0016 | `uv run pytest packages\chem_compute_campaign -q` | local Windows workspace | pass | none | 2 campaign package tests passed after implementation. |
| TEST-0128 | TASK-0016 | `uv run ruff check packages\chem_compute_campaign` | local Windows workspace | fail then fixed | Import sorting in the new campaign dry-run module and test | Fixed with `uv run ruff check packages\chem_compute_campaign --fix`. |
| TEST-0129 | TASK-0016 | `uv run mypy` | local Windows workspace | fail then fixed | `ArtifactReceipt.role` can be `str`, while `EvidenceRecord.artifact_roles` expects `ArtifactRole` | Normalized receipt roles through `ArtifactRole(...)` when building evidence records. |
| TEST-0130 | TASK-0016 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 23 source files after campaign dry-run implementation. |
| TEST-0131 | TASK-0016 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff check and Ruff format hooks modified Python formatting/imports, including hook-driven formatting in existing no-op runner files | Kept hook-only formatting and reran affected tests plus final pre-commit. |
| TEST-0132 | TASK-0016 | `uv run pytest packages\chem_compute_campaign packages\chem_compute_core\tests\test_noop_runner.py -q`; `uv run mypy` | local Windows workspace | pass | none | 4 affected tests passed and configured mypy passed for 23 source files after pre-commit formatting. |
| TEST-0133 | TASK-0016 | `uv run python tools\verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after code, registry, and ledger updates. |
| TEST-0134 | TASK-0016 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 45 tests. |
| TEST-0135 | TASK-0016 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed after final ledger updates. |
| TEST-0136 | TASK-0017 | `uv run pytest packages\chem_compute_knowledge\tests\test_claim_evidence_projection.py -q` | local Windows workspace | fail then fixed | Missing `build_dry_run_claim_evidence_projection` export during RED phase | Added knowledge dry-run claim evidence projection module and package exports. |
| TEST-0137 | TASK-0017 | `uv run pytest packages\chem_compute_knowledge\tests\test_claim_evidence_projection.py -q` | local Windows workspace | pass | none | 2 knowledge projection tests passed after implementation. |
| TEST-0138 | TASK-0017 | `uv run pytest packages\chem_compute_knowledge -q` | local Windows workspace | pass | none | 3 chem_compute_knowledge tests passed after implementation. |
| TEST-0139 | TASK-0017 | `uv run ruff check packages\chem_compute_knowledge` | local Windows workspace | fail then fixed | Import sorting in the new knowledge projection module | Fixed with `uv run ruff check packages\chem_compute_knowledge --fix`. |
| TEST-0140 | TASK-0017 | `uv run mypy` | local Windows workspace | pass | none | Configured mypy run passed for 24 source files after knowledge projection implementation. |
| TEST-0141 | TASK-0017 | `uv run pytest packages\chem_compute_knowledge -q`; `uv run mypy` | local Windows workspace | pass | none | 3 knowledge tests and configured mypy passed after Ruff import sorting. |
| TEST-0142 | TASK-0017 | `uv run python tools\verify_repo_contracts.py` | local Windows workspace | pass | none | Repository contracts verified after code, registry, and ledger updates. |
| TEST-0143 | TASK-0017 | `uv run pytest` | local Windows workspace | pass | none | Full package suite passed with 47 tests before final pre-commit formatting. |
| TEST-0144 | TASK-0017 | `uv run pre-commit run --all-files` | local Windows workspace | fail then fixed | Ruff format hook reformatted Python files, including hook-driven line wrapping in prior campaign dry-run files | Kept hook-only formatting and reran affected tests plus final full validation. |
| TEST-0145 | TASK-0017 | `uv run pytest packages\chem_compute_knowledge packages\chem_compute_campaign\tests\test_dry_run_orchestration.py -q`; `uv run mypy` | local Windows workspace | pass | none | 4 affected tests and configured mypy passed after pre-commit formatting. |
| TEST-0146 | TASK-0017 | `uv run python tools\verify_repo_contracts.py`; `uv run pytest` | local Windows workspace | pass | none | Repository contracts verified and full package suite passed with 47 tests after formatting. |
| TEST-0147 | TASK-0017 | `uv run pre-commit run --all-files` | local Windows workspace | pass | none | Structured files, text hygiene, ruff, ruff format, and repository contract hooks passed on final files. |
