# 24 Development Bootstrap

## Purpose

This document records the local and agent-facing setup required before substantial development starts.

## Git And GitHub

The workspace is a Git repository on branch `main`.

- Baseline commit: `INIT-0000 baseline workspace skeleton`
- Remote: `origin`
- GitHub repository: `https://github.com/yangdzaaa-afk/chem-compute-research-os`
- Visibility: private
- Tooling bootstrap change: `INIT-0003 bootstrap development operations`

Use small commits with ledger updates. Do not rewrite shared history unless explicitly approved.

## Python Environment

The project uses uv workspaces and a committed `uv.lock`.

```powershell
uv sync --all-packages --dev
uv run python tools/verify_repo_contracts.py
uv run pytest
uv run ruff check .
uv run mypy
```

`chem-compute-vasp` 的 `modeling` 与 `ml-relax` extras 依赖互斥，必须分别放入独立环境；基础开发环境不安装这两组可选依赖。

在 macOS 上建议把环境放在仓库外，并显式指定设计树路径：

```bash
export PATH="$(python3 -m site --user-base)/bin:$PATH"
uv python install 3.12
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/chem-compute/venv"
uv sync --locked --all-packages --dev
uv run python tools/start_task_context.py \
  --design-root /Volumes/SSD/System/Desktop/ChemCompute_终态设计文档树
```

CI must use locked dependency resolution. Update `uv.lock` intentionally with `uv lock` after dependency changes.

## Local Quality Gates

Install pre-commit after syncing:

```powershell
uv run pre-commit install
uv run pre-commit run --all-files
```

The hook set checks basic file hygiene, Ruff lint/format, and repository contract verification.

## GitHub Security Workflows

Dependabot runs for GitHub Actions and Python manifests. Dependency Review and CodeQL workflow files are present, but they are manual by default because this private repository currently does not have Dependency graph, GitHub Advanced Security, and code scanning enabled. After enabling those repository features, change the workflows back to PR/push/scheduled triggers.

## Agent Tools

Recommended MCP/tool surface for this project:

- Serena: semantic code navigation and project memories.
- code-review-graph: repository graph, impact analysis, and code-review context.
- Firecrawl: open-source reuse research and current documentation lookup.
- Playwright or browser tools: UI and documentation surface verification when needed.
- Node REPL: browser automation support and lightweight JavaScript inspection.

Before coding with Serena, activate this project and check onboarding status. Keep durable project context in Serena memories and repository docs, not only in conversation history.

## Real Compute

Do not run VASP, Gaussian, MD, ML training, SSH, SLURM, queue consumers, object-store writes, or database migrations against real infrastructure without a compute authorization record.

## Development Order

For any non-trivial task:

1. Read root and package `AGENTS.md`.
2. Read the relevant architecture docs and ADRs.
3. Search existing interfaces and component registries.
4. Perform open-source reuse review when required.
5. Make the smallest package-boundary-compatible change.
6. Run narrow validation, then broader validation.
7. Update ledgers before the final commit.
