# 真实计算工作区登记表

## 概述

本登记表记录用于真实计算任务验证和程序优化开发的工作区。这些工作区包含未完成的真实VASP计算任务，将用于：
1. Gap 3 (提交门禁/Saga/RunnerPort组合验证) 的端到端验证
2. Gap 4 (首批真实授权计算运行记录) 的证据收集
3. 后续程序优化和开发测试

**重要说明**：这些工作区的计算任务尚未完成，处于暂停状态，等待SLURM调度器修复后继续推进。

---

## 工作区1: zyy - Scheme C 周期性结构MLIP预筛选

### 基本信息
- **路径**: `D:\SYSTEM\Desktop\tmp\zyy`
- **最后修改**: 2026-06-19 23:52:53
- **总文件数**: 5,781
- **近7天活动**: 0（暂停中）

### 任务描述
**Scheme C 42结构全周期性MLIP预筛选活动 (Campaign 42x3)**

这是一个结构候选生成和MLIP预筛选任务：
- 生成周期性结构候选
- 使用机器学习势函数进行预筛选
- 为后续DFT计算选择高优先级结构

### VASP计算规模
- **输入文件**: 1,031个 (INCAR/POSCAR/KPOINTS)
- **输出文件**: 599个 (OUTCAR/OSZICAR/CONTCAR)
- **完成率**: ~58% (599/1031)

### 关键目录结构
```
zyy/
├── docs/superpowers/
│   ├── specs/2026-07-22-scheme-c-42-mlip-prescreen-design.md
│   └── acceptance/2026-07-22-scheme-c-42-mlip-prescreen-source-sha256.json
├── tools/scheme_c_poscars/
│   ├── geometry.py
│   ├── candidates.py
│   └── validation.py
├── scheme_c_full_periodic_v2_poscars_20260722/
│   ├── structure_manifest.json
│   ├── validation_report.json
│   └── duplicate_report.json
└── campaign_42x3_full_periodic_v2_20260722/
```

### 计算任务特征
- **任务类型**: 结构生成 + MLIP预筛选 + DFT验证
- **计算引擎**: VASP + MLIP
- **科学目标**: 高通量结构候选筛选
- **数据完整性**: 有SHA-256源码快照和结构清单

### 暂停状态分析
- 约42%的输入尚未产生对应输出
- 可能原因：
  1. MLIP预筛选阶段筛除了部分结构
  2. DFT计算批次尚未完成
  3. 等待人工审查或参数调整

### 用于Gap验证的价值
- ✅ **高价值**：有完整的授权文档和源码追溯
- ✅ **可重现**：有manifest和validation report
- ✅ **代表性强**：包含结构生成→预筛选→DFT的完整流程
- ⚠️ **依赖MLIP**：需要确认MLIP环境配置

---

## 工作区2: zrt - 未命名VASP计算活动

### 基本信息
- **路径**: `D:\SYSTEM\Desktop\tmp\zrt`
- **最后修改**: 2026-06-19 23:52:42
- **总文件数**: 3,925
- **近7天活动**: 0（暂停中）

### 任务描述
**未命名VASP计算活动（缺少顶层文档）**

目录结构未显示明显的campaign/scheme前缀，可能是：
- 早期探索性计算
- 结构优化批次
- 电子结构计算集合

### VASP计算规模
- **输入文件**: 519个 (INCAR/POSCAR/KPOINTS)
- **输出文件**: 609个 (OUTCAR/OSZICAR/CONTCAR)
- **完成率**: >100% (609/519)

**注意**: 输出文件多于输入文件，可能原因：
- 多轮relax/static计算产生多个CONTCAR
- 部分任务有多个输出快照
- 包含历史计算记录

### 关键特征
- 没有发现顶层README、campaign或scheme文档
- 可能是结构化程度较低的早期计算
- 但VASP文件数量表明这是一个中等规模的计算活动

### 暂停状态分析
- 输出/输入比>1表明部分任务已完成或重复计算
- 缺少顶层文档使得任务目标和完成标准不明确
- 需要深入检查子目录或OUTCAR内容以确定任务性质

### 用于Gap验证的价值
- ⚠️ **中等价值**：缺少顶层文档和授权记录
- ✅ **数据完整**：有完整的VASP输入输出
- ⚠️ **可重现性未知**：需要进一步检查provenance
- ✅ **规模适中**：适合端到端流程测试

### 建议行动
1. 检查是否有隐藏的`.agcu`或`.codex`目录
2. 读取前10个OUTCAR的计算类型和收敛状态
3. 确认是否有关联的授权记录或用户说明

---

## 工作区3: zzh - AgCu虚频恢复与State修复

### 基本信息
- **路径**: `D:\SYSTEM\Desktop\tmp\zzh`
- **最后修改**: 2026-06-30 14:59:56
- **总文件数**: 615
- **近7天活动**: 16个文件修改（有最近活动！）

### 任务描述
**3-AgCu 虚频恢复与State2修复计算活动**

这是一个复杂的反应路径优化任务：
- AgNP (银纳米颗粒) 反应机理研究
- 虚频模式恢复（imaginary frequency recovery）
- State2-State5多阶段计算
- 自动化supervisor管理

### VASP计算规模
- **输入文件**: 108个 (INCAR/POSCAR/KPOINTS)
- **输出文件**: 47个 (OUTCAR/OSZICAR/CONTCAR)
- **完成率**: ~44% (47/108)

### 关键授权记录
#### 1. `3-agcu-agnp-state2-repair-20260824.yaml`
- **授权ID**: 3-agcu-agnp-state2-repair-20260824
- **目的**: 修复AgNP耦合state-2自由能分支的异常高值
- **操作员**: Codex线程（用户授权：3-agcu-unlimited-auto-advance-authorization-20260812）
- **目标**: yzw-cluster
- **远程根目录**: `/home/gengzi/zzh/3-AgCu/imag-recovery-20260802/IMAG-02-AGNP-REACTION-B`
- **资源预算**: 无限作业数，最多1节点，最多104核心
- **壁钟时间**: 120分钟
- **计算阶段**: relax → identity QC → static → frequency
- **创建时间**: 2026-08-24 09:50:00

#### 2. `3-agcu-agnp-state2-repair-round03-authorization-20260827.yaml`
- **授权ID**: 3-agcu-agnp-state2-repair-round03-20260827
- **父授权**: 3-agcu-agnp-state2-repair-20260824
- **目的**: 修正state-2 AgNP修复输入，将添加的H放在父结构N161位点
- **操作员**: Codex线程 019f31d9-2dc7-7f03-90d1-02ca705993e8
- **远程根目录**: `/home/gengzi/zzh/3-AgCu/imag-recovery-20260802/IMAG-02-AGNP-REACTION-B/repair-round-03-parentA-NH`
- **几何推导**: 记录了N161-H167和C162-H167的精确距离（埃）
- **当前状态**: STAGED_NOT_SUBMITTED
- **MCP缺口**: 缺少 `chem-vasp.submit_canonical_vasp_task` 能力

### 关键目录结构
```
zzh/
├── state2-repair-inputs/              # State2修复输入
├── state2-repair-results-42746-20260902/  # State2修复结果（作业42746）
├── state2-residual-mode30-*/          # Mode30残余计算
├── state3-common-base-*/              # State3公共基准计算
│   ├── relax-results/
│   ├── static-inputs/
│   └── freq-inputs/
├── state4-common-base-*/              # State4公共基准计算
├── state5-common-base-relax-template-20260831/  # State5模板
├── 3-agcu-*-preflight-*.json          # 预检报告
├── state2-round07-supervisor-20260911.jsonl  # 最新supervisor日志
└── 3-agcu-takeover-record-20260911.md # 接管记录

```

### 最近活动文件（2026-09-11）
- `state2-round07-supervisor-20260911.jsonl` - Supervisor日志
- `.tmp-state2-round07-supervisor.ps1` - Supervisor脚本
- 多个preflight JSON（state3/state4/state5）

### 计算任务流程
1. **State2**: 反应路径初始状态优化
   - Mode30残余修复
   - 几何修复（N-H键合理化）
2. **State3**: 中间态计算
   - 公共基准relax
   - 静态计算
   - 频率计算
3. **State4**: 进阶态计算
   - Relax结果（作业42759）
   - 静态计算（作业42776）
4. **State5**: 最终态计算
   - 有模板，未执行

### 暂停状态分析
- **主要阻塞**: MCP缺少 `chem-vasp.submit_canonical_vasp_task` 能力
- **当前状态**: Round 03输入已准备（STAGED_NOT_SUBMITTED）
- **最近活动**: 2026-09-11有supervisor日志更新
- **完成度**: State2/3/4部分完成，State5未开始

### 用于Gap验证的价值
- ✅ **极高价值**：有完整的授权记录和MCP缺口说明
- ✅ **真实阻塞场景**：正好需要 `submit_canonical_vasp_task` 能力
- ✅ **多阶段流程**：包含relax→static→freq完整流程
- ✅ **provenance完整**：有几何推导记录和父结构链
- ✅ **最近活动**：有2026-09-11的supervisor更新
- ✅ **授权链完整**：有父授权和子授权关系
- ⚠️ **复杂度高**：涉及虚频恢复和多轮修复逻辑

---

## 工作区优先级建议

### 用于Gap 3 (提交门禁/Saga/RunnerPort组合验证)
**推荐顺序**:
1. **zzh (最高优先级)** - 有明确的MCP缺口和STAGED_NOT_SUBMITTED状态，正好需要验证的能力
2. **zyy (次高优先级)** - 有完整文档和高通量特征
3. **zrt (保留)** - 作为回归测试或边界案例

### 用于Gap 4 (首批真实授权计算运行记录)
**推荐**:
- 使用 **zzh** 的 `3-agcu-agnp-state2-repair-round03-20260827` 作为首批记录
- 原因：
  1. 已有完整授权记录模板
  2. 有明确的MCP能力要求
  3. 有详细的几何推导和provenance
  4. 状态为STAGED_NOT_SUBMITTED，等待能力补齐

---

## SLURM修复后的执行计划

### 阶段1: 能力验证 (Gap 3)
1. 实现 `chem-vasp.submit_canonical_vasp_task` MCP工具
2. 使用 **zzh** 的round03输入验证端到端流程：
   - Gate检查（决策、结构、输入、资源、授权）
   - Saga状态机（提交→监控→收集）
   - RunnerPort适配器（SSH+SLURM）
3. 完成一个完整的relax作业作为验证

### 阶段2: 证据收集 (Gap 4)
1. 创建运行记录：
   - 授权票据ID
   - 提交时间和命令
   - 作业ID和资源分配
   - 收集的artifact SHA-256
   - QC门禁结果
2. 更新 `COMPUTE_RUN_REGISTRY.md`
3. 更新 `PRODUCTION_37_ITEM_CLOSURE_MATRIX.md`

### 阶段3: 批量推进
1. 完成 **zzh** 的state2 round03
2. 推进 **zzh** 的state3/4/5计算
3. 恢复 **zyy** 的scheme C计算
4. 检查并决定 **zrt** 的继续方案

---

## 附录：工作区统计摘要

| 工作区 | 路径 | 最后修改 | VASP输入 | VASP输出 | 完成率 | 近7天活动 | 授权记录 | 优先级 |
|--------|------|----------|----------|----------|--------|-----------|----------|--------|
| zyy | D:\SYSTEM\Desktop\tmp\zyy | 2026-06-19 | 1,031 | 599 | 58% | 0 | 有文档 | 次高 |
| zrt | D:\SYSTEM\Desktop\tmp\zrt | 2026-06-19 | 519 | 609 | >100% | 0 | 缺失 | 保留 |
| zzh | D:\SYSTEM\Desktop\tmp\zzh | 2026-06-30 | 108 | 47 | 44% | 16 | 完整 | **最高** |

---

## 版本记录

| 日期 | 版本 | 变更 | 操作者 |
|------|------|------|--------|
| 2026-09-17 | v1.0 | 初始登记，分析三个真实计算工作区 | Codex |

---

## 下一步行动

- [ ] SLURM修复后，实现 `chem-vasp.submit_canonical_vasp_task` MCP工具
- [ ] 使用 **zzh/round03** 验证Gap 3端到端流程
- [ ] 创建首批真实授权计算运行记录（Gap 4）
- [ ] 推进 **zzh** 的state2-5计算任务
- [ ] 检查 **zrt** 的授权和文档缺失情况
- [ ] 恢复 **zyy** 的scheme C MLIP预筛选
