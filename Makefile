.PHONY: sync verify test lint typecheck all

sync:
	uv sync --all-packages --all-extras --dev

verify:
	uv run python tools/verify_repo_contracts.py

test:
	uv run pytest

lint:
	uv run ruff check .

typecheck:
	uv run mypy packages

all: sync verify test lint typecheck
