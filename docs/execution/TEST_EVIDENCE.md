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
