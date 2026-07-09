# Claimed Batch PLAN-B004

- Status: `completed`
- Owner: `chem_compute_campaign`
- Goal: Create the required ResearchDecisionPackage path before domain final input or real execution.
- Depends on: `PLAN-B002, PLAN-B003`

## Source Anchors

- `01_总系统/07_科研决策核心对象字段字典.md` (DESIGN-DOC-0015): 科研决策核心对象字段字典
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 13: 3. 核心对象
  - line 127: 4. 禁止项
  - line 135: 执行清单
  - line 142: 验收记录
- `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md` (DESIGN-DOC-0025): 科研调研 方案生成 方法参数决策层
  - line 3: 设计
  - line 5: 1. 是什么
  - line 15: 2. 为什么存在
  - line 22: 3. 负责什么
  - line 35: 4. 不负责什么
  - line 43: 5. 输入
  - line 55: 6. 输出
  - line 69: 7. 正式状态
- `02_控制与编排/11_候选科研路线生成_评分_选择规则.md` (DESIGN-DOC-0026): 候选科研路线生成 评分 选择规则
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 13: 3. 负责什么
  - line 21: 4. 不负责什么
  - line 27: 5. 输入
  - line 37: 6. 输出
  - line 45: 7. 候选路线类型
- `04_共性子程序/11_任务驱动调研检索完整任务链.md` (DESIGN-DOC-0053): 任务驱动调研检索完整任务链
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 13: 3. 负责什么
  - line 25: 4. 不负责什么
  - line 32: 5. 输入
  - line 41: 6. 输出
  - line 51: 7. 调研链步骤
- `07_附录/04_跨程序组合任务模板.md` (DESIGN-DOC-0116): 跨程序组合任务模板
  - line 3: 设计
  - line 5: 1. VASP + Gaussian
  - line 10: 2. VASP + MD
  - line 15: 3. Gaussian + MD
  - line 20: 4. ML + 任意计算
  - line 25: 补充：是什么
  - line 29: 补充：为什么存在
  - line 33: 补充：负责什么

## Validation

- `uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q`
- `python tools/agent_task_queue.py build --write`
- `python tools/verify_repo_contracts.py`
