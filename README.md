# chem-compute Research OS Codex Workspace

这是一个给 Codex 使用的新仓库工作目录骨架。它不是旧项目的拷贝，而是为完全重构准备的 **架构真相源 + 执行规范 + 最小可运行契约代码 + 登记账本**。

## 目标形态

本仓库被定义为一个 greenfield monorepo：

- 不保留旧 import 路径。
- 不保留旧 CLI。
- 统一使用 `chem-compute` 新 CLI。
- 允许系统性重新设计科学工作流。
- 允许触发真实计算，但所有真实计算必须通过 Run Authorization、Compute Budget Gate 和 Execution Ledger 记录。
- 每个 Codex PR 必须更新执行登记。

## 技术基线

- Python: `>=3.11,<3.13`，本机推荐 3.12。
- Package manager: `uv` workspace。
- CLI: Typer。
- Schema/model: Pydantic v2。
- Source of truth: PostgreSQL。
- Artifact lake: S3-compatible MinIO/AIStor deployment profile。
- Vector retrieval: Qdrant。
- Durable event/message stream: NATS JetStream。
- Runtime cache/leases/rate limits: Redis。

## Codex 启动方式

1. 解压本 zip。
2. 在 Codex 中打开该目录作为新项目。
3. 第一个提示建议使用：`prompts/CODEX_START_HERE.md`。
4. Codex 每次执行前必须阅读根 `AGENTS.md`，再读相关 package 的 `AGENTS.md`。
5. 所有架构判断以 `docs/01_TARGET_ARCHITECTURE.md`、`docs/02_ARCHITECTURE_INVARIANTS.md` 和 ADR 为准。

## 本地验证

```bash
uv sync --all-packages --all-extras --dev
uv run python tools/verify_repo_contracts.py
uv run pytest
uv run ruff check .
uv run mypy packages
```

如果没有安装 uv，可先使用：

```bash
python -m pip install uv
```

## 文件层级

```text
AGENTS.md                         # Codex 根规则
docs/                             # 架构、契约、执行规范、ADR、登记账本
schemas/                          # JSON Schema 契约
packages/                         # uv workspace packages
tools/                            # 仓库契约校验与登记辅助脚本
prompts/                          # 给 Codex 的稳定提示词
deploy/                           # 真实部署参考配置
examples/                         # 示例 campaign、plugin、授权文件
.github/                          # CI 与 PR 模板
```

## 重要原则

本仓库不是“先分阶段迁移”的计划文档，而是 Codex 后续所有实现任务都必须遵守的 **目标架构与工程宪法**。后续可以增加任务，但不能绕过这些架构边界。
