

## ML Production Chain Promotion Review (PROM-T0044)

### 晋升决策总结

**决策日期**: 2026-09-14  
**审查任务**: PROM-T0044  
**决策结果**: **部分内部晋升** - 工程资格通过 ✅，生产就绪阻塞 ❌

### 已完成能力

#### 1. ML 模型注册适配器 (PROM-T0041)

- **能力 ID**: `capability.ml.model_registry_adapter`
- **完成日期**: 2026-09-13
- **状态**: `engineering_qualified` (partial_block)
- **晋升级别**: `internal`
- **成熟度**: `L3 local_integration_validated`
- **所有者**: `chem_compute_ml`
- **依赖**: 核心模型/工件/来源合约
- **提供**: `ModelRegistryPackage`, `ModelArtifactRecord`, `FeatureSchemaRecord`, `DatasetReferenceRecord`, `MetricReferenceRecord`
- **证据引用**: `PROM-T0041`, commit `7c89103`, 22 个测试通过
- **证据级别**: `MODEL_PREDICTION`
- **声明天花板**: `INTERNAL_REVIEW`
- **测试命令**: 
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests/test_model_registry.py -q
  ```
- **限制**:
  - 模型预测不能作为被接受的科学声明
  - 需要外部评估才能提升声明资格
  - `external_evaluation_collected` 默认为 `False`
  - 无模型注册持久化写入
  - 无生产操作支持

#### 2. ML 外部评估证据摄入 (PROM-T0042)

- **能力 ID**: `capability.ml.external_evaluation_ingestion`
- **完成日期**: 2026-09-13
- **状态**: `engineering_qualified` (partial_block)
- **晋升级别**: `internal`
- **成熟度**: `L3 local_integration_validated`
- **所有者**: `chem_compute_ml`, `chem_compute_knowledge`
- **依赖**: 模型注册适配器, 知识来源合约
- **提供**: `ExternalEvaluationPackage`, 5 个验证门禁（数据集来源、污染检查、分布偏移、泛化、校准）
- **证据引用**: `PROM-T0042`, commit `726d78e`, 22 个测试通过
- **证据级别**: `MODEL_PREDICTION`
- **声明天花板**: `INTERNAL_REVIEW`
- **验证门禁**:
  1. **数据集来源门禁**: 强制 `dataset_source_ref` 绑定
  2. **污染检查门禁**: 检测训练-测试集泄露
  3. **分布偏移门禁**: 验证 KL 散度、Wasserstein 距离阈值
  4. **泛化门禁**: 检测验证-测试性能差距
  5. **校准门禁**: 验证置信区间覆盖率和 ECE
- **测试命令**:
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests/test_external_evaluation.py -q
  ```
- **限制**:
  - 外部评估不能将模型预测提升为被接受的科学声明
  - 证据级别仍为 `MODEL_PREDICTION`
  - 无自动注册晋升权限
  - 需要独立实验验证才能支持 `EXTERNAL_RELEASE`

#### 3. ML 授权生产模型训练 (PROM-T0043)

- **能力 ID**: `capability.ml.authorized_production_training`
- **完成日期**: 2026-09-14
- **状态**: `authorized_real_validated` (partial_block)
- **晋升级别**: `internal`
- **成熟度**: `L5 local_real_execution_validated`
- **所有者**: `chem_compute_ml`, `chem_compute_ops`
- **依赖**: 授权门禁, 冻结数据集合约, scikit-learn
- **提供**: 授权的本地 CPU 模型训练, 确定性工件哈希, 执行清单
- **证据引用**: 
  - 授权: `auth.prom-t0043-ml-production-training-20260912`
  - 执行: `run.prom-t0043-ml-production-20260914`
  - 提交: commit `f6fc18a`
- **训练配置**:
  - 数据集: 200 样本冻结数据集（140 训练/30 验证/30 测试）
  - 数据集哈希: `7c435b17002478416608f54b114b68fa2d682ef977a7395cffd182331f8fda43`
  - 污染检查: 通过（训练/验证/测试集无重叠）
- **训练模型**:
  1. **Linear Regression**
     - 模型哈希: `51482c7dccec5ed07a9127707c187e4902bbc149e183da4cc949849b95cc91c5`
     - 测试 R²: 0.985, MAE: 0.347, 泛化差距: 6.9%
  2. **Random Forest**
     - 模型哈希: `bcf1f324d31c1c6869fdfd9676973154624cebf4a8f4cfcfcd2a89dec4570a58`
     - 测试 R²: 0.898, MAE: 0.851, 泛化差距: 2.6%
  3. **Gradient Boosting**
     - 模型哈希: `e997222ece8b0fa3d5ea373270f48b77b12e14426c4f06623f68601a318f6233`
     - 测试 R²: 0.931, MAE: 0.754, 泛化差距: 0.1%
- **外部评估门禁**: 全部通过
  - ✅ 数据集来源门禁: 所有数据集都有明确 source_ref
  - ✅ 污染检查门禁: 训练/验证/测试集无重叠
  - ✅ 泛化门禁: 泛化差距均低于 50% 阈值
- **证据级别**: `MODEL_PREDICTION`
- **声明天花板**: `INTERNAL_REVIEW`
- **执行清单哈希**: `aad6cc72109099218e0a7e18c0dd2240f8760aceb715fea949981417d6fc07c2`
- **工件根目录**: `B:\Chem_Compute\work\PROM-T0043`
- **验证命令**:
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py
  ```
- **限制**:
  - 仅本地 CPU 训练（无 GPU、无远程集群）
  - 无模型注册写入
  - 无工件晋升
  - 无声明发布
  - 训练证据仅用于内部资格审查

### 晋升决策

#### 晋升到 `engineering_qualified` / `internal`

**理由**:
1. ✅ **模型注册合约完整**: 工件、特征、数据集、指标记录都已实现
2. ✅ **外部评估门禁完整**: 5 个验证门禁防止声明越权
3. ✅ **授权训练证据**: 真实本地训练、确定性哈希、污染检查通过
4. ✅ **证据边界清晰**: MODEL_PREDICTION 级别, INTERNAL_REVIEW 天花板明确
5. ✅ **来源绑定强制**: 所有外部评估数据集必须有 source_ref
6. ✅ **泛化验证**: 训练-测试性能一致，无过拟合迹象

**下游可用性**: 
- 是，仅用于明确门控的内部资格和集成工作
- 必须使用新的任务特定授权票证
- 必须绑定精确的数据集/模型/指标/来源引用
- 必须保持 MODEL_PREDICTION 证据级别和 INTERNAL_REVIEW 天花板
- 禁止声明科学成功、外部发布、自动执行、共享生产或生产就绪

#### 阻塞 `promoted_production`

**阻塞原因**:
1. ❌ **缺少持久化存储**: 无 PostgreSQL 模型注册表、无 S3/MinIO 工件存储、无 Qdrant 嵌入索引
2. ❌ **缺少生产数据集资格**: 数据集冻结存在，但无生产级别质量门禁
3. ❌ **缺少模型资格标准**: 无明确的模型接受/拒绝标准、无科学验证协议
4. ❌ **缺少声明发布门禁**: 无独立审查、无同行评审、无发布决策面
5. ❌ **缺少操作支持**: 无模型版本管理、无回滚计划、无监控、无 HA/故障转移
6. ❌ **缺少跨引擎集成**: ML 模型未与 VASP/Gaussian/MD 工作流集成
7. ❌ **缺少活跃学习闭环**: 模型选择、不确定性门控、假设路由未与真实计算绑定
8. ❌ **缺少真实科学验证**: 模型预测未通过独立实验验证

### Mock/Dry-run 债务

- ✅ 模型训练和评估不再仅是 dry-run（PROM-T0043 提供真实训练证据）
- ❌ 模型注册写入仍是 dry-run（无持久化存储）
- ❌ 外部评估摄入仍是合约演示（无真实外部数据集）
- ❌ 活跃学习闭环仍是预览（无真实计算-模型反馈循环）
- ❌ 跨引擎集成仍是架构设计（无真实多引擎 DAG）

### 回滚计划

如果需要回滚此晋升：
1. 移除 `engineering_qualified` / `internal` 标记
2. 将所有 ML 能力返回到 `candidate` 状态
3. 重新打开 `GAP-012`
4. 阻塞新的下游 ML 依赖
5. 保留所有 PROM-T0041、PROM-T0042、PROM-T0043 的授权、训练、工件、清单和失败证据

### 下一步行动

**必需**（生产就绪前）:
1. 实现持久化模型注册表（PostgreSQL）
2. 实现持久化工件存储（S3/MinIO）
3. 定义生产数据集资格标准
4. 定义模型接受/拒绝标准
5. 实现声明发布门禁和审查流程
6. 集成 ML 与 VASP/Gaussian/MD 工作流
7. 实现活跃学习真实闭环
8. 获取独立实验验证

**推荐**（增强鲁棒性）:
1. 添加 GPU 训练支持
2. 添加远程集群训练支持
3. 实现模型版本管理和回滚
4. 添加模型性能监控
5. 实现跨数据集泛化测试
6. 添加模型可解释性分析

### 推进记录

| 任务 | 日期 | 状态 | 交付 |
|------|------|------|------|
| PROM-T0041 | 2026-09-13 | ✅ | ML 模型注册适配器 |
| PROM-T0042 | 2026-09-13 | ✅ | ML 外部评估证据摄入 |
| PROM-T0043 | 2026-09-14 | ✅ | ML 授权生产模型训练 |
| PROM-T0044 | 2026-09-14 | ✅ | **部分晋升决策** - 工程资格通过 ✅，生产就绪阻塞 ❌ |
