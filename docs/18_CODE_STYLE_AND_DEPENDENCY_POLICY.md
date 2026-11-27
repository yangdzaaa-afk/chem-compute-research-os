# 18 Code Style and Dependency Policy

## Python

- Python `>=3.12,<3.14`.
- Prefer Python 3.12 locally.
- Use type hints for public functions.
- Use Pydantic v2 for serialized boundary models.
- Use `Protocol` for plugin and runner interfaces.
- Keep side effects outside pure domain models.

## Package management

Use `uv` workspace. Do not add Poetry, Pipenv, Conda-lock, or ad-hoc requirements files unless an ADR changes this.

## CLI

Use Typer for the public CLI package.

## Formatting and linting

Use Ruff for linting/import sorting. Use mypy for static checks.

## Dependency admission

Before adding a dependency, update `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md` with:

- package
- purpose
- license
- owning package
- runtime vs optional
- why core cannot do without it
- whether it touches real compute, secrets, or storage

## Optional dependencies

Engine-specific heavy dependencies must be optional or package-local. Import them lazily when possible so one engine does not break the whole Research OS.

## Generated code

Generated code must be marked, reproducible, and excluded from manual editing unless documented.
