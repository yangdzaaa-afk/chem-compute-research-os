# Common Commands

Setup:
```powershell
uv sync --all-packages --all-extras --dev
uv run pre-commit install
```

Validation:
```powershell
uv run python tools/verify_repo_contracts.py
uv run pytest
uv run ruff check .
uv run mypy packages
```

Full make target:
```powershell
make all
```

Docker config check:
```powershell
docker compose config --quiet
```

The CI uses `uv lock --check` and `uv sync --locked --all-packages --all-extras --dev`; update `uv.lock` intentionally after dependency changes.
