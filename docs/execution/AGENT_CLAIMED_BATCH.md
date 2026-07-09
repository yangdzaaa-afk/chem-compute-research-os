# Claimed Batch PLAN-B013

- Status: `completed`
- Owner: `chem_compute_core,chem_compute_ops`
- Goal: Add durable storage/event/lifecycle behavior only after local contracts and interfaces are stable.
- Depends on: `PLAN-B005, PLAN-B012`

## Source Anchors

- `01_总系统/02_长期运行后台系统总流程.md` (DESIGN-DOC-0010): 长期运行后台系统总流程
  - line 3: 设计
  - line 5: 1. 系统运行方式
  - line 21: 2. 核心后台进程族
  - line 34: 3. 长期运行特性
  - line 41: 4. 本地与远端的分工
  - line 63: 5. 后台与前台的分离
  - line 81: 6. 持久化原则
  - line 88: 7. 适合查 OSS 的部位
- `03_执行与数据/01_执行层.md` (DESIGN-DOC-0027): 执行层
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 14: 3. 负责什么
  - line 23: 4. 不负责什么
  - line 29: 5. 输入
  - line 36: 6. 输出
  - line 43: 7. 本地/远端分工
- `03_执行与数据/02_结果_证据_历史层.md` (DESIGN-DOC-0028): 结果、证据、历史层
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 14: 3. 负责什么
  - line 23: 4. 不负责什么
  - line 29: 5. 输入
  - line 37: 6. 输出
  - line 48: 7. 正式状态
- `03_执行与数据/10_事件总线_队列主题_重放策略.md` (DESIGN-DOC-0036): 事件总线、队列主题、重放策略
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 14: 3. Stream / Topic 建议
  - line 28: 4. Consumer 建议
  - line 41: 5. 重放策略
  - line 47: 6. 禁止项
  - line 52: 7. Owner 映射
- `03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md` (DESIGN-DOC-0037): 对象存储、元数据库、向量索引落点规则
  - line 3: 设计
  - line 5: 1. PostgreSQL 必须存什么
  - line 14: 2. MinIO/S3 必须存什么
  - line 25: 3. Qdrant 必须存什么
  - line 31: 4. 明确不该放错层的内容
  - line 37: 5. 回建原则
  - line 43: 补充：是什么
  - line 47: 补充：为什么存在
- `03_执行与数据/15_端到端对象生命周期总表.md` (DESIGN-DOC-0041): 端到端对象生命周期总表
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 生命周期总表
  - line 21: 3. 负责什么
  - line 25: 4. 不负责什么
  - line 29: 5. 输入
  - line 33: 6. 输出
  - line 37: 7. authoritative state / refs
- `07_附录/18_典型端到端场景详链.md` (DESIGN-DOC-0160): 典型端到端场景详链
  - line 3: 设计
  - line 5: 1. VASP 吸附能场景
  - line 21: 2. Gaussian 机理场景
  - line 37: 3. MD 扩散系数场景
  - line 51: 4. ML 高通量筛选场景
  - line 64: 补充：是什么
  - line 68: 补充：为什么存在
  - line 72: 补充：负责什么

## Validation

- `python tools/agent_task_queue.py build --write`
- `python tools/verify_repo_contracts.py`
