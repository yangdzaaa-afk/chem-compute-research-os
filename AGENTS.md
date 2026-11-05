# AGENTS.md

本仓库是给 Codex 调用的计算化学工具（VASP / Gaussian / MD / ML）。目标只有一个：让用户日常能用它准备、检查、提交、查看、回收和解释计算。

## 当前优先级（2026-11 起）

1. 功能冻结：不新增能力、不新增治理层（授权链、签名、凭证、撤销、PostgreSQL、对象存储、campaign、知识库、ML 训练暂停扩展）。
2. 只修用户实际使用中卡住的问题，以真实计算为验收：装得上、Codex 能调用、结果正确。
3. 新工作必须对应一个用户能感知的日常操作；"拒绝更多边界情况"类加固只在出现真实故障时做。

## 架构规则

- `chem_compute_core` 持有共享运行时、领域模型、远端执行端口和插件注册；引擎包只写本引擎的输入生成、输出解析、恢复和科学检查。
- 引擎包之间不互相导入；生产包不导入 `scripts`、`tools`、tests、examples。
- 公开命令行只有 `chem-compute`。
- 不硬编码密钥、主机、项目名、集群账号。
- 优先复用成熟开源库（pymatgen、ASE、cclib、custodian 等），不手写已有的通用功能。
- 科学默认值必须显式、带版本，不得悄悄修改。

这些边界由 `tools/verify_repo_contracts.py` 检查。

## 计算与记录

- 日常 `assist` / `reproducible` 模式不要求科研决策包或审批流程；远端写入复用项目授权范围，不重复索要授权。
- 真实执行必须设置 `CHEM_COMPUTE_EVIDENCE_ROOT`，所有执行记录、日志和回收产物写在仓库外，不提交到仓库。
- 开发验证可直接使用用户自己的本机与集群资源，限于最小资源、隔离目录，不碰他人作业和共享数据。

## 开发流程

- 默认走最短路径：复现问题 → 最小修改 → 一个聚焦测试 → 改动文件的 ruff 检查 → 提交。
- 不更新 `docs/execution/` 下的任务登记、日志、台账、能力登记、证据表；这些已归档为历史记录。提交说明和最终汇报就是记录。
- 不默认运行全量 pytest、全仓库 pre-commit、设计索引重建。
- Chem MCP 行为以当前源码测试为准；已安装副本需要重新安装后才能作为证据。

## 本机环境（macOS）

- Python 环境用 `~/Python/environments/main-py312`，不新建重复环境；`compat-py312`、`mace-py312` 用于依赖冲突的场景。
- 源码在 exFAT 外置盘：`uv` 需加 `--link-mode=copy`；pypi.org 不通时用 `--index-url https://pypi.tuna.tsinghua.edu.cn/simple`。
- 测试：`CHEM_COMPUTE_TEST_PYTHON=~/Python/environments/main-py312/bin/python python tools/run_focused_tests.py <测试>`。
- 安装与注册 Codex 见 README 的 macOS 一节。

## 汇报语言

- 面向用户的进度和总结用中文，代码、命令、路径、标识符保留英文原样。
- 先说做成了什么、有什么用、还有什么限制、验证了什么、是否提交；内部名称只在定位时放在括号里。

## 工作区卫生

- 任务结束删除临时脚本、测试输出和计算产物；`git status` 只应显示有意的改动。
