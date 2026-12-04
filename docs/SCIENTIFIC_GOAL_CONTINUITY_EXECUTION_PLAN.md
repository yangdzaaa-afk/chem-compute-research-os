# Chem Compute 科研目标连续性执行版

本文件是 `docs/SCIENTIFIC_GOAL_CONTINUITY_PLAN.md` 的收敛执行版。原文保留缺陷证据、科研场景和扩展案例；本文件只规定本轮要实现的最小行为、数据归属、调用顺序和验收门槛。新执行会话以本文件为准。

## 1. 目标与边界

要解决的用户问题是：用户已经说明研究目的，完成一个或多个计算、压缩上下文或换会话后，agent 仍能恢复“为什么做、已经回答什么、还缺什么”，不会把总目标误报成某一个局部任务。

本轮只修连续性，不新增 campaign、授权体系、数据库、知识库、常驻调度器或新的计算引擎。科研方法仍由当前 Codex 模型结合实际体系选择；MCP 只保存、投影和校验状态，不替模型作科学结论。

必须保留的事实边界：

1. 原始用户目标是事实来源，派生分类只是路由提示。
2. 单个计算任务的完成、收集、解析和局部科学验收，不等于总目标完成。
3. 用户没有写出“优化、频率、过渡态或动力学”，不代表这些方法被排除；是否需要由 agent 依据问题和证据判断。
4. 缺少结构、底物、电子态或实验条件时，保存目标并标记具体信息缺口，不能凭名称补造体系。
5. 读恢复操作不能提交作业、修改输入或自动重放不确定提交。

## 2. 现状证据

以下缺陷已经在当前源码和聚焦测试中复现：

- `project_task_store.TASK_INTENT_SCHEMA` 和 `_safe_task_intent()` 将单任务 `goal` 限制为 160 字符，见 `packages/chem_compute_ops/src/chem_compute_ops/project_task_store.py`。
- `project_task_actions.compact_context()` 只投影 `task_id`、阶段、下一步、输入身份和作业号，省略已保存的任务意图，见 `packages/chem_compute_ops/src/chem_compute_ops/project_task_actions.py`。
- `project_layout._update_overview_locked()` 只写计算状态表，不写总目标、研究分支或证据缺口。
- ED-Zn-1/自由基例子被确定性分类为 `ambiguous`；七金属例子只被分类为 `surface_adsorption`。当前规划器不会自动保留 Zn/Ni 的“脱卤到偶联”深入分支。
- `.codex/hooks.json` 只配置 `SessionStart` 的 `^compact$` matcher。hook 只能作为同会话压缩恢复入口，不能作为跨会话目标定位的唯一机制。

仓库已经存在 `chem_compute_ops.research_plan_store.ResearchPlanStore` 和 `chem_compute_research_continue`，可按 `project_root + plan_id + resume_token` 跨进程继续研究计划。本轮应扩展这条已有研究计划路径，避免把研究目标复制进 daily task authority。

## 3. 唯一事实源与对象关系

### 3.1 研究目标和计划

扩展现有 `ResearchPlanStore`，在同一存储边界中增加稳定的研究目标记录。不要创建第二套 JSON 台账。

目标记录至少包含：

- `objective_ref`：项目内稳定且不可复用的目标引用，例如 `research-objective.<hash>`。
- `user_goal_text`：完整原始目标。设置显式字节上限；超限返回错误，禁止静默截断。
- `user_goal_summary`：单独生成的短摘要，只用于 hook 和概览，不覆盖原文。
- `goal_revision` 与 `goal_history`：每次用户范围修订的完整文本、来源、时间和摘要；修订必须保留旧版本。
- `scope_manifest`：agent 对目标的结构化解释，标明比较对象、因果关系、研究分支、深度、排除项和待回答问题。它是 agent 解释，不冒充用户原话。
- `active_plan_id` 与 `plan_refs`：当前计划及历史计划的引用。计划重规划沿用 `objective_ref`，通过 `parent_plan_id` 保留 lineage。
- `branch_states`：每个研究分支的 `pending`、`in_progress`、`blocked`、`answered` 或 `deferred` 状态，并带证据引用和剩余缺口。
- `objective_status`：`active`、`blocked`、`completed` 或 `superseded`。

目标记录和计划记录必须使用同一项目根目录校验、同一文件锁和同一原子写入策略。原文、摘要、scope manifest 和计划的大小上限都要显式声明。

### 3.2 单个计算任务

daily task authority 继续只负责执行事实：输入身份、作业身份、调度状态、回收、解析、局部科学验收和 `stop_after`。不要把完整科研目标塞回 `task_intent`。

每个新任务只增加以下引用：

- `objective_ref`
- `research_question_ref`
- `branch_ref`

这些引用属于任务元数据，不改变现有授权字段，也不能改变任务的执行权限。旧任务没有引用时标记为 `legacy_unbound`，继续支持查看、回收、解析和恢复，不伪造历史目标。

### 3.3 项目概览

`00_项目概览.md` 仍是机器投影，不是第二事实源。机器区块从目标记录、计划记录和任务记录重建，至少展示：

- 当前总目标摘要和 `objective_ref`；
- 目标修订号；
- 活跃分支及各自状态；
- 已回答问题、未回答问题和具体阻碍；
- 关联任务的阶段和作业号；
- 总目标下一步和完整详情读取入口。

保留人工正文。用户直接在概览写出的新指令不能被静默覆盖；同步前必须由 agent 读取并形成带来源的用户修订事件。

## 4. 首次捕获与范围解释

服务器无法主动读取未传入的聊天内容。因此必须同时修改日常调用指引和 MCP 持久化能力，调用顺序固定为：

```text
读取项目已有目标
  -> 若无目标，先用用户原话创建 objective
  -> 由当前 agent 生成 scope_manifest 和证据问题
  -> 保存目标、解释和首版计划
  -> 核对已有证据与信息缺口
  -> 再创建/准备/执行局部任务
```

`chem_compute_research_orchestrate` 保留现有 `research_question` 作为原文入口，并增加受限的 `scope_manifest`/`objective_ref` 承接字段。原文必须先持久化，不能等到 `prepare` 或 `submit` 才捕获。

确定性分类继续只提供 `research_task_kind`、候选方法和路由提示。计划必须同时保存：

- 原始目标全文；
- agent 推导的结构化分支；
- 已被现有工具覆盖的范围；
- 未被分类或当前工具不支持的范围；
- 每个缺口的具体原因和下一步。

如果分类结果只有一个局部能力，但 `scope_manifest` 还有其他分支，计划不得把局部路线标成总目标路线；应保留未覆盖分支为 `pending` 或 `blocked`。

## 5. 两个固定语义验收

### 场景 A：ED-Zn-1 与 Ni 的自由基交叉偶联机理

必须在原文和 scope manifest 中保留以下链条：

```text
ED-Zn-1 相对 Ni 的差异
  -> 苯乙基自由基中间体的稳定与后续反应
  -> 环己基自由基的形成、供给和消耗
  -> 交叉偶联与竞争去向
  -> 高产率现象的机理解释
```

吸附或单个中间体稳定性只能推进相应分支，不能自动回答速率匹配、有效浓度、竞争路径或高产率。最终结论可以支持、反对或证据不足。

### 场景 B：七种金属初筛，Zn/Ni 深入

必须拆成两个不同深度的分支：

1. Zn、Fe、Ni、Pb、Cu、Sn、Al 七种金属箔对底物的吸附和脱卤比较。
2. Zn、Ni 从脱卤到偶联的完整路径研究。

不得只保留吸附，不能把七种金属全部扩展为完整路径，也不能因为原文含有“吸附”就丢失脱卤和偶联分支。若结构、晶面、底物、电子态、溶剂或条件缺失，记录为具体 `blocking_unknown`。

## 6. 恢复与持续执行

### 6.1 同会话 compact

compact 卡片保持短小，但必须包含：

- `objective_ref`、目标短摘要和完整详情读取入口；
- 活跃 `plan_id`；
- 分支总数、已回答数、未回答数和未展开数；
- 当前任务的阶段、输入修订号和作业号；
- 总目标下一步。

同会话仍可用当前 `session_id` 作为默认过滤线索，但不能丢失目标引用。

### 6.2 新侧边项目会话

新会话不依赖旧 `codex_thread_id`。启动后先用明确的项目根目录调用研究计划列表/读取入口，再按 `objective_ref` 选择目标；多个目标必须列出选择范围，不能自动合并。

跨会话恢复的最小调用链是：

```text
chem_compute_research_list_plans(project_root)
  -> 选择 objective_ref / active_plan_id
  -> 读取目标和计划详情
  -> 读取关联 task records
  -> 先观察已有作业
  -> 再决定下一步
```

恢复是只读的。没有明确目标引用时可以列出候选目标，但不能自动绑定或提交。

### 6.3 结果回写和完成判定

每个任务结果回写到其 `branch_ref` 和 `research_question_ref`。状态推进必须区分：

```text
作业完成 -> 收集完成 -> 解析完成 -> 局部证据合格 -> 分支回答 -> 总目标完成
```

总目标只有在所有必答分支已经 `answered`，或用户明确将其 `deferred` 并留下原因，且不存在未覆盖原文范围时，才能标为 `completed`。反驳初始假设仍可完成对应问题；局部结果不足时不能关闭总目标。`stop_after` 只约束单个任务。

## 7. 实施顺序

### P0：固定失败并冻结接口

- 为长目标、compact 目标恢复、显式跨会话目标读取、场景 A 和场景 B 增加失败测试。
- 确认现有 `ResearchPlanStore`、`chem_compute_research_continue` 和 daily task authority 的安装入口。
- 不修改其他会话的未提交代码，不启动真实计算。

### P1：扩展研究目标存储

- 在 `research_plan_store.py` 中增加 objective 记录类型、完整文本限制、修订 lineage、scope manifest 和 branch states。
- 保持旧计划 schema 可读；旧计划没有 `objective_ref` 时通过迁移视图标记为 legacy。
- 增加 `objective_ref` 查询、原子更新、历史读取和大小/字段校验。

### P2：接通任务引用与首次捕获

- 给任务事件和任务恢复卡增加三个引用字段。
- 扩展 `chem_compute_research_orchestrate` 的输入和日常调用指引，确保首个项目任务前先保存目标和首版计划。
- 复用现有 `research_question`、`planning_context`、`ResearchQuestionModel` 和计划回执；不新建模型服务。

### P3：修复范围解释和恢复投影

- 确保原文、scope manifest、未覆盖范围和分支状态进入计划和 compact 卡片。
- 项目概览从 canonical source 重建，保留人工正文。
- 同会话 compact 继续使用 hook；新会话通过明确 `objective_ref` 读取，不把 hook 存在当成部署验收。

### P4：接通结果反馈和总体完成判定

- 将局部任务结果按引用回写到分支。
- 保留现有作业/收集/解析/资格状态，新增总目标状态归约器。
- 对不确定提交先 reconcile，恢复时观察已有作业，禁止重复提交。

### P5：安装和验收

- 运行改动文件 Ruff、聚焦测试和仓库合约检查。
- 按仓库约定安装到当前绑定副本后，从新进程验证读取、恢复和概览重建。
- 用临时项目验证，不启动新的科学作业；明确区分连续性验收和物理科学资格。

## 8. 最小验收清单

1. 仅给原始研究目标即可在任何任务前创建目标记录。
2. 超过 160 字符的中英文目标往返读取不丢失；超出显式上限时报错，不截断。
3. compact 卡片包含目标引用、摘要、分支计数、任务身份和下一步，且读操作无写入副作用。
4. 新会话按项目根目录和 `objective_ref` 恢复，不依赖旧会话 ID，不混入其他目标。
5. 场景 A 的比较、自由基供给/消耗、竞争路径和高产率问题全部可追踪；吸附结果只推进局部分支。
6. 场景 B 同时保留七金属初筛和 Zn/Ni 深入路径，且深度不同。
7. 用户暂缓一个分支只改变该分支；agent 更换方法不覆盖用户目标。
8. 单作业完成、收集、解析或局部资格通过不能关闭总目标。
9. 旧任务和旧研究计划仍可只读恢复，缺失引用时标记 legacy，不伪造历史目标。
10. 删除机器投影后可从 canonical source 重建概览，人工正文保留。

V01–V24 案例集作为第二阶段语义回归集，不作为 P1/P2 的前置阻塞条件。确定性测试检查原文、引用、分支和状态；模型语义复核单独记录，不能把“某次 agent 说得完整”当成稳定单元测试。

## 9. 新执行会话的任务说明

请在当前仓库执行本文件的 P0–P5，优先完成可审查的最小实现，遵守以下顺序：

1. 先读取 `AGENTS.md`、本文件和原始方案，检查 `git status --short`。
2. 先实现 P0 失败测试，再按 P1–P4 修改源码；不要启动真实科学计算。
3. 选择并记录唯一 canonical source；不得把完整科研目标复制到每个 daily task，也不得新增第二套 JSON 台账。
4. 保持旧任务、旧计划和现有授权语义兼容；所有恢复操作只读，不自动提交。
5. 运行聚焦测试、Ruff、仓库合约检查；源码通过后按仓库约定安装并 verify。
6. 最终报告必须分别说明：目标持久化、规划范围、任务回写、恢复、完成判定、安装验收和剩余限制。

本任务只完成连续性产品修复，不根据 ED-Zn-1 或七金属描述发起任何真实化学计算。
