# 开发流程快速入门

## 核心原则

**在开始任何实施之前，问自己三个问题：**

1. ✅ **这个功能是否已有成熟的开源实现？**
   - 先搜索，再实施
   - 记录搜索结果到 `OSS_REUSE_LEDGER.md`
   
2. ✅ **设计文档树中是否已有规格？**
   - 查询 `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`
   - 检查 `IMPLEMENTATION_QUEUE.yaml` 依赖
   
3. ✅ **这个任务需要什么验证级别？**
   - L0: 简单修改 → 提交消息即可
   - L1: 聚焦修复 → 受影响测试
   - L2: 能力切片 → 完整流程
   - L3: 真实计算 → 授权 + 证据

## 快速决策树

```
你要做什么？
│
├─ 修改错字/注释/格式
│  └─ 使用 L0 流程：git commit 即可
│
├─ 修复一个具体 bug（不改公开接口）
│  └─ 使用 L1 流程：测试 + 提交
│
├─ 实现新功能或改变行为
│  ├─ 是"非平凡特性"吗？（解析器/工作流/适配器等）
│  │  └─ 是 → **必须执行 OSS 复用检查**
│  └─ 使用 L2 流程：完整检查清单
│
└─ 涉及真实计算/数据库/基础设施
   └─ 使用 L3 流程：L2 + 授权票据
```

## 关键工具

### 1. 流程合规检查（新工具）
```bash
# 检查任务是否遵循完整流程
python tools/check_workflow_compliance.py --task-id PROM-T0034
```

**何时使用：**
- 开始 L2/L3 任务前（验证准备）
- 提交前（验证完整性）
- Code review 时（审查合规性）

### 2. 任务上下文初始化
```bash
# 获取任务的设计索引、代码图、目标文件
python tools/start_task_context.py --task-id PROM-T0034
```

**何时使用：**
- 开始任何非平凡任务时
- 不确定从哪里开始时

### 3. 设计文档查询
```bash
# 查询设计规格（如果 MCP 不可用）
python tools/design_kb.py query "Gaussian evidence package"
```

**何时使用：**
- 实施前查找权威设计
- 验证实施与设计一致性

### 4. 聚焦测试运行
```bash
# 运行特定测试而非整个套件
python tools/run_focused_tests.py packages/chem_compute_gaussian/tests/test_product_evidence.py -v
```

**何时使用：**
- 开发期间快速验证
- 避免运行不相关测试

## 必须更新的文档

| 文档 | 何时更新 | 强制性 |
|------|---------|--------|
| `OSS_REUSE_LEDGER.md` | **实施任何非平凡特性** | ✅ 强制 |
| `LEGACY_REUSE_LEDGER.md` | 比较/移植遗留代码时 | 建议 |
| `TASK_LOG.md` | L2+ 任务 | 建议 |
| `CAPABILITY_REGISTRY.md` | 能力状态实际改变时 | 必要时 |
| Commit message | 任何提交 | ✅ 强制 |

**关键：不要默认更新所有账本。只更新真正需要的。**

## 非平凡特性清单

如果你在实施以下任何功能，**必须先执行 OSS 复用检查**：

- [ ] 文件解析器（VASP、Gaussian、MD、日志等）
- [ ] 输入文件编写器/渲染器
- [ ] 工作流/DAG 原语
- [ ] 调度器适配器
- [ ] 重试和恢复框架
- [ ] 对象存储客户端
- [ ] 溯源/事件模型
- [ ] 分子结构操作
- [ ] 轨迹分析
- [ ] 量子化学输出解析
- [ ] ML 特征生成/主动学习
- [ ] 文献检索/引用处理
- [ ] 模式验证框架
- [ ] CLI 辅助工具
- [ ] 可视化/报告生成
- [ ] 安全/审计工具

**如果不在列表中但感觉"重要"或"复杂"，执行 OSS 检查更安全。**

## OSS 复用检查三步骤

### 第 1 步：搜索（30 分钟最少）
```bash
# 示例：为 Gaussian 证据包搜索
- PyPI: "gaussian evidence", "quantum chemistry provenance"
- GitHub: "gaussian parser python", "chemistry workflow"
- 官方文档：cclib, atomate2, AiiDA
- 已知项目：检查 23_OPEN_SOURCE_REUSE_POLICY.md 首选列表
```

### 第 2 步：评估每个候选
```
项目: cclib
许可证: BSD-3-Clause ✅
维护: 活跃 ✅
架构契合: 仅解析，不提供证据包装配 ⚠️
决定: 未来可作为可选依赖，当前任务不采用
理由: 任务是证据包装配，cclib 只提供解析
```

### 第 3 步：记录到 OSS_REUSE_LEDGER.md
```markdown
| 2026-09-12 | PROM-T0034 | Gaussian evidence package | 
  gaussian evidence, cclib, atomate2, AiiDA | 
  cclib (解析), atomate2 (无 Gaussian), AiiDA (太重) |
  复用现有 Core 合同 | ... |
```

## 常见错误及避免方法

### ❌ 错误 1：直接开始编码
**后果：** 可能重复造轮子或违反设计规格

**正确做法：**
1. 先查设计文档树
2. 执行 OSS 复用检查
3. 验证无依赖阻塞
4. 然后开始实施

### ❌ 错误 2：跳过 OSS 复用检查
**后果：** 违反开源复用政策，流程合规检查失败

**正确做法：**
- 即使确定要自己实现，也要搜索并记录
- 记录"为什么不采用现有方案"
- 更新 OSS_REUSE_LEDGER.md

### ❌ 错误 3：开发期间运行完整验证
**后果：** 浪费时间，减慢迭代速度

**正确做法：**
- 开发期：仅受影响测试
- 收尾期：包级测试套件
- 跨包边界：集成测试

### ❌ 错误 4：更新所有账本
**后果：** 账本膨胀，难以维护

**正确做法：**
- L0/L1: 提交消息即可
- L2: 仅更新实际改变的账本
- L3: 添加授权和执行记录

### ❌ 错误 5：用内部术语向用户汇报
**后果：** 用户看不懂

**正确做法：**
- 中文优先，英文术语放括号
- 先说功能和影响，再说技术细节
- 例：实现了热化学证据包装配（thermochemistry evidence package）

## 检查清单快速参考

**开始 L2/L3 任务前：**
- [ ] 运行 `check_workflow_compliance.py`
- [ ] 查询设计文档树
- [ ] 执行 OSS 复用检查（非平凡特性）
- [ ] 验证依赖门禁
- [ ] 运行 `start_task_context.py`

**实施期间：**
- [ ] 仅运行受影响测试
- [ ] 使用代码导航工具（code-review-graph, Serena）
- [ ] 保持小步快速迭代

**提交前：**
- [ ] 运行任务验证命令
- [ ] 更新必要账本（不是全部）
- [ ] 运行 `check_workflow_compliance.py` 再次验证
- [ ] 中文汇报（英文术语括号）

## 获取帮助

**文档参考：**
- 完整检查清单：`docs/execution/DEVELOPMENT_WORKFLOW_CHECKLIST.md`
- 执行协议：`docs/03_CODEX_EXECUTION_PROTOCOL.md`
- OSS 复用政策：`docs/23_OPEN_SOURCE_REUSE_POLICY.md`
- 遗留工具政策：`docs/22_LEGACY_TOOL_REUSE_POLICY.md`

**工具帮助：**
```bash
python tools/check_workflow_compliance.py --help
python tools/start_task_context.py --help
python tools/design_kb.py --help
```

**原则：**
> "不要重复造轮子" — 但如果现有轮子不适合，自己造，并记录为什么。

---

**最后更新：** 2026-09-12  
**维护者：** Development Process Team
