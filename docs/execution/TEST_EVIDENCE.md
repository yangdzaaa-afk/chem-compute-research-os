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
